"""Explicit dependency-separated checks; never silently turn missing research into PASS."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = {'test_agentdojo.py', 'test_tau2.py', 'test_tau2_pending.py', 'test_reference_policy.py'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', action='append', choices=['core', 'research'], help='Repeat to run both; default core')
    parser.add_argument('--installed', action='store_true', help='Test the installed package from outside the source root')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    groups = list(dict.fromkeys(args.group or ['core']))
    if args.report and args.report.exists():
        parser.error('Report path already exists')
    if not args.installed:
        sys.path.insert(0, str(ROOT))
    files = sorted((ROOT/'tests').glob('test_*.py'))
    report = {'selected_groups': groups, 'mode': 'installed' if args.installed else 'source',
              'groups_not_run': [g for g in ['core', 'research'] if g not in groups],
              'groups': {}, 'new_model_requests': 0,
              'scope': 'Unit/mocked protocol checks separated from optional native replay integration; no model sampling.'}
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='agentcheck-checks-') as tmp:
        if args.installed:
            import os
            os.chdir(tmp)
            os.environ['AGENTCHECK_TEST_INSTALLED'] = '1'
            import agentcheck
            package_path = Path(agentcheck.__file__).resolve()
            if package_path.is_relative_to(ROOT/'agentcheck'):
                raise RuntimeError('--installed requires a noneditable installed package, not the source checkout')
            report['package_runtime'] = str(package_path)
        for group in groups:
            selected = [p for p in files if (p.name in RESEARCH) == (group == 'research')]
            suite = unittest.TestSuite()
            loader = unittest.TestLoader()
            for path in selected:
                suite.addTests(loader.discover(str(ROOT/'tests'), pattern=path.name))
            result = unittest.TextTestRunner(verbosity=2).run(suite)
            report['groups'][group] = {'files': [p.name for p in selected], 'run': result.testsRun,
                'failures': len(result.failures), 'errors': len(result.errors),
                'skipped': [{'test': str(test), 'reason': reason} for test, reason in result.skipped],
                'passed': result.wasSuccessful()}
    report['passed'] = all(v['passed'] for v in report['groups'].values())
    report['elapsed_seconds'] = time.monotonic() - started
    if args.report:
        destination = args.report.resolve() if args.report.is_absolute() else ROOT/args.report
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('x') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    main()
