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
    r"^(?:(?:can|could|would) you )?(?:do (?:you|we) have|where (?:is|are|can i find)|"
    r"is there|can i (?:get|borrow|check out)|show me|look up|search for|find(?: me)?|have you got|i(?: am|'m) looking for)\s+"
)

COVER_CLUE = re.compile(
    r"\b(?P<color>light |dark )?(?:red|blue|green|yellow|black|white|purple|pink|orange|"
    r"brown|gr[ae]y|gold|silver|teal|multicolou?red)(?:[- ]covered|\s+(?:book\s+)?cover)\b"
    r"|\bcover\s+(?:(?:was|is|looks?)\s+)?(?:light |dark )?(?:red|blue|green|yellow|black|"
    r"white|purple|pink|orange|brown|gr[ae]y|gold|silver|teal|multicolou?red)\b", re.I,
)
CLUE_FILLER = re.compile(
    r"\b(?:i (?:think|remember)|it (?:was|had|has|might be)|something (?:about|with|like)|"
    r"(?:word|words) in (?:the |its )?title|(?:the |its )title (?:is|was|had)|"
    r"(?:book|novel) (?:by|called|about|with)|(?:in|at) (?:the |our )?library|please)\b", re.I,
)
CLUE_STOP = ARTICLES | {"and", "or", "by", "with", "about", "of", "in", "on", "it", "its",
                         "was", "is", "has", "had", "title", "called", "named", "i", "what", "how", "do", "does", "have", "you", "we", "carry", "other", "any", "some", "also", "more", "available", "got"}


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
    if modifier in {"dvd", "hardcover"}:
        return modifier in fmt
    key = base_format_key(item["format"])
    if modifier == "graphic novel":
        return key == modifier or key.endswith(" graphic novel")
    return key == modifier


def format_key(label):
    key = " ".join(words(label))
    aliases = {
        "dvds": "dvd", "board games": "board game", "stem kits": "stem kit",
        "magazines": "magazine", "board books": "board book", "headphones": "headphone",
        "juvenile dvds": "juvenile dvd", "kindle": "kindle e reader", "audiobook": "audio", "audiobooks": "audio",
        "audio books": "audio", "audio book": "audio", "book on cd": "audio",
        "books on cd": "audio", "cd audiobook": "audio", "cd audiobooks": "audio",
        "ebooks": "ebook", "e books": "ebook", "e book": "ebook",
        "graphic novels": "graphic novel", "large print books": "large print",
        "music cds": "music cd",
    }
    return aliases.get(key, key)


def base_format_key(label):
    normalized = " ".join(words(label))
    return format_key(normalized[4:] if normalized.startswith("new ") else normalized)


class Catalog:
    def __init__(self, items):
        self.items = items
        self.format_keys = {base_format_key(item["format"]) for item in items if item["format"]}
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

    def browse_format(self, modifier, limit=5, new_shelf=False):
        return sorted((item for item in self.items if format_matches(item, modifier)
                       and (not new_shelf or (words(item["location"])[:1] == ["new"]
                            and format_key(" ".join(words(item["location"])[1:])) == modifier))),
                      key=lambda item: item["title"].casefold())[:limit]

    def discover(self, query, limit=5):
        """Return ranked catalog records and how much of the query they matched."""
        query = re.sub(BOILERPLATE, "", query.strip(), flags=re.I)
        query = re.sub(r"\s+(?:in|at) (?:the |our )?library[?.! ]*$|,?\s+please[?.! ]*$", "", query, flags=re.I)
        query = re.sub(r"^(?:what|how) about\s+", "", query, flags=re.I)
        exact = self.search(query, limit)
        if exact:
            return exact, "direct", False

        searchable, cover_count = COVER_CLUE.subn(" ", query)
        searchable = CLUE_FILLER.sub(" ", searchable)
        raw = [w for w in words(searchable) if w not in CLUE_STOP]
        fmt = MODIFIERS.get(raw[-1]) if len(raw) > 1 else None
        terms = list(dict.fromkeys(raw[:-1] if fmt else raw))
        if not terms or not set(terms).difference({"book", "novel", "cover", "audiobook", "dvd"}):
            return [], "none", bool(cover_count)

        # Score exact-token evidence only. Incomplete guesses are labeled, never
        # presented as identified titles. An explicit format is still honored.
        hits = defaultdict(int)
        title_hits = defaultdict(int)
        for term in terms:
            for i in self.term_index.get(term, ()):
                hits[i] += 1
                title_hits[i] += term in self.title_tokens[i]
        if fmt:
            hits = {i: count for i, count in hits.items() if format_matches(self.items[i], fmt)}
        if not hits:
            return [], "none", bool(cover_count)
        best = max(hits.values())
        results = sorted((i for i, count in hits.items() if count == best),
                         key=lambda i: (-title_hits[i], self.items[i]["title"].casefold(), i))
        return [self.items[i] for i in results[:limit]], ("clues" if best == len(terms) else "partial"), bool(cover_count)
