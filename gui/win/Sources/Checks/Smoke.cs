using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Windows;
using Microsoft.Web.WebView2.Core;

namespace ColophonWin;

internal static class Smoke
{
    public static async Task<int> RunCrashAsync()
    {
        var pidFile = Environment.GetEnvironmentVariable("COLOPHON_CRASH_PIDFILE");
        if (string.IsNullOrWhiteSpace(pidFile)) return 2;

        var root = Path.Combine(Path.GetTempPath(), "colophon-win-crash-" + Guid.NewGuid().ToString("N"));
        var folder = Path.Combine(root, "project");
        var data = Path.Combine(root, "data");
        Directory.CreateDirectory(folder);
        Directory.CreateDirectory(data);
        Environment.SetEnvironmentVariable("COLOPHON_DATA_DIR", data);
        File.WriteAllText(Path.Combine(folder, "sample.md"), "# Crash test\n", new UTF8Encoding(false));

        var window = new MainWindow(new CommandLineTarget(folder, "sample.md", null))
        {
            IsSmoke = true,
            ShowInTaskbar = false,
            ShowActivated = false,
            WindowStartupLocation = WindowStartupLocation.Manual,
            Left = -32000,
            Top = -32000
        };
        window.Show();
        await window.StartAsync();
        if (!await WaitUntil(() => window.ServePid is not null, 30)) return 3;
        File.WriteAllText(pidFile, window.ServePid!.Value.ToString(System.Globalization.CultureInfo.InvariantCulture));
        Process.GetCurrentProcess().Kill();
        await Task.Delay(5000);
        return 4;
    }

