# Inline editing with Find, outside changes and folded sections

Commits: `04e63a9d`, `a5fc4c0a`, `926dd4a4`, `78ce7782`.

The rendered blocks covered search highlights and lines changed by another
program. Find now opens matching blocks as source, so the marks, selection
and replacements all refer to the same Markdown. Closing Find restores the
rendered blocks outside the selection. Changes on disk keep their source
and review controls until settled.

The arrow keys could enter a folded section and open it by accident. The
editor now leaves that step to CodeMirror. Selecting a match inside a fold
still reveals it. The fold and review controls remain available without line
numbers. Inline editing is still off by default.

Tests: in headless Edge on Windows with Pandoc, `tests/inline-browser.cjs`
first showed one of four highlights, a missing changed line and a fold that
opened on Down. It now passes, including Find inside a fold, Replace All
and undo, reviewing a real file change and keeping a conflicting local edit.
The web, setup and documentation checks ran 145 tests with 16 skips and no
failures. The wider Windows run spanned several revisions and had failures
in 31 modules. It was not a clean run of this branch.

Not verified in WebView2 or WebKit, with screen readers or input methods,
or with concurrent edits in large folded documents.
