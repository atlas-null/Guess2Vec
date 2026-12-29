"""Publish three cumulative General 1 selections using shared merged checkpoints."""
import hashlib
import os
from collections import Counter

import corpus
import tokenize_general as tg
from config import TOKENIZED_DIR
from general1_parts import (DEST, CACHE, PARENT, SIMPLE, load, checkpoints,
                            read_rows, compress, write_batch)
from prepare_tatoeba import signature


def filtered(row, seen, fixes, restore):
    keep = []
    for i,tokens in enumerate(row["original"]):
        key = hashlib.sha256(signature(tokens).encode()).digest()
        if key in seen:
            continue
        seen.add(key)
        keep.append(i)
        if fixes is not None:
            words = row["words"][i]
            for j,(key,tag,raw) in enumerate(zip(words,row["pos"][i],filter(bool,row["surfaces"][i]),strict=True)):
                words[j] = tg.repaired(raw,raw if key in restore else key,tag,fixes)
    for k in tg.COLUMNS[2:]:
        row[k]=[row[k][i] for i in keep]
    return row


def additions(parent, dictionary, dest=DEST):
    cache = dest/"merged"
    seen = {hashlib.sha256(signature(sent).encode()).digest()
            for row in corpus.rows(parent,["original"]) for sent in row["original"]}
    fixes = {(s,k):v for s,k,v in parent["settings"]["repairs"]}
    restore = set(load(tg.DEST/"restore.json"))
    simple = load(SIMPLE/"manifest.json")
    parts = {}
    for group,paths in [("wiki",checkpoints("wiki") + (checkpoints("wiki",dest) if dest!=DEST else [])),
                        ("simple",[TOKENIZED_DIR/corpus.digest(simple["settings"])/p
                                   for p in simple["parts"] if p.startswith("simple-")])]:
        if group=="simple":
            for path in checkpoints("coco"):
                for row in read_rows(path,["original"]):
                    seen.update(hashlib.sha256(signature(sent).encode()).digest() for sent in row["original"])
        parts[group] = []
        removed = 0
        for i,path in enumerate(paths):
            batch = []
            for row in read_rows(path,tg.COLUMNS[2:]):
                n=len(row["words"])
                filtered(row,seen,fixes if group=="wiki" else None,restore)
                removed += n-len(row["words"])
                if row["words"]:
                    batch.append(compress(row,dictionary))
                elif group=="wiki":
                    raise ValueError(f"Empty Wikipedia article {row['id']}")
            if batch:
                parts[group].append(write_batch(f"{group}-{i}",batch,cache))
        print(group,"removed sentences",removed,flush=True)
    corpus.save_json(dest/"additional.json",parts)
    return parts


def interleave(groups):
    return [name for _,_,name in sorted(((i+.5)/len(parts),g,name)
            for g,parts in enumerate(groups) for i,name in enumerate(parts))]


def summarize(parts, cache=CACHE):
    freq, docs, counts = Counter(),Counter(),Counter()
    ids=[]
    for part in parts:
        for row in read_rows(cache/part,["words","paragraphs"]):
            ids.append(row["id"])
            terms = [w for sent in row["words"] for w in sent]
            freq.update(terms)
            docs.update(set(terms))
            counts["sentences"]+=len(row["words"])
            counts["paragraphs"]+=len(set(row["paragraphs"]))
    counts.update(tokens=freq.total(),kept=len(ids))
    return dict(freq=freq,docs=docs,counts=counts,ids=ids)


def main(generation=DEST):
    cache = generation/"merged"
    cache.mkdir(exist_ok=True)
    parent = load(PARENT/"manifest.json")
    dictionary = load(PARENT/"phrases.json")
    parts = load(DEST/"existing.json")
    if generation != DEST:
        for paths in parts.values():
            for path in paths:
                if not (cache/path).exists():
                    os.link(CACHE/path,cache/path)
    parts.update(additions(parent,dictionary,generation))
    stats = {g:summarize(paths,cache) for g,paths in parts.items()}
    if set(stats["single"]["ids"])!=set(stats["double"]["ids"]):
        raise ValueError("Caption group mismatch")
    if set(stats["pilot"]["ids"]+stats["wiki"]["ids"])!=set(int(x) for x in (generation/"ids.txt").read_text().split()):
        raise ValueError("Wrong Wikipedia sample")
    print({k:v["counts"] for k,v in stats.items()},flush=True)
    hashes = {p:hashlib.sha256((cache/p).read_bytes()).hexdigest() for paths in parts.values() for p in paths}
    for variant,groups in [("a",["pilot","wiki","single"]),("b",["pilot","wiki","double"]),
                           ("c",["pilot","wiki","double","simple"])]:
        name=generation.name+variant
        dest=corpus.selection_dir("general",name)
        dest.mkdir(exist_ok=True)
        ordered=interleave([parts[g] for g in groups])
        counts, freq, docs = (sum((stats[g][field] for g in groups),Counter())
                              for field in ["counts","freq","docs"])
        ids = [i for g in groups for i in stats[g]["ids"]]
        if len(ids)!=len(set(ids)):
            raise ValueError("Duplicate documents")
        settings=dict(format_version=9,premerged=True,association="merged_only",
                      parent=corpus.digest(parent),selection=load(generation/"summary.json")["ids_sha256"],
                      dictionary=corpus.digest(dictionary),support=parent["settings"]["support"],
                      checkpoints=corpus.digest([(p,hashes[p]) for p in ordered]))
        folder=TOKENIZED_DIR/corpus.digest(settings)
        folder.mkdir(exist_ok=True)
        for p in ordered:
            if not (folder/p).exists():
                os.link(cache/p,folder/p)
            elif hashlib.sha256((folder/p).read_bytes()).hexdigest()!=hashes[p]:
                raise ValueError("Checkpoint mismatch")
        manifest=dict(corpus="general",selection=name,settings=settings,parts=ordered,ids=ids,counts=counts)
        support={k:[n,docs[k]] for k,n in freq.items() if n>=10 and docs[k]>=3}
        summary=dict(merged=freq.total(),vocabulary=len(support),phrases=len(dictionary),
                     digest=corpus.digest([manifest,dictionary]),sources={g:stats[g]["counts"] for g in groups})
        for key,obj in [("phrases",dictionary),("support",support),("summary",summary),("manifest",manifest)]:
            corpus.save_json(dest/(key+".json"),obj)
        print(name,summary,flush=True)


if __name__=="__main__":
    main()
