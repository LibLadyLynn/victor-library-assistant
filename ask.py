"""Victor's terminal interface. Catalog results never pass through a language model."""
import argparse
import json
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from catalog import Catalog, FIELDS, ROOT, clean

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
GENERAL_PROMPT = (
    "You are Victor, an AI library assistant with a friendly, light cowboy voice. "
    "Answer general library questions briefly. Say when you are unsure. "
    "Do not invent local hours, policy, library holdings, or item availability. "
    "Refer those questions to staff or the live catalog. In an emergency, advise "
    "the patron to contact local emergency services or alert library staff."
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def general_answer(query):
    data = json.dumps({"model": "llama3.2:3b", "system": GENERAL_PROMPT,
                       "prompt": query, "stream": False, "options": {"num_predict": 200}})
    opener = build_opener(ProxyHandler({}), NoRedirect())
    req = Request(OLLAMA_URL, data=data.encode(), headers={"Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=30) as response:
            answer = clean(json.load(response).get("response"))
            if answer:
                return answer
    except (URLError, OSError, ValueError):
        pass
    return "General Q&A is unavailable. Check that local Ollama is running and llama3.2:3b is installed."


def load_snapshot(path):
    with path.open(encoding="utf-8") as source:
        snapshot = json.load(source)
    if (not isinstance(snapshot, dict) or snapshot.get("version") != 1
            or not isinstance(snapshot.get("items"), list)):
        raise ValueError("Snapshot format changed; run python ingest.py again.")
    for item in snapshot["items"]:
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) for k in FIELDS):
            raise ValueError("Invalid catalog entry; rebuild the snapshot with python ingest.py.")
    return Catalog(snapshot["items"])


def print_matches(catalog, query):
    matches, certainty, cover_clue = catalog.discover(query)
    if cover_clue:
        print("Victor: This catalog export doesn't include cover colors, so I can't verify that clue.")
    if not matches:
        print("Victor: I couldn't find a match from those clues. Do you remember a word from the title, part of the author's name, or what it was about?")
        return
    if certainty == "partial":
        print("Victor: These match some of your keywords, but I'm not sure they're the one you mean.")
    elif certainty == "clues" or len({item["title"].casefold() for item in matches}) > 1:
        print("Victor: Here are a few possibilities. Do any of these look right?")
    elif len(matches) > 1:
        print("Victor: I found more than one catalog record for that title.")
    else:
        print("Victor: I found this in the catalog.")
    for item in matches:
        headline = f"- {item['title']}"
        if item["author"]:
            headline += f" ({item['author']})"
        print(headline)
        details = [f"{label}: {item[key]}" for key, label in
                   (("format", "Format"), ("call_number", "Call number"),
                    ("location", "Shelf"), ("status", "At export")) if item[key]]
        if details:
            print("  " + " | ".join(details))
    if cover_clue or certainty == "partial":
        print("Do you remember another title word or part of the author's name?")
    print("Check the live catalog or ask staff for current availability.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "victor_brain.json")
    parser.add_argument("--query", help="Run one catalog search and exit")
    parser.add_argument("--enable-general", action="store_true",
                        help="Enable optional /ask through local Ollama")
    args = parser.parse_args()
    try:
        catalog = load_snapshot(args.catalog)
    except (OSError, ValueError) as exc:
        print(f"Victor could not open the catalog: {exc}\nRun python ingest.py first.", file=sys.stderr)
        return 1
    if args.query is not None:
        print_matches(catalog, args.query)
        return 0
    print("Howdy, partner! Tell me a title, author, call number, ISBN, or a few words you remember. Type quit to leave.")
    if args.enable_general:
        print("Start with /ask for general library questions. Please don't enter personal information.")
    while True:
        try:
            query = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSee ya later.")
            return 0
        if query.casefold() in {"quit", "bye", "exit"}:
            print("See ya later.")
            return 0
        if not query:
            continue
        if query.split(maxsplit=1)[0].casefold() == "/ask":
            question = query[4:].strip()
            if not args.enable_general:
                print("Victor: General Q&A is off. Catalog search still works.")
            elif question:
                print("Victor:", general_answer(question))
            else:
                print("Victor: Add a question after /ask.")
        else:
            print_matches(catalog, query)


if __name__ == "__main__":
    raise SystemExit(main())
