using System.IO;

namespace ColophonWin;

public sealed record CommandLineTarget(string? Folder, string? File, string? Error)
{
    /// <summary>The .mdz that is meant, which pdfmd opens itself; null for anything else. A folder may have such a name too.</summary>
    public string? Archive => Folder is not null && IsArchive(File) ? Path.Combine(Folder, File!) : null;

    public static bool IsArchive(string? name) => name?.EndsWith(".mdz", StringComparison.OrdinalIgnoreCase) == true;

    internal string[] Conversion { get; init; } = Array.Empty<string>();

    private static readonly HashSet<string> Convertible = new(StringComparer.OrdinalIgnoreCase)
    {
        ".md", ".markdown", ".mdown", ".mkd", ".mkdn", ".mdwn", ".mdz", ".doc", ".docx", ".docm", ".odt", ".ott", ".rtf"
    };

    private static readonly HashSet<string> Documents = new(Convertible, StringComparer.OrdinalIgnoreCase)
    {
        ".mdz", ".pdf", ".txt", ".qmd", ".typ", ".tex", ".bib", ".yaml", ".yml", ".csl", ".csv",
        ".html", ".htm", ".css", ".lua", ".rst", ".org", ".text", ".json", ".xml", ".tsv"
    };

    public static CommandLineTarget Parse(string[] args)
    {
        var merge = args.FirstOrDefault() == "--merge";
        if (merge || args.FirstOrDefault() == "--convert")
        {
            try
            {
                var paths = args.Skip(1).Select(path => Path.GetFullPath(path)).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
                if (merge)
                {
                    if (paths.Length == 0 || paths.Any(p => !System.IO.File.Exists(p) ||
                            !string.Equals(Path.GetExtension(p), ".pdf", StringComparison.OrdinalIgnoreCase)))
                        return new(null, null, "Choose PDF files to merge.");
                    return new(null, null, null) { Conversion = paths };
                }
                if (paths.Length == 0 || paths.Any(path => !Convertible.Contains(Path.GetExtension(path)) || !System.IO.File.Exists(path)))
                    return new(null, null, "Choose Markdown, MDZip, Word, OpenDocument or Rich Text files to convert.");
                return new(null, null, null) { Conversion = paths };
            }
            catch (Exception ex) { return new(null, null, "That selection cannot be read: " + ex.Message); }
        }

        var words = args.Where(a => !a.StartsWith("--", StringComparison.Ordinal)).ToArray();
        if (words.Length == 0) return new(null, null, null);
        if (words.Length > 1)
        {
            if (!words.All(System.IO.File.Exists)) return new(null, null, "Choose files or one folder.");
            return new(null, null, null) { Conversion = words.Select(Path.GetFullPath).Distinct(StringComparer.OrdinalIgnoreCase).ToArray() };
        }

        string path;
        try { path = Path.GetFullPath(words[0]); }
        catch (Exception ex) { return new(null, null, "That path cannot be read: " + ex.Message); }

        if (Directory.Exists(path)) return new(path, null, null);
        if (System.IO.File.Exists(path))
        {
            if (!Documents.Contains(Path.GetExtension(path))) return new(null, null, null) { Conversion = new[] { path } };
            var folder = Path.GetDirectoryName(path);
            return folder is null
                ? new(null, null, "That file has no folder.")
                : new(folder, Path.GetFileName(path), null);
        }

        var parent = Path.GetDirectoryName(path);
        if (parent is not null && Directory.Exists(parent)) return new(parent, Path.GetFileName(path), null);
        return new(null, null, "No such file or folder: " + path);
    }
}
