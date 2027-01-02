using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Input;
using Microsoft.Web.WebView2.Core;

namespace ColophonWin;

public partial class MainWindow : Window
{
    private CommandLineTarget _target;
    private readonly AppSettings _settings = AppSettings.Load();
    private readonly PageStorage _pageStorage;
    private readonly System.Windows.Threading.DispatcherTimer _pageStorageTimer = new();
    private string? _nativeScript;      // WebView2's id of the script the page gets, to put a newer one in its place
    private readonly ThemeWatcher _theme = new();

    private CoreWebView2Environment? _environment;
    private ServeSession? _serve;
    private bool _webReady;
    private bool _building;         // a build or an export runs in the server, as the page last said
    private bool _closingApproved;
    private bool _leaving;          // the page is being asked, or the question is open: a second close or another folder waits for that answer
    private int _saveCalls;
    private int _openings;
    private bool _starting;      // a project is chosen and its server is not there yet
    private bool _closed;
    private bool _pageGone;      // the page's process ended: there is no text left to ask about
    private bool _dirty;
    private string? _folder;
    private string? _currentFile;
    private string? _project;

    public MainWindow(CommandLineTarget target)
    {
        _target = target;
        InitializeComponent();

        _pageStorage = PageStorage.Load(AppPaths.PageStorageFile, _settings.PageSettingsMaxCharacters);
        _pageStorageTimer.Interval = TimeSpan.FromMilliseconds(Math.Max(50, _settings.PageSettingsSaveDelayMilliseconds));
        _pageStorageTimer.Tick += (_, _) => { _pageStorageTimer.Stop(); _pageStorage.Save(); };

        var placement = WindowPlacement.Load();
        if (placement is not null) placement.ApplyTo(this);
        else WindowPlacement.FirstTime(this);

        Theme.Apply(Theme.IsDark());
        _theme.Changed += OnThemeChanged;
        Activated += (_, _) => GivePageTheKeys();
        OpenButton.ToolTip = "Open a folder (" + _settings.OpenFolderChord.Label + ")";
    }

    /// <summary>Whether this is Windows asking for the window's menu because Alt was pressed alone. The window has no menu bar: Windows would wait in the hidden system menu, and the page would stand still and lose the next key. Alt+Space sends the space with it.</summary>
    internal static bool IsLoneAlt(int message, nint command, nint key) =>
        message == 0x0112 && (command & 0xFFF0) == 0xF100 && key == 0;      // WM_SYSCOMMAND, SC_KEYMENU

    internal bool IsSmoke { get; set; }
    internal PageStorage PageSettings => _pageStorage;
    internal void FlushPageSettings() { _pageStorageTimer.Stop(); _pageStorage.Save(); }
    internal bool WebReady => _webReady;
    internal bool PageHasFocus => ReferenceEquals(FocusManager.GetFocusedElement(this), Web);
    internal string? CurrentFile => _currentFile;
    internal string? ProjectName => _project;
    internal bool Building => _building;
    internal bool Dirtied => _dirty;
    internal int? ServePid => _serve?.Process.Id;
    internal string? Folder => _folder;
    internal Microsoft.Web.WebView2.Core.CoreWebView2? Browser => _webReady ? Web.CoreWebView2 : null;

    /// <param name="left">How the window of the first start was left; "folder" and "pdf" ask for one.</param>
    /// <param name="text">The folder of a text that waits since a crash.</param>
    internal async Task StartAsync(string left = "", string? text = null, string? archive = null)
    {
        try
        {
            await InitializeWebAsync();
        }
        catch (Exception) when (_closed) { return; }      // the window was closed while WebView2 started
        catch (Exception ex)
        {
            Status("WebView2 could not start.");
            MessageBox.Show(this, "Colophon needs the Microsoft Edge WebView2 runtime, which Windows 11 has by default.\n\n" + ex.Message,
                            "Colophon", MessageBoxButton.OK, MessageBoxImage.Error);
            return;
        }

        if (_closed) return;
        if (_target.Conversion.Length > 0)
            await OpenTextAsync(null);
        else if ((archive ?? _target.Archive) is { } open) await OpenArchiveAsync(open);
        else if (_target.Folder is not null) await OpenFolderAsync(_target.Folder, _target.File);
        else
        {
            if (left == "folder") await ChooseFolderAsync();
            else if (left == "pdf") await PickReader(false);
            if (_closed || _folder is not null || _starting) return;
            await OpenTextAsync(text ?? WaitingTexts.Left().FirstOrDefault());
        }
    }

