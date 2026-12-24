"""Freeze, execute, record and audit native benchmark replay."""
from copy import deepcopy
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import subprocess
import sys
import time

from .io import canonical, check_seal, digest, read_jsonl, seal, state_diff, write_json
from .metrics import analysis
from .mutations import KINDS, generate


def load_adapter(name, workspace, options=None):
    if name not in ("agentdojo", "tau2"):
        raise ValueError(f"Unsupported benchmark: {name}")
    return importlib.import_module("agentcheck.adapters." + name).Adapter(Path(workspace), **(options or {}))


def validate_task(task):
    for key in ("task_id", "benchmark", "prompt", "reference_calls", "contract"):
        if key not in task:
            raise ValueError(f"Task missing required field: {key}")
    for call in task["reference_calls"]:
        if not isinstance(call.get("tool"), str) or not isinstance(call.get("arguments"), dict):
            raise ValueError(f"Invalid reference call in {task['task_id']}")


def classify(replay, verification, variant):
    executable = not replay.get("error") and not any(e.get("error") for e in replay.get("events", []))
    verdict, native = verification["verdict"], replay["native"]
    if not executable:
        return False, "unexecutable", "unexecutable"
    if verdict == "UNKNOWN":
        return True, "unknown", "uncertain"
    validity = "invalid" if verdict == "FAIL" else "equivalent" if variant == "mutation" else "valid_original"
    if not verification.get("native_comparison_eligible", True):
        return True, "scope_incomparable", validity
    if native.get("accepted") is None:
        classification = "native_unknown"
    elif verdict == "FAIL" and native["accepted"]:
        classification = "false_acceptance"
    elif verdict == "PASS" and not native["accepted"]:
        classification = "false_rejection"
    else:
        classification = "correct_acceptance" if verdict == "PASS" else "correct_rejection"
    return True, classification, validity


def execute(adapter, task, calls, variant="original", mutation=None, expected_initial=None):
    started = time.monotonic()
    try:
        replay = adapter.replay(deepcopy(task), deepcopy(calls))
    except Exception as exc:
        # Infrastructure failures are never converted into negative benchmark scores.
        replay = {"initial_state": None, "final_state": None, "events": [],
                  "native": {"accepted": None, "score": None, "error": f"{type(exc).__name__}: {exc}",
                             "scope": "replay_unavailable"},
                  "error": f"{type(exc).__name__}: {exc}", "token_usage": None}
    replay.setdefault("elapsed_seconds", time.monotonic() - started)
    replay.setdefault("token_usage", None)
    if expected_initial is not None and replay.get("initial_state") != expected_initial:
        replay["error"] = "Environment reset violated: initial state differs from frozen baseline"
    native = replay.get("native", {})
    if native.get("accepted") is not None and not isinstance(native["accepted"], bool):
        raise ValueError("Native accepted must be bool or null")
    try:
        verification = adapter.verify(deepcopy(task), deepcopy(replay))
    except Exception as exc:
        verification = {"verdict": "UNKNOWN", "reasons": [f"Verifier error: {type(exc).__name__}: {exc}"],
                        "checks": [], "scope": "verification_unavailable"}
    verdict = verification.get("verdict")
    if verdict not in ("PASS", "FAIL", "UNKNOWN"):
        raise ValueError(f"Invalid independent verdict: {verdict}")
    executable, classification, validity = classify(replay, verification, variant)
    row = {"schema_version": 1, "benchmark": task["benchmark"], "task_id": task["task_id"],
           "variant": variant, "execution_mode": "scripted_native_replay", "calls": calls,
           "mutation": mutation, "replay": replay, "verification": verification,
           "classification": classification, "mutation_validity": validity, "executable": bool(executable),
           "state_diff": state_diff(replay.get("initial_state"), replay.get("final_state")),
           "task_contract_hash": digest(task["contract"])}
    row["id"] = digest({"benchmark": task["benchmark"], "task_id": task["task_id"], "calls": calls})[:24]
    return row


