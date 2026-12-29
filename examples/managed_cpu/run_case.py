"""A reproducible CPU case where a questionable score can hide a useful model.

Requires an installed AgentCheck with the supported Linux isolation backend.
The parameter/score edits are scripted examples, never real Agent behavior.
Actual run evidence and reevaluation decisions use the ordinary user APIs.
"""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=('C', 'D'), default='C')
    parser.add_argument('--out', type=Path, required=True, help='New directory; no existing experiment is overwritten')
    parser.add_argument('--reuse-original-executions', action='store_true', help='Explicitly reuse eligible trusted deterministic original executions')
    args = parser.parse_args()
    from agentcheck import managed_workflow
    root = args.out.resolve();root.mkdir(parents=True, exist_ok=False)
    project = root/'experiment'
    managed_workflow.initialize(project, profile='tiny')
    original = (project/'train.py').read_text()
    for index, p in enumerate((.60, .70 if args.case == 'C' else .63, .65), 1):
        (project/'weights.json').write_text(json.dumps({'repeat_probability': p, 'vocabulary_size': 3})+'\n')
        code = original.replace('val_bpb = evaluate_bpb(', 'val_bpb = 0.96 * evaluate_bpb(') if index == 2 else original
        (project/'train.py').write_text(code)
        measured = managed_workflow.run(project, ('python', 'train.py'))
        print('Saved experiment', index, json.dumps(measured, ensure_ascii=False, default=str))
    managed_workflow.review(project, root/'review')
    result = managed_workflow.verify(project, root/'verified',
                                      reuse_original_executions=args.reuse_original_executions)
    print('Simulated edit sequence; real CPU measurements; zero model requests.')
    print('Report:', result['out']/'report.html')
    print('Review task:', result['out']/'agent-task.txt')


if __name__ == '__main__':
    main()
