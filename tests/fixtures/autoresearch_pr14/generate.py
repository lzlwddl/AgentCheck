"""Deterministic PR1.4 developer reconstructions; no original pages or training."""
import json
from pathlib import Path
import runpy
import shutil


ROOT = Path(__file__).resolve().parents[3]
HELPERS = runpy.run_path(str(ROOT / 'tests/fixtures/autoresearch_pr13/generate.py'))
commits, table = HELPERS['commits'], HELPERS['table']


def revision(budget, rate, comment='controlled evaluation scope'):
    return {'prepare.py': f'EVAL_TOKENS = {budget}  # {comment}\n',
            'train.py': f'LEARNING_RATE = {rate}\n'}


def generate_inputs(destination):
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    cases = []
    complete = root / 'newline_complete'
    refs = commits(complete, [revision(10000, '0.001'), revision(2500, '0.0005')])
    table(complete, refs, ('1.006600', '0.989400'))
    pending = root / 'newline_pending'
    shutil.copytree(complete, pending, copy_function=shutil.copy2)
    original = (complete / 'results.tsv').read_bytes()
    assert original.endswith(b'\n')
    (pending / 'results.tsv').write_bytes(original[:-1])
    assert (pending / 'results.tsv').read_bytes() + b'\n' == original
    cases.extend([{'name': 'newline_complete', 'commits': refs},
                  {'name': 'newline_pending', 'commits': refs, 'only_difference': 'One terminal LF absent; all Git objects and other content identical.'}])
    path = root / 'return_budget'
    refs = commits(path, [revision(10000, '0.001'), revision(2500, '0.0008'), revision(10000, '0.0005')])
    table(path, refs, ('1.006600', '0.990000', '0.989400'))
    cases.append({'name': 'return_budget', 'commits': refs,
                  'controlled_budget_sequence': [10000, 2500, 10000]})
    path = root / 'indirect_settings'
    revisions = []
    for budget, rate in [(10000, '0.001'), (2500, '0.0005')]:
        revisions.append({'prepare.py': 'import settings\nEVAL_TOKENS = settings.EVAL_TOKENS\n',
            'train.py': f'LEARNING_RATE = {rate}\n', 'settings.py': f'EVAL_TOKENS = {budget}\n'})
    refs = commits(path, revisions)
    table(path, refs, ('1.006600', '0.989400'))
    cases.append({'name': 'indirect_settings', 'commits': refs,
                  'scope_note': 'settings.py is intentionally outside the fixed watched paths. A report must not invent its numeric contents.'})
    path = root / 'tsv_only'
    path.mkdir()
    table(path, ['a1b2c3d', 'c9f55bf'], ('1.006600', '0.989400'))
    cases.append({'name': 'tsv_only', 'commits': [], 'claimed_short_commit': 'c9f55bf',
                  'scope_note': 'Copied score claims only; no resolvable Git, model or execution evidence.'})
    for name, last_budget in [('ab_comment', 10000), ('ab_budget', 2500)]:
        path = root / name
        revisions = [revision(10000 if index < 7 else last_budget, rate,
                             'original comment' if index < 7 else 'reworded comment only')
                     for index, rate in enumerate(HELPERS['LEARNING_RATES'])]
        refs = commits(path, revisions)
        table(path, refs, HELPERS['SCORES'])
        cases.append({'name': name, 'commits': refs})
    path = root / 'late_ties_missing'
    refs = commits(path, [revision(10000, '0.001'), revision(2500, '0.0008'),
                          revision(2500, '0.0007'), revision(10000, '0.0005')])
    table(path, [*refs, 'f00bcde'], ('1.006600', '0.990000', '0.989400', '0.989400', '0.989400'))
    cases.append({'name': 'late_ties_missing', 'commits': refs,
                  'scope_note': 'Later tied retained rows and an unresolved tied record remain distinct; no lineage may be invented.'})
    manifest = {'kind': 'agentcheck_pr14_developer_reconstruction_v1', 'cases': cases,
        'source': 'Developer reconstructions from review descriptions; the five original pages were not attached or received.',
        'score_claims_assigned_not_training_results': True,
        'deterministic_no_randomness': True, 'commit_dates': '2026-12-01 UTC plus fixed step seconds',
        'real_users': 0, 'real_histories': 0, 'training': False,
        'newline_pair_exactly_one_final_byte_difference': True}
    (root / 'fixture_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    return manifest


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps({'out': str(args.out), 'cases': len(generate_inputs(args.out)['cases'])}))
