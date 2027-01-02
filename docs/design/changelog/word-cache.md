# Reuse the page of a Word document

Commits: `12174ff7`, `f8f48345`.

In Live view settings choose automatic pages after a pause, a limit
of 0 to 4096 MiB (128 by default), or Clear Word previews. Zero keeps
no previews. Archives always wait for an explicit request.

Word pages use a private cache outside the build results. Changing
the file or LibreOffice version makes a fresh preview. Clearing the
cache prevents a pending render in this server from refilling it.

Windows tests covered reuse, invalidation and clearing during a render.
Layout with an installed LibreOffice remains unchecked.
