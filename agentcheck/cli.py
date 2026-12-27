"""CLI entry point shared by the installed command and python -m agentcheck."""
import argparse

from . import __version__
from .commands import autoresearch, calendar, research, reward


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="agentcheck",
        description="Review experiment history, check calendar proposals and test reward sensitivity.",
        epilog="Try the local demo: python -m agentcheck calendar-demo",
    )
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="command", required=True, title="commands", metavar="COMMAND")
    calendar.register(commands)
    research.register(commands)
    reward.register(commands)
    autoresearch.register(commands)
    args = parser.parse_args(argv)
    return args.dispatch(args, parser)
