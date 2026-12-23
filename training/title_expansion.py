"""One-hop, evidence-based title expansion over the local SQLite index."""
from collections import defaultdict
import math
import re

from spacy.lang.en.stop_words import STOP_WORDS

BAD_TITLE = re.compile(r"\d|\b(?:list|disambiguation|timeline|film|album|song|surname|nickname)\b", re.I)


def modifier_count(word, context):
    # Titles and seed sentences may use related grammatical forms.
    variants = {"domestic": ("domesticated", "domestication"),
                "agricultural": ("agriculture",),
                "irrigated": ("irrigation",),
                "cultivated": ("cultivation",)}
    return context.get(word, 0) + sum(context.get(w, 0) for w in variants.get(word, ()))


def discover(db, sources, windows, exact, members, domain, *, limit, per_term=15):
    """Require a complete noun or phrase plus independently supported modifiers."""
    aliases = {}
    for term, info in sorted(sources.items(), key=lambda pair: pair[1]["priority"]):
        for name in (term, info["spelling"]):
            if len(name) >= 3 and name not in STOP_WORDS:
                aliases[name] = term

    # Read the covering index sequentially instead of a LIKE scan per noun.
    pool = defaultdict(list)
    query = "SELECT id,term FROM pages WHERE instr(term,' ') > 0"
    for key, title in db.execute(query):
        words = title.split()
        if len(words) not in (2, 3) or str(key) in members or str(key) in exact:
            continue
        if not any(w in aliases for w in words) and not (len(words)==3 and (" ".join(words[:2]) in aliases or " ".join(words[1:]) in aliases)):
            continue
        for size in range(1, len(words)):
            for i in range(len(words)-size+1):
                term = aliases.get(" ".join(words[i:i+size]))
                if not term:
                    continue
                modifiers = words[:i] + words[i+size:]
                if any(w in STOP_WORDS or len(w) < 3 for w in modifiers):
                    continue
                context = windows.get(term, {})
                hits = [modifier_count(w, context) for w in modifiers]
                if not all(n or domain.match(w) for w,n in zip(modifiers, hits)):
                    continue
                support = sum(math.log1p(n) + 2*bool(domain.match(w) or w in {"domestic", "cultivated", "irrigated"})
                              for w,n in zip(modifiers, hits))/len(modifiers)
                score = sources[term]["priority"] + .10*min(5, support) + .06*(size-1)
                pool[term].append((score, key, support))

    picks = {}
    for term, options in pool.items():
        used = 0
        for score, key, support in sorted(options, reverse=True):
            title, = db.execute("SELECT title FROM pages WHERE id=?", (key,)).fetchone()
            if BAD_TITLE.search(title):
                continue
            page = str(key)
            if page not in picks or picks[page][0] < score:
                picks[page] = (score, dict(sources[term], title=title, discovery="expanded",
                                           title_support=round(support, 4)))
            used += 1
            if used >= per_term:
                break
    ordered = sorted(picks, key=lambda k: (-picks[k][0], k))
    return {key: picks[key][1] for key in ordered[:limit]}
