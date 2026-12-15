"""Build Victor's local catalog snapshot using only patron-facing fields."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from catalog import ROOT, read_catalog


def build_snapshot(source, destination):
    if source.resolve() == destination.resolve():
        raise ValueError("The CSV and snapshot must be different files.")
    items = list(read_catalog(source))
    if not items:
        raise ValueError("No active, titled items found. Check the CSV export.")
    temp = destination.with_suffix(destination.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as output:
        json.dump({"version": 1, "indexed_at": datetime.now(timezone.utc).isoformat(),
                   "items": items}, output, ensure_ascii=False)
    temp.replace(destination)
    return len(items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path, default=ROOT / "catalog.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "victor_brain.json")
    args = parser.parse_args()
    try:
        count = build_snapshot(args.csv, args.output)
    except (OSError, ValueError) as exc:
        print(f"Could not build the catalog: {exc}", file=sys.stderr)
        return 1
    print(f"Victor indexed {count:,} items.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
