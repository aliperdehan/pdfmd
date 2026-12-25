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

        Check("version: the one Colophon version, read from the Mac app's Settings.swift, is in this program", () =>
        {
            var text = System.Reflection.Assembly.GetExecutingAssembly()
                .GetCustomAttributes(typeof(System.Reflection.AssemblyInformationalVersionAttribute), false)
                .Cast<System.Reflection.AssemblyInformationalVersionAttribute>().FirstOrDefault()?.InformationalVersion ?? "";
            if (!System.Text.RegularExpressions.Regex.IsMatch(text, @"^[0-9]+\.[0-9]+\.[0-9]+$") || text == "0.0.0")
                throw new Exception("the version is '" + text + "': gui/win/ColophonWin.csproj could not read appVersion from gui/mac/Sources/Settings/Settings.swift");
            output.WriteLine("      Colophon " + text);
        });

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

        Check("pdfmd: the one installed beside the window is found, with only the tools that are there", () =>
        {
            var dir = Scratch();
            try
            {
                True(PdfmdLocator.Installed(dir) is null, "an empty folder has none");
                var site = Directory.CreateDirectory(Path.Combine(dir, "python", "site-packages")).FullName;
                File.WriteAllText(Path.Combine(dir, "python", "python.exe"), "");
                True(PdfmdLocator.Installed(dir) is null, "Python alone is not pdfmd");
                File.WriteAllText(Path.Combine(site, "pdfmd.py"), "");
                var typst = Directory.CreateDirectory(Path.Combine(dir, "tools", "typst")).FullName;
                var info = PdfmdLocator.StartInfo(PdfmdLocator.Installed(dir)!, dir, "--serve", "x");
                Equal(Path.Combine(dir, "python", "python.exe"), info.FileName, "the program");
                Equal("-X|utf8|" + Path.Combine(site, "pdfmd.py") + "|--serve|x", string.Join("|", info.ArgumentList), "the words");
                Equal(typst + Path.PathSeparator + Environment.GetEnvironmentVariable("PATH"), info.Environment["PATH"], "PATH");
            }
            finally { Directory.Delete(dir, true); }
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

        Check("page settings: what the page set is written, read back by the next run, and a change of a key is kept", () =>
        {
            var dir = Scratch();
            try
            {
                var file = Path.Combine(dir, "page-settings.json");
                var first = PageStorage.Load(file, 100000);
                True(first.Set("app.layout", "\"editor\""), "set layout");
                True(first.Set("app.side", "false"), "set side");
                True(first.Set("app.layout", "\"preview\""), "change layout");
                True(first.Save(), "save");
                var second = PageStorage.Load(file, 100000);
                Equal(2, second.Count, "keys after a restart");
                Equal("\"preview\"", second.Get("app.layout"), "the changed value");
                Equal("false", second.Get("app.side"), "side");
                True(second.Remove("app.side"), "remove");
                True(second.Save(), "save again");
                Equal(1, PageStorage.Load(file, 100000).Count, "keys after a removal");
                second.Clear();
                True(second.Save(), "save after clear");
                Equal(0, PageStorage.Load(file, 100000).Count, "keys after a clear");
            }
            finally { try { Directory.Delete(dir, true); } catch { } }
        });

        Check("page settings: only the page's own keys are kept, a limit is kept to, and a damaged file starts empty", () =>
        {
            var dir = Scratch();
            try
            {
                var file = Path.Combine(dir, "page-settings.json");
                var storage = PageStorage.Load(file, 1000);
                True(!storage.Set("other.key", "1"), "a key of another prefix");
                True(!storage.Set("app.", "1"), "the bare prefix");
                True(storage.Set("app.a", new string('x', 900)), "a value inside the limit");
                True(!storage.Set("app.b", new string('y', 900)), "a value that would pass the limit");
                True(storage.Set("app.a", "short"), "a smaller value for the same key");
                True(storage.Set("app.b", new string('y', 900)), "room again");
                Equal(2, storage.Count, "kept keys");
                File.WriteAllText(file, "{ this is not json");
                Equal(0, PageStorage.Load(file, 1000).Count, "a damaged file");
                File.WriteAllText(file, "{\"app.x\":\"1\",\"evil\":\"2\"}");
                var loaded = PageStorage.Load(file, 1000);
                Equal(1, loaded.Count, "a file with a foreign key");
                Equal(null, loaded.Get("evil"), "the foreign key");
            }
            finally { try { Directory.Delete(dir, true); } catch { } }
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

        Check("placement: a window that sticks out of the screen is brought back whole", () =>
        {
            var screen = WindowPlacement.Bounds();
            var window = new Window();
            new WindowPlacement { Left = screen.Right - 300, Top = screen.Bottom - 200, Width = 800, Height = 600 }.ApplyTo(window);
            Near(screen.Right - 800, window.Left, "left");
            Near(screen.Bottom - 600, window.Top, "top");
            Near(800, window.Width, "width");
            Near(600, window.Height, "height");
        });

        Check("placement: a window larger than the screen is made to fit", () =>
        {
            var screen = WindowPlacement.Bounds();
            var window = new Window();
            new WindowPlacement { Left = screen.Left + 26, Top = screen.Top + 26, Width = screen.Width + 40, Height = screen.Height + 40 }.ApplyTo(window);
            Near(screen.Left, window.Left, "left");
            Near(screen.Top, window.Top, "top");
            Near(screen.Width, window.Width, "width");
            Near(screen.Height, window.Height, "height");
        });

        Check("placement: a window snapped to the edge, its unseen border outside, stays where it is", () =>
        {
            var border = WindowPlacement.UnseenBorder();
            True(border >= 7, $"the unseen border is {border} wide");
            var window = new Window();
            new WindowPlacement { Left = SystemParameters.WorkArea.Left - 7, Top = SystemParameters.WorkArea.Top, Width = 600, Height = 500 }.ApplyTo(window);
            Near(SystemParameters.WorkArea.Left - 7, window.Left, "left");
            Near(SystemParameters.WorkArea.Top, window.Top, "top");
        });

        Check("placement: the first window is centred and no larger than the screen", () =>
        {
            var window = new Window { Width = SystemParameters.WorkArea.Width + 40, Height = SystemParameters.WorkArea.Height + 40 };
            WindowPlacement.FirstTime(window);
            Equal(WindowStartupLocation.CenterScreen, window.WindowStartupLocation, "startup location");
            Near(SystemParameters.WorkArea.Width, window.Width, "width");
            Near(SystemParameters.WorkArea.Height, window.Height, "height");
        });

        Check("keys: Alt alone opens no hidden menu, Alt+Space and the other commands go on", () =>
        {
            True(MainWindow.IsLoneAlt(0x0112, 0xF100, 0), "Alt alone");
            True(MainWindow.IsLoneAlt(0x0112, 0xF103, 0), "Alt alone, with the bits Windows keeps for itself");
            True(!MainWindow.IsLoneAlt(0x0112, 0xF100, ' '), "Alt+Space");
            True(!MainWindow.IsLoneAlt(0x0112, 0xF060, 0), "close");
            True(!MainWindow.IsLoneAlt(0x0111, 0xF100, 0), "another message");
        });

        Check("title bar: the top edge resizes, its buttons are buttons, the rest moves the window", () =>
        {
            WindowFrame.Part At(double y, bool maximised = false, bool inBar = true, bool control = false, bool max = false) =>
                WindowFrame.At(y, 8, maximised, inBar, control, max);
            Equal(WindowFrame.Part.Top, At(3), "the top edge");
            Equal(WindowFrame.Part.Top, At(3, control: true), "the top edge above a button");
            Equal(WindowFrame.Part.Caption, At(20), "the bar");
            Equal(WindowFrame.Part.Client, At(20, control: true), "a button");
            Equal(WindowFrame.Part.Maximise, At(20, control: true, max: true), "the maximise button");
            Equal(WindowFrame.Part.Caption, At(0, maximised: true), "the top of a maximised window");
            Equal(WindowFrame.Part.Maximise, At(0, maximised: true, control: true, max: true), "the maximise button in the corner of the screen");
            Equal(WindowFrame.Part.Client, At(60, inBar: false), "the page");
        });

        Check("tabs: a file is named by its name, two of the same name by their paths", () =>
            Equal("report.md|parts/a.md|old/A.md", string.Join("|", TabStrip.Labels(["text/report.md", "parts/a.md", "old/A.md"])), "the labels"));

        Check("tabs: a dragged tab goes behind the tabs whose middle it has passed", () =>
        {
            Equal(0, TabStrip.PlaceFor(10, [50, 150]), "before the first");
            Equal(1, TabStrip.PlaceFor(100, [50, 150]), "between");
            Equal(2, TabStrip.PlaceFor(900, [50, 150]), "behind the last");
        });

        Check("tabs: the page's list is read, and a page without one is told from one with no file open", () =>
        {
            static IReadOnlyList<OpenFile>? Read(string json) => MainWindow.OpenFiles(System.Text.Json.JsonDocument.Parse(json).RootElement);
            True(Read("{\"tabs\":2}") is null, "a page that keeps its tabs to itself");
            Equal(0, Read("{\"open\":[]}")!.Count, "no file open");
            var files = Read("{\"open\":[{\"path\":\"a.md\",\"dirty\":true},{\"path\":\"b.md\",\"conflict\":true},{\"path\":\"a.md\"},{\"x\":1},7]}")!;
            Equal(new OpenFile("a.md", true, false), files[0], "the first");
            Equal(new OpenFile("b.md", false, true), files[1], "the second");
            Equal(2, files.Count, "how many");
        });

        Check("title bar: the page's colours are read whole or not at all", () =>
        {
            static PageLook? Read(string look) => PageLook.From(System.Text.Json.JsonDocument.Parse("{\"look\":" + look + "}").RootElement);
            const string rest = "\"text\":\"#e6e6e8\",\"dim\":\"#9a9aa2\",\"line\":\"#38393e\",\"accent\":\"#4c9aff\"}";
            var look = Read("{\"dark\":true,\"back\":\"#26272b\"," + rest);
            True(look is { Dark: true, Back: { R: 0x26, G: 0x27, B: 0x2B } }, "a dark look");
            True(Read("{\"back\":\"\"," + rest) is null, "an empty colour");
            True(Read("{\"back\":\"color-mix(in srgb, red, blue)\"," + rest) is null, "a colour only a browser can read");
            True(Read("{\"back\":\"transparent\"," + rest) is null, "a colour to see through");
            True(Read("null") is null, "no look");
        });

        Check("tabs: the list on screen follows the page's order, marks and choice", () =>
        {
            var strip = new TabStrip();
            var asked = new List<string>();
            strip.Chosen += asked.Add;
            string Shown() => string.Join(" ", strip.Tabs.Select(t => t.Label + (t.Dirty ? "*" : ""))) + " > " + strip.Current;
            strip.Show([new("a.md", false, false), new("b.md", false, false), new("c.md", false, false)], "a.md");
            Equal("a.md b.md c.md > a.md", Shown(), "three files");
            strip.Show([new("c.md", true, false), new("a.md", false, false), new("d.md", false, false)], "c.md");
            Equal("c.md* a.md d.md > c.md", Shown(), "moved, closed, opened and edited");
            Equal(0, asked.Count, "what the page chose is not asked for again");
            strip.Show([], null);
            Equal(" > ", Shown(), "none");
        });

        Check("settings: the defaults allow a build and a server", () =>
        {
            var settings = new AppSettings();
            True(settings.BuildTimeoutSeconds >= 30, "build timeout");
            True(settings.ServerStartTimeoutSeconds >= 3, "server timeout");
            True(settings.SaveTimeoutSeconds >= 3, "save timeout");
            Equal(5, settings.PageAnswerSeconds, "page answer seconds");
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

        Check("keys: a binding in the settings is read, matched by position and labelled", () =>
        {
            var plain = KeyChord.Parse("Ctrl+O");
            True(plain is { Ctrl: true, Alt: false, Shift: false, Code: "KeyO", Letter: "o" }, "Ctrl+O: " + plain);
            Equal("Ctrl+O", plain!.Label, "label");
            var odd = KeyChord.Parse(" shift + CTRL + k ");
            True(odd is { Ctrl: true, Shift: true, Code: "KeyK" }, "spaces and case: " + odd);
            Equal("Ctrl+Shift+K", odd!.Label, "label with shift");
            var fkey = KeyChord.Parse("Alt+F12");
            True(fkey is { Alt: true, Code: "F12", Letter: "" }, "Alt+F12: " + fkey);
            True(KeyChord.Parse("Ctrl+5") is { Code: "Digit5", Letter: "5" }, "Ctrl+5");
            True(plain.Matches(System.Windows.Input.Key.O, System.Windows.Input.ModifierKeys.Control), "WPF match");
            True(!plain.Matches(System.Windows.Input.Key.O, System.Windows.Input.ModifierKeys.Control | System.Windows.Input.ModifierKeys.Shift), "extra shift");
            True(!plain.Matches(System.Windows.Input.Key.B, System.Windows.Input.ModifierKeys.Control), "other key");
            foreach (var bad in new[] { "", "O", "Shift+O", "Ctrl+", "Ctrl+Ctrl+O", "Ctrl+O+P", "Ctrl+F25", "Ctrl+Enter", "Win+O" })
                True(KeyChord.Parse(bad) is null, "should be refused: [" + bad + "]");
        });

        Check("keys: an unreadable binding in the settings falls back to Ctrl+O", () =>
        {
            Equal("Ctrl+O", new AppSettings { OpenFolderKey = "nonsense" }.OpenFolderChord.Label, "fallback");
            Equal("Alt+F2", new AppSettings { OpenFolderKey = "alt+f2" }.OpenFolderChord.Label, "custom");
            var read = System.Text.Json.JsonSerializer.Deserialize<AppSettings>("{\"OpenFolderKey\":\"Ctrl+Shift+K\",\"HostAnswerSeconds\":30}");
            Equal("Ctrl+Shift+K", read!.OpenFolderChord.Label, "from the settings file");
            Equal(30, read.HostAnswerSeconds, "answer seconds from the settings file");
        });

        const string UrlLine = "echo {\"url\":\"http://127.0.0.1:1/\",\"port\":1,\"token\":\"t\"}";

        Check("serve: a server that dies before its URL is reported as stopped, with what it wrote", () =>
        {
            var message = StartFake("@echo off\r\necho no such folder 1>&2\r\nexit /b 3\r\n", 20, out _);
            True(message is not null, "the start should have failed");
            True(message!.Contains("stopped before it printed a URL (exit status 3)"), "the wording: " + message);
            True(message.Contains("no such folder"), "its stderr is in the message: " + message);
            True(!message.Contains("within"), "it is not called a timeout: " + message);
        });

        Check("serve: a server that stays silent is reported as a timeout", () =>
        {
            var message = StartFake("@echo off\r\nping -n 30 127.0.0.1 >nul\r\n", 2, out _);
            True(message is not null && message.Contains("did not print a URL within 2 s"), "the wording: " + message);
        });

        Check("serve: a server's stderr is kept and its exit is reported once, with its status", () =>
        {
            ServeSession? session = null;
            var stops = new List<int>();
            var message = StartFake("@echo off\r\n" + UrlLine + "\r\necho late warning 1>&2\r\nping -n 3 127.0.0.1 >nul\r\nexit /b 7\r\n",
                                    20, out session, s => s.Stopped += stops.Add);
            True(message is null && session is not null, "the start failed: " + message);
            try
            {
                for (var i = 0; i < 100 && !session!.HasExited; i++) Thread.Sleep(100);
                True(session!.HasExited, "the server did not end");
                Thread.Sleep(500);
                Equal("1", session.Info.Port.ToString(), "port");
                True(session.ErrorText.Contains("late warning"), "ErrorText was: [" + session.ErrorText + "]");
                Equal("late warning", session.LastErrorLine(), "last error line");
                Equal("7", string.Join(",", stops), "Stopped calls and exit status");
            }
            finally { session?.Dispose(); }
        });

        Check("serve: a server that prints its URL and ends at once still starts, and is seen to have ended", () =>
        {
            var message = StartFake("@echo off\r\n" + UrlLine + "\r\nexit /b 5\r\n", 20, out var session);
            True(message is null && session is not null, "the start failed: " + message);
            try
            {
                for (var i = 0; i < 50 && !session!.HasExited; i++) Thread.Sleep(100);
                True(session!.HasExited, "the server did not end");
                Equal(5, session.ExitCode, "exit status");
            }
            finally { session?.Dispose(); }
        });

        foreach (var dir in FakeDirs)
        {
            try { Directory.Delete(dir, true); } catch { }
        }
        output.WriteLine($"{passed} passed, {failed} failed.");
        return failed == 0 ? 0 : 1;
    }

    /// <summary>
    /// Starts a <see cref="ServeSession"/> against a fake pdfmd script with the given text. Returns null and the session when it
    /// started, or the failure message and no session. <paramref name="listen"/> runs on the session before the caller sees it.
    /// </summary>
    private static string? StartFake(string script, int timeoutSeconds, out ServeSession? session, Action<ServeSession>? listen = null)
    {
        var dir = Scratch();
        var previous = Environment.GetEnvironmentVariable("COLOPHON_PDFMD");
        try
        {
            var fake = Path.Combine(dir, "pdfmd.cmd");
            File.WriteAllText(fake, script);
            Environment.SetEnvironmentVariable("COLOPHON_PDFMD", fake);
            FakeDirs.Add(dir);
            ServeSession? made = null;
            try
            {
                made = Task.Run(() => ServeSession.StartAsync(dir, TestJob, timeoutSeconds, CancellationToken.None)).GetAwaiter().GetResult();
                if (listen is not null) listen(made);
                session = made;
                return null;
            }
            catch (InvalidOperationException ex)
            {
                session = null;
                return ex.Message;
            }
        }
        finally
        {
            Environment.SetEnvironmentVariable("COLOPHON_PDFMD", previous);
        }
    }

    // The fake scripts are read by cmd.exe line by line while they run, so their folders go at the end of the run, and the
    // servers they start must not be killed by a job that closes early.
    private static readonly List<string> FakeDirs = new();
    private static readonly ChildJob TestJob = new();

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
