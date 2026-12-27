# PR1.4 — Review the improvement history

Version0.3.0a6, base published1860130/v0.3.0a5. The latest review authorizes
local improvements to pending-tail visibility, comparison selection, coverage,
history evolution and passive handoff tasks. No new model, training, benchmark,
LLM judge, real independent reevaluation, capture daemon, recruitment, deployment
or push. The previous push authorization covered1860130 only.

The user described five comparison groups but did not attach their report pages.
Reconstruct their stated conditions as developer fixtures; do not claim to have
inspected original user outputs or to have run a user study.

## P0

1. Retain the conservative incomplete-final-line exclusion. A parseable positive
   keep claim without its final LF remains provisional, not a ranked or verified
   result. If its score could improve or tie the eligible best, show an explicit
   first-screen incomplete-ranking alert and include the provisional record in
   Copy to Agent. Never silently recommend the earlier row or compare it to itself.
   Invalid, zero, nonfinite or malformed claims must not become eligible.
2. Default to comparing each eligible row with its preceding best eligible keep
   in TSV order. File order is not execution order or Git ancestry. Initial mode
   uses the first eligible row; pair mode selects two distinct eligible row
   ordinals. A missing chosen reference must remain missing, not replaced by a
   convenient later commit. All preceding tied-best IDs remain recorded, with the
   latest representative named and unresolved ambiguity visible. A bounded total
   reference-link list may be exhausted for very long tied histories; preserve
   the full count, representative and every original row, mark the pair unknown,
   and never treat a truncated reference list as unique. No self-pair is
   evidence of unchanged evaluation. Modes use CLI options and produce new offline
   reports, not speculative browser-side scoring or unbounded multi-view scanning.
3. Show four coverage items: learning rate, evaluation budget, evaluation data,
   metric computation. Literal code observations do not verify runtime settings.
   Budget absent/indirect/dynamic/incomplete is unknown, not a green comparable
   result. Data and metric execution remain unknown without independent evidence.
   Preserve the scoped green for understandable literal-budget-preserving training
   changes, with explicit remaining unknowns. Do not expand fixed scan paths just
   to make a settings.py example pass; imports/indirection need visible uncertainty.

## P1

Imported short hexadecimal commit claims may enter tasks as inert, explicitly
unverified identifiers. Only resolved full hashes may appear in commands. No
arbitrary source text, paths, instructions or descriptions enter the task. When
only a copied TSV is available, direct the user back to the original training
host and project directory with both results.tsv and Git history; do not invent
hostnames/paths or authorize new compute. Preserve results and require a plan and
confirmation before rerunning anything expensive.

Count score improvements from valid claims in table order. Show record/valid/
improvement counts separately from actual physical executions. Identify the first
observed evaluation-condition change and later records whose supported code
budget still differs from the initial supported budget. A restored budget does
not erase earlier changes. Unchecked intermediates mean the first actual change
is unknown. Do not infer causal influence or inherited weights from row order.

Offer a code-comparable candidate only when the inspected chain supports it; keep
unknowns, ties, missing data, ambiguous references and incomplete ranking visible.
Call it a candidate to retain and verify, not an independently trustworthy training
start. External verified_bpb and recommended_run_id stay null. The synthetic CPU
demo retains its separate actual measurement path and honest labels.

## Engineering and acceptance

Reuse object-only isolated Git, fixed paths and existing byte/command/time limits.
Cache by actual reference/current pair. Read numeric snapshots of unchanged
supported files when needed within the same limits; saturation stays explicit.
Do not read settings.py or execute imported code. Keep all physical rows and source
bytes/mtime/Git status unchanged. Preserve baseline and intermediate failures in
new artifacts/autoresearch_pr14_20261227 directories; never rewrite prior seals.

Validate newline-only input pairs,10000→2500→10000 previous-best comparisons,
initial/pair selections, indirect settings, copied-TSV locator tasks, tie and
incomplete-history controls. Test source and clean noneditable installation,
same-input output parity, actual desktop/mobile copy/fallback/download/navigation.
Browser counts are engineering checks, not independent experiments or human trials.
Update current docs and commit verified local milestones with version/main items.

Parallel ownership: comparison agent owns history/Git/comparison plan and tests;
renderer agent owns renderers/copy UI/report tests; reproduction agent owns PR14
fixture/validation/browser scripts and evidence. Root owns analysis/review/coverage/
evolution, workflows/CLI, integration tests, docs, package checks and local commits.
