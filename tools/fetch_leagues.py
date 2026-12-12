"""
Download competition logos into leagues/.

    python tools/fetch_leagues.py           fetch any that are missing
    python tools/fetch_leagues.py --list    no internet: show the mapping
    python tools/fetch_leagues.py --verify  re-check what is on disk

SOURCE: Wikipedia / Wikimedia, not TheSportsDB
--------------------------------------------
TheSportsDB was the first choice because it is already used for the club crests,
but it turns out its free tier has no competition logos at all: all_leagues.php
returns 10 leagues with an empty strLogo, and search_all_leagues.php returns
nothing even for England. So the logos come from Wikipedia instead, via two
API calls per competition:

  1. list the images used on the competition's article and pick the one whose
     name looks like a logo;
  2. ask for that file at 512px, which makes Wikimedia render an SVG logo to a
     PNG for us - so no SVG library is needed here or in the app.

Why not just the article's lead image? Because most league logos are non-free
and pageimages deliberately excludes those, so the Premier League, Serie A and
Bundesliga all came back empty that way. Listing the page's images finds them.

These are NOT round badges
-------------------------
Club crests are circular and get masked to a circle. Competition logos are not:
the Premier League's is a wide wordmark, the Bundesliga's is a circle, Serie A's
is a shield. So nothing here is masked or forced square. Each logo is trimmed to
its own bounding box and its intrinsic width/height go into
leagues/manifest.json, which is what lets the interface size them by height
without distorting a wordmark or stretching a shield.

Any competition whose logo cannot be found keeps the app's own in-house roundel,
so a miss is a small cosmetic gap rather than a broken icon.

Competition marks are the property of the leagues and UEFA. Keep them for
personal / internal use.
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    from PIL import Image
except ImportError:
    raise SystemExit("This tool needs Pillow:  pip install -r requirements-dev.txt")

from licer.config import BASE_DIR, LEAGUES      # noqa: E402

LEAGUES_DIR = os.path.join(BASE_DIR, "leagues")
MANIFEST = os.path.join(LEAGUES_DIR, "manifest.json")
API = "https://en.wikipedia.org/w/api.php"
WIDTH = 512
MIN_BYTES = 1200
MIN_SIDE = 30
UA = {"User-Agent": "LiCeR-720/2.0 (personal football analysis tool; local use)"}

# Our division code -> Wikipedia article to try, best first.
ARTICLES = {
    "E0":  ["Premier League", "2025%E2%80%9326 Premier League"],
    "SP1": ["La Liga", "2025%E2%80%9326 La Liga"],
    "I1":  ["Serie A", "2025%E2%80%9326 Serie A"],
    "D1":  ["Bundesliga", "2025%E2%80%9326 Bundesliga"],
    "F1":  ["Ligue 1", "2025%E2%80%9326 Ligue 1"],
    "SC0": ["Scottish Premiership", "Scottish Professional Football League"],
    "T1":  ["Süper Lig", "2025%E2%80%9326 Süper Lig"],
    "B1":  ["Belgian Pro League", "2025%E2%80%9326 Belgian Pro League"],
    "P1":  ["Primeira Liga", "2025%E2%80%9326 Primeira Liga"],
    "N1":  ["Eredivisie", "2025%E2%80%9326 Eredivisie"],
    "DNK": ["Danish Superliga", "Superliga"],
    "SWZ": ["Swiss Super League", "2025%E2%80%9326 Swiss Super League"],
    "G1":  ["Super League Greece", "Greek Super League"],
    "CL":  ["UEFA Champions League", "2025%E2%80%9326 UEFA Champions League"],
}

# Logos pinned by hand, overriding the automatic picker above.
#
# This exists because of a failure the size/format/uniqueness checks cannot
# see: "Belgian Pro League logo (2020, horizontal).svg" is a 1000x148 canvas
# whose wordmark runs off BOTH edges, so the render arrives complete-looking,
# the right size, and with the final "e" of "League" sliced in half. Nothing
# automated detects that - only looking at it does. The same mark exists whole
# on Commons as "Pro League (logo horizontal, 2020).svg" (512x144), so pin it.
#
# Add an entry here whenever a fetched logo turns out to be clipped, truncated,
# or simply the wrong season - no need to touch the lookup code.
PINNED = {
    "B1": "File:Pro League (logo horizontal, 2020).svg",
}

# Never a competition logo.
BAD_IMAGE = re.compile(
    r"commons-logo|commons-logo|wiki(pedia|media)|edit-?icon|"
    r"flag|map|location|stad(ium|ium)|arena|logo-?2|"
    r"\b(award|ball|player|shirt|kit|jersey|mascot|trophy|uefa-?family)\b",
    re.I)
GOOD_IMAGE = re.compile(r"logo|crest|emblem|badge|brand", re.I)

# The in-house roundel shown when a logo cannot be found, so nothing is blank.
FALLBACK_LETTERS = {"E0": "EPL", "SP1": "LL", "I1": "SA", "D1": "BL", "F1": "L1",
                    "SC0": "SPL", "T1": "TSL", "B1": "BPL", "P1": "PL", "N1": "ED",
                    "DNK": "DSL", "SWZ": "SSL", "G1": "GSL",
                    "CL": "UCL"}


def get_json(url, tries=4):
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                if attempt == tries - 1:
                    raise
                wait = int(exc.headers.get("Retry-After") or 0) or (5 * (attempt + 1))
                print(f"    rate limited, waiting {wait}s ...")
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def fetch_bytes(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _pick(names):
    """Best logo-looking file from a list of image titles, or None."""
    good = [n for n in names if GOOD_IMAGE.search(n) and not BAD_IMAGE.search(n)]
    if not good:
        return None
    # Prefer something explicitly called a logo, then the shortest name (the
    # plain mark, not a stack of sponsor variants).
    good.sort(key=lambda n: (0 if re.search(r"\blogo\b", n, re.I) else 1, len(n)))
    return good[0]


def find_logo_file(div):
    """The best logo image for a competition.

    Two sources are tried because each finds things the other misses. Listing
    the article's images gets the Premier League, Serie A, Bundesliga and Belgian
    Pro League logos - those are non-free and pageimages deliberately excludes
    them. The Champions League article, though, is mostly a wall of national
    flags and does not list its own logo that way, while pageimages does return
    it. Using only one of the two gets 10 of 11.

    A hand-pinned file in PINNED short-circuits all of that.
    """
    if div in PINNED:
        return PINNED[div], "(pinned)"

    for article in ARTICLES.get(div, []):
        # 1. every image the article uses
        url = (f"{API}?action=query&format=json&prop=images&imlimit=100&redirects=1"
               f"&titles={urllib.parse.quote(article)}")
        try:
            data = get_json(url)
            page = list((data.get("query") or {}).get("pages", {}).values())
            if page:
                names = [i.get("title", "") for i in (page[0].get("images") or [])]
                hit = _pick(names)
                if hit:
                    return hit, article
        except Exception:
            pass

        # 2. the article's own lead image.
        #    No GOOD_IMAGE test here: the Champions League's logo is filed as
        #    "UEFA Champions League.svg", with no "logo" anywhere in the name, so
        #    demanding one rejects the most-wanted logo on the site. For a
        #    competition article the lead image is the mark, so only the
        #    bad-name list is applied.
        url = (f"{API}?action=query&format=json&prop=pageimages&piprop=original"
               f"&redirects=1&titles={urllib.parse.quote(article)}")
        try:
            data = get_json(url)
            page = list((data.get("query") or {}).get("pages", {}).values())
            if page and page[0].get("original"):
                src = page[0]["original"]["source"].split("?")[0]
                title = "File:" + urllib.parse.unquote(src.rsplit("/", 1)[-1]).replace("_", " ")
                if not BAD_IMAGE.search(title):
                    return title, article
        except Exception:
            pass
    return None, None


def resolve_png(file_title):
    """A 512px PNG URL for the file. Wikimedia renders SVG to PNG for us, so
    neither this tool nor the app needs an SVG library."""
    url = (f"{API}?action=query&format=json&prop=imageinfo&iiprop=url|mime|size"
           f"&iiurlwidth={WIDTH}&titles={urllib.parse.quote(file_title)}")
    data = get_json(url)
    page = list((data.get("query") or {}).get("pages", {}).values())
    if not page or "imageinfo" not in page[0]:
        return None
    ii = page[0]["imageinfo"][0]
    return ii.get("thumburl") or (ii.get("url") if "svg" not in (ii.get("mime") or "") else None)


# ---------------------------------------------------------------------------
# Will this logo be legible on the app's dark background?
# ---------------------------------------------------------------------------
# Most of these marks are a single dark colour on a transparent background: the
# Champions League's navy, the Premier League's purple, Süper Lig's near-black.
# Drawn straight onto the app's dark panels they do not just look flat, they
# disappear - measured against the dropdown colour, Süper Lig came out at a
# contrast ratio of 1.02:1 and the Champions League at 1.13:1, where 1.0 means
# invisible. The Premier League, Eredivisie and Ligue 1 were also under 1.6.
#
# So the ink is measured here and the answer is recorded in the manifest as
# "dark". LeagueLogo.tsx puts a light plate behind a logo flagged that way, so
# the mark reads the same in both light and dark mode. The five logos that are
# already light enough (Serie A, La Liga, Bundesliga, Primeira Liga, Scottish)
# get no plate and stay clean.
#
# The measurement is the mean colour of the pixels that are actually opaque,
# compared with the darkest surface the logo is drawn on, using the WCAG
# relative-luminance formula. Mean rather than worst case on purpose: a logo
# with one dark outline and a white wordmark is fine, and only a logo that is
# dark all over needs the plate.
DARK_SURFACE = (31, 29, 26)      # the dropdown / tab background, roughly
DARK_CONTRAST_LIMIT = 2.0       # below this the mark is not readable


def _channel(v):
    v /= 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb):
    r, g, b = (_channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a, b):
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def measure(img):
    """(is_dark, contrast, mean_rgb) for a logo's opaque pixels."""
    img = img.convert("RGBA")
    px = img.load()
    w, h = img.size
    step = max(1, min(w, h) // 60)      # sample, no need to touch every pixel
    tot = [0, 0, 0]
    n = 0
    for y in range(0, h, step):
        for x in range(0, w, step):
            r, g, b, a = px[x, y]
            if a > 128:
                tot[0] += r
                tot[1] += g
                tot[2] += b
                n += 1
    if not n:
        return False, 21.0, (255, 255, 255)
    mean = (tot[0] // n, tot[1] // n, tot[2] // n)
    c = contrast_ratio(mean, DARK_SURFACE)
    return c < DARK_CONTRAST_LIMIT, c, mean


def trim(img):
    img = img.convert("RGBA")
    w, h = img.size
    box = img.split()[-1].getbbox()
    if box is None:        return None                                  # fully transparent
    if box != (0, 0, w, h):
        pad = 2
        return img.crop((max(0, box[0] - pad), max(0, box[1] - pad),
                         min(w, box[2] + pad), min(h, box[3] + pad)))
    grey = img.convert("RGB").convert("L")
    box = grey.point(lambda v: 0 if v > 245 else 255).getbbox()
    if not box or box == (0, 0, w, h):
        return img
    pad = 2
    return img.crop((max(0, box[0] - pad), max(0, box[1] - pad),
                     min(w, box[2] + pad), min(h, box[3] + pad)))


def main():
    ap = argparse.ArgumentParser(description="Fetch competition logos from Wikipedia")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--refresh", action="store_true",
                    help="recompute the measured fields (dark / contrast) for the "
                         "logos already on disk, without downloading anything")
    ap.add_argument("--delay", type=float, default=1.0)
    args = ap.parse_args()

    print(f"{len(ARTICLES)} competitions mapped from licer/config.py's LEAGUES.\n")

    if args.list:
        for div, arts in ARTICLES.items():
            print(f"  {div:4} {LEAGUES.get(div, div):28} -> {arts[0]!r}")
        return 0

    os.makedirs(LEAGUES_DIR, exist_ok=True)
    manifest = {}
    if os.path.exists(MANIFEST):
        try:
            manifest = json.load(open(MANIFEST, encoding="utf-8"))
        except (OSError, ValueError):
            manifest = {}

    if args.refresh:
        n = 0
        for div in sorted(manifest):
            p = os.path.join(LEAGUES_DIR, f"{div}.png")
            if not (manifest.get(div) or {}).get("file") or not os.path.exists(p):
                continue
            im = Image.open(p)
            im.load()
            dark, contrast, mean = measure(im)
            manifest[div]["dark"] = dark
            manifest[div]["contrast"] = round(contrast, 2)
            cw, ch = im.size
            manifest[div]["w"], manifest[div]["h"] = cw, ch
            print(f"  {div:4} {LEAGUES.get(div, div):28} {cw:>3}x{ch:<3} "
                  f"mean rgb{str(mean):16} contrast {contrast:4.2f}  "
                  f"{'needs a plate' if dark else 'reads on dark'}")
            n += 1
        with open(MANIFEST, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=1, sort_keys=True, ensure_ascii=False)
        plated = sum(1 for d in manifest if (manifest[d] or {}).get("dark"))
        print(f"\n{n} logo(s) measured; {plated} need a light plate to be legible "
              f"on the app's dark background.")
        return 0

    if args.verify:
        bad = 0
        present = 0
        for div in ARTICLES:
            e = manifest.get(div) or {}
            p = os.path.join(LEAGUES_DIR, f"{div}.png")
            if not e.get("file") or not os.path.exists(p):
                print(f"  missing  {div:4} {LEAGUES.get(div, div)}")
                continue
            present += 1
            try:
                im = Image.open(p)
                im.load()
            except Exception as exc:
                print(f"  CORRUPT  {div}: {exc}")
                bad += 1
                continue
            if im.size != (e.get("w"), e.get("h")):
                print(f"  MISMATCH {div}: manifest {e.get('w')}x{e.get('h')} vs {im.size}")
                bad += 1
        # Count what is actually on disk, not len(manifest) - the manifest has an
        # entry for every division even when the fetch failed, so using its
        # length would report 11/11 with only 10 logos present.
        print(f"\n{present}/{len(ARTICLES)} competition logos on disk, {bad} problem(s).")
        return 0

    hashes = set()
    for div in ARTICLES:
        p = os.path.join(LEAGUES_DIR, f"{div}.png")
        if os.path.exists(p):
            hashes.add(hashlib.sha256(open(p, "rb").read()).hexdigest())

    ok = bad = 0
    for div in ARTICLES:
        dest = os.path.join(LEAGUES_DIR, f"{div}.png")
        if os.path.exists(dest) and manifest.get(div, {}).get("file"):
            print(f"  keep    {div:4} {LEAGUES.get(div, div)}")
            ok += 1
            continue
        name = LEAGUES.get(div, div)
        try:
            title, article = find_logo_file(div)
            if not title:
                print(f"  MISS    {div:4} {name:28} (no logo image on the article)")
                bad += 1
                manifest.setdefault(div, {})
                manifest[div].pop("file", None)
                time.sleep(args.delay)
                continue
            png = resolve_png(title)
            if not png:
                print(f"  NOSVG   {div:4} {name:28} ({title})")
                bad += 1
                time.sleep(args.delay)
                continue
            raw = fetch_bytes(png)
            if len(raw) < MIN_BYTES:
                raise ValueError(f"only {len(raw)} bytes")
            img = Image.open(io.BytesIO(raw))
            img.load()
            if max(img.size) < MIN_SIDE:
                raise ValueError(f"only {img.size[0]}x{img.size[1]}px")
            if hashlib.sha256(raw).hexdigest() in hashes:
                raise ValueError("identical to another competition's logo")
            cropped = trim(img)
            if cropped is None:
                raise ValueError("blank image")
            cropped.thumbnail((WIDTH, WIDTH), Image.LANCZOS)
            cropped.save(dest, "PNG")
            hashes.add(hashlib.sha256(raw).hexdigest())
            cw, ch = cropped.size
            dark, contrast, mean = measure(cropped)
            manifest[div] = {
                "file": f"{div}.png",
                "name": name,
                "source": article,
                "title": title,
                "w": cw, "h": ch,
                "shape": "wide" if cw > ch * 1.4 else ("tall" if ch > cw * 1.4 else "square"),
                "letters": FALLBACK_LETTERS.get(div, div),
                "dark": dark,
                "contrast": round(contrast, 2),
            }
            print(f"  ok      {div:4} {name:28} <- {title[:40]:42} {cw}x{ch} "
                  f"{manifest[div]['shape']:6}"
                  f"{'PLATE' if dark else '     '} contrast {contrast:4.2f}")
            ok += 1
        except Exception as exc:
            print(f"  FAIL    {div:4} {name:28} ({exc})")
            bad += 1
            manifest.setdefault(div, {})
            manifest[div].pop("file", None)
        time.sleep(args.delay)

    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=True, ensure_ascii=False)
    print(f"\n{ok}/{len(ARTICLES)} competition logos on disk. Manifest: "
          f"{os.path.relpath(MANIFEST, BASE_DIR)}")
    if bad:
        print(f"{bad} competition(s) have no logo; the app shows its own roundel for those.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
