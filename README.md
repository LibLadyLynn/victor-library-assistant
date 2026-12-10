# Victor: a local library catalog assistant

Victor is a small-library project by Kristie Feguer, a Michigan librarian. He helps patrons find catalog records and shelf locations, with a little cowboy charm.

## Try catalog search

You need Python 3.10 or newer and a catalog export. Catalog search runs locally without an AI model or extra Python packages.

1. Put your library's CSV beside the scripts and name it `catalog.csv`.
2. Run `python ingest.py` to build a searchable snapshot.
3. Run `python ask.py` and type a title, author, call number, or ISBN. Try adding `DVD` or `audiobook` to a title.

On Windows, you can double-click `setup.bat` and then `run_victor.bat`. On macOS or Linux, use `python3` if that is the name of your Python command. For one lookup: `python ask.py --query "The Frozen River"`.

No export handy? Try the example without overwriting your own snapshot: `python ingest.py examples/sample-catalog.csv --output sample-brain.json` then `python ask.py --catalog sample-brain.json --query Austen`.

Victor reads the actual catalog fields, including `Title`, `Call #`, `Shelf Location`, and `Type`. It shows matching records as written, not a model's guess. Availability is a snapshot from the CSV, not the live catalog. Rerun the importer after each export. If a record doesn't appear, try fewer words or check the live catalog with staff.

## Optional local AI

For general library questions, install and start Ollama, then run `ollama pull llama3.2:3b`. Start Victor with `python ask.py --enable-general` and type `/ask` followed by your question. Catalog searches still use the CSV; only questions explicitly entered with `/ask` go to Ollama on this computer. Answers can be wrong. Leave this mode off for a catalog-only station.

## Before a patron pilot

Use a public-facing export and keep the real CSV and the generated snapshot on your library's computer. Ignoring a file in Git does not remove one that has already been committed. The snapshot importer retains only catalog fields needed for search and display. Victor does not write a conversation history; the terminal can still show previous input, so reset the session between patrons. Check shelf locations, item formats and the library's accessibility and privacy requirements before using it on a public workstation.

Run the automated checks with `python -m unittest discover -s tests -v`.
