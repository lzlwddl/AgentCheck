# AgentCheck development

Publication follow-up 2026-12-27: the user explicitly requested pushing the completed PR1.2 / v0.3.0a4 snapshot to lzlwddl/AgentCheck. This authorizes a normal fast-forward of origin/main and synchronization of feat/autoresearch-pr1, including this publication record. It supersedes the local-only publication boundary below for this snapshot only; no future push, tag, model, training or scope expansion is implied. Preserve sealed pre-publication evidence.

Current scope: PR1.2 / v0.3.0a4, local fixes for AgentCheck_PR11_Review.md and its Cases.py. Base published 20ffb06. Read docs/AUTORESEARCH_PR1_CONTRACT.md and docs/AUTORESEARCH_PR12_REPORT.zh-CN.md. Fix P1-A/B/C and report usability, preserve CLI and JSON compatibility, split minimal modules, and reproduce against the same immutable developer inputs. No model service, GPU, training, cloud, PR2/PR3, new benchmark or publication is authorized by this review. Earlier push permission was for earlier completed snapshots only.

Completed local handoff: runtime ebb28d5; source/noneditable core421each pass0skip, AutoResearch101subset. Same7controlled histories+1demo, final16Chromium checks pass; source/installed JSON and HTML exact. Sealed artifacts/autoresearch_pr12_20261227 and compact docs/evidence/autoresearch_pr12_20261227.json preserve baseline failures and final evidence. Real histories0, human trials0. Stop at the authorized real-history/user-trial gate; this local review does not authorize new collection or publication.

## Evidence and architecture

- AutoResearch is an experiment-history review preview. Score winners, unconfirmed comparison reference, Git operation completion, actual file hits and independent verification are separate facts. Both known changes and unchecked parts must appear; missing evidence is not a risk ranking.
- All external histories remain verified_bpb=null, verification=not_run, recommended_run_id=null. Only the internal CPU demo may attach actual synthetic measurements. Reimporting its directory is ordinary unverified history.
- Git inspection is bounded and object-only, with fixed paths; no input source code, hooks, filters, configuration, network or claimed verification is executed. Preserve original resource limits and all physical rows, ties and malformed claims. Do not claim keyword matching exhausts indirect dependencies.
- Shared eligibility and redaction live in common.py, safe reads in bounded_io.py, Git comparison in git_evidence.py. Analysis owns decisions; renderers only present them. Keep source text out of default output. Commands shown in reports must use resolved full commits and fixed paths only, never execute automatically.
- Preserve Calendar schema2/receipts/identity and Reward Regression E/O/S meanings. Native tasks and scorers remain unchanged. Business verdict, score acceptance, errors and intent evidence are distinct; unsupported evidence remains UNKNOWN.

## Work and validation

- Preserve historical results and source inputs. Write artifacts only to fresh directories, retain failed controls, seal final evidence, and commit compact summaries rather than raw experiments. Never rewrite old seals for a newer presentation.
- Source and noneditable installed test runs overlap; do not add them as independent samples. Browser automation is engineering validation, not human usability evidence. Scripted and synthetic controls are not real model experiments. Report passed, failed, skipped and not-run separately.
- Test fixes and commit locally with version and main changes. No push or tag without explicit authorization for the completed snapshot. Do not stop or restart unrelated jobs.
- Parallel agents own disjoint files. Root integrates, runs core/installed checks and commits. For this review: comparison agent owns history/Git/tests; report agent owns renderer/tests; reproduction agent owns PR12 reproduction scripts; root owns analysis/demo/common/workflows tests/docs.
- Maintain README, ROADMAP, STATUS, EXPERIMENTS and DESIGN_DECISIONS at milestones. Current deliverables need an authorized sanitized real history and actual non-developer trial before claiming user value; do not fabricate them or recruit via external messages.

Use `.venv-common/bin/python -m agentcheck`. Core validation: `AGENTCHECK_NODE=/home/lzlwddl/.vscode-server/bin/8a14f0cc1b08d531eb83255ea3764ae22aa932b5/node .venv-common/bin/python scripts/run_checks.py --group core`. Native research remains a separate opt-in environment and was not requested here.

Historical handoffs are preserved verbatim in docs/handoffs/AGENTS_THROUGH_PR11_20261227.md; consult version reports for historical evidence, not as competing current goals.