    private async Task InitializeWebAsync()
    {
        _environment = await CoreWebView2Environment.CreateAsync(null, AppPaths.WebViewDataDir);
        await Web.EnsureCoreWebView2Async(_environment);
        var core = Web.CoreWebView2;
        core.Settings.AreDevToolsEnabled = false;
        core.Settings.IsStatusBarEnabled = false;
        core.Settings.AreDefaultContextMenusEnabled = true;
        core.Settings.IsZoomControlEnabled = true;
        core.WebMessageReceived += OnWebMessage;
        core.NavigationStarting += OnNavigationStarting;
        core.NavigationCompleted += (_, _) => FocusPage();
        core.NewWindowRequested += OnNewWindow;
        core.DownloadStarting += (_, e) =>
        {
            if (_readers == null) return;
            e.Handled = true;
            var pick = new Microsoft.Win32.SaveFileDialog { Filter = "PDF documents|*.pdf", DefaultExt = ".pdf",
                FileName = Path.GetFileNameWithoutExtension(_target.File) + "-copy.pdf", OverwritePrompt = true };
            if (pick.ShowDialog(this) == true &&
                !string.Equals(pick.FileName, Path.Combine(_target.Folder!, _target.File!), StringComparison.OrdinalIgnoreCase))
                e.ResultFilePath = pick.FileName;
            else e.Cancel = true;
        };
        core.ProcessFailed += OnProcessFailed;
        core.PermissionRequested += (_, e) => { e.State = CoreWebView2PermissionState.Deny; e.Handled = true; };
        core.ContainsFullScreenElementChanged += (_, _) =>
        {
            if (_readers != null) ReaderFullscreen(core.ContainsFullScreenElement);
            else ShapePage();
        };
        Web.SizeChanged += (_, _) => ShapePage();
        Web.ZoomFactorChanged += (_, _) => ShowBar();
        ApplyWebTheme();
        _webReady = true;
    }

    /// <summary>Gives the page its script with the page settings as they are now. Each server has its own port, so its page begins with
    /// an empty store: the settings the window had at its start would bring back what was changed or taken back since.</summary>
    private async Task GiveNativeScriptAsync(CoreWebView2 core)
    {
        if (_nativeScript is not null) core.RemoveScriptToExecuteOnDocumentCreated(_nativeScript);
        _nativeScript = null;
        var keep = _settings.KeepPageSettings;
        _nativeScript = await core.AddScriptToExecuteOnDocumentCreatedAsync(NativeScript(_settings, keep ? _pageStorage.ToJson() : "{}", keep, Room()));
    }

    /// <summary>Hands the keyboard to the page. WebView2 does not take it by itself: until a click, what is typed would go to the
    /// empty frame. A window that is not in front only remembers it, so that it does not come forward by itself.</summary>
    private void FocusPage()
    {
        if (_closed || !_webReady) return;
        if (IsActive) Web.Focus();
        else FocusManager.SetFocusedElement(this, Web);
    }

    /// <summary>The page gets the keyboard when the window comes to the front, and again when Windows lets the window be used after a dialog
    /// of WebView2 (the file picker): it activates the window first, and a page in a window that is still disabled cannot take the keys.
    /// WPF then believes that the page has them while they are at the frame, so that belief goes first.</summary>
    private void GivePageTheKeys() => Dispatcher.BeginInvoke(System.Windows.Threading.DispatcherPriority.Input, () =>
    {
        if (!IsActive) return;
        if (ReferenceEquals(Keyboard.FocusedElement, Web) && WindowFrame.GetFocus() == new System.Windows.Interop.WindowInteropHelper(this).Handle) Keyboard.ClearFocus();
        if (Keyboard.FocusedElement is (null or Window)) FocusPage();      // the button of the bar keeps the keys it has
    });

