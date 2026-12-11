"""Victor's conversational interface for a local catalog snapshot."""
import argparse
import re
from pathlib import Path

from ask import general_answer, load_snapshot
from catalog import ROOT, clean

HELLO = re.compile(r"^(?:hi|hello|hey|howdy|good (?:morning|afternoon|evening))(?: there| victor| partner)?[!. ]*$", re.I)
THANKS = re.compile(r"^(?:thanks|thank you|thanks so much|ty)(?: victor)?[!. ]*$", re.I)
FIND = re.compile(
    r"^(?:do you (?:have|carry)|have you got|(?:can|could|would) you (?:help me )?(?:find|look up|show me)|"
    r"where (?:can i find|would i find|is|are)|i(?:'m| am) (?:looking for|trying to find)|"
    r"i(?:'d| would) like(?: to (?:find|borrow|read|check out))?|show me|find(?: me)?|look up|search for)\s+", re.I)
BY = re.compile(r"^(?:any(?:thing| books?| audiobooks?| novels?| dvds?)?|some (?:books?|novels?)|books?|novels?|audiobooks?)\s+(?:written\s+)?by\s+", re.I)
LOCAL = re.compile(r"\b(?:hours|opening time|closing time|open today|close today|open on|close on|parking|what time (?:do you|does the library))\b", re.I)
GENERAL = re.compile(r"^(?:what (?:is|are|does|do)|how (?:do|can|does|is|many|long)|why|who|when|tell me about|can i|could i|do libraries|does a library)\b", re.I)


def lookup(catalog, raw):
    q = clean(raw).strip(" ?!.\"")
    if not q:
        return [], False
    # Try the untouched search first so the words of real titles are preserved.
    matches = catalog.search(q)
    if matches:
        return matches, True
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
    if phrase != q:
        matches = catalog.search(phrase.strip(" \""))
    return matches, requested


def describe(items, label):
    prefix = f"I found this in the {label}:" if len(items) == 1 else f"Here are the closest matches in the {label}:"
    rows = [prefix]
    for item in items:
        location = ", ".join(filter(None, (item["location"], item["call_number"])))
        who = f" by {item['author']}" if item["author"] else ""
        fmt = f" ({item['format']})" if item["format"] else ""
        shelf = f". Look in {location}" if location else ""
        rows.append(f"  {item['title']}{who}{fmt}{shelf}.")
    rows.append("Check the live catalog or ask staff for current availability.")
    return "\n".join(rows)


class Victor:
    def __init__(self, catalog, label, enable_general):
        self.catalog, self.label, self.enable_general = catalog, label, enable_general
        self.last_items = []

    def general(self, question):
        if not self.enable_general:
            return "I'm in catalog-only mode. Ask me for a title, author, or ISBN."
        return general_answer(question)

    def reply(self, q):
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
        found, requested = lookup(self.catalog, q)
        if found:
            self.last_items = found
            return describe(found, self.label)
        if not requested and (GENERAL.search(q) or "interlibrary loan" in q.casefold()):
            return self.general(q)
        return f"I didn't find a match in the {self.label}. Do you have a title, author, or ISBN I can try?"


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
