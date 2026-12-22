"""Clean extracted Wikipedia prose. Apply article filters only for training."""
import html
import re

LINK = re.compile(r"\[(?:https?://|www\.)[^\s\]]+(?:[ \t]+([^\]\n]*))?\]", re.I)
URL = re.compile(r"\b(?:https?://|www\.)[^\s<>\[\]]+", re.I)
CITATION = re.compile(r"\[(?:\d+(?:\s*[,–-]\s*\d+)*|citation needed)\]", re.I)
ANCHOR = re.compile(r"</?a\b[^>]*>", re.I)
REFERENCE = re.compile(r"<ref\b[^>]*?/>|<ref\b[^>]*>.*?</ref\s*>", re.I | re.S)
END_SECTION = re.compile(
    r"^[ \t]*(?:={2,}[ \t]*)?(?:see also|references|external links|bibliography|"
    r"further reading|notes and references|references and notes|works cited)"
    r"[ \t]*(?:={2,})?[ \t]*$", re.I | re.M
)
LIST_PREFIXES = ("list of ", "lists of ", "timeline of ", "timelines of ", "index of ")


def clean(text):
    """Preserve prose, including names, casing and paragraph breaks."""
    text = html.unescape(text).replace("\r\n", "\n").replace("\r", "\n")
    text = REFERENCE.sub("", text)
    end = END_SECTION.search(text)
    if end:
        text = text[:end.start()]
    text = ANCHOR.sub("", text)
    text = LINK.sub(r"\1", text)
    text = CITATION.sub("", text)
    text = URL.sub(lambda m: m[0][len(m[0].rstrip(".,!?;:")):], text)
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r" +([.,!?;:])", r"\1", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def exclusion_reason(title, text, min_words=100):
    """Structural heuristics for cleaned articles, independent of subject."""
    title = title.strip().casefold()
    if not text:
        return "empty"
    if title.endswith("(disambiguation)") or re.search(
        r"\b(?:may|can) (?:also )?refer to\s*:", text.split("\n", 1)[0], re.I
    ):
        return "disambiguation"
    if title.startswith(LIST_PREFIXES):
        return "list_or_index"
    if len(text.split()) < min_words:
        return "short"
    return None


def clean_articles(articles, *, counts, min_words=100):
    """Stream selected records, updating a caller-supplied collections.Counter."""
    for article in articles:
        text = clean(article["text"])
        reason = exclusion_reason(article["title"], text, min_words)
        counts[reason or "kept"] += 1
        if reason is None:
            yield {**article, "text": text}
