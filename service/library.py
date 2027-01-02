"""Trusted, fixed statements. A proof gets a name only after two clean Lean processes."""

import hashlib
import json
import re
import textwrap
import time

import discovery
import judge

spec = {"seeds": {}, "goals": {}}
claims = {}


def milestone_name(key):
    return "milestone_" + key.replace("_", "_u").replace("-", "_d")


def configure(plan):
    global spec
    seeds, goals = {}, {}
    claims.clear()
    for key, item in plan["milestones"].items():
        name = milestone_name(key)
        if name in claims:
            raise ValueError("Conflicting milestone names")
        claims[name] = item["statement"]
        if "body" in item:
            seeds[name] = item
        else:
            goals[name] = item["statement"]
    spec = {"target": plan["targets"][0], "seeds": seeds, "goals": goals}


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def identity():
    import lookup

    return lookup.identity()


def record(name, body, records, tool):
    deps = {k: x["hash"] for k, x in records.items() if re.search(r"\b" + k + r"\b", body)}
    item = dict(statement=claims[name], body=body, dependencies=deps, toolchain=tool)
    item["hash"] = sha(json.dumps(item, sort_keys=True))
    return item


def attach(name, item):
    judge.prelude += (
        "theorem "
        + name
        + " : "
        + item["statement"]
        + " := by\n"
        + textwrap.indent(item["body"], "  ")
        + "\n"
    )


def verify(name, body):
    if judge.rejection(body):
        return False, judge.rejection(body)
    judge.goals[name] = claims[name]
    try:
        ok, d = judge.check(name, body)
        if ok:
            ok, d = judge.check(name, body)
        return ok, d
    finally:
        del judge.goals[name]


def bootstrap(state):
    if judge.goals != {"full": spec["target"]}:
        raise ValueError("Wrong fixed target")
    discovery.register(state)
    judge.prelude = ""
    tool = identity()
    receipts = state.setdefault("verified", {})
    rebuilt = {}
    for name, old in {**spec["seeds"], **receipts}.items():
        if name in spec["seeds"] and old["body"] != spec["seeds"][name]["body"]:
            raise ValueError("Changed seed")
        item = record(name, old["body"], rebuilt, tool)
        if name in receipts and any(old[k] != value for k, value in item.items()):
            raise ValueError("Changed dependency or toolchain " + name)
        ok, d = verify(name, old["body"])
        if not ok:
            raise ValueError("Replay rejected " + name + " " + d[:150])
        item["at"] = old.get("at", time.time())
        if "branch" in old:
            item["branch"] = old["branch"]
        rebuilt[name] = item
        attach(name, item)
    state["verified"] = rebuilt
    return tool


def todo(state, i):
    if name := discovery.focus(state, i):
        return [name]
    return [k for k in spec["goals"] if k not in state.get("verified", {})]


def summary(state, i):
    if not state.get("discovery"):
        import relay

        return relay.library(state)
    lines = ["Verified declarations available directly by name:"]
    lines.extend(k + " : " + x["statement"] for k, x in state["verified"].items())
    for name, claim in spec["goals"].items():
        if name not in state["verified"]:
            lines.append("Optional lean_lemma " + name + " : " + claim)
    return "\n".join(lines + [discovery.guidance(state, i)])
