Blind test set: real assignments and worksheets that nobody tunes against.

Put 5-10 real documents here (`.txt` of pasted text, or photos), in layouts and
courses that differ from each other and from `real_test/`. Do not show their
content to anyone working on the rules, the prompts or the data generator, and
never use them in `data_gen/`.

To score them, from the project folder:

    .\venv\Scripts\python.exe -m evaluation.run prepare --real-dir evaluation\blind_test

then run the notebook on the new `evaluation\work\bundle.zip`, save its answers
as `evaluation\work\responses_<name>.jsonl`, and run

    .\venv\Scripts\python.exe -m evaluation.run report --name <name> --zero-shot

Share only the printed summary and `report_<name>.json` (per document: file
name, worksheet or brief, number of chunks, number passing). Do not share the
review sheet: it quotes the documents.
