"""Run in an isolated directory with real Lean and no inference engine."""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "service"))
os.environ.update(PLAYER="lynn4", CC="2", EFFORT="high")
import supervisor as s
import mission
import relay

if not __debug__:
    raise SystemExit("Enable Python assertions")

graph = s.read(root / "missions/mission-002.json")
profile = mission.parse(graph, timed=True)
assert profile["targets"] == s.read(root / "target.json")
assert profile["token_budget"] is None
assert relay.reserve({"spent": 300000, "pending": {}}, 0, 123, None) == 123
assert mission.parse(["True"], timed=False)["token_budget"] == 300000
assert mission.parse(["True"], timed=True)["milestones"] == {}
for invalid in ([], ["True", "False"], {"target": "True", "tracks": ["a"]},
                {"target": "True", "token_budget": 0}, {"target": "True", "unknown": 1}):
    try:
        mission.parse(invalid, timed=True)
    except ValueError:
        continue
    raise AssertionError("Bad profile accepted")

with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    s.base = Path(tmp)
    s.run = s.base / "mission-smoke"
    data = s.read(root / "missions/arithmetic.json")
    try:
        s.create(s.run.name, 180, {"target": "True", "milestones": {
            "bad": {"statement": "False", "body": "sorry"}}})
    except ValueError as exc:
        assert "Inherited proof rejected" in str(exc), exc
    else:
        raise AssertionError("A placeholder was accepted")
    assert not s.run.exists() and not (s.base / "active").exists()
    s.create(s.run.name, 180, data, paused=True)
    s.state = s.read(s.run / "state")
    s.plan = s.read(s.run / "plan")
    s.wd = s.run / "0"
    s.target, = s.plan["targets"]
    assert s.state["paused"] and not s.state["index"]
    assert s.plan["token_budget"] == 12000
    relay.TRACKS = s.plan["tracks"]
    for n, op in enumerate(["resume", "pause", "resume"]):
        s.save(s.run / "commands" / f"{n}.json", dict(op=op, text=""))
        s.controls()
        s.state = s.read(s.run / "state")
        assert s.state["paused"] == (op == "pause")
    os.chdir(s.wd)
    import judge, lab, engine
    judge.goals = s.read(Path("challenge.json"))
    lab.milestones = {key: spec["statement"] for key, spec in s.plan["milestones"].items()}
    with patch.dict(os.environ, LAB_MODEL=tmp, LAB_DRAFT=tmp):
        _, cmd = engine.launch_command("lynn4")
        assert "--language-only" in cmd and "--mmproj" not in cmd
        assert cmd[cmd.index("--max-cache-disk") + 1] == "64G"
    lab.init(110000, 180, True)
    try:
        assert "base" in relay.library(lab.state)
        assert data["tracks"][1] in relay.opening(lab.state, 2, 0, "")
        assert "verified" in lab.lemma("LEMMA step\nintro n\nomega", 0)
        assert not lab.won.is_set() and not Path("receipt").exists()
        assert "VERIFIED" in lab.check("intro n\nexact two_mul n", 0)
    finally:
        for server in lab.servers:
            server.shutdown()
            server.server_close()
    # Simulate a crash between saving the winning draft and issuing a receipt.
    # Recovery must replay that draft without starting Splash.
    s.root = Path(tmp)
    # Keep the real service tree for version checking while using a private lock.
    with patch.object(s, "stamp", return_value=s.plan["files"]), patch.object(
            engine, "server", side_effect=AssertionError("Unexpected model load")):
        s.serve()
    assert s.read(s.run / "status")["phase"] == "verified"
    for server in lab.servers:
        server.shutdown()
        server.server_close()
    receipt = s.read(Path("receipt"))
    assert s.team.valid_receipt(receipt, s.target, Path("lynn4/full-1.lean").read_bytes())
    assert s.read(s.run / "state")["index"] == 1
    assert not s.team.valid_receipt(receipt, "False", Path("lynn4/full-1.lean").read_bytes())
    print("Mission preflight, controls, milestones and recovery replay passed")
    os.chdir(root)