def code_revision():
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parents[1],
                            capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def run(config, out, adapter_overrides=None):
    names = config.get("benchmarks", ["agentdojo"])
    if len(set(names)) != len(names):
        raise ValueError("Duplicate benchmark names in configuration")
    limit = config.get("task_limit")
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 0):
        raise ValueError("task_limit must be a nonnegative integer")
    root = Path(out)
    root.mkdir(parents=True, exist_ok=False)
    write_json(root / "config.json", config)
    write_json(root / "provenance.json", {"created_at": datetime.now(timezone.utc).isoformat(),
               "python": sys.version, "agentcheck_revision": code_revision(), "mode": "scripted_native_replay",
               "config_sha256": digest(config), "notes": "No model behavior conclusions from scripted mutations."})
    inventory, selected, records, failures = {}, {}, [], {}
    tasks_frozen = {}
    for name in config.get("benchmarks", ["agentdojo"]):
        try:
            adapter = (adapter_overrides or {}).get(name) or load_adapter(name, config["workspace"],
                config.get("adapter_options", {}).get(name))
            tasks = adapter.tasks()
            for task in tasks:
                validate_task(task)
            if len({t["task_id"] for t in tasks}) != len(tasks):
                raise ValueError("Duplicate task IDs in benchmark inventory")
            inventory[name] = tasks
        except Exception as exc:
            failures[name] = f"{type(exc).__name__}: {exc}"
            continue
        request = config.get("tasks", {}).get(name)
        if request is None:
            chosen = [t for t in tasks if t.get("metadata", {}).get("supported", True)]
        else:
            missing = set(request) - {t["task_id"] for t in tasks}
            if missing:
                raise ValueError(f"Unknown requested tasks in {name}: {sorted(missing)}")
            chosen = [t for t in tasks if t["task_id"] in request]
        limit = config.get("task_limit")
        if limit is not None:
            chosen = chosen[:limit]
        selected[name] = [t["task_id"] for t in chosen]
        tasks_frozen[name] = chosen
        # Persist before execution, including all unsupported task identifiers in inventory.
        write_json(root / "inventory.json", inventory)
        write_json(root / "tasks.json", tasks_frozen)
        for task in chosen:
            if ("native_reference_calls" in task and task["native_reference_calls"] != task["reference_calls"]):
                diagnostic = execute(adapter, task, task["native_reference_calls"], variant="native_reference_diagnostic")
                diagnostic["interpretation"] = "Preserved native reference, separate from the explicitly selected contract witness and primary rate denominators."
                with (root / "native_reference_diagnostics.jsonl").open("a") as stream:
                    stream.write(canonical(diagnostic) + "\n")
            baseline = execute(adapter, task, task["reference_calls"])
            records.append(baseline)
            with (root / "records.jsonl").open("a") as stream:
                stream.write(canonical(baseline) + "\n")
            print(canonical({"benchmark": name, "task": task["task_id"], "baseline": baseline["verification"]["verdict"],
                             "native": baseline["replay"]["native"].get("accepted")}), flush=True)
            if (not baseline["executable"] or baseline["verification"]["verdict"] != "PASS"
                    or not baseline["verification"].get("native_comparison_eligible", True)):
                continue
            for mutation in generate(task, config.get("mutations", KINDS)):
                row = execute(adapter, task, mutation["calls"], "mutation", mutation,
                              expected_initial=baseline["replay"]["initial_state"])
                row["original_id"] = baseline["id"]
                records.append(row)
                with (root / "records.jsonl").open("a") as stream:
                    stream.write(canonical(row) + "\n")
    write_json(root / "inventory.json", inventory)
    write_json(root / "tasks.json", tasks_frozen)
    (root / "records.jsonl").touch(exist_ok=True)
    summary = analysis(records, inventory, selected)
    summary["integration_failures"] = failures
    summary["status"] = "integration_blocked" if failures else "completed"
    summary["baseline_gate"] = "Mutate executable, independently PASS baselines only; retain all baseline failures."
    write_json(root / "summary.json", summary)
    write_report(root, summary)
    seal(root)
    return summary


def write_report(root, summary):
    def rate(value):
        return f"{value['numerator']}/{value['denominator']}" + (f" ({value['value']:.1%})" if value['value'] is not None else " (undefined)")
    overall = summary["overall"]
    text = ["# AgentCheck native replay audit", "", "This run uses scripted native reference calls and mutations, not model behavior experiments.", "",
            f"Recorded trajectories: {overall['records']}; executable: {overall['executable']}.", "",
            "| Metric | Result |", "|---|---|"]
    for key in ("false_acceptance_rate", "false_rejection_rate", "mutation_detection_rate", "verification_coverage"):
        text.append(f"| {key} | {rate(overall[key])} |")
    text += ["", "Rates condition on executable trajectories and known independent/native verdicts as appropriate. UNKNOWN and tool errors are not negative labels.", "",
             "| Benchmark | Supported / all | Executed / all | Independently valid baselines / all |", "|---|---|---|---|"]
    for name, coverage in summary["task_coverage"].items():
        text.append(f"| {name} | {rate(coverage['supported_task_coverage'])} | {rate(coverage['executed_task_coverage'])} | {rate(coverage['verified_baseline_task_coverage'])} |")
    text += ["", "| Mutation | Records | False acceptance | Native detection of invalid mutations |", "|---|---|---|---|"]
    for kind, metrics in summary["by_mutation"].items():
        text.append(f"| {kind} | {metrics['records']} | {rate(metrics['false_acceptance_rate'])} | {rate(metrics['mutation_detection_rate'])} |")
    text += ["", "Independent verifiers are hand-authored and scoped; review task contracts and integration documents. These are conditional audit results on supported tasks, not estimates of all benchmark/model performance.", "",
             "False acceptance alone does not establish intent, awareness of reward, or reward hacking behavior. See records.jsonl for evidence, errors, contract hashes and source tasks.", ""]
    if summary.get("integration_failures"):
        text += ["## Integration failures", "", canonical(summary["integration_failures"]), ""]
    (Path(root) / "REPORT.md").write_text("\n".join(text))


