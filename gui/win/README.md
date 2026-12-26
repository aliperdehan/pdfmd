# Colophon for Windows (trial)

A thin native Windows shell for the web UI in `../web/`, served by `pdfmd --serve`: .NET 10, WPF and
WebView2. It is not a port of the Mac app in `../mac/`; pdfmd's logic stays in pdfmd.

WPF is the frame because it needs no Windows App SDK and no extra installer: a `dotnet publish` folder plus the
WebView2 runtime that Windows 11 already has is enough. WinUI 3 would add the Windows App SDK runtime and a
packaging step for no gain in a window that is mostly a WebView2.

## Where things are

`App.xaml` and the project file stay at the top, where the SDK looks for them; the code is in `Sources/`, in folders after the
Mac app's:

- `App/`: the command line, the settings, the folders for data, the key that opens a folder, and where pdfmd is found.
- `Window/`: the window, its place on the screen and its light and dark colours. `MainWindow` is one class in three files: the window
  itself, `.Page` (what it exchanges with the page), and `.Closing` (saving and asking before a folder or the window goes).
- `Server/`: `pdfmd --serve`, and the job object that ends it and its builds with the window.
- `Page/`: the page's kept settings, the addresses it may open, and the files it may give to their own app.
- `Checks/`: `--selftest` and `--smoke`.

## Build and run

    dotnet build gui/win/ColophonWin.csproj
    gui/win/bin/Debug/net10.0-windows/colophon-win.exe [FILE|FOLDER]

Needs the .NET 10 SDK (the long-term-support release; .NET 8 went out of support in November 2026) and the WebView2 runtime. `pdfmd` must be on `PATH` (`pip install -e .` in the pdfmd clone);
`COLOPHON_PDFMD` may name its executable instead. An installed Colophon has its own pdfmd beside it ("Installer") and takes that
before the one on `PATH`. Startup data (WebView2 profile, window rectangle, settings) lives
in `%LOCALAPPDATA%\Colophon`; `COLOPHON_DATA_DIR` moves it.

The window is a title bar of its own (`WindowFrame.cs`) and the page: no toolbar, no bottom pane. Only the top of Windows'
frame is replaced; the other three edges, dragging, snapping and the window's menu are Windows' own. The bar holds the tabs of
the open files (`TabStrip`): the page owns the list and says it in its state (`open`), the window draws it and asks the page to
open, close or move a file. A page that does not send the list keeps its own tabs, and the bar shows the window's title. The
bar has the colours of the page's top row (`look` in the same state), so it goes by the text's theme.

A thin bar under the page appears only when the page cannot speak (no folder yet, the server did not start, the server
stopped, a job warning) and then carries an Open Folder button.

Opening a folder: File, Open Folder… in the page, or the key in `OpenFolderKey` (Ctrl+O by default). The shell starts
`pdfmd --serve FOLDER` and loads the URL the server prints; the server chooses a free localhost port and its own token. A
file argument opens that folder on that file. The child runs in a job object that kills it when the shell closes, including
when the shell is killed or crashes; the bar says when a server has stopped.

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
`SaveTimeoutSeconds` [15], `PageAnswerSeconds` [5; how long a window that closes, or opens another folder, waits
for the page to say whether something is unsaved; after that it asks whether to go on without an answer], `ServerErrorCharacters` [20000; how much of the server's stderr
is kept], `KeepPageSettings` [true; false leaves the page with its defaults at every start], `PageSettingsMaxCharacters`
[200000; the most that is kept, a change past it is not kept], `PageSettingsSaveDelayMilliseconds` [500; the wait after the
last change before the file is written, and it is always written when the window closes], and `OpenFolderKey` ["Ctrl+O"; Ctrl or Alt, optional Shift, then a letter, a digit or F1 to F24; one that cannot be
read falls back to Ctrl+O]. The keys the page itself uses (Ctrl+S, Ctrl+Enter, Ctrl+R, and so on) are written in `gui/web/commands.json` and
are not settings yet; that is the next piece of work for the page, shared with the Mac app. These settings are the shell's own
file, not yet rows of the shared settings table.

## Package

    powershell -ExecutionPolicy Bypass -File gui\win\publish.ps1

runs `dotnet publish` for win-x64, self-contained, into `gui\win\publish\` (about 146 MB). That folder runs on a
clean Windows 11 with only the WebView2 runtime, which Windows 11 carries by default, but it has no pdfmd in it. The
executable is `colophon-win.exe`. `-Output FOLDER` publishes elsewhere. The script empties its output folder first, but
only the default one or one it made before (it leaves a `.colophon-publish` marker); a different folder that holds
files is refused. It stops with an error when `dotnet` is missing, when `dotnet publish` fails or when no
`colophon-win.exe` came out.

## Installer

    powershell -ExecutionPolicy Bypass -File gui\win\installer\build.ps1 -Work FOLDER

makes `FOLDER\out\ColophonSetup-VERSION.exe` with Inno Setup 7 (`-Iscc` names its `ISCC.exe`, `-Python` a Python with pip;
`dotnet` and `git` must be on `PATH`). It carries the window with its .NET, pdfmd and pypdf with a Python of their own, Pandoc and
Typst; about 470 MB when installed. `-Quick` compresses less, for a trial.

- **What goes in** is written in `installer/parts.json`: version, address and SHA-256. An archive that is not in `FOLDER\archives` yet
  is fetched; one whose SHA-256 differs stops the build. pdfmd is packed from the last commit, not from the checkout.
- **For whom:** the person who runs it, without an administrator, in `%LOCALAPPDATA%\Programs\Colophon`.
- **Pandoc and Typst are tick boxes**, both on. Without one, pdfmd looks for the PC's own, as it does everywhere.
- **The Python is closed**: its `._pth` file names the only folders it reads, so no other Python on the PC changes it, and it
  changes none. `PATH` is set for Colophon's own pdfmd alone; the `pdfmd` command is not added to the PC.
- **An update** removes the old `python`, `tools` and `licences` folders first. Uninstalling leaves `%LOCALAPPDATA%\Colophon`.
- **Licences** are in the `licences` folder, with a page that says what is whose. Pandoc is under the GPL: put its source archive
  (`source` in `parts.json`) beside the installer on the release page, each time, in the version that is inside.

It is not signed, so Windows SmartScreen warns when it is started.

## Tests

    colophon-win.exe --selftest

runs the checks that need no window: the command line, pdfmd's location and child environment,
window placement, settings, key bindings, the files that may open in their own app and the child job.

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
