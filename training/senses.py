"""Score article senses against observed usage, independently of seed relevance."""
from collections import Counter, defaultdict
import re

from sklearn.feature_extraction.text import TfidfVectorizer

import corpus
from phrases import spans


def contexts(manifest, terms):
    """Separate proper names from noun/phrase windows, never crossing sentences."""
    windows = defaultdict(Counter)
    names = defaultdict(Counter)
    for row in corpus.rows(manifest, ["words", "pos", "surfaces"]):
        for words, tags, surface in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            tokens = [word for word in surface if word]
            for term, _, start, end in spans(words, tags, surface):
                if term in terms:
                    windows[term].update(tokens[max(0, start-10):start] + tokens[end:end+10])
            for i, (word, tag) in enumerate(zip(words, tags, strict=True)):
                if tag == "PROPN" and word.removesuffix("_PROPN") in terms:
                    windows[word].update(tokens[max(0, i-10):i] + tokens[i+1:i+11])
                    for j in range(max(0, i-10), min(len(tags), i+11)):
                        if tags[j] == "PROPN" and words[j] != word:
                            names[word][tokens[j]] += 1
    # Nearby names are more specific evidence than shared subject vocabulary.
    for word, nearby in names.items():
        if len(nearby) >= 3:
            windows[word] = nearby
    return windows


def compare(candidates, documents, windows):
    """Use one IDF scale, with query words removed to avoid title self-matches."""
    keys = list(candidates)
    vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True)
    full = vectorizer.fit_transform(documents[k] for k in keys)
    lead = vectorizer.transform(documents[k][:1500] for k in keys)
    matrix = .6*lead + .4*full
    groups = defaultdict(list)
    for i, key in enumerate(keys):
        groups[candidates[key]["term"]].append(i)
    for term, indices in groups.items():
        for suffix, field in (("", "context"), ("_PROPN", "proper_context")):
            words = windows.get(term + suffix)
            if not words:
                continue
            ignore = set(term.split())
            ignore.update(re.findall(r"\w+", candidates[keys[indices[0]]].get("spelling", "").lower()))
            query = " ".join(w for w in words.elements() if w not in ignore)
            scores = (matrix[indices] @ vectorizer.transform([query]).T).toarray().ravel()
            for i, score in zip(indices, scores):
                record = candidates[keys[i]]
                record[field] = float(score)
                if not suffix:
                    record["best_context"] = float(max(scores))
                    record["sense_count"] = len(indices)
