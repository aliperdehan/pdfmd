using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace ColophonWin;

/// <summary>A file of the project that the page cannot show (a Word file, an archive), for its own app: which file is meant, and whether it is opened or only shown in its folder.</summary>
public static class OwnApp
{
    // What is opened. Everything else is only shown: Windows runs far more kinds of file than a list of forbidden ones could name.
    // Left out on purpose: Office files made to carry macros (.docm, .xlsm, .pptm) and .svg, which can hold a script.
    private static readonly HashSet<string> Documents = new((
        ".pdf .epub .docx .doc .dotx .odt .rtf .xlsx .xls .xltx .ods .pptx .ppt .potx .ppsx .odp .odg " +
        ".png .jpg .jpeg .gif .bmp .tif .tiff .webp .heic .heif .avif .jxl .ico .psd " +
        ".mp3 .m4a .aac .wav .flac .ogg .oga .opus .wma .aif .aiff .mid .midi " +
        ".mp4 .m4v .mov .avi .mkv .webm .wmv .mpg .mpeg .3gp " +
        ".ttf .otf .ttc .woff .woff2").Split(' '), StringComparer.OrdinalIgnoreCase);

    public static bool IsDocument(string file) => Documents.Contains(Path.GetExtension(file));

    /// <summary>The file the page names, relative to <paramref name="folder"/>, with links followed; null when there is no such file inside the folder.</summary>
    public static string? Inside(string folder, string? path)
    {
        // Judged by its spelling first: only to ask whether \\server\share\x is there would already speak to that server.
        if (string.IsNullOrWhiteSpace(path) || path.IndexOfAny([':', '\0']) >= 0 || Path.IsPathRooted(path)) return null;
        try
        {
            var root = Path.GetFullPath(folder);
            var file = Path.GetFullPath(Path.Combine(root, path));
            if (Below(root, file) is null || !File.Exists(file)) return null;
            // A link in the folder may lead out of it: both are compared again where they really are.
            return RealPath(root) is { } realRoot && RealPath(file) is { } realFile && Below(realRoot, realFile) is { } name ? Path.Combine(root, name) : null;
        }
        catch (Exception e) when (e is ArgumentException or IOException or NotSupportedException or UnauthorizedAccessException) { return null; }
    }

    private static string? Below(string root, string file)
    {
        var start = root.EndsWith('\\') ? root : root + "\\";
        return file.Length > start.Length && file.StartsWith(start, StringComparison.OrdinalIgnoreCase) ? file[start.Length..] : null;
    }

    private static string? RealPath(string path)
    {
        // 7: others may read, write and delete it meanwhile; 3: it must be there; the flag is what lets a folder be asked.
        using var handle = CreateFile(path, 0, 7, 0, 3, 0x02000000, 0);
        if (handle.IsInvalid) return null;
        var text = new StringBuilder(32768);
        var length = GetFinalPathNameByHandle(handle, text, (uint)text.Capacity, 0);
        return length > 0 && length < text.Capacity ? text.ToString() : null;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, EntryPoint = "CreateFileW", SetLastError = true)]
    private static extern SafeFileHandle CreateFile(string name, uint access, uint share, nint security, uint creation, uint flags, nint template);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, EntryPoint = "GetFinalPathNameByHandleW", SetLastError = true)]
    private static extern uint GetFinalPathNameByHandle(SafeFileHandle file, StringBuilder path, uint length, uint flags);
}
