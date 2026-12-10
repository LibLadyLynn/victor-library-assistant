"""Read, index, and search public-facing fields in a library catalog."""
import csv
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = {
    "title": ("title",),
    "author": ("author",),
    "call_number": ("call number", "call #"),
    "location": ("location", "shelf location"),
    "format": ("format", "type", "material type"),
    "status": ("status",),
    "series": ("series",),
    "isbn": ("isbn",),
}
DISPLAY_STATUSES = {"in": "In", "out": "Out"}
FORMAT_PREFIX = re.compile(r"^\d+:\s*")
ARTICLES = {"a", "an", "the"}
MODIFIERS = {
    "dvd": "dvd", "dvds": "dvd", "audiobook": "audio", "audiobooks": "audio",
    "hardcover": "hardcover",
}
BOILERPLATE = (
    r"^(?:(?:can|could|would) you )?(?:do you have|where (?:is|are|can i find)|"
    r"show me|look up|search for|find(?: me)?|have you got|i(?: am|'m) looking for)\s+"
)


def clean(value):
    """Make catalog text safe to display in a terminal, including bad CSV rows."""
    return " ".join("".join(c if c.isprintable() else " " for c in (value or "")).split())


def words(value):
    text = unicodedata.normalize("NFKD", value.casefold())
    return re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c)))


def normalize_isbn(value):
    return re.sub(r"[-\s]", "", value).upper()


def read_catalog(path):
    with open(path, encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        headers = {clean(name).casefold().replace("_", " "): name
                   for name in reader.fieldnames or []}
        if "title" not in headers:
            raise ValueError("CSV needs a Title column.")
        columns = {key: next((headers[a] for a in aliases if a in headers), None)
                   for key, aliases in FIELDS.items()}
        for row in reader:
            visibility = [clean(row.get(headers.get(k))).casefold()
                          for k in ("biblio status", "material status")]
            if any(value and value != "active" for value in visibility):
                continue
            item = {key: clean(row.get(col)) if col else "" for key, col in columns.items()}
            if not item["title"]:
                continue
            item["format"] = FORMAT_PREFIX.sub("", item["format"])
            item["status"] = DISPLAY_STATUSES.get(item["status"].casefold(), "")
            yield item


def format_matches(item, modifier):
    fmt = words(item["format"])
    if modifier == "audio":
        return any(w in fmt for w in ("audio", "audiobook", "audiobooks", "cd"))
    return modifier in fmt


class Catalog:
    def __init__(self, items):
        self.items = items
        self.title_tokens = []
        self.term_index = defaultdict(set)
        self.isbn_index = defaultdict(set)
        for i, item in enumerate(items):
            title = words(item["title"])
            self.title_tokens.append(title)
            for key in ("title", "author", "series", "call_number", "format"):
                for word in words(item[key]):
                    self.term_index[word].add(i)
            for isbn in re.findall(r"\b(?:97[89][\d -]{10,24}|[\d][\d -]{8,18}[\dXx])\b",
                                   item["isbn"]):
                normalized = normalize_isbn(isbn)
                if re.fullmatch(r"(?:97[89]\d{10}|\d{9}[\dX])", normalized):
                    self.isbn_index[normalized].add(i)

    def search(self, query, limit=5):
        query = re.sub(BOILERPLATE, "", query.strip(), flags=re.IGNORECASE)
        isbn = normalize_isbn(re.sub(r"^isbn(?:-1[03])?[:\s]+", "", query, flags=re.I))
        if re.fullmatch(r"(?:97[89]\d{10}|\d{9}[\dX])", isbn):
            return [self.items[i] for i in sorted(self.isbn_index.get(isbn, ()))[:limit]]
        raw = words(query)
        if not raw:
            return []
        # Preserve exact titles, including titles that happen to end in a format word.
        terms = [w for w in raw if w not in ARTICLES] or raw
        hits = set.intersection(*(self.term_index.get(w, set()) for w in terms))
        if len(raw) > 1 and raw[-1] in MODIFIERS:
            stripped = raw[:-1]
            base = [w for w in stripped if w not in ARTICLES] or stripped
            narrowed = set.intersection(*(self.term_index.get(w, set()) for w in base))
            exact = {i for i in hits if self.title_tokens[i] == raw}
            hits = exact | {i for i in narrowed if format_matches(self.items[i], MODIFIERS[raw[-1]])}
            terms = base
        def rank(i):
            title = self.title_tokens[i]
            title_without_articles = [w for w in title if w not in ARTICLES]
            return (title != raw, title_without_articles != terms,
                    title_without_articles[:len(terms)] != terms,
                    -len(set(terms) & set(title)), self.items[i]["title"].casefold(), i)
        return [self.items[i] for i in sorted(hits, key=rank)[:limit]]
