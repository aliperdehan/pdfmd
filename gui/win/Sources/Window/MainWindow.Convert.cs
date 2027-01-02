using System.IO;
using System.Net.Http;
using System.Text.Json;

namespace ColophonWin;

public partial class MainWindow
{
    internal bool HasNoServer => !_closed && !_starting && _serve == null;

    internal async Task<bool> CanReceiveConversionAsync()
    {
        bool Available() => !_closed && !_leaving && !_starting && !_pageGone && _readers == null && ServerRuns;
        if (!Available() || _serve is not { } session) return false;
        if (_archive == null) return true;
        var state = await ServerCall.TellAsync(session.Info, HttpMethod.Get, "/api/mdz", null, SaveLimit);
        return Available() && session == _serve && ServerCall.Flag(state, "protected") == false;
    }

    internal async Task TakeSelectionAsync(CommandLineTarget target)
    {
        var destination = this;
        if (!await CanReceiveConversionAsync())
        {
            destination = new MainWindow(target);
            destination.Show();
            await destination.StartAsync();
            if (!await destination.CanReceiveConversionAsync()) return;
        }
        await destination.ConvertFilesAsync(target.Conversion);
    }

    // Send only the chosen bytes to our server. Even a file in the open project is an outside file here.
    internal async Task OpenToolsAsync(bool pdfTable)
    {
        var session = _serve;
        if (session == null) return;
        var until = DateTime.UtcNow + PageLimit;
        while (!_pageReady && !_closed && session == _serve && DateTime.UtcNow < until) await Task.Delay(100);
        if (_closed || session != _serve || !_pageReady || !Origins.IsServeOrigin(Browser?.Source ?? "", session.Info.Port)) return;
        await EvalAsync(pdfTable ? "void window.appPdfTable()" : "void window.appCommand('file.convert')", PageLimit);
    }

    internal async Task ConvertFilesAsync(string[] paths)
    {
        var session = _serve;
        if (session is null) return;
        var ids = new List<object>();
        var trays = paths.All(path => string.Equals(Path.GetExtension(path), ".pdf", StringComparison.OrdinalIgnoreCase));
        var errors = new List<string>();
        foreach (var path in paths)
        {
            if (_closed || session != _serve) return;
            try
            {
                using var limit = new CancellationTokenSource(TimeSpan.FromMinutes(2));
                using var request = ServerCall.Request(session.Info, HttpMethod.Post,
                    (trays ? "/api/outside?tray=1&name=" : "/api/outside?pictures=1&name=") + Uri.EscapeDataString(Path.GetFileName(path)));
                request.Content = new StreamContent(File.OpenRead(path));
                using var response = await ServerCall.Client.SendAsync(request, limit.Token);
                var answer = ServerCall.Parsed(await response.Content.ReadAsStringAsync());
                if (!response.IsSuccessStatusCode || ServerCall.Text(answer, "id") is not { } id)
                {
                    errors.Add(ServerCall.Text(answer, "error") ?? response.ReasonPhrase);
                    continue;
                }
                ids.Add(trays ? new { upload = id, name = Path.GetFileName(path) } : id);
                _originals[id] = path;
                // The desktop app alone knows the original folder. Send each picture under the document id.
                if (!answer!.Value.TryGetProperty("wanted", out var names) || names.ValueKind != JsonValueKind.Array) continue;
                foreach (var item in names.EnumerateArray())
                {
                    if (_closed || session != _serve) return;
                    if (item.ValueKind != JsonValueKind.String || item.GetString() is not { } name) continue;
                    try
                    {
                        using var file = OwnApp.OpenPicture(Path.GetDirectoryName(path)!, name);
                        if (file == null) continue;
                        using var picture = ServerCall.Request(session.Info, HttpMethod.Post,
                            "/api/outside?id=" + Uri.EscapeDataString(id) + "&name=" + Uri.EscapeDataString(name));
                        picture.Content = new StreamContent(file);
                        using var sent = await ServerCall.Client.SendAsync(picture, limit.Token);
                        if (!sent.IsSuccessStatusCode)
                        {
                            errors.Add(ServerCall.Text(ServerCall.Parsed(await sent.Content.ReadAsStringAsync()), "error") ?? sent.ReasonPhrase);
                            if ((int)sent.StatusCode == 413) break;
                        }
                    }
                    catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException)
                    {
                        // A missing or unreadable picture stays on the page's list after conversion.
                    }
                }
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or HttpRequestException or OperationCanceledException)
            {
                errors.Add(Path.GetFileName(path) + ": " + ex.Message);
            }
        }
        var until = DateTime.UtcNow + PageLimit;
        while (!_pageReady && !_closed && session == _serve && DateTime.UtcNow < until) await Task.Delay(100);
        if (_closed || session != _serve) return;
        if (!_pageReady || !Origins.IsServeOrigin(Browser?.Source ?? "", session.Info.Port))
        {
            Status("Convert could not reach the page.");
            return;
        }
        await EvalAsync("void window.appConvertOutside(" + JsonSerializer.Serialize(ids) + ")", PageLimit);
        if (errors.Count > 0) Status(string.Join(" / ", errors));
    }
}
