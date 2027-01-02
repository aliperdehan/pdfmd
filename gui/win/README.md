# Colophon for Windows (trial)

A thin native Windows shell for the web UI in `../web/`, served by `pdfmd --serve`: .NET Framework 4.8, WPF and
WebView2. It is not a port of the Mac app in `../mac/`; pdfmd's logic stays in pdfmd.

WPF is the frame because it needs no Windows App SDK and no extra installer: a `dotnet publish` folder plus the
WebView2 runtime that Windows 11 already has is enough. WinUI 3 would add the Windows App SDK runtime and a
packaging step for no gain in a window that is mostly a WebView2.

## Portable ZIP

After a clean reader build, run this from the repository root with a new ZIP name.

    python gui/portable/package.py WORK/stage Colophon-Portable.zip

Use the reader build's staging directory for WORK/stage. The script compiles the
launcher with the Windows Framework compiler. Extract the whole archive to a writable
directory. Run Colophon.exe or drop a PDF onto it. The Data directory beside it holds
the reader profile and temporary files. Saved edits still go to the chosen document.

## Opening PDFs

Use Open PDF or pass a PDF path to `colophon-win.exe`. Reader settings controls whether
the next document joins the active group. Ctrl+O opens a file, Ctrl+Tab switches tabs
and Ctrl+W closes one. Closing the last tab leaves an empty window that takes a dropped PDF and
lists what was opened lately in this session. Move tab to a new window keeps the live document with its edits.
Select a drawing tool to show its colours. Click the selected colour or right-click the
tool to adjust colour and opacity. On a narrow bar use the arrow beside the tools.
Press the same tool again or Escape to return to Select. The menu at the right has
the page layout, rotation, full screen, tab preference, detach command, language and look
(light, dark or the system's), and the zoom in a narrow window.

Ctrl+S saves the current PDF. Ctrl+Shift+S writes a separate file and continues editing
that file in the same tab. Choose a different filename from every open PDF. Save As
writes in the chosen folder first and replaces an existing destination only once the
whole document is ready. A regular browser offers a downloaded copy instead.

Each tab has a WebView and server. Run `--smoke-reader` in an isolated test profile.

## Where things are

`App.xaml` and the project file stay at the top, where the SDK looks for them; the code is in `Sources/`, in folders after the
Mac app's:

- `App/`: the command line, the settings, the folders for data, the key that opens a folder, and where pdfmd is found.
- `Window/`: the window, its place on the screen and its light and dark colours. `MainWindow` is one class in three files: the window
  itself, `.Page` (what it exchanges with the page), and `.Closing` (saving and asking before a folder or the window goes).
- `Server/`: `pdfmd --serve`, and the job object that ends it and its builds with the window.
- `Page/`: the page's kept settings, the addresses it may open, and the files it may give to their own app.
- `Checks/`: `--selftest`, `--smoke`, `--smoke-mdz`, `--smoke-unsaved` and `--smoke-setup`.

The first start without a file shows the page `?setup=1` in a small window (`SetupWindow`): the programs that pdfmd can use. Its server (`FirstStart`)
lives on while a program is being fetched, and the bar below the page says how far it is. `first-start.txt` in the data folder says that it was shown;
Colophon that ends during a download shows it again. A pdfmd without `/api/programs` has no such window, and Colophon opens as always.
`--smoke-setup` opens it outside the screen and leaves it.

Without a file Colophon opens on a new, empty text (`MainWindow.Unsaved`; `pdfmd --serve-new`), which waits in a folder of pdfmd's until it has a place. The first save, and closing with something in it, ask
where it belongs; the same window goes on there. The open ones stand in `waiting-texts.json` of the data folder: what a crash left opens again at the next start, each text in a window of its own.

## Build and run

    dotnet build gui/win/ColophonWin.csproj
    gui/win/bin/Debug/net48/colophon-win.exe [FILE|FOLDER]

Build with the .NET 10 SDK. NuGet restores the 4.8 reference assemblies. Run with .NET Framework 4.8 or later and WebView2. `pdfmd` must be on `PATH` (`pip install -e .` in the pdfmd clone);
`COLOPHON_PDFMD` may name its executable instead. A Colophon with a pdfmd and Python of its own beside it (`python/`) takes that
before the one on `PATH`. Startup data (WebView2 profile, window rectangle, settings) lives
in `%LOCALAPPDATA%\Colophon`; `COLOPHON_DATA_DIR` moves it.

The window is the page and nothing else: no toolbar, no bottom pane. The page's top row, with the tabs, is the title bar, as on the
Mac (`MainWindow.Bar.cs`). The page draws it and is told how much room the window's three buttons take (`appFrame`); the corner
with the buttons, and a thin strip along the top edge that resizes, are cut out of the page's window, so that there the window's own bar
under it shows and gets the mouse, and the maximise button stays one that Windows 11 knows. A press in an empty place of the row comes as `{type: "bar"}`
and Windows then moves the window. The page also says in which colours it draws the row (`{type: "frame"}`), for the corner. While there
is no such page (no folder yet, an error, a page that crashed) the window shows a plain bar with its title. Only the top of
Windows' frame is replaced (`WindowFrame.cs`); the other three edges, dragging, snapping and the window's menu are Windows' own.

A thin bar under the page appears only when the page cannot speak (no folder yet, the server did not start, the server
stopped, a job warning) and then carries an Open Folder button.

Opening a folder: File, Open Folder… in the page, or its row in Settings → Shortcuts. Default uses `OpenFolderKey` (Ctrl+O by default) when free. Outside Studio the shell uses `OpenFolderKey` directly. The shell starts
`pdfmd --serve FOLDER` and loads the URL the server prints; the server chooses a free localhost port and its own token. A
file argument opens that folder on that file. The child runs in a job object that kills it when the shell closes, including
when the shell is killed or crashes; the bar says when a server has stopped.

File, Open… in the page (Ctrl+Shift+O) opens any file that the window can show. **An `.mdz`** (`colophon-win.exe FILE.mdz`, Open…, or dropped onto the window; `MainWindow.Archive.cs`) is served by
`pdfmd --serve FILE.mdz`, from pdfmd 3.36.20 on. The window goes by the file's name and never shows the folder that pdfmd unpacked it into. Leaving it asks Save, Don't Save or Cancel by the
file's name. Windows ends the server by force, so the window tells pdfmd before that whether the folder can go; what it could not say leaves the text with pdfmd. The open files are
remembered (`open-archives.json`), and the next start asks pdfmd what a crash left of them and opens it. A save has no time limit, but after `SaveTimeoutSeconds` a second Close
offers to close anyway. A copy for sharing goes where the dialog says. A file of the archive for another app gets the archive's download mark first, so that Word opens it as
protected; one that can hold macros is only shown in Explorer, one that cannot be marked not even there, and while the archive is open to read only no other program gets one.

Building is the page's and the server's, as in a browser: Build, Stop, the log, the PDF and Export As go through `POST /api/build`.
The window only hears that a build runs (`building` in the page's state) and asks before it closes, or opens another folder, over
one; the build then ends with its server. The shell takes no key but the one that opens a folder (and F3, Find Next, where the page leaves it alone): Ctrl+B is Bold and Ctrl+R is
Reload in the page, and they reach it.

A file that is no text (a Word file, an archive) has a button in the page that gives it to its own app (`OwnApp.cs`). The window takes only
files inside the project, links followed, and opens only the kinds in its list: documents, pictures, sound, film and fonts. Anything
else is selected in Explorer. For a document without an app Windows asks which one to use. Close Window in the page's File menu, and Close Tab on the last tab,
close the window as its own button does.

Light and dark follow Windows and update live; the window's size and position are remembered between runs. Closing with
unsaved changes asks first, using the page's own answer when it can answer, otherwise the last state it reported.

The page's own settings (layout, side panel, the rows of its settings tab) are kept between runs in
`%LOCALAPPDATA%\Colophon\page-settings.json`. The page keeps them in browser storage, which belongs to one address and so to the
server's port, a different one at every start; the window copies every change of a key that starts with `app.` into that file
and gives the first page of each server exactly that copy, so what was changed or taken back stays so.

Settings are read from `%LOCALAPPDATA%\Colophon\settings.json` (defaults in brackets): `ServerStartTimeoutSeconds` [20],
`SaveTimeoutSeconds` [15], `ReopenTries` [5] and `ReopenDelaySeconds` [2; how often, and how far apart, pdfmd is asked again at the start about an `.mdz` that an old server still holds], `PageAnswerSeconds` [5; how long a window that closes, or opens another folder, waits
for the page to say whether something is unsaved; after that it asks whether to go on without an answer], `ServerErrorCharacters` [20000; how much of the server's stderr
is kept], `ReaderRecentFiles` [3; the PDFs that an empty reader window lists, 0 hides them], `DownloadLookMilliseconds` [1000; how often the window asks how far a download is that goes on after the first window], `KeepPageSettings` [true; false leaves the page with its defaults at every start], `PageSettingsMaxCharacters`
[200000; the most that is kept, a change past it is not kept], `PageSettingsSaveDelayMilliseconds` [500; the wait after the
last change before the file is written, and it is always written when the window closes], and `OpenFolderKey` ["Ctrl+O"; Ctrl or Alt, optional Shift, then a letter, a digit or F1 to F24; one that cannot be
read falls back to Ctrl+O]. The keys the page itself uses (Ctrl+S, Ctrl+Enter, Ctrl+R, and so on) are written in `gui/web/commands.json` and
are not settings yet; that is the next piece of work for the page, shared with the Mac app. These settings are the shell's own
file, not yet rows of the shared settings table.

## Package

    powershell -ExecutionPolicy Bypass -File gui\win\publish.ps1

runs `dotnet publish` for x64 into `gui\win\publish\` (about 3 MiB). The host uses the installed .NET Framework and WebView2. This folder has no pdfmd in it.
The executable is `colophon-win.exe`. `-Output FOLDER` publishes elsewhere. The script empties its output folder first, but
only the default one or one it made before (it leaves a `.colophon-publish` marker); a different folder that holds
files is refused. It stops with an error when `dotnet` is missing, when `dotnet publish` fails or when no
`colophon-win.exe` came out.

## Installer

    powershell -ExecutionPolicy Bypass -File gui\win\installer\build.ps1 -Work FOLDER

makes `FOLDER\out\ColophonSetup-VERSION.exe` with Inno Setup 6.6 or newer (`-Iscc` names its `ISCC.exe`, `-Python` a Python 3.10 or newer with pip; `dotnet` and `git` must be on
`PATH`). `-Quick` compresses less, for a trial. The run "gui-win" on GitHub builds it too, tries it and keeps it for some days; a release
puts it on its page under GitHub's Releases.

- **It only copies** the window with its support libraries, and pdfmd and pypdf with a Python of their own. Pandoc, Typst and the others are offered by Colophon's first window.
- **What goes in** is written in `installer/parts.json`: version, address and SHA-256. An archive that is not in `FOLDER\archives` yet is fetched; one whose SHA-256 differs stops the
  build. pdfmd is packed from the last commit, not from the checkout, with the setuptools named there.
- **For whom:** the person who runs it, without an administrator, in `%LOCALAPPDATA%\Programs\Colophon` and nowhere else (`/DIR=` with another folder is refused). The `pdfmd` command is not added to the PC.
- **One page:** the file types for which Colophon is offered in Open With, "Convert with Colophon" and "Merge with Colophon" for the right-click menu (both off until ticked), and a shortcut. It never becomes the default program; only `.mdz` opens in it by a double click where no
  other program has the type. Colophon starts by itself at the end. An update shows one sentence instead and keeps the ticks.
- **New → Colophon Document** in Explorer goes with the `.mdz` tick where Colophon has the type and no other New entry exists. The installer packs a blank archive made by its own pdfmd.
  Explorer names the copy. The text inside is `untitled.md`. It opens for editing at once, because it is empty.
- **The icons of the file types** are made by `scripts/build_win_file_icons.py` from the Mac's drawings. Windows shows one where a person made Colophon the program of the type.
- **An open Colophon** has to be closed first; Setup says so when it starts (`AppMutex`) and looks again before it copies. So Colophon itself asks about unsaved text; Setup closes nothing
  (`CloseApplications=no`).
- **WebView2** is fetched by Microsoft's bootstrapper, which is inside, on a PC without it. The build takes only one with Microsoft's signature.
- **The Python is closed**: its `._pth` file names the only folders it reads, so no other Python on the PC changes it, and it changes none.
- **An update** removes the old `python` and `licences` folders first. Uninstall keeps settings and fetched programs by default. The two optional boxes remove Colophon preferences or verified downloads under the default `%LOCALAPPDATA%\pdfmd\bin`. Silent removal keeps both. A detectable pdfmd on PATH keeps the tools. Old folders without per-file receipts, changed files, custom tool folders and recovery data stay.
- **Licences** are in the `licences` folder, with a page that says what is whose.

It is not signed, so Windows SmartScreen warns when it is started. `installer/try.ps1` installs it on a PC of the tests, runs the installed Colophon's own checks, updates and removes it.

## Tests

    colophon-win.exe --selftest

runs the checks that need no window: the command line, pdfmd's location and child environment,
window placement, settings, key bindings, the files that may open in their own app and the child job.

`--smoke-mdz` opens, edits, saves and closes an `.mdz` in windows outside the screen: a stranger's file, Cancel, Don't Save, a crash and the next start, a save that never ends, a save
beside another program's file, a folder chosen while an archive still starts, an archive whose folder is gone, a file that is no archive. It needs pdfmd but no Pandoc, and pdfmd's data lies in its scratch folder too. By hand: the three dialogs (Open…, the question at closing, the copy for sharing), dropping
an `.mdz` onto the text and onto the preview, Open with in Explorer, and signing out of Windows with unsaved text.

`--smoke-unsaved` takes a new text through its first save with a picture, Cancel, Don't Save, a crash and the next start, and another folder in its place, also against the real pdfmd and in a scratch folder.
By hand: the question and the Save dialog, and how it looks.

`--smoke` runs a real page through `pdfmd --serve`, saves an edit, builds through the page's own Build and checks the page's PDF and Log tabs, the engine passed to pdfmd, a failed build, Stop, and closing over a build;
it uses a scratch project and never a real document. `--smoke-crash` simulates a crash for the job-object check
(`COLOPHON_CRASH_PIDFILE` names the file that receives the server's process id). The close prompt and the visual
result on screen are not verified by hand.

## CI

`.github/workflows/gui-win.yml` (by hand, and on a pull request that changes `gui/win/`) runs on `windows-latest`: it
builds the project, runs `--selftest`, runs `tests/test_colophon_win_publish.py` and does one real `publish.ps1`. It does
not run `--smoke` (that needs pdfmd and a PDF engine on the runner) and cannot check anything that needs a person at the
screen.

## What it has

The shell, its `pdfmd --serve` page, the page-driven build, light and dark, window placement, the close prompt and the
package script. Nothing in it has been verified by hand on screen yet.
