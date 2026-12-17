using System.IO;
using System.Text;
using System.Text.Json;

namespace ColophonWin;

/// <summary>
/// The page's own settings (layout, side panel, the rows of its settings tab), which it keeps in browser storage under keys that start with
/// <c>app.</c>. Browser storage belongs to one origin and the origin includes the port of <c>pdfmd --serve</c>, which is another one at every
/// start, so the page would begin with its defaults every time. This keeps a copy in the data folder and the window puts it back at the next
/// start (see <c>MainWindow.NativeScript</c>). Only keys of the page's own prefix are kept, and the whole copy has a size limit (a setting).
/// </summary>
public sealed class PageStorage
{
    public const string KeyPrefix = "app.";

    private readonly object _lock = new();
    private readonly SortedDictionary<string, string> _values = new(StringComparer.Ordinal);
    private readonly string _path;
    private readonly int _maxCharacters;
    private bool _dirty;

    public PageStorage(string path, int maxCharacters)
    {
        _path = path;
        _maxCharacters = Math.Max(1000, maxCharacters);
    }

    /// <summary>What the last run kept; a missing, damaged or oversized file is ignored (the page then starts with its defaults).</summary>
    public static PageStorage Load(string path, int maxCharacters)
    {
        var storage = new PageStorage(path, maxCharacters);
        try
        {
            if (!File.Exists(path)) return storage;
            var read = JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(path, Encoding.UTF8));
            if (read is null) return storage;
            foreach (var (key, value) in read) storage.Set(key, value);
            storage._dirty = false;
        }
        catch
        {
            // a damaged file is not worth a message: the page's defaults come back and the next save writes a good file
        }
        return storage;
    }

    public int Count { get { lock (_lock) return _values.Count; } }

    public string? Get(string key)
    {
        lock (_lock) return _values.TryGetValue(key, out var value) ? value : null;
    }

    /// <summary>Keeps a value; false when the key is not the page's own or the copy would pass its limit (the value is then not kept).</summary>
    public bool Set(string key, string value)
    {
        if (!key.StartsWith(KeyPrefix, StringComparison.Ordinal) || key.Length == KeyPrefix.Length) return false;
        lock (_lock)
        {
            var size = Size() - (_values.TryGetValue(key, out var old) ? key.Length + old.Length : 0) + key.Length + value.Length;
            if (size > _maxCharacters) return false;
            _values[key] = value;
            _dirty = true;
            return true;
        }
    }

    public bool Remove(string key)
    {
        lock (_lock)
        {
            if (!_values.Remove(key)) return false;
            _dirty = true;
            return true;
        }
    }

    public void Clear()
    {
        lock (_lock)
        {
            if (_values.Count == 0) return;
            _values.Clear();
            _dirty = true;
        }
    }

    /// <summary>The copy as one JSON object, which is also a JavaScript object literal.</summary>
    public string ToJson()
    {
        lock (_lock) return JsonSerializer.Serialize(_values);
    }

    /// <summary>Writes the copy if it changed, through a temporary file so that a crash leaves the old one whole. True when it is on disk.</summary>
    public bool Save()
    {
        string json;
        lock (_lock)
        {
            if (!_dirty) return true;
            json = JsonSerializer.Serialize(_values);
            _dirty = false;
        }
        try
        {
            var temporary = _path + ".tmp";
            File.WriteAllText(temporary, json, new UTF8Encoding(false));
            File.Move(temporary, _path, true);
            return true;
        }
        catch
        {
            lock (_lock) _dirty = true;
            return false;
        }
    }

    private int Size()
    {
        var size = 0;
        foreach (var (key, value) in _values) size += key.Length + value.Length;
        return size;
    }
}
