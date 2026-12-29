"""Expand the pilot with reserved titles and subject-specific recurring noun phrases."""
import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing

import corpus
import phrases
import select_general as pilot
from offline_index import INDEX, normalize

DEST = pilot.OUTPUT.parent / "general-gen001"


def frequencies(members, extra=()):
    from itertools import chain
    manifest = json.loads((corpus.selection_dir("general","general-gen000")/"manifest.json").read_text())
    subjects = {r["id"]:r["subject"] for r in members}
    df = defaultdict(Counter)
    for row in chain(corpus.rows(manifest,["words","pos","surfaces"]), extra):
        terms = set()
        for w,t,s in zip(row["words"],row["pos"],row["surfaces"],strict=True):
            terms.update(k for k,_,_,_ in phrases.spans(w,t,s))
        df[subjects[row["id"]]].update(terms)
    return df


def candidates(db, parent, seeds, df, limit=285):
    total = Counter()
    for counts in df.values():
        total.update(counts)
    original = {r["title"] for r in parent}
    reserved = [r for r in pilot.resolve(db,seeds) if r["id"] and r["title"] not in original
                and r["title"] not in seeds["exclude"]]
    used = original | set(seeds["exclude"]) | {r["title"] for r in reserved}
    result = []
    for subject in seeds["subjects"]:
        group = [dict(r,method="seed reserve") for r in reserved if r["subject"]==subject]
        scores = {term:n*n/(total[term]+12)*(6 if " " in term else 1) for term,n in df[subject].items()
                  if n>=2 and len(term)>=3 and term.capitalize() not in used
                  and n==max(other.get(term,0) for other in df.values())}
        for term in sorted(scores,key=lambda t:(-scores[t],t)):
            title = term.capitalize()
            page = db.execute("SELECT id,shard,rg,pos FROM pages WHERE term=? AND title=? ORDER BY id",
                              (normalize(title),title)).fetchone()
            if not page:
                continue
            group.append(dict(subject=subject,concept=term,title=title,id=page[0],location=page[1:],
                              method="subject document frequency",tags=[],subject_df=df[subject][term],
                              total_df=total[term]))
            if len(group)>=limit:
                break
        for i,r in enumerate(group,1):
            result.append(dict(r,rank=i))
    return result


def main(dest=DEST, source=pilot.OUTPUT, quota=125, limit=285, extra=()):
    dest.mkdir(exist_ok=True)
    base = json.loads((source/"members.json").read_text())
    seeds = json.loads(pilot.SEEDS.read_text())
    parent = base["members"]
    df = frequencies(parent, extra)
    with closing(sqlite3.connect(INDEX.as_uri()+"?mode=ro",uri=True)) as db:
        rows = candidates(db,parent,seeds,df,limit)
    print(Counter(r["subject"] for r in rows),flush=True)
    path = dest/"inspected.json"
    details = {}
    if path.exists():
        details = {r["id"]:{k:r[k] for k in ["words","opening","exclusion","fingerprint"]}
                   for r in json.loads(path.read_text())}
    details.update(pilot.inspect_articles([r for r in rows if r["id"] not in details]))
    corpus.save_json(dest/"inspected.json", [dict(r,**details[r["id"]]) for r in rows])
    select(dest,source,quota)


REJECT = set("""Bracket Match Fan Title Court Oval Lap Boy Money Attempt Meeting Popularity
Exhibition Delta Occupation Bachelor Wear Figure Creator Brass Grade Pupil Log Shop Site Premise
Century Evening Wealth Celebrity Council Plan Pleasure Requirement Public Duty Idea Reform
Capacity Federation Goal Endurance Address Deck Show Club Exercise Round Company Series
Family Value Date Code Event Prize Success Level Size Form Male Group""".split())


def select(dest=DEST,source=pilot.OUTPUT,quota=125):
    rows = json.loads((dest/"inspected.json").read_text())
    base = json.loads((source/"members.json").read_text())
    members = base["members"]
    ids = {r["id"] for r in members}
    texts = {r["fingerprint"] for r in members}
    counts = Counter(r["subject"] for r in members)
    for r in rows:
        reason = r["exclusion"]
        if not reason:
            if r["id"] in ids or r["fingerprint"] in texts:
                reason="duplicate"
            elif r["title"] in REJECT or re.search(r"refers? to:|disambiguation|may stand for",r["opening"],re.I):
                reason="ambiguous or weak topic match"
            elif r["words"]>5500:
                reason="long"
            elif re.search(r"\b(?:may|can|could|might) (?:also )?(?:mean:|be:|refer to)|several meanings",r["opening"],re.I):
                reason="ambiguous"
            elif counts[r["subject"]]>=quota:
                reason="reserve"
            else:
                reason="added"
                counts[r["subject"]]+=1
                members.append(r)
                ids.add(r["id"])
                texts.add(r["fingerprint"])
        r["reason"]=reason
    print(counts,flush=True)
    if len(counts)!=20 or set(counts.values())!={quota}:
        raise ValueError("Subject shortfall")
    order="".join(str(r["id"])+"\n" for r in members)
    (dest/"ids.txt").write_text(order)
    provenance=dict(revision=base["revision"],config=base["config"],parent=base["ids_sha256"],
                    ids_sha256=pilot.digest(order),seed_sha256=pilot.digest(pilot.SEEDS.read_text()))
    corpus.save_json(dest/"members.json",dict(**provenance,members=members))
    corpus.save_json(dest/"summary.json",dict(**provenance,**pilot.stats(members),
        subjects={s:pilot.stats([r for r in members if r["subject"]==s]) for s in counts}))
    with (dest/"review.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=sorted(set().union(*(r.keys() for r in rows))))
        writer.writeheader()
        writer.writerows(rows)


if __name__=="__main__":
    main()
