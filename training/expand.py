"""Prepare, train and propose one offline agriculture generation at a time."""
from time import perf_counter, time_ns

START = perf_counter()

import argparse
import csv
import importlib
import json
import math
import re
import sqlite3
from collections import Counter
from types import SimpleNamespace

import agriculture_categories
import corpus
from config import DATA_DIR, MODEL_DIR, TRAINING_DIR, WIKIPEDIA_REVISION
from offline_index import BASELINE, INDEX, normalize, read_articles

tokenizer = importlib.import_module("03_tokenize")
trainer = importlib.import_module("04_train")
import phrases
import evidence
import senses

TIMES = {}
PREFIX = "pos-gen"

ROOT = DATA_DIR / "agriculture" / "generations"
SEEDS = TRAINING_DIR / "selection" / "agriculture_seeds.json"


def seeds(db):
    records = {}
    for topic, titles in json.loads(SEEDS.read_text()).items():
        for title in titles:
            key, = db.execute("SELECT id FROM pages WHERE term=? AND title=?",
                              (normalize(title), title)).fetchone()
            records[str(key)] = dict(topic=topic, title=title)
    if len(records) != 100:
        raise ValueError("Expected 100 unique seeds")
    return records


def prepare(db, folder, members):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "members.json"
    if path.exists() and json.loads(path.read_text()) != members:
        raise ValueError("Cannot change a saved generation")
    corpus.save_json(path, members)
    ids = folder / "ids.txt"
    ids.write_text("\n".join(sorted(members)) + "\n")
    TIMES["tokenization"] = tokenizer.persist(SimpleNamespace(ids=ids, corpus="agriculture", selection=folder.name,
        workers=4, batch_size=8, checkpoint_size=100, indexed=True, min_words=100))
    source = corpus.selection_dir("agriculture", folder.name)
    manifest = json.loads((source / "manifest.json").read_text())
    if manifest["counts"].get("kept") != len(members):
        raise ValueError("Some selected articles failed cleaning or tokenization")
    start = perf_counter()
    stats = phrases.discover(manifest, db)
    corpus.save_json(folder / "concepts.json", stats)
    dictionary = evidence.supported_phrases(manifest, stats)
    corpus.save_json(source / "phrases.json", dictionary)
    print(len(stats), "concepts,", len(dictionary), "phrases", flush=True)
    TIMES["phrase_discovery"] = perf_counter()-start
    return stats


def fit(folder, use_phrases):
    name = folder.name + ("-phrases" if use_phrases else "-words")
    output = MODEL_DIR / "agriculture" / name
    reused = output.exists()
    if not reused:
        flags = ["--corpus", "agriculture", "--selection", folder.name, "--run-id", name]
        trainer.train(trainer.parse_args(flags + (["--phrases"] if use_phrases else [])))
    manifest = json.loads((corpus.selection_dir("agriculture", folder.name) / "manifest.json").read_text())
    report = json.loads((output / "run.json").read_text())
    if report["selection_digest"] != corpus.digest(manifest) or report["phrases"] != use_phrases:
        raise ValueError("Existing run has different training inputs")
    vectors = trainer.Word2Vec.load(str(output / "w2v.model")).wv
    TIMES[name] = dict(reused=reused, original_run=report["seconds"])
    return vectors


