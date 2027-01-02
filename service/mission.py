"""One trusted Lean target per mission. Profiles contain data, never run state."""
import hashlib
import re
import relay

DEFAULT_TRACKS = ("direct construction and intermediate lemmas",
                  "contradiction and counterexamples", "induction and decomposition")


def statement(value):
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > 16000:
        raise ValueError("Expected a nonempty Lean statement of at most 16000 bytes")
    return value


def parse(data, *, timed):
    if isinstance(data, list):
        if len(data) != 1:
            raise ValueError("Use one target per campaign")
        data = {"target": data[0]}
        if statement(data["target"]).endswith("G.IsNIndepSet 8 s"):
            data["tracks"] = list(relay.GRAPH_TRACKS)
            data["milestones"] = {n: {"statement": relay.milestone(data["target"], n)}
                                  for n in ("6", "7")}
    fields = {"title", "target", "tracks", "milestones", "token_budget", "discovery"}
    if not isinstance(data, dict) or set(data) - fields:
        raise ValueError(f"Use a mission object with fields {sorted(fields)}")
    discover = data.get("discovery", False)
    if type(discover) is not bool:
        raise ValueError("discovery must be true or false")
    target = statement(data.get("target"))
    title = data.get("title", "Lean mission")
    tracks = data.get("tracks", list(DEFAULT_TRACKS))
    if not isinstance(tracks, list) or len(tracks) != 3 or not all(
            isinstance(t, str) and t.strip() and t.isprintable() and len(t) <= 240
            for t in [title, *tracks]) or len(set(tracks)) != 3:
        raise ValueError("Supply a title and three distinct, single-line approaches")
    budget = data.get("token_budget", None if timed else relay.CAP)
    if not (timed and budget is None) and (type(budget) is not int or budget <= 0):
        raise ValueError("Expected a positive token budget or null for a timed mission")
    milestones = data.get("milestones", {})
    if not isinstance(milestones, dict) or len(milestones) > 8:
        raise ValueError("Expected up to eight named milestones")
    max_body = 190000 if discover else 8000
    for name, item in milestones.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", name) or not isinstance(item, dict):
            raise ValueError("Invalid milestone name or entry")
        if set(item) - {"statement", "body"} or statement(item.get("statement")).strip() == target.strip():
            raise ValueError("Milestones require a separate statement and optional tactic body")
        if "body" in item and (not isinstance(item["body"], str) or not item["body"].strip()
                               or len(item["body"]) > max_body):
            raise ValueError(f"Supply up to {max_body} characters of Lean tactics")
    if len(target.encode()) + sum(len((x["statement"] + ("" if discover else x.get("body", ""))).encode())
                                  for x in milestones.values()) > 48000:
        raise ValueError("Shorten the statements and inherited proofs for the worker prompt")
    if sum(len(x.get("body", "").encode()) for x in milestones.values()) > 1_000_000:
        raise ValueError("Shorten the inherited proofs")
    return dict(title=title, discovery=discover, targets=[target], tracks=tracks, milestones=milestones,
                token_budget=budget)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def preflight(profile):
    """Compile all claims and replay supplied tactic bodies before activating a campaign."""
    import judge
    previous = judge.prelude
    judge.prelude = ""
    try:
        return _check_claims(profile)
    finally:
        judge.prelude = previous


def _check_claims(profile):
    import judge, library
    full, = profile["targets"]
    claims = {"target": {"statement": full}}
    claims.update({"lemma-" + k: v for k, v in profile["milestones"].items()})
    inherited = {}
    for key, item in claims.items():
        claim = item["statement"]
        body = item.get("body")
        ok, diag = judge.check_statement(claim, body or "skip")
        if body is None:
            # The deliberate incomplete proof should be the only diagnostic error.
            errors = [line for line in diag.splitlines() if re.search(r": error(?:\[|:)", line)]
            if len(errors) != 1 or "unsolved goals" not in errors[0]:
                raise ValueError(f"Invalid statement for {key}: {diag[:600]}")
        elif not ok:
            raise ValueError(f"Inherited proof rejected for {key}: {diag[:600]}")
        else:
            name = key.removeprefix("lemma-")
            if profile.get("discovery"):
                library.attach(library.milestone_name(name), item)
            inherited[name] = dict(
                statement=claim, body=body, inherited=True, sha=digest(claim),
                target_sha=digest(full), proof_sha=digest(body), branch=-1, sec=0)
    return inherited


def instructions(milestones):
    if not milestones:
        return ""
    lines = ["Only a complete proof of the fixed target counts. Milestones are separate.",
             "Inherited proofs are Lean-checked tactic bodies in the notebook, not named declarations."]
    for name, item in milestones.items():
        if "body" in item:
            lines.append(f"Build on inherited {name}. It is already proved.")
        else:
            lines.append(f"Optional milestone {name}: {item['statement']}\n"
                         f"Submit via notebook with first line LEMMA {name} then the entire tactic body.")
    return "\n" + "\n".join(lines)
