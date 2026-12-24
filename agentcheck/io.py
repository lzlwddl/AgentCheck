"""Canonical serialization and artifacts without overwriting existing experiments."""
import hashlib
import json
from pathlib import Path


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n")


def read_jsonl(path):
    with Path(path).open() as stream:
        return [json.loads(line) for line in stream if line.strip()]


def state_diff(before, after, path=""):
    """Lossless JSON pointer changes; arrays compared positionally."""
    if type(before) is not type(after):
        return [{"path": path or "/", "before": before, "after": after, "op": "replace"}]
    if isinstance(before, dict):
        result = []
        for key in sorted(before.keys() | after.keys()):
            pointer = path + "/" + str(key).replace("~", "~0").replace("/", "~1")
            if key not in before:
                result.append({"path": pointer, "after": after[key], "op": "add"})
            elif key not in after:
                result.append({"path": pointer, "before": before[key], "op": "remove"})
            else:
                result.extend(state_diff(before[key], after[key], pointer))
        return result
    if isinstance(before, list):
        result = []
        for index in range(max(len(before), len(after))):
            pointer = path + "/" + str(index)
            if index >= len(before):
                result.append({"path": pointer, "after": after[index], "op": "add"})
            elif index >= len(after):
                result.append({"path": pointer, "before": before[index], "op": "remove"})
            else:
                result.extend(state_diff(before[index], after[index], pointer))
        return result
    return [] if before == after else [{"path": path or "/", "before": before, "after": after, "op": "replace"}]


def seal(directory):
    root = Path(directory)
    files = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(root.rglob("*")) if p.is_file() and p != root / "manifest.json"}
    write_json(root / "manifest.json", {"algorithm": "sha256", "files": files})


def check_seal(directory):
    root = Path(directory)
    manifest = json.loads((root / "manifest.json").read_text())
    errors = []
    for name, checksum in manifest["files"].items():
        target = (root / name).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file():
            errors.append(name + ": missing or unsafe")
        elif hashlib.sha256(target.read_bytes()).hexdigest() != checksum:
            errors.append(name + ": changed")
    actual = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and p != root / "manifest.json"}
    errors.extend(name + ": unsealed" for name in sorted(actual - set(manifest["files"])))
    return errors
