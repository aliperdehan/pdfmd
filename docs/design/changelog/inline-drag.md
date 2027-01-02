# Inline editing with the mouse and arrow keys

Commits: `43b63033`.

The trial opened a rendered paragraph on mouse-down, removing the text under
the pointer before a drag could select it. A drag now tints the blocks it
crosses and opens them on release, with the selection in the original
Markdown. A click still opens the word under the pointer. When a click or
vertical step changes the height of a block, the editor compensates after
CodeMirror measures the new lines, as far as the scroll range allows.

Tests: in headless Edge on Windows with Pandoc, `tests/inline-browser.cjs`
first caught the paragraph opening during a drag, then the caret moving away
from the click and the following paragraph jumping when an equation closed.
Forward, backward and multi-block drags now pass. Both equation checks stayed
within three CSS pixels in a long document.

Not verified with touch, input methods, screen readers, WebKit, WebView2,
dragging beyond the viewport or pictures that load after the selection moves.
