"""Candidate statements are untrusted. Only the ordinary library verifier can add a theorem."""

import hashlib
import re
import time
from collections import Counter

MAX_STATEMENT = 2400


def key(statement):
    return re.sub(r"\s+", "", statement)


def name_for(statement):
    return "claim" + hashlib.sha256(key(statement).encode()).hexdigest()[:12]


def eligible(statement):
    import judge

    if not 8 <= len(statement) <= MAX_STATEMENT or not statement.startswith("∀"):
        return False
    return not judge.rejection(statement) and not re.search(
        r"--|[;@]|#(?!\()|\b(?:by|sorry|admit|True|False|theorem|variable|macro_rules|local|open|syntax|axiom|lab_target)\b",
        statement,
    )


def queue(s, phase):
    return [k for k, c in s.get("ideas", {}).items() if c["phase"] == phase]


def propose(s, text, deadline):
    import judge
    import library

    why, _, raw = text.strip().partition("\n")
    statement = " ".join(raw.split())
    if not 12 <= len(why) <= 1200 or not statement:
        return "Use one line of 12–1200 characters explaining the missing step, then the Lean proposition."
    if len(statement) > MAX_STATEMENT:
        return (f"Proposition has {len(statement)} characters. Limit {MAX_STATEMENT}. "
                "Split the claim or remove redundant hypotheses before resubmitting.")
    if not eligible(statement):
        if reason := judge.rejection(statement):
            return "Rejected proposition. " + reason
        return "Submit only a closed Lean proposition beginning ∀ after the rationale. Omit proof tactics, declarations and comments."
    ideas = s.setdefault("ideas", {})
    k = name_for(statement)
    if k in ideas:
        return "Already proposed: " + k + " " + ideas[k]["phase"]
    if key(statement) in {key(x) for x in [library.spec["target"], *library.claims.values()]}:
        return "Already in library or identical to target. Propose a different intermediate step."
    if queue(s, "pending") or len(queue(s, "active")) >= 2:
        return "Review or proof in progress. Work on an existing claim or full proof."
    # Type-check with a local binding, never as an axiom or an assumption.
    ok, diag = judge.check_statement("True", "let candidate : Prop := (" + statement + ")\ntrivial")
    if time.time() >= deadline:
        return "Closed"
    if not ok:
        return "Fix the proposition and resubmit. " + diag[:1400]
    ideas[k] = dict(statement=statement, why=why, phase="pending", at=time.time(), attempts=0)
    return "Queued " + k + " for critical review. Unverified."


def review(s, k, text, at):
    c = s["ideas"][k]
    if c["phase"] != "pending":
        return False
    match = re.match(r"^(PURSUE|REVISE)\s+" + k + r"\s*[:.,–—-]?\s+(.{8,})", text.strip(), re.S)
    if not match:
        c["misses"] = c.get("misses", 0) + 1
        if c["misses"] < 2:
            return False
        c.update(phase="parked", review="No usable review", reviewed=at)
    else:
        c.update(
            phase="active" if match[1] == "PURSUE" else "revise",
            review=match[2][:1000],
            reviewed=at,
        )
    return True


def register(s):
    import library

    for k, c in s.get("ideas", {}).items():
        if not eligible(c["statement"]) or k != name_for(c["statement"]):
            raise ValueError("Changed conjecture")
        if c["phase"] in ("active", "verified"):
            library.claims[k] = c["statement"]
        if (k in s.get("verified", {})) != (c["phase"] == "verified"):
            raise ValueError("Missing proof record")
    if (
        set(s.get("verified", {}))
        - library.spec["seeds"].keys()
        - library.spec["goals"].keys()
        - set(queue(s, "verified"))
    ):
        raise ValueError("Unregistered proof")


