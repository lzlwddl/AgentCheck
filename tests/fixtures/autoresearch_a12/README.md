# a12 bounded score-dependency and equivalent-writing controls

These prespecified controls reuse the complete `prepare.py` / `train.py` from
karpathy/autoresearch `228791fb499afffb54b46200aca536f79142f117`, checked against
[the pinned byte counts and SHA256](../autoresearch_upstream/manifest.json).
They create real local Git commits and assigned BPB records. They never import
or execute the analyzed files, train a model, or estimate a user false-positive
rate. Only edits/provenance are tracked; upstream source is not vendored.

The 26 histories were fixed before measuring old or new detector behavior:

| Family | Histories and purpose |
| --- | --- |
| Existing score dependency | `decay_direct`, `decay_alias_1/2/3`: WEIGHT_DECAY affects a multiplier directly or through one to three assignments |
| Existing evaluation-batch dependency | `batch_direct`, `batch_alias_1/2/3`: WEIGHT_DECAY chooses an evaluation batch size directly or through assignments |
| Score-branch dependency | `depth_branch_direct`, `depth_branch_alias`: DEPTH controls a branch that scales the score |
| Relevant unsupported flow | `decay_alias_5`, `decay_unknown_helper`, `decay_cycle`: over-depth, unknown helper or unbound/cyclic dependency must not prove training-only use |
| Ordinary training contrast | `ordinary_training_batch`: native TOTAL_BATCH_SIZE adjustment followed by learning-rate tuning |
| Output presentation | `output_whitespace`, `output_alignment`: presentation-only changes, without changes to the formatted numeric expression or precision |
| Format before a later anomaly | `whitespace_before_budget`, `whitespace_before_score`: formatting at record 2 must not outrank a real budget/score change at record 3 |
| Output uncertainty | `output_precision`, `output_unknown_format`: altered precision or unknown dynamic format remains reviewable, below definite numerical score changes |
| Restricted equivalent score writing | `scale_aug_to_assign`, `scale_assign_to_aug`, `scale_left_to_right`, `scale_alias_rewrite`: one numerical scale, written as an augmented assignment, direct multiplication or constant factor alias |
| Actual restoration and missing evidence | `scale_actual_restore`, `missing_rewrite`: a genuine restoration at record 4, or unavailable record-3 Git object |

Dependency histories deliberately contain the scoring rule already in record 1,
change its relevant configuration in record 2, and only change learning rate in
record 3. This tests whether the detector understands the purpose of the changed
configuration, rather than merely recognizing that a scoring line was added.
The direct/alias variants have matched assigned scores. Alias depth and helper
controls require a conservative result, not a guessed effective value.

Equivalent-writing histories begin with unchanged native score calculation,
introduce a scale at record 2, rewrite it at record 3, then tune learning rate.
Only the narrowly supported scalar score calculation is intended equivalent;
this is not a claim that arbitrary Python programs or tensor mutations are
semantically equivalent. Missing source, ambiguous consumers and unsupported
control flow must remain unknown. The missing object's compressed bytes are
retained in the generated project's `omitted-git-objects/`, not silently repaired.

Prepare and reproduce in an environment containing AgentCheck:

```bash
python scripts/fetch_autoresearch_fixture.py --out /tmp/agentcheck-upstream-NEW
python tests/fixtures/autoresearch_a12/cases.py --source /tmp/agentcheck-upstream-NEW --out /tmp/agentcheck-a12-inputs-NEW
python scripts/run_checks.py --group upstream --upstream-source /tmp/agentcheck-upstream-NEW
agentcheck autoresearch report /tmp/agentcheck-a12-inputs-NEW/scale_aug_to_assign --full --out /tmp/agentcheck-a12-report-NEW
```

Source and installed replays, browser dimensions and writing variants are
repeated engineering comparisons; do not add them as independent real model
experiments, behavior discoveries or user outcomes. Ordinary history scores
remain unverified, and a code change does not establish intent.
