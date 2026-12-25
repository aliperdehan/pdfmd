using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;

namespace ColophonWin;

public partial class MainWindow : Window
{
    private readonly CommandLineTarget _target;
    private readonly AppSettings _settings = AppSettings.Load();
    private readonly PageStorage _pageStorage;
    private readonly System.Windows.Threading.DispatcherTimer _pageStorageTimer = new();
    private readonly ChildJob _job = new();
    private readonly ThemeWatcher _theme = new();

    private CoreWebView2Environment? _environment;
    private ServeSession? _serve;
    private CancellationTokenSource? _build;
    private bool _webReady;
    private readonly StringBuilder _buildText = new();
    private bool _building;
    private bool _closingApproved;
    private bool _leaving;          // the page is being asked, or the question is open: a second close or another folder waits for that answer
    private int _saveCalls;
    private bool _closed;
    private bool _pageGone;      // the page's process ended: there is no text left to ask about
    private bool _dirty;
    private string? _folder;
    private string? _currentFile;
    private string? _project;
    private string? _main;
    private string? _lastPdf;
    private int _tabs;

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
        Activated += (_, _) => Dispatcher.BeginInvoke(System.Windows.Threading.DispatcherPriority.Input, () =>
        {
            if (IsActive && Keyboard.FocusedElement is (null or Window)) FocusPage();      // the button of the bar keeps the keys it has
        });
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
    internal string? PdfShown => _lastPdf;
    internal bool Dirtied => _dirty;
    internal string BuildLog => _buildText.ToString();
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
        await core.AddScriptToExecuteOnDocumentCreatedAsync(NativeScript(_settings, _settings.KeepPageSettings ? _pageStorage.ToJson() : "{}", _settings.KeepPageSettings));
        core.WebMessageReceived += OnWebMessage;
        core.NavigationStarting += OnNavigationStarting;
        core.NavigationCompleted += (_, _) => FocusPage();
        core.NewWindowRequested += OnNewWindow;
        core.ProcessFailed += OnProcessFailed;
        core.PermissionRequested += (_, e) => { e.State = CoreWebView2PermissionState.Deny; e.Handled = true; };
        ApplyWebTheme();
        _webReady = true;
    }

    /// <summary>Hands the keyboard to the page. WebView2 does not take it by itself: until a click, what is typed would go to the
    /// empty frame. A window that is not in front only remembers it, so that it does not come forward by itself.</summary>
    private void FocusPage()
    {
        if (_closed || !_webReady) return;
        if (IsActive) Web.Focus();
        else FocusManager.SetFocusedElement(this, Web);
    }

    private void ApplyWebTheme()
    {
        var mode = Theme.IsDark() ? CoreWebView2PreferredColorScheme.Dark : CoreWebView2PreferredColorScheme.Light;
        try { if (_webReady && Web.CoreWebView2 is { } core) core.Profile.PreferredColorScheme = mode; } catch { }
    }

    private void OnThemeChanged(bool dark)
    {
        Theme.Apply(dark);
        Theme.ApplyTitleBar(this, dark);
        ApplyWebTheme();
    }

    private void Window_SourceInitialized(object? sender, EventArgs e)
    {
        System.Windows.Interop.HwndSource.FromHwnd(new System.Windows.Interop.WindowInteropHelper(this).Handle)?.AddHook(
            (nint _, int message, nint command, nint key, ref bool handled) => { handled |= IsLoneAlt(message, command, key); return 0; });
        Theme.ApplyTitleBar(this, Theme.IsDark());
    }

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
        _lastPdf = null;
        _currentFile = null;
        _project = new DirectoryInfo(full).Name;
        _main = null;
        _tabs = 0;
        _dirty = false;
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
        _build?.Cancel();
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

    private void OnNavigationStarting(object? sender, CoreWebView2NavigationStartingEventArgs e)
    {
        if (Origins.MayNavigate(e.Uri, _serve?.Info.Port)) return;
        e.Cancel = true;
        if (e.IsUserInitiated && Origins.IsWeb(e.Uri)) OpenExternal(e.Uri);
    }

    private async void OnWebMessage(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        // Only the page this shell's own server serves may send commands or state (see Origins).
        if (!Origins.IsServeOrigin(e.Source, _serve?.Info.Port)) return;
        try
        {
            using var document = JsonDocument.Parse(e.WebMessageAsJson);
            var root = document.RootElement;
            var type = root.TryGetProperty("type", out var t) ? t.GetString() : null;
            if (type == "storage")
            {
                if (_settings.KeepPageSettings) OnPageStorage(root);
                return;
            }
            if (type == "command")
            {
                var command = root.TryGetProperty("command", out var c) ? c.GetString() : null;
                if (command == "openFolder") await ChooseFolderAsync();
                else if (command == "build")
                {
                    string? file = root.TryGetProperty("file", out var f) && f.ValueKind == JsonValueKind.String ? f.GetString() : null;
                    string? engine = root.TryGetProperty("engine", out var g) && g.ValueKind == JsonValueKind.String ? g.GetString() : null;
                    await BuildAsync(file, engine);
                }
                return;
            }
            if (type != "state") return;

            _dirty = root.TryGetProperty("dirty", out var d) && d.ValueKind == JsonValueKind.True;
            _tabs = root.TryGetProperty("tabs", out var n) && n.TryGetInt32(out var tabs) ? tabs : 0;
            _currentFile = root.TryGetProperty("cur", out var cur) && cur.ValueKind == JsonValueKind.String ? cur.GetString() : null;
            _project = root.TryGetProperty("project", out var project) && project.ValueKind == JsonValueKind.String
                ? project.GetString() : _project;
            _main = root.TryGetProperty("main", out var main) && main.ValueKind == JsonValueKind.String ? main.GetString() : _main;
            UpdateTitle();
        }
        catch (JsonException)
        {
        }
    }

    private void OnPageStorage(JsonElement message)
    {
        var op = message.TryGetProperty("op", out var o) ? o.GetString() : null;
        var key = message.TryGetProperty("key", out var k) && k.ValueKind == JsonValueKind.String ? k.GetString() : null;
        if (op == "set" && key is not null && message.TryGetProperty("value", out var v) && v.ValueKind == JsonValueKind.String)
            _pageStorage.Set(key, v.GetString() ?? "");
        else if (op == "remove" && key is not null) _pageStorage.Remove(key);
        else if (op == "clear") _pageStorage.Clear();
        else return;
        _pageStorageTimer.Stop();
        _pageStorageTimer.Start();
    }

    private void UpdateTitle()
    {
        var file = string.IsNullOrEmpty(_currentFile) ? null : _currentFile;
        var project = string.IsNullOrEmpty(_project) ? null : _project;
        var name = file is not null && project is not null ? $"{file} — {project}" : file ?? project ?? "Colophon";
        Title = _dirty ? name + " *" : name;
    }

    private void OnNewWindow(object? sender, CoreWebView2NewWindowRequestedEventArgs e)
    {
        e.Handled = true;
        OpenExternal(e.Uri);
    }

    /// <summary>The web addresses this window would have handed to the default browser while it ran under <c>--smoke</c>.</summary>
    internal List<string> ExternalRequests { get; } = new();

    private void OpenExternal(string address)
    {
        if (!Origins.IsWeb(address)) return;
        // A test run must never start the person's browser (it did: one tab per run): it records the request instead.
        if (IsSmoke) { ExternalRequests.Add(address); return; }
        try { Process.Start(new ProcessStartInfo(new Uri(address).AbsoluteUri) { UseShellExecute = true }); } catch { }
    }

    private static readonly System.Text.RegularExpressions.Regex EngineName = new(@"^[A-Za-z0-9][A-Za-z0-9:_.\-]{0,40}$");

    /// <summary>
    /// Builds for the page. Its Build button posts <c>{command:"build", file, engine}</c>; every line goes back to it as it comes
    /// (<c>window.__colophonHost.line</c>) and the end as one <c>{ok, seconds, pdf, output}</c> (<c>window.__colophonHost.done</c>),
    /// where <c>pdf</c> is the built file's path inside the project. The page shows the log and the PDF itself.
    /// </summary>
    internal async Task BuildAsync(string? requested = null, string? engine = null)
    {
        if (_building)
        {
            await PageLineAsync("A build is already running.");
            await PageDoneAsync(false, 0, null, "");
            return;
        }
        _building = true;
        _buildText.Clear();
        _build = new CancellationTokenSource();
        try { await BuildCoreAsync(requested, engine); }
        catch (OperationCanceledException) { await FailAsync("The build was stopped."); }
        catch (Exception ex) { await FailAsync("BUILD FAILED: " + ex.Message); }
        finally
        {
            _building = false;
            _build?.Dispose();
            _build = null;
        }
    }

    private async Task FailAsync(string why)
    {
        await LineAsync(why);
        await PageDoneAsync(false, 0, null, "");
    }

    private async Task LineAsync(string line)
    {
        _buildText.AppendLine(line);
        await PageLineAsync(line);
    }

    private Task PageLineAsync(string line) =>
        EvalAsync("window.__colophonHost && window.__colophonHost.line(" + JsonSerializer.Serialize(line) + ")");

    private Task PageDoneAsync(bool ok, double seconds, string? pdf, string output) =>
        EvalAsync("window.__colophonHost && window.__colophonHost.done(" +
                  JsonSerializer.Serialize(new { ok, seconds, pdf, output }) + ")");

    private async Task BuildCoreAsync(string? requested, string? engine)
    {
        var root = _folder;
        if (!_webReady || _serve is null || root is null)
        {
            await FailAsync("Open a folder before building.");
            return;
        }
        if (!await SavePageAsync(SaveForBuild))
        {
            await FailAsync("Build cancelled: the page has changes that could not be saved. A file may have changed on disk.");
            return;
        }

        var relative = !string.IsNullOrWhiteSpace(requested) ? requested : (_currentFile ?? _main);
        if (string.IsNullOrEmpty(relative))
        {
            await FailAsync("Build cancelled: the studio is on no file.");
            return;
        }
        if (!IsText(relative))
        {
            await FailAsync("Build cancelled: " + relative + " is not a text file.");
            return;
        }

        string file;
        try { file = Path.GetFullPath(Path.Combine(root, relative.Replace('/', '\\'))); }
        catch (Exception ex)
        {
            await FailAsync("Build cancelled: " + ex.Message);
            return;
        }
        if (!file.StartsWith(Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar,
                             StringComparison.OrdinalIgnoreCase) || !File.Exists(file))
        {
            await FailAsync("Build cancelled: " + relative + " is not in this folder.");
            return;
        }

        var words = new List<string>();
        if (!string.IsNullOrEmpty(engine))
        {
            if (EngineName.IsMatch(engine)) { words.Add("-e"); words.Add(engine); }
            else await LineAsync("The engine name was not used: " + engine);
        }

        var working = Path.GetDirectoryName(file)!;
        var argument = Path.GetFileName(file);
        var command = PdfmdLocator.Find();
        words.Add(BuildRunner.FileArgument(argument));
        await LineAsync("$ " + PdfmdLocator.Display(command, working, words.ToArray()));

        var outcome = await BuildRunner.RunAsync(command, working, argument, root, _job,
            Math.Max(30, _settings.BuildTimeoutSeconds),
            line => Dispatcher.InvokeAsync(() => LineAsync(line)),
            _build!.Token, words.Take(words.Count - 1).ToArray());

        if (!outcome.Ok)
        {
            var why = outcome.CouldNotStart || outcome.TimedOut ? outcome.Error : "exit status " + outcome.ExitCode;
            await LineAsync("");
            await FailAsync("BUILD FAILED: " + why);
            return;
        }
        if (outcome.PdfPath is null)
        {
            await FailAsync("pdfmd exited 0 but named no PDF, so there is nothing to show.");
            return;
        }

        var pdf = Path.GetFullPath(outcome.PdfPath);
        var inside = Path.GetRelativePath(root, pdf);
        if (inside.StartsWith("..", StringComparison.Ordinal) || Path.IsPathRooted(inside) || !File.Exists(pdf))
        {
            await FailAsync("pdfmd wrote " + pdf + ", which is outside the project folder, so the studio cannot show it.");
            return;
        }
        _lastPdf = pdf;
        await PageDoneAsync(true, outcome.Seconds, inside.Replace('\\', '/'), Path.GetFileName(pdf));
    }

    internal static bool IsText(string path)
    {
        var extension = Path.GetExtension(path).ToLowerInvariant();
        return extension is not (".pdf" or ".png" or ".jpg" or ".jpeg" or ".gif" or ".svg" or ".webp");
    }

    // The page's ways to save. Each answers whether something is left: for a build the texts count, for a window that closes also lines that wait for a choice.
    private const string SaveForBuild = "window.appSaveForBuild ? window.appSaveForBuild() : window.appSaveAll().then(function(r){return r.dirty})";
    private const string SaveEveryTab = "window.appSaveAll().then(function(r){return r.dirty})";
    private const string SaveWhatThePauseWould = "window.appSettle ? window.appSettle() : window.appDirty()";

    private async Task<bool> SavePageAsync(string call)
    {
        if (!_webReady) return true;
        // each call has an answer of its own: a build and a window that closes can wait at the same time
        var slot = "window.__left" + (++_saveCalls).ToString(System.Globalization.CultureInfo.InvariantCulture);
        var deadline = DateTime.UtcNow.AddSeconds(Math.Max(3, _settings.SaveTimeoutSeconds));
        await EvalAsync(slot + " = null; new Promise(function(done){done(" + call + ")})" +
            ".then(function(left){" + slot + " = !!left}, function(){" + slot + " = true}); 0", deadline - DateTime.UtcNow);
        while (DateTime.UtcNow < deadline)
        {
            var left = await EvalBoolAsync(slot, deadline - DateTime.UtcNow);
            if (left is not null) return left == false;
            await Task.Delay(50);
        }
        return false;
    }

    private async Task<bool> MayLeaveAsync(string what)
    {
        if (_leaving) return false;
        _leaving = true;
        try { return await AskToLeaveAsync(what); }
        finally { _leaving = false; }
    }

    /// <summary>Whether the page has unsaved changes; null when it gave no answer within <c>PageAnswerSeconds</c>.</summary>
    private async Task<bool?> PageDirtyAsync()
    {
        var raw = await EvalAsync("window.appDirty ? window.appDirty() : null", TimeSpan.FromSeconds(Math.Max(1, _settings.PageAnswerSeconds)));
        return raw switch { null => null, "true" => true, "false" => false, _ => _dirty };      // "null": a page without appDirty, such as the welcome page
    }

    /// <summary>A page that hangs can neither save nor say what is unsaved, so only the person can let the window go.</summary>
    private bool LeaveSilentPage(string what) =>
        Ask("The page does not answer, so Colophon cannot tell whether everything is saved.\n\n" + what +
            " anyway? Changes that are not saved are lost.", MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No) == MessageBoxResult.Yes;

    /// <summary>Stands in for the person at the window's questions under <c>--smoke</c>.</summary>
    internal Func<string, MessageBoxResult>? AnswerForSmoke { get; set; }

    private MessageBoxResult Ask(string text, MessageBoxButton buttons, MessageBoxImage image, MessageBoxResult byDefault = MessageBoxResult.None) =>
        AnswerForSmoke is not null ? AnswerForSmoke(text) : MessageBox.Show(this, text, "Colophon", buttons, image, byDefault);

    private async Task<bool> AskToLeaveAsync(string what)
    {
        if (!_webReady || _pageGone) return true;
        var dirty = await PageDirtyAsync();
        if (_pageGone) return true;
        if (dirty is null) return LeaveSilentPage("Go on with " + what);
        if (dirty != true || await SavePageAsync(SaveWhatThePauseWould)) return true;

        var answer = Ask("This project has changes that are not saved.\n\nSave them before " + what + "?",
            MessageBoxButton.YesNoCancel, MessageBoxImage.Warning);
        if (answer == MessageBoxResult.Cancel) return false;
        if (answer == MessageBoxResult.No) return true;
        return await SavePageAsync(SaveEveryTab);
    }

    private async Task<bool> ConfirmCloseAsync()
    {
        if (!_webReady || _pageGone) return true;
        var dirty = await PageDirtyAsync();
        if (_pageGone) return true;
        if (dirty is null) return LeaveSilentPage("Close");
        if (dirty != true || await SavePageAsync(SaveWhatThePauseWould)) return true;

        var answer = Ask("This project has changes that are not saved.\n\nSave every tab with changes before closing?",
            MessageBoxButton.YesNoCancel, MessageBoxImage.Warning);
        if (answer == MessageBoxResult.Cancel) return false;
        if (answer == MessageBoxResult.No) return true;
        if (await SavePageAsync(SaveEveryTab)) return true;
        Ask("Some changes could not be saved, or lines wait for your choice. The window stays open; the page says which.",
            MessageBoxButton.OK, MessageBoxImage.Error);
        return false;
    }

    internal async Task<bool?> EvalBoolAsync(string script, TimeSpan? limit = null)
    {
        var raw = await EvalAsync(script, limit);
        return raw switch
        {
            "true" => true,
            "false" => false,
            _ => null
        };
    }

    /// <summary>Runs a script in the page. ExecuteScriptAsync itself waits for ever on a page that hangs; with a limit the answer is null then.</summary>
    internal async Task<string?> EvalAsync(string script, TimeSpan? limit = null)
    {
        if (!_webReady) return null;
        try
        {
            var answer = Web.CoreWebView2.ExecuteScriptAsync(script);
            return limit is null ? await answer : await answer.WaitAsync(limit.Value > TimeSpan.Zero ? limit.Value : TimeSpan.Zero);
        }
        catch { return null; }
    }

    internal void CloseForSmoke()
    {
        _closingApproved = true;
        try { WindowPlacement.Save(this); } catch { }
        Close();
    }

    private async void Window_Closing(object? sender, CancelEventArgs e)
    {
        if (_closingApproved)
        {
            WindowPlacement.Save(this);
            FlushPageSettings();
            return;
        }
        e.Cancel = true;
        if (_leaving) return;
        _leaving = true;
        try
        {
            if (!await ConfirmCloseAsync()) return;
            _closingApproved = true;
            WindowPlacement.Save(this);
        }
        finally { _leaving = false; }
        // Without a page to ask, nothing above waited and this is still inside the Closing event, where WPF refuses Close().
        await System.Windows.Threading.Dispatcher.Yield();
        Close();
    }

    protected override void OnClosed(EventArgs e)
    {
        _closed = true;
        FlushPageSettings();
        _theme.Dispose();
        StopServe();
        _job.Dispose();
        try { Web.Dispose(); } catch { }
        base.OnClosed(e);
    }

    private static string NativeScript(AppSettings settings, string pageStorage, bool keepPageSettings)
    {
        var chord = settings.OpenFolderChord;
        return NativeScriptTemplate
            .Replace("@@CHORD@@", JsonSerializer.Serialize(new { ctrl = chord.Ctrl, alt = chord.Alt, shift = chord.Shift, code = chord.Code, letter = chord.Letter }))
            .Replace("@@STORE@@", pageStorage)
            .Replace("@@KEEP@@", keepPageSettings ? "true" : "false")
            .Replace("@@PREFIX@@", JsonSerializer.Serialize(PageStorage.KeyPrefix))
            .Replace("@@LABEL@@", JsonSerializer.Serialize(chord.Label))
            .Replace("@@ANSWER@@", Math.Max(0, settings.HostAnswerSeconds).ToString(System.Globalization.CultureInfo.InvariantCulture));
    }

    private const string NativeScriptTemplate = """
(function () {
  if (!window.chrome || !window.chrome.webview) return;
  window.webkit = window.webkit || {};
  window.webkit.messageHandlers = window.webkit.messageHandlers || {};
  if (!window.webkit.messageHandlers.colophon) {
    window.webkit.messageHandlers.colophon = {
      postMessage: function (m) { window.chrome.webview.postMessage(m); }
    };
  }
  // What this window can do for the page: the page shows Build, the log and the PDF itself and asks the window only to run pdfmd
  // (the lines come back through line(), the end through done()) and to open a folder (the File menu entry). The key that opens a folder
  // is a setting (OpenFolderKey), found by its position (e.code) so a Russian or Greek layout works; Ctrl+B is Bold in the page.
  window.__colophonHost = {
    build: true, openFolder: true, onLine: null, onDone: null,
    keys: { openFolder: @@CHORD@@ }, openFolderLabel: @@LABEL@@, answerSeconds: @@ANSWER@@,
    line: function (text) { if (this.onLine) this.onLine(text); },
    done: function (result) { if (this.onDone) this.onDone(result); }
  };
  // The page keeps its settings in localStorage, which belongs to the origin and so to the port of this run's server. The window
  // keeps a copy of the page's own keys, puts the ones this origin lacks back before the page starts, and hears every later change.
  if (@@KEEP@@) {
    var prefix = @@PREFIX@@, seed = @@STORE@@, ls = window.localStorage, proto = Storage.prototype;
    try {
      Object.keys(seed).forEach(function (k) { if (ls.getItem(k) === null) ls.setItem(k, seed[k]); });
    } catch (e) { }
    var tell = function (m) { try { window.chrome.webview.postMessage(m); } catch (e) { } };
    var setItem = proto.setItem, removeItem = proto.removeItem, clear = proto.clear;
    proto.setItem = function (k, v) {
      setItem.apply(this, arguments);
      if (this === ls && String(k).indexOf(prefix) === 0) tell({ type: 'storage', op: 'set', key: String(k), value: String(v) });
    };
    proto.removeItem = function (k) {
      removeItem.apply(this, arguments);
      if (this === ls && String(k).indexOf(prefix) === 0) tell({ type: 'storage', op: 'remove', key: String(k) });
    };
    proto.clear = function () {
      clear.apply(this, arguments);
      if (this === ls) tell({ type: 'storage', op: 'clear' });
    };
  }
  window.__colophonKey = function (e) {
    var c = window.__colophonHost.keys.openFolder;
    if (!c) return null;
    if (!!(e.ctrlKey || e.metaKey) !== c.ctrl || !!e.altKey !== c.alt || !!e.shiftKey !== c.shift) return null;
    var hit = e.code ? e.code === c.code : (e.key || '').toLowerCase() === c.letter;
    return hit ? 'openFolder' : null;
  };
  window.addEventListener('keydown', function (e) {
    var command = window.__colophonKey(e);
    if (!command) return;
    e.preventDefault();
    e.stopPropagation();
    window.chrome.webview.postMessage({ type: 'command', command: command });
  }, true);
})();
""";
}
