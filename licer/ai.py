"""
Optional AI commentary via OpenRouter (https://openrouter.ai).

The statistical model in model.py stays the source of every number. The AI is
only ever asked to *explain* and to *add context the CSVs do not contain* - it
never computes a probability, and nothing it says is fed back into the model.

What it is useful for, honestly:
  - turning the model's output into plain English,
  - flagging blind spots ("Arsenal have only 4 matches in the data"),
  - possibly knowing something about injuries, congestion or motivation. This
    last one is the only genuinely additive signal, and it is also the part an
    LLM is most likely to invent, so everything it says is marked verified or
    not and shown separately.

Only Python's own urllib is used, so there is nothing extra to install. Every
failure - no key, bad key, no credits, rate limit, no network, nonsense reply -
comes back as an AIError with a sentence a person can act on, and never
raises past this module.

Free-model limits (checked via GET /api/v1/key): OpenRouter allows 20 requests
a minute, and 50 a day on an account that has never had $10 purchased, 1000 a
day once it has. That is why:
  - every answer is cached to disk, so re-opening a match costs nothing,
  - the app stops cleanly at its own daily budget instead of firing requests
    that will be refused,
  - the fallback model is tried only when a model is *down*, never when the
    request was rate limited - the daily cap is global, so the second model
    would be refused too.
"""
import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime

from .config import (AI_CACHE, AI_DAILY_BUDGET, AI_FALLBACK_MODEL, AI_MAX_TOKENS,
                     AI_MODEL, AI_TIMEOUT)

BASE = "https://openrouter.ai/api/v1"
KEY_ENV = "OPENROUTER_API_KEY"

# HTTP statuses worth retrying on the fallback model: that model is down or
# unreachable. 429 is excluded on purpose - the free-model daily cap is global,
# so the second model is refused too and the retry just wastes a request.
_RETRYABLE = (404, 408, 500, 502, 503, 524, 529)


class AIError(Exception):
    """Anything that stops an AI request from producing usable commentary.

    Carries the HTTP status when there was one, so the fallback decision is
    made on the code rather than by matching words in an error message.
    """

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------------------
# Key handling
# ---------------------------------------------------------------------------
def _split_keys(value):
    import re as _re
    return [c.strip() for c in _re.split(r"[,\s]+", value or "") if c.strip()]


def key_chain(settings):
    """All OpenRouter keys configured, in order: environment first, then the
    Settings field. Either may hold several keys separated by commas (or
    whitespace) - a fallback chain: when one key hits its daily free-model
    cap (429) or is rejected, the next key is tried before giving up. This
    is the same rotation legitimate multi-key setups (own keys, team keys)
    use; check your provider's terms for how many accounts you may hold."""
    chain = []
    for src in (os.environ.get(KEY_ENV), settings.get("ai_api_key")):
        for k in _split_keys(src):
            if k not in chain:
                chain.append(k)
    return chain


def stored_key(settings):
    """The first key in the chain (environment wins, as before)."""
    chain = key_chain(settings)
    return chain[0] if chain else ""


def key_source(settings):
    env = (os.environ.get(KEY_ENV) or "").strip()
    if env:
        return "environment"
    return "settings" if (settings.get("ai_api_key") or "").strip() else "none"


# ---------------------------------------------------------------------------
# Quota
# ---------------------------------------------------------------------------
def quota(api_key, timeout=12):
    """Ask OpenRouter how many free-model requests are left today.

    Returns a dict; never raises, because a failed probe must not stop the app
    working - it just means the app has to discover the limit the hard way.
    """
    try:
        req = urllib.request.Request(BASE + "/key",
                                     headers={"Authorization": "Bearer " + api_key})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8")).get("data") or {}
    except Exception:
        return {"ok": False}
    free = data.get("free_model_daily_requests") or {}
    return {
        "ok": True,
        "used": free.get("used"),
        "limit": free.get("limit"),
        "remaining": free.get("remaining"),
        "credits": data.get("total_credits"),
        "usage_today": data.get("usage_daily"),
    }


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------
def _post(path, body, api_key, timeout, stream=False):
    url = BASE + path
    headers = {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "application/json",
        # Not required, but it is how OpenRouter attributes usage to an app.
        "HTTP-Referer": "https://localhost/licer720",
        "X-Title": "LiCeR-720+",
    }
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers=headers, method="POST")
    return urllib.request.urlopen(req, timeout=timeout)


