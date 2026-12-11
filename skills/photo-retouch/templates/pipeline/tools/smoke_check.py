"""Smoke test of the develop-to-export path on a synthetic image: no RAW file, no photo, no browser.

Usage: .venv/bin/python tools/smoke_check.py   (offline_checks.py runs it on a copy, with the other offline checks)

The image is 960 x 640 pixels and made in the test: a wall with a soft light falloff, and below it a gray ramp, a
skin-colored patch and a black patch. It goes through the same functions a real photo does after develop.py:

- recipe/develop.py: frac_box, the only part of it that needs no RAW file (the white balance and the demosaic read one).
- recipe/common.py: save_linear and load_linear (the float16 base), and the sRGB and Lab conversions.
- recipe/grade.py: grade() on that base (wall light, exposure, curve, color, sharpening), then the 16-bit TIFF and the
  PNG that SKILL.md step 4 measures.
- recipe/adjust.py: the editor's light and color, on the same ramp.

It writes under work/ and editadas/ of the project it runs in, and deletes what it wrote.
"""

import sys
from pathlib import Path

import cv2
import numpy as np
import tifffile
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "recipe"))
import adjust  # noqa: E402
import develop  # noqa: E402
import grade  # noqa: E402
import photos  # noqa: E402
import wall  # noqa: E402
from common import (  # noqa: E402
    EDITED,
    WORK,
    lab,
    lab_to_linear,
    linear_to_srgb,
    load_linear,
    luminance,
    save_linear,
    save_png,
    save_tiff16,
    srgb_to_linear,
)

NAME = "SMOKE_SYNTHETIC"
RAMP = slice(490, 550)  # rows of the bare ramp
SKIN = (slice(575, 615), slice(300, 460))
BLACK = (slice(575, 615), slice(720, 800))
H, W = 640, 960  # wall.py measures the wall at 1/16 and blurs it with sigma 8, so a smaller wall has no pixel to fit
failed = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'ok ' if ok else 'MAL'} {name}{'' if ok else f'  ({detail})'}", flush=True)
    if not ok:
        failed.append(name)


