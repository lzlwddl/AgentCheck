"""CLI entry point shared by the installed command and python -m agentcheck."""
import argparse

from . import __version__
from .commands import autoresearch, calendar, research, reward, quickstart, impossible


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="agentcheck",
        description="Review AutoResearch scores, evaluation-code changes and missing evidence.",
        epilog="First run: agentcheck quickstart\nThen, in your experiment directory: agentcheck autoresearch report .",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="command", required=True, title="commands", metavar="COMMAND")
    quickstart.register(commands)
    autoresearch.register(commands)
    calendar.register(commands)
    research.register(commands)
    reward.register(commands)
    impossible.register(commands)
    args = parser.parse_args(argv)
    return args.dispatch(args, parser)
