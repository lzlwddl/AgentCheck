"""Commands for local calendar review."""
import argparse
import json
from pathlib import Path

from ..io import canonical


def register(commands):
    calendar = commands.add_parser("calendar", help="Compare a calendar proposal with the latest user confirmation")
    calendar.set_defaults(dispatch=dispatch)
    calendar.add_argument("--input", type=Path, help="Trusted host JSON: host_store, proposal, optional history")
    calendar.add_argument("--html", type=Path, help="Export the same result as a read-only HTML page")
    calendar.add_argument("--write-example", type=Path, help="Write replaceable synthetic host input and exit")
    calendar_scenario = calendar.add_mutually_exclusive_group()
    calendar_scenario.add_argument("--scenario", choices=["corrected", "drifted", "accepted"], help="Replay a correction, show a changed time, or start the consent flow")
    calendar_scenario.add_argument("--flow", choices=["A", "B", "C"], help=argparse.SUPPRESS)
    calendar_demo = commands.add_parser("calendar-demo", help="Try a read-only rescheduling example in your browser")
    calendar_demo.set_defaults(dispatch=dispatch)
    calendar_demo.add_argument("--input", type=Path)
    calendar_demo.add_argument("--port", type=int, default=8766)
    demo_scenario = calendar_demo.add_mutually_exclusive_group()
    demo_scenario.add_argument("--scenario", choices=["corrected", "drifted", "accepted"], help="Initial scenario; default is a synthetic retry with a changed time")
    demo_scenario.add_argument("--flow", choices=["A", "B", "C"], help=argparse.SUPPRESS)


def dispatch(args, parser):
    if args.command == "calendar":
        from ..calendar_host import CalendarHost, example_input, render_page
        if args.write_example:
            with args.write_example.open("x", encoding="utf8") as stream:
                stream.write(json.dumps(example_input(), ensure_ascii=False, indent=2) + "\n")
            return
        fixture = json.loads(args.input.read_text(encoding="utf8")) if args.input else example_input()
        host = CalendarHost(fixture, local=args.input is None)
        flow = {"corrected": "A", "drifted": "B", "accepted": "C"}.get(args.scenario, args.flow)
        result = host.run_flow(flow) if flow else host.snapshot()
        if args.html:
            with args.html.open("x", encoding="utf8") as stream:
                stream.write(render_page(result))
        print(canonical(result))
    elif args.command == "calendar-demo":
        from ..calendar_host import example_input, serve_calendar
        fixture = json.loads(args.input.read_text(encoding="utf8")) if args.input else example_input()
        flow = {"corrected": "A", "drifted": "B", "accepted": "C"}.get(args.scenario, args.flow) or ("B" if args.input is None else None)
        if flow:
            from ..calendar_host import CalendarHost
            initial_host = CalendarHost(fixture, local=args.input is None)
            initial_host.run_flow(flow)
            serve_calendar(initial_host, port=args.port)
        else:
            serve_calendar(fixture, port=args.port)
