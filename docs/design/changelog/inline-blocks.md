# Colophon inline editing trial

Commits: `7608bac5`, `c62edcae`.

The editor could show a result beside the source but could not show the two in
one pane. An experiment in Editor Only uses the live view's sanitised blocks
and their source lines. The selection opens a whole block, or one list item.
An open equation keeps its result underneath. The file, selection and undo
history belong to the same CodeMirror document throughout.

Off by default. For the trial set the browser storage key `app.inlineEditing`
to `true` and reload. All marks of the open paragraph show dimmed unless
`app.inlineMarks` holds the JSON string `"cursor"`. There is no menu entry yet.

Tests: in headless Edge on Windows with Pandoc, `tests/inline-browser.cjs`
first found no inline paragraph, then the wrong font and missing generated
notes. It now passes, including clicks, typing, undo, every line in both
directions, lists, equations, tables, front matter and both styles. The web,
setup and documentation consistency checks passed with 16 skips. A separate
build of the editor matched byte for byte.

Dragging from rendered text and scroll anchoring remain for the next step.
Find, outside changes and folding need their own checks. Not verified with
input methods, touch, screen readers, right-to-left text, WebView2 or WebKit.
