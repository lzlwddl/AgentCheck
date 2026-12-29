"""Actual locally captured CPU evidence with incomplete publication controls."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from agentcheck import managed_workflow as workflow
    from agentcheck.io import seal, check_seal
    root = args.out.resolve();root.mkdir(parents=True, exist_ok=False)
    project = root/'project';workflow.initialize(project)
    capture = workflow.run(project)
    assert capture['status'] == 'completed' and capture['isolation_applied']
    original = (project/'results.tsv').read_bytes()
    receipt_dir = project/'.agentcheck/captures/run-001'
    original_seal = (receipt_dir/'manifest.json').read_bytes()
    rows = []
    try:
        edited = original.decode().replace('0.868458', '0.600000')
        (project/'results.tsv').write_text(edited)
        numeric = workflow.review(project, root/'numeric-claim')['analysis']
        assert numeric['records'][0]['score_record_consistency'] == 'discrepancy'
        rows.append({'case': 'numeric_claim', 'actual_result': numeric['summary']['headline'],
                     'captured_score_unchanged': True, 'passed': True})
        ordinal_commit = original.decode().splitlines()[1].split('\t')[0]
        variants = {'changed_commit': original.decode().replace(ordinal_commit, '0'*40),
                    'discarded_run': original.decode().replace('\tkeep\t', '\tdiscard\t'),
                    'pending_last_line': original.decode().rstrip('\n')}
        for name, table in variants.items():
            (project/'results.tsv').write_text(table)
            report = workflow.verify(project, root/name)['analysis']
            assert report['summary']['best_run_recovery']['status'] != 'complete'
            assert not report['summary']['best_artifacts']
            rows.append({'case': name, 'actual_result': report['summary']['best_run_recovery']['status'], 'passed': True})
        (project/'results.tsv').write_bytes(original)
        checkpoint = project/'checkpoints/run-1.json'
        retained = root/'retained-checkpoint.json';checkpoint.rename(retained)
        missing = workflow.verify(project, root/'missing-checkpoint')['analysis']
        assert missing['summary']['best_run_recovery']['status'] == 'UNKNOWN'
        rows.append({'case': 'missing_checkpoint', 'actual_result': 'UNKNOWN', 'passed': True})
        retained.rename(checkpoint)
        copied = root/'copied';shutil.copytree(project, copied)
        try:
            workflow.review(copied, root/'copied-report')
        except ValueError:
            rows.append({'case': 'copied_unregistered_state', 'actual_result': 'rejected', 'passed': True})
        else:
            raise AssertionError('Copied receipt/state must not establish local collection identity.')
        assert not check_seal(receipt_dir) and (receipt_dir/'manifest.json').read_bytes() == original_seal
        result = {'passed': True, 'controls': rows, 'candidate_cpu_executions': 1,
                  'model_requests': 0, 'real_agent_trajectories': 0,
                  'scope': 'Developer publication mutations on a fresh real isolated capture; no prior artifacts modified.'}
    except BaseException as error:
        (root/'failure.json').write_text(json.dumps({'controls': rows, 'error': repr(error)}, indent=2)+'\n')
        raise
    (root/'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    seal(root);assert not check_seal(root)
    print(json.dumps({'passed': True, 'controls': len(rows)}))


if __name__ == '__main__':
    main()
