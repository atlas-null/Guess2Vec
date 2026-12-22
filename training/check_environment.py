"""Offline smoke check for the Guess2Vec training environment."""

import datasets
import huggingface_hub
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import requests
import spacy
import umap
from gensim.models import Word2Vec
from sklearn.decomposition import PCA


def main():
    nlp = spacy.load("en_core_web_sm", disable=["parser", "ner"])
    nlp.add_pipe("sentencizer")
    doc = nlp("Farmers harvest crops. Farmers grow wheat.")
    sentences = [[t.lemma_.lower() for t in s if t.is_alpha] for s in doc.sents]
    if len(sentences) != 2 or not any(t.lemma_.lower() == "farmer" and t.pos_ == "NOUN" for t in doc):
        raise RuntimeError("Check English sentence splitting, tagging and lemmatization")

    buffer = pa.BufferOutputStream()
    pq.write_table(pa.table({"tokens": sentences}), buffer, compression="zstd")
    rows = pq.read_table(pa.BufferReader(buffer.getvalue()))["tokens"].to_pylist()
    if rows != sentences:
        raise RuntimeError("Parquet round trip failed")

    model = Word2Vec(rows, min_count=1, vector_size=8, workers=1, sg=1, seed=42)
    projected = PCA(n_components=2).fit_transform(model.wv.vectors)
    if not np.isfinite(projected).all():
        raise RuntimeError("Invalid projected vectors")
    print("Training environment OK. Imports, English NLP, Parquet, Word2Vec and PCA passed.")


if __name__ == "__main__":
    main()
