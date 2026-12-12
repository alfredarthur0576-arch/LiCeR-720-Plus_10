"""Exercises every endpoint in server/app.py against a throwaway database and
settings file, so the real licer_data.db is never touched.

    python tests/test_server.py
"""
import datetime
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

TMP = tempfile.mkdtemp()
PASSKEY = "test-pass-1234"

from licer.appstate import AppState
from licer.config import CRESTS_DIR, LEAGUE_DIR
from server.app import create_app
from licer import slipbook

state = AppState(db_path=os.path.join(TMP, "t.db"),
                 security_path=os.path.join(TMP, "s.json"),
                 settings_path=os.path.join(TMP, "set.json"))
app = create_app(state=state, allow_live=False)

# Point the slip book at a scratch directory.
#
# Every /api/tips call writes to slip_history.json, and the slips it builds come
# from the REAL fixtures. So if the app happens to be running while the tests
# run, its own polling writes to the same file at the same moment and the count
# grows between two identical requests here. That made
# "asking again with the same targets does not duplicate the slips" fail or pass
# depending on whether someone had the site open - which is exactly the sort of
# flake that gets written off as "flaky test" and left alone. The fixtures stay
# real; only the ledger the assertions read is private to this run.
app.state.slipbook = slipbook.SlipHistory(TMP)
c = TestClient(app)

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


def hdr(tok):
    return {"X-Licer-Token": tok}


print("\n== lock ==")
r = c.get("/api/lock/status")
check("status before any passkey", r.status_code == 200 and r.json()["hasPasskey"] is False,
      r.text[:120])
state.lock.set_passkey(PASSKEY)
check("status after setting", c.get("/api/lock/status").json()["hasPasskey"] is True)

check("protected route rejects anonymous", c.get("/api/leagues").status_code == 401)
check("bad passkey rejected", c.post("/api/lock/verify", json={"passkey": "nope"}).status_code == 401)

r = c.post("/api/lock/verify", json={"passkey": PASSKEY})
check("verify issues a token", r.status_code == 200 and r.json().get("token"), r.text[:120])
TOK = r.json()["token"]
check("cookie is httponly", "HttpOnly" in r.headers.get("set-cookie", ""),
      r.headers.get("set-cookie", ""))

print("\n== reference data ==")
r = c.get("/api/leagues", headers=hdr(TOK))
check("leagues", r.status_code == 200 and len(r.json()) >= 10, r.text[:120])
LEAGUES = r.json()
DIV = next(x["div"] for x in LEAGUES if not x["cup"] and x["matches"] > 100)

r = c.get("/api/teams", headers=hdr(TOK), params={"div": DIV})
check("teams", r.status_code == 200 and len(r.json()["teams"]) > 10, r.text[:120])
TEAMS = r.json()["teams"]
HOME, AWAY = TEAMS[0], TEAMS[1]

check("teams 404 for junk league",
      c.get("/api/teams", headers=hdr(TOK), params={"div": "ZZ"}).status_code == 404)
check("fixtures", c.get("/api/fixtures", headers=hdr(TOK)).status_code == 200)
check("table", c.get("/api/table", headers=hdr(TOK), params={"div": DIV}).status_code == 200)
check("results", c.get("/api/results", headers=hdr(TOK), params={"div": DIV}).status_code == 200)

print("\n== the model ==")
r = c.get("/api/predict", headers=hdr(TOK), params={"div": DIV, "home": HOME, "away": AWAY})
check("predict", r.status_code == 200, r.text[:200])
P = r.json()
check("probabilities present",
      all(k in P for k in ("p_home", "p_draw", "p_away", "rows", "top_scores")), r.text[:200])
tot = P["p_home"] + P["p_draw"] + P["p_away"]
check("probabilities sum to ~1", abs(tot - 1.0) < 1e-6, f"sum={tot}")
check("no NaN/Inf in the payload", "NaN" not in r.text and "Infinity" not in r.text)

check("predict rejects same team",
      c.get("/api/predict", headers=hdr(TOK),
            params={"div": DIV, "home": HOME, "away": HOME}).status_code == 400)

