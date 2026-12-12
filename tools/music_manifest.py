"""Scan web/public/music and write tracks.json.

    python tools/music_manifest.py

The player reads the folder rather than a list compiled into the app, so
dropping a file in and re-running this is the whole workflow for changing the
playlist. Nothing here is hard-coded to any particular track.

TITLES
A file named "Artist - Title.mp3" gives both, cleanly. Downloaded files rarely
look like that, though, so the messy shapes are handled too:

    Glass_Animals_-_Youth__Lyric_Video_(256k).mp3   -> Glass Animals / Youth
    Empire_Of_The_Sun-_High_And_Low__FIFA_17_Official_Soundtrack_(256k).mp3
                                                    -> Empire of the Sun / High and Low
    Gold(256k).mp3                                  -> Gold, no artist known

The "_-_" and "__" forms come from the filename sanitiser that download sites
use, and the bracketed tail is a bitrate or a video label. Both are stripped.

IF A NAME IS STILL WRONG
Put "Artist - Title.ext" in OVERRIDES below, or add an "artist - title" line to
web/public/music/overrides.txt. Both exist because a filename is the only
metadata these files have - they carry no ID3 tags at all - so a title the parser
guesses wrong has nowhere else to come from.
"""
import json
import os
import re
import sys
import wave

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUSIC_DIR = os.path.join(BASE, "web", "public", "music")
OUT = os.path.join(MUSIC_DIR, "tracks.json")

AUDIO = {".mp3", ".m4a", ".aac", ".ogg", "oga", "opus", "wav", "flac", "weba"}

# filename -> (artist, title), for anything the parser cannot read.
OVERRIDES = {
    "Gold(256k).mp3": ("Oberhofer", "Gold"),
}

# Bare noise words, removed token by token. "Official" is NOT here on purpose:
# it is a real word in titles like "The Official Story", and it only means
# "official video" in combination, which TAIL handles as a phrase. Putting it
# in this set removed it from "FIFA 17 Official Soundtrack" and left the title
# as "High And Low Official".
DROP_WORDS = {
    "lyrics", "audio", "hd", "hq", "remastered", "explicit",
    "soundtrack", "lyric", "video", "web-dl", "webdl",
}

# (bitrate, resolution, source) labels. Matched as PHRASES, because the words
# only mean anything together: "Official" alone is a title word, "Official
# Soundtrack" is not.
TAIL = re.compile(
    r"\b(\d{2,3}k|\d{3,4}p|\d{3,4}x\d{3,4}|fifa\s*\d{1,2}|"
    r"official\s*(music\s*)?(video|audio|soundtrack)|lyric\s*video|"
    r"lyrics?|with\s*lyrics|explicit|web\s*dl)\b",
    re.I,
)


def slug(text):
    keep = [c.lower() if c.isalnum() else "-" for c in text]
    out = "".join(keep)
    return re.sub(r"-+", "-", out).strip("-")


# A sanitiser's field break. A single underscore is a WORD SPACE; these
# multi-character forms are where one field ends and the next begins.
FIELD_BREAK = "\x00"


def slug(text):
    keep = [c.lower() if c.isalnum() else "-" for c in text]
    return re.sub(r"-+", "-", "".join(keep)).strip("-")


def fields(name):
    """A sanitised filename split into its separate fields.

    The trap is that a single underscore is a WORD SPACE while "__" and "-_" are
    FIELD BREAKS. Treating every underscore alike gave "Glass_Animals_-_Youth"
    the artist "Glass" and the title "Animals - Youth" - wrong, and wrong in a
    way that looks like a plausible guess. Order matters: the multi-character
    breaks have to be consumed before the single one, or they are destroyed.
    """
    text = re.sub(r"(?:_+-|-\s*_+|__+|--+)", FIELD_BREAK, name)
    text = re.sub(r"\.+", FIELD_BREAK, text)
    text = text.replace("_", " ")
    return [p.strip() for p in text.split(FIELD_BREAK) if p.strip()]


