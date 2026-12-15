"""Victor's conversational interface for a local catalog snapshot."""
import argparse
import re
from pathlib import Path

from ask import general_answer, load_snapshot
from catalog import MODIFIERS, ROOT, clean, format_key, format_matches

HELLO = re.compile(r"^(?:hi|hello|hey|howdy|good (?:morning|afternoon|evening))(?: there| victor| partner)?[!. ]*$", re.I)
THANKS = re.compile(r"^(?:thanks|thank you|thanks so much|ty)(?: victor)?[!. ]*$", re.I)
FIND = re.compile(
    r"^(?:do (?:you|we) (?:have|carry)|have you got|(?:can|could|would) you (?:help me )?(?:find|look up|show me)|"
    r"where (?:can i find|would i find|is|are)|i(?:'m| am) (?:looking for|trying to find)|"
    r"i(?:'d| would) like(?: to (?:find|borrow|read|check out))?|show me|find(?: me)?|look up|search for)\s+", re.I)
BY = re.compile(r"^(?:any(?:thing| books?| audiobooks?| novels?| dvds?)?|some (?:books?|novels?)|books?|novels?|audiobooks?)\s+(?:written\s+)?by\s+", re.I)
LOCAL = re.compile(r"\b(?:hours|opening time|closing time|open today|close today|open on|close on|parking|what time (?:do you|does the library))\b", re.I)
GENERAL = re.compile(r"^(?:what (?:is|are|does|do)|how (?:do|can|does|is|many|long)|why|who|when|tell me about|can i|could i|do libraries|does a library)\b", re.I)


FORMAT_QUESTION = re.compile(
    r"^(?:(?:what|which|any|more|other|all|browse)(?:\s+(?:other|more))?\s+)?"
    r"(?:on\s+)?(dvd|dvds|audiobook|audiobooks|hardcover)"
    r"(?:\s+(?:(?:do|have) (?:we|you)(?: have| got| carry)?|available|in general))?[?.! ]*$", re.I,
)


PRIVATE_INPUT = re.compile(
    r"\b(?:my|someone(?:'s| else(?:'s)?)|their|your)\s+(?:(?:library|borrowing|checkout)\s+)?"
    r"(?:account|card(?: number)?|pin|password|(?:checkout |borrowing )?history|loans?|holds?|fines?|overdue items?|records?)\b"
    r"|\b(?:library card|barcode|card number|pin|password)\s*(?:is|:|#)\s*\S+"
    r"|\b(?:\d[ -]?){8,}\d\b|\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", re.I,
)

FORMAT_IN_GENERAL = re.compile(r"^(?:the |that )?format in general[?.! ]*$", re.I)
MORE_ON_TOPIC = re.compile(r"^more on (?:that|this|the) topic[?.! ]*$", re.I)
BROWSE_REQUEST = re.compile(
    r"^(?:(?:please )?(?:give me|show me|list|browse|what|which)(?: a list of)?\s+|all\s+)?"
    r"(?:the |all |any )?(?P<new>new\s+)?(?P<label>.+?)(?:\s+(?P<broad>in general)|\s+do (?:you|we) have)?[?.! ]*$", re.I,
)


def lookup(catalog, raw):
    q = re.sub(r"^(?:what|how) about\s+", "", clean(raw), flags=re.I).strip(" ?!.\"")
    if not q:
        return [], False, "none", False
    # Try the untouched search first so the words of real titles are preserved.
    matches = catalog.search(q)
    if matches:
        return matches, True, "direct", False
    stripped = re.sub(r"^(?:hi|hey|howdy)[,!]?\s+", "", q, flags=re.I)
    phrase = FIND.sub("", stripped)
    requested = phrase != stripped
    phrase = re.sub(r"\s+(?:at (?:your|the) library|please|for me)$", "", phrase, flags=re.I)
    avail = re.fullmatch(r"is\s+(.+?)\s+(?:available|in stock|checked out)", phrase, re.I)
    if avail:
        phrase, requested = avail[1], True
    author = BY.sub("", phrase)
    if author != phrase:
        is_audio = "audiobook" in phrase.casefold().split(" by ", 1)[0]
        phrase = author + (" audiobook" if is_audio else "")
        requested = True
    fmt = re.fullmatch(r"(?:the )?(?:book|novel|title) (?:called|titled)\s+(.+)", phrase, re.I)
    if fmt:
        phrase = fmt[1]
    if not requested and (GENERAL.search(q) or "interlibrary loan" in q.casefold()):
        return [], False, "none", False
    matches, certainty, cover = catalog.discover(phrase.strip(" \""))
    return matches, requested, certainty, cover


def describe(items, label, certainty="direct", cover=False):
    prefix = f"I found this in the {label}:" if len(items) == 1 else f"Here are the closest matches in the {label}:"
    if certainty == "partial":
        prefix = "These match some of your clues, but they might not be the title you mean:"
    rows = ["The catalog doesn’t have cover-color data, so I can’t verify that clue."] if cover else []
    rows.append(prefix)
    for item in items:
        location = ", ".join(filter(None, (item["location"], item["call_number"])))
        who = f" by {item['author']}" if item["author"] else ""
        fmt = f" ({item['format']})" if item["format"] else ""
        shelf = f". Look in {location}" if location else ""
        rows.append(f"  {item['title']}{who}{fmt}{shelf}.")
    if cover or certainty == "partial":
        rows.append("Do you remember another title word or part of the author’s name?")
    elif len({item["title"].casefold() for item in items}) > 1:
        rows.append("Do any of those look right?")
    rows.append("Check the live catalog or ask staff for current availability.")
    return "\n".join(rows)


