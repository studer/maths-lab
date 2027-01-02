"""A complete model-free discovery cycle. Run after building the Mathlib index."""

import copy
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "service"))
os.environ.update(PLAYER="lynn4", CC="2", EFFORT="high")
import discovery
import mission
import supervisor as supervisor
import team

if not __debug__:
    raise SystemExit("Enable assertions")

with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    supervisor.base = Path(tmp)
    supervisor.run = supervisor.base / "rehearsal-discovery"
    data = json.loads((root / "missions/arithmetic.json").read_text())
    assert not mission.parse(data, timed=False)["discovery"]
    try:
        mission.parse(dict(data, discovery="on"), timed=False)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid toggle accepted")
    data["milestones"]["next-step"] = {
        "statement": "2 * (0 : ℕ) + 1 = 0 + 0 + 1",
        "body": "exact congrArg (· + 1) milestone_base",
    }
    supervisor.create(supervisor.run.name, 300, dict(data, discovery=True))
    plan = supervisor.read(supervisor.run / "plan")
    os.chdir(supervisor.run / "0")
    import judge
    import lab
    import library
    import lookup

    judge.goals = {"full": data["target"]}
    lookup.validate_index()
    assert lookup.query("IsNIndepSet").startswith("SimpleGraph.IsNIndepSet :")
    assert lookup.query("SimpleGraph.CliqueFree").startswith("SimpleGraph.CliqueFree :")
    assert lookup.query("card_union_of_disj nonexistent876").startswith("Matching")
    assert lookup.query("zznotintheindex83").startswith("No matching")
    assert [team.allowed(i, "/conjecture") for i in range(4)] == [False, False, True, False]
    lab.init(110000, 300, True)
    try:
        s = lab.state
        library.configure(plan)
        lab.toolchain = library.bootstrap(s)
        assert "milestone_base" in judge.prelude
        assert "milestone_next_dstep" in judge.prelude
        assert "milestone_base" in s["verified"]["milestone_next_dstep"]["dependencies"]
        diff = r"∀ s t : Finset ℕ, (s \ t).card ≤ s.card"
        assert discovery.eligible(diff) and not discovery.eligible(diff + " #eval 1")
        assert judge.check_statement(
            diff, "intro s t\nexact Finset.card_le_card Finset.sdiff_subset"
        )[0]
        lab.check("intro n", 0)
        draft = s["heads"]["0"]
        lab.auxiliary(0, "/draft", "save")
        lab.auxiliary(0, "/lean_scratch", "sorry")
        assert s["heads"]["0"] == draft and not lab.won.is_set()
        assert "intro n" in lab.auxiliary(0, "/draft", "restore " + draft[:16])

        def propose(statement):
            return lab.auxiliary(
                2, "/conjecture", "Reverse the equality for a rewrite.\n" + statement
            )

        long_prop = "∀ n : ℕ, n = n" + " ∧ n = n" * 195
        assert 1400 < len(long_prop) < discovery.MAX_STATEMENT
        assert discovery.eligible(long_prop)
        too_long = long_prop * 2
        error = propose(too_long)
        assert str(len(too_long)) in error and str(discovery.MAX_STATEMENT) in error
        prop = "∀ n : ℕ, n + n = 2 * n"
        for bad in (
            data["target"],
            prop + "\naxiom bad : False",
            prop + " -- comment",
            prop + " := by sorry",
            "∀ n : ℕ, unknownConstant n",
        ):
            assert not propose(bad).startswith("Queued")
        assert propose(prop).startswith("Queued")
        k = discovery.name_for(prop)
        assert not propose(prop).startswith("Queued")
        attempt = k + "\nintro n\nexact (two_mul n).symm"
        assert lab.auxiliary(0, "/lean_lemma", attempt).startswith("Not an active")
        assert k not in judge.prelude
        assert not discovery.review(s, k, "PURSUE " + k + "0: wrong identifier", time.time())
        revised = copy.deepcopy(s)
        assert discovery.review(revised, k, "REVISE " + k + ": not useful here", time.time())
        assert not discovery.focus(revised, 0)
        assert discovery.review(s, k, "PURSUE " + k + ": test two_mul directly", time.time())
        discovery.register(s)
        assert discovery.focus(s, 0) == k and k not in judge.prelude
        assert not lab.auxiliary(0, "/lean_lemma", k + "\nsorry").startswith("Auxiliary")
        assert lab.auxiliary(0, "/lean_lemma", attempt).startswith("Auxiliary")
        assert k in judge.prelude and not lab.won.is_set() and not Path("receipt").exists()
        assert lab.search(k, 0).startswith(k + " :")
        assert not discovery.review(s, k, "REVISE " + k + ": stale request", time.time())
        saved = json.loads(Path("memory.json").read_text())
        library.bootstrap(saved)
        assert saved["verified"] == s["verified"]
        saved["ideas"][k]["statement"] += " → False"
        try:
            library.bootstrap(saved)
        except ValueError:
            pass
        else:
            raise AssertionError("Changed conjecture accepted")

        # The actual goal is separate. It must survive a fresh independent process.
        assert "VERIFIED" in lab.check("intro n\nexact (" + k + " n).symm", 0)
        assert s["metrics"]["integration_attempts"] == 1
        subprocess.run(
            [sys.executable, "-B", str(root / "service/validate.py"), "lynn4"], check=True
        )
        print("Discovery, handoff, recovery, independent target replay and Mathlib checks passed")
    finally:
        for server in lab.servers:
            server.shutdown()
            server.server_close()
        os.chdir(root)