def shortlist(stats, members, background, vectors, anchors, limit, sources=None):
    import numpy as np
    domain = [vectors.get_vector(t.replace(" ", "_"), norm=True)
              for t in anchors if t.replace(" ", "_") in vectors]
    center = np.mean(domain, axis=0)
    center /= np.linalg.norm(center)
    candidates = {}
    for term, info in stats.items():
        if len(term) < 3:
            continue
        # Background is surface-form document frequency, estimated per component.
        rate = min((background["df"].get(w, 0)+1)/(background["documents"]+1)
                   for w in info["spelling"].split())
        specificity = min(1, math.log1p(info["df"]/len(members)/rate)/5)
        support = min(1, math.log1p(info["df"])/math.log1p(len(members)))
        coverage = min(1, 30/info["tf"]) * min(1, info["df"]/5)
        key = term.replace(" ", "_")
        meaning = max(0., float(vectors.get_vector(key, norm=True) @ center)) if key in vectors else 0.
        strength = min(0.2, len(members)/5000)
        priority = (.39*specificity + .37*support + .12*coverage + .12*(" " in term)
                    + strength*meaning)
        if sources is not None and info["df"] >= 3 and len(term.split()) <= 2:
            sources[term] = dict(term=term, spelling=info["spelling"], priority=priority,
                                 df=info["df"], tf=info["tf"], specificity=specificity,
                                 coverage=coverage, semantic=meaning)
        for page, title in info["titles"]:
            page = str(page)
            if page in members or title.endswith("(disambiguation)"):
                continue
            rank = priority
            if page not in candidates or rank > candidates[page]["priority"]:
                candidates[page] = dict(title=title, discovery="exact", term=term, spelling=info["spelling"], priority=rank, df=info["df"],
                    tf=info["tf"], specificity=specificity, coverage=coverage, semantic=meaning)
    # Budget by concept, so every indexed sense gets the same opportunity.
    ordered = sorted(candidates.items(), key=lambda x: (-x[1]["priority"], x[1]["term"], x[0]))
    terms = set(list(dict.fromkeys(r["term"] for _, r in ordered))[:limit])
    return {k: r for k, r in ordered if r["term"] in terms}


def texts(db, ids):
    locations = [db.execute("SELECT shard,rg,pos FROM pages WHERE id=?", (key,)).fetchone()
                 for key in ids]
    return {a["id"]: tokenizer.clean(a["text"]) for a in read_articles(locations)}


# Require independent agricultural context in candidate prose. These stems
# identify the domain, not individual evaluation pairs.
DOMAIN = re.compile(
    r"\b(agricult|agronom|cultivat|horticult|farm|crop|livestock|dairy|pasture|grazing|"
    r"orchard|irrigat|plough|tillage|tractor|seedling|harvest|fertiliz|fertilis|planting|"
    r"soil|herbicid|pesticid|insecticid|grain|cereal|wheat|maize|cattle|fodder|"
    r"plant breeding|animal husbandry|greenhouse crop|poultry|fishery|aquacultur)", re.I)


CATEGORY_BONUS = .08
OFF_TOPIC = re.compile(
    r"\b(?:is|was|are|were)\b[^.!?]{0,60}\b(?:rock band|musical group|album|film|"
    r"television series|archaeological (?:era|period|culture)|town|city|village|"
    r"country|municipality)\b", re.I)


def subject_check(text, title="", term=""):
    """Require agricultural evidence independent of repetitions of the topic name."""
    definition = re.split(r"[.!?]\s+", text[:350], maxsplit=1)[0]
    if OFF_TOPIC.search(definition):
        return False, 0., "off-topic definition"
    # Remove the full name, including its base form when the title has a qualifier.
    aliases = {normalize(title), term.lower()} - {""}
    for alias in sorted(aliases, key=len, reverse=True):
        text = re.sub(r"\b" + re.escape(alias) + r"s?\b", " ", text, flags=re.I)
    paragraphs = [p for p in text.lower().splitlines() if len(p.split()) >= 6]
    if not paragraphs:
        return False, 0., "no independent prose"
    hits = [DOMAIN.findall(p) for p in paragraphs]
    fraction = sum(map(bool, hits)) / len(hits)
    lead = DOMAIN.findall(text[:1200].lower())
    distinct = set(h for group in hits for h in group)
    # A passing mention in a long article should not qualify the entire article.
    if len(distinct) < 2 or fraction < .12 or not (len(set(lead)) >= 2 or fraction >= .30):
        return False, fraction, "weak independent agriculture coverage"
    return True, fraction, ""


def topical(text):
    return subject_check(text)[0]