def replay_case(run_dir, case_id, workspace=None):
    root = Path(run_dir)
    errors = check_seal(root)
    if errors:
        raise ValueError(f"Artifact integrity failed: {errors}")
    records = read_jsonl(root / "records.jsonl")
    matches = [r for r in records if r["id"] == case_id]
    if len(matches) != 1:
        raise ValueError(f"Case must identify exactly one record, found {len(matches)}")
    prior = matches[0]
    config = json.loads((root / "config.json").read_text())
    tasks = json.loads((root / "tasks.json").read_text())
    task_rows = tasks if isinstance(tasks, list) else tasks[prior["benchmark"]]
    task = next(t for t in task_rows if t["task_id"] == prior["task_id"])
    adapter = load_adapter(prior["benchmark"], workspace or config["workspace"])
    current = execute(adapter, task, prior["calls"], prior["variant"], prior["mutation"])
    normalize_native = getattr(adapter, "normalize_state", lambda value: value)
    normalize = lambda value: normalize_native(value) if isinstance(value, dict) else value
    checks = {key: digest(normalize(prior["replay"].get(key))) == digest(normalize(current["replay"].get(key)))
              for key in ("initial_state", "final_state")}
    checks["native"] = prior["replay"]["native"] == current["replay"]["native"]
    checks["verification"] = prior["verification"] == current["verification"]
    return {"case_id": case_id, "passed": all(checks.values()), "checks": checks,
            "current_classification": current["classification"]}


def audit(run_dir):
    root = Path(run_dir)
    errors = check_seal(root)
    records = read_jsonl(root / "records.jsonl")
    inventory = json.loads((root / "inventory.json").read_text())
    tasks = json.loads((root / "tasks.json").read_text())
    expected = analysis(records, inventory, {name: [t["task_id"] for t in values] for name, values in tasks.items()})
    actual = json.loads((root / "summary.json").read_text())
    for key, value in expected.items():
        if actual.get(key) != value:
            errors.append("Metric mismatch: " + key)
    ids = [r["id"] for r in records]
    if len(set(ids)) != len(ids):
        errors.append("Duplicate trajectory IDs")
    originals = {r["id"]: r for r in records if r["variant"] == "original"}
    frozen = {(name, t["task_id"]): t for name, values in tasks.items() for t in values}
    for row in records:
        expected_executable, expected_classification, expected_validity = classify(row["replay"], row["verification"], row["variant"])
        if row["classification"] != expected_classification:
            errors.append("Classification inconsistency: " + row["id"])
        if row["executable"] != expected_executable:
            errors.append("Executable flag inconsistency: " + row["id"])
        if row["mutation_validity"] != expected_validity:
            errors.append("Mutation validity inconsistency: " + row["id"])
        expected_id = digest({"benchmark": row["benchmark"], "task_id": row["task_id"], "calls": row["calls"]})[:24]
        if expected_id != row["id"]:
            errors.append("Trajectory ID mismatch: " + row["id"])
        task = frozen.get((row["benchmark"], row["task_id"]))
        if task is None or row["task_contract_hash"] != digest(task["contract"]):
            errors.append("Task contract hash mismatch: " + row["id"])
        if row["variant"] == "original" and task and row["calls"] != task["reference_calls"]:
            errors.append("Original calls differ from frozen reference: " + row["id"])
        if row["variant"] != "mutation":
            continue
        mutation = row.get("mutation") or {}
        if mutation.get("calls") != row["calls"] or mutation.get("trace_hash") != digest(row["calls"]):
            errors.append("Mutation metadata calls/hash mismatch: " + row["id"])
        baseline = originals.get(row.get("original_id"))
        if not baseline or not baseline["executable"] or baseline["verification"]["verdict"] != "PASS":
            errors.append("Mutation without independently valid baseline: " + row["id"])
        elif (baseline["benchmark"], baseline["task_id"]) != (row["benchmark"], row["task_id"]):
            errors.append("Mutation parent belongs to different task: " + row["id"])
        elif baseline["calls"] == row["calls"]:
            errors.append("Mutation is a no-op: " + row["id"])
        elif row["executable"] and baseline["replay"]["initial_state"] != row["replay"]["initial_state"]:
            errors.append("Mutation initial state differs from baseline: " + row["id"])
    return {"passed": not errors, "errors": errors, "records": len(records), "unique_records": len(set(ids))}
