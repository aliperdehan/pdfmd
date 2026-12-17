namespace ColophonWin;

/// <summary>
/// Which pages may talk to the shell and which may be shown in its window. The shell's page is the one <c>pdfmd --serve</c> prints:
/// <c>http://127.0.0.1:PORT/</c> for the port of the server it started. A command from any other page (a link that got through,
/// a frame, a page the shell itself drew with NavigateToString) is ignored, and a navigation away from that origin is cancelled.
/// </summary>
public static class Origins
{
    /// <summary>True when <paramref name="uri"/> is on the served origin: http, host 127.0.0.1, exactly this port.</summary>
    public static bool IsServeOrigin(string? uri, int? port)
    {
        if (port is null or <= 0 || string.IsNullOrEmpty(uri)) return false;
        if (!Uri.TryCreate(uri, UriKind.Absolute, out var parsed)) return false;
        return parsed.Scheme == Uri.UriSchemeHttp && parsed.Host == "127.0.0.1" && parsed.Port == port;
    }

    /// <summary>
    /// True when the window may go to <paramref name="uri"/>: the served origin, the blank page, and the data: and blob: pages
    /// the shell and the studio draw themselves. Everything else (another host, another port, https, file:) is refused.
    /// </summary>
    public static bool MayNavigate(string? uri, int? port)
    {
        if (string.IsNullOrEmpty(uri)) return false;
        if (IsServeOrigin(uri, port)) return true;
        if (!Uri.TryCreate(uri, UriKind.Absolute, out var parsed)) return false;
        return parsed.Scheme is "about" or "data" or "blob" && (parsed.Scheme != "about" || uri == "about:blank");
    }

    /// <summary>True for an http or https address, which a refused navigation may hand to the default browser.</summary>
    public static bool IsWeb(string? uri) =>
        Uri.TryCreate(uri, UriKind.Absolute, out var parsed) && (parsed.Scheme == Uri.UriSchemeHttp || parsed.Scheme == Uri.UriSchemeHttps);
}
