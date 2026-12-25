using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using Microsoft.Win32;

namespace ColophonWin;

public static class Theme
{
    public static bool IsDark()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
            return key?.GetValue("AppsUseLightTheme") is int light && light == 0;
        }
        catch
        {
            return false;
        }
    }

    public static void Apply(bool dark)
    {
        var r = Application.Current.Resources;
        r["WindowBrush"] = Brush(dark ? "#202020" : "#F3F3F3");
        r["PanelBrush"] = Brush(dark ? "#2B2B2B" : "#FAFAFA");
        r["ForegroundBrush"] = Brush(dark ? "#F0F0F0" : "#1B1B1B");
        r["MutedBrush"] = Brush(dark ? "#A0A0A0" : "#666666");
        r["BorderBrush"] = Brush(dark ? "#3C3C3C" : "#D6D6D6");
        r["ButtonBrush"] = Brush(dark ? "#333333" : "#FFFFFF");
        r["ButtonHoverBrush"] = Brush(dark ? "#404040" : "#EDEDED");
        r["CaptionHoverBrush"] = Brush(dark ? "#3A3A3A" : "#E2E2E2");
        r["TextBackgroundBrush"] = Brush(dark ? "#1B1B1B" : "#FFFFFF");
        r["AccentBrush"] = Brush(dark ? "#6FA8F0" : "#2F6FBA");
    }

    public static void ApplyTitleBar(Window window, bool dark)
    {
        var hwnd = new WindowInteropHelper(window).Handle;
        if (hwnd == IntPtr.Zero) return;
        var value = dark ? 1 : 0;
        if (DwmSetWindowAttribute(hwnd, 20, ref value, sizeof(int)) != 0)
            DwmSetWindowAttribute(hwnd, 19, ref value, sizeof(int));
    }

    /// <summary>Gives one part of the window the page's colours in place of the system's; null takes them away again.</summary>
    internal static void Apply(FrameworkElement part, PageLook? look)
    {
        var r = part.Resources;
        foreach (var name in new[] { "WindowBrush", "PanelBrush", "ForegroundBrush", "MutedBrush", "BorderBrush", "CaptionHoverBrush", "AccentBrush" })
            r.Remove(name);
        if (look is null) return;
        r["PanelBrush"] = Brush(look.Back);                                                     // the chosen tab goes over into the page's top row
        r["WindowBrush"] = Brush(Mix(look.Back, Colors.Black, look.Dark ? 0.25 : 0.06));        // the bar behind it is darker, in both looks
        r["ForegroundBrush"] = Brush(look.Text);
        r["MutedBrush"] = Brush(look.Dim);
        r["BorderBrush"] = Brush(look.Line);
        r["CaptionHoverBrush"] = Brush(Mix(look.Back, look.Text, 0.12));
        r["AccentBrush"] = Brush(look.Accent);
    }

    private static Color Mix(Color one, Color other, double share)
    {
        byte Of(byte a, byte b) => (byte)Math.Round(a + (b - a) * share);
        return Color.FromRgb(Of(one.R, other.R), Of(one.G, other.G), Of(one.B, other.B));
    }

    private static SolidColorBrush Brush(string colour) => Brush((Color)ColorConverter.ConvertFromString(colour));

    private static SolidColorBrush Brush(Color colour)
    {
        var b = new SolidColorBrush(colour);
        b.Freeze();
        return b;
    }

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
}

/// <summary>The colours of the page's top row, as it sends them.</summary>
public sealed record PageLook(bool Dark, Color Back, Color Text, Color Dim, Color Line, Color Accent)
{
    /// <summary>The look in the page's state; null when it has none, or one that cannot be read: then the system's colours stay.</summary>
    internal static PageLook? From(JsonElement state)
    {
        if (!state.TryGetProperty("look", out var look) || look.ValueKind != JsonValueKind.Object) return null;
        Color? Read(string name)
        {
            if (!look.TryGetProperty(name, out var value) || value.ValueKind != JsonValueKind.String) return null;
            try { return ColorConverter.ConvertFromString(value.GetString()) is Color { A: 255 } colour ? colour : null; }
            catch (Exception e) when (e is FormatException or NotSupportedException) { return null; }
        }
        return Read("back") is { } back && Read("text") is { } text && Read("dim") is { } dim && Read("line") is { } line && Read("accent") is { } accent
            ? new PageLook(look.TryGetProperty("dark", out var dark) && dark.ValueKind == JsonValueKind.True, back, text, dim, line, accent)
            : null;
    }
}

public sealed class ThemeWatcher : IDisposable
{
    public event Action<bool>? Changed;

    public ThemeWatcher()
    {
        SystemEvents.UserPreferenceChanged += OnPreferenceChanged;
    }

    private void OnPreferenceChanged(object sender, UserPreferenceChangedEventArgs e)
    {
        var dark = Theme.IsDark();
        Application.Current?.Dispatcher.BeginInvoke(() => Changed?.Invoke(dark));
    }

    public void Dispose()
    {
        SystemEvents.UserPreferenceChanged -= OnPreferenceChanged;
    }
}
