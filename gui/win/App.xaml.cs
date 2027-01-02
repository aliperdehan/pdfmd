using System.Windows;

namespace ColophonWin;

public partial class App : Application
{
    /// <summary>The name by which the installer sees that Colophon is open (AppMutex in installer/colophon.iss). It goes with the program.</summary>
    private static Mutex? _isOpen;

    /// <summary>Windows signs out or shuts down. WPF would close every window without waiting for the answer to its question, so Windows is told to wait, and the windows with something
    /// unsaved close as they always do. After that the person signs out again.</summary>
    protected override void OnSessionEnding(SessionEndingCancelEventArgs e)
    {
        base.OnSessionEnding(e);
        if (AskBeforeSignOut()) e.Cancel = true;
    }

    internal bool AskBeforeSignOut()
    {
        var holding = Windows.OfType<MainWindow>().Where(w => w.HoldsUnsaved).ToList();
        foreach (var window in holding) Dispatcher.BeginInvoke(new Action(() => { if (window.HoldsUnsaved) window.Close(); }));
        return holding.Count > 0;
    }

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        if (e.Args.Contains("--selftest"))
        {
            ConsoleSupport.Attach();
            Shutdown(SelfTest.Run(Console.Out));
            return;
        }

        if (e.Args.Contains("--smoke-reader"))
        {
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            try { Shutdown(await Smoke.ReaderAsync()); }
            catch (Exception ex) { Console.Error.WriteLine(ex); Shutdown(1); }
            return;
        }

        if (e.Args.Contains("--smoke-mdz"))
        {
            ConsoleSupport.Attach();
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            var code = 1;
            try { code = await ArchiveSmoke.RunAsync(); }
            catch (Exception ex) { Console.Error.WriteLine("FAIL  mdz smoke threw: " + ex); }
            Shutdown(code);
            return;
        }

        if (e.Args.Contains("--smoke-unsaved"))
        {
            ConsoleSupport.Attach();
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            var code = 1;
            try { code = await UnsavedSmoke.RunAsync(); }
            catch (Exception ex) { Console.Error.WriteLine("FAIL  unsaved smoke threw: " + ex); }
            Shutdown(code);
            return;
        }

        if (e.Args.Contains("--smoke-setup"))
        {
            ConsoleSupport.Attach();
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            var code = 1;
            try { code = await Smoke.SetupAsync(); }
            catch (Exception ex) { Console.Error.WriteLine("FAIL  setup smoke threw: " + ex); }
            Shutdown(code);
            return;
        }

        if (e.Args.Contains("--smoke"))
        {
            ConsoleSupport.Attach();
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            var code = 1;
            try { code = await Smoke.RunAsync(e.Args); }
            catch (Exception ex) { Console.Error.WriteLine("FAIL  smoke threw: " + ex); }
            Shutdown(code);
            return;
        }

        if (e.Args.Contains("--smoke-crash"))
        {
            ConsoleSupport.Attach();
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            var code = 2;
            try { code = await Smoke.RunCrashAsync(); }
            catch (Exception ex) { Console.Error.WriteLine("FAIL  crash smoke threw: " + ex); }
            Shutdown(code);
            return;
        }

        _isOpen = new Mutex(false, "ColophonIsOpen");
        ShellTasks.Register(this);
        var task = ShellTasks.Destination(e.Args);
        var target = CommandLineTarget.Parse(e.Args);
        if (target.Error is not null)
        {
            MessageBox.Show(target.Error, "Colophon", MessageBoxButton.OK, MessageBoxImage.Error);
            Shutdown(2);
            return;
        }

        if (target.File?.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase) == true && target.Folder != null)
        {
            ShutdownMode = ShutdownMode.OnLastWindowClose;
            if (ColophonWin.MainWindow.PreferTabs && ReaderHub.ForwardOrListen(System.IO.Path.Combine(target.Folder, target.File)))
            {
                Shutdown(); return;
            }
            await ColophonWin.MainWindow.OpenReaderAsync(target);
            return;
        }
        var merge = e.Args.FirstOrDefault() == "--merge";
        var conversions = new ConvertHub(merge: merge);
        // Only explicit Explorer conversions use the restricted --convert listener.
        bool selection = target.Conversion.Length > 0 && !merge && e.Args.FirstOrDefault() != "--convert";
        if (conversions.ForwardOrListen(selection ? Array.Empty<string>() : target.Conversion, merge ? "Merge" : "Convert"))
        {
            Shutdown();
            return;
        }
        FirstStart? first = null;
        var left = "";
        if (task == null && target.Conversion.Length == 0 && FirstStart.IsDue(target))
        {
            ShutdownMode = ShutdownMode.OnExplicitShutdown;      // the small window closes before the big one is there
            first = new FirstStart(AppSettings.Load());
            var setup = new SetupWindow(first);
            var closed = new TaskCompletionSource<bool>();
            setup.Closed += (_, _) => closed.TrySetResult(true);
            setup.Show();
            if (await setup.OpenAsync()) { await closed.Task; left = setup.Answer; }
            else { setup.Close(); first.Dispose(); first = null; }
        }
        var window = new MainWindow(target);
        MainWindow = window;
        window.Show();
        ShutdownMode = ShutdownMode.OnLastWindowClose;      // texts and archives of a crash may come in windows of their own, and each asks when it is closed
        if (first is not null) _ = first.WatchAsync(window.SayInstalling);
        await window.StartAsync(task == "--read-pdf" ? "pdf" : left, text: task == null ? null : "");
        if (task != null)
        {
            if (task is "--convert-files" or "--pdf-table") await window.OpenToolsAsync(task == "--pdf-table");
            return;
        }
        conversions.Ready(window, selection ? Array.Empty<string>() : target.Conversion);
        if (selection && !window.HasNoServer) await window.ConvertFilesAsync(target.Conversion);
        if (target.Conversion.Length > 0) return;
        await window.ReopenTextsAsync();
        await window.ReopenArchivesAsync();      // after its own server: pdfmd looks into every folder for a moment, and a server that starts then would find it in use
    }
}
