# Music

Drop audio files in this folder and the app will play them.

    python tools/music_manifest.py

Then open the app. The player is in the sidebar, under the AI counter.

## What to put here

Any format a browser plays: `.mp3`, `.m4a`, `.ogg`, `.opus`, `.wav`, `.flac`.

Name files `Artist - Title.ext` and the sidebar shows "Title — Artist". That is
the whole convention. A file named only `Gold.mp3` shows as "Gold" with the
artist left blank, rather than a guess.

If a downloaded filename comes out wrong, either:

- rename it to `Artist - Title.ext`, or
- add a line to `overrides.txt` in this folder:

  ```
  # filename                          -> artist | title
  Song_Name(256k).mp3                 -> Skott | Porcelain
  ```

## Two things worth knowing

**Nothing here is committed.** The tracks are commercial recordings, so they are
in `.gitignore` along with the club crests and league logos. A copy of this
folder shared with someone else will have an empty music folder, which is the
intended behaviour.

**Playback may start muted.** Browsers refuse to start sound on a page nobody
has clicked. Coming through the passkey screen counts as a click, so music
starts with sound. Coming back to an already-valid session does not, so it
starts muted with a play button in the sidebar. That is a browser rule and
nothing in the app can override it.