    private void ApplyWebTheme()
    {
        var mode = Theme.IsDark() ? CoreWebView2PreferredColorScheme.Dark : CoreWebView2PreferredColorScheme.Light;
        try { if (_webReady && Web.CoreWebView2 is { } core) core.Profile.PreferredColorScheme = mode; } catch { }
    }

    private void OnThemeChanged(bool dark)
    {
        Theme.Apply(dark);
        Theme.ApplyTitleBar(this, _look?.Dark ?? dark);
        ApplyWebTheme();
    }

    private void Window_SourceInitialized(object? sender, EventArgs e)
    {
        System.Windows.Interop.HwndSource.FromHwnd(new System.Windows.Interop.WindowInteropHelper(this).Handle)?.AddHook(
            (nint _, int message, nint command, nint key, ref bool handled) =>
            {
                if (message == 0x000A && command != 0) GivePageTheKeys();      // WM_ENABLE
                handled |= IsLoneAlt(message, command, key);
                return IntPtr.Zero;
            });
        Theme.ApplyTitleBar(this, Theme.IsDark());
        var frame = new WindowFrame(this, TitleBar, MaximiseButton);
        frame.Pressed += ClosePageMenus;
        TitleBar.PreviewMouseDown += (_, _) => ClosePageMenus();
        frame.Attach();
        ShowState();      // a window that opens maximised sends no change of its state
    }

    private void Window_StateChanged(object? sender, EventArgs e) => ShowState();

    private void ShowState()
    {
        var maximised = WindowState == WindowState.Maximized;
        TitleBar.BorderThickness = new Thickness(0, maximised ? 0 : 1, 0, 0);      // at the edge of the screen there is nothing to set it off from
        MaximiseButton.Content = maximised ? "\uE923" : "\uE922";
        System.Windows.Automation.AutomationProperties.SetName(MaximiseButton, maximised ? "Restore" : "Maximise");
        ShapePage();
    }

    private void Minimise_Click(object sender, RoutedEventArgs e) => SystemCommands.MinimizeWindow(this);

    private void Maximise_Click(object sender, RoutedEventArgs e) => WindowFrame.Toggle(this);

    private void Close_Click(object sender, RoutedEventArgs e) => Close();

    private void Window_PreviewKeyDown(object sender, KeyEventArgs e)
    {
        var key = e.Key == Key.System ? e.SystemKey : e.Key;
        // Studio records and dispatches the user's current shortcuts inside WebView2.
        if (_pageReady && _readers == null && Web.IsKeyboardFocusWithin) return;
        if (_settings.OpenFolderChord.Matches(key, Keyboard.Modifiers))
        {
            e.Handled = true;
            _ = ChooseFolderAsync();
        }
    }

    private async void OpenFolder_Click(object sender, RoutedEventArgs e) => await ChooseFolderAsync();

    private async void OpenPdf_Click(object sender, RoutedEventArgs e) => await PickReader(false);

    private async Task ChooseFolderAsync()
    {
        if (_readers != null) { await PickReader(false); return; }
        using var dialog = new System.Windows.Forms.FolderBrowserDialog { Description = "Open a folder in Colophon" };
        if (PersonsFolder is { } last && Directory.Exists(last)) dialog.SelectedPath = last;
        if (dialog.ShowDialog() != System.Windows.Forms.DialogResult.OK) return;
        await OpenFolderAsync(dialog.SelectedPath, null);
    }

    /// <summary>Where the person is: beside an .mdz, never in the folder that pdfmd unpacked it into or keeps a new text in.</summary>
    private string? PersonsFolder => _archive is not null ? Path.GetDirectoryName(_archive) : _unsaved ? null : _folder;

