"""Reviewed labels for the frozen Gen 4 evaluation. Never rewrite model rows."""

SPELLINGS = {
    "fece": "feces", "faece": "feces", "faeces": "feces",
    "phosphoru": "phosphorus", "molasse": "molasses",
    "mechanised": "mechanized", "mechanisation": "mechanization",
}
CONCEPTS = {"aquaponic": "aquaponics", "hydroponic": "hydroponics",
            "aeroponic": "aeroponics"}
ACTIONS = {"plough", "sow", "reap", "harvest", "irrigate", "plant", "graze",
           "shear", "milk", "fertilize", "pollinate", "prune", "weed", "thresh"}


def label(key):
    if key.endswith("_PROPN"):
        return key
    parts = key.lower().replace("_", " ").split()
    if len(parts) == 1:
        return CONCEPTS.get(parts[0], SPELLINGS.get(parts[0], parts[0]))
    if parts == ["aquaponics", "system"]:
        return "aquaponic system"
    return " ".join(SPELLINGS.get(part, part) for part in parts)


def representatives(keys):
    """Prefer exact spelling, otherwise the first (frequency-ordered) row."""
    result = {}
    for key in keys:
        if key.endswith("_PROPN"):
            continue
        name = label(key)
        if name not in result or key == name.replace(" ", "_"):
            result[name] = key
    return result


def noun(key, pos):
    counts = pos.get(key)
    return not key.endswith("_PROPN") and ("_" in key or bool(
        counts and counts["noun"] >= 0.7 * counts["total"]))