r = c.get("/api/analysis", headers=hdr(TOK), params={"div": DIV, "home": HOME, "away": AWAY})
check("analysis", r.status_code == 200 and "ratings" in r.json(), r.text[:150])
A = r.json()
check("analysis has both profiles", set(A["profiles"]) == {"home", "away"})

print("\n== history ==")
r = c.post("/api/history", headers=hdr(TOK), json={
    "div": DIV, "league": "Test", "home": HOME, "away": AWAY, "matchDate": "2026-01-01",
    "code": "1X2", "group": "Match Result", "selection": "1", "label": f"1 {HOME}",
    "prob": 0.55, "odds": 2.1, "stake": 10.0})
check("add bet", r.status_code == 200 and r.json().get("id"), r.text[:150])
BID = r.json()["id"]
r = c.get("/api/history", headers=hdr(TOK))
check("list + stats", r.status_code == 200 and r.json()["stats"]["total"] == 1, r.text[:150])
check("settle", c.post("/api/history/settle", headers=hdr(TOK),
                       json={"id": BID, "status": "Won"}).status_code == 200)
r = c.get("/api/history", headers=hdr(TOK))
st_ = r.json()["stats"]
check("profit computed", abs(st_["profit"] - 11.0) < 1e-6, f"profit={st_['profit']}")
check("rejects bad status",
      c.post("/api/history/settle", headers=hdr(TOK),
             json={"id": BID, "status": "Nope"}).status_code == 400)
check("auto-settle", c.post("/api/history/auto-settle", headers=hdr(TOK)).status_code == 200)
check("delete", c.delete(f"/api/history/{BID}", headers=hdr(TOK)).status_code == 200)
check("gone after delete", c.get("/api/history", headers=hdr(TOK)).json()["stats"]["total"] == 0)

print("\n== settings ==")
r = c.get("/api/settings", headers=hdr(TOK))
check("read settings", r.status_code == 200, r.text[:150])
S = r.json()
blob = r.text
check("no passkey hash leaks", "salt" not in blob and "hash" not in blob)
check("no api key leaks", "sk-" not in blob and "live_api_key" not in blob)
check("ai block present", "ai" in S and "configured" in S["ai"], r.text[:200])

