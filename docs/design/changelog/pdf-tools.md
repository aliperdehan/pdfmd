# Six tools for an original PDF

Commits: `b148306c`, `5473e0bf`.

In Convert, PDF, More, choose the original even if its pages will
not open. When qpdf is missing, More points to Programs on Windows.

Convert uses qpdf for compression, repair, Fast Web View, adding and
removing passwords and flattening notes. Each action makes a copy.
A reader password cannot remove an owner's protection. Passwords
travel to qpdf through a pipe. Flattening is refused when comments
or form fields could disappear. It is never a way to redact text.

Windows tests and Edge covered both missing and available qpdf.
The six actions needed a whole-file route even for locked inputs.
Other operating systems and a wider set of damaged files remain untried.
