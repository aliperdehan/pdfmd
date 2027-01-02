# Windows taskbar and Explorer

Commits: `4519ca11`.

The four taskbar tasks open a new text, the PDF picker, Convert Files
or the PDF table. The installer offers Merge with Colophon for PDFs,
off by default. A separate listener collects Explorer's individual
launches. A normal single PDF still goes to the reader. A mixed
selection still goes to Convert.

Windows shell tests covered launch routing and collecting selections.
Setup compiled with a substitute payload. Installed Explorer and taskbar
behaviour still need a manual check.
