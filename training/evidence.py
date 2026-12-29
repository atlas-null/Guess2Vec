"""Measure support on exactly the sequences seen by Word2Vec."""
from collections import Counter

import corpus
import phrases


def support(manifest, dictionary):
    counts, documents, peak = Counter(), Counter(), Counter()
    merged = manifest.get("settings", {}).get("premerged", False)
    if merged and dictionary is not None and corpus.digest(dictionary) != manifest["settings"]["dictionary"]:
        raise ValueError("Cannot change the dictionary for premerged tokens")
    fields = ["words"] if merged else ["words","pos","surfaces"]
    for row in corpus.rows(manifest, fields):
        local = Counter()
        for i,words in enumerate(row["words"]):
            if dictionary and not merged:
                words = phrases.merge(words,row["pos"][i],row["surfaces"][i],dictionary)
            local.update(words)
        counts.update(local)
        documents.update(local.keys())
        for key, n in local.items():
            peak[key] = max(peak[key], n)
    return counts, documents, peak


def thresholds(manifest):
    if manifest["corpus"] == "general" and "support" in manifest.get("settings", {}):
        policy = manifest["settings"]["support"]
        return policy["occurrences"], policy["documents"]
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
