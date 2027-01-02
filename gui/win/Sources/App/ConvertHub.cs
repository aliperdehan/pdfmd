using System.Text.Json;
using System.Windows;

namespace ColophonWin;

// Explorer can run one command per document. Collect arrivals while WebView2 starts and during an upload.
internal sealed class ConvertHub
{
    private readonly string _verb;
    private readonly List<string> _pending = new();
    private MainWindow? _window;
    private bool _sending;
    private MainWindow? _failed;      // it says that pdfmd does not start

    internal bool ForwardOrListen(string[] files, string channel = "Convert") =>
        ReaderHub.ForwardOrListen(channel, files.Length == 0 ? null : JsonSerializer.Serialize(files), Receive);

    internal void Ready(MainWindow window, string[] initial)
    {
        _window = window;
        // The window opened for these files has said why pdfmd does not start. Another one would only say it again.
        if (initial.Length > 0 && window.HasNoServer) { _failed = window; _pending.Clear(); return; }
        _pending.InsertRange(0, initial);
        _ = SendAsync();
    }

    private readonly Func<string[], MainWindow>? _create;

    internal ConvertHub(Func<string[], MainWindow>? create = null, bool merge = false)
    {
        _create = create;
        _verb = merge ? "--merge" : "--convert";
    }

    // The listener belongs to the process. Never ask for trust just to convert an unrelated file.
    private async Task<MainWindow?> DestinationAsync(MainWindow first)
    {
        if (await first.CanReceiveConversionAsync()) return first;
        foreach (var next in Application.Current.Windows.OfType<MainWindow>().ToArray())
            if (next != first && await next.CanReceiveConversionAsync()) return next;

        if (Application.Current.Dispatcher.HasShutdownStarted) return null;
        var args = new[] { _verb, _pending[0] };
        var window = _create?.Invoke(args) ?? new MainWindow(CommandLineTarget.Parse(args));
        window.Show();
        // Tried anew for each selection, since pdfmd may be there by now; the window that said it was not gives its place to this one.
        if (_failed is { IsGone: false, HasNoServer: true }) _failed.Close();
        await window.StartAsync();
        if (window.HasNoServer) _failed = window;
        return await window.CanReceiveConversionAsync() ? window : null;
    }

    private bool Receive(string message)
    {
        if (Application.Current.Dispatcher.HasShutdownStarted) return false;
        string[]? files;
        try { files = JsonSerializer.Deserialize<string[]>(message); }
        catch (JsonException) { return false; }
        if (files == null || files.Any(file => string.IsNullOrWhiteSpace(file) || !System.IO.Path.IsPathRooted(file))) return false;
        var target = CommandLineTarget.Parse(new[] { _verb }.Concat(files).ToArray());
        if (target.Error != null) return false;
        _pending.AddRange(target.Conversion);
        _ = SendAsync();
        return true;
    }

    private async Task SendAsync()
    {
        if (_window == null || _sending) return;
        _sending = true;
        try
        {
            while (_pending.Count > 0)
            {
                await Task.Delay(250);
                var destination = await DestinationAsync(_window);
                if (destination == null) { _pending.Clear(); break; }      // else they would come along with a selection much later
                _window = destination;
                var paths = _pending.Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
                _pending.Clear();
                if (!_window.IsSmoke)
                {
                    if (_window.WindowState == WindowState.Minimized) _window.WindowState = WindowState.Normal;
                    _window.Activate();
                }
                await _window.ConvertFilesAsync(paths);
            }
        }
        finally { _sending = false; }
    }
}
