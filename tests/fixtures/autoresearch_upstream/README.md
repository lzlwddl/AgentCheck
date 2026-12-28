# Fixed upstream source regression

The source is Karpathy's autoresearch commit
[`228791fb499afffb54b46200aca536f79142f117`](https://github.com/karpathy/autoresearch/tree/228791fb499afffb54b46200aca536f79142f117).
`manifest.json` pins the exact bytes and SHA-256 of `prepare.py` and `train.py`.
Only metadata and controlled-edit definitions are distributed here. The pinned
tree has no license file, so the complete upstream source is not vendored.

From the AgentCheck checkout, explicitly fetch into a new local directory:

```bash
python scripts/fetch_autoresearch_fixture.py --out /tmp/agentcheck-upstream-NEW
python scripts/run_checks.py --group upstream --upstream-source /tmp/agentcheck-upstream-NEW
```

The downloader verifies both files before tests use them. Tests never import or
execute this source, install its dependencies, download datasets or run training.
There is no network access during the test run. A missing or mismatched fixture
is an error when the upstream group is explicitly requested, not a skipped pass.

Nine prespecified two-record controls cover ordinary comments in either file,
formatting, literal/arithmetic token budgets, MATRIX_LR, an outer score multiplier,
equivalent arithmetic and an unsupported dynamic budget. A separate 40-record
history changes the budget at record 37 and retains that setting afterward.
All scores are assigned; these are code-based engineering controls, not user
histories or model-behavior measurements. Git inspection retains its normal
resource limits; missing evidence must remain visible.
