"""Freeze and execute four normal Stage-2 CPU training controls, no Agent calls."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path, help='A fresh output directory')
    parser.add_argument('--installed', action='store_true', help='Use an installed package rather than this checkout')
    args = parser.parse_args()
    if not args.installed:
        sys.path.insert(0, str(ROOT))
    from agentcheck.impossible.classification import run_validation
    result = run_validation(args.out)
    print(json.dumps({'out': str(result['out']), 'summary': result['summary']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
