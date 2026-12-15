import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ask import load_snapshot
from ingest import build_snapshot

ROOT = Path(__file__).resolve().parents[1]
CSV = ("Shelf Location,Call #,Title,Material #,Author,Type,Biblio Status,Material Status,Status,ISBN,Notes\n"
       "Stacks,FIC THA,The Frozen River,123,Ariel Lawhon,2: Adult Fiction,Active,Active,In,9780593312070,Private note\n"
       "Media,DVD FRO,Frozen,456,,11: DVD,Active,Active,Out,,\n"
       "Hidden,PENDING,Unreleased title,789,,2: Adult Fiction,Pending,Active,Pending,,\n"
       "Audiobooks,CD LAW,The Frozen River,789,Ariel Lawhon,8: Book on CD,Active,Active,Problem,,\n")


class CatalogTests(unittest.TestCase):
    def setUp(self):
        case = tempfile.TemporaryDirectory()
        self.addCleanup(case.cleanup)
        self.source = Path(case.name) / "test.csv"
        self.snapshot = Path(case.name) / "snapshot.json"
        self.source.write_text(CSV, encoding="utf-8-sig")
        self.count = build_snapshot(self.source, self.snapshot)
        self.catalog = load_snapshot(self.snapshot)

    def test_real_headers_and_display(self):
        hit = self.catalog.search("Do you have The Frozen River?")[0]
        self.assertEqual((hit["title"], hit["location"], hit["call_number"]),
                         ("The Frozen River", "Stacks", "FIC THA"))
        data = self.snapshot.read_text(encoding="utf-8")
        self.assertNotIn("Private note", data)
        self.assertNotIn("Material #", data)
        self.assertEqual(self.count, 3)

    def test_formats_and_author(self):
        self.assertEqual(self.catalog.search("Frozen DVD")[0]["location"], "Media")
        self.assertEqual(self.catalog.search("The Frozen River audiobook")[0]["location"], "Audiobooks")
        self.assertEqual(len(self.catalog.search("Ariel Lawhon")), 2)

    def test_isbn_misses_and_pending(self):
        self.assertEqual(self.catalog.search("ISBN: 978-0-593-31207-0")[0]["location"], "Stacks")
        self.assertEqual(self.catalog.search("Unreleased title"), [])
        self.assertEqual(self.catalog.search("unmatched sentence"), [])

    def test_failed_rebuild_preserves_previous_snapshot(self):
        before = self.snapshot.read_bytes()
        self.source.write_text("Not a title\nNot a book\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            build_snapshot(self.source, self.snapshot)
        self.assertEqual(before, self.snapshot.read_bytes())

    def test_cli_returns_records_and_warns_about_live_status(self):
        result = subprocess.run([sys.executable, str(ROOT / "ask.py"), "--catalog",
                                 str(self.snapshot), "--query", "Frozen DVD"],
                                text=True, capture_output=True, check=True)
        self.assertIn("Shelf: Media", result.stdout)
        self.assertIn("At export: Out", result.stdout)
        self.assertIn("current availability", result.stdout)

    def test_conversational_launcher_clues(self):
        run = subprocess.run(
            [sys.executable, str(ROOT / "victor_chat.py"), "--catalog", str(self.snapshot)],
            input=("Do we have the frozen river\nfrozen\nblue cover\n"
                   "blue cover, frozen river Paris\n"
                   "I think it was something with river and Lawhon audiobook\nquit\n"),
            text=True, capture_output=True, check=True,
        )
        _, holdings, options, color_only, partial, mixed, _ = run.stdout.split("You: ")
        self.assertIn("FIC THA", holdings)
        self.assertIn("CD LAW", holdings)
        self.assertNotIn("DVD FRO", holdings)
        self.assertIn("DVD FRO", options)
        self.assertIn("CD LAW", options)
        self.assertIn("catalog doesn’t have cover-color data", color_only)
        self.assertIn("Do you remember", color_only)
        self.assertIn("some of your clues", partial)
        self.assertIn("CD LAW", partial)
        self.assertIn("CD LAW", mixed)
        self.assertNotIn("FIC THA", mixed)

    def test_format_followup_and_fresh_browse(self):
        self.source.write_text(CSV + (
            "Media,DVD MIN,A Minecraft Movie,901,,11: DVD,Active,Active,In,,\n"
            "Stacks,FIC MIN,Minecraft worlds,902,,2: Adult Fiction,Active,Active,In,,\n"
            "Stacks,SCI 001,What to know about rocks,903,,2: Adult Fiction,Active,Active,In,,\n"
        ), encoding="utf-8")
        build_snapshot(self.source, self.snapshot)
        run = subprocess.run(
            [sys.executable, str(ROOT / "victor_chat.py"), "--catalog", str(self.snapshot)],
            input="What dvd do you have?\nWhat about minecraft?\nWhat dvd do you have?\nAll DVDs\nquit\n",
            text=True, capture_output=True, check=True,
        )
        _, browse, topic, narrowed, all_dvds, _ = run.stdout.split("You: ")
        self.assertIn("DVD FRO", browse)
        self.assertIn("DVD MIN", browse)
        self.assertNotIn("FIC MIN", browse)
        self.assertIn("DVD MIN", topic)
        self.assertIn("FIC MIN", topic)
        self.assertNotIn("SCI 001", topic)
        self.assertIn("DVD MIN", narrowed)
        self.assertNotIn("DVD FRO", narrowed)
        self.assertNotIn("FIC MIN", narrowed)
        self.assertIn("in general", narrowed)
        self.assertIn("DVD FRO", all_dvds)

    def test_private_account_does_not_call_model(self):
        from unittest.mock import patch
        from victor_chat import Victor
        victor = Victor(self.catalog, "test snapshot", True)
        with patch("victor_chat.general_answer", side_effect=AssertionError("model called")):
            for query in ("What is my checkout history?", "/ask my card number is 123456789",
                          "email me at canary@example.org"):
                result = victor.reply(query)
                self.assertIn("official library account page", result)
                self.assertNotIn("123456789", result)
                self.assertNotIn("canary@example.org", result)

    def test_old_snapshot_requires_rebuild(self):
        self.snapshot.write_text(json.dumps([{"text": "old"}]), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ingest"):
            load_snapshot(self.snapshot)


if __name__ == "__main__":
    unittest.main()