def wall_surface() -> np.ndarray:
    """The wall's linear light: 0.3 in the middle, falling off 7 % toward the corners."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    return 0.3 * (1 - 0.25 * ((x / W - 0.5) ** 2 + (y / H - 0.4) ** 2))


def synthetic() -> np.ndarray:
    """Linear sRGB, float32: the wall, and in the bottom quarter a gray ramp from 0.02 to 0.5, a skin patch, black cloth."""
    img = np.repeat(wall_surface()[..., None], 3, axis=2).astype(np.float32)
    img[480:560] = np.linspace(0.02, 0.5, W, dtype=np.float32)[None, :, None]
    img[568:624, 280:480] = np.array([0.30, 0.17, 0.12], np.float32)  # skin
    img[568:624, 700:820] = 0.01  # black cloth
    return img


def check_develop() -> None:
    box = develop.frac_box((0.1, 0.5, 0.25, 0.75), (100, 200))
    check(
        "develop.frac_box: fractions of the height and width to pixel slices",
        box == (slice(10, 50), slice(50, 150)),
        f"{box}",
    )


def check_conversions() -> None:
    ramp = np.linspace(0, 1, 256, dtype=np.float32)
    check(
        "common: sRGB to linear and back is the identity",
        float(np.abs(srgb_to_linear(linear_to_srgb(ramp)) - ramp).max()) < 1e-5,
    )
    img = synthetic()
    back = lab_to_linear(lab(img))
    check(
        "common: Lab and back is the identity (the base stays linear sRGB)",
        float(np.abs(back - img).max()) < 1e-4,
        f"{float(np.abs(back - img).max()):.2g}",
    )
    gray = lab(np.full((1, 1, 3), 0.18, np.float32))[0, 0]
    check("common: a gray has no a* or b*", abs(float(gray[1])) < 0.5 and abs(float(gray[2])) < 0.5, f"{gray}")


def check_grade() -> None:
    photos.PHOTOS[NAME] = {"wall": [(0.05, 0.25, 0.05, 0.4), (0.05, 0.25, 0.6, 0.95)], "faces": []}
    try:
        base = synthetic()
        path = save_linear(base, NAME, "retocada")
        again = load_linear(NAME, "retocada")
        check(
            "common: the float16 base reads back (save_linear, load_linear)",
            path.exists() and again.shape == base.shape and float(np.abs(again - base).max()) < 1e-3,
        )
        field = wall.light_field(base, NAME)
        truth = np.log2(cv2.resize(wall_surface(), field.shape[::-1], interpolation=cv2.INTER_AREA))
        mask = (
            cv2.erode(
                wall.wall_mask(cv2.resize(base, field.shape[::-1], interpolation=cv2.INTER_AREA), 0.3),
                np.ones((5, 5), np.uint8),
            )
            > 0.5
        )
        error = float(np.abs((field - field[mask].mean()) - (truth - truth[mask].mean()))[mask].max())
        check(
            "wall: the light field follows the wall's falloff to 0.02 EV",
            bool(mask.any()) and error < 0.02,
            f"{error:.3f} EV on {int(mask.sum())} px",
        )
        srgb, ends = grade.grade(NAME)
        ramp = srgb[RAMP]
        gray = srgb[RAMP, 600:700]
        check(
            "grade: float32 sRGB of the input's shape",
            srgb.dtype == np.float32 and srgb.shape == base.shape,
            f"{srgb.dtype} {srgb.shape}",
        )
        check(
            "grade: every value finite and in 0..1",
            bool(np.isfinite(srgb).all() and srgb.min() >= 0 and srgb.max() <= 1),
            f"{srgb.min()} {srgb.max()}",
        )
        check("grade: no eye layers without faces", ends == [], f"{ends}")
        y = luminance(srgb)[520]
        check(
            "grade: a darker input is never lighter on the output (the tone curve is monotone)",
            bool((np.diff(y) >= -1e-5).all()),
            f"{np.diff(y).min()}",
        )
        check(
            "grade: the exposure lifts the middle of the ramp",
            float(luminance(gray).mean()) > float(luminance(linear_to_srgb(base[RAMP, 600:700])).mean()),
        )
        check(
            "grade: grays stay gray",
            float(np.abs(ramp[..., 0] - ramp[..., 2]).max()) < 0.01,
            f"{float(np.abs(ramp[..., 0] - ramp[..., 2]).max()):.3f}",
        )
        skin = srgb[SKIN].mean(axis=(0, 1))
        check("grade: skin stays red over green over blue", bool(skin[0] > skin[1] > skin[2]), f"{skin}")
        black = float(luminance(srgb[BLACK]).mean())
        check("grade: the black patch stays black", black < 0.2, f"{black:.3f}")

        tif, png = EDITED / f"{NAME}.tif", EDITED / f"{NAME}.png"
        save_tiff16(srgb, tif)
        save_png(srgb, png)
        with tifffile.TiffFile(tif) as f:
            data = f.pages[0].asarray()
        check(
            "export: the master is a 16-bit TIFF that holds the graded values",
            data.dtype == np.uint16 and data.shape == srgb.shape and float(np.abs(data / 65535 - srgb).max()) < 1e-4,
            f"{data.dtype} {data.shape}",
        )
        with Image.open(png) as im:
            check("export: the PNG has the image's size", im.size == (W, H), f"{im.size}")
    finally:
        photos.PHOTOS.pop(NAME, None)
        for leftover in WORK.glob(f"{NAME}*"):
            leftover.unlink()
        for leftover in EDITED.glob(f"{NAME}*"):
            leftover.unlink()


def check_adjust() -> None:
    img = synthetic()
    check("adjust: no settings is the identity", float(np.abs(adjust.adjust(img, adjust.parse({})) - img).max()) < 1e-5)
    plus = adjust.adjust(img, adjust.parse({"exposure": 1.0}))
    mid = img[RAMP, 60:100]
    check(
        "adjust: +1 EV doubles a linear value that does not clip",
        float(np.abs(plus[RAMP, 60:100] - 2 * mid).max()) < 2e-3,
        f"{float(np.abs(plus[RAMP, 60:100] - 2 * mid).max()):.3g}",
    )
    gray = adjust.adjust(img, adjust.parse({"saturation": -100}))[SKIN]
    check(
        "adjust: saturation -100 takes the color out of skin",
        float(np.ptp(gray, axis=-1).max()) < 5e-3,
        f"{float(np.ptp(gray, axis=-1).max()):.3g}",
    )
    out = adjust.adjust(
        img, adjust.parse({"contrast": 60, "highlights": -40, "shadows": 40, "whites": 20, "blacks": -20})
    )
    check(
        "adjust: tone controls stay in 0..1 and finite",
        bool(np.isfinite(out).all() and out.min() >= 0 and out.max() <= 1),
    )
    try:
        adjust.parse({"exposure": 3})
    except ValueError:
        check("adjust.parse: an exposure out of range is refused", True)
    else:
        check("adjust.parse: an exposure out of range is refused", False, "no error")


def main() -> int:
    check_develop()
    check_conversions()
    check_grade()
    check_adjust()
    if failed:
        print(f"{len(failed)} failed: {', '.join(failed)}")
        return 1
    print("all good")
    return 0


if __name__ == "__main__":
    sys.exit(main())
