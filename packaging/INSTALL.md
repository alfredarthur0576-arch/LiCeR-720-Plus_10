# LiCeR-720+ — Installed App Notes

- **Program:** `C:\Program Files\LiCeR-720+\LiCeR-720-Plus.exe` (PyInstaller frozen PySide6 build — no Python install needed).
- **Your data:** `C:\ProgramData\LiCeR-720+\` — `licer_data.db`, `licer_settings.json`, `licer_security.json` (passkey), `data\` (league CSVs), `crests\`, caches, and `licer_error.log`. The installer seeds `data\` and `crests\` from the bundled copies **only when a file is missing**; upgrades and reinstalls never overwrite your files, and uninstalling never deletes this folder.
- **Updating league data:** download fresh football-data.co.uk CSVs into `C:\ProgramData\LiCeR-720+\data\` (or Settings → "Open data folder"), then Settings → Reload data.
- **Crests:** drop PNGs into `C:\ProgramData\LiCeR-720+\crests\` named by the slug shown in `tools/check_crest_coverage.py` (lower-case letters/digits, e.g. `mancity.png`). Teams without one show a yellow initials badge — that's the fallback, not a bug.
- **API keys:** paste OpenRouter / API-Football keys in Settings (stored in `licer_settings.json`), or set the `OPENROUTER_API_KEY` / `LICER_API_FOOTBALL_KEY` environment variables.
- **Troubleshooting:** if the app ever looks frozen or blank, check `C:\ProgramData\LiCeR-720+\licer_error.log` — it records the exact error with a timestamp.
- **Security note:** the passkey stops casual opening of the app. It does not encrypt the files on disk.
