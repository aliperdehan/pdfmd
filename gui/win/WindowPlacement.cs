using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows;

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

public sealed class WindowPlacement
{
    public double Left { get; set; }
    public double Top { get; set; }
    public double Width { get; set; }
    public double Height { get; set; }
    public bool Maximized { get; set; }

    public static WindowPlacement? Load()
    {
        try
        {
            if (!File.Exists(AppPaths.WindowFile)) return null;
            var placement = JsonSerializer.Deserialize<WindowPlacement>(File.ReadAllText(AppPaths.WindowFile));
            return placement is { Width: >= 400, Height: >= 300 } ? placement : null;
        }
        catch
        {
            return null;
        }
    }

    /// <summary>Where a window may lie: the work area of a single screen, or all screens together; the border Windows 10 and 11 do not draw may lie outside.</summary>
    public static Rect Bounds()
    {
        var one = SystemParameters.VirtualScreenWidth <= SystemParameters.PrimaryScreenWidth
            && SystemParameters.VirtualScreenHeight <= SystemParameters.PrimaryScreenHeight;
        var area = one
            ? SystemParameters.WorkArea
            : new Rect(SystemParameters.VirtualScreenLeft, SystemParameters.VirtualScreenTop,
                SystemParameters.VirtualScreenWidth, SystemParameters.VirtualScreenHeight);
        var border = UnseenBorder();
        return new Rect(area.Left - border, area.Top, area.Width + 2 * border, area.Height + border);
    }

    /// <summary>The width of that border at the left, the right and the bottom: the frame, which WPF gives, and Windows' padding of it, which WPF does not.</summary>
    public static double UnseenBorder() =>
        SystemParameters.WindowNonClientFrameThickness.Left
        + GetSystemMetrics(PaddedBorder) * SystemParameters.PrimaryScreenWidth / Math.Max(1, GetSystemMetrics(ScreenWidth));

    private const int ScreenWidth = 0, PaddedBorder = 92;      // SM_CXSCREEN, SM_CXPADDEDBORDER

    [DllImport("user32.dll")]
    private static extern int GetSystemMetrics(int index);

    /// <summary>A window with no saved place: in the middle, and no larger than the screen.</summary>
    public static void FirstTime(Window window)
    {
        window.WindowStartupLocation = WindowStartupLocation.CenterScreen;
        window.Width = Math.Min(window.Width, SystemParameters.WorkArea.Width);
        window.Height = Math.Min(window.Height, SystemParameters.WorkArea.Height);
    }

    public void ApplyTo(Window window)
    {
        var left = Math.Max(Left, SystemParameters.VirtualScreenLeft);
        var top = Math.Max(Top, SystemParameters.VirtualScreenTop);
        var right = Math.Min(Left + Width, SystemParameters.VirtualScreenLeft + SystemParameters.VirtualScreenWidth);
        var bottom = Math.Min(Top + Height, SystemParameters.VirtualScreenTop + SystemParameters.VirtualScreenHeight);
        if (right - left < 200 || bottom - top < 150)
        {
            window.WindowStartupLocation = WindowStartupLocation.CenterScreen;
            window.Width = Math.Min(Width, SystemParameters.WorkArea.Width);
            window.Height = Math.Min(Height, SystemParameters.WorkArea.Height);
            return;
        }
        var room = Bounds();
        window.Width = Math.Min(Width, room.Width);
        window.Height = Math.Min(Height, room.Height);
        window.Left = Math.Clamp(Left, room.Left, room.Right - window.Width);
        window.Top = Math.Clamp(Top, room.Top, room.Bottom - window.Height);
        if (Maximized) window.WindowState = WindowState.Maximized;
    }

    public static void Save(Window window)
    {
        var bounds = window.WindowState == WindowState.Normal
            ? new Rect(window.Left, window.Top, window.Width, window.Height)
            : window.RestoreBounds;
        var placement = new WindowPlacement
        {
            Left = bounds.Left,
            Top = bounds.Top,
            Width = bounds.Width,
            Height = bounds.Height,
            Maximized = window.WindowState == WindowState.Maximized
        };
        try { File.WriteAllText(AppPaths.WindowFile, JsonSerializer.Serialize(placement)); }
        catch { }
    }
}

public sealed class AppSettings
{
    public int BuildTimeoutSeconds { get; set; } = 600;
    public int ServerStartTimeoutSeconds { get; set; } = 20;
    public int SaveTimeoutSeconds { get; set; } = 15;

    /// <summary>How long a window that closes, or opens another folder, waits for the page to say whether something is unsaved, before it asks the person.</summary>
    public int PageAnswerSeconds { get; set; } = 5;

    /// <summary>How long the page waits for the window to say anything about a build it asked for, before it calls it unanswered.</summary>
    public int HostAnswerSeconds { get; set; } = 15;

    /// <summary>How many characters of the server's stderr are kept for the status bar and the start-up message.</summary>
    public int ServerErrorCharacters { get; set; } = 20000;

    /// <summary>Whether the window keeps the page'"'"'s own settings (layout, side panel, its settings rows) from one run to the next.</summary>
    public bool KeepPageSettings { get; set; } = true;

    /// <summary>The most characters (keys and values) of the page'"'"'s settings the window keeps; a change that would pass it is not kept.</summary>
    public int PageSettingsMaxCharacters { get; set; } = 200000;

    /// <summary>How long after the last change of a page setting the window writes them to disk (they are always written at close).</summary>
    public int PageSettingsSaveDelayMilliseconds { get; set; } = 500;

    /// <summary>The key that opens a folder, written "Ctrl+O", "Ctrl+Shift+K" or "Alt+F2"; one that cannot be read falls back to Ctrl+O.</summary>
    public string OpenFolderKey { get; set; } = "Ctrl+O";

    [System.Text.Json.Serialization.JsonIgnore]
    public KeyChord OpenFolderChord => KeyChord.Parse(OpenFolderKey) ?? KeyChord.Parse("Ctrl+O")!;

    public static AppSettings Load()
    {
        try
        {
            if (!File.Exists(AppPaths.SettingsFile)) return new AppSettings();
            var s = JsonSerializer.Deserialize<AppSettings>(File.ReadAllText(AppPaths.SettingsFile));
            return s ?? new AppSettings();
        }
        catch
        {
            return new AppSettings();
        }
    }
}