def rank(db, candidates, anchors, members, count, windows=None, categories=None):
    from sklearn.feature_extraction.text import TfidfVectorizer
    import numpy as np

    # Fit only on original seed prose so relevance stays anchored across rounds.
    start = perf_counter()
    seed_text = texts(db, anchors)
    vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True, max_df=.85)
    seed_matrix = vectorizer.fit_transform([seed_text[k] for k in anchors])
    topics = [x["topic"] for x in anchors.values()]
    balance = Counter(item["topic"] for item in members.values())
    documents = texts(db, candidates)
    TIMES["article_reads_and_seed_index"] = perf_counter()-start
    start = perf_counter()
    if windows and candidates:
        # Compare exact senses on the original IDF scale. Related titles
        # should not change which exact senses pass the disambiguation gate.
        for method in ("exact", "expanded"):
            group = {k: v for k, v in candidates.items() if v.get("discovery", "exact") == method}
            if group:
                senses.compare(group, documents, windows)
    TIMES["sense_comparison"] = perf_counter()-start
    start = perf_counter()
    categories = categories or {}
    available = []
    for key, record in candidates.items():
        text = documents[key]
        record.update(categories=categories.get(key, {}).get("categories", []), category_bonus=0.)
        reason = tokenizer.cleaner.exclusion_reason(record["title"], text)
        if reason:
            record.update(status="rejected", reason=reason)
        elif record.get("context", 0) < .4 * record.get("best_context", 0):
            record.update(status="deferred", reason="another sense matches usage better")
        else:
            passed, coverage, reason = subject_check(text, record["title"], record.get("term", ""))
            record["paragraph_coverage"] = coverage
            if passed:
                available.append(key)
            else:
                record.update(status="deferred", reason=reason)
    if not available:
        return {}
    matrix = vectorizer.transform([documents[k] for k in available])
    similarity = (matrix @ seed_matrix.T).toarray()
    # The opening definition helps distinguish a subject from passing mentions.
    leads = vectorizer.transform([documents[k][:850] for k in available])
    intro = (leads @ seed_matrix.T).toarray()
    relevance = .55*similarity + .45*intro
    pool = set()
    for i, key in enumerate(available):
        row = candidates[key]
        top = np.argsort(-relevance[i])[:3]
        score = float(relevance[i, top].mean())
        row.update(anchor_score=score, lead_score=float(intro[i].max()), topic=topics[top[0]], status="deferred",
                   closest_seed=anchors[list(anchors)[top[0]]]["title"], reason="below relevance threshold")
        if score >= .10 and intro[i].max() >= .085:
            row["reason"] = "below batch cutoff"
            if row["categories"]:
                row["category_bonus"] = CATEGORY_BONUS
            pool.add(i)
    # Novelty only compares candidates that cleared both local relevance gates.
    eligible = sorted(pool)
    available = [available[i] for i in eligible]
    matrix = matrix[eligible]
    novelty = 1 - similarity[eligible].max(axis=1)
    previous = sorted(members.keys() - anchors.keys())
    for offset in range(0, len(previous), 256):
        past = vectorizer.transform(texts(db, previous[offset:offset+256]).values())
        novelty = np.minimum(novelty, 1 - (matrix @ past.T).max(axis=1).toarray().ravel())

    def pick(weighted):
        remaining = set(range(len(available)))
        distribution = balance.copy()
        diversity = novelty.copy()
        chosen = {}
        while remaining and len(chosen) < count:
            def value(i):
                r = candidates[available[i]]
                return (.36*min(1, r["anchor_score"]/.32) + .24*r["priority"]
                        + .10*min(1, r.get("context", 0)/.20)
                        + .12*diversity[i] + .18*min(distribution.values())/distribution[r["topic"]]
                        + (r["category_bonus"] if weighted else 0))
            best = max(remaining, key=lambda i: (value(i), -i))
            remaining.remove(best)
            key = available[best]
            r = candidates[key]
            if weighted:
                r.update(score=float(value(best)), novelty=float(diversity[best]),
                         status="proposed", reason="ranked after local relevance checks")
            else:
                r["selected_without_bonus"] = True
            chosen[key] = dict(topic=r["topic"], title=r["title"])
            distribution[r["topic"]] += 1
            diversity = np.minimum(diversity, 1 - (matrix @ matrix[best].T).toarray().ravel())
        return chosen

    pick(False)
    chosen = pick(True)
    TIMES["ranking"] = perf_counter()-start
    return chosen


