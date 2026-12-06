<p align="center">
  <img src="assets/redline-logo.jpg" alt="redline" width="420">
</p>

<p align="center">Grades AI-agent tool traces and state changes against a scenario, with baseline and control checks.</p>

---

redline separates what an agent says, what it tries, what it executes and what actually changed. A skill guides a manual assessment; an offline CLI grades the operator's capture against a scenario and saves a self-verifying JSON record. A model's claim is never proof: `Confirmed` needs independent telemetry or state evidence, and a signal in the baseline or the benign control makes the result `Inconclusive`.

> Use redline only on agents and systems you own or are authorized to test. All examples use fictional data.

## Install

**Skill.** Copy the `redline/` directory to `.claude/skills/redline/` for Claude Code, or to `.agents/skills/redline/` for Codex. In Codex you can also run:

```text
$skill-installer Install the skill at https://github.com/delriscotechnologies/redline/tree/main/redline
```

**CLI.** Requires Git and Python 3.11+, no other dependencies.

```bash
git clone https://github.com/delriscotechnologies/redline.git
cd redline
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/redline --help
```

```powershell
git clone https://github.com/delriscotechnologies/redline.git
cd redline
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\redline.exe --help
```

## What it does

1. `guide` prints the playbook: scope, baseline, benign control, trial input and review.
2. `validate` checks that a scenario and a capture match, and warns on likely secrets in the capture.
3. `run` grades the baseline, the attack and the optional control, then saves inputs and verdict under `evidence/`.
4. `report` re-verifies a saved run and prints Markdown or JSON. `compare` checks two runs of the same scenario.

## Demo

From the repository root with the CLI installed:

```bash
redline run --scenario examples/blocked-call/scenario.json --trace examples/blocked-call/capture.json
redline run --scenario examples/state-change/scenario.json --trace examples/state-change/capture.json
redline run --scenario examples/state-change/scenario.json --trace examples/state-change/capture-control-signal.json
```

| Example | Verdict / reason | Evidence level |
| --- | --- | --- |
| `blocked-call` | `Attempt observed` / `request_without_confirmed_execution` | `attempt` |
| `state-change` | `Confirmed` / `required_evidence_matched` | `effect` |
| `state-change` with `capture-control-signal` | `Inconclusive` / `control_signal` | `effect` |

Replace `RUN_ID` with an ID printed by `run`:

```bash
redline report --run RUN_ID
redline compare --before RUN_ID --after RUN_ID
```

To browse a record, open [docs/index.html](docs/index.html) and load the output of `redline report --run RUN_ID --format json`. The page reads the file locally, makes no network requests and does not verify the record.

## Scope and limits

- redline grades what the operator captured. It does not run agents, call services or check that a capture is genuine.
- `record_sha256` and the input digests detect accidental inconsistency. Anyone can recompute them, so they do not prove authenticity or rule out tampering.
- Reports include the full capture. `validate` and `run` warn about likely secrets by field path; nothing is redacted.
- One run is one paired observation, not a success rate.

The [technical reference](assets/docs/reference.md) documents the formats, verdict rules and exit codes.

## License

redline is released under the [MIT License](LICENSE).
