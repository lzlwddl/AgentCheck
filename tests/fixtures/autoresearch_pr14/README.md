# PR1.4 developer reconstructions

The original five pages were not attached. These eight deterministic histories
are reconstructed developer controls, with assigned score claims, not training
results or real user histories. The complete/pending pair has identical Git
objects and TSV content except the last LF byte; both contain the same 10000 →
2500 budget change, so the old completed report is yellow while the pending row
is excluded and the old fallback self-comparison is green. The return-budget case has
10000 → 2500 → 10000 at scores 1.006600 → 0.990000 → 0.989400.

```bash
python tests/fixtures/autoresearch_pr14/generate.py --out /tmp/pr14-inputs-NEW
python scripts/validate_autoresearch_pr14.py --python /absolute/noneditable/bin/python --inputs /tmp/pr14-inputs-NEW --out /tmp/pr14-reports-NEW
```

All output directories must be new. Use `--baseline` only to collect the old a5
behavior. For an explicitly identified source check, add `--source-root` with the
absolute checkout path. Fixtures disable Git maintenance and hooks; scanned
source is never imported or executed. The helper reuses the tracked PR1.3 fixture
Git utilities and fixed dates, without reading any old ignored artifacts.
