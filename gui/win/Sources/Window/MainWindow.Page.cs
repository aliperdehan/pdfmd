using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows;
using Microsoft.Web.WebView2.Core;

namespace ColophonWin;

// The window's side of the web page: what it may open, what it says to the window, and the script that gives it the window's functions.
public partial class MainWindow
{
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
            if (type == "frame")
            {
                TakeBar(root.TryGetProperty("framed", out var framed) && framed.ValueKind == JsonValueKind.True, PageLook.From(root));
                return;
            }
            if (type == "bar")
            {
                PressBar(root.TryGetProperty("twice", out var twice) && twice.ValueKind == JsonValueKind.True);
                return;
            }
            if (type == "barMenu")
            {
                ShowWindowMenu();
                return;
            }
            if (type == "command")
            {
                var command = root.TryGetProperty("command", out var c) ? c.GetString() : null;
                if (_readers != null) { await ReaderCommand(command, root); return; }
                if (command == "openFolder") await ChooseFolderAsync();
                else if (command == "openFile") await ChooseFileAsync();
                else if (command == "closeWindow") Close();      // asks about unsaved text and a running build, as the window's own button does
                return;
            }
            if (type == "ready") { _pageReady = true; if (_readers != null) ReportReaders(); return; }
            if (type == "place") { await SaveTextAsync(); return; }
            if (_readers != null && type == "openFile") return;
            if (_readers == null && type == "shared")
            {
                await SaveSharedAsync(ServerCall.Text(root, "name"));
                return;
            }
            if (type == "desktopResult") { await ResultMessageAsync(root); return; }
            if (type == "convertSelection" && _readers == null)
            {
                var selection = e.AdditionalObjects?.OfType<CoreWebView2File>().Select(f => f.Path).ToArray();
                if (selection?.Length > 0 && selection.All(File.Exists) && await CanReceiveConversionAsync())
                    await ConvertFilesAsync(selection);
                return;
            }
            if (type == "dropped")
            {
                // Only WebView2 supplies the paths. Never take a path from the message body.
                var paths = e.AdditionalObjects?.OfType<CoreWebView2File>().Select(f => f.Path).ToArray();
                if (paths == null || paths.Length == 0 || !paths.All(File.Exists)) return;
                var target = CommandLineTarget.Parse(paths);
                if (target.Error != null) { Status(target.Error); return; }
                if (target.Conversion.Length > 0) await TakeSelectionAsync(target);
                else if (target.File?.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase) == true)
                {
                    if (_emptyReader) await FillReaderAsync(paths[0]);
                    else await OpenReaderAsync(target, _readers == null ? null : this);
                }
                else if (_readers == null) await OpenFileAsync(paths[0]);
                else
                {
                    var studio = new MainWindow(target);
                    studio.Show();
                    await studio.StartAsync();
                }
                return;
            }
            if (type == "openFile")
            {
                OpenInOwnApp(root.TryGetProperty("path", out var p) && p.ValueKind == JsonValueKind.String ? p.GetString() : null);
                return;
            }
            if (type != "state") return;

            _pageSpoke = true;
            FollowArchive(ServerCall.Text(root, "archive"));
            _dirty = root.TryGetProperty("dirty", out var d) && d.ValueKind == JsonValueKind.True;
            _currentFile = root.TryGetProperty("cur", out var cur) && cur.ValueKind == JsonValueKind.String ? cur.GetString() : null;
            _project = root.TryGetProperty("project", out var project) && project.ValueKind == JsonValueKind.String
                ? project.GetString() : _project;
            _building = root.TryGetProperty("building", out var b) && b.ValueKind == JsonValueKind.True;
            UpdateTitle();
            if (_readers != null) (_readers.FirstOrDefault(w => w.IsVisible) ?? this).ReportReaders();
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
        var file = string.IsNullOrEmpty(_currentFile) || _archive is not null || _unsaved ? null : _currentFile;      // an .mdz goes by its own name, a new text by none
        var project = _archive is not null ? ArchiveName : string.IsNullOrEmpty(_project) ? null : _project;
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

    /// <summary>The files this window would have given to another program while it ran under <c>--smoke</c>.</summary>
    internal List<string> OutsideFiles { get; } = new();

    /// <summary>Opens a file of the project in its own app. What is not a document, or could not be opened, is shown in its folder.</summary>
    private void OpenInOwnApp(string? path)
    {
        if (_folder is null || OwnApp.Inside(_folder, path) is not { } file) return;
        if (_archive is not null) { _ = HandOverAsync(file); return; }
        OpenOutside(file, OwnApp.IsDocument(file));
    }

    private void OpenOutside(string file, bool document)
    {
        if (IsSmoke) { OutsideFiles.Add(Path.GetFileName(file) + (document ? " opens" : " in its folder")); return; }
        if (document)
        {
            try { Process.Start(new ProcessStartInfo(file) { UseShellExecute = true })?.Dispose(); return; }
            catch (System.ComponentModel.Win32Exception e) when (e.NativeErrorCode == 1223) { return; }      // the person said no to a question of Windows
            catch { }
        }
        var explorer = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "explorer.exe");
        try { Process.Start(new ProcessStartInfo(explorer, "/select,\"" + file + "\"") { UseShellExecute = false })?.Dispose(); } catch { }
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

    private static string NativeScript(AppSettings settings, string pageStorage, bool keepPageSettings, string room)
    {
        var chord = settings.OpenFolderChord;
        return NativeScriptTemplate
            .Replace("@@GIVEN@@", JsonSerializer.Serialize(Guid.NewGuid().ToString("N")))
            .Replace("@@CHORD@@", JsonSerializer.Serialize(new { ctrl = chord.Ctrl, alt = chord.Alt, shift = chord.Shift, code = chord.Code, letter = chord.Letter }))
            .Replace("@@ROOM@@", room)
            .Replace("@@STORE@@", pageStorage)
            .Replace("@@KEEP@@", keepPageSettings ? "true" : "false")
            .Replace("@@PREFIX@@", JsonSerializer.Serialize(PageStorage.KeyPrefix))
            .Replace("@@LABEL@@", JsonSerializer.Serialize(chord.Label));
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
  // What this window can do for the page: open a folder (the File menu entry), close,
  // and give a file that is no text to its own app. The page builds through the server
  // (POST /api/build), as in a browser. The key that opens a folder
  // is a setting (OpenFolderKey), found by its position (e.code) so a Russian or Greek layout works; Ctrl+B is Bold in the page.
  window.__colophonHost = {
    openFolder: true, editableFolder: true, openFile: true, closeWindow: true, openFiles: true, readerPrinting: true,
    keys: { openFolder: @@CHORD@@ }, openFolderLabel: @@LABEL@@
  };
  // The page's top row is the title bar: the page gets the room of the window's buttons (appFrame) and draws the row. It says here that it
  // does, and in which colours, for the corner with the buttons. A page that says nothing leaves the window its own bar.
  window.__colophonFrame = @@ROOM@@;
  document.addEventListener('DOMContentLoaded', function () {
    var root = document.documentElement, body = document.body, last = '';
    var say = function () {
      var reader = body.classList.contains('reader');      // the PDF reader keeps its colours and its look on the body
      var css = getComputedStyle(reader ? body : root), of = function (name) { return css.getPropertyValue('--' + name).trim(); };
      var message = {
        type: 'frame', framed: body.classList.contains('framed'),
        look: { dark: reader ? body.classList.contains('readerDark') : root.dataset.look === 'dark', back: of(!reader && body.dataset.layout === 'focus' ? 'ed-bg' : 'bg2'),
              text: of('fg') }
      };
      var now = JSON.stringify(message);
      if (now !== last) window.chrome.webview.postMessage(message);
      last = now;
    };
    var watch = new MutationObserver(say);
    watch.observe(root, { attributes: true });
    watch.observe(body, { attributes: true });
    say();
    // The page tells a press of the left button in an empty place of the row itself (bar); the right one opens the window's menu there.
    body.addEventListener('contextmenu', function (e) {
      if (!body.classList.contains('framed') || !e.target.closest('#topbar') || e.target.closest('button, .tab')) return;
      e.preventDefault();
      window.chrome.webview.postMessage({ type: 'barMenu' });
    });
  });
  // The page keeps its settings in localStorage, which belongs to the origin and so to the port of this run's server. The window
  // keeps a copy of the page's own keys and hears every change. The first page of a server gets exactly that copy: a port can come
  // round again, and its origin still holds what an old run left. When the page loads again, what it has is the newest, and stays.
  if (@@KEEP@@) {
    var prefix = @@PREFIX@@, seed = @@STORE@@, given = @@GIVEN@@, ls = window.localStorage, proto = Storage.prototype;
    try {
      if (sessionStorage.getItem('colophon.given') !== given) {
        Object.keys(ls).forEach(function (k) { if (k.indexOf(prefix) === 0 && !(k in seed)) ls.removeItem(k); });
        Object.keys(seed).forEach(function (k) { ls.setItem(k, seed[k]); });
        sessionStorage.setItem('colophon.given', given);
      }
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
  var pending = new Map(), requestNumber = 0;
  window.__colophonHost.desktop = function (action, data) {
    return new Promise(function (resolve) {
      var call = String(++requestNumber);
      pending.set(call, resolve);
      window.chrome.webview.postMessage(Object.assign({}, data, { type: 'desktopResult', action: action, call: call }));
    });
  };
  window.__colophonHost.answer = function (call, result) {
    if (pending.has(call)) pending.get(call)(result);
    pending.delete(call);
  };
  window.__colophonHost.convertSelection = function (files) {
    window.chrome.webview.postMessageWithAdditionalObjects({ type: 'convertSelection' }, files);
  };
  window.__colophonHost.dropFiles = function (files) {
    window.chrome.webview.postMessageWithAdditionalObjects({ type: 'dropped' }, files);
  };
  window.addEventListener('keydown', function (e) {
    if (window.__colophonHost.folderHandled) return;
    var command = window.__colophonKey(e);
    if (!command) return;
    e.preventDefault();
    e.stopPropagation();
    window.chrome.webview.postMessage({ type: 'command', command: command });
  }, true);
  // F3 is Find Next in Windows. Where the page has no use for it, WebView2 would open a find bar of its own over the page's.
  window.addEventListener('keydown', function (e) {
    if (e.key !== 'F3' || e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey) return;
    e.preventDefault();
    if (window.appCommand) window.appCommand(e.shiftKey ? 'edit.findPrevious' : 'edit.findNext');
  });
})();
""";
}