def clean(text):
    """Remove bitrate, resolution and source noise from one field.

    Returns "" when the field was nothing but noise, which is how a trailing
    "FIFA 17 Official Soundtrack" is discarded rather than ending up in the
    title.
    """
    text = TAIL.sub(" ", text)
    # Bracketed tails: "(256k)", "(Official Audio)", "[1080p]".
    text = re.sub(r"[\(\[\{][^\)\]\}]*[\)\]\}]", " ", text)
    words = [p.strip() for p in text.split() if p.strip()]
    kept = [p for p in words if p.lower() not in DROP_WORDS]
    return re.sub(r"\s+", " ", " ".join(kept)).strip(" -_,.&'")


def split_artist_title(stem):
    """(artist, title) from a filename with no extension.

    A field that was pure noise collapses to nothing and is dropped, so the
    artist is the first field that survives cleaning and the title is what
    follows it.
    """
    cleaned = [c for c in (clean(p) for p in fields(stem)) if c]

    if len(cleaned) >= 2:
        return cleaned[0], " ".join(cleaned[1:])

    only = cleaned[0] if cleaned else clean(stem.replace("_", " "))
    if not only:
        return "", stem

    m = re.match(r"^(.+?)\s+-\s+(.+)$", only)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    m = re.match(r"^(.+?)\s+by\s+(.+)$", only, re.I)
    if m:
        return m.group(2).strip(), m.group(1).strip()
    return "", only


def wav_seconds(path):
    try:
        with wave.open(path, "rb") as w:
            return round(w.getnframes() / float(w.getframerate()), 1)
    except Exception:
        return None


def main():
    if not os.path.isdir(MUSIC_DIR):
        print(f"No music folder at {MUSIC_DIR}")
        return 1

    # Per-folder overrides, so a filename can be corrected without editing code.
    sidecar = os.path.join(MUSIC_DIR, "overrides.txt")
    if os.path.isfile(sidecar):
        with open(sidecar, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    fn, val = line.split("=", 1)
                    artist, _, title = val.partition("|")
                    OVERRIDES[fn.strip()] = (artist.strip(), title.strip())
                elif " - " in line:
                    fn, _, title = line.partition(" - ")
                    OVERRIDES[fn.strip()] = ("", title.strip())
        print(f"read overrides from {os.path.basename(sidecar)}")

    names = sorted(
        n for n in os.listdir(MUSIC_DIR)
        if os.path.splitext(n)[1].lower() in AUDIO
        and not n.startswith(".")
    )

    tracks = []
    for name in names:
        stem, ext = os.path.splitext(name)
        size = os.path.getsize(os.path.join(MUSIC_DIR, name))
        entry = {
            "file": name,
            # URL-encoded: these filenames contain spaces and apostrophes.
            "src": "/music/" + name.replace(" ", "%20").replace("'", "%27"),
            "bytes": size,
        }
        if name in OVERRIDES:
            artist, title = OVERRIDES[name]
            entry["artist"], entry["title"] = artist, title
        else:
            entry["artist"], entry["title"] = split_artist_title(stem)
        entry["id"] = slug(f"{entry['artist']} {entry['title']}") or slug(stem)
        if ext.lower() == ".wav":
            entry["seconds"] = wav_seconds(os.path.join(MUSIC_DIR, name))
        tracks.append(entry)

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"tracks": tracks}, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"{len(tracks)} track(s) -> {os.path.relpath(OUT, BASE)}")
    for t in tracks:
        who = f"{t['artist']} - " if t["artist"] else ""
        mb = t["bytes"] / 1024 / 1024
        print(f"  {who}{t['title']}   ({t['file']}, {mb:.1f} MB)")
    if not tracks:
        print("  no audio files found - drop some into web/public/music")
    return 0


if __name__ == "__main__":
    sys.exit(main())
