"""Runs the checks of this template that need no photo, RAW file, browser or network.

Usage: .venv/bin/python tools/offline_checks.py [equivalents] [exacta] [smoke]   (no name: all three)

The pipeline's own checks were written for a project with photos, and most of them stop at the first photo. This one copies
recipe/ and tools/ to a temporary project (so nothing is written in the template), gives it the second photo entry that
equivalents_check.py needs, and runs what does not read a photo:

- equivalents_check.py: shifted() and main() of recipe/equivalents.py, with the fit replaced.
- exacta_check.py: the slope cap, the light map, the brush, the shoulder and the file writer, on synthetic skin.
- smoke_check.py: develop's box, grade() on a synthetic base, the TIFF and PNG export, and the editor's adjust().

Skipped on purpose, as they need a real photo or are too slow for CI:
- equivalents_check.check_fit: fits a master on a 1024-pixel gradient, about 30 s.
- exacta_check.check_photo: needs a photo with a master and a style reference, and the matting (pymatting).
- tools/editor_test/: test_server.py needs masters in editadas/ and inventoried faces; the .mjs tests need Playwright,
  Chrome and two photos (templates/README.md, Tests).
- recipe/develop.py itself (white balance, demosaic): reads a RAW file.
Exit 1 when a check fails.
"""

import copy
import importlib
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import ImageFont

PIPELINE = Path(__file__).resolve().parent.parent
# suite name: (module of tools/, the functions of it that run). A suite is one process in check.sh, so that their imports
# (numpy, scipy and opencv are the slow part) run on different cores.
SUITES = {
    "equivalents": ("equivalents_check", ("check_shifted", "check_main")),
    "exacta": ("exacta_check", ("check_cap", "check_light", "check_brush", "check_shoulder", "check_writer")),
    "smoke": ("smoke_check", ("main",)),
}
SKIPPED = (
    "equivalents_check.check_fit (about 30 s)",
    "exacta_check.check_photo (needs a photo, a style reference and pymatting)",
    "editor_test/ (needs masters, Chrome and Playwright)",
    "develop.py white balance and demosaic (need a RAW file)",
)


def stage(project: Path) -> None:
    """Copy recipe/ and tools/ to project/, without the vendored editor libraries and the browser tests."""
    ignore = shutil.ignore_patterns("vendor", "editor_test", "__pycache__")
    for folder in ("recipe", "tools"):
        shutil.copytree(PIPELINE / folder, project / folder, ignore=ignore)


def builtin_font_when_missing() -> None:
    """The contact sheets draw with a macOS system font (/System/Library/Fonts/Helvetica.ttc). Where the file is not there,
    as on CI's Linux, they get Pillow's built-in font: a sheet is checked for being written, not for how its text looks."""
    truetype = ImageFont.truetype

    def fallback(font, size=10, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN202
        if isinstance(font, str) and not Path(font).exists():
            return ImageFont.load_default(size)
        return truetype(font, size, *args, **kwargs)

    ImageFont.truetype = fallback


def main(names: list[str]) -> int:
    unknown = [name for name in names if name not in SUITES]
    if unknown:
        print(f"no such suite: {', '.join(unknown)}; the suites are {', '.join(SUITES)}", file=sys.stderr)
        return 2
    builtin_font_when_missing()
    failed = []
    with tempfile.TemporaryDirectory(prefix="pipeline-offline-") as temp:
        project = Path(temp)
        stage(project)
        sys.path[:0] = [str(project / "recipe"), str(project / "tools")]
        photos = importlib.import_module("photos")
        photos.PHOTOS.setdefault("PHOTO_B", copy.deepcopy(photos.PHOTOS["PHOTO_A"]))  # equivalents_check needs two
        for name in names or SUITES:
            module_name, checks = SUITES[name]
            module = importlib.import_module(module_name)
            print(f"-- {module_name}")
            for check in checks:
                getattr(module, check)()
            failed += module.failed
    for line in SKIPPED:
        print(f"skipped: {line}")
    if failed:
        print(f"{len(failed)} failed: {', '.join(failed)}")
        return 1
    print("offline checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
