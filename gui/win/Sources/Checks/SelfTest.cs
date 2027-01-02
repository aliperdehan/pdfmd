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

        Check("version: the one Colophon version, read from the page, is in this program", () =>
        {
            var text = System.Reflection.Assembly.GetExecutingAssembly()
                .GetCustomAttributes(typeof(System.Reflection.AssemblyInformationalVersionAttribute), false)
                .Cast<System.Reflection.AssemblyInformationalVersionAttribute>().FirstOrDefault()?.InformationalVersion ?? "";
            if (!System.Text.RegularExpressions.Regex.IsMatch(text, @"^[0-9]+\.[0-9]+\.[0-9]+$") || text == "0.0.0")
                throw new Exception("the version is '" + text + "': gui/win/ColophonWin.csproj could not read colophon-version from gui/web/index.html");
            output.WriteLine("      Colophon " + text);
        });

        Check("Convert: fallback, exclusive names and undo receipts", () =>
        {
            var dir = Scratch();
            try
            {
                var settings = Path.Combine(dir, "save.json");
                True(Destination.Read(settings).Mode == "beside", "default");
                new Destination { Mode = "folder", Folder = dir }.Remember(settings);
                Equal(dir, Destination.Read(settings).Folder, "remember folder");
                new Destination { Mode = "ask" }.Remember(settings);
                Equal("ask", Destination.Read(settings).Mode, "ask");
                var name = "Текст.txt";
                File.WriteAllText(Path.Combine(dir, name), "mine");
                var copy = DesktopResult.Save(Path.Combine(dir, "missing"), () => dir, name, [65]);
                True(copy.Fallback, "fallback");
                Equal("Текст-2.txt", Path.GetFileName(copy.FileName), "free name");
                Equal("mine", File.ReadAllText(Path.Combine(dir, name)), "original");
                True(copy.Unchanged(), "fresh");
                File.WriteAllText(copy.FileName, "B");
                True(!copy.Unchanged(), "changed");
                try { DesktopResult.Save(dir, () => dir, "../escape.txt", [65]); throw new Exception("unsafe name"); }
                catch (ArgumentException) { }
            }
            finally { Directory.Delete(dir, true); }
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

        Check("Explorer: never open the selected file or its folder as a project", () =>
        {
            var dir = Scratch();
            try
            {
                var file = Path.Combine(dir, "Два слова.MD");
                File.WriteAllText(file, "# Report");
                var target = CommandLineTarget.Parse(new[] { "--convert", file });
                Equal(file, target.Conversion.Single(), "outside file");
                var second = Path.Combine(dir, "note.rtf");
                File.WriteAllText(second, "");
                True(CommandLineTarget.Parse(new[] { "--convert", file, second, file }).Conversion.SequenceEqual(new[] { file, second }), "multiple files in order");
                Equal(null, target.Folder, "project folder");
                Equal(null, target.File, "project file");
                Equal(null, target.Error, "error");
                var archive = Path.Combine(dir, "Мой архив.MDZ");
                File.WriteAllText(archive, "");
                var mixed = CommandLineTarget.Parse(new[] { "--convert", archive, file, archive });
                True(mixed.Conversion.SequenceEqual(new[] { archive, file }), "MDZip and text in selection order");
                True(CommandLineTarget.Parse(new[] { "--convert", dir }).Error != null, "reject folders");
                True(CommandLineTarget.Parse(new[] { "--convert" }).Error != null, "require a selection");
                True(CommandLineTarget.Parse(new[] { "--convert", file + ".docx" }).Error != null, "require an existing file");
                var pdf = file + ".pdf";
                File.WriteAllText(pdf, "");
                True(CommandLineTarget.Parse(new[] { "--merge", pdf }).Conversion.SequenceEqual(new[] { pdf }),
                    "one invocation per selected PDF goes to the table");
                True(CommandLineTarget.Parse(new[] { "--merge", pdf, file }).Error != null, "Merge rejects mixed files");
                True(CommandLineTarget.Parse(new[] { pdf }).File != null, "ordinary single PDF still opens the reader");
                Equal(2, CommandLineTarget.Parse(new[] { pdf, file }).Conversion.Length, "ordinary mixed selection");
                True(CommandLineTarget.Parse(new[] { "--convert", pdf }).Error != null, "reject unsupported input");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("taskbar: four distinct destinations", () =>
        {
            var tasks = ShellTasks.Items("colophon-win.exe").ToArray();
            Equal(4, tasks.Length, "task count");
            True(tasks.Select(t => ShellTasks.Destination(new[] { t.Arguments })).SequenceEqual(
                new[] { "--new-text", "--read-pdf", "--convert-files", "--pdf-table" }), "launch each destination");
            Equal(null, ShellTasks.Destination(new[] { "--pdf-table", "x.pdf" }), "do not swallow file arguments");
        });

        Check("command line: no argument opens the welcome page", () =>
        {
            var target = CommandLineTarget.Parse(Array.Empty<string>());
            Equal(null, target.Folder, "folder");
            Equal(null, target.File, "file");
        });

        Check("first start: it is due once, and only without a file or folder", () =>
        {
            var before = Environment.GetEnvironmentVariable("COLOPHON_DATA_DIR");
            var dir = Scratch();
            try
            {
                Environment.SetEnvironmentVariable("COLOPHON_DATA_DIR", dir);
                True(FirstStart.IsDue(CommandLineTarget.Parse(Array.Empty<string>())), "the first start without a file");
                True(!FirstStart.IsDue(CommandLineTarget.Parse(new[] { dir })), "a folder is opened at once");
                FirstStart.Done();
                True(!FirstStart.IsDue(CommandLineTarget.Parse(Array.Empty<string>())), "the second start");
            }
            finally
            {
                Environment.SetEnvironmentVariable("COLOPHON_DATA_DIR", before);
                Directory.Delete(dir, true);
            }
        });

        Check("first start: the line about a download names the program and never more than has arrived", () =>
        {
            var names = new Dictionary<string, string> { ["pandoc"] = "Pandoc" };
            const string say = "Installing {{program}}, {{done}} of {{mb}} MB";
            System.Text.Json.JsonElement Queue(string rows) => ServerCall.Parsed("{\"queue\":[" + rows + "]}")!.Value;
            var fetching = Queue("{\"id\":\"typst\",\"state\":\"waiting\"},{\"id\":\"pandoc\",\"state\":\"fetching\",\"done\":31900000,\"total\":46260000}");
            Equal("Installing Pandoc, 31 of 46 MB", FirstStart.Line(fetching, names, say), "line");
            True(FirstStart.IsRunning(fetching), "it runs");
            True(FirstStart.IsRunning(Queue("{\"id\":\"typst\",\"state\":\"waiting\"}")), "one that waits is not over");
            var over = Queue("{\"id\":\"pandoc\",\"state\":\"done\"},{\"id\":\"typst\",\"state\":\"failed\",\"reason\":\"offline\"}");
            True(!FirstStart.IsRunning(over) && FirstStart.Line(over, names, say) is null, "done and failed are over");
            True(!FirstStart.IsRunning(ServerCall.Parsed("{\"error\":\"no\"}")!.Value), "an answer without a queue");
        });

        Check("command line: an .mdz is an archive, a folder of that name is not", () =>
        {
            var dir = Scratch();
            try
            {
                var file = Path.Combine(dir, "My report.MDZ");
                File.WriteAllText(file, "x");
                Equal(file, CommandLineTarget.Parse(new[] { file }).Archive, "archive");
                Directory.CreateDirectory(Path.Combine(dir, "folder.mdz"));
                Equal(null, CommandLineTarget.Parse(new[] { Path.Combine(dir, "folder.mdz") }).Archive, "a folder");
                Equal(null, CommandLineTarget.Parse(new[] { Path.Combine(dir, "report.md") }).Archive, "a text");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("archives that are open are remembered once, by path in any case, and forgotten", () =>
        {
            var dir = Scratch();
            var before = Environment.GetEnvironmentVariable("COLOPHON_DATA_DIR");
            Environment.SetEnvironmentVariable("COLOPHON_DATA_DIR", dir);
            try
            {
                Equal(0, OpenArchives.All().Count, "at first");
                OpenArchives.Remember(@"C:\x\Отчёт.mdz"); OpenArchives.Remember(@"c:\X\отчёт.MDZ"); OpenArchives.Remember(@"C:\x\two.mdz");
                Equal(2, OpenArchives.All().Count, "two files");
                OpenArchives.Forget(@"C:\X\ОТЧЁТ.mdz");
                Equal(@"C:\x\two.mdz", OpenArchives.All().Single(), "what is left");
                File.WriteAllText(AppPaths.ArchivesFile, "{ no list");
                Equal(0, OpenArchives.All().Count, "a broken file");
                OpenArchives.Remember(@"C:\x\two.mdz");
                Equal(1, OpenArchives.All().Count, "after a broken file");
                Equal(1, Directory.GetFiles(dir).Length, "files in the folder");
                using (new FileStream(AppPaths.ArchivesFile, FileMode.Open, FileAccess.Read, FileShare.None)) OpenArchives.Remember(@"C:\x\three.mdz");
                Equal(1, OpenArchives.All().Count, "a list that another program holds is not written over");
            }
            finally { Environment.SetEnvironmentVariable("COLOPHON_DATA_DIR", before); Directory.Delete(dir, true); }
        });

        Check("texts that wait: one that is open is left alone, an empty one goes, the others are here at the next start", () =>
        {
            var dir = Scratch();
            var before = Environment.GetEnvironmentVariable("COLOPHON_DATA_DIR");
            Environment.SetEnvironmentVariable("COLOPHON_DATA_DIR", Path.Combine(dir, "data"));
            try
            {
                string Text(string name, string words)
                {
                    var folder = Directory.CreateDirectory(Path.Combine(dir, name + Guid.NewGuid().ToString("N"))).FullName;
                    File.WriteAllText(Path.Combine(folder, "untitled.md"), words);
                    WaitingTexts.Remember(folder);
                    return folder;
                }
                string written = Text("written", "# Привет\n"), blank = Text("blank", ""), open = Text("open", "x"), picture = Text("picture", "");
                File.WriteAllText(Path.Combine(picture, "a.png"), "x");
                WaitingTexts.Remember(Path.Combine(dir, "not there"));
                using (var held = WaitingTexts.Hold(open))
                {
                    Equal(true, held is not null, "the first one gets it");
                    Equal(true, WaitingTexts.Hold(open) is null, "nobody else does");
                    Equal(string.Join("|", written, picture), string.Join("|", WaitingTexts.Left()), "what is left");
                }
                Equal(false, Directory.Exists(blank), "the folder of the empty one");
                Equal(string.Join("|", written, open, picture), string.Join("|", WaitingTexts.All()), "the list afterwards");
                Equal(3, WaitingTexts.Left().Count, "with the window that had one gone");
            }
            finally { Environment.SetEnvironmentVariable("COLOPHON_DATA_DIR", before); Directory.Delete(dir, true); }
        });

        Check("the mark of a download goes from an .mdz to its file, and Office files that can hold macros are known", () =>
        {
            var dir = Scratch();
            try
            {
                static bool Marked(string file) => ArchiveSmoke.Mark(file).Contains("ZoneId=3");
                string marked = Path.Combine(dir, "a.mdz"), plain = Path.Combine(dir, "b.mdz"), word = Path.Combine(dir, "c.docx"), other = Path.Combine(dir, "d.docx");
                foreach (var file in new[] { marked, plain, word, other }) File.WriteAllText(file, "x");
                using (var made = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("cmd.exe", "/d /c echo [ZoneTransfer]> \"" + marked + ":Zone.Identifier\"")
                    { UseShellExecute = false, CreateNoWindow = true })!) made.WaitForExit(20000);
                True(DownloadMark.Of(marked).PutOn(word), "the mark was put on");
                True(DownloadMark.Of(plain).PutOn(other), "nothing had to be put on");
                True(!Marked(other), "a file of an unmarked archive stays unmarked");
                True(DownloadMark.Of(Path.Combine(dir, "gone.mdz")).PutOn(other) && Marked(other), "an archive that is gone counts as from the internet");
                using (var read = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("cmd.exe", "/d /c more < \"" + word + ":Zone.Identifier\"")
                    { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true })!)
                    True(read.StandardOutput.ReadToEnd().Contains("[ZoneTransfer]"), "the file has the mark");
                Equal("x", File.ReadAllText(word), "its contents");
                foreach (var name in new[] { "a.doc", "A.XLSM", "a.ppt" }) True(OwnApp.CanHoldMacros(name), name + " can hold macros");
                foreach (var name in new[] { "a.docx", "a.pdf", "a.png" }) True(!OwnApp.CanHoldMacros(name), name + " cannot");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("a copy for sharing arrives whole or not at all, and only with the token", () =>
        {
            var dir = Scratch();
            try
            {
                var place = Path.Combine(dir, "for you.mdz");
                File.WriteAllText(place, "an old one");
                string? Fetch(string answer)
                {
                    var listener = new System.Net.Sockets.TcpListener(System.Net.IPAddress.Loopback, 0);
                    listener.Start();
                    var asked = "";
                    var serving = Task.Run(() =>
                    {
                        using var client = listener.AcceptTcpClient();
                        using var stream = client.GetStream();
                        var room = new byte[8192];
                        while (!asked.Contains("\r\n\r\n")) { var n = stream.Read(room, 0, room.Length); if (n == 0) break; asked += System.Text.Encoding.ASCII.GetString(room, 0, n); }
                        var bytes = System.Text.Encoding.ASCII.GetBytes(answer);
                        stream.Write(bytes, 0, bytes.Length);
                    });
                    try
                    {
                        var info = new ServeInfo("", ((System.Net.IPEndPoint)listener.LocalEndpoint).Port, "secret");
                        Task.Run(() => SharedCopy.FetchAsync(info, place, TimeSpan.FromSeconds(10))).GetAwaiter().GetResult();
                        return null;
                    }
                    catch (Exception e) when (e is IOException or System.Net.Http.HttpRequestException) { return e.Message; }
                    finally
                    {
                        serving.Wait(10000);
                        listener.Stop();
                        True(asked.StartsWith("GET /api/share ") && asked.Contains("Authorization: Bearer secret"), "the token was sent");
                    }
                }
                Equal("there is no copy", Fetch("HTTP/1.1 404 Not Found\r\nContent-Length: 29\r\nConnection: close\r\n\r\n{\"error\": \"there is no copy\"}"), "a refusal");
                Equal("an old one", File.ReadAllText(place), "after a refusal");
                True(Fetch("HTTP/1.1 200 OK\r\nContent-Length: 900\r\nConnection: close\r\n\r\nhalf") is not null, "half a copy is an error");
                Equal("an old one", File.ReadAllText(place), "after half a copy");
                Equal(null, Fetch("HTTP/1.1 200 OK\r\nContent-Length: 8\r\nConnection: close\r\n\r\nthe copy"), "a whole one");
                Equal("the copy", File.ReadAllText(place), "after a whole copy");
                Equal(1, Directory.GetFiles(dir).Length, "files in the folder");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("opening a selection uses Convert unless it is one readable document", () =>
        {
            var dir = Scratch();
            try
            {
                var paths = new[] { "Текст.md", "letter.DOCX", "proof.pdf", "notes.txt", "book.mdz", "table.xlsx" }
                    .Select(name => Path.Combine(dir, name)).ToArray();
                foreach (var path in paths) File.WriteAllText(path, "test");
                foreach (var path in paths.Take(5))
                    Equal(Path.GetFileName(path), CommandLineTarget.Parse(new[] { path }).File, "one document");
                True(CommandLineTarget.Parse(paths).Conversion.SequenceEqual(paths), "mixed selection");
                True(CommandLineTarget.Parse(new[] { paths.Last() }).Conversion.SequenceEqual(paths.Skip(5)), "other file");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("command line: two words are refused", () =>
        {
            var target = CommandLineTarget.Parse(new[] { "a.md", "b.md" });
            True(target.Error is not null, "an error was expected");
        });

        Check("a file for its own app: documents, pictures, sound, film and fonts open, everything else is only shown", () =>
        {
            foreach (var name in new[] { "a.docx", "A.DOCX", "b.c.xlsx", "p.png", "s.mp3", "f.mp4", "t.ttf", "run.exe.pdf" }) True(OwnApp.IsDocument(name), name + " opens");
            foreach (var name in new[] { "a.exe", "a.docx.exe", "a.bat", "a.cmd", "a.ps1", "a.js", "a.vbs", "a.lnk", "a.msi", "a.scr", "a.hta", "a.url", "a.reg",
                "a.docm", "a.svg", "a.html", "a.zip", "a.iso", "docx", "a", "a.", ".docx.lnk" }) True(!OwnApp.IsDocument(name), name + " is only shown");
        });

        Check("a file for its own app: only a file inside the project, links followed", () =>
        {
            var dir = Scratch();
            var project = Path.Combine(dir, "project");
            var link = Path.Combine(project, "way out");
            var within = Path.Combine(project, "way in");
            try
            {
                foreach (var folder in new[] { Path.Combine(project, "parts, & more"), Path.Combine(dir, "project-2") }) Directory.CreateDirectory(folder);
                foreach (var name in new[] { @"project\a.docx", @"project\parts, & more\б.docx", @"project-2\other.docx" }) File.WriteAllText(Path.Combine(dir, name), "x");
                foreach (var (from, to) in new[] { (link, Path.Combine(dir, "project-2")), (within, Path.Combine(project, "parts, & more")) })
                {
                    using var made = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("cmd.exe", "/d /c mklink /J \"" + from + "\" \"" + to + "\"")
                        { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true })!;
                    made.WaitForExit(20000);
                    True(File.Exists(Path.Combine(from, from == link ? "other.docx" : "б.docx")), "the junction " + from + " was not made");
                }
                File.WriteAllText(Path.Combine(dir, "project-2", "private.png"), "private");
                File.WriteAllText(Path.Combine(project, "parts, & more", "picture.png"), "image");
                using (var picture = OwnApp.OpenPicture(project, "parts, & more/picture.png"))
                    True(picture?.Length == 5, "a picture in a real folder");
                foreach (var path in new[] { "way out/private.png", "way in/picture.png", "../project-2/private.png",
                    "/private.png", "a.docx", "a.docx:picture.png" })
                    using (var picture = OwnApp.OpenPicture(project, path)) True(picture == null, "refuse " + path);
                Equal(Path.Combine(project, "a.docx"), OwnApp.Inside(project, "a.docx"), "a file at the top");
                Equal(Path.Combine(project, "a.docx"), OwnApp.Inside(project + "\\", "parts, & more/../a.docx"), "a way round that stays inside");
                Equal(Path.Combine(project, "parts, & more", "б.docx"), OwnApp.Inside(project, "parts, & more/б.docx"), "a file in a subfolder");
                Equal(Path.Combine(project, "parts, & more", "б.docx"), OwnApp.Inside(project, "way in/б.docx"), "a link that stays inside");
                foreach (var path in new[] { null, "", " ", ".", "missing.docx", "parts, & more", "../project-2/other.docx", "..\\project-2\\other.docx", "way out/other.docx",
                    Path.Combine(project, "a.docx"), "/a.docx", "//localhost/c$/a.docx", @"\\?\" + Path.Combine(project, "a.docx"), "a.docx:stream", "a.docx::$DATA", "NUL", "a\0.docx" })
                    Equal(null, OwnApp.Inside(project, path), "'" + path + "'");
            }
            finally
            {
                foreach (var one in new[] { link, within }) if (Directory.Exists(one)) Directory.Delete(one);      // the link itself, not what it leads to
                Directory.Delete(dir, true);
            }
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
                var lines = text.Split('\n').Select(l => l.TrimEnd('\r')).Where(l => l.StartsWith("[", StringComparison.Ordinal)).ToArray();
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

        Check("pdfmd: the one installed beside the window is found", () =>
        {
            var dir = Scratch();
            try
            {
                True(PdfmdLocator.Installed(dir) is null, "an empty folder has none");
                var site = Directory.CreateDirectory(Path.Combine(dir, "python", "site-packages")).FullName;
                File.WriteAllText(Path.Combine(dir, "python", "python.exe"), "");
                True(PdfmdLocator.Installed(dir) is null, "Python alone is not pdfmd");
                File.WriteAllText(Path.Combine(site, "pdfmd.py"), "");
                var info = PdfmdLocator.StartInfo(PdfmdLocator.Installed(dir)!, dir, "--serve", "x");
                Equal(Path.Combine(dir, "python", "python.exe"), info.FileName, "the program");
                Equal("\"-X\" \"utf8\" \"" + Path.Combine(site, "pdfmd.py") + "\" \"--serve\" \"x\"", info.Arguments, "the words");
                Equal(Environment.GetEnvironmentVariable("PATH"), info.Environment["PATH"], "PATH stays the PC's own");
            }
            finally { Directory.Delete(dir, true); }
        });

        Check("pdfmd: the child environment asks for UTF-8", () =>
        {
            var info = PdfmdLocator.StartInfo(new PdfmdCommand("pdfmd.exe", Array.Empty<string>(), "test"), "C:\\", "--serve", "x");
            Equal("1", info.Environment["PYTHONUTF8"], "PYTHONUTF8");
            Equal("utf-8", info.Environment["PYTHONIOENCODING"], "PYTHONIOENCODING");
            Equal("\"--serve\" \"x\"", info.Arguments, "arguments");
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

        Check("title bar: the room of the buttons is told in the page's pixels, and the row never gets lower than the buttons", () =>
        {
            Equal("{\"right\":138,\"height\":36}", MainWindow.RoomAt(1, 138), "at 100 %");
            Equal("{\"right\":92,\"height\":36}", MainWindow.RoomAt(1.5, 138), "larger");
            Equal("{\"right\":276,\"height\":56}", MainWindow.RoomAt(0.5, 138), "smaller");
        });

        Check("title bar: the page's colours are read whole or not at all", () =>
        {
            static PageLook? Read(string look) => PageLook.From(System.Text.Json.JsonDocument.Parse("{\"look\":" + look + "}").RootElement);
            const string rest = "\"text\":\"#e6e6e8\"}";
            var look = Read("{\"dark\":true,\"back\":\"#26272b\"," + rest);
            True(look is { Dark: true, Back: { R: 0x26, G: 0x27, B: 0x2B } }, "a dark look");
            True(Read("{\"back\":\"\"," + rest) is null, "an empty colour");
            True(Read("{\"back\":\"color-mix(in srgb, red, blue)\"," + rest) is null, "a colour only a browser can read");
            True(Read("{\"back\":\"transparent\"," + rest) is null, "a colour to see through");
            True(Read("null") is null, "no look");
        });

        Check("settings: the defaults allow a server to start and a page to answer", () =>
        {
            var settings = new AppSettings();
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
            info.Arguments = "/c ping -n 60 127.0.0.1 > nul";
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
            var read = System.Text.Json.JsonSerializer.Deserialize<AppSettings>("{\"OpenFolderKey\":\"Ctrl+Shift+K\",\"PageAnswerSeconds\":30}");
            Equal("Ctrl+Shift+K", read!.OpenFolderChord.Label, "from the settings file");
            Equal(30, read.PageAnswerSeconds, "answer seconds from the settings file");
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

        Check("serve: a server that has ended before its output is read loses neither its URL nor its last words", () =>
        {
            static void Ended(System.Diagnostics.Process process) { process.WaitForExit(); Thread.Sleep(500); }      // and its Exited event has come
            var message = StartFake("@echo off\r\n" + UrlLine + "\r\nexit /b 5\r\n", 20, out var session, beforeReading: Ended);
            try { True(message is null && session is not null, "the start failed: " + message); }
            finally { session?.Dispose(); }
            message = StartFake("@echo off\r\necho no such folder 1>&2\r\nexit /b 3\r\n", 20, out _, beforeReading: Ended);
            True(message is not null && message.Contains("exit status 3") && message.Contains("no such folder"), "its stderr is in the message: " + message);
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
    private static string? StartFake(string script, int timeoutSeconds, out ServeSession? session, Action<ServeSession>? listen = null, Action<System.Diagnostics.Process>? beforeReading = null)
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
                made = Task.Run(() => ServeSession.StartAsync(dir, timeoutSeconds, CancellationToken.None, beforeReading: beforeReading)).GetAwaiter().GetResult();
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
