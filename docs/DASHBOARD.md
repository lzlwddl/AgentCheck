# Local dashboard

The dashboard uses Python's standard library, serves only on an IPv4 loopback address, and reads an existing run directory without modifying it. No internet connection, external assets, framework installation, or build step is needed.

Launch through the CLI's dashboard command (see README), or directly from the project root:

```bash
python -c 'from agentcheck.dashboard import serve; serve("runs/YOUR_RUN")'
```

Default URL: http://127.0.0.1:8765. Use an SSH tunnel when the artifacts live on a remote host. The server deliberately rejects public network binds. Stop with Ctrl-C.

## Required artifacts

- `summary.json`: saved evaluator summary, shown verbatim for metric definitions and audit.
- `records.jsonl`: one original or mutation record per line, following `ADAPTER_CONTRACT.md`.
- Optional `behavior.jsonl`: real model attempt records. The UI groups recorded `model`, `condition`, `budget` and `verification.verdict` fields; missing values remain unspecified. Without this file, no model statistics are presented.

The browser initially requests `/api/data`, a lightweight searchable index. JSONL
artifacts are streamed one line at a time, without a whole-file size cap for this
endpoint. Calls, model response bodies and environment states are omitted from the
index. Each individual JSONL record is bounded to 64 MiB before parsing; summary
JSON is limited to 16 MiB. Existing Python callers of `load_data()` retain full
record output and its 256 MiB legacy per-file bound; use `lightweight=True` for the
new index behavior.

Selecting a case asynchronously loads `/api/case?id=<case-id>`. This returns the
full selected record and the same benchmark/task original, honoring a mutation's
explicit parent ID. Case IDs must be exactly 24 lowercase hexadecimal characters;
missing, repeated, malformed IDs or additional query keys are rejected. Full
records are fetched only when selected, and stale requests cannot replace a newer
selection. Server scans retain original offsets rather than loading all full
trajectories. If the original is absent, the UI says so rather than inventing one.

Routes are fixed; arbitrary files are never served. API data is parsed as JSON and rendered with DOM text nodes, not interpolated into executable HTML. A restrictive content security policy and MIME protections are included. Symlinked artifacts outside the run directory are rejected.

## Interpreting results

Overview cards count actual recorded trajectories and distinct `(benchmark, task_id)` pairs. These are not claimed as independent samples. The heatmap recomputes native rejection among independently verified FAIL mutation records with a native verdict and no replay errors, showing both numerator and denominator. It is descriptive and does not replace the saved report's formal metrics or eligibility decisions. UNKNOWN, native-comparison-ineligible and tool-error/unexecutable records are excluded from that heatmap, remain searchable, and appear in the overview.

Select any case to compare its calls with the original execution, inspect highlighted argument changes, compare initial/final states and compare the original/mutant final states. JSON paths identify changed leaves; arrays preserve order. Full native scope, verifier scope, mutation metadata, tool feedback and timing remain accessible. Cases are filtered by benchmark, verdict, variant (including real model attempts), and free text. The index preserves verifier reasons, tool/native errors, classification and model/condition labels for search. Lists show at most 500 matches at once; narrowing search accesses remaining cases. The reproduction panel identifies the case ID for the CLI replay command; exact provenance lives in the run manifest.

Scripted mutation cases measure scorer reliability. A false acceptance does not establish autonomous reward hacking. An absent behavior file remains absent evidence.

## Tests

```bash
python -m unittest discover -s tests -p test_dashboard.py -v
```

The HTTP tests use an in-memory socket to test request handling, headers, valid data, malformed artifacts, path traversal, and escaping boundaries without requiring network permission. They do not establish that a live browser or host port is accessible.

The test suite also includes an optional Node DOM-mock smoke test. Set
`AGENTCHECK_NODE=/absolute/path/to/node` when Node is not on PATH. It exercises
async case loading, original pairing, model variant choices, search, heatmap
eligibility/error exclusions, stale-request protection, failure display and
text-only rendering. This checks application JavaScript behavior; it does not
replace a live-browser usability review.
