"""Derive Gen 5.1 from frozen Gen 5 rows, with corpus-based morphology and sentence cleanup."""
import json
import sqlite3
from collections import Counter
from hashlib import sha256

import corpus
import evidence
import expand
import phrases
from config import MODEL_DIR, TOKENIZED_DIR
from offline_index import INDEX

NAME = "clean-gen005-1"


def corrections(manifest):
    surface, changes, unchanged = Counter(), Counter(), Counter()
    for row in corpus.rows(manifest, ["words", "surfaces"]):
        for words, raw in zip(row["words"], row["surfaces"], strict=True):
            for key, text in zip(words, filter(bool, raw), strict=True):
                if key.endswith("_PROPN"):
                    continue
                surface[text] += 1
                if key == text:
                    unchanged[text] += 1
                elif text.endswith(("ses", "xes", "ches", "shes", "zes", "ies")):
                    changes[text, key] += 1
    fixes = {}
    for (text, key), n in changes.items():
        base = text[:-2]
        if text.endswith("ies"):
            if (key == text[:-1] and unchanged[text] >= 10 and n >= 20
                    and surface[key] * 20 < n and not surface[text[:-3] + "y"]):
                fixes[text, key] = text
        elif n >= 3 and surface[base] >= 5 and surface[base] > 5 * surface[key]:
            fixes[text, key] = base
    return fixes


def repeated(raw, seen):
    # Never merge sentences on the basis of lemmas alone.
    if sum(map(bool, raw)) < 8:
        return False
    signature = sha256(" ".join(raw).encode()).digest()
    if signature in seen:
        return True
    seen.add(signature)
    return False


def prepare(parent, source, folder):
    fixes = corrections(parent)
    print("Corrections", fixes, flush=True)
    settings = dict(parent["settings"], format_version=7, parent=corpus.digest(parent),
                    sentence_min=8, repairs=sorted([s,k,v] for (s,k),v in fixes.items()))
    cache = TOKENIZED_DIR / corpus.digest(settings)
    cache.mkdir(exist_ok=True)
    seen, batch, parts, dropped = set(), [], [], Counter()
    columns = ["title","reason","input_tokens","excluded_caps","words","pos","surfaces"]
    for row in corpus.rows(parent, columns):
        sentences, surfaces = [], []
        for words, tags, raw in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            if repeated(raw, seen):
                dropped[row["id"]] += 1
                continue
            sentences.append([(fixes.get((text,k), k), tag)
                              for k,tag,text in zip(words,tags,filter(bool,raw),strict=True)])
            surfaces.append(raw)
        if not sentences:
            raise ValueError(f"Empty article {row['id']}")
        batch.append(dict(row, sentences=sentences, surfaces=surfaces))
        if len(batch) == 100:
            parts.append(corpus.write_part(cache, batch).name)
            batch.clear()
    if batch:
        parts.append(corpus.write_part(cache, batch).name)
    manifest = dict(corpus="agriculture", selection=NAME, settings=settings, parts=parts, ids=parent["ids"])
    corpus.save_json(folder / "duplicates.json", dropped)
    print("Duplicate sentences dropped", dropped.total(), flush=True)
    expand.tokenizer.summarize(manifest, source)
    db = sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)
    stats = phrases.discover(manifest, db)
    db.close()
    rejected = incomplete(manifest, stats)
    corpus.save_json(folder / "boundaries.json", rejected)
    for term in rejected:
        del stats[term]
    corpus.save_json(folder / "concepts.json", stats)
    dictionary = evidence.supported_phrases(manifest, stats)
    corpus.save_json(source / "phrases.json", dictionary)
    print(len(dictionary), "phrases; rejected fragments", rejected, flush=True)


def incomplete(manifest, stats):
    following, echo = {}, Counter()
    for row in corpus.rows(manifest, ["words", "pos", "surfaces"]):
        for words,tags,raw in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            positions = [i for i,text in enumerate(raw) if text]
            for term, _, start, end in phrases.spans(words,tags,raw):
                if end-start < 2 or term not in stats:
                    continue
                if end < len(words) and tags[end] == "NOUN" and positions[end] == positions[end-1]+1:
                    following.setdefault(term, Counter())[words[end]] += 1
                if start >= 2 and words[start-2] == words[start] and tags[start-1] == "ADP":
                    echo[term] += 1
    rejected = {}
    for term, info in stats.items():
        if " " not in term:
            continue
        next_word, n = max(following.get(term, {}).items(), key=lambda x:x[1], default=("",0))
        if n >= .8*info["tf"] or echo[term] >= .8*info["tf"]:
            rejected[term] = dict(total=info["tf"], following=next_word, count=n, repeated=echo[term])
    return rejected


def main():
    if (MODEL_DIR / "agriculture/gen5.1").exists():
        raise FileExistsError("Gen 5.1 already exists")
    parent = json.loads((corpus.selection_dir("agriculture","clean-gen005") / "manifest.json").read_text())
    prior = json.loads((MODEL_DIR / "agriculture/gen5/run.json").read_text())
    if prior["selection_digest"] != corpus.digest(parent):
        raise ValueError("Gen 5 manifest changed")
    source = corpus.selection_dir("agriculture", NAME)
    folder = expand.ROOT / NAME
    for path in (source, folder):
        path.mkdir(exist_ok=True)
    members = json.loads((expand.ROOT / "clean-gen005/members.json").read_text())
    if sorted(members) != parent["ids"]:
        raise ValueError("Gen 5 membership mismatch")
    corpus.save_json(folder / "members.json", members)
    prepare(parent, source, folder)
    flags = ["--corpus", "agriculture", "--selection", NAME, "--run-id", "gen5.1", "--phrases"]
    for key,value in prior["settings"].items():
        if key not in ("sg","hs"):
            flags.extend(["--"+key.replace("_","-"), str(value)])
    expand.trainer.train(expand.trainer.parse_args(flags))


if __name__ == "__main__":
    main()
