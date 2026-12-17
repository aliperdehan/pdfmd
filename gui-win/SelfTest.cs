using System.IO;
using System.Windows;

namespace ColophonWin;

internal static class SelfTest
{
    public static int Run(TextWriter output)
    {
        var failed = 0;
        var passed = 0;

        void Check(string name, Action test)
        {
            try
            {
                test();
                passed++;
                output.WriteLine("ok    " + name);
            }
            catch (Exception ex)
            {
                failed++;
                output.WriteLine("FAIL  " + name + ": " + ex.Message);
            }
        }

        Check("command line: a folder is the project", () =>
        {
            var dir = Scratch();
            try
            {
                var target = CommandLineTarget.Parse(new[] { dir });
                Equal(dir, target.Folder, "folder");
                Equal(null, target.File, "file");
                Equal(null, target.Error, "error");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("command line: a file opens its folder on the file", () =>
        {
            var dir = Scratch();
            try
            {
                var file = Path.Combine(dir, "report.md");
                File.WriteAllText(file, "# Report");
                var target = CommandLineTarget.Parse(new[] { file });
                Equal(dir, target.Folder, "folder");
                Equal("report.md", target.File, "file");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("command line: no argument opens the welcome page", () =>
        {
            var target = CommandLineTarget.Parse(Array.Empty<string>());
            Equal(null, target.Folder, "folder");
            Equal(null, target.File, "file");
        });

        Check("command line: two words are refused", () =>
        {
            var target = CommandLineTarget.Parse(new[] { "a.md", "b.md" });
            True(target.Error is not null, "an error was expected");
        });

        Check("pdfmd: a .cmd on COLOPHON_PDFMD runs through cmd.exe", () =>
        {
            var dir = Scratch();
            try
            {
                var cmd = Path.Combine(dir, "fake pdfmd.cmd");
                File.WriteAllText(cmd, "@echo off\r\n");
                var command = PdfmdLocator.Command(cmd, "test");
                True(command.FileName.EndsWith("cmd.exe", StringComparison.OrdinalIgnoreCase), "cmd.exe");
                Equal(cmd, command.Script, "the script");
                Equal("/d /s /c \"\"" + cmd + "\" \"--serve\" \"D:\\\\\"\"",
                      PdfmdLocator.CmdLine(command, new[] { "--serve", "D:\\" }), "the command line (trailing backslash doubled)");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("pdfmd: a .cmd in a folder with a space gets every word whole, & and spaces included", () =>
        {
            var dir = Scratch();
            try
            {
                var folder = Path.Combine(dir, "my tools & more");
                Directory.CreateDirectory(folder);
                var cmd = Path.Combine(folder, "fake pdfmd.cmd");
                File.WriteAllText(cmd, "@echo off\r\nfor %%a in (%*) do echo [%%~a]\r\n");
                var command = PdfmdLocator.Command(cmd, "test");
                var info = PdfmdLocator.StartInfo(command, dir, "R&D report (v2).md", "a b", "--x.md");
                using var process = System.Diagnostics.Process.Start(info)!;
                var text = process.StandardOutput.ReadToEnd();
                process.WaitForExit(20000);
                Equal(0, process.ExitCode, "exit status");
                var lines = text.Split('\n').Select(l => l.TrimEnd('\r')).Where(l => l.StartsWith('[')).ToArray();
                Equal("[R&D report (v2).md]|[a b]|[--x.md]", string.Join("|", lines), "the words the script saw");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("pdfmd: a word cmd.exe would expand or cut is refused, not passed on", () =>
        {
            var command = PdfmdLocator.Command("C:\\tools\\pdfmd.cmd", "test");
            foreach (var bad in new[] { "50%.md", "%PATH%.md", "say \"hi\".md" })
            {
                var refused = false;
                try { PdfmdLocator.CmdLine(command, new[] { bad }); }
                catch (InvalidOperationException) { refused = true; }
                True(refused, "was accepted: " + bad);
            }
        });

        Check("pdfmd: the child environment asks for UTF-8", () =>
        {
            var info = PdfmdLocator.StartInfo(new PdfmdCommand("pdfmd.exe", Array.Empty<string>(), "test"), "C:\\", "--serve", "x");
            Equal("1", info.Environment["PYTHONUTF8"], "PYTHONUTF8");
            Equal("utf-8", info.Environment["PYTHONIOENCODING"], "PYTHONIOENCODING");
            Equal(2, info.ArgumentList.Count, "arguments");
        });

        Check("build: the PDF after the time and the engine is found", () =>
        {
            var dir = Scratch();
            try
            {
                var pdf = Path.Combine(dir, "report.pdf");
                File.WriteAllText(pdf, "pdf");
                var found = BuildRunner.FindMadePdf(
                    "DEFAULTS  margin\nOK    report.md > report.pdf  in 3:07  (lualatex)\n", "report.md", dir);
                Equal(Path.GetFullPath(pdf), found, "pdf");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("build: a PDF with no time is found", () =>
        {
            var dir = Scratch();
            try
            {
                var pdf = Path.Combine(dir, "out.pdf");
                File.WriteAllText(pdf, "pdf");
                var found = BuildRunner.FindMadePdf("OK    report.md > out.pdf  (typst)", "report.md", dir);
                Equal(Path.GetFullPath(pdf), found, "pdf");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("build: a relative PDF in the project root is found", () =>
        {
            var dir = Scratch();
            try
            {
                var parts = Path.Combine(dir, "parts");
                Directory.CreateDirectory(parts);
                var pdf = Path.Combine(dir, "report.pdf");
                File.WriteAllText(pdf, "pdf");
                var found = BuildRunner.FindMadePdf("OK    ../report.md > report.pdf  in 1.2 s", "intro.md", parts, dir);
                Equal(Path.GetFullPath(pdf), found, "pdf");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("build: no OK line falls back to the source's own name", () =>
        {
            var dir = Scratch();
            try
            {
                var pdf = Path.Combine(dir, "intro.pdf");
                File.WriteAllText(pdf, "pdf");
                var found = BuildRunner.FindMadePdf("no build line", "intro.md", dir);
                Equal(Path.GetFullPath(pdf), found, "pdf");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("build: a PDF that is not there is not invented", () =>
        {
            var dir = Scratch();
            try { Equal(null, BuildRunner.FindMadePdf("no build line", "intro.md", dir), "pdf"); }
            finally { Directory.Delete(dir, true); }
        });

        Check("build: the studio does not build its PDF and picture tabs", () =>
        {
            True(!MainWindow.IsText("report.pdf"), "pdf");
            True(!MainWindow.IsText("drawing.PNG"), "png");
            True(MainWindow.IsText("report.md"), "markdown");
            True(MainWindow.IsText("data.txt"), "text");
        });

        Check("build: a file name that starts with a dash is not read as an option", () =>
        {
            Equal("./--x.md", BuildRunner.FileArgument("--x.md"), "double dash");
            Equal("./-v.md", BuildRunner.FileArgument("-v.md"), "single dash");
            Equal("report.md", BuildRunner.FileArgument("report.md"), "plain name");
            Equal("my -v file.md", BuildRunner.FileArgument("my -v file.md"), "dash inside the name");
        });

        Check("origin: only http://127.0.0.1 on the server's own port may send commands", () =>
        {
            True(Origins.IsServeOrigin("http://127.0.0.1:5000/?token=abc", 5000), "the served page");
            True(Origins.IsServeOrigin("http://127.0.0.1:5000", 5000), "no path");
            True(!Origins.IsServeOrigin("http://127.0.0.1:5001/", 5000), "another port");
            True(!Origins.IsServeOrigin("http://localhost:5000/", 5000), "localhost is not the served host");
            True(!Origins.IsServeOrigin("http://127.0.0.1.example.com:5000/", 5000), "a longer host name");
            True(!Origins.IsServeOrigin("http://user@127.0.0.1:5000@example.com/", 5000), "user-info tricks");
            True(!Origins.IsServeOrigin("https://127.0.0.1:5000/", 5000), "https");
            True(!Origins.IsServeOrigin("about:blank", 5000), "the blank page");
            True(!Origins.IsServeOrigin("http://127.0.0.1:5000/", null), "no server running");
            True(!Origins.IsServeOrigin(null, 5000), "no address");
        });

        Check("origin: the window stays on the server, the blank page and its own data pages", () =>
        {
            True(Origins.MayNavigate("http://127.0.0.1:5000/a?open=x.md", 5000), "the served page");
            True(Origins.MayNavigate("about:blank", 5000), "blank");
            True(Origins.MayNavigate("data:text/html;charset=utf-8,hello", null), "a page the shell drew");
            True(Origins.MayNavigate("blob:http://127.0.0.1:5000/1234", 5000), "a blob");
            True(!Origins.MayNavigate("https://example.com/", 5000), "another site");
            True(!Origins.MayNavigate("http://127.0.0.1:6000/", 5000), "another local port");
            True(!Origins.MayNavigate("file:///C:/Windows/win.ini", 5000), "a local file");
            True(!Origins.MayNavigate("about:config", 5000), "another about: page");
            True(Origins.IsWeb("https://example.com/x") && !Origins.IsWeb("file:///C:/x") && !Origins.IsWeb("javascript:alert(1)"), "what may go to the browser");
        });

        Check("placement: a window off every screen is centred", () =>
        {
            var window = new Window();
            var placement = new WindowPlacement { Left = -20000, Top = -20000, Width = 900, Height = 700 };
            placement.ApplyTo(window);
            Equal(WindowStartupLocation.CenterScreen, window.WindowStartupLocation, "startup location");
        });

        Check("placement: a window on screen keeps its rectangle", () =>
        {
            var window = new Window();
            var placement = new WindowPlacement
            {
                Left = SystemParameters.WorkArea.Left + 20,
                Top = SystemParameters.WorkArea.Top + 20,
                Width = 800,
                Height = 600
            };
            placement.ApplyTo(window);
            Equal(WindowStartupLocation.Manual, window.WindowStartupLocation, "startup location");
            Near(SystemParameters.WorkArea.Left + 20, window.Left, "left");
            Near(SystemParameters.WorkArea.Top + 20, window.Top, "top");
            Near(800, window.Width, "width");
            Near(600, window.Height, "height");
        });

        Check("settings: the defaults allow a build and a server", () =>
        {
            var settings = new AppSettings();
            True(settings.BuildTimeoutSeconds >= 30, "build timeout");
            True(settings.ServerStartTimeoutSeconds >= 3, "server timeout");
            True(settings.SaveTimeoutSeconds >= 3, "save timeout");
            True(settings.BuildPaneHeight >= 120, "pane height");
        });

        Check("job: a child job is created and closed", () =>
        {
            using var job = new ChildJob();
            Equal(null, job.Warning, "warning");
        });

        Check("job: a child started before the assignment is adopted and dies with the job", () =>
        {
            using var job = new ChildJob();
            var info = new System.Diagnostics.ProcessStartInfo("cmd.exe") { UseShellExecute = false, CreateNoWindow = true };
            info.ArgumentList.Add("/c");
            info.ArgumentList.Add("ping -n 60 127.0.0.1 > nul");
            using var parent = System.Diagnostics.Process.Start(info)!;
            System.Diagnostics.Process? ping = null;
            for (var i = 0; i < 60 && ping is null; i++)
            {
                Thread.Sleep(100);
                foreach (var id in ChildJob.Descendants(parent.Id))
                {
                    try
                    {
                        var candidate = System.Diagnostics.Process.GetProcessById(id);
                        if (candidate.ProcessName.Equals("ping", StringComparison.OrdinalIgnoreCase)) ping = candidate;
                    }
                    catch (ArgumentException) { }
                }
            }
            True(ping is not null, "cmd.exe never started ping");
            True(!job.Contains(ping!.Id), "the child was already in the job before the assignment (no race to test)");
            True(job.Assign(parent), "assign failed: " + job.Warning);
            True(job.Contains(parent.Id), "the parent is not in the job");
            True(job.Contains(ping.Id), "the child that was already running was not adopted");
            job.Dispose();
            True(parent.WaitForExit(5000), "the parent is still running after the job closed");
            True(ping.WaitForExit(5000), "the adopted child is still running after the job closed");
        });

        output.WriteLine($"{passed} passed, {failed} failed.");
        return failed == 0 ? 0 : 1;
    }

    private static string Scratch()
    {
        var dir = Path.Combine(Path.GetTempPath(), "colophon-win-selftest-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        return dir;
    }

    private static void True(bool value, string what)
    {
        if (!value) throw new InvalidOperationException(what + " is not true");
    }

    private static void Equal<T>(T expected, T actual, string what)
    {
        if (!EqualityComparer<T>.Default.Equals(expected, actual))
            throw new InvalidOperationException($"{what}: expected {Show(expected)}, got {Show(actual)}");
    }

    private static string Show<T>(T value) => value is null ? "null" : value.ToString() ?? "null";

    private static void Near(double expected, double actual, string what)
    {
        if (Math.Abs(expected - actual) > 0.5)
            throw new InvalidOperationException($"{what}: expected {expected}, got {actual}");
    }
}