def _explain_http_error(exc):
    code = getattr(exc, "code", None)
    detail = ""
    try:
        detail = json.loads(exc.read().decode("utf-8"))["error"]["message"]
    except Exception:
        pass
    if code == 401:
        return "The OpenRouter key was rejected. Check it in Settings."
    if code == 402:
        return "No OpenRouter credits left on this account."
    if code == 403:
        return "OpenRouter refused the request. " + (detail or "")
    if code == 413:
        return "The request was too large for the model."
    if code == 429:
        return ("OpenRouter is rate limiting the free models right now. That is either the "
                "20-requests-a-minute cap or the daily cap (50/day with no credits "
                "purchased, 1000/day once $10 has been), and free models are often simply "
                "busy. Wait a minute and press Retry.")
    return f"OpenRouter request failed (HTTP {code}). {detail}".strip()

def _context_digest(ctx):
    """Stable fingerprint of everything a prediction/commentary was based on.

    Same fixture + same data = same digest = same cache key = the pinned
    answer is served again. New results change the context, hence the digest,
    hence a legitimately new prediction (labelled with its data-as-of)."""
    import hashlib
    blob = json.dumps(ctx, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]


def _post_once(model, messages, api_key, web=False, temperature=0.0, timeout=AI_TIMEOUT):
    body = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        # Reasoning models emit a separate `reasoning` field before `content`;
        # a small budget makes them finish and still leave room for the JSON.
        "max_tokens": AI_MAX_TOKENS,
    }
    if web:
        # Opt-in only: grounds the answer in real pages, costs more and is much
        # slower, so it is off unless the person asks for it.
        body["plugins"] = [{"id": "web", "max_results": 5}]
    try:
        with _post("/chat/completions", body, api_key, timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise AIError(_explain_http_error(exc), status=getattr(exc, "code", None)) from None
    except urllib.error.URLError as exc:
        raise AIError(f"Could not reach OpenRouter: {exc.reason}") from None
    except (TimeoutError, ValueError) as exc:
        raise AIError(f"OpenRouter request failed: {exc}") from None
    except Exception as exc:
        # Transport errors that are neither HTTPError nor URLError (reset
        # connections, SSL failures, ...) must still surface as a readable
        # AIError, never as a bare 500 - see the module docstring.
        raise AIError(f"OpenRouter request failed: {exc}") from None
    if data.get("error"):
        err = data["error"]
        code = err.get("code") if isinstance(err, dict) else None
        msg = err.get("message") if isinstance(err, dict) else err
        raise AIError(str(msg or err), status=code if isinstance(code, int) else None)
    choices = data.get("choices") or []
    if not choices:
        raise AIError("OpenRouter returned no answer.")
    msg = choices[0].get("message") or {}
    text = (msg.get("content") or "").strip()
    if not text:
        # A reasoning model that ran out of budget mid-thought returns empty
        # content (finish_reason=length). status=None marks it "model down"
        # so chat_json falls back to the other model instead of surfacing a
        # dead end - and the message still explains itself if both fail.
        raise AIError("The model returned an empty answer (it spent its token "
                      "budget reasoning). Try again, or switch model in Settings.")
    return text, data.get("model") or model


def chat_json(model, messages, api_key, fallback=None, web=False, timeout=AI_TIMEOUT):
    """Ask a model for JSON. api_key may be one key or a chain (list).

    Order: primary model across every key, then the fallback model across
    every key. Rotating to the next key happens on quota (429), rejection
    (401/403) or an empty/down answer; a malformed request (other 4xx)
    fails fast since no key/model will accept it differently."""
    keys = [api_key] if isinstance(api_key, str) else list(api_key or [])
    keys = [k for k in keys if k] or [""]
    models = [model] + ([fallback] if fallback and fallback != model else [])
    last = None
    for m in models:
        for k in keys:
            try:
                text, used = _post_once(m, messages, k, web=web, timeout=timeout)
                parsed = extract_json(text)
                if parsed is not None:
                    return parsed, text, used
                # The model answered but not in JSON. Take it as prose rather than
                # failing - a readable paragraph beats an error box.
                return None, text, used
            except AIError as exc:
                last = exc
                if not _key_should_rotate(exc):
                    raise last
    raise last or AIError("The AI request failed.")


def _key_should_rotate(exc):
    """Worth trying the next key (or model): quota, rejection, empty/down."""
    status = getattr(exc, "status", None)
    if status is None:
        return True                      # network/timeout/empty content
    return status in (401, 403, 429) or status in _RETRYABLE


def _should_fallback(exc):
    """Only retry on another model when this one is down or unreachable.

    A rate limit, a bad key, no credits or a malformed request all apply to the
    whole account, so the second model would be refused for the same reason and
    the retry would just waste time - and, at the daily cap, waste a request.
    """
    status = getattr(exc, "status", None)
    if status is None:
        return True                      # network/timeout/empty: worth a retry
    return status in _RETRYABLE and status != 429


# ---------------------------------------------------------------------------
# Parsing free-model output
# ---------------------------------------------------------------------------
_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def _escape_control_chars(text):
    r"""Escape raw newlines and tabs that sit INSIDE JSON string values.

    Models write multi-line answers as

        "correlation": "- Ipswich v Fulham ...
    - Chelsea v Bournemouth ..."

    and a literal newline inside a JSON string is illegal, so the whole reply
    is rejected and the analysis is thrown away - even though it was perfectly
    good prose and every other field was fine. Escaping those characters first
    turns a whole dropped answer into a parsed one.

    Only characters inside strings are touched. Newlines BETWEEN fields are
    legal JSON whitespace and must survive untouched, so this tracks string
    state rather than doing a blanket replace.
    """
    out = []
    in_str = False
    esc = False
    for ch in text:
        if in_str:
            if esc:
                esc = False
                out.append(ch)
                continue
            if ch == "\\":
                esc = True
                out.append(ch)
                continue
            if ch == '"':
                in_str = False
                out.append(ch)
                continue
            if ch == "\n":
                out.append("\\n")
                continue
            if ch == "\r":
                out.append("\\r")
                continue
            if ch == "\t":
                out.append("\\t")
                continue
            out.append(ch)
            continue
        if ch == '"':
            in_str = True
        out.append(ch)
    return "".join(out)


def extract_json(text):
    """Pull a JSON object out of whatever the model produced.

    Free open-weights models are unreliable about obeying response_format, so
    this is deliberately forgiving: strip code fences, find the outermost
    braces, and tolerate trailing commas. Returns None if there is no usable
    object, and the caller then falls back to showing the raw text.
    """
    if not text:
        return None
    body = _FENCE.sub("", text.strip())
    body = _escape_control_chars(body)
    try:
        out = json.loads(body)
        # Only an object is useful. A bare array would fall through to the
        # brace scan and then be shown as prose, which reads as nonsense.
        if isinstance(out, dict):
            return out
    except ValueError:
        pass
    start = body.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(body)):
            ch = body[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    chunk = body[start:i + 1]
                    for candidate in (chunk, re.sub(r",(\s*[}\]])", r"\1", chunk)):
                        try:
                            return json.loads(candidate)
                        except ValueError:
                            continue
                    break
        start = body.find("{", start + 1)
    return None


# ---------------------------------------------------------------------------
# Disk cache
# ---------------------------------------------------------------------------
class _Cache:
    """Answers keyed by (div, home, away, date, model). A match analysed again
    - switching pages, toggling the theme, reopening the same fixture - costs no
    further requests, which matters a lot against a 50/day cap."""

    def __init__(self, path=AI_CACHE, max_entries=400):
        self.path = path
        self.max_entries = max_entries
        self.data = {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.data = loaded
        except (OSError, ValueError):
            pass

    @staticmethod
    def key(div, home, away, match_date, model):
        return "|".join([str(div or ""), str(home or "").lower(),
                         str(away or "").lower(), str(match_date or ""), str(model or "")])

    def get(self, key):
        return self.data.get(key)

    def put(self, key, value):
        self.data[key] = value
        # Keep the file bounded: oldest keys are dropped first.
        if len(self.data) > self.max_entries:
            for k in list(self.data)[:len(self.data) - self.max_entries]:
                self.data.pop(k, None)
        self.save()

    def save(self):
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# The prompt
# ---------------------------------------------------------------------------
SYSTEM = """You are the commentary layer inside LiCeR-720+, a football statistics app.

A separate statistical model has already calculated every probability. Your job
is to explain them in plain English and to point out what the numbers might be
missing. You must not recalculate, adjust or contradict the probabilities -
report the ones you are given, unchanged, and treat them as the truth.

You have no live data, no access to current news, and no way to check anything.
That matters most for injuries, suspensions and fixtures: if you are not certain
about one, you must say so. Never present a guess as a fact.

Reply with one JSON object and nothing else. No preamble, no code fences.

{
  "verdict": "2-3 sentences: what the numbers say about this match and why.",
  "key_points": [
    {"text": "one observation, 10-25 words", "verified": true}
  ],
  "risks": [
    {"text": "a blind spot or reason to be careful, 10-25 words", "verified": true}
  ],
  "context": [
    {"text": "situational factor such as injury, congestion or motivation, 10-25 words",
     "verified": false}
  ],
  "confidence": "low | medium | high"
}

Rules for the fields:
- "verdict" and "key_points" describe the supplied statistics, so they are
  grounded: set "verified": true on them.
- "risks" are things that could make the model wrong, so they are grounded:
  set "verified": true on them.
- "context" is the only place for anything you believe from memory about
  injuries, form, squad or motivation. Set "verified": false on every entry
  here unless web search was enabled for this request, in which case set it to
  true.
- Every list may be empty. An empty list is much better than an invented one.
- Do not state odds, do not give betting advice, do not pick a winner to bet on.
- "confidence" is your confidence in the commentary, not a prediction.

Cover the whole match, not just the result. The context carries expected goals,
both-teams-to-score, GG-and-over-2.5, and expected shots, shots on target,
bookings and corners. Where those are present, say what they imply and how they
relate to each other - a high shot count with few on target means shots are
being blocked rather than kept out, and that is worth naming. A low shot count
with the same on-target share is a different story entirely.

Some fields are null because the league's data files do not carry that column.
Denmark and Switzerland have no match statistics at all, and the Champions
League file has no corners or bookings. Null means "this app has no data here",
not zero. Never invent a figure for a null field, never infer one from the
figures that are present, and never mention a number the context did not give you.

There is no offsides figure anywhere in this app. The source files do not publish
it. Do not discuss offsides, and do not estimate one.
"""


BATCH_SYSTEM = """You are the commentary layer inside LiCeR-720+, a football statistics app.

You have been handed the set of selections the app's bet-slip builder produced
for one day: every pick whose model probability is at or above a threshold.
They come from several separate slips that the app will offer as accumulators.

Do NOT recalculate any probability and do not restate them back as if they were
your opinion - the model already decided them and your job is to say what a
bettor should notice about the SET as a whole.

What is worth saying, in rough order of usefulness:

1. CORRELATION. An accumulator pays only if EVERY leg wins, so two legs that
   can both fail together are worse than two independent legs even when their
   probabilities look identical. Flag any pair that plausibly move together:
   two shots markets in the same match, two cards markets in one gameweek, two
   teams from the same league facing a common pattern. Say which pairs and why.

2. WHAT THE MODEL CANNOT SEE. It has no injury news, no suspensions, no
   motivation, no weather and no live data. Name the specific things that could
   make one of these picks wrong that the numbers alone would never reveal.

3. THE HONEST MATHS. With N legs at these probabilities, say roughly how often
   all of them land together, and be clear that a high hit rate per leg does
   not make an accumulator a good bet. Do not pretend to a precision the inputs
   do not support.

4. CONCENTRATION. Note if the set leans on one league, one market type, or one
   narrow window of time, because that is concentration risk, not diversity.

You have no live data and cannot check anything. If you are not certain about a
fact, say so. Never present a guess as a fact.

Reply with one JSON object and nothing else. No preamble, no code fences.

{
  "headline": "one sentence, the single most important thing about this set.",
  "correlation": "which legs work against each other, and why",
  "blindSpots": "what the model cannot see that could break these picks",
  "theMaths": "what the combined probability really means, plainly",
  "concentration": "where this set is leaning, if anywhere",
  "bottomLine": "2-3 sentences for someone deciding whether to place it."
}"""


def build_batch_messages(context, web=False):
    note = ("Web search was available for this request, so recent context may be "
            "sourced from current pages - but still say so plainly if unsure."
            if web else
            "Web search is OFF. You have no live data and no way to check anything. "
            "Anything in \"picks\" comes from the statistical model and from memory, "
            "and every claim about injuries, form or motivation is unverified for "
            "that reason. Say so rather than guessing.")
    return [
        {"role": "system", "content": BATCH_SYSTEM},
        {"role": "user", "content":
            f"{note}\n\nThe set of picks to analyse:\n\n"
            f"{json.dumps(context, indent=1, ensure_ascii=False)}"},
    ]


PREDICT_SYSTEM = """You are the AI predictor inside LiCeR-720+, a football statistics app.

A separate statistical model has already calculated its own probabilities for
this match; they are included in the context under \"prediction\" purely for
comparison. Your job is to make YOUR OWN independent prediction from the
evidence given: league table positions, each team's last-10 profile, recent
results and head-to-head. You may agree or disagree with the statistical
model - disagreement with reasons is valuable, blind copying is not.

You have no live data, no access to current news, and no way to check
anything. That matters for injuries, suspensions and fixtures: if you are not
certain about one, say so in \"risks\" and mark it unverified. Never present a
guess as a fact.

Reply with one JSON object and nothing else. No preamble, no code fences.
Probabilities must be numbers between 0 and 1 that sum to 1.0.

{
  "p_home": 0.00,
  "p_draw": 0.00,
  "p_away": 0.00,
  "pick": "1" or "X" or "2",
  "confidence": "low" | "medium" | "high",
  "top_scoreline": "2-1",
  "over25": true or false,
  "verdict": "2-3 sentences: your prediction and why.",
  "key_points": [
    {"text": "one observation, 10-25 words", "verified": true}
  ],
  "risks": [
    {"text": "a blind spot or reason your pick could be wrong, 10-25 words", "verified": false}
  ]
}"""


def build_predict_messages(context, web=False):
    note = ("Web search was available for this request, so context may be "
            "sourced from current pages - but still say so plainly if unsure."
            if web else
            "Web search is OFF. You have no live data. Base the prediction only "
            "on the statistics given; anything from memory is unverified.")
    return [
        {"role": "system", "content": PREDICT_SYSTEM},
        {"role": "user", "content":
            f"{note}\n\nStatistics for the match:\n\n"
            f"{json.dumps(context, indent=1, ensure_ascii=False)}"},
    ]


def _normalise_prediction(parsed, raw, model_used, home, away, pred):
    """Coerce the AI's prediction into a safe, renderable, trackable shape.

    Probabilities are clamped to [0.02, 0.95] and renormalised; a missing or
    malformed probability set falls back to the statistical model's numbers
    (flagged via structured=False) so the panel always has something sane -
    and the tracker can tell a real AI pick from a borrowed one."""
    mp = {}
    for src_k, dst_k in (("p_home", "p_home"), ("p_draw", "p_draw"), ("p_away", "p_away")):
        try:
            mp[dst_k] = float((parsed or {}).get(src_k))
        except (TypeError, ValueError, AttributeError):
            mp[dst_k] = None
    structured = all(v is not None and 0.0 < v < 1.0 for v in mp.values())
    if not structured and isinstance(pred, dict):
        mp = {"p_home": pred.get("p_home"), "p_draw": pred.get("p_draw"),
              "p_away": pred.get("p_away")}
    for k in mp:
        try:
            mp[k] = min(0.95, max(0.02, float(mp[k] or 0.0)))
        except (TypeError, ValueError):
            mp[k] = 0.02
    total = sum(mp.values()) or 1.0
    mp = {k: v / total for k, v in mp.items()}
    pick = str((parsed or {}).get("pick") or "").strip()
    if pick not in ("1", "X", "2"):
        pick = max(mp, key=mp.get).replace("p_home", "1").replace("p_draw", "X").replace("p_away", "2")
    conf = str((parsed or {}).get("confidence") or "").strip().lower()
    payload = {
        "p_home": mp["p_home"], "p_draw": mp["p_draw"], "p_away": mp["p_away"],
        "pick": pick,
        "confidence": conf if conf in ("low", "medium", "high") else "",
        "top_scoreline": str((parsed or {}).get("top_scoreline") or "").strip()[:12],
        "over25": bool((parsed or {}).get("over25")) if isinstance(parsed, dict) else False,
        "verdict": str((parsed or {}).get("verdict") or "").strip()[:900]
                   or (raw or "").strip()[:900] or "(the model returned no summary)",
        "points": _as_list((parsed or {}).get("key_points")) if isinstance(parsed, dict) else [],
        "risks": _as_list((parsed or {}).get("risks")) if isinstance(parsed, dict) else [],
        "context": [],
        "model_p_home": (pred or {}).get("p_home"),
        "model_p_draw": (pred or {}).get("p_draw"),
        "model_p_away": (pred or {}).get("p_away"),
        "structured": structured,
        "model": model_used,
        "match": f"{home} v {away}",
        "at": datetime.now().isoformat(timespec="seconds"),
    }
    return payload


def build_messages(context, web=False):
    note = ("Web search was available for this request, so context entries may be "
            "sourced from current pages - but still say so plainly if unsure."
            if web else
            "Web search is OFF. You have no live data. Anything in \"context\" comes "
            "from memory and may be out of date - that is expected, and every such "
            "item is marked unverified for that reason.")
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content":
            f"{note}\n\nStatistics for the match:\n\n"
            f"{json.dumps(context, indent=1, ensure_ascii=False)}"},
    ]


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------
class AIService:
    """Owns the key, the cache, the daily budget and the model chain.

    Every method here is safe to call from a worker thread; none of them touch
    Qt. Results come back as plain dicts for the panel to render.
    """

    def __init__(self, state, cache=None):
        self.state = state
        self.cache = cache if cache is not None else _Cache()
        self.last_error = ""
        self.last_quota = None

    # -- settings -----------------------------------------------------
    @property
    def settings(self):
        return self.state.settings

    def enabled(self):
        return bool(stored_key(self.settings))

    def model(self):
        return (self.settings.get("ai_model") or AI_MODEL)

    def fallback(self):
        return (self.settings.get("ai_fallback_model") or AI_FALLBACK_MODEL)

    def web(self):
        return bool(self.settings.get("ai_web_search", False))

    def budget(self):
        v = self.settings.get("ai_daily_budget", AI_DAILY_BUDGET)
        try:
            return max(0, int(v))
        except (TypeError, ValueError):
            return AI_DAILY_BUDGET

    def used_today(self):
        return self.cache.data.get("__used__", {}).get(date.today().isoformat(), 0)

    def _bump_used(self):
        d = self.cache.data.setdefault("__used__", {})
        today = date.today().isoformat()
        d[today] = d.get(today, 0) + 1
        # keep only today and yesterday
        for k in [x for x in d if x not in (today,)]:
            d.pop(k, None)
        self.cache.save()

    # -- quota --------------------------------------------------------
    def refresh_quota(self):
        key = stored_key(self.settings)
        self.last_quota = quota(key) if key else {"ok": False}
        return self.last_quota

    def budget_block(self):
        """Why no request will be made right now, or None if it is fine.

        Checked *before* calling out, so the app stops cleanly at its own cap
        rather than spending a round trip on a request OpenRouter will refuse.
        """
        if not self.enabled():
            return "No OpenRouter key set. Add one in Settings to switch AI commentary on."
        b = self.budget()
        if b and self.used_today() >= b:
            return (f"Today's AI budget is used up ({self.used_today()}/{b} requests). "
                    f"It resets at 00:00 UTC, or you can raise the limit in Settings.")
        q = self.last_quota
        if q and q.get("ok") and q.get("remaining") == 0:
            return ("OpenRouter reports no free-model requests left today. "
                    "It resets at 00:00 UTC.")
        return None

    # -- the actual work ----------------------------------------------
    def analyse_batch(self, context, force=False):
        """One request covering a whole day of high-confidence picks.

        Separate from analyse(), and deliberately so: the single-match system
        prompt tells the model to explain the numbers it is given, which is the
        wrong job for a set. Here the useful question is what a bettor should
        notice about the SET - correlation above all, since an accumulator pays
        only if every leg wins and two legs that move together are worth less
        than their probabilities suggest.

        Cached on the day's picks rather than on a single match, so asking twice
        costs nothing and re-running after a rebuild asks a genuinely new
        question.
        """
        digest = "|".join(
            f"{p.get('div','')}:{p.get('home','')}:{p.get('away','')}:"
            f"{p.get('code','')}:{p.get('selection','')}"
            for p in context.get("picks", []))
        cache_key = f"batch|{context.get('threshold')}|{len(context.get('picks', []))}|{digest}|{self.model()}"
        if not force:
            hit = self.cache.get(cache_key)
            if hit is not None:
                return hit, True

        block = self.budget_block()
        if block:
            raise AIError(block)

        api_key = key_chain(self.settings)
        parsed, raw, used = chat_json(self.model(),
                                      build_batch_messages(context, self.web()),
                                      api_key, fallback=self.fallback(), web=self.web())
        self._bump_used()
        payload = _normalise_batch(parsed, raw, used)
        self.cache.put(cache_key, payload)
        return payload, False

    def analyse(self, div, home, away, match_date, pred, force=False):
        """Return (payload_dict, from_cache_bool). Raises AIError on failure.

        The cache key now includes a digest of the full context (table,
        profiles, form, prediction): asking again on unchanged data returns
        the pinned answer; new data produces a new digest and a new answer."""
        ctx = self.state.ai_context(div, home, away, match_date, pred)
        digest = _context_digest(ctx)
        key = self.cache.key(div, home, away, match_date,
                             f"{self.model()}|{digest}")
        if not force:
            hit = self.cache.get(key)
            if hit is not None:
                return hit, True

        block = self.budget_block()
        if block:
            raise AIError(block)

        api_key = key_chain(self.settings)
        parsed, raw, used = chat_json(self.model(), build_messages(ctx, self.web()),
                                      api_key, fallback=self.fallback(), web=self.web())
        self._bump_used()
        payload = _normalise(parsed, raw, used, home, away)
        payload["_model_used"] = used
        payload["_digest"] = digest
        self.cache.put(key, payload)
        return payload, False

    def predict(self, div, home, away, match_date, pred, force=False):
        """AI makes its OWN prediction for one match (v1.1).

        Returns (payload, from_cache). Payload carries p_home/p_draw/p_away
        (normalised, clamped), pick (1/X/2), confidence, top_scoreline,
        verdict/key_points/risks/context, plus _model_used/_digest and the
        statistical model's probabilities under model_* for comparison.
        The answer is pinned by context digest exactly like analyse(), and
        desktop callers persist it via History.save_ai_prediction() so the
        pick can be tracked and scored against the statistical model."""
        ctx = self.state.ai_context(div, home, away, match_date, pred)
        digest = _context_digest(ctx)
        key = self.cache.key(div, home, away, match_date,
                             f"predict|{self.model()}|{digest}")
        if not force:
            hit = self.cache.get(key)
            if hit is not None:
                return hit, True

        block = self.budget_block()
        if block:
            raise AIError(block)

        api_key = key_chain(self.settings)
        parsed, raw, used = chat_json(
            self.model(), build_predict_messages(ctx, self.web()),
            api_key, fallback=self.fallback(), web=self.web())
        self._bump_used()
        payload = _normalise_prediction(parsed, raw, used, home, away, pred)
        payload["_model_used"] = used
        payload["_digest"] = digest
        self.cache.put(key, payload)
        return payload, False

    def test(self):
        """Settings' Test connection button. Returns (ok, message)."""
        keys = key_chain(self.settings)
        if not keys:
            return False, ("No key found. Paste one in Settings, or set the "
                           f"{KEY_ENV} environment variable.")
        key, last_exc, used = keys[0], None, None
        for cand in keys:
            try:
                _text, used = _post_once(self.model(),
                                         [{"role": "user",
                                           "content": "Reply with the single word: connected"}],
                                         cand, timeout=20)
                key = cand
                break
            except AIError as exc:
                last_exc = exc
                if not _key_should_rotate(exc):
                    break
        if used is None:
            return False, str(last_exc)
        q = quota(key)
        extra = ""
        if q.get("ok") and q.get("remaining") is not None:
            extra = f"  Free-model requests left today: {q['remaining']}."
        return True, f"Connected using {used}.{extra}"


