# Work queue

Rules are in `GEMINI.md`. "start" or "continue" means: take the first row that is not `done`, do that one unit, commit,
stop. A row has a status (`todo`, `doing`, `done`), an id, a unit and what to deliver. Add rows below the last one; never
reorder rows that are `done`.

| Status | Id | Unit | Deliverable |
|---|---|---|---|
| todo | U1 | Outline | Read `SOURCES.tsv` (every heading of the old documents with its line range) and `docs/design/INDEX.md`. Write `docs/site/OUTLINE.md`: the areas (folders under `parts/`, numbered in steps of 10), the pages in each (title, type, the permanent id, which old sections feed it by file and line range, which code to read), and the order. Cover every feature the old documents describe; say where something has no home. No page prose in this unit. Then append one row per page to this queue (U2 onward), uncovered options and the least understood areas last. |
| todo | U2 | Pilot page | The first page of the outline that you consider simplest and most used (probably install), end to end: read its sources, run its commands in the scratch environment, read the code it describes, write the page from the template with pins, add the examples it needs, file findings. This row exists to prove the template and the commit flow. STOP after it: the author reads the page before the next unit. |
