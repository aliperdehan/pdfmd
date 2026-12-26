using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Input;
using Microsoft.Web.WebView2.Core;

namespace ColophonWin;

public partial class MainWindow : Window
{
    private readonly CommandLineTarget _target;
    private readonly AppSettings _settings = AppSettings.Load();
    private readonly PageStorage _pageStorage;
    private readonly System.Windows.Threading.DispatcherTimer _pageStorageTimer = new();
    private string? _nativeScript;      // WebView2's id of the script the page gets, to put a newer one in its place
    private readonly ChildJob _job = new();
    private readonly ThemeWatcher _theme = new();

    private CoreWebView2Environment? _environment;
    private ServeSession? _serve;
    private bool _webReady;
    private bool _building;         // a build or an export runs in the server, as the page last said
    private bool _closingApproved;
    private bool _leaving;          // the page is being asked, or the question is open: a second close or another folder waits for that answer
    private int _saveCalls;
    private bool _closed;
    private bool _pageGone;      // the page's process ended: there is no text left to ask about
    private bool _dirty;
    private string? _folder;
    private string? _currentFile;
    private string? _project;
    private PageLook? _look;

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
        Tabs.Chosen += path => AskPage("window.appOpen(" + JsonSerializer.Serialize(path) + ")");
        Tabs.CloseAsked += path => AskPage("window.appCloseTab(" + JsonSerializer.Serialize(path) + ")");
        Tabs.Moved += (path, place) => AskPage("window.appMoveTab(" + JsonSerializer.Serialize(path) + "," + place + ")");
        Tabs.NewAsked += () => AskPage("window.appCommand('file.newTab')");
        OpenButton.ToolTip = "Open a folder (" + _settings.OpenFolderChord.Label + ")";
    }

    /// <summary>Whether this is Windows asking for the window's menu because Alt was pressed alone. The window has no menu bar: Windows would wait in the hidden system menu, and the page would stand still and lose the next key. Alt+Space sends the space with it.</summary>
    internal static bool IsLoneAlt(int message, nint command, nint key) =>
        message == 0x0112 && (command & 0xFFF0) == 0xF100 && key == 0;      // WM_SYSCOMMAND, SC_KEYMENU

    /// <summary>For <c>--smoke</c>: how far the inside begins under the window's top edge, what Windows is told at the edge, the bar, the three buttons and the page, and at the left edge.</summary>
    internal string FrameForSmoke()
    {
        var handle = new System.Windows.Interop.WindowInteropHelper(this).Handle;
        WindowFrame.GetWindowRect(handle, out var window);
        nint Ask(Point at) => WindowFrame.SendMessage(handle, 0x0084, 0, (nint)(((int)at.Y & 0xFFFF) << 16 | (int)at.X & 0xFFFF));
        Point Middle(FrameworkElement e) => e.PointToScreen(new Point(e.ActualWidth / 2, e.ActualHeight / 2));
        var top = TitleBar.PointToScreen(new Point(0, 0)).Y - window.Top;
        var bar = Middle(TitleBar);
        var parts = new[] { bar with { Y = window.Top + 2 }, bar, Middle(MinimiseButton), Middle(MaximiseButton), Middle(CloseButton), Middle(Web) };
        return "top " + top + "; " + string.Join(" ", parts.Select(p => ((WindowFrame.Part)Ask(p)).ToString())) +
            "; left " + Ask(new Point(window.Left + 2, bar.Y + 200));
    }

    internal TabStrip TabsForSmoke => Tabs;

    /// <summary>A press in the title bar as it arrives here: on a tab from WPF, on a part of the frame from Windows (the maximise button, let go outside it).</summary>
    internal void PressBarForSmoke(bool onTab)
    {
        if (onTab)
        {
            Tabs.RaiseEvent(new System.Windows.Input.MouseButtonEventArgs(System.Windows.Input.Mouse.PrimaryDevice, 0, System.Windows.Input.MouseButton.Left)
                { RoutedEvent = PreviewMouseDownEvent });
            return;
        }
        var handle = new System.Windows.Interop.WindowInteropHelper(this).Handle;
        WindowFrame.SendMessage(handle, 0x00A1, (nint)WindowFrame.Part.Maximise, 0);
        WindowFrame.SendMessage(handle, 0x02A2, 0, 0);
    }

    internal string BarForSmoke => TitleBar.Background + " " + (TitleBar.TryFindResource("PanelBrush") ?? "none");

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

    public async Task StartAsync()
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
        if (_target.Folder is not null) await OpenFolderAsync(_target.Folder, _target.File);
        else ShowWelcome();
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
        core.ProcessFailed += OnProcessFailed;
        core.PermissionRequested += (_, e) => { e.State = CoreWebView2PermissionState.Deny; e.Handled = true; };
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
        _nativeScript = await core.AddScriptToExecuteOnDocumentCreatedAsync(NativeScript(_settings, keep ? _pageStorage.ToJson() : "{}", keep));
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
                return 0;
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
    }

    private void Minimise_Click(object sender, RoutedEventArgs e) => SystemCommands.MinimizeWindow(this);

    private void Maximise_Click(object sender, RoutedEventArgs e) => WindowFrame.Toggle(this);

    private void Close_Click(object sender, RoutedEventArgs e) => Close();

    private void Window_PreviewKeyDown(object sender, KeyEventArgs e)
    {
        var key = e.Key == Key.System ? e.SystemKey : e.Key;
        if (_settings.OpenFolderChord.Matches(key, Keyboard.Modifiers))
        {
            e.Handled = true;
            _ = ChooseFolderAsync();
        }
    }

    private async void OpenFolder_Click(object sender, RoutedEventArgs e) => await ChooseFolderAsync();

    private async Task ChooseFolderAsync()
    {
        var dialog = new Microsoft.Win32.OpenFolderDialog
        {
            Title = "Open a folder in Colophon",
            Multiselect = false
        };
        if (_folder is not null && Directory.Exists(_folder)) dialog.InitialDirectory = _folder;
        if (dialog.ShowDialog(this) != true) return;
        await OpenFolderAsync(dialog.FolderName, null);
    }

    internal async Task OpenFolderAsync(string folder, string? file)
    {
        var full = Path.GetFullPath(folder);
        if (!Directory.Exists(full))
        {
            ShowError("That folder does not exist", full);
            return;
        }

        if (!await MayLeaveAsync("opening another folder")) return;

        StopServe();
        _folder = full;
        _currentFile = null;
        _project = new DirectoryInfo(full).Name;
        ShowTabs([], null);
        ShowLook(null);
        _dirty = _building = false;
        Status("Starting pdfmd --serve …");

        try
        {
            _serve = await ServeSession.StartAsync(full, _job, Math.Max(3, _settings.ServerStartTimeoutSeconds), CancellationToken.None,
                                                   Math.Max(1000, _settings.ServerErrorCharacters));
            if (_closed) { StopServe(); return; }
            _serve.Stopped += OnServeStopped;
            if (_serve.HasExited) OnServeStopped(_serve.ExitCode);   // it ended before anyone was listening
            var url = _serve.Info.Url;
            if (!string.IsNullOrEmpty(file))
            {
                var relative = file.Replace('\\', '/').TrimStart('/');
                url += (url.Contains('?') ? "&" : "?") + "open=" + Uri.EscapeDataString(relative);
            }
            _pageGone = false;
            await GiveNativeScriptAsync(Web.CoreWebView2);
            if (_closed) { StopServe(); return; }
            Web.CoreWebView2.Navigate(url);
            if (_serve.JobWarning is not null)
                Status("pdfmd --serve is not tied to this window: it keeps running if Colophon crashes (" + _serve.JobWarning + ").");
            else if (!_serve.HasExited) HideStatus();
        }
        catch (Exception ex)
        {
            _serve = null;
            if (_closed) return;
            ShowError("The studio could not start", ex.Message);
            Status("pdfmd --serve did not start.", openButton: true);
        }
    }

    /// <summary>WebView2 says that one of its processes ended. Without this the window would show a dead page and say nothing.</summary>
    private void OnProcessFailed(object? sender, CoreWebView2ProcessFailedEventArgs e)
    {
        if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
        {
            _pageGone = true;
            Status("The page crashed. What was not saved is lost. Open the folder again to go on.", openButton: true);
        }
        else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
        {
            _pageGone = true;
            Status("WebView2 crashed. What was not saved is lost. Close Colophon and start it again.");
        }
    }

    private void OnServeStopped(int code)
    {
        var last = _serve?.LastErrorLine() ?? "";
        Dispatcher.BeginInvoke(() =>
        {
            Status($"pdfmd --serve stopped (exit status {code})." + (last.Length > 0 ? " Its last message: " + last : ""), openButton: true);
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

    private void ShowWelcome()
    {
        if (!_webReady) return;
        Web.CoreWebView2.NavigateToString(Page(
            "Colophon",
            "<p>Open a folder to work on its Markdown with the web studio.</p>" +
            "<p><b>" + System.Net.WebUtility.HtmlEncode(_settings.OpenFolderChord.Label) + "</b> opens a folder; so does File, Open Folder… inside the studio.</p>" +
            "<p class='dim'>The page is served by <code>pdfmd --serve</code> on 127.0.0.1. Its server stops with this window.</p>"));
        Status("No folder open.", openButton: true);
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