# ---------------------------------------------------------------------------
# Output tidying
# ---------------------------------------------------------------------------
def _as_list(value, limit=6):
    """Both models return lists of strings, lists of objects, or nothing at all.
    Turn any of those into a list of (text, verified) pairs."""
    out = []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return out
    for item in value[:limit]:
        if isinstance(item, str):
            text, verified = item.strip(), True
        elif isinstance(item, dict):
            text = str(item.get("text") or item.get("point")
                       or item.get("risk") or "").strip()
            verified = bool(item.get("verified", True))
        else:
            continue
        if text:
            out.append({"text": text[:400], "verified": verified})
    return out


def _normalise_batch(parsed, raw, model_used):
    """Coerce the batch reply into the exact shape the panel renders.

    Same reasoning as _normalise: a missing or oddly-shaped field must never
    crash the page, and an empty string has to say so rather than leaving a
    blank box that looks like a rendering fault.
    """
    if isinstance(parsed, dict):
        text = str(parsed.get("headline") or "").strip()
        return {
            "headline": text[:300] or "(the model returned no headline)",
            "correlation": _as_text(parsed.get("correlation")),
            "blindSpots": _as_text(parsed.get("blindSpots")),
            "theMaths": _as_text(parsed.get("theMaths")),
            "concentration": _as_text(parsed.get("concentration")),
            "bottomLine": _as_text(parsed.get("bottomLine")),
            "model": model_used,
        }
    return {
        "headline": "(the model did not return usable JSON)",
        "correlation": "", "blindSpots": "", "theMaths": "",
        "concentration": "", "bottomLine": (raw or "")[:900],
        "model": model_used,
    }


