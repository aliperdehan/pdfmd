using System.IO;

namespace ColophonWin;

public static class AppPaths
{
    public static string DataDir
    {
        get
        {
            var given = Environment.GetEnvironmentVariable("COLOPHON_DATA_DIR");
            var dir = string.IsNullOrWhiteSpace(given)
                ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Colophon")
                : given;
            Directory.CreateDirectory(dir);
            return dir;
        }
    }

    public static string WebViewDataDir
    {
        get
        {
            var dir = Path.Combine(DataDir, "WebView2");
            Directory.CreateDirectory(dir);
            return dir;
        }
    }

    public static string WindowFile => Path.Combine(DataDir, "window.json");
    public static string SettingsFile => Path.Combine(DataDir, "settings.json");
    public static string PageStorageFile => Path.Combine(DataDir, "page-settings.json");
}
