"""Mine contiguous noun phrases, retaining independent evidence per article."""
import math
from collections import Counter, defaultdict

from spacy.lang.en.stop_words import STOP_WORDS

import corpus


def spans(words, tags, surface):
    """Return lemma key, observed spelling and start/end offsets."""
    i = 0
    for j, text in enumerate(surface):
        if not text:
            continue
        if tags[i] == "NOUN" and words[i] not in STOP_WORDS:
            for length in (1, 2, 3):
                start = i + 1 - length
                raw = surface[j+1-length:j+1]
                if start < 0 or len(raw) != length or not all(raw):
                    break
                if words[start] in STOP_WORDS or any(t not in {"ADJ", "NOUN"} for t in tags[start:i]):
                    break
                yield " ".join(words[start:i+1]), " ".join(raw), start, i+1
        i += 1


GENERIC = frozenset("""
important other various different several many common major main large small
significant particular specific certain numerous wide high low new recent
""".split())


def supported(count, documents, titled):
    if titled:
        return count >= 10 and documents >= 4
    return count >= 20 and documents >= 8


def reliable(term, count, documents, pmi, titled):
    if term.split()[0] in GENERIC and not titled:
        return False
    return supported(count, documents, titled) and pmi >= (3 if titled else 6)


def discover(manifest, db):
    freq, df, unigram = Counter(), Counter(), Counter()
    variants = defaultdict(Counter)
    for row in corpus.rows(manifest, ["words", "pos", "surfaces"]):
        found = set()
        for words, tags, surface in zip(row["words"], row["pos"], row["surfaces"], strict=True):
            unigram.update(words)
            for term, raw, _, _ in spans(words, tags, surface):
                freq[term] += 1
                variants[term][raw] += 1
                found.add(term)
        df.update(found)
    stats = {}
    total = unigram.total()
    for term, n in freq.items():
        if n < 3 or df[term] < 2:
            continue
        words = term.split()
        titles = []
        for key in sorted({term, *variants[term]}):
            titles.extend(db.execute("SELECT id,title FROM pages WHERE term=? ORDER BY id", (key,)))
        # Pointwise mutual information per additional word, in bits.
        pmi = 0
        if len(words) > 1:
            pmi = (math.log2(n / total) -
                   sum(math.log2(unigram[w] / total) for w in words)) / (len(words)-1)
            if not reliable(term, n, df[term], pmi, bool(titles)):
                continue
        if titles or len(words) > 1 or df[term] >= 3:
            stats[term] = dict(tf=n, df=df[term], pmi=round(pmi, 3),
                               spelling=variants[term].most_common(1)[0][0], titles=titles)
    return stats


def merge(words, tags, surface, dictionary):
    matches = {}
    for term, _, start, end in spans(words, tags, surface):
        if end-start > 1 and term in dictionary:
            matches[start] = (term.replace(" ", "_"), end)
    i = 0
    result = []
    while i < len(words):
        token, i = matches.get(i, (words[i], i+1))
        result.append(token)
    return result


class PhraseSentences:
    def __init__(self, manifest, dictionary):
        self.manifest = manifest
        self.dictionary = dictionary

    def __iter__(self):
        if self.manifest.get("settings", {}).get("premerged"):
            if corpus.digest(self.dictionary) != self.manifest["settings"]["dictionary"]:
                raise ValueError("Premerged dictionary mismatch")
            yield from corpus.Sentences(self.manifest)
            return
        for row in corpus.rows(self.manifest, ["words", "pos", "surfaces"]):
            for sentence in zip(row["words"], row["pos"], row["surfaces"], strict=True):
                yield merge(*sentence, self.dictionary)