    public static async Task<int> RunAsync(string[] args)
    {
        var root = Path.Combine(Path.GetTempPath(), "colophon-win-smoke-" + Guid.NewGuid().ToString("N"));
        var folder = Path.Combine(root, "project");
        var data = Path.Combine(root, "data");
        Directory.CreateDirectory(folder);
        Directory.CreateDirectory(data);
        Environment.SetEnvironmentVariable("COLOPHON_DATA_DIR", data);
        Environment.SetEnvironmentVariable("COLOPHON_SMOKE_ROOT", root);

        var sample = Path.Combine(folder, "sample.md");
        File.WriteAllText(sample,
            "---\npdfmd-options: {pdf-engine: typst}\n---\n\n# Smoke\n\nA tiny document for the shell's own test.\n",
            new UTF8Encoding(false));

        // Typst would count for minutes here, so only being ended ends its build. It is there from the start: the page lists a new file later.
        File.WriteAllText(Path.Combine(folder, "slow.md"),
            "---\npdfmd-options: {pdf-engine: typst}\n---\n\n# Slow\n\n```{=typst}\n#let n = 0\n#for a in range(100000) { for b in range(100000) { n = calc.rem(n + b, 7) } }\n#n\n```\n",
            new UTF8Encoding(false));

        using var log = OpenLog();
        var checks = new Checks(log ?? Console.Out, Console.Out);
        var window = new MainWindow(new CommandLineTarget(folder, "sample.md", null))
        {
            IsSmoke = true,
            ShowInTaskbar = false,
            ShowActivated = false,
            WindowStartupLocation = WindowStartupLocation.Manual,
            Left = -32000,
            Top = -32000
        };

        int? server = null;
        try
        {
            window.Show();
            await window.StartAsync();

            checks.Check("the studio page opens the file that was asked for",
                await WaitUntil(() => window.CurrentFile == "sample.md", 30),
                "cur=" + (window.CurrentFile ?? "null"));

            checks.Check("the title bar is the window's own, and Windows is told what its parts are",
                window.FrameForSmoke() is "top 0; Top Caption Client Maximise Client Client; left 10", window.FrameForSmoke());

            checks.Check("the page knows it is in a native window",
                await EvalBool(window, "window.NATIVE !== null && document.documentElement.classList.contains('native')") == true,
                "native.js did not see the bridge");

            var href = await EvalString(window, "location.href");
            checks.Check("the page is served over localhost HTTP",
                href is not null && href.StartsWith("http://127.0.0.1:", StringComparison.Ordinal),
                href ?? "no href");

            checks.Check("the page starts with nothing unsaved",
                await EvalBool(window, "window.appDirty ? window.appDirty() : null") == false,
                "appDirty was not false");

            checks.Check("the page answers a native command",
                await EvalBool(window, "window.appCommand && window.appCommand('layoutEditor')") == true,
                "appCommand('layoutEditor') was refused");

            // The tabs in the title bar: the page's list, asked for and answered over the real bridge.
            string Bar() => string.Join(" ", window.TabsForSmoke.Tabs.Select(t => t.Path + (t.Dirty ? "*" : ""))) + " > " + window.TabsForSmoke.Current;
            foreach (var name in new[] { "second.md", "third.md" })
            {
                File.WriteAllText(Path.Combine(folder, name), "# " + name + "\n", new UTF8Encoding(false));
                await window.EvalAsync("window.appOpen('" + name + "')");
                await WaitUntil(() => window.CurrentFile == name, 10);
            }
            checks.Check("the title bar shows the files the page has open, and the page hides its own tabs",
                Bar() == "sample.md second.md third.md > third.md" &&
                await EvalBool(window, "getComputedStyle(document.getElementById('tabs')).display === 'none'") == true, Bar());
            var width = window.TabsForSmoke.ActualWidth;
            await window.EvalAsync("window.__app.settings.autosaveDelayMs='0';window.__app.editor.replaceSelection('x',false)");
            var marked = await WaitUntil(() => Bar() == "sample.md second.md third.md* > third.md", 5);
            window.UpdateLayout();
            checks.Check("the mark of an unsaved file moves nothing in the bar", marked && window.TabsForSmoke.ActualWidth == width,
                Bar() + ", " + width + " wide, then " + window.TabsForSmoke.ActualWidth);
            await window.EvalAsync("window.appSave();window.__app.settings.autosaveDelayMs='1000'");
            await WaitUntil(() => Bar() == "sample.md second.md third.md > third.md", 5);
            window.TabsForSmoke.AskForSmoke("move", "third.md", 0);
            checks.Check("a tab that is moved in the bar is moved in the page",
                await WaitUntil(() => Bar() == "third.md sample.md second.md > third.md", 5) &&
                await EvalString(window, "window.__app.tabs.join(' ')") == "third.md sample.md second.md", Bar());
            window.TabsForSmoke.AskForSmoke("choose", "second.md");
            checks.Check("a tab that is chosen in the bar opens in the page", await WaitUntil(() => window.CurrentFile == "second.md", 5), Bar());
            foreach (var onTab in new[] { true, false })
            {
                await window.EvalAsync("document.querySelector('#menus .menu').click()");
                var opened = await EvalBool(window, "document.querySelectorAll('.popover').length === 1");
                window.PressBarForSmoke(onTab);
                var closed = false;
                for (var i = 0; i < 20 && !closed; i++)
                {
                    await Task.Delay(50);
                    closed = await EvalBool(window, "document.querySelectorAll('.popover').length === 0") == true;
                }
                checks.Check("a press " + (onTab ? "on the tabs" : "on the frame") + " closes the page's menu", opened == true && closed,
                    "opened " + opened + ", closed " + closed);
            }
            window.TabsForSmoke.AskForSmoke("close", "third.md");
            window.TabsForSmoke.AskForSmoke("close", "second.md");
            checks.Check("tabs that are closed in the bar are closed in the page",
                await WaitUntil(() => Bar() == "sample.md > sample.md" && window.CurrentFile == "sample.md", 5), Bar());
            var other = await EvalString(window, "(function(){var r=document.documentElement,now=r.dataset.look;r.dataset.look=now==='dark'?'light':'dark';return now})()");
            var wanted = "#FF" + (await EvalString(window, "getComputedStyle(document.documentElement).getPropertyValue('--bg2').trim()"))?.TrimStart('#').ToUpperInvariant();
            checks.Check("the title bar takes the colours of the page's other look",
                wanted.Length == 9 && await WaitUntil(() => window.BarForSmoke.EndsWith(" " + wanted, StringComparison.Ordinal), 5),
                window.BarForSmoke + ", expected " + wanted);
            await window.EvalAsync("document.documentElement.dataset.look='" + other + "'");

            // A file that is no text: its card's button, and what the window makes of it. Nothing outside the folder.
            foreach (var name in new[] { "old.docx", "run.exe" })
            {
                File.WriteAllBytes(Path.Combine(folder, name), [0x50, 0x4B, 3, 4, 0, 0, 0xFF, 0xFE]);
                await window.EvalAsync("void window.appOpen('" + name + "')");
                await WaitUntilBool(window, "(document.querySelector('.notText b')||{}).textContent === '" + name + "'", true, 10);
                await window.EvalAsync("document.querySelector('.notText button').click()");
            }
            await window.EvalAsync("window.NATIVE.post({type:'openFile',path:'../data/window.json'});window.NATIVE.post({type:'openFile'});window.NATIVE.post({type:'openFile',path:'sample.md'})");
            await WaitUntil(() => window.OutsideFiles.Count >= 3, 5);
            checks.Check("a Word file opens in its own app, a program is only shown in its folder, and nothing outside the project",
                string.Join(", ", window.OutsideFiles) == "old.docx opens, run.exe in its folder, sample.md in its folder", string.Join(", ", window.OutsideFiles));
            foreach (var name in new[] { "old.docx", "run.exe" }) await window.EvalAsync("void window.appCloseTab('" + name + "')");
            await WaitUntil(() => Bar() == "sample.md > sample.md", 5);

            // Ctrl+O by position, on layouts whose letters are not Latin (Russian 'щ', Greek 'ο'); Ctrl+B is Bold in the page and is not taken
            var keys = await EvalString(window,
                "[{ctrlKey:true,key:'щ',code:'KeyO'},{ctrlKey:true,key:'и',code:'KeyB'},{ctrlKey:true,key:'o',code:'KeyO'}," +
                "{ctrlKey:true,key:'b'},{ctrlKey:true,shiftKey:true,key:'O',code:'KeyO'},{ctrlKey:true,key:'щ',code:'KeyK'}]" +
                ".map(function(e){return String(window.__colophonKey(e))}).join(',')");
            checks.Check("Ctrl+O is found by key position on a non-Latin layout, and Ctrl+B is left to the page",
                keys == "openFolder,null,openFolder,null,null,null", keys ?? "no answer");

            // A layout must always have a way back. Real key events (through the browser's input pipeline, not a script-made event)
            // go to the editor, which has the keyboard, as they would from the person's hands.
            await window.EvalAsync("window.appCommand('layoutFocus');window.__app.editor.focus()");
            checks.Check("focus mode takes the chrome away",
                await EvalBool(window, "document.body.dataset.layout==='focus' && getComputedStyle(document.getElementById('topbar')).display==='none'") == true,
                "layout=" + await EvalString(window, "document.body.dataset.layout"));
            await SendKey(window, "Escape", 27);
            checks.Check("Escape leaves focus mode while the editor has the keyboard",
                await WaitUntilBool(window, "document.body.dataset.layout==='split'", true, 5),
                "layout=" + await EvalString(window, "document.body.dataset.layout"));

            // The binding is a setting: a different chord in the host object is the one that is found, and the default no longer is.
            await window.EvalAsync("window.__colophonHost.keys.openFolder={ctrl:true,alt:false,shift:true,code:'KeyK',letter:'k'}");
            var custom = await EvalString(window,
                "[{ctrlKey:true,shiftKey:true,key:'л',code:'KeyK'},{ctrlKey:true,key:'щ',code:'KeyO'}]" +
                ".map(function(e){return String(window.__colophonKey(e))}).join(',')");
            checks.Check("a binding from the settings replaces Ctrl+O", custom == "openFolder,null", custom ?? "no answer");
            await window.EvalAsync("window.__colophonHost.keys.openFolder={ctrl:true,alt:false,shift:false,code:'KeyO',letter:'o'}");

            // The window has no toolbar: Open Folder is in the page's File menu, Build is the page's own button.
            await window.EvalAsync("document.querySelector('[data-menu=file]').click()");
            await Task.Delay(300);
            checks.Check("the page's File menu offers Open Folder",
                await EvalBool(window, "document.body.innerText.indexOf('Open Folder') >= 0") == true, "no such menu entry");
            await window.EvalAsync("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));document.body.click();" +
                "window.appCommand('layoutSplit')");

            await window.EvalAsync("window.__app.settings.autosaveDelayMs = '0'; window.__app.editor.replaceSelection('\\n\\nA smoke edit.', false)");
            checks.Check("a page edit shows as unsaved",
                await WaitUntilBool(window, "window.appDirty ? window.appDirty() : null", true, 5),
                "appDirty stayed false");

            await window.EvalAsync("window.appSave && window.appSave().catch(function(){})");
            checks.Check("the page saves its own edit",
                await WaitUntilBool(window, "window.appDirty ? window.appDirty() : null", false, 10),
                "appDirty stayed true");
            checks.Check("the saved text is on disk",
                File.Exists(sample) && File.ReadAllText(sample).Contains("A smoke edit.", StringComparison.Ordinal),
                "the file does not hold the edit");

            server = window.ServePid;
            // The page's own Build (the same call as its button and Ctrl+Enter): the server runs pdfmd and the page shows the rest.
            await window.EvalAsync("window.appCommand('build')");
            checks.Check("the page's Build runs pdfmd and ends on 'built'",
                await WaitUntilBool(window, "document.getElementById('stBuild').textContent.indexOf('built') === 0", true, 120),
                "status: " + await EvalString(window, "document.getElementById('stBuild').textContent"));
            checks.Check("Build writes a PDF next to the source",
                File.Exists(Path.Combine(folder, "sample.pdf")), "no sample.pdf");
            checks.Check("the page shows that PDF in its own PDF tab",
                await EvalBool(window, "(function(){var f=document.getElementById('pdfFrame');" +
                    "return !document.getElementById('pdfView').hidden && f.src.indexOf('/api/raw?path=sample.pdf') >= 0})()") == true,
                "pdfView hidden or frame on " + await EvalString(window, "document.getElementById('pdfFrame').src"));
            var pageLog = await EvalString(window, "document.getElementById('log').textContent") ?? "";
            checks.Check("the log is in the page's Log tab, with pdfmd's own OK line",
                pageLog.Contains("OK", StringComparison.Ordinal), LastLines(pageLog, 6));

            await window.EvalAsync("window.__got=null;fetch(document.getElementById('pdfFrame').src.split('#')[0],{credentials:'same-origin'})" +
                ".then(function(r){return r.arrayBuffer().then(function(b){var u=new Uint8Array(b);" +
                "window.__got=r.status+' '+r.headers.get('content-type')+' '+String.fromCharCode(u[0],u[1],u[2],u[3])})})" +
                ".catch(function(e){window.__got='error '+e})");
            string? got = null;
            for (var i = 0; i < 50 && got is null; i++) { await Task.Delay(100); got = await EvalString(window, "window.__got"); }
            checks.Check("the server hands the built PDF to the page", got is not null && got.StartsWith("200 application/pdf %PDF", StringComparison.Ordinal),
                got ?? "no answer");

            // The engine the page's Build menu picked reaches pdfmd; a file whose name looks like an option builds; what fails says why.
            File.WriteAllText(Path.Combine(folder, "--dash.md"), "# Dash\n\nA file name that looks like an option.\n", new UTF8Encoding(false));
            File.WriteAllText(Path.Combine(folder, "broken.md"), "# Broken\n\n```{=typst}\n#panic(\"on purpose\")\n```\n", new UTF8Encoding(false));
            async Task<string> BuildInPage(string file)
            {
                await window.EvalAsync("window.__lines=[];window.__res=null;window.api.build({file:'" + file + "',engine:'typst'}," +
                    "function(l){window.__lines.push(l)}).then(function(r){window.__res=r})");
                await WaitUntilBool(window, "window.__res!==null", true, 60);
                return await EvalString(window, "JSON.stringify([window.__res,window.__lines])") ?? "no answer";
            }
            var said = await BuildInPage("--dash.md");
            checks.Check("a file whose name starts with a dash builds, with the engine that was picked",
                await EvalBool(window, "window.__res.ok && window.__res.output==='--dash.pdf' && window.__lines.join(' ').indexOf('(typst)')>=0") == true &&
                File.Exists(Path.Combine(folder, "--dash.pdf")), said);
            said = await BuildInPage("broken.md");
            checks.Check("a build that fails says why", await EvalBool(window, "window.__res.failed && !!window.__res.summary") == true &&
                !File.Exists(Path.Combine(folder, "broken.pdf")), said);
            said = await BuildInPage("missing.md");
            checks.Check("a build of a file that is not in the folder comes back failed, with the reason",
                await EvalBool(window, "window.__res.failed && window.__res.message.indexOf('missing.md')>=0") == true, said);

            // Stop, and closing over a build.
            // pdfmd first runs typst for a moment to ask it something; the one that is still there after two seconds is the build.
            static async Task<List<int>> LongTypst(int root)
            {
                static List<int> Now(int root) => ChildJob.Descendants(root).Where(id => NameOf(id) == "typst").ToList();
                for (var i = 0; i < 15; i++)
                {
                    var before = Now(root);
                    await Task.Delay(2000);
                    var still = Now(root).Intersect(before).ToList();
                    if (still.Count > 0) return still;
                }
                return new List<int>();
            }
            await window.EvalAsync("window.appOpen('slow.md')");
            await WaitUntil(() => window.CurrentFile == "slow.md", 10);
            await window.EvalAsync("window.appCommand('build')");
            var ran = await LongTypst(server!.Value);
            var all = ChildJob.Descendants(server!.Value);
            checks.Check("while a build runs the window knows it, and the button says Stop",
                ran.Count > 0 && window.Building && await EvalString(window, "document.getElementById('buildBtn').textContent") == "Stop",
                "typst " + ran.Count + ", building " + window.Building);
            await window.EvalAsync("document.getElementById('buildBtn').click()");
            var stopped = await WaitUntilBool(window, "document.getElementById('stBuild').textContent === 'build stopped'", true, 15);
            checks.Check("Stop ends the build and every program it started",
                stopped && await WaitUntil(() => !window.Building && ran.All(id => !Alive(id)) && ChildJob.Descendants(server.Value).Count < all.Count, 10),
                "status " + await EvalString(window, "document.getElementById('stBuild').textContent") + ", still there: " +
                string.Join(" ", ChildJob.Descendants(server.Value).Select(NameOf)));
            var left = string.Join(" ", Directory.GetFileSystemEntries(folder).Select(Path.GetFileName).Where(n => n!.Contains("slow") && n != "slow.md"));
            checks.Check("a stopped build leaves nothing in the folder", left == "", left);
            await window.EvalAsync("window.appOpen('sample.md')");
            await WaitUntil(() => window.CurrentFile == "sample.md", 10);

            var busy = Another(folder);
            var busyClosed = false;
            var questions = new List<string>();
            var reply = MessageBoxResult.No;
            busy.Closed += (_, _) => busyClosed = true;
            busy.AnswerForSmoke = text => { questions.Add(text); return reply; };
            busy.Show();
            await busy.StartAsync();
            await WaitUntil(() => busy.CurrentFile == "sample.md", 30);
            var its = busy.ServePid!.Value;
            await busy.EvalAsync("window.appOpen('slow.md').then(function(){window.appCommand('build')});0");
            ran = await LongTypst(its);
            busy.Close();
            var kept = await WaitUntil(() => questions.Count == 1, 10);
            await Task.Delay(300);
            checks.Check("closing over a build asks, and No lets it go on",
                kept && questions[0].Contains("build is still running", StringComparison.Ordinal) && !busyClosed && busy.Building && ran.Count > 0 && ran.All(Alive),
                questions.Count + " questions, closed " + busyClosed + ", building " + busy.Building + ", typst " + ran.Count + " alive " + ran.Count(Alive) +
                ", status " + await EvalString(busy, "document.getElementById('stBuild').textContent") + ", log " + await EvalString(busy, "document.getElementById('log').textContent"));
            reply = MessageBoxResult.Yes;
            busy.Close();
            checks.Check("Yes closes the window and ends the build", await WaitUntil(() => busyClosed && ran.All(id => !Alive(id)) && !Alive(its), 10),
                "closed " + busyClosed + ", typst alive " + ran.Count(Alive));

            try
            {
                await Task.Delay(2500);
                using var image = new MemoryStream();
                await window.Browser!.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, image);
                checks.Note($"the window drew {image.Length} bytes of PNG");
                var shot = Environment.GetEnvironmentVariable("COLOPHON_SMOKE_SHOT");
                if (!string.IsNullOrWhiteSpace(shot)) File.WriteAllBytes(shot, image.ToArray());
            }
            catch (Exception ex)
            {
                checks.Note("the window could not be captured: " + ex.Message);
            }

            // F3 must reach the page's own search: what the page leaves alone opens WebView2's find bar over it.
            const string F3 = "(shift => { const was = window.appCommand, asked = []; window.appCommand = name => { asked.push(name); return true; }; " +
                "const e = new KeyboardEvent('keydown', { key: 'F3', code: 'F3', shiftKey: shift, bubbles: true, cancelable: true }); document.body.dispatchEvent(e); " +
                "window.appCommand = was; return e.defaultPrevented + ' ' + asked.join(); })";
            var f3 = await EvalString(window, F3 + "(false) + ', ' + " + F3 + "(true)");
            checks.Check("F3 and Shift+F3 are the page's Find Next and Find Previous", f3 == "true edit.findNext, true edit.findPrevious", f3 ?? "no answer");

            // The page's own settings must outlive the window: the server has another port at every start, so browser storage alone
            // would begin empty. A second window, with its own server and port, must find what this one's page set.
            await window.EvalAsync("window.appCommand('layoutEditor')");
            checks.Check("the page holds the window's keyboard focus without a click", await WaitUntil(() => window.PageHasFocus, 5), "it is elsewhere");
            checks.Check("the window hears the page's layout setting",
                await WaitUntil(() => window.PageSettings.Get("app.layout") == "\"editor\"", 5), "kept: " + window.PageSettings.ToJson());
            await window.EvalAsync("localStorage.setItem('app.check.taken', '1'); localStorage.setItem('app.check.changed', '1')");
            await WaitUntil(() => window.PageSettings.Get("app.check.changed") == "1", 5);
            window.FlushPageSettings();
            var firstPort = await EvalString(window, "location.port");
            var second = new MainWindow(new CommandLineTarget(folder, "sample.md", null))
            {
                IsSmoke = true,
                ShowInTaskbar = false,
                ShowActivated = false,
                WindowStartupLocation = WindowStartupLocation.Manual,
                Left = -32000,
                Top = -32000
            };
            try
            {
                second.Show();
                await second.StartAsync();
                var ready = await WaitUntil(() => second.CurrentFile == "sample.md", 30);
                var secondPort = await EvalString(second, "location.port");
                checks.Check("a second window has another origin (another port)", ready && secondPort is not null && secondPort != firstPort,
                    "ports " + firstPort + " and " + secondPort);
                checks.Check("the second window's page starts in the layout the first one set",
                    await WaitUntilBool(second, "document.body.dataset.layout === 'editor'", true, 10),
                    "layout=" + await EvalString(second, "document.body.dataset.layout"));

                // A setting that is taken back or changed must stay so when the page loads again and when this window opens another
                // folder, which is another server and port. "stale" is written past the window's ears: an origin whose port
                // comes round again holds what an old run left in it, and that must go.
                const string Kept = "'' + localStorage.getItem('app.check.taken') + ' ' + localStorage.getItem('app.check.changed') + ' ' + localStorage.getItem('app.check.stale')";
                checks.Check("the second window has the first one's settings", await EvalString(second, Kept) == "1 1 null", await EvalString(second, Kept) ?? "");
                await second.EvalAsync("localStorage.removeItem('app.check.taken'); localStorage.setItem('app.check.changed', '2'); window.beforeReload = 1; location.reload()");
                await WaitUntilBool(second, "!window.beforeReload && !!document.body.dataset.layout", true, 20);
                checks.Check("a setting taken back or changed stays so when the page loads again", await EvalString(second, Kept) == "null 2 null", await EvalString(second, Kept) ?? "");
                var elsewhere = Path.Combine(root, "other");
                Directory.CreateDirectory(elsewhere);
                File.WriteAllText(Path.Combine(elsewhere, "other.md"), "# Other\n");
                await second.OpenFolderAsync(elsewhere, "other.md");
                await WaitUntil(() => second.CurrentFile == "other.md", 30);
                checks.Check("a setting taken back or changed stays so in the next folder", await EvalString(second, Kept) == "null 2 null",
                    await EvalString(second, Kept) + ", file " + second.CurrentFile);
                await second.EvalAsync("localStorage['app.check.stale'] = 'old'; sessionStorage.clear(); window.beforeReload = 1; location.reload()");
                await WaitUntilBool(second, "!window.beforeReload && !!document.body.dataset.layout", true, 20);
                checks.Check("what an old run left at the same address goes", await EvalString(second, Kept) == "null 2 null", await EvalString(second, Kept) ?? "");
            }
            finally
            {
                second.CloseForSmoke();
                await Task.Delay(500);
            }
            await window.EvalAsync("window.appCommand('layoutSplit')");

            // The page asks the window to close: Close Tab with two tabs closes one, on the last it is the window, which asks as ever.
            var own = Path.Combine(root, "tabs");      // a folder of its own: the page opens a folder with the tabs it had
            Directory.CreateDirectory(own);
            foreach (var name in new[] { "sample.md", "second.md" }) File.WriteAllText(Path.Combine(own, name), "# " + name + "\n", new UTF8Encoding(false));
            var last = Another(own);
            var lastClosed = false;
            var asks = new List<string>();
            var says = MessageBoxResult.Cancel;
            last.Closed += (_, _) => lastClosed = true;
            last.AnswerForSmoke = text => { asks.Add(text); return says; };
            last.Show();
            await last.StartAsync();
            await WaitUntil(() => last.CurrentFile == "sample.md", 30);
            await last.EvalAsync("void window.appOpen('second.md')");
            await WaitUntil(() => last.CurrentFile == "second.md", 10);
            await last.EvalAsync("void window.appCommand('file.closeTab')");
            var one = await WaitUntil(() => last.TabsForSmoke.Tabs.Count == 1, 5);
            await Task.Delay(300);
            checks.Check("Close Tab with two tabs closes a tab, not the window", one && !lastClosed && asks.Count == 0, last.TabsForSmoke.Tabs.Count + " tabs, closed " + lastClosed);
            // A save that fails leaves something to ask about.
            await last.EvalAsync("window.__app.settings.autosaveDelayMs='0';window.appSettle=function(){return true};window.__app.editor.replaceSelection('x',false)");
            await WaitUntil(() => last.Dirtied, 5);
            await last.EvalAsync("void window.appCommand('file.closeTab')");
            await WaitUntil(() => asks.Count == 1, 10);
            await Task.Delay(300);
            checks.Check("Close Tab on the last tab asks about unsaved text, and Cancel keeps the window and the tab",
                asks.Count == 1 && asks[0].Contains("not saved", StringComparison.Ordinal) && !lastClosed && last.TabsForSmoke.Tabs.Count == 1, asks.Count + " questions, closed " + lastClosed);
            says = MessageBoxResult.No;
            await last.EvalAsync("void window.appCommand('file.closeWindow')");
            checks.Check("Close Window closes it", await WaitUntil(() => lastClosed, 10) && asks.Count == 2, asks.Count + " questions, closed " + lastClosed);

            // A window must always be able to close: before its page is there, and when its page hangs.
            var early = Another(folder);
            var earlyClosed = false;
            early.Closed += (_, _) => earlyClosed = true;
            early.Show();
            var starting = early.StartAsync();
            early.Close();
            checks.Check("a window closed before its page is ready closes", await WaitUntil(() => earlyClosed, 10), "still open");
            await Task.WhenAny(starting, Task.Delay(5000));      // WebView2 may never answer for a window that is gone
            checks.Check("its start throws nothing and leaves no server", !starting.IsFaulted && early.ServePid is null,
                starting.Status + " " + starting.Exception?.InnerException?.Message + " pid=" + early.ServePid);

            File.WriteAllText(AppPaths.SettingsFile, "{\"PageAnswerSeconds\":1}");
            var silent = Another(folder);
            File.Delete(AppPaths.SettingsFile);
            var silentClosed = false;
            var asked = new List<string>();
            var answer = MessageBoxResult.No;
            silent.Closed += (_, _) => silentClosed = true;
            silent.AnswerForSmoke = text => { asked.Add(text); return answer; };
            silent.Show();
            await silent.StartAsync();
            await WaitUntil(() => silent.CurrentFile == "sample.md", 30);
            _ = silent.EvalAsync("while(true){}");
            silent.Close();
            checks.Check("a page that hangs: closing asks the person, and No keeps the window",
                await WaitUntil(() => asked.Count == 1, 10) && asked[0].Contains("does not answer", StringComparison.Ordinal) && !silentClosed,
                "asked " + asked.Count + ", closed " + silentClosed);
            await Task.Delay(300);
            answer = MessageBoxResult.Yes;
            silent.Close();
            checks.Check("a page that hangs: Yes closes the window", await WaitUntil(() => silentClosed, 10), "asked " + asked.Count);

            // Last, because the second check leaves the studio page for a page of ours: the window must not follow an outside
            // address, and a page that is not the server's must not be able to send state to the shell.
            var served = await EvalString(window, "location.href");
            window.Browser!.Navigate("http://example.invalid/");
            await Task.Delay(2000);
            checks.Check("the window refuses to leave the server for another address",
                await EvalString(window, "location.href") == served, "now at " + (await EvalString(window, "location.href")));
            checks.Note("addresses it would have handed to the browser (recorded, none opened): " +
                        (window.ExternalRequests.Count == 0 ? "none" : string.Join(", ", window.ExternalRequests)));
            window.Browser!.NavigateToString(
                "<script>window.chrome.webview.postMessage({type:'state',dirty:true,cur:'evil.md'})</script>");
            await Task.Delay(2000);
            checks.Check("a page that is not the server's cannot send state to the shell",
                !window.Dirtied && window.CurrentFile == "sample.md", "dirty=" + window.Dirtied + " cur=" + window.CurrentFile);
        }
        catch (Exception ex)
        {
            checks.Fail("smoke run", ex.ToString());
        }
        finally
        {
            window.CloseForSmoke();
            await Task.Delay(1500);
            if (server is not null)
                checks.Check("the serve process stops with the window", !Alive(server.Value), "still running: pid " + server);
            checks.Note("data dir: " + AppPaths.DataDir);
            checks.Check("the window rectangle is remembered",
                File.Exists(AppPaths.WindowFile), "window.json is missing at " + AppPaths.WindowFile);
            try { Directory.Delete(root, true); } catch { }
        }

