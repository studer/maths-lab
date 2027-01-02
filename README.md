<div align="center">

<img src="docs/cover.svg" alt="Maths Lab" width="100%">

**Run a Lean 4 proof search with two AI agents on one Apple silicon Mac.**

[Quick start](#start-with-a-model-free-test) · [Run Mission 002](#reproduce-mission-002) · [Write a mission](#write-your-own-mission) · [Operate and recover](#operate-and-recover) · [Licence](#licence-and-data)

</div>

Give Maths Lab a mathematical statement and a time limit. You can also supply a proof to build on. Two Maki sessions share a notebook. One repairs the current proof using Lean’s feedback while the other explores alternative approaches.

Lean checks each submission. When a proof passes, an independent process replays it in a fresh Lean session before the lab issues a receipt. Checkpoints let you resume an interrupted search.

The included [Mission 002 profile](missions/mission-002.json) starts with a proof that seven vertices can be chosen with no edges between them. The goal is to prove that eight can always be chosen under the same conditions. [Explore the related experiments](https://studer.github.io/lean-benchmarks/?problem=151#results) or [inspect the benchmark data](https://github.com/studer/lean-benchmarks).

## Maths Lab 2.3

Set `"discovery": true` in a mission profile to let the lab propose and prove intermediate results. The [discovery guide](docs/discovery.md) walks through a run, including how to carry verified lemmas into another campaign. Existing profiles keep their original milestone workflow.

## How Hybrid works

| Role | What it does |
| --- | --- |
| Specialist | Keeps the main proof, edits failing lines and uses Lean's diagnostics. |
| Explorer | Tries two other approaches. On a stall it saves the current draft and diagnostic, then switches tracks with a fresh context. |
| Critic | Borrows the explorer's slot for a review. Looks for missing implications and counterexamples. Its advice goes into the shared notebook. |
| Operator | Reads the notebook in an interactive Maki chat. Use the control terminal to give either worker guidance. |
| Verifier | Checks the fixed statement, tactic restrictions and axiom dependencies. Replays a successful submission in a fresh Lean process. |

The critic can be called on stalls, periodically or by the operator. All model roles share one inference server with two concurrent requests. Notes and critiques are suggestions. An inherited proof or an auxiliary lemma earns no credit for the full target.

## Start with a model-free test

Use a fresh checkout, a dedicated macOS account and trusted inputs. The lab uses Apple's `sandbox-exec`. It has been exercised with Homebrew Python 3.15, Lean 4.33.1 and the Mathlib revision pinned in [lakefile.toml](lakefile.toml). Install Git, Python 3.11+ and [elan](https://github.com/leanprover/elan) first. Keep Python assertions enabled.

```sh
git clone https://github.com/studer/maths-lab.git
cd maths-lab
export PATH="/opt/homebrew/bin:$HOME/.elan/bin:$PATH"
python3 -B test_controls.py
python3 -B test_relay.py
python3 -B test_gateway.py
python3 -B test_stagnation.py
lake update
lake exe cache get
ln -s "$(lean --print-prefix)" .lake/toolchain
./service/run check missions/arithmetic.json
python3 -B test_mission.py
```

The last test uses a temporary campaign and real Lean. It checks an inherited base case, verifies a new milestone, simulates interruption after a complete draft was saved, and requires a matching receipt on recovery. No model weights or Maki plugins are required. The gateway uses temporary loopback ports.

For additional checks, run `python3 -B test_lean.py` and `python3 -B test_repairs.py`. The first also verifies that the size-seven proof fails against the size-eight goal. The second tests a targeted repair on a multiline theorem.

## Set up local inference

Mission 002 ran on an M5 Max with 64 GB of unified memory. This is a reference configuration, not a minimum specification.

| Component | Mission 002 setting |
| --- | --- |
| Agent | [Maki](https://github.com/tontinton/maki) 0.8.3 at `/opt/homebrew/bin/maki` |
| Engine | [Splash 1.9.3](https://github.com/incoai/splash/releases/tag/1.9.3), text only, offline, loopback port 18080 |
| Model | [EfficientThink Q4_LynnStyle GGUF](https://huggingface.co/nerkyor/Muse-Glimmer-1.5-30B-Coder393-EfficientThink) |
| Draft | [Muse Glimmer 1.5 30B assistant](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-assistant/tree/f8417c127ef82fd30337acd210ea2a89c9f9f65c) |
| Inference | High effort, 256K context, automatic activations, INT8 KV cache, two request slots |
| Storage | Persistent SSD cache up to 64 GiB per campaign. The supervisor pauses below 60 GiB free or under critical memory pressure. |

Install the model and draft separately under their respective licences. Set the absolute paths in the terminal that will launch or restart the watchdog. The model path is a file. The draft path is a directory containing `config.json` and `model.safetensors`. No vision projector is needed.

```sh
export LAB_MODEL="/absolute/path/to/Muse-Glimmer-1.5-30B-Coder393-EfficientThink-Q4_LynnStyle.gguf"
export LAB_DRAFT="/absolute/path/to/assistant"
python3 -B service/lookup.py
HOME="$PWD/staging/home" XDG_CONFIG_HOME="$PWD/staging/home/.config" maki
```

Building the Mathlib declaration index can take several minutes. Rebuild it after changing Lean, Mathlib or imports. Run `python3 -B test_discovery.py` after indexing for a model-free test of named proof reuse, critic decisions, restart checks and independent verification.

Inspect the pinned plugin sources in [the operator configuration](staging/home/.config/maki/init.lua) and [the worker configuration](staging/worker-config/maki/init.lua). Approve Checkpoint, Goal and Sidebar in the dedicated Maki home only if you trust those revisions, then exit. The supervisor checks each role's tools at startup. Only the specialist and explorer can submit proofs.

Stop competing inference servers yourself. The launcher checks ports 8000, 8001, 8002 and 18080. For a quick first run, use a ten-minute rehearsal with a 12,000-token cap.

```sh
./service/run create rehearsal-first 600 missions/arithmetic.json
python3 -Bu watch.py rehearsal-first
```

Use a new name for each campaign. Only one campaign can be active in a checkout. Let the rehearsal finish or stop it from the control terminal before proceeding.

## Reproduce Mission 002

[The profile](missions/mission-002.json) describes a **restricted case of Erdős #151**. For a triangle-free graph on 28 vertices with degrees six or seven, assume an even number of at least twelve degree-seven vertices. The goal is an independent set of eight. The inherited result constructs a set of **seven** from a degree-seven vertex's neighbourhood. The profile includes its tactic body. It makes no claim of a size-eight proof or a solution to the full conjecture.

```sh
./service/run check missions/mission-002.json
./service/run create mission-002 172800 missions/mission-002.json --paused
python3 -Bu watch.py mission-002
```

Open another terminal in this checkout and run `./service/run control`. Type `archive` to inspect the replayed milestone, then `resume` to load the model. The 48-hour clock starts after model and worker setup. The mission ends on independent verification, expiry or a manual stop. The watchdog has an outer wall limit of the requested duration plus two minutes from launch, so resume promptly. To launch immediately, omit `--paused`.

## Write your own mission

Copy [the arithmetic example](missions/arithmetic.json) or start with the following JSON in `missions/my-problem.json`. One file defines one target.

```json
{
  "title": "A sum of consecutive naturals",
  "target": "∀ n : ℕ, n + (n + 1) = 2 * n + 1",
  "tracks": ["rewrite the sum", "induction on n", "linear arithmetic"],
  "milestones": {
    "base": { "statement": "(0 : ℕ) + (0 + 1) = 2 * 0 + 1", "body": "rfl" },
    "double": { "statement": "∀ n : ℕ, n + n = 2 * n" }
  }
}
```

- **Target** is the Lean proposition following the theorem's colon. Omit imports, declaration names and `:= by`. See [the judge](service/judge.py) and [import environment](service/verifier.py). For extra imports, update that environment and rebuild the index before creating a fresh campaign.
- **Tracks** are optional. The first is the specialist's focus, the other two alternate on the explorer. Omit the field for general defaults.
- **Milestones** are optional. A supplied `body` contains Lean tactics after `by`, with line breaks encoded as `\n`. Creation replays it against its own statement. Without a body the workers can submit `LEMMA double` on the first line of a notebook entry, followed by the full tactic body. By default the notebook shares proof text. Discovery mode also makes verified results available by name.
- **Budget** is in seconds, from 60 to 604800. A `mission-` run has no aggregate token ceiling unless you set a positive integer `token_budget`. Individual requests and context still have limits. Rehearsals and scored `test-` campaigns default to 300,000 shared generated tokens. Cancelled streams can consume their reserved allowance. Scored runs disable coaching and operator inference.

```sh
./service/run check missions/my-problem.json
./service/run create mission-sums 3600 missions/my-problem.json
python3 -Bu watch.py mission-sums
```

The check compiles the statements and replays any supplied proofs before you spend inference time. Creation snapshots the profile into the campaign. Editing the original file later has no effect on that run. The older single-statement arrays in `example.json` and `target.json` still work.

## Operate and recover

Keep the watchdog in a persistent terminal on the host. For remote use, open three terminals or Rex tabs in the **same checkout**. Rex is optional. No external inference endpoint is required.

| Tab | Command | Purpose |
| --- | --- | --- |
| Progress | `./service/run progress` | Read-only heartbeat, time left, workers, milestones, token usage and Lean feedback |
| Maki | `./service/run operator` | Discuss the notebook while the model is loaded |
| Control | `./service/run control` | Send commands and wait for acknowledgement |

In Control, use `status`, `archive`, `pause`, `resume`, `review`, `rotate explorer`, `hint specialist TEXT`, `hint explorer TEXT` or `stop`. A pause after startup consumes wall time. Stop is terminal. Reopen these tabs when changing campaigns.

The watchdog allows up to 18 supervisor launches. After three recorded faults the supervisor pauses for inspection. If the watchdog exits unexpectedly, check for surviving processes and inspect `campaigns/NAME/events.jsonl`. Restore the same code, plugins and model paths, then rerun `python3 -Bu watch.py NAME` within the original deadline. Do not recreate the campaign. This is process recovery. Automatic restart after a host reboot is outside the package.

### Check a result

The full proof is saved under `campaigns/NAME/0/lynn4/full-1.lean`. Only a successful independent replay produces `campaigns/NAME/0/receipt`, which binds the target and proof hashes. Check the statement against your intended problem before reporting a result. To replay a saved proof again with the pinned toolchain, start at the checkout root and replace NAME with your campaign name.

```sh
(cd campaigns/NAME/0 && python3 -B ../../../service/validate.py lynn4)
```

### Privacy and limits

Treat statements, plugin code and imports as trusted code. The host checks tactics and axiom dependencies and limits the Lean process. Run in an isolated account. Generated configurations contain credentials. Keep campaigns, plugin approvals, your Maki home, caches and logs private. To share a result, review and export only the theorem and its proof. Use a separate checkout for older campaigns whose code stamps differ.

The benchmark links describe historical experiments. Replaying a proof establishes the Lean statement. It does not establish novelty or a speed advantage over simpler searches.

## Repairing a proof

Each researcher edits its own most recent tactic body. On failure the lab shows a short numbered excerpt, the diagnostic and a suggested range. Lines start at 1 in the stored tactic body and exclude the imports and theorem statement. A header-level open goal can point to the end of the draft as a place to continue. The range is a suggestion, never proof credit.

For a local correction, send a single inclusive range to `lean_edit`, followed by unnumbered replacement lines. The first replacement line inherits the original indentation.

```text
REPLACE 3 3
exact h
```

Use `lean_check` for a new approach. A failed edit becomes the current draft if submitted to Lean. An invalid range leaves it unchanged. If a previous draft reached Lean, blocked submissions leave that draft editable. To check an intermediate state, submit the prefix alone. Use the notebook for ordinary milestones and `lean_lemma` for discovery claims. The saved checks contain the raw diagnostic and an `edit` flag for each new attempt. The verifier and independent replay remain mandatory.

## Licence and data

The [BSD 3-Clause licence](LICENSE) covers the original code and documentation in this repository. Data, including mission inputs, mathematical statements and benchmark results, are outside this grant. Third-party software, models and other third-party material remain under their respective licences.

---

[Théo Studer](https://studer.github.io/) · [All projects](https://studer.github.io/#projects) · [Lean Benchmarks](https://studer.github.io/lean-benchmarks/)