    /// <summary>File, Open… in the page: any file that the window can show.</summary>
    private async Task ChooseFileAsync()
    {
        var pick = new Microsoft.Win32.OpenFileDialog { Title = "Open in Colophon", CheckFileExists = true, InitialDirectory = PersonsFolder ?? "",
            Filter = "Documents|*.md;*.markdown;*.qmd;*.txt;*.tex;*.typ;*.mdz;*.pdf|Colophon documents|*.mdz|All files|*.*" };
        if (pick.ShowDialog(this) == true) await OpenFileAsync(pick.FileName);
    }

    internal async Task OpenFileAsync(string path)
    {
        var target = CommandLineTarget.Parse(new[] { path });
        if (target.Conversion.Length > 0) { await TakeSelectionAsync(target); return; }
        if (target.Error is not null || target.Folder is null) return;
        if (target.Archive is { } archive) await OpenArchiveAsync(archive);
        else if (target.File?.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase) == true) await OpenReaderAsync(target);
        else await OpenFolderAsync(target.Folder, target.File);
    }

    internal async Task OpenFolderAsync(string folder, string? file, bool afterSaveAs = false, string? archive = null, string? text = null)
    {
        var full = Path.GetFullPath(folder);
        if (archive is null && !Directory.Exists(full))
        {
            ShowError("That folder does not exist", full);
            return;
        }

        if (!afterSaveAs && text is null && !await MayLeaveAsync(archive is null ? "opening another folder" : "opening another file")) return;

        var turn = ++_openings;      // a server takes seconds to start, and another folder can be chosen meanwhile: only the newest opening counts
        _starting = true;
        StopServe();
        _folder = archive is null && text is null ? full : null;
        _currentFile = null;
        _project = text is null ? new DirectoryInfo(full).Name : null;
        _archive = null;
        _mark = DownloadMark.None;
        _unsaved = _pageSpoke = _pageReady = false;
        TakeBar(false, null);
        _dirty = _building = false;
        Status("Starting pdfmd --serve …");

        try
        {
            var reader = file?.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase) == true;
            var started = await ServeSession.StartAsync(full, Math.Max(3, _settings.ServerStartTimeoutSeconds), CancellationToken.None,
                                                   Math.Max(1000, _settings.ServerErrorCharacters), reader ? file : null, archive, text);
            if (_closed || turn != _openings)
            {
                // Refused when it holds text of an earlier crash: then the next start offers it.
                if (archive is not null && !HasEnded(await ServerCall.TellAsync(started.Info, System.Net.Http.HttpMethod.Delete, "/api/mdz", new { }, SaveLimit)))
                    OpenArchives.Remember(started.Info.Archive ?? archive);
                if (started.Info.Folder is { } made)
                {
                    if (WaitingTexts.IsBlank(made)) await DropTextAsync(started, made);
                    LetTextGo();
                }
                started.Dispose();
                return;
            }
            _serve = started;
            if (archive is not null) ArchiveOpened(_serve.Info.Archive!, _serve.Info.Root ?? full);
            if (text is not null) TextOpened(_serve.Info.Folder, text);
            _serve.Stopped += OnServeStopped;
            if (_serve.HasExited) OnServeStopped(_serve.ExitCode);   // it ended before anyone was listening
            var url = _serve.Info.Url;
            if (text == "" && _target.Conversion.Length > 0) url += (url.Contains('?') ? "&" : "?") + "convert=1";
            if (!string.IsNullOrEmpty(file))
            {
                var relative = file!.Replace('\\', '/').TrimStart('/');
                if (_emptyReader) url += (url.Contains('?') ? "&" : "?") + "reader=1";
                else url += (url.Contains('?') ? "&" : "?") + "open=" + Uri.EscapeDataString(relative) + (reader ? "&reader=1" : "&single=1");
            }
            _pageGone = false;
            await GiveNativeScriptAsync(Web.CoreWebView2);
            if (_closed) { StopServe(); return; }
            if (turn != _openings) return;
            Web.CoreWebView2.Navigate(url);
            if (_serve.JobWarning is not null)
                Status("pdfmd --serve is not tied to this window: it keeps running if Colophon crashes (" + _serve.JobWarning + ").");
            else if (!_serve.HasExited) HideStatus();
        }
        catch (ArchiveRefusedException refused)
        {
            if (_closed || turn != _openings) return;
            _serve = null;
            _folder = null;
            ShowError("“" + Path.GetFileName(archive) + "” was not opened", refused.Message);
        }
        catch (Exception ex)
        {
            if (_closed || turn != _openings) return;
            _serve = null;
            ShowError("The studio could not start", ex.Message);
            Status("pdfmd --serve did not start.", openButton: true);
        }
        finally { if (turn == _openings) _starting = false; }
    }

    /// <summary>WebView2 says that one of its processes ended. Without this the window would show a dead page and say nothing.</summary>
    private void OnProcessFailed(object? sender, CoreWebView2ProcessFailedEventArgs e)
    {
        if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
        {
            _pageGone = true;
            TakeBar(false, null);
            Status(_unsaved ? "The page crashed. What has reached pdfmd is kept: start Colophon again to go on."
                : _archive is null ? "The page crashed. What was not saved is lost. Open the folder again to go on."
                : "The page crashed. What has reached pdfmd is kept: open " + ArchiveName + " again to go on.", openButton: true);
        }
        else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
        {
            _pageGone = true;
            TakeBar(false, null);
            Status("WebView2 crashed. What was not saved is lost. Close Colophon and start it again.");
        }
    }

    private void OnServeStopped(int code)
    {
        var last = _serve?.LastErrorLine() ?? "";
        Dispatcher.BeginInvoke(() =>
        {
            Status($"pdfmd --serve stopped (exit status {code})." + (last.Length > 0 ? " Its last message: " + last : "") +
                (_unsaved ? " The text is kept, and is here again the next time Colophon starts." : ""), openButton: true);
        });
    }

    private void StopServe()
    {
        _building = false;      // it ends with its server
        if (_serve is null) return;
        _serve.Stopped -= OnServeStopped;
        _serve.Dispose();
        _serve = null;
    }

    /// <summary>The bar under the page: hidden while the studio runs, shown for what the page cannot say itself.</summary>
    private void Status(string text, bool openButton = false)
    {
        StatusText.Text = text;
        OpenButton.Visibility = openButton ? Visibility.Visible : Visibility.Collapsed;
        StatusBar.Visibility = Visibility.Visible;
    }

    private void HideStatus() => StatusBar.Visibility = Visibility.Collapsed;

    private string? _installing;      // the line about a download, as long as it stands in the bar

    /// <summary>How far a program is that is still being fetched, in the bar below the page. What else the bar has to say is more important and stays.</summary>
    internal void SayInstalling(string? line)
    {
        if (_closed) return;
        var ours = _installing is not null && StatusText.Text == _installing;
        if (!ours && StatusBar.Visibility == Visibility.Visible) return;
        _installing = line;
        if (line is not null) Status(line);
        else if (ours) HideStatus();
    }

    private void ShowError(string title, string detail)
    {
        if (!_webReady)
        {
            MessageBox.Show(this, detail, title, MessageBoxButton.OK, MessageBoxImage.Error);
            return;
        }
        Web.CoreWebView2.NavigateToString(Page(title,
            "<pre>" + System.Net.WebUtility.HtmlEncode(detail) + "</pre>"));
        Status(title + ".", openButton: true);
    }

    private static string Page(string title, string body) =>
        "<!doctype html><meta charset=\"utf-8\"><title>" + System.Net.WebUtility.HtmlEncode(title) + "</title>" +
        "<style>html{font:15px 'Segoe UI',sans-serif;padding:2em;color:#1b1b1b;background:#f3f3f3}" +
        "pre{white-space:pre-wrap;background:#fff;border:1px solid #d6d6d6;padding:1em}" +
        ".dim{color:#666}@media(prefers-color-scheme:dark){html{color:#f0f0f0;background:#202020}" +
        "pre{background:#1b1b1b;border-color:#3c3c3c}.dim{color:#a0a0a0}}</style><h2>" +
        System.Net.WebUtility.HtmlEncode(title) + "</h2>" + body;
}