class Victor:
    def __init__(self, catalog, label, enable_general):
        self.catalog, self.label, self.enable_general = catalog, label, enable_general
        self.last_items = []
        self.last_topic = ''
        self.last_format = None

    def general(self, question):
        if not self.enable_general:
            return "I'm in catalog-only mode. Ask me for a title, author, or ISBN."
        return general_answer(question)

    def reply(self, q):
        if q.casefold().strip(" ?!.") in {"reset", "clear", "new search"}:
            self.last_topic = ""
            self.last_format = None
            self.last_items = []
            return "I’ve cleared the current search. What can I help you find?"
        if PRIVATE_INPUT.search(q) and not re.fullmatch(r"\s*ISBN(?:-1[03])?\s*:?\s*[0-9Xx -]+\s*", q, re.I):
            self.last_topic = ""
            self.last_format = None
            self.last_items = []
            return "I don’t handle private account information here. Use the official library account page or ask staff."
        if HELLO.fullmatch(q):
            return "Howdy! I'm Victor. What can I help you find today?"
        if THANKS.fullmatch(q):
            return "You're welcome. Anything else I can help you find?"
        if LOCAL.search(q):
            return "I don't have this library's current hours or other local details in this demo. The library website or front desk can confirm."
        if self.last_items and re.fullmatch(r"(?:where (?:is|would i find) (?:it|that)|what shelf is it on)[?!. ]*", q, re.I):
            return describe(self.last_items[:1], self.label)
        if q.casefold().startswith("/ask "):
            return self.general(q[5:].strip())
        q = re.sub(r"[, ]+please[?.! ]*$", "", q, flags=re.I)
        request = BROWSE_REQUEST.fullmatch(q)
        requested_format = format_key(request["label"]) if request else ""
        known_format = requested_format in self.catalog.format_keys or requested_format in {"audio", "dvd", "hardcover", "ebook", "large print", "graphic novel", "music cd"}
        if request and request["new"] and known_format:
            self.last_topic = ""
            self.last_format = requested_format
            items = self.catalog.browse_format(requested_format, new_shelf=True)
            self.last_items = items
            label = request["label"]
            if not items:
                return f"I didn’t find any {label} on a matching new shelf in this snapshot. You can ask for {label} in general."
            return "Here are some titles from the matching new shelf in the catalog snapshot:\n" + describe(items, self.label)
        if MORE_ON_TOPIC.fullmatch(q):
            if not self.last_topic:
                return "What topic or title should I look for?"
            items, certainty, _ = self.catalog.discover(self.last_topic)
            self.last_items = items
            if not items:
                return "I didn’t find any more matches for that topic in this snapshot."
            return "Here’s what I found on that topic across formats:\n" + describe(items, self.label, certainty)
        followup = FORMAT_QUESTION.fullmatch(q)
        format_in_general = FORMAT_IN_GENERAL.fullmatch(q)
        if followup or format_in_general or (known_format and request and not request["new"]):
            modifier = MODIFIERS[followup[1].casefold()] if followup else (self.last_format if format_in_general else requested_format)
            if not modifier:
                return "Which format would you like to browse: DVDs or audiobooks?"
            browse = bool(format_in_general) or q.casefold().startswith(("all ", "browse ")) or "in general" in q.casefold()
            self.last_format = modifier
            if self.last_topic and not browse:
                matches, certainty, _ = self.catalog.discover(self.last_topic, limit=len(self.catalog.items))
                items = [item for item in matches if format_matches(item, modifier)][:5]
                if items:
                    self.last_items = items
                    return "Here’s what I found on that topic in this format.\n" + describe(items, self.label, certainty) + "\nWant more on that topic or examples of that format in general?"
                return "I didn’t find that topic in this format in the catalog snapshot. Want to browse this format in general?"
            self.last_topic = ""
            items = self.catalog.browse_format(modifier)
            self.last_items = items
            if not items:
                return "I didn’t find any items in that format in the catalog snapshot."
            return "Here are some examples in that format.\n" + describe(items, self.label)
        found, requested, certainty, cover = lookup(self.catalog, q)
        if found:
            self.last_items = found
            topic = re.sub(r"^(?:what|how) about\s+", "", q, flags=re.I)
            self.last_topic = FIND.sub("", topic).strip(" ?!.")[:120]
            self.last_format = None
            return describe(found, self.label, certainty, cover)
        if not requested and (GENERAL.search(q) or "interlibrary loan" in q.casefold()):
            return self.general(q)
        prefix = "The catalog doesn’t have cover-color data, so I can’t verify that clue. " if cover else ""
        return prefix + f"I didn’t find a match in the {self.label}. Do you remember another title word, part of the author’s name, or what it was about?"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "victor_brain.json")
    parser.add_argument("--label", default="local catalog snapshot")
    parser.add_argument("--enable-general", action="store_true", help="Enable optional local Ollama Q&A")
    args = parser.parse_args()
    try:
        victor = Victor(load_snapshot(args.catalog), clean(args.label), args.enable_general)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Victor could not open the catalog: {exc}\nRun ingest.py first.\n")
    print("Howdy! I'm Victor. Ask me like you'd ask at the library desk.")
    print(f"Using the {victor.label}. This snapshot can't show live availability. Type quit to leave.")
    if args.enable_general:
        print("General answers are AI-generated. Please don't enter personal information.")
    try:
        while True:
            question = input("\nYou: ").strip()
            if question.casefold() in {"quit", "bye", "exit"}:
                break
            if question:
                print("Victor:", victor.reply(question), flush=True)
    except (EOFError, KeyboardInterrupt):
        pass
    print("See ya later.")


if __name__ == "__main__":
    main()
