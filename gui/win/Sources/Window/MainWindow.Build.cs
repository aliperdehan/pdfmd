using System.IO;
using System.Text.Json;
using System.Windows;

namespace ColophonWin;

// Builds that the page asks for: the window runs pdfmd and hands its lines and its PDF back.
public partial class MainWindow
{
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
}
