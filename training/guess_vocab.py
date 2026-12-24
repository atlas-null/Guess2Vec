"""Guess vocabulary rules shared by puzzle review and game export.

Reviewer rules (2026-12-22):
1. Phrases of 3+ words are not guesses. Reduce them to their last two words
   when that phrase is playable (fructose_corn_syrup -> corn_syrup), otherwise
   drop them.
2. Merge redundant guesses into the simplest form:
   - drop descriptive (adjective-like) leading modifiers: important_pollinator
     -> pollinator. A modifier is descriptive when spaCy tagged it a noun less
     than half the time. Noun modifiers stay (dairy_farm, crop_rotation).
   - "-ing" forms merge into their noun: milking -> milk.
   - plurals merge into their singular when it is playable (hybrid-5.1 keeps
     both): biofuels -> biofuel, agrochemicals -> agrochemical. For a phrase
     the last word is checked: chicken_feeds -> chicken_feed.
   Chains apply: automatic_milking -> milking -> milk.
   - hand-picked duplicates in MERGE_INTO (honeybee -> honey_bee, irrigate ->
     irrigation).
A merged key becomes an accepted alias of its canonical guess.
"""

# Keys whose merge changes the meaning. They stay as their own guesses.
NO_MERGE = {
    "shearing", "open_source", "short_ton", "social_justice", "drain_field",
    "prairie_strip",
}


# Hand-picked duplicates (2026-12-23 agriculture filter): key -> the guess it merges into.
MERGE_INTO = {
    "honeybee": "honey_bee", "groundcover": "ground_cover", "lifecycle": "life_cycle",
    "grape_vine": "grapevine", "mollusc": "mollusk", "mycorrhizae": "mycorrhiza",
    "mycorrhizal_fungus": "mycorrhiza", "fishmeal": "fish_meal", "oxen": "ox",
    "nutrient_cycling": "nutrient_cycle", "salination": "salinization", "faba": "fava",
    "emmer_wheat": "emmer", "tilling": "tillage", "irrigate": "irrigation",
    "pollinate": "pollination", "larval": "larva", "insecticidal": "insecticide",
}


class GuessVocab:
    def __init__(self, wv, pos_counts, noun_ratio=0.7, allowed=None):
        """wv: anything supporting `key in wv` (a gensim KeyedVectors or a set).
        allowed: optional set of keys the model release marks as eligible
        answers. When given it replaces the noun-ratio rule (hybrid-4.1 allows
        a few farm verbs such as graze and sow on purpose)."""
        self.wv = wv
        self.pos = pos_counts
        self.noun_ratio = noun_ratio
        self.allowed = allowed
        self._canon = {}

    def playable(self, key):
        if key.endswith("_PROPN"):
            return False
        if self.allowed is not None:
            return key in self.allowed
        if "_" in key:
            return True
        c = self.pos.get(key)
        return bool(c and c["noun"] >= self.noun_ratio * c["total"])

    def _ok(self, key):
        return key in self.wv and self.playable(key)

    def descriptive(self, token):
        c = self.pos.get(token)
        return bool(c) and c["noun"] < 0.5 * c["total"]

    def ing_stem(self, word):
        if not word.endswith("ing") or len(word) < 6:
            return None
        base = word[:-3]
        options = [base, base + "e"]
        if len(base) > 2 and base[-1] == base[-2]:
            options.append(base[:-1])
        return next((s for s in options if self._ok(s)), None)

    def singular(self, word):
        """Singular form of a plural word when that form is playable (biofuels -> biofuel)."""
        if len(word) < 4 or word.endswith(("ss", "us", "is")) or not word.endswith("s"):
            return None
        options = []
        if word.endswith("ies"):
            options.append(word[:-3] + "y")
        if word.endswith("es"):
            options.append(word[:-2])
        options.append(word[:-1])
        return next((s for s in options if self._ok(s)), None)

    def canon(self, key):
        """Canonical guess for a playable key, or None if the key is dropped."""
        if key in self._canon:
            return self._canon[key]
        result = key
        toks = key.split("_")
        if key in NO_MERGE:
            pass
        elif key in MERGE_INTO and self._ok(MERGE_INTO[key]):
            result = self.canon(MERGE_INTO[key])
        elif len(toks) >= 3:
            short = "_".join(toks[-2:])
            result = self.canon(short) if self._ok(short) else None
        elif (single := self.singular(toks[-1])) and self._ok(short := "_".join(toks[:-1] + [single])):
            result = self.canon(short)
        elif len(toks) == 2:
            if self.descriptive(toks[0]):
                if self._ok(toks[1]):
                    result = self.canon(toks[1])
                elif (stem := self.ing_stem(toks[1])):
                    result = self.canon(stem)
        elif (stem := self.ing_stem(key)):
            result = self.canon(stem)
        self._canon[key] = result
        return result
