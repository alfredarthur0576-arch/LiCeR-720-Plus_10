"""Clear cached AI answers, keeping today's usage counter.

The cache key is (div, home, away, date, model), so answers written by the old
model could never be served to the new one - the change of model already forces
a fresh answer on its own. This is housekeeping: it drops the dead llama-era
entries so the file carries nothing stale.

The one thing NOT cleared is __used__, the count of requests actually made
today. That is the record of what has been spent against the daily budget, and
erasing it would silently hand back budget the app has already consumed.

RESTART THE ENGINE AFTERWARDS - this matters
The running engine holds the cache in memory and rewrites the whole file every
time it stores an answer. Clearing the file while it is running therefore does
nothing lasting: the next analysis writes its in-memory copy straight back over
it. The order has to be clear first, restart second:

    python tools/clear_ai_cache.py
    ... restart the engine ...

This was not obvious and it cost a round trip. The file was cleared, then read
back minutes later still containing a Nemotron-era answer - the engine had put
it straight back.
"""
import collections
import io
import json
import os

P = "ai_cache.json"

with io.open(P, encoding="utf-8") as f:
    cache = json.load(f)

used = cache.get("__used__")
stale = {k: v for k, v in cache.items() if k != "__used__"}

by_model = collections.Counter(
    (v or {}).get("model", "?") for v in stale.values() if isinstance(v, dict)
)

print("cached answers removed :", len(stale))
for model, n in by_model.most_common():
    print("   %-52s %d" % (model, n))

kept = {"__used__": used} if used else {}
with io.open(P, "w", encoding="utf-8") as f:
    json.dump(kept, f, indent=1)

print()
print("kept                   :", json.dumps(kept))
print("  (today's request counter - deliberately NOT reset)")
print("backup                 :", P + ".bak")
print()
print("NOW RESTART THE ENGINE, or it will write its in-memory copy back over this.")