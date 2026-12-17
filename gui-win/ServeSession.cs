using System.Diagnostics;
using System.Text;
using System.Text.Json;

namespace ColophonWin;

public sealed record ServeInfo(string Url, int Port, string Token);

/// <summary>One <c>pdfmd --serve FOLDER</c> child: its address once it prints one, what it wrote to stderr, and when it stopped.</summary>
public sealed class ServeSession : IDisposable
{
    private readonly StringBuilder _error = new();
    private readonly object _gate = new();
    private readonly TaskCompletionSource<ServeInfo> _started = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private int _exitHandled;
    private int _errorLimit = 20000;
    private bool _disposed;

    public Process Process { get; }
    public ServeInfo Info { get; private set; } = new("", 0, "");
    public string Folder { get; }
    public string CommandLine { get; }

    /// <summary>Set when the server could not be put in the window's job: it then outlives a crash of the shell.</summary>
    public string? JobWarning { get; private set; }

    /// <summary>Raised once when the server stops by itself after it was running (not when the window stops it).</summary>
    public event Action<int>? Stopped;

    private ServeSession(Process process, string folder, string commandLine)
    {
        Process = process;
        Folder = folder;
        CommandLine = commandLine;
    }

    /// <summary>Everything the server wrote to stderr so far (the first characters, up to the limit the settings give).</summary>
    public string ErrorText
    {
        get { lock (_gate) return _error.ToString(); }
    }

    /// <summary>True once the server process has ended, whether or not <see cref="Stopped"/> was raised yet.</summary>
    public bool HasExited
    {
        get { try { return Process.HasExited; } catch { return true; } }
    }

    public int ExitCode
    {
        get { try { return Process.ExitCode; } catch { return -1; } }
    }

    public static async Task<ServeSession> StartAsync(string folder, ChildJob job, int timeoutSeconds, CancellationToken cancellation,
                                                      int errorCharacters = 20000)
    {
        var command = PdfmdLocator.Find();
        var arguments = new[] { "--serve", folder };
        var start = PdfmdLocator.StartInfo(command, folder, arguments);
        start.Environment["PDFMD_SERVE_PARENT"] = Environment.ProcessId.ToString(System.Globalization.CultureInfo.InvariantCulture);
        var process = new Process { StartInfo = start, EnableRaisingEvents = true };
        var session = new ServeSession(process, folder, PdfmdLocator.Display(command, folder, arguments)) { _errorLimit = errorCharacters };

        // Every handler is in place before the process starts, so no output line and no exit can be missed.
        process.OutputDataReceived += (_, e) => session.OnOutput(e.Data);
        process.ErrorDataReceived += (_, e) => session.OnError(e.Data);
        process.Exited += (_, _) => session.OnExited();

        try
        {
            if (!process.Start()) throw new InvalidOperationException("pdfmd did not start.");
        }
        catch (Exception ex)
        {
            process.Dispose();
            throw new InvalidOperationException("pdfmd could not be started: " + ex.Message, ex);
        }

        session.JobWarning = job.Assign(process) ? null : job.Warning;
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        if (process.HasExited) session.OnExited();   // it ended before anything could be said about it

        try
        {
            session.Info = await session._started.Task.WaitAsync(TimeSpan.FromSeconds(timeoutSeconds), cancellation);
            return session;
        }
        catch (Exception ex)
        {
            Kill(process);
            await Task.Delay(100, CancellationToken.None);
            var detail = Detail(session.ErrorText);
            session._disposed = true;
            throw ex switch
            {
                TimeoutException => new InvalidOperationException(
                    $"pdfmd --serve did not print a URL within {timeoutSeconds} s" + detail, ex),
                OperationCanceledException => new InvalidOperationException("Starting pdfmd --serve was cancelled.", ex),
                ServeStoppedException stopped => new InvalidOperationException(
                    $"pdfmd --serve stopped before it printed a URL (exit status {stopped.ExitCode})" + detail, ex),
                _ => ex
            };
        }
    }

    private void OnOutput(string? data)
    {
        if (data is null) return;
        var line = data.Trim();
        if (!line.StartsWith('{')) return;
        try
        {
            using var document = JsonDocument.Parse(line);
            var root = document.RootElement;
            var url = root.GetProperty("url").GetString();
            var port = root.GetProperty("port").GetInt32();
            var token = root.GetProperty("token").GetString();
            if (!string.IsNullOrEmpty(url) && !string.IsNullOrEmpty(token))
                _started.TrySetResult(new ServeInfo(url, port, token));
        }
        catch (Exception ex) when (ex is JsonException or KeyNotFoundException or InvalidOperationException or FormatException)
        {
        }
    }

    private void OnError(string? data)
    {
        if (data is null) return;
        lock (_gate)
        {
            if (_error.Length < _errorLimit) _error.AppendLine(data);
        }
    }

    private void OnExited()
    {
        if (Interlocked.Exchange(ref _exitHandled, 1) == 1) return;
        try { Process.WaitForExit(); } catch { }   // lets the redirected output and error lines that are still coming arrive first
        var code = ExitCode;
        // A line the server printed just before it ended may still be on its way; the start task is settled first so a
        // started server that then stops is reported as stopped, and one that never started as a failed start.
        if (!_started.Task.IsCompleted) { _started.TrySetException(new ServeStoppedException(code)); return; }
        if (!_disposed) Stopped?.Invoke(code);
    }

    private sealed class ServeStoppedException : Exception
    {
        public ServeStoppedException(int exitCode) : base("pdfmd --serve stopped") => ExitCode = exitCode;
        public int ExitCode { get; }
    }

    private static string Detail(string error) =>
        string.IsNullOrWhiteSpace(error) ? "." : ":\n" + error.Trim();

    /// <summary>The last non-empty line the server wrote to stderr, or an empty string.</summary>
    public string LastErrorLine()
    {
        var lines = ErrorText.Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).ToArray();
        return lines.Length == 0 ? "" : lines[^1];
    }

    private static void Kill(Process process)
    {
        try
        {
            if (!process.HasExited) process.Kill(entireProcessTree: true);
            process.WaitForExit(3000);
        }
        catch
        {
        }
    }

    public void Dispose()
    {
        if (_disposed && HasExited) return;
        _disposed = true;
        Kill(Process);
        Process.Dispose();
    }
}
