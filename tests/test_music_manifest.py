"""Exercises tools/music_manifest.py - the filename parser.

    python tests/test_music_manifest.py

The manifest scanner reads whatever files are in web/public/music, so the ONLY
thing it knows about a track is its filename. These files carry no ID3 tags at
all, which makes the parser the entire metadata layer, and a parser that guesses
plausibly but wrongly is worse than one that admits ignorance - "Glass" as the
artist of "Glass Animals" looks like a real answer.

Nothing here touches the real music folder; the parser is pure.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import music_manifest as M

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


print("\n== a download filename gives artist and title ==")
# The shapes that actually turn up: a sanitiser has replaced spaces with "_"
# and used "_-_" or "-_" to join artist to title, then appended a bitrate or a
# video label. Every one of these is a real name from the music folder or from
# the same source.
CASES = [
    ("Glass_Animals_-_Youth__Lyric_Video_(256k)", "Glass Animals", "Youth"),
    ("Empire_Of_The_Sun-_High_And_Low__FIFA_17_Official_Soundtrack_(256k)",
     "Empire Of The Sun", "High And Low"),
    ("Skott_-_Porcelain(256k)", "Skott", "Porcelain"),
    ("Imagine_Dragons_-_On_Top_Of_The_World__Official_Music_Video_(256k)",
     "Imagine Dragons", "On Top Of The World"),
    ("alt_J_-_Tessellate(256k)", "alt J", "Tessellate"),
    ("Lowell_-_Palm_Trees__FIFA_15_Soundtrack__(256k)", "Lowell", "Palm Trees"),
]
for stem, want_artist, want_title in CASES:
    got = M.split_artist_title(stem)
    check(f"{stem[:44]}", got == (want_artist, want_title),
          f"got {got!r}, wanted {(want_artist, want_title)!r}")

print("\n== a clean name is not mangled ==")
for stem, want in (("Oberhofer - Gold", ("Oberhofer", "Gold")),
                   ("Glass Animals - Youth", ("Glass Animals", "Youth")),
                   ("Artist - Title (Official Audio)", ("Artist", "Title"))):
    got = M.split_artist_title(stem)
    check(f"{stem}", got == want, f"got {got!r}, wanted {want!r}")

print("\n== a name with no artist says so, rather than inventing one ==")
# "Gold(256k).mp3" carries no artist. Splitting it anywhere would be a guess,
# and a wrong artist is shown next to the track for as long as it plays.
got = M.split_artist_title("Gold")
check("a bare title yields no artist", got == ("", "Gold"), got)
check("a bare title is still usable as the track name", bool(got[1]), got)
got = M.split_artist_title("random_download_7x2")
check("an unreadable name still yields a title", got[0] == "" and bool(got[1]), got)

print("\n== 'by' is read the other way round ==")
check("'X by Y' makes Y the artist",
      M.split_artist_title("Porcelain by Skott") == ("Skott", "Porcelain"),
      M.split_artist_title("Porcelain by Skott"))

print("\n== noise is stripped, and real words are not ==")
# "Official" was in the drop list to remove it from "FIFA 17 Official
# Soundtrack", which left the title as "High And Low Official". It is a real
# word in other titles, so it is matched only as part of a phrase.
check("a title keeps the word 'Official'",
      M.split_artist_title("alt J - The Official Story")
      == ("alt J", "The Official Story"),
      M.split_artist_title("alt J - The Official Story"))
check("'Official Soundtrack' is removed as a phrase",
      M.split_artist_title("Artist - Title (Official Soundtrack)")
      == ("Artist", "Title"),
      M.split_artist_title("Artist - Title (Official Soundtrack)"))
for word, stem in (("a bitrate", "Artist - Title (256k)"),
                   ("a resolution", "Artist - Title [1080p]"),
                   ("'Lyric Video'", "Artist - Title Lyric Video"),
                   ("a game tag", "Artist - Title FIFA 17")):
    got = M.split_artist_title(stem)
    check(f"{word} is stripped from a title", got == ("Artist", "Title"), got)

print("\n== a field that is only noise disappears entirely ==")
# A trailing "FIFA 17 Official Soundtrack" must not leave an empty or noisy
# title behind.
got = M.split_artist_title("Glass_Animals_-_Lyric_Video__(256k)")
check("a name that is nothing but noise keeps no artist", got[0] == "", got)

print("\n== ids are stable and unique ==")
ids = [M.slug("%s %s" % M.split_artist_title(s)) for s, _, _ in CASES]
check("every track gets an id", all(ids), ids)
check("no two tracks share an id", len(set(ids)) == len(ids), ids)
check("an id is lowercase and hyphenated",
      all(i == i.lower() and " " not in i and "_" not in i for i in ids), ids)

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print("ALL PASS")
