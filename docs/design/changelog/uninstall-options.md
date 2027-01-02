# Choose what stays after uninstall on Windows

Commits: `3c37171d`.

Keep both is the default. Optional removal covers Colophon preferences
and verified program files in the usual folder. New ZIP installations
record each member's checksum while unpacking. Older program trees,
custom folders, changed files and recovery records stay. Silent removal
leaves both choices off. A pdfmd on PATH keeps the programs.

Windows tests covered what may be removed and what must stay.
The suite passed in an ASCII temporary folder. One folder preferences
test failed under a Cyrillic path. A real uninstall remains untried.
