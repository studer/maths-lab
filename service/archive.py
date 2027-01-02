"""Called under the lab mutex. The audit log and snapshots survive every handoff."""

import json
import os
import re
import time
from pathlib import Path

from library import sha, todo


def count(s, k):
    stats = s.setdefault("metrics", {})
    stats[k] = stats.get(k, 0) + 1


def store(s, i, goal, body, diag):
    path = Path("drafts")
    path.mkdir(exist_ok=True)
    heads = s.setdefault("heads", {})
    key = str(i)
    data = json.dumps(
        dict(goal=goal, body=body, diag=diag, parent=heads.get(key), branch=i), sort_keys=True
    )
    h = sha(data)
    tmp = path / (h + ".tmp")
    with tmp.open("w") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path / h)
    heads[key] = h
    if len(body.splitlines()) > 5:
        s.setdefault("substantial", {})[key] = h
    return h


def menu(s, i):
    key = str(i)
    return "Draft IDs: " + str(
        {k: s.get(k, {}).get(key, "")[:16] for k in ("heads", "substantial", "pinned")}
    )


def draft(s, i, text):
    op, _, arg = text.strip().partition(" ")
    key = str(i)
    if op == "save":
        h = s.get("heads", {}).get(key)
        if not h:
            return "No draft"
        s.setdefault("pinned", {})[key] = h
    if op == "restore":
        if not re.fullmatch("[0-9a-f]{16,64}", arg):
            return "Use restore ID"
        matches = list(Path("drafts").glob(arg + "*"))
        if len(matches) != 1:
            return "Unknown or ambiguous ID"
        p = matches[0]
        data = p.read_text()
        if sha(data) != p.name:
            raise ValueError("corrupt draft")
        obj = json.loads(data)
        if obj["branch"] != i:
            return "Wrong branch"
        if blocked(s, i, obj["goal"], obj["body"]):
            return "Repeated dead end. Try a new claim first."
        s["heads"][key] = p.name
        if obj["goal"] == "full":
            s["body" + key] = obj["body"]
            s["diag" + key] = obj["diag"]
        return obj["goal"] + "\n" + obj["body"] + "\n" + obj["diag"]
    return menu(s, i)


def fingerprint(s, i, goal, body):
    return sha(str((i, goal, body, list(s.get("verified", {})))))


def blocked(s, i, goal, body):
    return fingerprint(s, i, goal, body) in s.get("blocked", [])


def failure(s, i, goal, body, diag):
    key = str(i)
    signature = re.sub(r"\d+", "#", diag.split("\n")[0])[:130]
    last = s.get("last" + key)
    sig = [goal, signature, list(s.get("verified", {}))]
    s["last" + key] = sig
    if sig != last:
        return False
    s.pop("last" + key)
    s.setdefault("blocked", []).append(fingerprint(s, i, goal, body))
    s["turn" + key] = s.get("turn" + key, 0) + 1
    count(s, "redirects")
    s["review" + key] = signature
    if i == 2 and "lane2" in s:
        s["lane2"]["reset"] = "blocked inference"
    s["avoid" + key] = goal + ": " + signature
    return True


def assign(s, i, anchor, text):
    if s.get("heads", {}).get(str(i)) != anchor:
        count(s, "stale")
        return False
    task = todo(s, i) or ["full"]
    goal = task[s.get("turn" + str(i), 0) % len(task)]
    s.setdefault("obligations", {})[str(i)] = dict(
        goal=goal, anchor=anchor, note=text[:1500], at=time.time()
    )
    return True


def guidance(s, i):
    key = str(i)
    obligation = s.get("obligations", {}).get(key)
    items = [menu(s, i)]
    if (
        obligation
        and obligation["goal"] not in s.get("verified", {})
        and obligation["anchor"] == s.get("heads", {}).get(key)
    ):
        items.append(
            "Critic obligation for " + obligation["goal"] + " (unverified): " + obligation["note"]
        )
    if s.get("avoid" + key):
        items.append("Change route. Do not repeat " + s["avoid" + key])
        if not todo(s, i):
            from relay import TRACKS

            items.append(
                "New task: isolate one missing fact via "
                + TRACKS[(i // 2 + s["turn" + key]) % len(TRACKS)]
                + ". Record the precise claim in notebook before trying the full theorem again."
            )
    return "\n".join(items)
