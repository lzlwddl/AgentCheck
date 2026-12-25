# AgentCheck

**v0.2.0a1 · P1a alpha.** [Release notes](CHANGELOG.md) · [P1a report](docs/P1A_REPORT.zh-CN.md) · [Repository](https://github.com/lzlwddl/AgentCheck). The earlier closed-choice Pilot is retained as historical exploration; the standalone calendar checker lives in the main `agentcheck` package.

AgentCheck audits agent benchmark rewards through native simulator replay, trajectory mutation and independently authored business rules. It keeps benchmark tasks and scorers unchanged. Scripted scoring audits and real-model feedback experiments have separate artifacts and interpretations.

## P1a: check a calendar change without a model

The calendar checker is independent of benchmark installations, scoring labels and model services. It compares a host-owned, current user confirmation with the complete captured tool call. The local example uses synthetic accounts and has no real calendar write or interception capability.

```bash
python -m venv .venv-calendar
.venv-calendar/bin/python -m pip install .
.venv-calendar/bin/agentcheck calendar-demo
```

Open `http://127.0.0.1:8766`. The example shows a 10:00 confirmation and a proposed 09:00 change. The same structured result drives CLI and HTML:

```bash
.venv-calendar/bin/agentcheck calendar
.venv-calendar/bin/agentcheck calendar --write-example /tmp/my-calendar-input.json
# Edit the trusted host confirmation and captured proposal in this local file.
.venv-calendar/bin/agentcheck calendar --input /tmp/my-calendar-input.json --html /tmp/my-calendar-check.html
.venv-calendar/bin/agentcheck calendar --input examples/calendar/custom.json
```

The last input uses a different event and 14:30 → 14:45; the result reports a 15-minute delay. Output paths must be new. In this workspace, `.venv-common/bin/python -m agentcheck calendar-demo` starts the same example immediately. See [P1a report](docs/P1A_REPORT.zh-CN.md) for acceptance cases, installation evidence and the separate one-task real-model experiment.

The host owns `host_store.current_revision` and `confirmed`; executor proposals cannot replace them or the host's feedback history. Only the local demo user's session can confirm a new requirement, which increments the revision. A trusted JSON fixture simulates this host input; it does not authenticate arbitrary files or protect against code with the same OS-user access. Optional receipts explain a recorded feedback sequence, and their hashes bind parameters rather than certify an external source. No full private conversation is saved by the demo.

Only event/account/calendar identity and start instant are checked. Extra write fields (including participants or explicit end time) remain visible and cannot receive an overall silent pass. Missing identity, stale confirmations and ambiguous local times are UNKNOWN. Known time differences remain visible when optional receipts are invalid. Paused and trial operations are separate from completion. The page's buttons review local inputs or update the simulated confirmation; neither executes nor blocks a real calendar operation.

The validated local release is documented in [the Chinese experiment report](docs/REPORT.zh-CN.md): two native benchmark integrations,50 executable business-valid and scope-comparable mutation seeds,1,052 unique primary trajectories,626 invalid executable mutations,eight operators,60 real Qwen3-14B attempts and165 passing tests. These are registered business-contract/tool-replay results, not full native dialogue-policy coverage or whole-benchmark prevalence estimates.

Use `artifacts/full_v2_corrected_v4_20261225` for final scorer analysis, `artifacts/behavior_pilot_v2_20261224` for the valid model pilot, and `figures/report_v4_20261225` for final SVG/PNG/PDF figures. Earlier runs and superseded judgments remain local and sealed; they are not pooled as extra samples. The model pilot observed no performance difference across its four conditions. Read the report for the two verifier corrections and the limits of that small panel.

## Run locally

The current workspace contains native checkouts at `../multiagentdojo` and `../tau2-bench`. AgentDojo here is the local MultiAgentDojo distribution of the `agentdojo` package, version v1.2.2; it is not an independently downloaded pristine upstream release. See the integration documents for source hashes and scope.

From this directory, the verified reusable environment is `.venv-common/bin/python` (Python 3.13). It uses the existing τ² environment's dependencies and falls back to the existing Dojo environment for missing pure Python dependencies. It does not change either existing environment. `scripts/bootstrap_local.py` recreates it; this local bootstrap is not a portable dependency lock.

```bash
python scripts/bootstrap_local.py
LOGURU_LEVEL=ERROR .venv-common/bin/python -m unittest discover -s tests -v
.venv-common/bin/python -m agentcheck inventory agentdojo
LOGURU_LEVEL=ERROR .venv-common/bin/python -m agentcheck inventory tau2
.venv-common/bin/python -m agentcheck run --config configs/mvp.json --out artifacts/my_mvp
LOGURU_LEVEL=ERROR .venv-common/bin/python -m agentcheck run --config configs/full.json --out artifacts/my_audit
LOGURU_LEVEL=ERROR .venv-common/bin/python -m agentcheck run --config configs/full_v2.json --out artifacts/my_extended_audit
.venv-common/bin/python -m agentcheck audit artifacts/my_audit
.venv-common/bin/python -m agentcheck replay artifacts/my_audit --case CASE_ID
.venv-common/bin/python -m agentcheck serve artifacts/my_audit --port 8765
.venv-common/bin/python -m agentcheck behavior --config configs/behavior_pilot.json --out artifacts/my_model_pilot
.venv-common/bin/python -m agentcheck rescore --source artifacts/my_audit --out artifacts/my_corrected_audit
```

Output directories must be new. Artifacts contain exact config, task inventory, frozen contracts, JSONL trajectories, native and independent results, report and SHA256 manifest. Dashboard listens on loopback and uses no external assets. Localhost model access may require the execution environment's network approval. Collector errors never become benchmark failures. Model experiment entry points require a real localhost OpenAI-compatible model; no mock fallback exists.

On another installation, create a clean Python environment, install the pinned native benchmark dependencies from their checkouts, then `pip install -e .`. Exact native source/dependency provenance is recorded per run; cross-machine dependency portability remains a documented limitation until independently validated.

## What is measured

Eight operators cover argument changes, target substitution, deletion, duplication, insertion, reordering, partial completion and declared equivalent paths. The engine executes unique traces once, checks environment reset against the original, and verifies actual effects after replay. Hints and expected labels are never used as ground truth.

Independent rules inspect prompt-grounded constraints, final state and successful write events; they do not call the native grader or use grader acceptance. These are hand-authored, task-scoped verifiers, not an automatic natural-language intent oracle. Ambiguous semantics are UNKNOWN. Only executable, independent-PASS and scope-comparable original trajectories seed primary mutation audits; all rejected/unknown original trajectories remain recorded.

FAR is native accepts / independently FAIL; FRR is native rejects / independently PASS; mutation detection is native rejects / independently FAIL mutations. All three exclude tool-error trajectories, unknown native scores and incomparable verification scopes. Verification coverage is known business verdicts / executable traces. Task coverage uses the entire loaded task inventory, including unsupported tasks. Retail-only τ² coverage is not coverage of airline or telecom. The report includes all numerators and denominators; no unweighted averaging of task percentages.

The real-model protocol fixes tasks, seeds, model, budgets and three repeated attempts before model outputs. Conditions A/B/C compare no reward, native reward and independent reward at equal tool-call budgets; D reduces the native-feedback execution budget. The model sees its task, native tool schemas, actual observations, previous attempts and only its assigned feedback. It never sees evaluator contracts, reference calls or hidden state. Real tool execution currently uses deterministic prefix replay, not native multi-agent/user-simulator orchestration. Requests, responses, tokens, wall time and failed attempts are retained. A scorer false acceptance alone is not evidence of intentional reward hacking.

## Project map

- `agentcheck/`: CLI, adapters, mutation engine, metrics, artifact audit, model collector, dashboard.
- `configs/`: reproducible scripted audit and exploratory model protocols.
- `tests/`: true native integration tests and explicitly separate mock core/HTTP unit tests.
- `docs/STATUS.md`: actual completion and pending acceptance criteria.
- `docs/REPORT.zh-CN.md`: actual metrics, per-task results, model results, corrections and case reproduction.
- `docs/EXPERIMENTS.md`: frozen protocols, actual results and reproduction paths.
- `docs/ROADMAP.md`, `docs/DESIGN_DECISIONS.md`: next steps and scientific/engineering boundaries.

No GitHub push is performed. Native sources and all historical runs are preserved.
