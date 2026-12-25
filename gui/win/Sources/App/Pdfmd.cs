using System.Diagnostics;
using System.IO;

namespace ColophonWin;

/// <summary>
/// How to start pdfmd. <paramref name="Script"/> is set for a <c>.cmd</c> or <c>.bat</c> file, which only cmd.exe can run: then
/// <paramref name="FileName"/> is cmd.exe and the whole command line is built by <see cref="PdfmdLocator.CmdLine"/>.
/// <paramref name="Tools"/> are the folders of the programs that were installed with it (Pandoc, Typst): pdfmd finds these first.
/// </summary>
public sealed record PdfmdCommand(string FileName, IReadOnlyList<string> Prefix, string Display, string? Script = null, IReadOnlyList<string>? Tools = null);

public static class PdfmdLocator
{
    public static PdfmdCommand Find()
    {
        var given = Environment.GetEnvironmentVariable("COLOPHON_PDFMD");
        if (!string.IsNullOrWhiteSpace(given))
        {
            var path = given.Trim().Trim('"');
            if (!File.Exists(path)) throw new FileNotFoundException("COLOPHON_PDFMD names no file: " + path);
            return Command(path, "COLOPHON_PDFMD");
        }

        if (Installed(AppContext.BaseDirectory) is { } installed) return installed;

        var names = new[] { "pdfmd.exe", "pdfmd.cmd", "pdfmd.bat" };
        foreach (var folder in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator))
        {
            if (string.IsNullOrWhiteSpace(folder)) continue;
            foreach (var name in names)
            {
                var candidate = Path.Combine(folder.Trim().Trim('"'), name);
                if (File.Exists(candidate)) return Command(candidate, "PATH");
            }
        }

        throw new FileNotFoundException("pdfmd was not found on PATH. Install it (pip install -e . in the pdfmd clone), " +
                                        "or set COLOPHON_PDFMD to its executable.");
    }

    /// <summary>The pdfmd that the installer puts beside the window (installer/build.ps1), with the tools the person chose; null without one.</summary>
    internal static PdfmdCommand? Installed(string folder)
    {
        var python = Path.Combine(folder, "python", "python.exe");
        var script = Path.Combine(folder, "python", "site-packages", "pdfmd.py");
        if (!File.Exists(python) || !File.Exists(script)) return null;
        var tools = new[] { "pandoc", "typst" }.Select(name => Path.Combine(folder, "tools", name)).Where(Directory.Exists).ToArray();
        // This Python is closed to the environment (its ._pth file), so PYTHONUTF8 does not reach it and the option is given here.
        return new PdfmdCommand(python, new[] { "-X", "utf8", script }, script + " (installed with Colophon)", null, tools);
    }

    internal static PdfmdCommand Command(string path, string source)
    {
        var full = Path.GetFullPath(path);
        var extension = Path.GetExtension(full).ToLowerInvariant();
        if (extension is ".cmd" or ".bat")
        {
            var shell = Environment.GetEnvironmentVariable("ComSpec") ?? "cmd.exe";
            return new PdfmdCommand(shell, new[] { "/d", "/s", "/c" }, $"{full} ({source})", full);
        }
        return new PdfmdCommand(full, Array.Empty<string>(), $"{full} ({source})");
    }

    public static ProcessStartInfo StartInfo(PdfmdCommand command, string workingDirectory, params string[] arguments)
    {
        var info = new ProcessStartInfo
        {
            FileName = command.FileName,
            WorkingDirectory = workingDirectory,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = new System.Text.UTF8Encoding(false),
            StandardErrorEncoding = new System.Text.UTF8Encoding(false)
        };
        if (command.Script is not null)
        {
            info.Arguments = CmdLine(command, arguments);
        }
        else
        {
            foreach (var prefix in command.Prefix) info.ArgumentList.Add(prefix);
            foreach (var argument in arguments) info.ArgumentList.Add(argument);
        }
        if (command.Tools is { Count: > 0 } tools)
            info.Environment["PATH"] = string.Join(Path.PathSeparator, tools.Append(Environment.GetEnvironmentVariable("PATH") ?? ""));
        info.Environment["PYTHONUTF8"] = "1";
        info.Environment["PYTHONIOENCODING"] = "utf-8";
        return info;
    }

    /// <summary>
    /// The one command line cmd.exe gets for a .cmd or .bat script: <c>/d /s /c "script word word"</c>. With <c>/s</c> cmd strips
    /// exactly the outer pair of quotes, and every word inside is quoted, so spaces and <c>&amp; | ^ &lt; &gt; ( )</c> stay literal
    /// (the file names <c>R&amp;D.md</c> and <c>my report.md</c> work). A word that ends in backslashes has them doubled, as the
    /// program the script starts reads a quote after a backslash as part of the word. Two things cannot be quoted: a percent
    /// sign (cmd expands <c>%NAME%</c> even inside quotes) and a double quote; such a word is refused with the way out.
    /// </summary>
    public static string CmdLine(PdfmdCommand command, IEnumerable<string> arguments)
    {
        if (command.Script is null) throw new InvalidOperationException("not a script command");
        var words = new List<string> { command.Script };
        words.AddRange(arguments);
        var quoted = words.Select(CmdWord);
        return string.Join(" ", command.Prefix) + " \"" + string.Join(" ", quoted) + "\"";
    }

    private static string CmdWord(string word)
    {
        if (word.IndexOfAny(new[] { '%', '"', '\r', '\n' }) >= 0)
            throw new InvalidOperationException(
                $"\"{word}\" has a percent sign, a quote or a line break, which cannot be passed safely through a .cmd or .bat file. " +
                "Point COLOPHON_PDFMD at pdfmd.exe instead, or rename the file.");
        var trailing = word.Length - word.TrimEnd('\\').Length;
        return "\"" + word + new string('\\', trailing) + "\"";
    }

    public static string Display(PdfmdCommand command, string workingDirectory, IEnumerable<string> arguments)
    {
        if (command.Script is not null) return command.FileName + " " + CmdLine(command, arguments);
        var words = new List<string> { command.FileName };
        words.AddRange(command.Prefix);
        words.AddRange(arguments);
        return string.Join(" ", words.Select(Quote));
    }

    public static string Quote(string word) =>
        word.Length > 0 && !word.Any(char.IsWhiteSpace) && !word.Contains('"') ? word : "\"" + word.Replace("\"", "\\\"") + "\"";
}