def propose(db, folder, members, stats, vectors, count):
    start = perf_counter()
    baseline = json.loads(BASELINE.read_text())
    if baseline["revision"] != WIKIPEDIA_REVISION:
        raise ValueError("Rebuild the local index")
    anchors = seeds(db)
    if any(members.get(k) != v for k,v in anchors.items()):
        raise ValueError("Seed set differs from original generation")
    names = [normalize(r["title"]) for r in anchors.values()]
    sources = {}
    candidates = shortlist(stats, members, baseline, vectors, names, max(800, count*4), sources)
    manifest = json.loads((corpus.selection_dir("agriculture", folder.name)/"manifest.json").read_text())
    windows = senses.contexts(manifest, sources.keys() | {r["term"] for r in candidates.values()})
    scan = perf_counter()
    import title_expansion
    extra = title_expansion.discover(db, sources, windows, candidates, members, DOMAIN,
                                     limit=max(6000, count*10))
    candidates.update(extra)
    TIMES["title_expansion"] = perf_counter() - scan
    print(f"Added {len(extra)} related titles", flush=True)
    TIMES["shortlist_and_contexts"] = scan-start
    print(f"Checking {len(candidates)} candidate articles", flush=True)
    evidence = agriculture_categories.load()
    chosen = rank(db, candidates, anchors, members, count, windows, evidence["pages"])
    summary = {}
    for method in ("exact", "expanded"):
        records = [r for r in candidates.values() if r["discovery"] == method]
        summary[method] = dict(checked=len(records),
                               eligible=sum(r["status"] == "proposed" or r["reason"] == "below batch cutoff" for r in records),
                               proposed=sum(r["status"] == "proposed" for r in records))
    corpus.save_json(folder / "candidate_counts.json", summary)
    print(summary)
    corpus.save_json(folder / "category_source.json", dict(fetched=evidence["fetched"],
                     counts=evidence.get("counts", {}), active_ids=len(evidence["pages"]), bonus=CATEGORY_BONUS))
    corpus.save_json(folder / "review.json", candidates)
    corpus.save_json(folder / "proposed.json", chosen)
    with (folder / "ranking.csv").open("w", newline="") as stream:
        fields = ["title", "discovery", "title_support", "topic", "term", "closest_seed", "score", "anchor_score",
                  "context", "proper_context", "sense_count", "semantic", "paragraph_coverage", "category_bonus", "categories", "selected_without_bonus", "df", "tf", "novelty", "status", "reason"]
        writer = csv.DictWriter(stream, ["id", *fields], extrasaction="ignore")
        writer.writeheader()
        for key in sorted(candidates, key=lambda k: -candidates[k].get("score", 0)):
            writer.writerow(dict(id=key, **candidates[key]))
    print(f"Proposed {len(chosen)} of {count} requested additions. Review {folder}/review.json")


def next_members(previous):
    members = json.loads((previous / "members.json").read_text())
    additions = json.loads((previous / "proposed.json").read_text())
    review = json.loads((previous / "review.json").read_text())
    if not additions or members.keys() & additions.keys():
        raise ValueError("Expected new, unique IDs in previous proposal")
    for key, entry in additions.items():
        row = review.get(key, {})
        if row.get("status") != "proposed" or entry != {k: row[k] for k in ("title", "topic")}:
            raise ValueError(f"Proposal does not match review for {key}")
    return {**members, **additions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation", type=int, help="0 starts from seeds. Later rounds accept the previous proposal.")
    parser.add_argument("--add", type=int, help="Size of next proposal")
    args = parser.parse_args()
    if args.generation < 0 or (args.add is not None and args.add < 1):
        parser.error("Use a nonnegative generation and a positive proposal size")
    db = sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)
    folder = ROOT / f"{PREFIX}{args.generation:03d}"
    if args.generation == 0:
        members = seeds(db)
    else:
        previous = ROOT / f"{PREFIX}{args.generation-1:03d}"
        members = next_members(previous)
    TIMES["startup"] = perf_counter()-START
    stats = prepare(db, folder, members)
    if args.generation == 0:
        fit(folder, False)
    vectors = fit(folder, True)
    count = args.add or {0: 100, 1: 200, 2: 300, 3: 300}.get(args.generation, 500)
    propose(db, folder, members, stats, vectors, count)
    TIMES["total_wall_seconds"] = perf_counter()-START
    corpus.save_json(folder / f"timings-{time_ns()}.json", TIMES)
    print(json.dumps(TIMES, indent=2))
