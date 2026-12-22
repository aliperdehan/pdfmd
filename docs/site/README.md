# docs/site: the pdfmd knowledge base (work in progress)

This folder holds the documentation that is being rebuilt as one source of truth, for people and for AI agents that use
pdfmd. It is a pdfmd parts book: `site.md` is the scaffold (front matter only) and `parts/` holds the pages, one Markdown
file per topic, in natural filename order. Build it with pdfmd itself:

```
pdfmd docs/site/site.md
```

(from a scratch copy; a build writes files next to its source).

- `GEMINI.md`: the rules of the writer, including the page format, the pins that make drift visible and how findings are filed.
- `QUEUE.md`: the work queue; the first row that is not done is the next unit.
- `SOURCES.tsv`: a snapshot of the headings of the existing documents, with line ranges, so a unit reads only what it needs.
- `_templates/`: the page templates (`reference`, `guide`, `recipe`).
- `examples/`: small input files and expected outputs that pages use.
- `local-writer/`: a note on the pages that a local model wrote first (how to tell them, what was checked, the known weak spots).

Until a page is marked `verified` in its front matter, the older documents (`README.md`, `docs/reference.md`,
`docs/recipes.md`, the guides and `docs/design/`) stay as they are and remain the shipped text.