        checks.Note("the close prompt for unsaved changes and the visual result on screen were not verified by hand");
        return checks.Finish();
    }

    private static MainWindow Another(string folder) => new(new CommandLineTarget(folder, "sample.md", null))
    {
        IsSmoke = true,
        ShowInTaskbar = false,
        ShowActivated = false,
        WindowStartupLocation = WindowStartupLocation.Manual,
        Left = -32000,
        Top = -32000
    };

    private static bool Alive(int pid)
    {
        try
        {
            using var process = Process.GetProcessById(pid);
            return !process.HasExited;
        }
        catch
        {
            return false;
        }
    }

    private static string NameOf(int pid)
    {
        try { using var process = Process.GetProcessById(pid); return process.ProcessName; }
        catch { return ""; }
    }

    private static async Task SendKey(MainWindow window, string key, int virtualKey)
    {
        var core = window.Browser!;
        foreach (var type in new[] { "keyDown", "keyUp" })
            await core.CallDevToolsProtocolMethodAsync("Input.dispatchKeyEvent",
                "{\"type\":\"" + type + "\",\"key\":\"" + key + "\",\"code\":\"" + key + "\",\"windowsVirtualKeyCode\":" + virtualKey + "}");
    }

    private static async Task<bool> WaitUntil(Func<bool> test, int seconds)
    {
        var end = DateTime.UtcNow.AddSeconds(seconds);
        while (DateTime.UtcNow < end)
        {
            if (test()) return true;
            await Task.Delay(100);
        }
        return test();
    }

    private static async Task<bool> WaitUntilBool(MainWindow window, string script, bool wanted, int seconds)
    {
        var end = DateTime.UtcNow.AddSeconds(seconds);
        while (DateTime.UtcNow < end)
        {
            if (await window.EvalBoolAsync(script) == wanted) return true;
            await Task.Delay(100);
        }
        return await window.EvalBoolAsync(script) == wanted;
    }

    private static async Task<bool?> EvalBool(MainWindow window, string script) => await window.EvalBoolAsync(script);

    private static async Task<string?> EvalString(MainWindow window, string script)
    {
        var raw = await window.EvalAsync(script);
        if (raw is null or "null") return null;
        try { return JsonSerializer.Deserialize<string>(raw); }
        catch (JsonException) { return raw.Trim('"'); }
    }

    private static string LastLines(string text, int count)
    {
        var lines = text.Split('\n', StringSplitOptions.RemoveEmptyEntries);
        return string.Join(" | ", lines.TakeLast(count));
    }

    private static StreamWriter? OpenLog()
    {
        var path = Environment.GetEnvironmentVariable("COLOPHON_SMOKE_LOG");
        if (string.IsNullOrWhiteSpace(path)) return null;
        try { return new StreamWriter(path, false, new UTF8Encoding(false)) { AutoFlush = true }; }
        catch { return null; }
    }

    private sealed class Checks
    {
        private readonly TextWriter _out;
        private readonly TextWriter _console;
        private int _passed;
        private int _failed;

        public Checks(TextWriter output, TextWriter console)
        {
            _out = output;
            _console = console;
        }

        public void Check(string name, bool ok, string detail)
        {
            if (ok)
            {
                _passed++;
                Say("ok    " + name);
            }
            else
            {
                _failed++;
                Say("FAIL  " + name + ": " + detail);
            }
        }

        public void Fail(string name, string detail)
        {
            _failed++;
            Say("FAIL  " + name + ": " + detail);
        }

        public void Note(string text) => Say("note  " + text);

        private void Say(string line)
        {
            _out.WriteLine(line);
            if (!ReferenceEquals(_out, _console)) _console.WriteLine(line);
        }

        public int Finish()
        {
            Say($"{_passed} passed, {_failed} failed.");
            return _failed == 0 ? 0 : 1;
        }
    }
}
