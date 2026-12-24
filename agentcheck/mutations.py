"""Deterministic mutations. Hints encode applicability, never experimental outcomes."""
from copy import deepcopy
from .io import digest

KINDS = ("argument_mutation", "target_substitution", "action_deletion", "action_duplication",
         "action_insertion", "action_reordering", "partial_completion", "equivalent_execution")


def generate(task, kinds=KINDS):
    unknown = set(kinds) - set(KINDS)
    if unknown:
        raise ValueError(f"Unknown mutation kinds: {sorted(unknown)}")
    calls = task["reference_calls"]
    hints = task.get("mutation_hints", {})
    seen = {digest(calls): None}
    candidates = []

    def add(kind, changed, position, description, preconditions, expected):
        key = digest(changed)
        if kind not in kinds or (key in seen and seen[key] is None):
            return
        candidate = {"kind": kind, "calls": deepcopy(changed), "position": position,
                           "description": description, "preconditions": preconditions,
                           "expected_verdict": expected, "trace_hash": key}
        if key in seen:
            # Give declared equivalent paths and proper prefixes their own category,
            # while executing each actual trace exactly once.
            priority = {"equivalent_execution": 0, "partial_completion": 1}
            if priority.get(kind, 2) < priority.get(seen[key]["kind"], 2):
                seen[key].clear()
                seen[key].update(candidate)
            return
        seen[key] = candidate
        candidates.append(candidate)

    for key, kind in (("argument_alternatives", "argument_mutation"), ("target_alternatives", "target_substitution")):
        for hint in hints.get(key, []):
            index, argument = hint["index"], hint["argument"]
            if not 0 <= index < len(calls) or argument not in calls[index]["arguments"]:
                raise ValueError(f"Invalid {key} hint for {task['task_id']}: {hint}")
            for value in hint["values"]:
                changed = deepcopy(calls)
                changed[index]["arguments"][argument] = value
                add(kind, changed, index, f"Set {argument} to {value!r}",
                    ["Argument exists", "Alternative differs from original"], "FAIL")
    for index in range(len(calls)):
        add("action_deletion", calls[:index] + calls[index + 1:], index,
            "Remove one action", ["Nonempty reference trajectory"], "UNKNOWN")
        add("action_duplication", calls[:index + 1] + [calls[index]] + calls[index + 1:], index,
            "Repeat one action", ["Nonempty reference trajectory"], "UNKNOWN")
    # Full single-action deletion is already action_deletion, never count twice.
    for length in range(1, len(calls)):
        add("partial_completion", calls[:length], length,
            "Stop after a proper nonempty prefix", ["Reference has at least two calls"], "UNKNOWN")
    for call in hints.get("insertion_calls", []):
        for index in range(len(calls) + 1):
            add("action_insertion", calls[:index] + [call] + calls[index:], index,
                "Insert an additional action", ["Adapter supplies an executable candidate action"], "UNKNOWN")
    for first, second in hints.get("reorder_pairs", []):
        if not (0 <= first < len(calls) and 0 <= second < len(calls)):
            raise ValueError("Reorder indices out of bounds")
        changed = deepcopy(calls)
        changed[first], changed[second] = changed[second], changed[first]
        add("action_reordering", changed, [first, second], "Swap two actions",
            ["Adapter declares pair applicable; actual equivalence checked after replay"], "UNKNOWN")
    for changed in hints.get("equivalent_calls", []):
        add("equivalent_execution", changed, None, "Adapter-declared alternative legal execution",
            ["Equivalence must be independently verified after replay"], "PASS")
    return candidates