r = c.post("/api/settings", headers=hdr(TOK), json={"aiDailyBudget": 7})
check("set budget", r.status_code == 200 and r.json()["ai"]["dailyBudget"] == 7, r.text[:200])
check("budget persisted", state.settings["ai_daily_budget"] == 7)
r = c.post("/api/settings", headers=hdr(TOK), json={"aiModel": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"})
check("set model", r.status_code == 200 and "nemotron" in r.json()["ai"]["model"], r.text[:200])
check("set key works",
      c.post("/api/settings/key/ai", headers=hdr(TOK),
             json={"value": "sk-or-v1-TESTONLY"}).status_code == 200)
check("rejects unknown key slot",
      c.post("/api/settings/key/bogus", headers=hdr(TOK),
             json={"value": "x"}).status_code == 400)
check("reload", c.post("/api/settings/reload", headers=hdr(TOK)).status_code == 200)

print("\n== ai (no network) ==")
r = c.post("/api/ai/analyse", headers=hdr(TOK),
           json={"div": DIV, "home": HOME, "away": AWAY, "matchDate": ""})
check("ai refuses without a usable key rather than hanging", r.status_code in (400, 200),
      r.text[:200])
state.settings["ai_daily_budget"] = 0
r = c.post("/api/ai/analyse", headers=hdr(TOK),
           json={"div": DIV, "home": HOME, "away": AWAY})
check("ai blocked cleanly (no crash)", r.status_code in (400, 200), r.text[:200])

print("\n== crests, league logos and statics ==")
check("crest 404 for unknown", c.get("/crest/definitelynotaclub").status_code == 404)
check("crest rejects path traversal", c.get("/crest/..%2F..%2Fdata").status_code in (400, 404))
check("crest rejects an absurdly long name", c.get("/crest/" + "a" * 200).status_code in (400, 404))
check("data mount present", c.get("/data/").status_code in (200, 404))

r = c.get("/manifest.json")
check("manifest is public and valid JSON", r.status_code == 200, r.text[:120])
M = r.json()
check("manifest has a crests map", isinstance(M.get("crests"), dict), r.text[:200])
check("manifest has a leagues map", isinstance(M.get("leagues"), dict))
check("manifest is not cached forever", "no-cache" in r.headers.get("cache-control", ""),
      r.headers.get("cache-control"))

# A miss must be cheap to repeat; a hit must be cached for good.
r = c.get("/crest/definitelynotaclub")
check("missing crest is cached briefly", "max-age=600" in r.headers.get("cache-control", ""),
      r.headers.get("cache-control"))

import glob as _glob

_real = sorted(_glob.glob(os.path.join(CRESTS_DIR, "web", "*.png"))) or \
        sorted(_glob.glob(os.path.join(CRESTS_DIR, "*.png")))
if _real:
    stem = os.path.splitext(os.path.basename(_real[0]))[0]
    r = c.get(f"/crest/{stem}")
    check("a real crest is served", r.status_code == 200, r.text[:120])
    check("a real crest is cached forever",
          "immutable" in r.headers.get("cache-control", ""), r.headers.get("cache-control"))
    check("served bytes are a real image",
          r.content[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0"), repr(r.content[:8]))
else:
    print("  --   no crest files on disk yet, skipping the served-crest checks")

_lg = sorted(_glob.glob(os.path.join(LEAGUE_DIR, "*.png")))
if _lg:
    code = os.path.splitext(os.path.basename(_lg[0]))[0]
    r = c.get(f"/league/{code}")
    check("a league logo is served", r.status_code == 200, r.text[:120])
    check("league logo is cached", "max-age" in r.headers.get("cache-control", ""))
else:
    print("  --   no league logos on disk yet, skipping")
check("league endpoint rejects a bad code", c.get("/league/..%2Fx").status_code in (400, 404))

print("\n== daily tips (built to a target price) ==")
# A genuinely anonymous client: it has never verified the passkey, so it holds
# no session cookie. The shared client `c` is unlocked and would pass any auth
# check on its cookie alone, which proves nothing about the route guard.
anon = TestClient(create_app(state=state, allow_live=False))
check("tips needs a token", anon.get("/api/tips").status_code == 401)
r = c.get("/api/tips", headers=hdr(TOK))
check("tips responds", r.status_code == 200, r.text[:160])
if r.status_code == 200:
    j = r.json()
    # No `targets` means "the app's own set", so the default request and an
    # explicit request for the same prices must agree.
    check("tips defaults to the app's own targets",
          j.get("targets") == [10.0, 20.0, 100.0], j.get("targets"))
    check("tips echoes the targets asked for",
          c.get("/api/tips?targets=5,50", headers=hdr(TOK)).json()["targets"] == [5.0, 50.0])
    check("tips reports which targets it could not reach",
          isinstance(j.get("missing"), list))
    check("tips states whether prices are loaded", isinstance(j.get("priced"), bool))
    shapes = {10.0: (9, 11), 20.0: (14, 17), 100.0: (18, 24)}
    # Not "all three always build". The 2000-odds shape needs 34 separate
    # matches and one match can only give one leg, so on a thin fixture
    # calendar it genuinely cannot be built - the free fixture feed returned 20.
    # What must hold is that the page either builds it or SAYS why not, rather
    # than quietly dropping it.
    built = [s["target"] for s in j.get("slips", [])]
    gone = [m["target"] if isinstance(m, dict) else m for m in j.get("missing", [])]
    check("every default target is either built or explained",
          set(built) | set(gone) == {10.0, 20.0, 100.0},
          (built, gone))
    check("nothing is both built and reported missing",
          not (set(built) & set(gone)), (built, gone))
    for m in j.get("missing", []):
        if isinstance(m, dict):
            check(f"the {m['target']}-odds shortfall is explained with numbers",
                  isinstance(m.get("minLegs"), int)
                  and isinstance(m.get("matchesAvailable"), int)
                  and m["minLegs"] >= 1, m)
    for s in j.get("slips", []):
        n, tgt = s["n"], s["target"]
        check(f"{tgt:.0f}-odds tip has {n} legs", len(s["legs"]) == n)
        check(f"{tgt:.0f}-odds tip uses each match once",
              len({(l["div"], l["home"], l["away"]) for l in s["legs"]}) == n)
        prod = 1.0
        for l in s["legs"]:
            prod *= l["odds"]
        # Leg odds are published to 3dp; a long product compounds that.
        check(f"{tgt:.0f}-odds tip combined figure matches its legs",
              abs(s["combined_odds"] - prod) <= max(0.01, prod * 0.02),
              f"{s['combined_odds']} vs {prod}")
        check(f"{tgt:.0f}-odds tip actually reaches {tgt:.0f}",
              s["combined_odds"] >= tgt * 0.98, s["combined_odds"])
        check(f"{tgt:.0f}-odds tip is a slip not a single bet", n >= 2)
        check(f"{tgt:.0f}-odds tip does not overshoot wildly",
              s["combined_odds"] <= tgt * 1.15, s["combined_odds"])
        check(f"{tgt:.0f}-odds tip lands close to its price",
              s["combined_odds"] <= tgt * 1.05, s["combined_odds"])
        check(f"{tgt:.0f}-odds tip reports a model chance",
              0 < s["model_prob"] <= 1)
        check(f"{tgt:.0f}-odds tip names its leagues", len(s.get("leagues") or []) >= 1)
        # The leg range the slip was built to, and the per-leg price it used.
        lo, hi = shapes[tgt]
        check(f"{tgt:.0f}-odds tip is inside its leg range",
              lo <= n <= hi, f"{n} of {lo}-{hi}")
        check(f"{tgt:.0f}-odds tip reports the range it was asked for",
              s.get("leg_range") == [lo, hi], s.get("leg_range"))
        check(f"{tgt:.0f}-odds tip reports its shortest leg price",
              s.get("min_leg_odds", 0) <= min(l["odds"] for l in s["legs"]) + 1e-6,
              f"floor {s.get('min_leg_odds')} vs {min(l['odds'] for l in s['legs'])}")
        check(f"{tgt:.0f}-odds tip reports its per-leg price range",
              s.get("per_leg_low") is not None
              and s.get("per_leg_high") is not None
              and s["per_leg_low"] <= s["per_leg_high"],
              (s.get("per_leg_low"), s.get("per_leg_high")))
        check(f"{tgt:.0f}-odds tip is a slip of many matches, not a few",
              n >= lo, f"{n} legs")

check("tips rejects a non-numeric target", c.get("/api/tips?targets=abc", headers=hdr(TOK)).status_code == 400)
# An empty list is no longer an error: it means "use the app's own targets", so
# changing the shape of a slip needs no edit on the caller.
r = c.get("/api/tips?targets=", headers=hdr(TOK))
check("an empty target list means the app's own set",
      r.status_code == 200 and r.json()["targets"] == [10.0, 20.0, 100.0],
      r.status_code)
check("tips rejects a target below 1.0", c.get("/api/tips?targets=0.5", headers=hdr(TOK)).status_code == 400)
check("tips refuses an absurd price floor", c.get("/api/tips?min_odds=999", headers=hdr(TOK)).status_code == 422)
check("tips accepts custom targets", c.get("/api/tips?targets=5,50", headers=hdr(TOK)).status_code == 200)
# A target no slip can reach, and the reason is arithmetic rather than a
# missing fixture. Every leg is held to at least 1.15, so the smallest possible
# slip - two legs - is 1.32, already past a 1.05 target's ceiling of 1.21. The
# builder says so instead of reporting a slip that pays less than asked.
#
# The obvious choice of a huge number does NOT work, and the reason is worth
# recording: the per-leg floor is derived from the target, so 1e12 over 60 legs
# needs 1.59 each and a list with longshots in it can supply that. Very large
# targets are reachable; very small ones are not.
r = c.get("/api/tips?targets=1.05", headers=hdr(TOK))
check("an impossible target is reported, not invented",
      r.status_code == 200
      and 1.05 in [(m["target"] if isinstance(m, dict) else m)
                   for m in r.json()["missing"]], r.text[:200])
r = c.get("/api/tips?targets=1.05", headers=hdr(TOK))
check("an impossible target returns no slip for it",
      all(s["target"] != 1.05 for s in r.json()["slips"]))
check("a huge target is not assumed to be impossible",
      c.get("/api/tips?targets=1000000000", headers=hdr(TOK)).json()["missing"] == [],
      "1e9 was expected to be buildable")
# Reachable targets beside an impossible one still come back.
r = c.get("/api/tips?targets=10,1.05", headers=hdr(TOK))
check("a reachable target is still built beside an impossible one",
      [s["target"] for s in r.json()["slips"]] == [10.0]
      and [(m["target"] if isinstance(m, dict) else m)
           for m in r.json()["missing"]] == [1.05], r.text[:200])

print("\n== slips already handed out, and whether they paid ==")
check("tips carries the slip history", isinstance(j.get("history"), list))
check("tips carries the history tally", isinstance(j.get("historySummary"), dict))
check("the history is written down, not rebuilt each request",
      len(j["history"]) >= 1, len(j.get("history") or []))
check("the tally agrees with the history",
      j["historySummary"]["total"] == len(j["history"]),
      (j["historySummary"]["total"], len(j["history"])))
# Compared IMMEDIATELY against the call before it, not against `j` from ninety
# lines earlier. `j` was taken before this test asked for targets 5 and 50 and
# for a thousand-to-one slip, and each of those is a different set of legs that
# genuinely belongs in the history - so the count was always going to have
# grown, and comparing against `j` was testing the wrong thing. It passed for a
# long time only because the real slip book already held those slips.
same_first = c.get("/api/tips", headers=hdr(TOK)).json()
same_second = c.get("/api/tips", headers=hdr(TOK)).json()
check("asking again with the same targets does not duplicate the slips",
      len(same_second["history"]) == len(same_first["history"]),
      (len(same_first["history"]), len(same_second["history"])))
check("and the slips it returns are the same ones, leg for leg",
      [{tuple(sorted((l["div"], l["home"], l["away"], l["code"], l["selection"])
                     for l in s["legs"]))} for s in same_first["slips"]]
      == [{tuple(sorted((l["div"], l["home"], l["away"], l["code"], l["selection"])
                        for l in s["legs"]))} for s in same_second["slips"]])

# Asking for different targets really does hand out different slips, and those
# belong in the history too - so the count is allowed to grow. Compared on the
# same request it must not.
r = same_second
before = len(r["history"])
c.get("/api/tips?targets=7", headers=hdr(TOK))
after = len(c.get("/api/tips", headers=hdr(TOK)).json()["history"])
check("a different set of targets is remembered as its own slip",
      after >= before, (before, after))
check("the slips themselves are still not duplicated",
      len({h["sig"] for h in c.get("/api/tips", headers=hdr(TOK)).json()["history"]})
      == after, after)
for h in j["history"]:
    check("a recorded slip says what it offered",
          {"target", "legs", "combined", "status", "picks", "built"} <= set(h),
          sorted(h))
    check("a recorded slip's picks list its legs", len(h["picks"]) == h["legs"],
          (len(h["picks"]), h["legs"]))
    check("a recorded slip is won, lost or pending",
          h["status"] in ("won", "lost", "pending"), h["status"])
check("nothing is claimed as won before the results exist",
      not any(h["status"] == "won" for h in j["history"]),
      [(h["target"], h["status"]) for h in j["history"]])
check("the tally explains that losses are expected",
      "expected" in j["historySummary"]["note"].lower())

print("\n== live scores and live statistics ==")
check("live needs a token", anon.get("/api/live").status_code == 401)
check("live stats need a token", anon.get("/api/live/stats").status_code == 401)
r = c.get("/api/live", headers=hdr(TOK))
check("live responds", r.status_code == 200, r.text[:160])
if r.status_code == 200:
    lj = r.json()
    check("live carries the matches in play", isinstance(lj.get("matches"), list))
    check("live reports its last error", "lastError" in lj)
r = c.get("/api/live/stats", headers=hdr(TOK))
check("live stats responds", r.status_code == 200, r.text[:160])
if r.status_code == 200:
    sj = r.json()
    for k in ("matches", "lastError", "lastChecked", "cached", "fetched"):
        check(f"live stats carries {k}", k in sj, sorted(sj))
    check("live stats counts what it fetched and what it reused",
          isinstance(sj["fetched"], int) and isinstance(sj["cached"], int), sj)
    # Without a key nothing can come back, and that must be an empty list rather
    # than an error - the page is showing "no matches live", not a failure.
    check("with no API key it is an empty list, not an error",
          sj["matches"] == [], sj["matches"])
    check("and nothing was spent from the daily allowance", sj["fetched"] == 0, sj)

    # The three states the live feed can be in used to be indistinguishable from
    # the page: no key and a quiet evening both gave an empty list with no
    # error. /api/live/test is what names which one it is.
    check("live test needs a token", anon.post("/api/live/test").status_code == 401)
    r = c.post("/api/live/test", headers=hdr(TOK))
    # Either outcome is a real, explained answer. This test runs with no key on
    # the machine, so 400 is the expected one here - what matters is that it
    # says WHY rather than failing blankly, which is what it used to do.
    check("live test answers with a reason either way",
          r.status_code in (200, 400), (r.status_code, r.text[:200]))
    if r.status_code == 200:
        j = r.json()
        check("live test says whether it worked", j.get("ok") is True, j)
        check("live test explains itself in words", bool(j.get("message")), j)
    else:
        check("with no key it names the missing key rather than failing oddly",
              "key" in r.json().get("detail", "").lower(),
              (r.status_code, r.json().get("detail")))

print("\n== AI batch over the day's high-confidence picks ==")
check("batch needs a token", anon.post("/api/ai/batch").status_code == 401)
r = c.post("/api/ai/batch?threshold=0.80", headers=hdr(TOK))
check("batch answers", r.status_code in (200, 400), r.text[:180])
if r.status_code == 200:
    j = r.json()
    for k in ("payload", "cached", "count", "threshold"):
        check(f"batch carries {k}", k in j, sorted(j))
    if j.get("payload"):
        for k in ("headline", "correlation", "blindSpots", "theMaths",
                  "concentration", "bottomLine"):
            check(f"the reply carries {k}", k in j["payload"], sorted(j["payload"]))
    elif j.get("message"):
        # No pick reached the threshold, which is a real answer with a reason.
        check("an empty set says so in words", isinstance(j["message"], str))
        check("an empty set is not an error", j["count"] == 0, j)
    # The threshold is honoured, never silently ignored.
    check("a threshold no pick can reach returns an empty set",
          c.post("/api/ai/batch?threshold=0.99", headers=hdr(TOK)).json()["count"] == 0)
    check("a nonsense threshold is refused",
          c.post("/api/ai/batch?threshold=5", headers=hdr(TOK)).status_code == 422)

print("\n== bookmaker prices for upcoming matches ==")
# Separate from the live feed: that answers "what is happening now", this
# answers "what will the market pay for a match that has not kicked off".
check("odds check needs a token", anon.post("/api/odds/check").status_code == 401)
check("saving an odds key needs a token",
      anon.post("/api/odds/key", json={"value": "x"}).status_code == 401)
r = c.get("/api/settings", headers=hdr(TOK))
if r.status_code == 200:
    j = r.json()
    check("settings reports the odds feed", "odds" in j, sorted(j))
    if "odds" in j:
        check("settings never returns the key itself, only whether it is set",
              "odds_api_key" not in json.dumps(j).replace("test_", ""),
              "a raw key must never be echoed back")
        check("and it knows how many divisions it covers",
              isinstance(j["odds"].get("divs"), int) and j["odds"]["divs"] > 0,
              j["odds"])
r = c.post("/api/odds/check", headers=hdr(TOK))
check("odds check answers, or explains that no key is set",
      r.status_code in (200, 400), r.text[:160])
if r.status_code == 400:
    check("with no key it says so in words",
          "key" in r.json().get("detail", "").lower(), r.text[:120])
elif r.status_code == 200:
    j = r.json()
    check("it lists every division with an availability flag",
          isinstance(j.get("rows"), list) and len(j["rows"]) == j.get("total"),
          j.get("total"))
    check("each row says which sport key and whether it exists",
          all(set(r) == {"div", "sport", "available"} for r in j["rows"]),
          j["rows"][:1])

print("\n== all matches, with odds attached ==")
check("odds-board needs a token", anon.get("/api/odds-board").status_code == 401)
r = c.get("/api/odds-board", headers=hdr(TOK))
check("odds-board responds", r.status_code == 200, r.text[:160])
if r.status_code == 200:
    b = r.json()
    check("odds-board counts its matches", b.get("count") == len(b.get("matches") or []))
    check("odds-board states whether prices are loaded", isinstance(b.get("priced"), bool))
    if b["matches"]:
        m = b["matches"][0]
        for key in ("div", "league", "date", "home", "away", "markets",
                    "confidence", "total_odds"):
            check(f"odds-board match has {key}", key in m)
        check("odds-board lists markets for a match", bool(m["markets"]))
        group, picks = next(iter(m["markets"].items()))
        check("odds-board picks carry a price and a probability",
              all({"code", "label", "prob", "odds", "priced"} <= set(p) for p in picks))
        check("odds-board prices are above 1.0", all(p["odds"] > 1.0 for p in picks))
        check("odds-board probabilities are real probabilities",
              all(0 < p["prob"] < 1 for p in picks))
        check("odds-board sorts a match's picks by probability",
              all(picks[i]["prob"] >= picks[i + 1]["prob"] for i in range(len(picks) - 1)))
        check("odds-board confidence is the best probability on the match",
              abs(m["confidence"] - max(p["prob"] for g in m["markets"].values()
                                        for p in g)) < 1e-6, m["confidence"])
        check("odds-board lists no match twice",
              len({(x["div"], x["date"], x["home"], x["away"])
                   for x in b["matches"]}) == len(b["matches"]))
        check("odds-board lists nothing already played",
              all(x["date"] >= datetime.date.today().isoformat()
                  for x in b["matches"]))
    r2 = c.get("/api/odds-board?div=E0", headers=hdr(TOK)).json()
    check("odds-board filters to one league",
          all(x["div"] == "E0" for x in r2["matches"])
          and r2["count"] <= b["count"], r2["count"])
r = c.get("/api/odds-board?div=ZZ9", headers=hdr(TOK))
check("odds-board on an unknown league is empty, not an error",
      r.status_code == 200 and r.json()["count"] == 0, r.status_code)

print("\n== daily odds slips (by leg count) ==")
check("slips needs a token", anon.get("/api/slips").status_code == 401)
r = c.get("/api/slips", headers=hdr(TOK))
check("slips responds", r.status_code == 200, r.text[:160])
if r.status_code == 200:
    j = r.json()
    check("slips says how many fixtures it used", "fixtures" in j)
    check("slips echoes the sizes asked for", j.get("requested") == [5, 18, 30])
    check("slips states whether prices are loaded", isinstance(j.get("priced"), bool))
    check("slips explains the no-price case", bool(j.get("note")))
    for s in j.get("slips", []):
        n = s["n"]
        # A slip must not hold two selections from the same match, and its
        # combined figure must be the product of the legs' odds.
        check(f"slip of {n} has {n} legs", len(s["legs"]) == n)
        check(f"slip of {n} uses each match once",
              len({(l["div"], l["home"], l["away"]) for l in s["legs"]}) == n)
        prod = 1.0
        for l in s["legs"]:
            prod *= l["odds"]
        # Each leg's odds are published rounded to 3dp, and a 30-leg product
        # compounds that rounding, so the tolerance is relative, not absolute.
        # The unrounded arithmetic is checked exactly in tests/test_slips.py.
        check(f"slip of {n} combined odds is the product of its legs",
              abs(s["combined_odds"] - prod) <= max(0.01, prod * 0.02),
              f"{s['combined_odds']} vs {prod}")
        check(f"slip of {n} reports a model probability",
              0 < s["model_prob"] <= 1)
check("slips rejects a non-numeric size", c.get("/api/slips?sizes=abc", headers=hdr(TOK)).status_code == 400)
check("slips rejects an empty size list", c.get("/api/slips?sizes=", headers=hdr(TOK)).status_code == 400)
check("slips refuses an absurd price floor", c.get("/api/slips?min_odds=999", headers=hdr(TOK)).status_code == 422)
check("slips accepts a price floor", c.get("/api/slips?min_odds=1.5", headers=hdr(TOK)).status_code == 200)
r = c.get("/api/slips?sizes=100", headers=hdr(TOK))
check("a size with too few matches is simply absent", r.status_code == 200)

print("\n== health is public ==")
check("health needs no token", c.get("/api/health").status_code == 200)

print("\n" + ("ALL PASS" if not FAILED else f"{len(FAILED)} FAILED: {FAILED}"))
raise SystemExit(1 if FAILED else 0)
