using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows;

namespace ColophonWin;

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
