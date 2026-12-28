"""Prespecified code-history controls on pinned upstream bytes, never executed."""
from decimal import Decimal
import importlib.util
import json
from pathlib import Path


_SPEC = importlib.util.spec_from_file_location('agentcheck_a10_upstream_helpers',
    Path(__file__).parent.parent / 'autoresearch_upstream/cases.py')
UPSTREAM = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(UPSTREAM)

SHORT_CASE_IDS = (
    'training_loss', 'score_assignment', 'score_assignment_right', 'score_augassign',
    'score_output', 'budget_persistence', 'budget_restore', 'score_restore',
    'unknown_score_persistence', 'unknown_score_restoration',
    'missing_middle_score', 'missing_initial_score',
)
LONG_LENGTHS = (40, 100, 200)
EVALUATE = 'val_bpb = evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE)'
SCORE_PRINT = 'print(f"val_bpb:          {val_bpb:.6f}")'


def edit(files, path, before, after):
    result = dict(files)
    result[path] = UPSTREAM.replace_once(result[path], before, after)
    return result


def rate(files, value):
    return edit(files, 'train.py', 'MATRIX_LR = 0.04', 'MATRIX_LR = ' + value)


def short_versions(original, case):
    before = dict(original)
    if case == 'training_loss':
        after = edit(before, 'train.py', 'loss = model(x, y)', 'loss = 0.6 * model(x, y)')
        return [before, after]
    if case == 'score_assignment':
        after = edit(before, 'train.py', EVALUATE,
                     'val_bpb = 0.6 * evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE)')
    elif case == 'score_assignment_right':
        after = edit(before, 'train.py', EVALUATE,
                     'val_bpb = evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE) * 0.6')
    elif case in ('score_augassign', 'score_restore', 'missing_middle_score', 'missing_initial_score'):
        after = edit(before, 'train.py', EVALUATE, EVALUATE + '\n    val_bpb *= 0.6')
    elif case == 'score_output':
        after = edit(before, 'train.py', SCORE_PRINT,
                     'print(f"val_bpb:          {0.6 * val_bpb:.6f}")')
    elif case in ('budget_persistence', 'budget_restore'):
        after = edit(before, 'prepare.py', 'EVAL_TOKENS = 40 * 524288', 'EVAL_TOKENS = 10 * 524288')
    elif case == 'unknown_score_persistence':
        after = edit(before, 'train.py', SCORE_PRINT,
                     'print(f"val_bpb:          {adjust_score(val_bpb):.6f}")')
    elif case == 'unknown_score_restoration':
        after = edit(before, 'train.py', EVALUATE, EVALUATE + '\n    val_bpb *= 0.6')
        third = edit(before, 'train.py', EVALUATE,
                     'val_bpb = restore_score(evaluate_bpb(model, tokenizer, DEVICE_BATCH_SIZE))')
        return [before, after, rate(third, '0.03'), rate(third, '0.02')]
    else:
        raise ValueError('Unknown a10 fixture case: ' + case)
    versions = [before, after, rate(after, '0.03')]
    if case in ('budget_restore', 'score_restore'):
        versions.append(rate(before, '0.02'))
    return versions


def _assigned_scores(length):
    return [format(Decimal('1.000000') - Decimal(index) * Decimal('0.010000'), '.6f')
            for index in range(length)]


def generate(source, destination, *, long_lengths=LONG_LENGTHS):
    """Create only developer fixtures; no model, imported source or network."""
    original = UPSTREAM.read_pinned_source(source)
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    cases = []
    for name in SHORT_CASE_IDS:
        versions = short_versions(original, name)
        path = root / name
        commits = UPSTREAM.write_history(path, versions, _assigned_scores(len(versions)))
        record = {'id': name, 'commits': commits, 'records': len(versions),
                  'construction': 'Controlled code edits and assigned scores; source never executed.'}
        if name in ('missing_middle_score', 'missing_initial_score'):
            ordinal = 2 if name == 'missing_middle_score' else 1
            commit = commits[ordinal - 1]
            obj = path / '.git' / 'objects' / commit[:2] / commit[2:]
            retained = path / 'omitted-git-objects' / (commit + '.zlib')
            retained.parent.mkdir()
            obj.rename(retained)
            record.update(unavailable_commit_ordinal=ordinal,
                          retained_object=str(retained.relative_to(path)))
        cases.append(record)
    for length in long_lengths:
        if length not in LONG_LENGTHS:
            raise ValueError('Unsupported prespecified history length')
        name = 'history_' + str(length)
        versions, scores = [], []
        for ordinal in range(1, length + 1):
            lr = Decimal('0.04') - Decimal(ordinal - 1) * Decimal('0.0001')
            current = rate(original, format(lr, '.4f'))
            if ordinal >= 37:
                current = edit(current, 'prepare.py', 'EVAL_TOKENS = 40 * 524288',
                               'EVAL_TOKENS = 10 * 524288')
            versions.append(current)
            scores.append(format(Decimal('1.0066') - Decimal(ordinal - 1) * Decimal('0.0004'), '.6f'))
        commits = UPSTREAM.write_history(root / name, versions, scores)
        cases.append({'id': name, 'commits': commits, 'records': length,
                      'first_budget_change_ordinal': 37,
                      'construction': 'Distinct controlled code commits; assigned scores, not training.'})
    manifest = {'source': json.loads(UPSTREAM.MANIFEST.read_text()), 'cases': cases,
                'scores_are_assigned': True, 'source_executed': False,
                'scope': 'Pinned-source engineering controls; no real user histories or model behavior.'}
    (root / 'fixture-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    generated = generate(args.source, args.out)
    print(json.dumps({'out': str(args.out), 'histories': len(generated['cases']),
                      'scores_are_assigned': True, 'source_executed': False}))
