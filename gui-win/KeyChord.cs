using System.Globalization;
using System.Windows.Input;

namespace ColophonWin;

/// <summary>
/// A key binding written as text in the settings file ("Ctrl+O", "Ctrl+Shift+K", "Alt+F2"): one or more of Ctrl, Alt, Shift,
/// then a letter, a digit or F1 to F24. At least Ctrl or Alt is required, so a binding can never take plain typing. The same
/// chord is matched in WPF (a key the window sees) and in the page (a key the web view sees), by the key's position
/// (<c>code</c>), so it works on a Russian or Greek layout too.
/// </summary>
public sealed record KeyChord(bool Ctrl, bool Alt, bool Shift, string Code, string Letter, Key WpfKey)
{
    public string Label =>
        (Ctrl ? "Ctrl+" : "") + (Alt ? "Alt+" : "") + (Shift ? "Shift+" : "") +
        (Letter.Length > 0 ? Letter.ToUpperInvariant() : Code);

    public static KeyChord? Parse(string? text)
    {
        if (string.IsNullOrWhiteSpace(text)) return null;
        bool ctrl = false, alt = false, shift = false;
        string? key = null;
        foreach (var raw in text.Split('+'))
        {
            var word = raw.Trim();
            if (word.Length == 0) return null;
            switch (word.ToLowerInvariant())
            {
                case "ctrl" or "control": if (ctrl) return null; ctrl = true; break;
                case "alt": if (alt) return null; alt = true; break;
                case "shift": if (shift) return null; shift = true; break;
                default: if (key is not null) return null; key = word; break;
            }
        }
        if (key is null || !(ctrl || alt)) return null;

        if (key.Length == 1 && key[0] is >= 'A' and <= 'Z' or >= 'a' and <= 'z')
        {
            var upper = char.ToUpperInvariant(key[0]);
            return new KeyChord(ctrl, alt, shift, "Key" + upper, char.ToLowerInvariant(upper).ToString(),
                                (Key)((int)Key.A + (upper - 'A')));
        }
        if (key.Length == 1 && key[0] is >= '0' and <= '9')
            return new KeyChord(ctrl, alt, shift, "Digit" + key, key, (Key)((int)Key.D0 + (key[0] - '0')));
        if ((key[0] is 'F' or 'f') && int.TryParse(key.AsSpan(1), NumberStyles.None, CultureInfo.InvariantCulture, out var n) && n is >= 1 and <= 24)
            return new KeyChord(ctrl, alt, shift, "F" + n.ToString(CultureInfo.InvariantCulture), "", (Key)((int)Key.F1 + (n - 1)));
        return null;
    }

    /// <summary>True when this key press, with these modifiers held, is the chord.</summary>
    public bool Matches(Key pressed, ModifierKeys modifiers) =>
        pressed == WpfKey &&
        modifiers.HasFlag(ModifierKeys.Control) == Ctrl &&
        modifiers.HasFlag(ModifierKeys.Alt) == Alt &&
        modifiers.HasFlag(ModifierKeys.Shift) == Shift;
}
