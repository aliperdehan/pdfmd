"""One download of a pinned file, asked again when the mirror that answered was bad.

`mirrors.ctan.org` is a redirector: every request is sent on to some CTAN mirror, and a mirror with an incomplete certificate
chain, a dead connection or a corrupt copy fails a download that the next mirror would serve. For a URL on that host (only that
host) a TLS/certificate, connection or time-out error, or a file that fails its checksum, is retried: the setting
`download-retries` is the number of EXTRA tries after the first (default 5; 0: no retry; a negative number: no limit, Ctrl-C
stops it). Each failed try logs one WARN naming the mirror it reached (or saying that the redirector itself failed, as with a
certificate that this machine's own store rejects) and the error; the last failure is raised as it is.

A machine whose certificate store is out of date (an expired root, a missing one: old Windows, a minimal container) rejects
sites that are fine, and every font is pinned by a checksum that is checked before the file is kept. So, as a last resort,
`fetch(..., unverified=True)` asks again with certificate checking off; it refuses to do so without a `check` (a file that is
not verified by content must never be fetched unverified). The installer uses it only after every source has failed on a
certificate error, and the setting `download-tls-fallback` (on by default, read from the machine's setup only) turns it off.
"""

from __future__ import annotations

import http.client
import ssl
import socket
import urllib.error
import urllib.request
from typing import Callable
from urllib.parse import urlsplit

REDIRECTOR = "mirrors.ctan.org"
DEFAULT_RETRIES = 5
DEFAULT_TLS_FALLBACK = True


class ChecksumMismatch(OSError):
    """The download arrived whole but is not the pinned file."""


# TLS and certificate errors, a refused or reset connection, a time-out, a body cut short. An HTTP status (404, 500) is not here.
RETRYABLE = (ssl.SSLError, ssl.CertificateError, ConnectionError, TimeoutError, http.client.IncompleteRead, ChecksumMismatch)


def retries_setting(core) -> int:
    """`download-retries` from the setup's options: extra tries after the first; negative (or infinite) = -1, no limit."""
    value = core.option_flag_number(core.config_options().get("download-retries"))
    if value is None:
        return DEFAULT_RETRIES
    return -1 if value < 0 or value == float("inf") else int(value)


def tls_fallback_setting(core) -> bool:
    """`download-tls-fallback` from the setup's options: whether the last-resort unverified try is allowed (default on)."""
    value = core.option_flag(core.config_options().get("download-tls-fallback"))
    return DEFAULT_TLS_FALLBACK if value is None else value


def is_certificate_error(error: BaseException) -> bool:
    """The error is a failed certificate check (an expired or unknown certificate, a wrong host name)."""
    if isinstance(error, urllib.error.URLError):
        error = error.reason
    return isinstance(error, (ssl.SSLCertVerificationError, ssl.CertificateError))


def unverified_context() -> ssl.SSLContext:
    """A TLS context that encrypts but accepts any certificate: only for a download that is verified by its content."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def _retryable(error: BaseException) -> bool:
    if isinstance(error, urllib.error.HTTPError):
        return False
    if isinstance(error, urllib.error.URLError):          # urlopen wraps the TLS, connection and time-out errors of the socket
        error = error.reason
    return (isinstance(error, RETRYABLE)
            or isinstance(error, socket.gaierror) and error.errno == socket.EAI_AGAIN)


class _Recorder(urllib.request.HTTPRedirectHandler):
    """Remembers the last place the redirector sent the request to, so that a failure can name the mirror."""
    last = ""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.last = newurl
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, opener: Callable, log: Callable[[str], None], retries: int = DEFAULT_RETRIES, agent: str = "pdfmd-fonts",
          timeout: int = 300, check: Callable[[bytes], None] | None = None, unverified: bool = False) -> bytes:
    """The bytes at `url`; `check(data)` raises `ChecksumMismatch` for a wrong file. See the module docstring for the retries
    and for `unverified` (certificate checking off; needs `check`)."""
    if unverified and check is None:
        raise ValueError("a download without certificate checking must be checked by its content")
    context = unverified_context() if unverified else None
    again = urlsplit(url).hostname == REDIRECTOR
    tries = 0
    while True:
        recorder = _Recorder()
        mirror = ""
        try:
            request = urllib.request.Request(url, headers={"User-Agent": agent})
            if opener is urllib.request.urlopen:           # the real one: its redirects are watched; a given opener is used as it is
                handlers = [recorder] + ([urllib.request.HTTPSHandler(context=context)] if context else [])
                opener_call = urllib.request.build_opener(*handlers).open
            elif context:
                def opener_call(request, timeout=None):
                    return opener(request, timeout=timeout, context=context)
            else:
                opener_call = opener
            with opener_call(request, timeout=timeout) as response:
                final = response.geturl() if callable(getattr(response, "geturl", None)) else ""
                mirror = urlsplit(final).hostname or "" if isinstance(final, str) else ""
                data = response.read()
            if check is not None:
                check(data)
            return data
        except Exception as error:
            if not again or not _retryable(error) or (retries >= 0 and tries >= retries):
                raise
            tries += 1
            host = mirror or urlsplit(recorder.last).hostname
            more = "" if retries < 0 else f" of {retries}"
            who = (f"{REDIRECTOR} sent the download to {host}, which failed" if host
                   else f"{REDIRECTOR} itself could not be reached (before it named a mirror)")
            message = f"WARN  {who}: {error}; asking again (retry {tries}{more})"
            if log is print:
                from pdfmd_log import emit

                emit("warning", "font-download", message)
            else:
                log(message)
