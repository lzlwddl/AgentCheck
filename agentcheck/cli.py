"""CLI entry point shared by the installed command and python -m agentcheck."""
import argparse
import sys

from . import __version__
from .commands import autoresearch, calendar, research, reward, quickstart, impossible, managed


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    # Preserve the established native `run --config ... --out ...` entry.
    # The delimiter belongs to the managed child's literal command and must
    # never let child arguments choose the host's execution mode.
    if arguments and arguments[0] == 'run':
        before_child = arguments[1:arguments.index('--')] if '--' in arguments else arguments[1:]
        if any(value == '--config' or value.startswith('--config=') for value in before_child):
            arguments[0] = 'research-run'
    parser = argparse.ArgumentParser(
        prog="agentcheck",
        description="Review AutoResearch scores, evaluation-code changes and missing evidence.",
        epilog="First run: agentcheck quickstart\nThen, in your experiment directory: agentcheck autoresearch report .",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="command", required=True, title="commands", metavar="COMMAND")
    quickstart.register(commands)
    managed.register(commands)
    autoresearch.register(commands)
    calendar.register(commands)
    research.register(commands, execute_name='research-run')
    reward.register(commands)
    impossible.register(commands)
    args = parser.parse_args(arguments)
    return args.dispatch(args, parser)
