"""The SVG converter profile and reuse of cached SVG fallbacks."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/, for isolation_support
import isolation_support  # noqa: E402,F401  (the run's own cache, config and data folders: never the real ones)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

from pdfmd_images import svg  # noqa: E402


class SofficeProfile(unittest.TestCase):
    def test_the_profile_is_a_file_url(self):
        with tempfile.TemporaryDirectory() as folder:
            scratch = Path(folder)
            seen = []

            def run(command, **_):
                seen.append(command)
                return mock.Mock(stdout="", stderr="")

            with mock.patch("pdfmd_images.svg.subprocess.run", run):
                svg._run("soffice", scratch / "a.svg", scratch / "out.pdf", scratch, lambda name: None, lambda: "soffice")
            [option] = [part for part in seen[0] if part.startswith("-env:UserInstallation=")]
            self.assertEqual(option, "-env:UserInstallation=" + (scratch / "profile").as_uri())
            self.assertTrue(option.startswith("-env:UserInstallation=file:///"), option)


if __name__ == "__main__":
    unittest.main()

class CachedFallback(unittest.TestCase):
    def test_reuses_a_readable_fallback_when_the_sidecar_cannot_be_written(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            source = cache / "a.svg"
            source.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
            target = cache / svg.cache_name(source)
            fallback = target.with_name(target.stem + "-192.png")
            fallback.write_bytes(b"cached PNG")
            sidecar = fallback.with_suffix(".json")
            sidecar.write_text('{"available": ["typst"]}', encoding="utf-8")
            with mock.patch.object(svg, "write_cached", side_effect=PermissionError("read-only cache")) as write, \
                    mock.patch.object(svg, "available_converters", return_value=["typst", "resvg"]), \
                    mock.patch.object(svg, "_run", return_value=(False, "converter failed")) as run:
                self.assertEqual(svg.convert_svg(source, cache), (fallback, ""))
                write.assert_not_called()
                run.assert_not_called()

            with mock.patch.object(svg, "write_cached", side_effect=PermissionError("read-only cache")) as write, \
                    mock.patch.object(svg, "available_converters", return_value=["typst", "svglib", "resvg"]), \
                    mock.patch.object(svg, "_run", return_value=(False, "converter failed")) as run:
                self.assertEqual(svg.convert_svg(source, cache), (fallback, ""))
                write.assert_called_once_with(sidecar, b'{"available": ["svglib", "typst"]}')
                self.assertEqual([call.args[0] for call in run.call_args_list], ["svglib"])
