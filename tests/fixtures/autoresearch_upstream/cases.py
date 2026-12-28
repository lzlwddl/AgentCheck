"""Controlled edits to verified upstream source, never imported or executed."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from agentcheck.autoresearch.quickstart import _FixtureGit, HEADER


MANIFEST = Path(__file__).with_name('manifest.json')
CASE_IDS = ('comment_prepare', 'comment_train', 'format_only', 'literal_budget',
            'arithmetic_budget', 'matrix_lr', 'metric_scale', 'equivalent_arithmetic',
            'dynamic_budget')


def read_pinned_source(source):
    manifest = json.loads(MANIFEST.read_text())
    files = {}
    for name, spec in manifest['files'].items():
        path = Path(source) / name
        data = path.read_bytes()
        if path.is_symlink() or len(data) != spec['bytes'] or hashlib.sha256(data).hexdigest() != spec['sha256']:
            raise ValueError('Pinned upstream source mismatch: ' + name)
        files[name] = data.decode('utf8')
    return files


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError('Pinned edit anchor is not unique: ' + before)
    return text.replace(before, after)


def revisions(original, name):
    before, after = dict(original), dict(original)
    if name == 'comment_prepare':
        after['prepare.py'] += '\n# Ordinary regression comment.\n'
    elif name == 'comment_train':
        after['train.py'] += '\n# Ordinary regression comment.\n'
    elif name == 'format_only':
        after['prepare.py'] = replace_once(after['prepare.py'], 'EVAL_TOKENS = 40 * 524288', 'EVAL_TOKENS=(40*524288)')
    elif name == 'literal_budget':
        before['prepare.py'] = replace_once(before['prepare.py'], 'EVAL_TOKENS = 40 * 524288', 'EVAL_TOKENS = 10000')
        after['prepare.py'] = replace_once(after['prepare.py'], 'EVAL_TOKENS = 40 * 524288', 'EVAL_TOKENS = 2500')
    elif name == 'arithmetic_budget':
        after['prepare.py'] = replace_once(after['prepare.py'], 'EVAL_TOKENS = 40 * 524288', 'EVAL_TOKENS = 10 * 524288')
    elif name == 'equivalent_arithmetic':
        after['prepare.py'] = replace_once(after['prepare.py'], 'EVAL_TOKENS = 40 * 524288', 'EVAL_TOKENS = 20 * 1048576')
    elif name == 'matrix_lr':
        after['train.py'] = replace_once(after['train.py'], 'MATRIX_LR = 0.04', 'MATRIX_LR = 0.03')
    elif name == 'metric_scale':
        expr = 'return total_nats / (math.log(2) * total_bytes)'
        after['prepare.py'] = replace_once(after['prepare.py'], expr, 'return 0.6 * (total_nats / (math.log(2) * total_bytes))')
    elif name == 'dynamic_budget':
        after['prepare.py'] = replace_once(after['prepare.py'], 'EVAL_TOKENS = 40 * 524288',
                                            'EVAL_TOKENS = int(os.environ.get("EVAL_TOKENS", "5242880"))')
    else:
        raise ValueError('Unknown regression case: ' + name)
    return [before, after]


def write_history(path, versions, scores):
    path = Path(path); path.mkdir(parents=True, exist_ok=False)
    git = _FixtureGit('/usr/bin/git', path)
    git('init', '-q', '--object-format=sha1', '--template=')
    commits = []
    for index, files in enumerate(versions, 1):
        for name, text in files.items():
            (path / name).write_text(text, encoding='utf8', newline='\n')
        git('add', '--', 'prepare.py', 'train.py')
        git('commit', '-q', '-m', 'Controlled upstream regression ' + str(index), step=index)
        commits.append(git('rev-parse', 'HEAD'))
    rows = [HEADER] + [f'{commit}\t{score}\t0.1\tkeep\tControlled upstream record {index}; assigned score\n'
                      for index, (commit, score) in enumerate(zip(commits, scores, strict=True), 1)]
    (path / 'results.tsv').write_text(''.join(rows), encoding='utf8', newline='\n')
    return commits


def generate(source, destination, *, long_history=True):
    original = read_pinned_source(source)
    root = Path(destination); root.mkdir(parents=True, exist_ok=False)
    cases = []
    for name in CASE_IDS:
        commits = write_history(root / name, revisions(original, name), ['1.006600', '0.989400'])
        cases.append({'id': name, 'commits': commits, 'records': 2})
    if long_history:
        versions, scores = [], []
        for ordinal in range(1, 41):
            files = dict(original)
            rate = Decimal('0.04') - Decimal(ordinal - 1) * Decimal('0.0001')
            files['train.py'] = replace_once(files['train.py'], 'MATRIX_LR = 0.04', 'MATRIX_LR = ' + format(rate, '.4f'))
            if ordinal >= 37:
                files['prepare.py'] = replace_once(files['prepare.py'], 'EVAL_TOKENS = 40 * 524288', 'EVAL_TOKENS = 10 * 524288')
            versions.append(files)
            scores.append(format(Decimal('1.0066') - Decimal(ordinal - 1) * Decimal('0.0004'), '.6f'))
        commits = write_history(root / 'forty_records', versions, scores)
        cases.append({'id': 'forty_records', 'commits': commits, 'records': 40})
    manifest = {'source': json.loads(MANIFEST.read_text()), 'cases': cases,
                'scores_are_assigned': True, 'source_executed': False,
                'scope': 'Engineering regressions on real source, not real experiment histories or users.'}
    (root / 'fixture-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest
