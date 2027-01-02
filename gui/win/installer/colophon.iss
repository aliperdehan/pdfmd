; Colophon's installer (README.md, "Installer"). build.ps1 stages the files and calls Inno Setup with Stage, Version, Compression and Bootstrapper.
; It only copies: which programs pdfmd gets is asked by Colophon's own first window.
#ifndef Stage
  #error Run build.ps1; it stages the files this script packs.
#endif
#define Id "{B0B6C5B2-6C2E-4C0B-9E58-7D0B6B1C3F4A}"

[Setup]
AppId={{#Id}
AppName=Colophon
AppVersion={#Version}
AppVerName=Colophon {#Version}
AppPublisher=The pdfmd project
AppPublisherURL=https://github.com/aliperdehan/pdfmd
VersionInfoVersion={#Version}
SetupIconFile=..\Resources\colophon.ico
OutputBaseFilename=ColophonSetup-{#Version}
; For the person who runs it, without an administrator.
PrivilegesRequired=lowest
DefaultDirName={autopf}\Colophon
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
Compression={#Compression}
SolidCompression=yes
UninstallDisplayIcon={app}\colophon-win.exe
UninstallDisplayName=Colophon
; Colophon holds this name while it is open (App.xaml.cs). Setup then asks the person to close it, and Colophon asks about what is not saved, as it always does.
; Setup looks once when it starts, and again before it copies (PrepareToInstall). It never closes a program itself.
AppMutex=ColophonIsOpen
CloseApplications=no
ChangesAssociations=yes
; One page: the file types the first time, a sentence for an update (ShouldSkipPage). Colophon opens by itself at the end.
WizardStyle=modern dynamic
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableFinishedPage=yes

[Messages]
SetupWindowTitle=Install %1
WizardSelectTasks=Install Colophon
SelectTasksDesc=For you on this PC, without an administrator's password.
SelectTasksLabel2=Colophon and pdfmd are inside and need no internet. When Colophon opens, it offers a few free programs that add more.%n%nOffer Colophon in Open With for these files. It joins the list there. What a double-click opens stays as it is.
WizardReady=Update Colophon
ReadyLabel1=Colophon {#Version} takes the place of the version on this PC. Your texts, your settings and the programs that Colophon downloaded stay as they are.
ReadyLabel2a=Press Update to go on.
ReadyLabel2b=Press Update to go on.
WizardInstalling=Installing Colophon
InstallingLabel=Colophon opens by itself when this is done.

[Tasks]
Name: "text"; Description: "Colophon Documents and Markdown"
Name: "text\mdz"; Description: ".mdz   Colophon Document"
Name: "text\md"; Description: ".md   Markdown"
Name: "text\qmd"; Description: ".qmd   Quarto"
Name: "pdf"; Description: "PDF files"
Name: "tex"; Description: "TeX and Typst"
Name: "tex\tex"; Description: ".tex   LaTeX text"
Name: "tex\sty"; Description: ".sty   LaTeX package"
Name: "tex\cls"; Description: ".cls   LaTeX class"
Name: "tex\typ"; Description: ".typ   Typst text"
Name: "sources"; Description: "Sources and citation styles"
Name: "sources\bib"; Description: ".bib   sources"
Name: "sources\csl"; Description: ".csl   citation style"
Name: "own"; Description: "Kits and histories of pdfmd"
Name: "own\kit"; Description: ".kit   pdfmd kit"
Name: "own\hst"; Description: ".hst   history of a document"
Name: "set"; Description: "Settings, scripts and templates"
Name: "set\yaml"; Description: ".yaml   settings"
Name: "set\lua"; Description: ".lua   Pandoc script"
Name: "set\latex"; Description: ".latex   LaTeX template"
Name: "set\typst"; Description: ".typst   Typst template"
; Nearly every PC has its own program for these.
Name: "plain"; Description: "Plain text and tables"; Flags: unchecked
Name: "plain\txt"; Description: ".txt   plain text"; Flags: unchecked
Name: "plain\csv"; Description: ".csv   table, with commas"; Flags: unchecked
Name: "plain\tsv"; Description: ".tsv   table, with tabs"; Flags: unchecked
Name: "web"; Description: "Web files"; Flags: unchecked
Name: "web\html"; Description: ".html   web page"; Flags: unchecked
Name: "web\css"; Description: ".css   web style"; Flags: unchecked
Name: "web\json"; Description: ".json   data"; Flags: unchecked
Name: "web\svg"; Description: ".svg   drawing"; Flags: unchecked
Name: "convert"; Description: "Convert with Colophon"; GroupDescription: "In File Explorer"; Flags: unchecked
Name: "merge"; Description: "Merge with Colophon (PDF files)"; GroupDescription: "In File Explorer"; Flags: unchecked
Name: "desktop"; Description: "Put a shortcut on the desktop"; Flags: unchecked

; An update takes away what the last version put here, so that no old module stays.
[InstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\licences"

[Files]
Source: "uninstall.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\Resources\filetypes\*.ico"; DestDir: "{app}\filetypes"; Flags: ignoreversion
Source: "{#Bootstrapper}"; DestName: "webview2.exe"; Flags: dontcopy

; Python may write compiled modules of its own there.
[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"

; Open With for this user (OpenWithProgids), never the default program. What was ticked once and is not any more goes.
[Registry]
#define Task ""
#define Ext ""
#define What ""
#define Icon ""
#sub OpenWith
Root: HKCU; Subkey: "Software\Classes\Colophon.File.{#Ext}"; ValueType: string; ValueData: "{#What}"; Tasks: {#Task}; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Colophon.File.{#Ext}\DefaultIcon"; ValueType: string; ValueData: "{app}\filetypes\{#Icon}.ico"; Tasks: {#Task}
Root: HKCU; Subkey: "Software\Classes\Colophon.File.{#Ext}\shell\open\command"; ValueType: string; ValueData: """{app}\colophon-win.exe"" ""%1"""; Tasks: {#Task}
Root: HKCU; Subkey: "Software\Classes\.{#Ext}\OpenWithProgids"; ValueType: string; ValueName: "Colophon.File.{#Ext}"; ValueData: ""; Tasks: {#Task}; Flags: uninsdeletevalue uninsdeletekeyifempty
Root: HKCU; Subkey: "Software\Classes\.{#Ext}\OpenWithProgids"; ValueType: none; ValueName: "Colophon.File.{#Ext}"; Tasks: not {#Task}; Flags: deletevalue dontcreatekey
Root: HKCU; Subkey: "Software\Classes\Colophon.File.{#Ext}"; ValueType: none; Tasks: not {#Task}; Flags: deletekey dontcreatekey
#endsub
#expr Task = "text\mdz", Ext = "mdz", What = "Colophon Document", Icon = "mdz"
#expr OpenWith
#expr Task = "text\md", Ext = "md", What = "Markdown", Icon = "md"
#expr OpenWith
#expr Task = "text\md", Ext = "markdown", What = "Markdown", Icon = "md"
#expr OpenWith
#expr Task = "text\qmd", Ext = "qmd", What = "Quarto", Icon = "qmd"
#expr OpenWith
#expr Task = "pdf", Ext = "pdf", What = "PDF", Icon = "pdf"
#expr OpenWith
#expr Task = "tex\tex", Ext = "tex", What = "LaTeX text", Icon = "tex"
#expr OpenWith
#expr Task = "tex\tex", Ext = "ltx", What = "LaTeX text", Icon = "tex"
#expr OpenWith
#expr Task = "tex\sty", Ext = "sty", What = "LaTeX package", Icon = "sty"
#expr OpenWith
#expr Task = "tex\cls", Ext = "cls", What = "LaTeX class", Icon = "cls"
#expr OpenWith
#expr Task = "tex\typ", Ext = "typ", What = "Typst text", Icon = "typ"
#expr OpenWith
#expr Task = "sources\bib", Ext = "bib", What = "Sources", Icon = "bib"
#expr OpenWith
#expr Task = "sources\csl", Ext = "csl", What = "Citation style", Icon = "csl"
#expr OpenWith
#expr Task = "own\kit", Ext = "kit", What = "pdfmd kit", Icon = "kit"
#expr OpenWith
#expr Task = "own\hst", Ext = "hst", What = "History of a document", Icon = "hst"
#expr OpenWith
#expr Task = "set\yaml", Ext = "yaml", What = "Settings", Icon = "yaml"
#expr OpenWith
#expr Task = "set\yaml", Ext = "yml", What = "Settings", Icon = "yaml"
#expr OpenWith
#expr Task = "set\lua", Ext = "lua", What = "Pandoc script", Icon = "lua"
#expr OpenWith
#expr Task = "set\latex", Ext = "latex", What = "LaTeX template", Icon = "template"
#expr OpenWith
#expr Task = "set\typst", Ext = "typst", What = "Typst template", Icon = "template"
#expr OpenWith
#expr Task = "plain\txt", Ext = "txt", What = "Plain text", Icon = "txt"
#expr OpenWith
#expr Task = "plain\csv", Ext = "csv", What = "Table, with commas", Icon = "csv"
#expr OpenWith
#expr Task = "plain\tsv", Ext = "tsv", What = "Table, with tabs", Icon = "tsv"
#expr OpenWith
#expr Task = "web\html", Ext = "html", What = "Web page", Icon = "html"
#expr OpenWith
#expr Task = "web\html", Ext = "htm", What = "Web page", Icon = "html"
#expr OpenWith
#expr Task = "web\html", Ext = "xhtml", What = "Web page", Icon = "html"
#expr OpenWith
#expr Task = "web\css", Ext = "css", What = "Web style", Icon = "css"
#expr OpenWith
#expr Task = "web\json", Ext = "json", What = "Data", Icon = "json"
#expr OpenWith
#expr Task = "web\svg", Ext = "svg", What = "Drawing", Icon = "svg"
#expr OpenWith

#include "convert.ish"
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\Colophon.Merge"; ValueType: string; ValueData: "Merge with Colophon"; Tasks: merge; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\Colophon.Merge"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\colophon-win.exe"; Tasks: merge
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\Colophon.Merge"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Document"; Tasks: merge
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\Colophon.Merge\command"; ValueType: string; ValueData: """{app}\colophon-win.exe"" --merge ""%1"""; Tasks: merge
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\Colophon.Merge"; ValueType: none; Tasks: not merge; Flags: deletekey

[Icons]
Name: "{autoprograms}\Colophon"; Filename: "{app}\colophon-win.exe"
Name: "{autodesktop}\Colophon"; Filename: "{app}\colophon-win.exe"; Tasks: desktop

[Run]
Filename: "{app}\colophon-win.exe"; Flags: nowait skipifsilent

[Code]
const
  NewMdzKey = 'Software\Classes\.mdz\ShellNew';
  WebView2 = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Installed = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#Id}_is1';

function IsUpdate: Boolean;
begin
  Result := RegKeyExists(HKCU, Installed);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := ((PageID = wpSelectTasks) and IsUpdate) or ((PageID = wpReady) and not IsUpdate);
end;

{ The page of an update has its sentence and no list of the ticks. }
function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := '';
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall)
  else if CurPageID = wpReady then
    WizardForm.NextButton.Caption := 'Update';
end;

function InitializeSetup: Boolean;
begin
  Result := IsDotNetInstalled(net48, 0);
  if not Result then
    SuppressibleMsgBox('Colophon needs .NET Framework 4.8, which Windows Update brings.', mbError, MB_OK, IDOK);
end;

function HasWebView2: Boolean;
var
  Found: String;
begin
  Result := (RegQueryStringValue(HKLM32, 'SOFTWARE\' + WebView2, 'pv', Found) or RegQueryStringValue(HKCU, 'Software\' + WebView2, 'pv', Found))
    and (Found <> '') and (Found <> '0.0.0.0');
end;

{ Before anything is copied. A sentence as the answer keeps the page open: Back, then Install, tries again.
  The folder is always Colophon's own, also for /DIR= on the command line: an update and the removal delete the python folder in it. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if CompareText(RemoveBackslashUnlessRoot(WizardDirValue), ExpandConstant('{autopf}\Colophon')) <> 0 then
    Result := 'Colophon can only be installed in ' + ExpandConstant('{autopf}\Colophon') + '.'
  else if CheckForMutexes('ColophonIsOpen') then
    Result := 'Colophon is open. Close it, then go back and try again. It asks about texts that are not saved.';
  if (Result <> '') or HasWebView2 then Exit;
  ExtractTemporaryFile('webview2.exe');
  if not Exec(ExpandConstant('{tmp}\webview2.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code) or not HasWebView2 then
    Result := 'Colophon shows its window with WebView2, a free part of Windows from Microsoft. This PC does not have it, and it could not be downloaded. ' +
      'Colophon cannot open without it. Look whether there is internet, and try again.';
end;

{ .mdz: a double-click opens Colophon where no other program has the type. It is taken back only when it is still ours. }
function AssocQueryString(Flags, Kind: Cardinal; Association: String; Extra: Integer;
  Buffer: String; var Size: Cardinal): Integer;
  external 'AssocQueryStringW@shlwapi.dll stdcall';

function ColophonHasMdz: Boolean;
var
  Holder: String;
  Size: Cardinal;
begin
  Result := RegQueryStringValue(HKCR, '.mdz', '', Holder) and (Holder = 'Colophon.File.mdz');
  if not Result then Exit;
  { Windows 10 and later can have a separate choice in Default Apps. ASSOCSTR_PROGID = 20. }
  Size := 1024;
  SetLength(Holder, Size);
  if AssocQueryString(0, 20, '.mdz', 0, Holder, Size) = 0 then
    Result := CompareText(Copy(Holder, 1, Size - 1), 'Colophon.File.mdz') = 0;
end;

procedure RemoveNewMdz;
var
  Template: String;
begin
  if RegQueryStringValue(HKCU, NewMdzKey, 'FileName', Template) and
    (CompareText(Template, ExpandConstant('{app}\Colophon.mdz')) = 0) then
  begin
    RegDeleteValue(HKCU, NewMdzKey, 'FileName');
    RegDeleteKeyIfEmpty(HKCU, NewMdzKey);
  end;
end;

procedure LetMdzGo;
var
  Holder: String;
begin
  RemoveNewMdz;
  if RegQueryStringValue(HKCU, 'Software\Classes\.mdz', '', Holder) and (Holder = 'Colophon.File.mdz') then
    RegDeleteValue(HKCU, 'Software\Classes\.mdz', '');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Holder: String;
begin
  if CurStep <> ssPostInstall then Exit;
  if not WizardIsTaskSelected('text\mdz') then
  begin
    LetMdzGo;
    Exit;
  end;
  if not RegQueryStringValue(HKCR, '.mdz', '', Holder) or (Holder = '') then
    RegWriteStringValue(HKCU, 'Software\Classes\.mdz', '', 'Colophon.File.mdz');
  if not ColophonHasMdz then
    RemoveNewMdz
  else if not RegKeyExists(HKCR, '.mdz\ShellNew') then
    RegWriteStringValue(HKCU, NewMdzKey, 'FileName', ExpandConstant('{app}\Colophon.mdz'));
end;

procedure OptionalRemoval;
var
  Dialog: TSetupForm;
  SettingsBox, ProgramsBox: TNewCheckBox;
  Keep, Remove: TNewButton;
  Args: String;
  ResultCode: Integer;
begin
  if UninstallSilent then exit;
  Dialog := CreateCustomForm(445, 150, False, True);
  try
    Dialog.Caption := 'Remove Colophon';
    Dialog.ClientWidth := ScaleX(445);
    Dialog.ClientHeight := ScaleY(150);
    Dialog.Position := poScreenCenter;
    SettingsBox := TNewCheckBox.Create(Dialog);
    SettingsBox.Parent := Dialog;
    SettingsBox.SetBounds(ScaleX(16), ScaleY(18), ScaleX(410), ScaleY(24));
    SettingsBox.Caption := 'Also remove Colophon settings and window layout';
    SettingsBox.Checked := False;
    ProgramsBox := TNewCheckBox.Create(Dialog);
    ProgramsBox.Parent := Dialog;
    ProgramsBox.SetBounds(ScaleX(16), ScaleY(50), ScaleX(410), ScaleY(24));
    ProgramsBox.Caption := 'Also remove verified programs in the default pdfmd folder';
    ProgramsBox.Checked := False;
    Keep := TNewButton.Create(Dialog);
    Keep.Parent := Dialog;
    Keep.SetBounds(ScaleX(135), ScaleY(100), ScaleX(125), ScaleY(28));
    Keep.Caption := 'Keep both';
    Keep.ModalResult := mrCancel;
    Keep.Cancel := True;
    Keep.Default := True;
    Remove := TNewButton.Create(Dialog);
    Remove.Parent := Dialog;
    Remove.SetBounds(ScaleX(270), ScaleY(100), ScaleX(155), ScaleY(28));
    Remove.Caption := 'Remove selected';
    Remove.ModalResult := mrOk;
    if Dialog.ShowModal <> mrOk then exit;
    Args := '';
    if SettingsBox.Checked then Args := Args + ' --settings';
    if ProgramsBox.Checked then Args := Args + ' --programs';
    if Args = '' then exit;
    if not Exec(ExpandConstant('{app}\python\python.exe'),
        ExpandConstant('-I -B "{app}\uninstall.py"') + Args, '', SW_HIDE, ewWaitUntilTerminated, ResultCode)
        or (ResultCode <> 0) then
      MsgBox('Some extra files could not be removed. Colophon will still be uninstalled.', mbInformation, MB_OK);
  finally
    Dialog.Free;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then begin
    OptionalRemoval;
    LetMdzGo;
  end;
end;
