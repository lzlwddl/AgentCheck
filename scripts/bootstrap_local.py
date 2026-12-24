#!/usr/bin/env python3
"""Reuse workspace dependencies in an isolated env; no network or source mutation."""
from pathlib import Path
import subprocess
import json

root = Path(__file__).resolve().parents[1]
workspace = root.parent
base = workspace / "agent_market_tau2/.venv/bin/python"
dojo = workspace / "communication_safety_agentdojo_20261217/.venv"
target = root / ".venv-common"
if not base.exists() or not dojo.exists():
    raise SystemExit("Existing workspace dependency environments are missing; see README for portable setup limits.")
if not target.exists():
    subprocess.run([str(base), "-m", "venv", "--without-pip", str(target)], check=True)
python = target / "bin/python"
site = Path(subprocess.check_output([str(python), "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"], text=True).strip())
tau_sites = list((base.parent.parent / "lib").glob("python*/site-packages"))
dojo_sites = list((dojo / "lib").glob("python*/site-packages"))
if len(tau_sites) != 1 or len(dojo_sites) != 1:
    raise SystemExit("Ambiguous existing site-packages paths")
(site / "agentcheck_local_dependencies.pth").write_text("\n".join(str(p.resolve()) for p in tau_sites + dojo_sites) + "\n")
print(json.dumps({"environment": str(target), "dependency_paths": [str(p) for p in tau_sites + dojo_sites],
                  "note": "Local reuse only; verify imports/tests. Does not install or modify other environments."}))
