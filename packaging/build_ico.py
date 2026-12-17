"""Build packaging/licer_app.ico from the octopus logo (logo.jpeg).

logo.jpeg is a wide banner, so the icon is a centre-square crop scaled to
each size. ICO format written directly (PNG payloads), same approach as
Bagini-X's desktop/scripts/build_ico.py - Pillow's ICO plugin with
append_images proved unreliable there.

Run:  python packaging/build_ico.py   (needs Pillow)
"""
import io
import struct
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "logo.jpeg"
OUT = Path(__file__).resolve().parent / "licer_app.ico"

img = Image.open(SRC).convert("RGB")
w, h = img.size
side = min(w, h)
# Nudge the crop up slightly: in the banner the octopus head sits above
# centre, the +720 text below. Shift up a touch to keep both in frame.
top = max(0, min(h - side, (h - side) // 2 - side // 12))
left = (w - side) // 2
square = img.crop((left, top, left + side, top + side))


def save_named(size: int) -> Image.Image:
    canvas = Image.new("RGB", (size, size), (9, 11, 18))
    small = square.resize((size, size), Image.LANCZOS)
    canvas.paste(small, (0, 0))
    return canvas.convert("RGBA")


sizes = [16, 24, 32, 48, 64, 128, 256]
entries, payload = [], bytearray()
offset = 6 + 16 * len(sizes)
for size in sizes:
    buf = io.BytesIO()
    save_named(size).save(buf, format="PNG")
    data = buf.getvalue()
    entries.append(struct.pack(
        "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset))
    payload.extend(data)
    offset += len(data)

header = struct.pack("<HHH", 0, 1, len(sizes))
OUT.write_bytes(header + b"".join(entries) + bytes(payload))
print(f"{OUT}: {offset} bytes, {len(sizes)} sizes")
