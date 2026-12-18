# STIX Two, the fallback copy

The five STIX Two files that `pdfmd --install fonts:stix` needs, kept here so that the installer has a place
to fetch them from when CTAN does not answer. `mirrors.ctan.org` sends every request to a different mirror
and some mirrors fail (an expired or incomplete certificate, a dead connection), so a download from it can
fail several times in a row. This folder is the second place pdfmd tries; the third is the copy that the
[nulabreport](https://github.com/aliperdehan/nulabreport) kit vendors (TrueType files, `vendor/fonts/`).

Nothing here is part of the pdfmd wheel and nothing reads it at run time: the installer fetches the files
from this repository over `raw.githubusercontent.com`, at a commit pinned in `lib/pdfmd_unicode/_catalog.py`,
and checks each file's git blob SHA-1 before keeping it.

The files are the upstream ones, byte for byte, out of `https://mirrors.ctan.org/fonts/stix2-otf.zip`
(SHA-256 `4a50d82ae4f1b10ae8b23ce8ad0a636ed6790ffc9ca3647639141b0ca213455f`, STIX Two 2.12). They are under the SIL
Open Font License 1.1 (`OFL.txt`, with `AUTHORS.txt` and `CONTRIBUTORS.txt` as upstream ships them). The
upstream project is <https://github.com/stipub/stixfonts>; it publishes no OpenType files itself, which is why
the catalogue's first choice is the CTAN archive.

| file | bytes | SHA-256 |
|---|---|---|
| `STIXTwoText-Regular.otf` | 292268 | `df7466d8cd44a4e376d14f28af7aff5e25d77f475aa2164988360db07db96966` |
| `STIXTwoText-Italic.otf` | 308500 | `0f124a2036164b5901e596a7e58caa3811f759251415fcaa23acb76edd63636a` |
| `STIXTwoText-Bold.otf` | 296140 | `3465fca932b801fec1b241cc9561ac082d22d86e400b68fd2395636316781133` |
| `STIXTwoText-BoldItalic.otf` | 316136 | `ec2fc287b9c48b39bdad8ecd707a0270201911f90ee48ae287ab307a5601ca09` |
| `STIXTwoMath-Regular.otf` | 838508 | `95bc2729e41faf93b0bcae9e96c4dc4da45855067fd0581e621e30734fe8d90b` |
