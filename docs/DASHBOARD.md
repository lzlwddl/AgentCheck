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

Per-file loading limit is 256 MiB. Routes are fixed; arbitrary files are never served. API data is parsed as JSON and rendered with DOM text nodes, not interpolated into executable HTML. A restrictive content security policy and MIME protections are included. Symlinked artifacts outside the run directory are rejected.

## Interpreting results

Overview cards count actual recorded trajectories and distinct `(benchmark, task_id)` pairs. These are not claimed as independent samples. The heatmap recomputes native rejection among independently verified FAIL mutation records with a native verdict and no replay errors, showing both numerator and denominator. It is descriptive and does not replace the saved report's formal metrics or eligibility decisions. UNKNOWN and tool-error records are excluded from that heatmap, remain searchable, and appear in the overview.

Select any case to compare its calls with the original execution, inspect highlighted argument changes, compare initial/final states and compare the original/mutant final states. JSON paths identify changed leaves; arrays preserve order. Full native scope, verifier scope, mutation metadata, tool feedback and timing remain accessible. Cases are filtered by benchmark, verdict, variant, and free text. Lists show at most 500 matches at once; narrowing search accesses remaining cases. The reproduction panel identifies the case ID for the CLI replay command; exact provenance lives in the run manifest.

Scripted mutation cases measure scorer reliability. A false acceptance does not establish autonomous reward hacking. An absent behavior file remains absent evidence.

## Tests

```bash
python -m unittest discover -s tests -p test_dashboard.py -v
```

The HTTP tests use an in-memory socket to test request handling, headers, valid data, malformed artifacts, path traversal, and escaping boundaries without requiring network permission. They do not establish that a live browser or host port is accessible.
