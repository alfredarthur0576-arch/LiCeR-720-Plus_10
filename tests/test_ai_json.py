"""Check the JSON recovery added for multi-line model replies.

    python tests/test_ai_json.py

Models routinely write a multi-line answer into a JSON string field:

    "correlation": "- Ipswich v Fulham appears in corners, shots, bookings.
    - Chelsea v Bournemouth has both shots and bookings."

A literal newline inside a JSON string is illegal, so json.loads rejects the
whole reply and a perfectly good analysis is thrown away. _escape_control_chars
exists to fix that, and the cases below are the ones that could plausibly break
it - a blanket replace would mangle every one of them.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer.ai import _escape_control_chars, extract_json

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


print("\n== the case that actually happened ==")
MULTILINE = json.dumps({"headline": "Low."})[:-1] + ', "correlation": "- Ipswich v Fulham '\
    'in corners, shots, bookings.\n- Chelsea v Bournemouth has shots and bookings."}'
check("a reply with raw newlines inside a value is recovered",
      bool(extract_json(MULTILINE)))
got = extract_json(MULTILINE)
if got:
    check("and the multi-line value survives intact",
          "\n" in got.get("correlation", ""), repr(got.get("correlation")))
    check("and the fields around it are untouched",
          got.get("headline") == "Low.", got)

print("\n== what a blanket replace would break ==")
check("whitespace BETWEEN fields survives",
      (extract_json('{"a": 1,\n  "b": 2}') or {}).get("b") == 2)
check("an escaped quote still closes its string",
      (extract_json('{"a": "he said \\"hi\\"", "b": 7}') or {}).get("b") == 7)
check("a backslash at the end of a value is not doubled up",
      (extract_json('{"a": "C:\\\\path", "b": 9}') or {}).get("b") == 9)
check("tabs inside a value are escaped, not left raw",
      bool(extract_json('{"a": "one\ttwo"}')))
check("a proper \\n escape in the source still decodes to a real newline",
      (extract_json('{"a": "one\\ntwo"}') or {}).get("a") == "one\ntwo",
      repr((extract_json('{"a": "one\\ntwo"}') or {}).get("a")))

print("\n== it still refuses things it should ==")
check("prose with no JSON is still refused", extract_json("just words") is None)
check("a bare array is still refused", extract_json("[1, 2, 3]") is None)
check("empty text is still refused", extract_json("") is None)
check("None is still refused", extract_json(None) is None)

print("\n== the escaping helper on its own ==")
check("it leaves a well-formed string alone",
      _escape_control_chars('{"a": 1}') == '{"a": 1}')
check("it turns a raw newline into an escape, not a deletion",
      _escape_control_chars('"x\ny"') == '"x\\ny"')

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print("ALL PASS")