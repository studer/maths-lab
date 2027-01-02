import functools
import json
import re
import subprocess

import judge
import verifier as v


def lean(code):
    p = subprocess.run(
        ["/usr/bin/sandbox-exec", "-p", v.profile, str(v.lean), "-j2", "-M4096", "--stdin"],
        input=judge.imports + "open Lean Meta in\nrun_meta do\n" + code,
        text=True,
        capture_output=True,
        env={"LEAN_PATH": v.library},
        cwd="/",
        timeout=600,
    )
    if p.returncode:
        raise RuntimeError((p.stdout + p.stderr)[-460:])
    return p.stdout.splitlines()


valid = re.compile(r"[^\W\d_][\w'.]{1,160}")


@functools.lru_cache(1)
def build_index():
    names = lean("""  for (n, c) in (← getEnv).constants do
    if !n.isInternal then
      match c with
      | .defnInfo _ | .thmInfo _ | .inductInfo _ => IO.println n.toString
      | _ => pure ()
""")
    return {n for n in names if valid.fullmatch(n)}


@functools.lru_cache(256)
def signatures(names):
    assert all(n in index() and valid.fullmatch(n) for n in names)
    lines = lean(
        """  for s in """
        + json.dumps(names, ensure_ascii=False)
        + """ do
    let some c := (← getEnv).find? s.toName | continue
    IO.println (s ++ " : " ++ (← ppExpr c.type).pretty 8000)
"""
    )
    return "\n".join(line[:1400] for line in lines if line.partition(" : ")[0] in names)


@functools.lru_cache(512)
def query(text):
    names = index()
    parts = list(
        dict.fromkeys(s.strip(".") for s in re.findall(r"[\w'.]+", text[:512]) if len(s) > 1)
    )
    exact = []
    for term in parts:
        # Resolve the namespaces that the actual proof opens, preserving exact names.
        for prefix in ("", "SimpleGraph.", "Finset."):
            if prefix + term in names:
                exact.append(prefix + term)
                break
    if exact:
        ans = signatures(tuple(dict.fromkeys(exact[:6])))
        if ans:
            return ans[:5600]
    terms = [s.lower() for s in parts if len(s) >= 3][:5]
    hits = sorted(
        (n for n in names if terms and all(s in n.lower() for s in terms)),
        key=lambda n: (len(n), n),
    )[:10]
    if not hits and terms:
        for term in sorted(terms, key=len, reverse=True):
            hits = sorted((n for n in names if term in n.lower()), key=lambda n: (len(n), n))[:6]
            if hits:
                break
    if not hits and terms:
        # Never suggest an entire namespace just because a guessed name starts with it.
        pieces = {
            w
            for t in terms
            for w in re.split("[._]", t)
            if len(w) >= 3 and w not in ("simplegraph", "finset", "nat", "set")
        }
        if pieces:
            ranked = []
            for n in names:
                low = n.lower()
                score = sum(len(w) for w in pieces if w in low)
                if score and (len(pieces) == 1 or score >= max(map(len, pieces))):
                    ranked.append(
                        (-score, not low.startswith(("simplegraph.", "finset.")), len(n), n)
                    )
            hits = [x[-1] for x in sorted(ranked)[:6]]
    if hits:
        return "Matching declaration names (ask for an exact signature): " + ", ".join(hits)
    return "No matching declaration in the target imports. Try a shorter fragment or test a proof step."


from pathlib import Path

file = Path(__file__).with_name("names.txt")


@functools.lru_cache(1)
def index():
    return set(file.read_text().splitlines())


def identity():
    import hashlib

    return dict(
        imports=hashlib.sha256(judge.imports.encode()).hexdigest(),
        lean=subprocess.check_output([str(v.lean), "--version"], text=True).strip(),
        mathlib=subprocess.check_output(
            ["git", "-C", v.workspace / "packages/mathlib", "rev-parse", "HEAD"], text=True
        ).strip(),
    )


def stamp():
    import hashlib

    return dict(tool=identity(), digest=hashlib.sha256(file.read_bytes()).hexdigest())


def validate_index():
    if (
        not file.is_file()
        or not file.with_suffix(".json").is_file()
        or json.loads(file.with_suffix(".json").read_text()) != stamp()
    ):
        raise ValueError(
            "Missing or stale declaration index. Run python3 -B service/lookup.py before starting."
        )


if __name__ == "__main__":
    names = build_index()
    assert len(names) > 5000 and "Nat.add_comm" in names and "SimpleGraph.IsNIndepSet" in names
    file.write_text("\n".join(sorted(names)))
    file.with_suffix(".json").write_text(json.dumps(stamp()))
    print(len(names))