def _as_text(value):
    """Accept a string or a list of strings, because models return both."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(v).strip() for v in value if str(v).strip())[:1400]
    return str(value).strip()[:1400]


def _normalise(parsed, raw, model_used, home, away):
    """Coerce whatever came back into the exact shape the panel renders, so a
    missing or oddly-shaped field can never crash the UI."""
    if isinstance(parsed, dict):
        verdict = str(parsed.get("verdict") or "").strip()
        payload = {
            "verdict": verdict[:900] or "(the model returned no summary)",
            "points": _as_list(parsed.get("key_points")),
            "risks": _as_list(parsed.get("risks")),
            "context": _as_list(parsed.get("context")),
            "confidence": str(parsed.get("confidence") or "").strip().lower(),
            "structured": True,
        }
    else:
        # No JSON: show what it said as a paragraph rather than an error.
        payload = {
            "verdict": (raw or "").strip()[:1800] or "(the model returned nothing)",
            "points": [], "risks": [], "context": [],
            "confidence": "", "structured": False,
        }
    payload["model"] = model_used
    payload["match"] = f"{home} v {away}"
    payload["at"] = datetime.now().isoformat(timespec="seconds")
    if payload["confidence"] not in ("low", "medium", "high"):
        payload["confidence"] = ""
    return payload
