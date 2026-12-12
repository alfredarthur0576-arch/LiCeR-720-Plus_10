LiCeR-720+  -  football analysis and record-keeping tool
=========================================================

RUN IT (VS Code)
1. File > Open Folder... and choose this LiCeR720 folder.
2. Open a terminal (Ctrl+`) and run:
       pip install -r requirements.txt
       python run.py --selftest      <- builds every screen once; should print SELFTEST OK
       python run.py                 <- starts the app
   (Use Python 3.10 - 3.12. On Windows you can also just double-click START_LICER.bat.)
3. First start asks you to create a passkey. Every start after that asks for it.
   The app also re-locks itself after the idle time set in Settings.

LEAGUES AND DATA
* All results / stats come from football-data.co.uk CSV files in the  data  folder.
  Drop any league CSV in (any file name) and press  Settings > Reload data.
* Loaded now: Premier League, La Liga, Serie A, Bundesliga, Ligue 1, Scottish Premiership, Turkish Super Lig,
  Belgian Pro League, Portuguese Primeira Liga, Dutch Eredivisie and the UEFA Champions League.
  Any other football-data.co.uk league appears once its CSV is added (extra codes go in licer/config.py).
* Upcoming fixtures: save football-data.co.uk's  fixtures.csv  into the data folder, then Reload.
  Without it you can still pick any two teams by hand.
* After each round of games, download the new season CSVs again, replace the old ones, Reload.
  Pending bets in History then settle with one click (Auto-settle).

SPORTYBET
There is no legal / stable SportyBet feed, so the app does not scrape it. Type the odds SportyBet shows
next to each market on the Predictions page; the app compares them with the model's fair odds.

CRESTS
* python tools/check_crest_coverage.py   -> no internet needed, shows which of the 180 teams across
  all 10 leagues already have a local crest and which are still missing.
* python tools/fetch_crests.py           -> needs internet, downloads what it can from TheSportsDB,
  covers all 10 leagues with a full name-alias table (e.g. "Man City" -> "Manchester City"), and writes
  crests/coverage_report.txt listing anything it could not match.
* Anything still listed as missing after that: save a PNG yourself into the crests folder using the exact
  file name shown (lower-case letters and digits only, e.g. crests/mancity.png).
* Crests show automatically wherever a team appears: league table, teams grid, fixtures, results,
  Predictions, Analysis (including recent matches and head-to-head), and History. A team with no picture
  shows a yellow initials badge instead - that is the fallback, not a bug.

MODEL CHECK  (please read)
The Model Check page replays the model on real past matches. Result on 3,735 matches: the model picks the
right result about as often as the bookmakers' favourite (51% vs 53%) but does NOT beat their prices, and
"value" selections lost money on average. This is a second-opinion and record-keeping tool, not a
money machine. Keep stakes small and avoid big accumulators.

SECURITY NOTE
The passkey stops casual opening of the app. It does not encrypt the files on disk.

FINGERPRINT / WINDOWS HELLO (OPTIONAL, EXPERIMENTAL)
If your PC already has Windows Hello set up (fingerprint, face, or Windows PIN) and you install
one extra package -  pip install winsdk  - a "Use fingerprint / Windows Hello instead" button
appears on the lock screen automatically. If it's not set up, or you're not on Windows, nothing
changes - the passkey box works exactly as before. This piece talks to a Windows system API that
could not be tested at all while building it, so it's the least proven part of the app - if the
button doesn't appear, or tapping it doesn't work right, that's expected as a first try; tell me
what licer_error.log says (if anything) and what message appears on screen.

Files: run.py (start) | licer/ (code) | data/ (CSVs) | assets/logo.svg | licer_data.db (created on first save)


TROUBLESHOOTING
* The app never uses your mobile data / internet, except the optional  tools/fetch_crests.py .
  Everything else (Dashboard, Predictions, Analysis, History) reads only the local CSV files.
* If the app ever seems to freeze or go blank, check for a file called  licer_error.log  in this
  folder - it now records the exact error with a timestamp. Send me its last entry and I can fix it.
* A crest picture saved as a big photo (a few MB, thousands of pixels wide) instead of a small
  badge could make the first click on that team feel slow. Saved crests are now capped
  automatically at a sensible size when loaded, so this should no longer be an issue.


FEATURED MATCH CARD
The Dashboard now always shows a match preview at the top (dark panel for the home team, light
panel for the away team) so it's never blank. It automatically updates when you switch league:
uses the next upcoming fixture if fixtures.csv is loaded, otherwise shows the current top two
teams in the table as a preview. Tap the card to jump straight into full Predictions for that match.


CHAMPIONS LEAGUE / OTHER-FORMAT CSVs
football-data.co.uk itself doesn't publish Champions League files, so that competition reads
whatever format you find elsewhere. Two formats are supported out of the box:
  - a FootyStats-style export (columns: matchDate, homeTeam, awayTeam, FTHG, FTAG, League...)
  - a "score" style export (columns: date, home_team, away_team, score, home_shots_on_target...)
Drop either kind into the data folder with "champions" somewhere in the file name (or start the
file name with CL_) and it's picked up automatically - no Div column needed. If you find a UCL
CSV in some other layout, send it here and I'll add a reader for that one too.

LIVE SCORES (OPTIONAL)
Off until you turn it on. Go to Settings > Live Scores, tap "Open sign-up page" to get a free
key from api-football.com (dashboard.api-football.com/register - no card needed), paste it in,
tick Enable, and press "Test connection". Once it's on, a match in your leagues updates
automatically while it's being played - no CSV download, no Reload data button - and the final
score is saved by itself the moment the match ends, the same way a normal loaded result would be.
The key stays on your PC; this app only ever sends it to api-sports.io to fetch scores.
The free plan allows about 100 requests a day - the default check-every-3-minutes setting uses
that sensibly on a normal matchday. A shorter interval uses it up faster.


DASHBOARD LAYOUT / LOGO / THEME (latest update)
* Logo changed from the panda to an octopus - a nod to Paul the Octopus, famous for "predicting"
  World Cup results. Same yellow/black/white style as before.
* Dashboard rearranged: featured match at the top, then quick stats, then a small competition
  strip (Champions League, Premier League, La Liga, Serie A, Ligue 1) with a rotating highlight
  line pulled from your own loaded data - not real news headlines, since that would need a
  separate news feed and risks stating something inaccurate about a real club. Teams, fixtures and
  results sit on the left in tabs; the league list and a compact standings table sit on the right,
  capped in width rather than stretching across the whole screen.
* A Light mode / Dark mode button now sits near the bottom of the left sidebar. It remembers your
  choice for next time. Dashboard and History repaint immediately; Predictions and Analysis pick up
  the new colours the next time you open a match (open one again after switching if it still looks
  like the old colours).