def focus(s, i):
    active = queue(s, "active")
    return active[i // 2] if len(active) > i // 2 else ""


def pending_use(s):
    # Iterate in proof order. Two workers can finish proposals out of order.
    fresh = [k for k in s.get("verified", {}) if k in s.get("ideas", {})]
    return fresh[s.get("batch_end", 0) :]


def record_use(s, body):
    fresh = pending_use(s)
    if not any(re.search(r"\b" + k + r"\b", body) for k in fresh):
        return False
    s["batch_end"] = s.get("batch_end", 0) + len(fresh)
    return True


def guidance(s, i):
    if i == 0 and len(fresh := pending_use(s)) >= 2:
        return (
            "Priority: test the full target now using lean_check. Combine a recent verified "
            "lemma with your current argument. Cite the exact name of at least one of "
            + ", ".join(fresh[-4:])
            + ". Submit even a partial tactic sequence without placeholders. Use Lean's "
            "remaining goal to identify the missing implication for the explorer. "
            "Resume intermediate claims after that test."
        )
    k = focus(s, i)
    recent = list(s.get("ideas", {}).items())[-4:]
    parts = ["Unverified research proposals:"]
    for n, c in recent:
        if c["phase"] != "verified":
            parts.append(
                n + " " + c["phase"] + " " + c["statement"] + "\n" + c.get("review", c["why"])[:400]
            )
    if k:
        c = s["ideas"][k]
        parts.append(
            "Priority: lean_lemma first line "
            + k
            + ", then a tactic body for\n"
            + c["statement"]
            + "\n"
            + c["review"]
        )
        if c.get("attempts"):
            parts.append(
                "Last attempted proof and Lean feedback:\n"
                + c.get("body", "")[-4000:]
                + "\n"
                + c.get("feedback", "")[:1500]
            )
    elif i == 2 and not queue(s, "pending"):
        parts.append(
            "Priority: propose ONE fresh, useful, tractable intermediate proposition now via conjecture. Explain the missing implication it addresses. Avoid renaming previous facts."
        )
    else:
        parts.append(
            "Work on the full target with lean_check. Test how verified claims combine. Record the precise missing inference for the explorer."
        )
    if s.get("pivot" + str(i)):
        parts.append(s["pivot" + str(i)])
    return "\n".join(parts)


def observe(s, i, goal, diag, at):
    # Repeat detection includes nonconsecutive failures and scratch probes.
    sig = re.sub(r"\d+", "#", diag.split("\n")[0])[:140]
    window = s.setdefault("window" + str(i), [])
    window.append([goal, sig, at])
    del window[:-8]


def stagnation(s, i, at):
    key = str(i)
    window = s.get("window" + key, [])
    last = s.get("reset" + key, at)
    events = [(g, d) for g, d, t in window if t >= last]
    if at - last < 100:
        return ""
    if events and max(Counter(events).values()) >= 3:
        return "repeated Lean diagnostic"
    if len(events) >= 6 and len(set(events)) <= 3:
        return "cycling between failures"
    if at - last >= 420 and len(events) >= 4:
        return "no certified progress across attempts"
    if at - last >= 600:
        return "no certified progress for ten minutes"
    return ""


def reset(s, i, at):
    key = str(i)
    s["window" + key] = []
    s["reset" + key] = at
    s.pop("pivot" + key, None)


def redirect(s, i, at, reason):
    k = focus(s, i)
    if i == 0 and len(fresh := pending_use(s)) >= 2:
        # The stalled attempt was aimed at the main theorem. Preserve the paused claim.
        s["batch_end"] = s.get("batch_end", 0) + len(fresh)
        k = ""
    if k:
        c = s["ideas"][k]
        c["phase"] = "parked"
        c["parked"] = at
        c["reason"] = reason
    reset(s, i, at)
    key = str(i)
    s["review" + key] = reason
    s["pivot" + key] = (
        "Stagnation: "
        + reason
        + ". Change the mathematical inference. Seek a smaller intermediate fact or a counterexample to the previous approach."
    )
    if i == 2 and "lane2" in s:
        s["lane2"]["reset"] = reason
    return k
