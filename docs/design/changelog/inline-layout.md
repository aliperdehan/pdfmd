# Inline Editing in View and Settings

Commits: `1be878ea`, `810ec4dc`.

Inline editing needed a browser storage key and shared the Editor Only layout.
View now offers Inline Editing on its own with CodeMirror. The layout is
remembered. Editor and Result stays the default and Editor Only always shows
the source. Switching to the plain text box first leaves Inline Editing.

Settings > Live view > Markdown shown in Inline Editing offers Whole paragraph
(the default) and Only around the cursor. Changing the choice updates the open
paragraph without changing the selection or editing the file.

Tests: the Windows browser check with Pandoc and headless Edge first found no
View command and then found it still available to the plain editor. It now
passes through the actual menu and settings, including a reload, both styles
and all three earlier stages. The menu checks caught the changed keyboard
order. The page checks now wait for the simulated print response instead of
assuming it arrives within 40 milliseconds. Web, setup, documentation and
both page sizes passed together (146 tests including 16 skips).

Not verified in the native Windows and Mac menus or with accessibility tools.
