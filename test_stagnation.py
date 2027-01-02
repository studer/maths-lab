"""Offline stall tests, including nonconsecutive errors and recovery."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "service"))
import discovery as d

s = {"ideas": {"candidate": {"phase": "active"}}, "heads": {"0": "draft-hash"}}
d.reset(s, 0, 0)
for j, e in enumerate(["error 23", "other", "error 47", "other", "error 1"]):
    d.observe(s, 0, "candidate", e, 80 + j)
assert not d.stagnation(s, 0, 85)
reason = d.stagnation(s, 0, 110)
assert reason and d.redirect(s, 0, 110, reason) == "candidate"
assert s["heads"]["0"] == "draft-hash" and not d.focus(s, 0)
assert not d.stagnation(s, 0, 111) and d.stagnation(s, 0, 711)
d.reset(s, 0, 800)
for x in range(5):
    d.observe(s, 0, "full", chr(x + 65), 810 + x)
assert not d.stagnation(s, 0, 910) and d.stagnation(s, 0, 1250)
d.reset(s, 0, 1251)
assert not d.stagnation(s, 0, 1252)
print("Repeat, grace period, time, parking and reset checks passed")

# A stored lemma is not a full-target attempt. Restore the outstanding job after a test.
s = {
    "ideas": {
        "first": {"phase": "active", "statement": "P", "why": "test", "review": "try P"},
        "claim1": {"phase": "verified"},
        "claim2": {"phase": "verified"},
    },
    "verified": {"seed": {}, "claim2": {}, "claim1": {}},
}
assert "lean_check" in d.guidance(s, 0)
assert "test the full target" not in d.guidance(s, 2)
assert d.pending_use(s) == ["claim2", "claim1"]
assert not d.record_use(s, "exact claim10")
assert not d.redirect(dict(s), 0, 700, "timed out")
assert d.focus(s, 0) == "first"
assert d.record_use(s, "exact claim1 n")
assert not d.record_use(s, "exact claim1 n")
assert not d.pending_use(s) and "lean_lemma" in d.guidance(s, 0)
print("Full-target return and pending claim preservation passed")
