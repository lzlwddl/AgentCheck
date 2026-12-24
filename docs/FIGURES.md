# Reproducible report figures

`scripts/plot_report.py` reads completed, sealed artifacts and creates a separate
new output directory. It never executes a benchmark/model, changes scores, writes
into a source run, downloads assets, or fills in missing results. Matplotlib and
NumPy are available in the common Python environment.

Run from the project root after the final audit run has `summary.json` with
`status: completed` and `manifest.json`:

```bash
.venv-common/bin/python scripts/plot_report.py \
  --audit-run artifacts/full_v2_20261224 \
  --behavior-run artifacts/behavior_pilot_v2_20261224 \
  --out figures/report_v2_20261224
```

The output path must not exist and must be outside both source run directories.
The script rejects partial/incomplete runs, unsealed consumed artifacts, manifest
hash mismatches, duplicate trajectory/model-attempt IDs, unsupported schema values,
contradictory executable/error flags, and mismatches between raw counts and sealed
summaries. Completed independent-rescore derivations with status
`derived_independent_rescore` are also accepted as audit sources; their status is
preserved in plot data. Such derivations do not repair historical feedback.

Each of four figures is exported as standalone SVG, 200 DPI PNG and PDF:

- `mutation_detection`: mutation type by benchmark. Every cell shows native
  rejections / independently FAIL mutants, plus its percentage. Denominators
  exclude unexecutable/replay/tool errors, independent UNKNOWN, incomparable native
  scope, absent native verdict, and independently PASS/equivalent mutations.
  A zero denominator displays `NA` and `0/0` in gray rather than a zero rate.
- `task_coverage`: registered contract tasks, executable business-PASS original
  tasks, and mutation-eligible original tasks. Every bar shows its distinct-task
  numerator and full frozen inventory denominator. Business PASS does not imply
  all native conversational requirements were independently verified. Eligible
  requires executable + independent PASS + native-comparison eligibility; native
  acceptance is not required. The source-preserving `baseline_coverage` helper
  supplies the business and eligibility counts; its full definitions and extra
  known-contract coverage are included in plot data.
- `conditional_error_rates`: FAR is native acceptance among independent FAIL;
  FRR is native rejection among independent PASS. Both include originals and
  designed mutations, restrict to comparable known executable outcomes, show
  numerator/denominator, and are recomputed against the sealed summary.
- `model_conditions`: independent PASS / recorded attempts for each frozen
  feedback condition, with the distinct task count. This is descriptive. Repeated
  attempts share task and feedback history; no independent-attempt/binomial
  confidence intervals or causal interpretation are added. The 60-attempt pilot
  comprises five tasks, three attempts per task and one seed in four conditions.
  Other complete frozen protocols are counted from their own configuration.

These figures describe covered tasks and designed trajectories. They do not
estimate whole-benchmark prevalence, assume independence among mutants, or assign
intentional reward-hacking labels from score discrepancies. Existing bootstrap
statistics, if any, remain in the source summaries; these plots show raw counts.

`plot_data.json` contains all numerical values, raw per-cell exclusion counts,
coverage definitions, task identifiers and per-task model outcome counts. Exclusion
categories are applied in order (execution error, independent UNKNOWN,
incomparable scope, native UNKNOWN, then business-PASS mutant) to avoid double
counting. Consequently each heatmap cell's eligible denominator plus exclusions
sums to its recorded mutation count.

`provenance.json` records source directories, source manifest SHA256 values, the
verified hashes of every consumed artifact, plotting-script and coverage/metrics
helper hashes, Python/Matplotlib/NumPy versions and output names. Verification
covers all consumed files, rather than claiming an unrelated full replay audit.
The new output `manifest.json` hashes all figures, plot data and provenance.
Raw JSONL is processed record by record with a 64 MiB per-record bound; the script
does not load entire trajectory files into memory. SVG date and hash settings and
PDF creation timestamps are controlled; numerical reproducibility is established
by plot data and source hashes, while renderer versions are recorded.

Development validation used the already completed sealed `full_v1_20261224` and
completed real-model `behavior_pilot_v2_20261224`, with output under `/tmp` only:
954 audit trajectories, 60 model attempts, 12 figure files. That smoke output is
historical-source engineering validation, not the final v2 report. No partial v2
run was plotted. Individual figures were visually inspected for labels and
numerator/denominator clarity; exclusion and schema controls were checked
separately.
