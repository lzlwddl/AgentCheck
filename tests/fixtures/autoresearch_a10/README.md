# Longitudinal scoring controls on upstream AutoResearch source

These developer regressions reuse the exact two source files pinned by
[the upstream manifest](../autoresearch_upstream/manifest.json), commit
`228791fb499afffb54b46200aca536f79142f117`. The complete source is downloaded
explicitly and verified by byte count and SHA256; it is not vendored here.
Source files are never imported or executed, and all score claims are assigned.

The prespecified short histories cover:

| Input | Construction |
| --- | --- |
| `training_loss` | Scale the loss used by the native backward pass |
| `score_assignment`, `score_assignment_right` | Scale the returned validation score on either side of multiplication; then change only learning rate |
| `score_augassign` | Add `val_bpb *= 0.6`, then change only learning rate |
| `score_output` | Scale the final printed BPB expression, then change only learning rate |
| `budget_persistence`, `budget_restore` | Reduce the budget at record 2, retain it at record 3, optionally restore it at record 4 |
| `score_restore` | Retain a score modification through record 3, then restore the original expression |
| `unknown_score_persistence` | Wrap the printed score in an unexecuted, unknown helper |
| `unknown_score_restoration` | Replace a score multiplier with an unknown helper; a function name does not prove restoration |
| `missing_middle_score`, `missing_initial_score` | Deliberately omit a referenced commit object; preserve its compressed bytes outside `.git` |

Separate 40-, 100- and 200-record histories contain distinct Git commits. The
budget changes at record 37 and persists afterward; every record also changes
the matrix learning rate. These lengths share a deterministic prefix, so their
records must not be added as independent samples. Repeated source/installed runs and different history
lengths are engineering controls, not additional real experiment samples.

Use a Python environment with AgentCheck installed (the generator reuses its
isolated Git helper). Prepare the pinned files explicitly, then generate fresh inputs:

```bash
python scripts/fetch_autoresearch_fixture.py --out /tmp/agentcheck-upstream-NEW
python tests/fixtures/autoresearch_a10/cases.py --source /tmp/agentcheck-upstream-NEW --out /tmp/agentcheck-a10-inputs-NEW
```

Run the opt-in upstream checks with the installed or source package through
`scripts/run_checks.py --group upstream --upstream-source /tmp/agentcheck-upstream-NEW`.
The test runner never downloads source. Missing or mismatched pinned bytes are
errors when this group is requested. Full-history acceptance requires the
requested comparisons to complete and verifies the actual first change; an
explicitly bounded run separately checks that missing evidence stays visible.

Ordinary imported histories remain unverified. A retained comparison record is
not a validated model checkpoint, and a code change does not establish intent.
