"""Build web/public/logo.png from the app's logo.

    python tools/make_web_logo.py

The web app serves its logo from public/ as a plain file, and browsers render a
transparent PNG far better than a black-background JPEG, so this:

  * applies the LOGO_CROP rectangle, so the badge shows only the octopus and
    not the wordmark along the bottom of the artwork,
  * masks it into a circle with the gold rim,
  * writes a real alpha channel.

Uses Pillow, which is a tools-only dependency (requirements-dev.txt) - the app
itself needs no imaging library. Re-run this after changing logo.jpeg or the
LOGO_CROP value in licer/config.py.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    from PIL import Image, ImageDraw
except ImportError:
    raise SystemExit("This tool needs Pillow:  pip install -r requirements-dev.txt")

from licer.config import (APP_NAME, GOLD, LOGO_CROP, LOGO_DIR,  # noqa: E402
                          LOGO_FALLBACK_DIR, LOGO_NAMES)

OUT_SIZE = 512
RASTER = (".png", ".jpg", ".jpeg", ".webp")


def find_source():
    for d in (LOGO_DIR, LOGO_FALLBACK_DIR):
        for name in LOGO_NAMES:
            p = os.path.join(d, name)
            if os.path.exists(p):
                return p
    return None


def square(img, size):
    """Centre-crop to a square, then fit it into size x size."""
    w, h = img.size
    side = min(w, h)
    img = img.crop(((w - side) // 2, (h - side) // 2,
                    (w - side) // 2 + side, (h - side) // 2 + side))
    return img.resize((size, size), Image.LANCZOS)


def main():
    src = find_source()
    if not src:
        raise SystemExit("No logo.* found in the app folder or assets/.")
    if src.lower().endswith(".svg"):
        raise SystemExit(
            "That is an SVG. This tool reads raster artwork only - export it to PNG "
            "first, or replace logo.* with a raster file."
        )

    img = Image.open(src).convert("RGB")

    # Crop first, so the crop is expressed in the source image's own coordinates
    # and does not depend on how large the file happens to be.
    x0, y0, x1, y1 = LOGO_CROP
    if (x0, y0, x1, y1) != (0, 0, 1, 1):
        w, h = img.size
        img = img.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))

    rim = max(6, OUT_SIZE // 24)
    inner = OUT_SIZE - rim * 2

    art = square(img, inner)

    # A 4x supersampled mask, so the rim is smooth rather than jagged.
    mask = Image.new("L", (inner * 4, inner * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, inner * 4 - 1, inner * 4 - 1), fill=255)
    mask = mask.resize((inner, inner), Image.LANCZOS)

    out = Image.new("RGBA", (OUT_SIZE, OUT_SIZE), (0, 0, 0, 0))
    out.paste(art, (rim, rim), mask)

    d = ImageDraw.Draw(out)
    r, g, b = (int(GOLD[i:i + 2], 16) for i in (1, 3, 5))
    d.ellipse((rim / 2, rim / 2, OUT_SIZE - rim / 2, OUT_SIZE - rim / 2),
              outline=(r, g, b, 255), width=rim)

    dest = os.path.join(ROOT, "web", "public", "logo.png")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    out.save(dest, "PNG")
    print(f"{APP_NAME}: wrote {os.path.relpath(dest, ROOT)} "
          f"({OUT_SIZE}x{OUT_SIZE}, from {os.path.basename(src)})")


if __name__ == "__main__":
    main()
