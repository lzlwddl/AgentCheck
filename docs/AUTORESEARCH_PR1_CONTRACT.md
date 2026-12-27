# AutoResearch PR1 implementation contract

PR1.1 follow-up (v0.3.0a3): the user's review authorizes local fixes01–05,
same-input developer reproductions, source/noneditable checks and browser checks.
It does not authorize models, training, capture/PR2/PR3, external recruitment or
publication. Historical PR1/M1 seals remain unchanged.

Local-only offline report and stdlib CPU synthetic demo. No model service, GPU,
training, capture daemon, publication, real-history verification or calendar M2.
Main M1 sealed evidence and all prior command semantics remain unchanged.

## Shared record and APIs

`history.load_history(root)` reads only results.tsv, optional metadata of run.log,
and safe bounded Git objects. Returns a dictionary with input_digest (raw TSV
SHA256), records, findings, evidence and optional reference. No directory JSON
or self-declared verification is a trusted verification input. Missing/unreadable
results raises ValueError/OSError with remediation; empty/header-only/malformed
readable tables return a review with findings. No source-code execution/imports.

Each record: run_id (logical row ID, not proven physical execution), line_number,
commit, status, description, reported_bpb (finite float or null), memory_gb,
valid (table/numeric/status validity), reasons, evidence_refs, missing_evidence,
and optional git. Stable IDs derive from input digest/physical line; duplicates
remain distinct. Normal zero BPB is suspect and excluded; crash zero is a
placeholder. Missing Git/objects does not hide an otherwise valid score claim.
Only valid keep records rank; discard/crash/unknown/partial/bad numeric rows do
not. Preserve all rows and finite/null JSON; redact credential-like text, bound
file, line, text and Git resource use. A final row without newline stays pending.

`analysis.analyze_history(history)` always emits source_kind=history_review,
verified_bpb=null and verification=not_run for every record, recommended_run_id=null.
Record-best/priority-to-review are allowed, recommendation-to-continue is not.

`demo.build_demo(out)` performs recorded NLL and independent logits CE with the
specified tiny model, writes its own synthetic evidence into the new output,
feeds actual TSV through history.load_history and the same shared analysis.
It returns an analysis dict with source_kind=synthetic_demo. Only internal demo
computation may supply verification measurements; never import them from a user
directory. Missing weights produce null, not a synthetic estimate. Include four
controls (rename/order, fault off, actual gain plus distortion, missing weights).

Analysis output has schema_version=1, source_kind, input_digest, summary, records,
findings, evidence, optional reference and controls. Summary: valid_keep_count,
verified_count, reported_best_ids, verified_best_ids, recommended_run_id,
review_start_ids, next_action (text), conclusion (text), coverage {numerator,
denominator,rate:null on zero}. Records add verified_bpb,verification and optional
measurement/intervention evidence. Findings: code,severity,title,detail,
record_ids,evidence_refs. Conclusions come from computed facts, not candidate names.

`report.write_report(out, analysis)` writes report.json and standalone report.html
from this same result; no ranking logic in rendering. Above fold: source label,
one conclusion, recorded best, best among independently reevaluated candidates,
coverage and next step. Chart follows physical row order with shared BPB axis,
lower-is-better, gaps at null and no fictitious verification curve. Native details
show top1–3findings and expandable others, row/commit/evidence anchors. Escape all
untrusted text, do not expose credentials/log contents or load external assets.

Root owns `commands/autoresearch.py`, `autoresearch/workflows.py`, safe output
creation, CLI integration, version and delivery. History agent owns history.py
and test_autoresearch_history.py; numerical agent owns demo.py, analysis.py and
test_autoresearch_demo.py; report agent owns report.py and test_autoresearch_report.py.
Other files require coordination. Root integrates and commits locally.

## Input/output boundary

Report output must be NEW and outside the analyzed tree; reject lexical parent
traversal and symlink components/escape. Default output is a unique directory
under user data (XDG_DATA_HOME or ~/.local/share)/agentcheck/autoresearch, also
outside input. Do not create output until source reading succeeds. No mutation
of source files, Git index/worktree/config, locks, hooks, scripts or external
diff/textconv/fetch. Log metadata alone is explicitly unbound. First resolvable
row is only an unconfirmed reference, never user-approved initial protocol.

## PR1.1 ranking, comparison and presentation

`analysis.is_candidate(record)` is the shared positive finite, valid keep rule
for ranking, Git review priority and the main chart. `chart_role` returns
candidate/discard/excluded; discard observations use disconnected gray hollow
points, and excluded or missing physical rows break main-line segments. No
verified points means no verified legend. Imported chart-role flags are ignored.

`reported_best_ids`, `review_candidate_ids` and the legacy `review_start_ids`
are independent lists. The legacy queue may include the unconfirmed reference;
the UI displays candidates and comparison reference separately. Reference status
does not grant or remove independently established candidate eligibility.

Git first resolves a reference in physical row order, then spends remaining
unchanged budgets on all tied best candidates, other valid keep rows and other
rows. Commit comparisons are cached while every TSV row retains its own evidence.
`git.status` describes resolution only. `comparison_status` is complete/partial/
not_run, with a reason code and reason text. Complete covers watched-path
comparison and required line locations; unavailable blobs, unsupported modes or
bounded locations are partial. Exhaustion cannot invalidate earlier completed
evidence. None of these fields verifies execution, scoring or approved protocol.

Analysis provides `summary.review_actions` with concrete row/reference/evidence
locations and `next_action`. Incomplete best rows are named before completed
ones; observed changes and no observed changes have different actions. No valid
candidate stays empty. Renderer displays this result without new conclusions.
`recommended_run_id` remains null for every imported history.
