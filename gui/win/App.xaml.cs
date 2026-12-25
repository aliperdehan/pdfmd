using System.Windows;

namespace ColophonWin;

public partial class App : Application
{
    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        if (e.Args.Contains("--selftest"))
        {
            ConsoleSupport.Attach();
            Shutdown(SelfTest.Run(Console.Out));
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

        var target = CommandLineTarget.Parse(e.Args);
        if (target.Error is not null)
        {
            MessageBox.Show(target.Error, "Colophon", MessageBoxButton.OK, MessageBoxImage.Error);
            Shutdown(2);
            return;
        }

        var window = new MainWindow(target);
        MainWindow = window;
        window.Show();
        await window.StartAsync();
    }
}
