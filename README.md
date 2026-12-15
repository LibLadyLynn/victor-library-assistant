# Victor: a local library catalog assistant

Victor is a small-library project by Kristie Feguer, a Michigan librarian. He helps find catalog records and shelf locations, with a little cowboy charm.

## Try the fictional Northwind Library System

You need Python 3.10 or newer. The demo has 208 invented holdings across Central, Harbor Branch, and Pine Hill Branch. Some titles are real; branches, copies, formats, and locations are illustrative. This is not a real library export.

```sh
python ingest.py examples/northwind-catalog.csv --output mock-brain.json
python victor_chat.py --catalog mock-brain.json --label "Northwind mock catalog"
```

Try “Do you have anything by Jane Austen?”, “Pride and Prejudice audiobook”, or “Where is it?” You can also try a single title word or combine a title fragment, author, and format. Victor labels partial matches, asks for another clue when needed, and does not infer cover colors. The snapshot does not show live availability.

## Try Tabletop Victor

After building the mock snapshot above, run `python tabletop.py` and open `http://127.0.0.1:8765` on the same computer. Typing works without a microphone. The **Read reply aloud** button uses a local English voice if the browser has one. For a first physical build, use the laptop or a spare display, the built-in speaker, and a cardboard frame around the display, without blocking its vents. No motors, camera, or always-listening microphone.

## Use your own catalog privately

Run `python ingest.py path/to/your-export.csv` and then `python victor_chat.py`. For straight search without a conversational prompt, use `python ask.py` or `python ask.py --query "The Frozen River"`.

Use a patron-facing export only. Never include borrower, checkout history, staff, or other private records. Keep real exports and generated snapshots local. Git ignore rules do not remove previously committed files. Check results in the live catalog before relying on them.

Optional general Q&A: start local Ollama with `llama3.2:3b` installed and pass `--enable-general` to `victor_chat.py`. General replies are AI-generated and can be wrong. Catalog results come from the snapshot, not the model. Tabletop runs in catalog-only mode.

Run the catalog tests with `python -m unittest discover -s tests -v`.

### Before public kiosk use

Keep general AI disabled by default. Victor does not save search prompts; it retains a short search topic in memory so a format follow-up can work. Type `reset` between sessions and clear the terminal scrollback (typed input can still be visible there). Before public use, verify the OS and optional Ollama logs, disable any analytics, review outbound network access, and make sure the catalog export contains only public bibliographic fields. Victor does not handle patron account questions. Review the Michigan Library Privacy Act's [definitions](https://legislature.mi.gov/Laws/MCL?objectName=MCL-397-602) and [disclosure requirements](https://www.legislature.mi.gov/Laws/MCL?objectName=mcl-397-603) with library leadership. These code controls do not establish legal compliance.
