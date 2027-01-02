# Intermediate conjectures in Maths Lab 2.3

Use discovery when the main theorem seems out of reach in one attempt. The same two workers can build a library of smaller facts. The critic uses the explorer's inference slot for reviews.

## Try it

Follow the [setup instructions](../README.md#set-up-local-inference), including the index build. Run the first test without inference. It uses real Lean processes and scripted proposals.

```sh
python3 -B test_discovery.py
```

For an hour of exploratory work, make a copy of the restricted graph problem with discovery enabled. This example keeps the size-seven proof and the size-eight target. It uses the shared default rehearsal ceiling of 300,000 generated tokens. The first limit reached ends the search.

```sh
python3 - <<'PY'
import json
from pathlib import Path
p = json.loads(Path('missions/mission-002.json').read_text())
p['discovery'] = True
p['token_budget'] = 300000
Path('campaigns').mkdir(exist_ok=True)
with open('campaigns/graph.json', 'x') as out:
    json.dump(p, out)
PY
./service/run check campaigns/graph.json
./service/run create rehearsal-graph 3600 campaigns/graph.json
python3 -Bu watch.py rehearsal-graph
```

Use a fresh campaign name each time. From another terminal in the checkout, use `./service/run progress` for the main target, library, recent proposals and pivots. Use `./service/run control` and enter `archive` for the draft IDs, critic tasks and latest notes. `pause` and `resume` preserve the original deadline.

## How a conjecture becomes a theorem

1. The explorer calls `conjecture` with one line explaining the missing step, then a closed Lean proposition starting with ∀. The lab limits the statement to 2,400 characters, filters commands and placeholders, rejects text duplicates and asks Lean to check that it is a proposition. This gives no proof credit.
2. A fresh critic session can recommend pursuit or return an objection. It cannot add a theorem. The queue holds one proposal in review and up to two active claims. The critic uses the same model and can miss circular reasoning or endorse a trivial fact.
3. The specialist takes the oldest active claim. The explorer can work on a second one. A worker calls `lean_lemma` with the assigned identifier on line one and a tactic body underneath. The statement stays fixed. Two fresh Lean processes must accept the proof and its axiom dependencies before either worker can cite it.
4. A successful lemma enters the shared environment. The next worker handoff contains its name and statement. Only a successful `lean_check` or `lean_edit` against the main target followed by independent replay can produce a campaign receipt.

`lean_scratch` tests a tactic sequence without replacing the full draft. `draft list`, `draft save` and `draft restore ID` work with that worker's snapshots. A restore checks the content hash and branch. A repeated dead end can be reconsidered when the library changes.

The Mathlib index includes definitions, inductive types and theorems from the judge's imports. A query can return an exact signature, candidate names or no match. Candidate names are hints. Request the exact name or test the intended use in Lean.

## When a search stalls

At a request boundary the lab looks for recurring diagnostics, including interleaved failures and scratch attempts, over the last eight observations per worker. After a 100-second grace period, three repeats of the same goal and diagnostic, or six observations cycling among up to three pairs, can trigger a change. Four unsuccessful attempts over seven minutes, or ten minutes without certified progress, can also trigger one. These timers are heuristics. Long useful proofs can still be interrupted.

When two fresh lemmas accumulate, the specialist gets a reminder to try one in the main proof. The explorer can continue in parallel. A reference in a submitted draft records an attempt, even when the draft fails. It earns no proof credit.

The lab records the reason for a stall, parks the current claim if any and changes direction. A stalled return to the main goal preserves the deferred intermediate claim. Drafts and feedback stay on disk. Parked claims are unproved. The regular relay and duplicate checks can also change direction earlier. Inspect the campaign's `0/pivots.jsonl`, `0/proposals.jsonl` and `0/lemmas.jsonl` when diagnosing a run. These files appear as the relevant events occur.

## Reuse a proof

The supervisor rebuilds the named library after a restart. It checks the fixed target, proposal identifiers, body and dependency hashes, toolchain and a fresh Lean replay. Hashes detect accidental changes and cannot authenticate a maliciously edited campaign. Keep the entire campaign private.

To move a result to a different mission, review the statement, hypotheses and proof in `0/memory.json` under `verified`. Copy only its `statement` and `body` into a new trusted profile's `milestones`. Include prerequisites first and change their references in the tactic bodies to the new names. For example, a key `bound` creates `milestone_bound`. An underscore becomes `_u` and a hyphen becomes `_d` in the suffix. The following fragment illustrates the ordering.

```json
{
  "discovery": true,
  "milestones": {
    "base": {"statement": "2 * (0 : ℕ) = 0 + 0", "body": "rfl"},
    "next": {"statement": "2 * (0 : ℕ) + 1 = 0 + 0 + 1", "body": "exact congrArg (· + 1) milestone_base"}
  }
}
```

Supply a separate `target` in the profile. Use up to eight milestones. Discovery accepts up to 190,000 characters per inherited body and one million bytes of proof text in total. Run `./service/run check FILE` before launch. Never import another run's receipt or trust a notebook entry as evidence. Review mathematical relevance and novelty separately.
