"""Measure support on exactly the sequences seen by Word2Vec."""
from collections import Counter

import corpus
import phrases


def support(manifest, dictionary):
    counts, documents, peak = Counter(), Counter(), Counter()
    for row in corpus.rows(manifest, ["words", "pos", "surfaces"]):
        local = Counter()
        for words, tags, raw in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            local.update(phrases.merge(words, tags, raw, dictionary) if dictionary else words)
        counts.update(local)
        documents.update(local.keys())
        for key, n in local.items():
            peak[key] = max(peak[key], n)
    return counts, documents, peak


def thresholds(manifest):
    if manifest["corpus"] == "agriculture" and manifest["settings"].get("format_version", 0) >= 6:
        return 10, min(3, manifest["counts"]["kept"])
    return 5, 1


def supported_phrases(manifest, stats):
    """Restore component words when longer matches consume a phrase's evidence."""
    dictionary = {term: info["spelling"] for term, info in stats.items() if " " in term}
    counts, documents, _ = support(manifest, dictionary)
    return {term: spelling for term, spelling in dictionary.items()
            if phrases.supported(counts[term.replace(" ", "_")],
                                documents[term.replace(" ", "_")],
                                bool(stats[term]["titles"]))}
