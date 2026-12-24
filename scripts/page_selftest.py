#!/usr/bin/env python3
"""Run the self-test of Colophon's page in a real browser, against a real `pdfmd --serve`.

    python3 scripts/page_selftest.py firefox [--pictures DIR] [--timeout SECONDS]

BROWSER is firefox, chrome, edge or safari; its WebDriver (geckodriver, chromedriver, msedgedriver, safaridriver) must be on the PATH or in the folder that
GitHub's runners name (GECKOWEBDRIVER, CHROMEWEBDRIVER, EDGEWEBDRIVER). Only the standard library is used: WebDriver is JSON over HTTP. The server's
settings and caches are scratch ones. Exit status 0 when every check of the page passed."""
import argparse
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BROWSERS = {
    "firefox": ("geckodriver", "GECKOWEBDRIVER", {"browserName": "firefox", "moz:firefoxOptions": {"args": ["-headless"]}}),
    "chrome": ("chromedriver", "CHROMEWEBDRIVER", {"browserName": "chrome", "goog:chromeOptions": {"args": ["--headless=new"]}}),
    "edge": ("msedgedriver", "EDGEWEBDRIVER", {"browserName": "MicrosoftEdge", "ms:edgeOptions": {"args": ["--headless=new"]}}),
    "safari": ("safaridriver", "", {"browserName": "safari"}),
}
WINDOW = {"width": 1360, "height": 860}


def ask(method, url, body=None, timeout=60):
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return json.loads(answer.read())["value"]
    except urllib.error.HTTPError as error:
        raise SystemExit(f"{method} {url}: {error.read().decode('utf-8', 'replace')[:500]}") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("browser", choices=sorted(BROWSERS))
    parser.add_argument("--pictures", metavar="DIR", help="save a picture of the page before and after the checks")
    parser.add_argument("--timeout", type=float, default=120, help="seconds the checks may take (default 120)")
    options = parser.parse_args()
    name, place, wanted = BROWSERS[options.browser]
    driver = shutil.which(name, path=os.pathsep.join(filter(None, [os.environ.get(place, ""), os.environ.get("PATH", "")])))
    if driver is None:
        raise SystemExit(f"{name} was not found")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory() as scratch:
        project = Path(scratch, "demo")
        shutil.copytree(ROOT / "gui" / "web" / "demo", project)
        env = {**os.environ, "PYTHONUTF8": "1", **{key: str(Path(scratch, key)) for key in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")}}
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        started = [subprocess.Popen([sys.executable, str(ROOT / "scripts" / "pdfmd"), "--serve", str(project)], stdout=subprocess.PIPE, text=True,
                                    encoding="utf-8", env=env),
                   subprocess.Popen([driver, f"--port={port}"] if options.browser != "safari" else [driver, "-p", str(port)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
        try:
            page = json.loads(next(line for line in started[0].stdout if line.startswith("{")))["url"]
            base = f"http://127.0.0.1:{port}"
            for _ in range(100):
                try:
                    if ask("GET", base + "/status")["ready"]:
                        break
                except OSError:
                    time.sleep(.2)
            session = ask("POST", base + "/session", {"capabilities": {"alwaysMatch": wanted}}, timeout=120)
            here = f"{base}/session/{session['sessionId']}"
            about = session["capabilities"]
            ask("POST", here + "/window/rect", WINDOW)

            def picture(when):
                if options.pictures:
                    Path(options.pictures).mkdir(parents=True, exist_ok=True)
                    Path(options.pictures, f"{sys.platform}-{options.browser}-{when}.png").write_bytes(base64.b64decode(ask("GET", here + "/screenshot")))

            def js(code):
                return ask("POST", here + "/execute/sync", {"script": code, "args": []})

            ask("POST", here + "/url", {"url": page})             # the real folder first: this is what a person sees
            until = time.time() + options.timeout
            while time.time() < until and not js("return document.querySelectorAll('#side .row').length"):
                time.sleep(.2)
            files = js("return [...document.querySelectorAll('#side .row')].map(r => r.textContent)")
            time.sleep(1)
            picture("folder")
            ask("POST", here + "/url", {"url": "about:blank"})    # only the part after # differs: without this the page would not load again
            ask("POST", here + "/url", {"url": page + "#selftest"})
            text = ""
            while time.time() < until and not re.search(r"SELFTEST (OK|FAILED)", text):
                time.sleep(.5)
                text = js("const e = document.getElementById('selftest'); return e ? e.textContent : ''")
            picture("checks")
            lines = text.splitlines()
            passed = sum(line.startswith("ok") for line in lines)
            print(f"{about.get('browserName')} {about.get('browserVersion')} on {sys.platform}: {passed} checks passed; {len(files)} rows in the side panel of a real folder")
            for line in lines:
                if not line.startswith("ok"):
                    print("  " + line)
            ask("DELETE", here)
            return 0 if "SELFTEST OK" in text and files else 1
        finally:
            for process in reversed(started):
                process.terminate()
            for process in started:
                try:
                    process.wait(10)
                except subprocess.TimeoutExpired:
                    process.kill()


if __name__ == "__main__":
    sys.exit(main())
