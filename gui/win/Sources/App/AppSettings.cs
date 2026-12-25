using System.IO;
using System.Text.Json;

namespace ColophonWin;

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

    /// <summary>Whether the window keeps the page's own settings (layout, side panel, its settings rows) from one run to the next.</summary>
    public bool KeepPageSettings { get; set; } = true;

    /// <summary>The most characters (keys and values) of the page's settings the window keeps; a change that would pass it is not kept.</summary>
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
