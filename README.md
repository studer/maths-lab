# Maths Lab

A local proof search framework for Apple silicon. Two Maki sessions work on one fixed Lean statement. A specialist keeps repairing a promising proof. An explorer can restart with a fresh context and switch approaches. A critic periodically borrows the explorer slot. Only an independent Lean replay can mark the target verified.

[Local benchmark data](https://github.com/studer/lean-benchmarks) · [Interactive results](https://studer.github.io/lean-benchmarks/)

## What you get

This is the hybrid research prototype, packaged from the 2.1 experiment. It includes the Maki tool bridge, two worker roles, an operator session, scheduled critique, checkpoints, a bounded watchdog, shared notes and the Lean judge. Its exploration prompts and optional size-6 and size-7 milestones are tailored to the supplied graph problem. The milestones are auxiliary. Only size 8 solves the fixed target. The experiment does not demonstrate that the hybrid beats simpler parallel search.

## Run the offline tests

Use Python 3.11 or later, with assertions enabled. The gateway test opens temporary loopback ports and mocks generation and Lean.

```sh
python3 -B test_controls.py
python3 -B test_relay.py
python3 -B test_gateway.py
```

## Set up Lean

The host needs macOS, Apple silicon, sandbox-exec, Git, elan, and Homebrew Python. Run from a dedicated checkout with no sensitive files. The judge uses the pinned Lean 4.33.1 and Mathlib revision in lean-toolchain and lakefile.toml. Run these once in a fresh checkout.

```sh
lake update
lake exe cache get
ln -s "$(lean --print-prefix)" .lake/toolchain
python3 -B test_lean.py
python3 -B test_repairs.py
python3 -B service/lookup.py
```

This prepares the declaration index. The smoke test checks that Lean rejects incomplete proofs and placeholders before accepting a positive control. The repair test feeds a bad proof to the gateway, checks the line number against a multiline goal, applies a one-line correction and independently replays the result. It needs no inference server.

## Run the agent

The original machine had an M5 Max and 64 GB. Use Maki 0.8.3 at /opt/homebrew/bin/maki and Splash 1.9.2. The launcher expects the following local assets. Obtain them under their respective licences. The repository contains no weights.

- LAB_MODEL points to the Q4_LynnStyle GGUF from [EfficientThink](https://huggingface.co/nerkyor/Muse-Glimmer-1.5-30B-Coder393-EfficientThink).
- LAB_DRAFT points to the folder with config.json and model.safetensors from the [Muse assistant](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-assistant/tree/f8417c127ef82fd30337acd210ea2a89c9f9f65c).
- LAB_MMPROJ points to mmproj-Muse-Glimmer-1.5-30B-BF16.gguf from [Unsloth](https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF).

Export absolute paths in your shell. Before the first run, inspect the pinned Checkpoint, Sidebar and Goal plugin URLs and revisions in staging/home/.config/maki/init.lua. Open Maki with its dedicated home and approve those plugins interactively if you trust them. Exit Maki when setup is complete. Worker sessions enable only the checkpoint plugin and the proof tools.

```sh
export LAB_MODEL=/absolute/path/to/model.gguf
export LAB_DRAFT=/absolute/path/to/assistant
export LAB_MMPROJ=/absolute/path/to/mmproj.gguf
HOME="$PWD/staging/home" XDG_CONFIG_HOME="$PWD/staging/home/.config" maki
./service/run create rehearsal-demo 600 "$PWD/example.json"
python3 -Bu watch.py rehearsal-demo
```

The example asks Lean to check addition by zero. Start a new run only after the previous one reaches a terminal state. For the restricted graph experiment, use a fresh name and the supplied target.

```sh
./service/run create test-graph 3600 "$PWD/target.json"
python3 -Bu watch.py test-graph
```

The hybrid shares 300,000 generated tokens across roles. Cancelled requests can consume their reserved allowance. The timer starts after model setup. The supervisor pauses under critical memory pressure or below 60 GiB free. Free port 18080 and stop any competing inference services yourself before launching.

## Observe and recover

Run ./service/run progress in a second terminal. In a third, ./service/run control accepts status, archive, pause, resume and stop. During rehearsal, try hint explorer TEXT, rotate explorer or review. Scored names beginning with test- block coaching and operator inference. Use ./service/run operator for a live rehearsal conversation. Pause does not extend the deadline.

Each campaign under campaigns/ has a plan, atomic state, status, events and numbered working directories. If the watchdog exits unexpectedly, first check for surviving workers. Restart watch.py with the same name and unchanged code to resume within the original deadline. Preserve the full directory privately. A successful run writes a receipt with target and proof digests after replay. Inspect the final Lean source and statement before reporting any result.

## Limits

The wrapper checks tactics, axiom dependencies and the fixed statement. It cannot establish that the mathematical formalisation captures the intended informal conjecture. Use only trusted statements, imports and plugins. Run in an isolated account. The local process restrictions are one precaution and do not provide a hardened sandbox for arbitrary hostile code. Generated configurations contain ephemeral credentials. Never publish campaign folders, logs, plugin approvals or your Maki home.

The public package separates machine-specific dependencies from the original runner. The offline tests and Lean preflight are separate from a complete fresh-machine model run. The older model comparison used a different runner. Its times are historical observations, not performance guarantees for this framework.


## Repairing a proof

Each researcher edits its own most recent tactic body. On failure the lab shows a short numbered excerpt, the diagnostic and a suggested range. Lines start at 1 in the stored tactic body and exclude the imports and theorem statement. A header-level open goal can point to the end of the draft as a place to continue. The range is a suggestion, never proof credit.

For a local correction, send a single inclusive range to `lean_edit`, followed by unnumbered replacement lines. The first replacement line inherits the original indentation.

```text
REPLACE 3 3
exact h
```

Use `lean_check` for a new approach. A failed edit becomes the current draft if submitted to Lean. An invalid range leaves it unchanged. If a previous draft reached Lean, blocked submissions leave that draft editable. To check an intermediate state, submit the prefix alone. Milestones still go through the notebook in full. The saved checks contain the raw diagnostic and an `edit` flag for each new attempt. The verifier and independent replay remain mandatory.
