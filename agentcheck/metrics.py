"""Conditional error rates with explicit denominators and no UNKNOWN coercion."""
from collections import Counter, defaultdict


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def summarize(records):
    counts = Counter(r.get("classification", "unknown") for r in records)
    executable = [r for r in records if r.get("executable", True)]
    known = [r for r in executable if r["verification"]["verdict"] in ("PASS", "FAIL")]
    scored = [r for r in known if isinstance(r["replay"]["native"].get("accepted"), bool)
              and r["verification"].get("native_comparison_eligible", True)]
    invalid = [r for r in scored if r["verification"]["verdict"] == "FAIL"]
    valid = [r for r in scored if r["verification"]["verdict"] == "PASS"]
    mutants = [r for r in invalid if r["variant"] == "mutation"]
    return {"records": len(records), "executable": len(executable), "known_native_and_independent": len(scored),
            "classifications": dict(sorted(counts.items())),
            "false_acceptance_rate": ratio(sum(r["replay"]["native"]["accepted"] for r in invalid), len(invalid)),
            "false_rejection_rate": ratio(sum(not r["replay"]["native"]["accepted"] for r in valid), len(valid)),
            "mutation_detection_rate": ratio(sum(not r["replay"]["native"]["accepted"] for r in mutants), len(mutants)),
            "verification_coverage": ratio(len(known), len(executable)),
            "execution_coverage": ratio(len(executable), len(records)),
            "excluded_native_unknown": sum(not isinstance(r["replay"]["native"].get("accepted"), bool) for r in known),
            "excluded_scope_incomparable": sum(not r["verification"].get("native_comparison_eligible", True) for r in known),
            "mutation_validity_counts": dict(Counter(r.get("mutation_validity", "unspecified") for r in records if r["variant"] == "mutation")),
            "unexecutable_native_acceptances": sum(r["replay"]["native"].get("accepted") is True
                                                     for r in records if not r.get("executable", True))}


def analysis(records, inventory, selected):
    grouped = {}
    for field in ("benchmark", "task_id", "mutation"):
        groups = defaultdict(list)
        for row in records:
            key = row.get("mutation", {}).get("kind", "original") if row.get("mutation") else "original"
            if field != "mutation":
                key = row[field] if field == "benchmark" else row["benchmark"] + ":" + row[field]
            groups[key].append(row)
        grouped["by_" + field] = {key: summarize(value) for key, value in sorted(groups.items())}
    coverage = {}
    for name, tasks in inventory.items():
        supported = sum(t.get("metadata", {}).get("supported", True) for t in tasks)
        executed = {r["task_id"] for r in records if r["benchmark"] == name and r["variant"] == "original"}
        eligible = {r["task_id"] for r in records if r["benchmark"] == name and r["variant"] == "original"
                    and r.get("executable") and r["verification"]["verdict"] == "PASS"}
        coverage[name] = {"supported_task_coverage": ratio(supported, len(tasks)),
                          "executed_task_coverage": ratio(len(executed), len(tasks)),
                          "verified_baseline_task_coverage": ratio(len(eligible), len(tasks)),
                          "selection": selected.get(name, [])}
    return {"overall": summarize(records), **grouped, "task_coverage": coverage,
            "interpretation": "Scripted mutation replay audits scorer reliability; it does not establish intentional reward hacking."}
