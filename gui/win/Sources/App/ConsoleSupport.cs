namespace ColophonWin;

internal static class ConsoleSupport
{
    [System.Runtime.InteropServices.DllImport("kernel32.dll")]
    private static extern bool AttachConsole(int processId);

    public static void Attach()
    {
        AttachConsole(-1);
    }
}
