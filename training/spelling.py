"""Derive a spelling-normalized selection without editing cached tokens."""
import importlib
import json
import re

import corpus


def variants(pos):
    # Require both spellings in this corpus. Avoid broad substitutions like four -> for.
    rules = [
        (r"is(e|ed|er|ing|ation|able)$", r"iz\1"),
        (r"yse$", "yze"),
        (r"^(col|behavi|flav|lab|neighb|harb|od|parl|vap|vig|arm|endeav|fav|unfav|discol)our", r"\1or"),
        (r"^(cent|fib|(?:centi|kilo|milli)?met|lit)re$", r"\1er"),
        (r"^plough", "plow"),
        (r"^(def|lic)ence$", r"\1ense"),
        (r"^(labell|modell|levell)ing$", lambda m: m[1][:-1] + "ing"),
        (r"^faec", "fec"),
        (r"^anaemia$", "anemia"),
    ]
    result = {}
    for word in pos:
        if not word.isalpha():
            continue
        for pattern, replacement in rules:
            target = re.sub(pattern, replacement, word)
            if target != word and target in pos:
                result[word] = target
                break
    return result


def canonical(key, aliases):
    if key.endswith("_PROPN"):
        return key
    return "_".join(aliases.get(w, w) for w in key.split("_"))


def prepare():
    source = corpus.selection_dir("agriculture", "clean-gen004")
    manifest = json.loads((source / "manifest.json").read_text())
    pos = json.loads((source / "pos_counts.json").read_text())
    aliases = variants(pos)
    manifest.update(selection="spelling-gen004", spellings=aliases)
    folder = corpus.selection_dir("agriculture", manifest["selection"])
    folder.mkdir(exist_ok=True)
    path = folder / "manifest.json"
    if path.exists() and json.loads(path.read_text()).get("spellings") != aliases:
        raise ValueError("Spelling rules changed. Use a new selection.")
    phrases = json.loads((source / "phrases.json").read_text())
    dictionary = {}
    for term, raw in phrases.items():
        name = canonical(term.replace(" ", "_"), aliases).replace("_", " ")
        dictionary[name] = name
    corpus.save_json(folder / "phrases.json", dictionary)
    importlib.import_module("03_tokenize").summarize(manifest, folder)


if __name__ == "__main__":
    prepare()
