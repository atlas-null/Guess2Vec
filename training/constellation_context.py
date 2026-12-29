"""Rebuild sentence, paragraph and article association on the frozen game vocabulary."""
import importlib
import json
import sqlite3
from collections import defaultdict
import numpy as np
import spacy
from scipy.sparse import csr_matrix

import corpus
import phrases
from config import MODEL_DIR, DATA_DIR, EXPORT_DIR
from offline_index import INDEX, read_articles
from scoring_benchmark import association
from spelling import canonical

OUT = DATA_DIR / "agriculture/constellation/experiments"
BUNDLE = MODEL_DIR / "agriculture/hybrid-5.1"
tokenizer = importlib.import_module("03_tokenize")


def scores(units, size, mystery):
    indices, pointers = [], [0]
    for unit in units:
        indices.extend(unit)
        pointers.append(len(indices))
    binary = csr_matrix((np.ones(len(indices), dtype=float), indices, pointers), shape=(len(units),size))
    joint = (binary[:,mystery].T @ binary).toarray()
    freq = np.asarray(binary.sum(axis=0)).ravel()
    expected = np.outer(freq[mystery],freq)/len(units)
    return association(joint,expected)


def paragraph_units(record, text, nlp, dictionary, ids, sentences):
    # Match retained sentences in order. Gaps from deduplication are skipped.
    tokens, blocks = [], []
    block = 0
    for t in nlp.make_doc(text):
        if t.is_alpha and not tokenizer.acronym(t):
            tokens.append(t.lower_)
            blocks.append(block)
        block += t.text_with_ws.count("\n")
    cursor = 0
    paragraphs = defaultdict(set)
    for words,tags,raw in zip(record["words"],record["pos"],record["surfaces"],strict=True):
        surface = list(filter(bool,raw))
        while tokens[cursor:cursor+len(words)] != surface:
            cursor += 1
            if cursor >= len(tokens):
                raise ValueError((record["id"], surface[:5]))
        merged = phrases.merge(words,tags,raw,dictionary)
        unit = set()
        for word in merged:
            length = len(word.removesuffix("_PROPN").split("_"))
            for offset in range(length):
                paragraphs[blocks[cursor+offset]]
            if word in ids:
                unit.add(ids[word])
                if blocks[cursor] == blocks[cursor+length-1]:
                    paragraphs[blocks[cursor]].add(ids[word])
            cursor += length
        for word, paragraph in zip(words,blocks[cursor-len(words):cursor],strict=True):
            if word in ids:
                unit.add(ids[word])
                paragraphs[paragraph].add(ids[word])
        sentences.append(unit)
    return list(paragraphs.values())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    game = json.loads((EXPORT_DIR / "words.json").read_text())
    ids = {k:i for i,k in enumerate(game["keys"])}
    aliases = json.loads((BUNDLE / "meta.json").read_text())["aliases"]
    manifest = json.loads((corpus.selection_dir("agriculture","clean-gen005-1") / "manifest.json").read_text())
    dictionary = {canonical(k.replace(" ","_"),aliases).replace("_"," ") for k in
                  json.loads((BUNDLE / "model/phrases.json").read_text())}
    db = sqlite3.connect(INDEX.as_uri()+"?mode=ro",uri=True)
    locations = [db.execute("SELECT shard,rg,pos FROM pages WHERE id=?",(key,)).fetchone()
                 for key in manifest["ids"]]
    texts = {a["id"]:tokenizer.clean(a["text"]) for a in read_articles(locations)}
    print("Snapshot loaded", len(texts), flush=True)
    nlp = spacy.load("en_core_web_sm",exclude=["ner","parser"])
    sentences, paragraphs, articles = [], [], []
    for row in corpus.rows(dict(manifest,spellings=aliases),["words","pos","surfaces"]):
        start = len(sentences)
        paragraphs.extend(paragraph_units(row,texts[row["id"]],nlp,dictionary,ids,sentences))
        articles.append(set().union(*sentences[start:]))
    for name, units in [("sentence",sentences),("paragraph",paragraphs),("article",articles)]:
        print(name,len(units),flush=True)
        scores(units,len(ids),game["mystery"]).astype("<f4").tofile(OUT / (name+".bin"))


if __name__=="__main__":
    main()
