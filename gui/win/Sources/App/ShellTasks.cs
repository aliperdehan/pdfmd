using System.Windows;
using System.Windows.Shell;

namespace ColophonWin;

internal static class ShellTasks
{
    private static readonly (string Title, string Argument)[] Tasks =
    {
        ("New Text", "--new-text"), ("Read a PDF", "--read-pdf"),
        ("Convert Files", "--convert-files"), ("Merge and Split PDFs", "--pdf-table")
    };

    internal static string? Destination(string[] args) =>
        args.Length == 1 && Tasks.Any(t => t.Argument == args[0]) ? args[0] : null;

    internal static IEnumerable<JumpTask> Items(string exe) => Tasks.Select(task => new JumpTask
    {
        Title = task.Title, Arguments = task.Argument, ApplicationPath = exe, IconResourcePath = exe,
        IconResourceIndex = 0
    });

    internal static void Register(Application app)
    {
        try
        {
            var exe = System.Reflection.Assembly.GetExecutingAssembly().Location;
            JumpList.SetJumpList(app, new JumpList(Items(exe), false, false));
        }
        catch (Exception ex) when (ex is System.Runtime.InteropServices.COMException or InvalidOperationException
                                  or UnauthorizedAccessException)
        {
            // Taskbar policy can disable the menu. A document must still open.
        }
    }
}
