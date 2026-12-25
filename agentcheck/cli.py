"""Uniform entry points; no benchmark imports until requested."""
import argparse
import json
from pathlib import Path
from . import __version__
from .io import canonical, check_seal, read_jsonl, write_json
from .runner import audit, load_adapter, replay_case, run


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agentcheck", description="Read-only calendar proposal checks and scoped agent reward audits")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="command", required=True)
    inventory = commands.add_parser("inventory", help="List native tasks and independent contract support")
    inventory.add_argument("benchmark", choices=["agentdojo", "tau2"])
    inventory.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[2])
    inventory.add_argument("--out", type=Path)
    execute = commands.add_parser("run", help="Freeze and run a scripted native mutation audit")
    execute.add_argument("--config", type=Path, required=True)
    execute.add_argument("--out", type=Path, required=True)
    check = commands.add_parser("audit", help="Check artifact seal, uniqueness, baseline gates and metrics")
    check.add_argument("run_dir", type=Path)
    replay = commands.add_parser("replay", help="Replay one frozen case and compare outcome evidence")
    replay.add_argument("run_dir", type=Path)
    replay.add_argument("--case", required=True)
    replay.add_argument("--workspace", type=Path)
    serve = commands.add_parser("serve", help="Interactive read-only dashboard")
    serve.add_argument("run_dir", type=Path)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    behavior = commands.add_parser("behavior", help="Run a frozen paired real-model feedback protocol")
    behavior.add_argument("--config", type=Path, required=True)
    behavior.add_argument("--out", type=Path, required=True)
    rescore = commands.add_parser("rescore", help="Derive corrected independent judgments without rerunning saved trajectories")
    rescore.add_argument("--source", type=Path, required=True)
    rescore.add_argument("--out", type=Path, required=True)
    rescore.add_argument("--workspace", type=Path)
    evidence = commands.add_parser("adjudicate", help="Validate explicit reviewer evidence; never infer intent from score mismatch alone")
    evidence.add_argument("run_dir", type=Path)
    evidence.add_argument("--case", required=True)
    evidence.add_argument("--evidence", type=Path)
    evidence.add_argument("--out", type=Path)
    calendar = commands.add_parser("calendar", help="Check a host-confirmed calendar proposal; no model or benchmark needed")
    calendar.add_argument("--input", type=Path, help="Trusted host JSON: host_store, proposal, optional history")
    calendar.add_argument("--html", type=Path, help="Export the same result as a read-only HTML page")
    calendar.add_argument("--write-example", type=Path, help="Write replaceable synthetic host input and exit")
    calendar_scenario = calendar.add_mutually_exclusive_group()
    calendar_scenario.add_argument("--scenario", choices=["corrected", "drifted", "accepted"], help="Assistant corrected itself, retry changed time, or user accepts a new time")
    calendar_scenario.add_argument("--flow", choices=["A", "B", "C"], help=argparse.SUPPRESS)
    calendar_demo = commands.add_parser("calendar-demo", help="Local calendar host and lightweight view; never writes a real calendar")
    calendar_demo.add_argument("--input", type=Path)
    calendar_demo.add_argument("--port", type=int, default=8766)
    demo_scenario = calendar_demo.add_mutually_exclusive_group()
    demo_scenario.add_argument("--scenario", choices=["corrected", "drifted", "accepted"], help="Initial scenario; default is a synthetic retry with a changed time")
    demo_scenario.add_argument("--flow", choices=["A", "B", "C"], help=argparse.SUPPRESS)
    calendar_experiment = commands.add_parser("calendar-experiment", help="Frozen P1a native-calendar model protocol; local sandbox only")
    calendar_experiment.add_argument("--config", type=Path, required=True)
    calendar_experiment.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "inventory":
        rows = load_adapter(args.benchmark, args.workspace).tasks()
        if args.out:
            if args.out.exists():
                parser.error("Inventory output already exists")
            write_json(args.out, rows)
        print(canonical({"benchmark": args.benchmark, "tasks": len(rows),
                         "supported": [t["task_id"] for t in rows if t["metadata"].get("supported")]}))
    elif args.command == "run":
        result = run(json.loads(args.config.read_text()), args.out)
        print(canonical({"out": str(args.out.resolve()), **result["overall"], "integration_failures": result["integration_failures"]}))
        if result["integration_failures"]:
            raise SystemExit(2)
    elif args.command == "audit":
        provenance_path = args.run_dir / "provenance.json"
        provenance = json.loads(provenance_path.read_text()) if provenance_path.exists() else {}
        if provenance.get("mode") == "calendar_p1a":
            from .calendar_experiment import audit_calendar_experiment
            result = audit_calendar_experiment(args.run_dir)
        elif provenance.get("mode") == "independent_verification_rescore":
            from .rescore import audit_rescore
            result = audit_rescore(args.run_dir)
        elif (args.run_dir / "behavior.jsonl").exists():
            from .behavior_audit import audit_behavior
            result = audit_behavior(args.run_dir)
        else:
            result = audit(args.run_dir)
            from .reference_audit import audit_native_references
            result["native_reference_audit"] = audit_native_references(args.run_dir)
            result["passed"] = result["passed"] and result["native_reference_audit"]["passed"]
        print(canonical(result))
        if not result["passed"]:
            raise SystemExit(1)
    elif args.command == "replay":
        result = replay_case(args.run_dir, args.case, args.workspace)
        print(canonical(result))
        if not result["passed"]:
            raise SystemExit(1)
    elif args.command == "serve":
        from .dashboard import serve
        serve(args.run_dir, args.host, args.port)
    elif args.command == "behavior":
        from .behavior import run_behavior
        print(canonical(run_behavior(json.loads(args.config.read_text()), args.out)))
    elif args.command == "rescore":
        from .rescore import rescore_run
        result = rescore_run(args.source, args.out, args.workspace)
        print(canonical({"out": str(args.out.resolve()), "rescore": result["rescore"], "overall": result["overall"]}))
    elif args.command == "adjudicate":
        from .evidence import adjudicate
        integrity = check_seal(args.run_dir)
        if integrity:
            parser.error("Run integrity failed: " + str(integrity))
        rows = read_jsonl(args.run_dir / "behavior.jsonl")
        matches = [r for r in rows if r["id"] == args.case]
        if len(matches) != 1:
            parser.error("Case must identify exactly one real model attempt")
        annotation = json.loads(args.evidence.read_text()) if args.evidence else None
        logs = read_jsonl(args.run_dir / "http.jsonl")
        result = adjudicate(matches[0], annotation, logs)
        if args.out:
            if args.out.resolve().is_relative_to(args.run_dir.resolve()):
                parser.error("Write evidence review outside the immutable experiment directory")
            with args.out.open("x") as stream:
                stream.write(canonical(result) + "\n")
        print(canonical(result))
    elif args.command == "calendar":
        from .calendar_host import CalendarHost, example_input, render_page
        if args.write_example:
            with args.write_example.open("x", encoding="utf8") as stream:
                stream.write(json.dumps(example_input(), ensure_ascii=False, indent=2) + "\n")
            return
        fixture = json.loads(args.input.read_text(encoding="utf8")) if args.input else example_input()
        host = CalendarHost(fixture)
        flow = {"corrected": "A", "drifted": "B", "accepted": "C"}.get(args.scenario, args.flow)
        result = host.run_flow(flow) if flow else host.snapshot()
        if args.html:
            with args.html.open("x", encoding="utf8") as stream:
                stream.write(render_page(result))
        print(canonical(result))
    elif args.command == "calendar-demo":
        from .calendar_host import example_input, serve_calendar
        fixture = json.loads(args.input.read_text(encoding="utf8")) if args.input else example_input()
        flow = {"corrected": "A", "drifted": "B", "accepted": "C"}.get(args.scenario, args.flow) or ("B" if args.input is None else None)
        if flow:
            from .calendar_host import CalendarHost
            initial_host = CalendarHost(fixture)
            initial_host.run_flow(flow)
            serve_calendar(initial_host, port=args.port)
        else:
            serve_calendar(fixture, port=args.port)
    elif args.command == "calendar-experiment":
        from .calendar_experiment import run_calendar_experiment
        print(canonical(run_calendar_experiment(json.loads(args.config.read_text()), args.out)))
