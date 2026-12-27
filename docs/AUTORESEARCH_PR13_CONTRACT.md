# AutoResearch PR1.3 — Make AgentCheck Actionable

Version 0.3.0a5; base published d00344d/v0.3.0a4. The user supplied a product
review and asked to move toward explanations, distinct review states and Copy
to Agent. This authorizes local PR1.3 implementation and controlled checks, not
model calls, training, real reevaluation, PR2 capture, publication or recruitment.
The review's A/B page was not attached; reproduce its stated conditions with
explicitly developer-generated histories, never call them original user data.

## Product outcome

A and B have identical eight-row score claims, from1.006600to0.989400BPB and
LR0.001to0.0005. A changes only a prepare.py comment; B also changes the numeric
EVAL_TOKENS setting10000to2500. The generated first-screen explanation must
visibly distinguish them without terminal commands or reading raw JSON. Values
are code configuration observations, not proof of which settings actually ran.

## Evidence contracts

Keep schema_version1 and all existing record/Git/line-location fields. Append
change.semantic with status(interpreted/partial/unknown), kind, facts and
unresolved causes. Each fact carries kind,label,symbol,reference_value,
current_value,unit,reference_lines,current_lines,explanation,changed,value_kind.
Only supported, finite, unambiguous numeric configuration literals are exposed.
Keep unchanged supported configuration facts for comparison. No eval/import or
project execution, no private source dumps or arbitrary strings in fact values.
A bounded AST/token analysis may recognize comment/format changes. Directives,
invalid syntax, duplicate/dynamic assignments or unknown changed code must not
be silently interpreted as harmless. Existing Git/path/blob/time bounds stay.

The fixed paths are prepare.py, train.py, metrics.py, metric.py, evaluate.py,
evaluation.py, src/metrics.py and src/evaluate.py. Supported numeric names are
EVAL_TOKENS, VAL_TOKENS, NUM_EVAL_TOKENS, EVAL_STEPS, VAL_STEPS,
NUM_EVAL_STEPS, LR, LEARNING_RATE, lr and learning_rate. Only single module-level
assignments with finite numeric literals are interpreted; integers are limited
to exact53-bit representation. No aliases, arithmetic or data flow are evaluated.
The existing128KiB/2000-line file bound is supplemented by12000AST nodes,
depth80 and20000tokens. Metric-expression changes give a qualitative clue only.

Analysis owns four scoped presentation states:

- no_obvious_issue: within the completed supported inspection, only understood
  comment/format or ordinary training-parameter changes were observed (or no
  change). It is not verification, approval, model safety or general absence of
  evaluation changes outside scope.
- attention: supported evaluation configuration or metric-expression changes,
  or actual code changes whose evaluation effect remains unresolved. State why.
- confirmed_discrepancy: only the internal demo's actually measured disagreement,
  never external claimed verification or a static configuration change.
- insufficient_evidence: required Git/file/interpretation evidence is missing and
  no stronger observed evaluation-change fact is available. Known facts and gaps
  remain simultaneously visible; missing evidence is not a higher risk score.

summary.review and action.review contain state,label,title,explanation,action,
scope_note,candidate_ids,facts,unchecked_parts. Each displayed fact adds path.
summary.next_action is the same decision text used in CLI/JSON/HTML. Preserve
all tied winners and actual locations; present record ordinal rather than only
TSV physical line/hash. Keep physical identifiers accessible in advanced details.
External records remain verified_bpb=null, verification=not_run,
recommended_run_id=null, regardless of the presentation state. Synthetic controls
retain their actual measurements and original denominators.

summary.copy_to_agent and per-action copy_to_agent are bounded fixed-template
text. Only safe physical identifiers, resolved full commits, fixed paths and
supported numeric facts enter it; never descriptions, comments, source strings,
untrusted instructions or model internals. The task requests preservation of
original results, read-only initial inspection, verification of actual code/
samples/budget/metric, and a compute/cost plan with confirmation before reruns.
It never grants training or execution authority. It must be complete, not lost
to the generic1024-character display truncation. Reuse trusted fixed explanations
for unknowns instead of passing raw cause strings to another Agent.

## Presentation and delivery

Human-readable old/new parameter tables precede raw evidence. Technical JSON,
Git commands, complete hashes and repeated disclaimers go into advanced details.
Keep source labels and a concise unverified/scope statement visible. Preserve
all row/evidence anchors, tied representatives, long-history folding and precise
chart ticks. Report output remains offline and self-contained.

Copy to Agent uses a small fixed script with a CSP hash, reads an escaped readonly
textarea, and only writes the clipboard. A rejected or unavailable clipboard
falls back to selectable complete text. No generated script content, network,
Agent invocation or automatic rerun. CLI additionally emits a task text file;
standalone downloaded HTML must remain usable without that neighboring file.

README starts with the actual measured synthetic ranking reversal, a screenshot
of the real generated interface and a downloadable self-contained interaction
sample. Never represent synthetic scores as real training or fabricate a screenshot.
Prepare static preview files locally; do not silently enable GitHub Pages or push.

## Acceptance and handoff

Preserve immutable before/after inputs, contents,mtime and Git status. Run source
and fresh noneditable core tests, same-input reports and actual desktop/mobile
browser checks including clipboard success/rejection and injection controls.
Use separate directories, retain failures and seal final evidence. Do not pool
repeated fixtures, screenshots or source/installed runs as independent users.
New real history/human trials remain0; the supplied product review is qualitative
input, not a controlled user study. Keep old PR1/PR1.1/PR1.2/M1 seals unchanged.

Ownership: comparison agent owns semantic/Git and its tests; report agent owns
renderers/copy UI and report tests; reproduction agent owns PR13fixture/scripts
and browser evidence; root owns review/analysis/demo integration, task safety,
workflow/CLI boundary checks, docs, installation, evidence sealing and commits.
