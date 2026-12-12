"""
Build a contact sheet of the downloaded crests so they can be eyeballed.

    python tools/crest_sheet.py                          one sheet, every crest
    python tools/crest_sheet.py --div E0 --div SP1       only those divisions
    python tools/crest_sheet.py --cell 160 --cols 8      bigger, easier to read
    python tools/crest_sheet.py --names-only             list, draw nothing

WHY THIS EXISTS
---------------
The automated checks in fetch_crests.py can prove a file is a real image, the
right size, and not shared with another club. They cannot prove it is Arsenal's
badge and not quietly Brighton or Arsenal Women. That mistake really happened
here - seven crests were wrong-but-plausible and every automated check passed
them - so looking at the picture is not optional politeness, it is the only
check that works. Read the sheet and compare each badge to the name under it.

--div is worth using: one sheet per competition is a screen or two of reading
rather than a single scroll of tiny thumbnails.

No internet needed.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from PIL import Image, ImageDraw
except ImportError:
    raise SystemExit("This tool needs Pillow:  pip install -r requirements-dev.txt")

from licer.appstate import AppState   # noqa: E402
from licer.config import CRESTS_DIR    # noqa: E402
from licer.dataio import crest_slug    # noqa: E402

PAD = 6
LABEL = 22


def main():
    ap = argparse.ArgumentParser(
        description="Contact sheet of club crests, for checking them by eye",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="PNG to write (default crests/crest_sheet.png)")
    ap.add_argument("--cols", type=int, default=10, help="crests per row (default 10)")
    ap.add_argument("--cell", type=int, default=104, help="cell size in px (default 104)")
    ap.add_argument("--div", action="append", default=[],
                    help="only this division; repeat for more")
    ap.add_argument("--team", action="append", default=[],
                    help="only this club; repeat for more. Handy for checking "
                         "just what a fetch run added")
    ap.add_argument("--names-only", action="store_true",
                    help="list clubs with no crest and draw nothing")
    args = ap.parse_args()

    state = AppState()
    divs = args.div or list(state.leagues())
    unknown = [d for d in divs if d not in state.leagues()]
    if unknown:
        ap.error(f"unknown division(s): {', '.join(unknown)}. "
                 f"Choose from: {', '.join(state.leagues())}")

    # team -> the first division it appears in, so each is listed once
    seen = {}
    for div in divs:
        for t in state.teams(div):
            seen.setdefault(t, div)

    items = []
    for team in sorted(seen):
        if args.team and team not in args.team:
            continue
        p = os.path.join(CRESTS_DIR, crest_slug(team) + ".png")
        if os.path.exists(p):
            items.append((team, p, seen[team]))

    if args.team:
        unknown = [t for t in args.team if t not in seen]
        if unknown:
            print(f"Not a club in the data: {', '.join(unknown)}")
    missing = sorted({t for t in args.team or seen} - {t for t, _, _ in items})

    if args.names_only:
        print(f"{len(items)} club(s) have a crest, {len(missing)} do not.\n")
        if missing:
            for t in missing:
                print(f"   {(crest_slug(t) + '.png'):26} <- {t}  ({seen[t]})")
        return 0

    if not items:
        print("No crests on disk yet. Run  python tools/fetch_crests.py  first.")
        return 1

    out = args.out or os.path.join(CRESTS_DIR, "crest_sheet.png")
    cell = max(48, args.cell)
    cols = max(1, args.cols)
    rows = (len(items) + cols - 1) // cols
    W = cols * cell
    H = rows * (cell + LABEL)
    sheet = Image.new("RGB", (W, H), (18, 17, 15))
    draw = ImageDraw.Draw(sheet)

    for i, (team, path, div) in enumerate(items):
        x = (i % cols) * cell
        y = (i // cols) * (cell + LABEL)
        try:
            im = Image.open(path).convert("RGBA")
            im.thumbnail((cell - 2 * PAD, cell - 2 * PAD), Image.LANCZOS)
            # A dark cell so a white crest is still visible.
            draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(40, 38, 34))
            sheet.paste(im, (x + (cell - im.size[0]) // 2, y + (cell - im.size[1]) // 2), im)
        except Exception as exc:
            draw.text((x + 8, y + 8), f"ERR {exc}"[:18], fill=(255, 90, 90))
        name = team if len(team) <= 16 else team[:15] + "…"
        draw.text((x + 5, y + cell + 5), name, fill=(235, 230, 220))
        draw.text((x + 5, y + cell + 5 + 11), div, fill=(150, 145, 135))

    sheet.save(out)
    print(f"Wrote {out}")
    print(f"  {len(items)} crests, {len(divs)} division(s), {cols} per row, {W}x{H}px")
    if missing:
        print(f"  {len(missing)} club(s) have no crest file:")
        for t in missing:
            print(f"     {(crest_slug(t) + '.png'):26} <- {t}  ({seen[t]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
