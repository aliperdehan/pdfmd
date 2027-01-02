# One file from uploaded and project Markdown chapters

Commits: `5799f55a`, `4acf5903`.

Convert used to hide All in one file as soon as an upload was selected.
The numbers now set the order for uploads and mixed selections too.
Each chapter goes through the outside file checks. Later headings stay
in the text and the result lists omissions from every chapter.

The first chapter supplies the name. When it is an upload the desktop
can save beside it. A project chapter first gives a download with an
explicit choice to save in the project. Existing files stay in place.

On Windows the API test first failed on a rejected request. Edge then
caught the missing menu and a lost heading. With Pandoc the tests now
cover duplicate names, order, missing pictures, download, save and Undo.
Saving beside an original still needs a desktop check.
