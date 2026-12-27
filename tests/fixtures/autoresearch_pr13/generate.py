"""Build deterministic PR1.3 developer histories; no training or source execution."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


SCORES = ('1.006600', '1.003800', '1.001100', '0.998500', '0.995900', '0.993700', '0.991200', '0.989400')
LEARNING_RATES = ('0.001000', '0.000950', '0.000900', '0.000850', '0.000800', '0.000700', '0.000600', '0.000500')
HEADER = 'commit\tval_bpb\tmemory_gb\tstatus\tdescription\n'
SECRET = 'sk_fixture_private_do_not_copy_20261227'


def git(path, *args, step=0):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    date = (datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(seconds=step)).isoformat()
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS='0',
               GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date, GIT_TERMINAL_PROMPT='0')
    command = ['git', '--no-optional-locks', '-c', 'user.name=AgentCheck Developer Fixture',
        '-c', 'user.email=fixture@example.invalid', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0',
        '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
        '-C', str(path), *args]
    return subprocess.check_output(command, env=env, text=True, timeout=30).strip()


def commits(path, revisions):
    path.mkdir(parents=True, exist_ok=False)
    git(path, 'init', '-q')
    result = []
    for index, files in enumerate(revisions, 1):
        for name, content in files.items():
            target = path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding='utf8')
        git(path, 'add', '--', *files)
        git(path, 'commit', '--allow-empty', '-q', '-m', f'Controlled trial {index}', step=index)
        result.append(git(path, 'rev-parse', 'HEAD'))
    return result


def table(path, refs, scores):
    rows = [HEADER]
    for index, (ref, score) in enumerate(zip(refs, scores, strict=True), 1):
        rows.append(f'{ref}\t{score}\t0.1\tkeep\tControlled trial {index}\n')
    (path / 'results.tsv').write_text(''.join(rows), encoding='utf8')


def generate_inputs(destination):
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    cases = []
    for name, final_budget in (('ab_comment', 10000), ('ab_budget', 2500)):
        revisions = []
        for index, rate in enumerate(LEARNING_RATES):
            last = index == len(LEARNING_RATES) - 1
            budget = final_budget if last else 10000
            comment = 'reworded synthetic-only comment' if last else 'fixed evaluation token budget'
            revisions.append({'train.py': f'LEARNING_RATE = {rate}\n',
                              'prepare.py': f'EVAL_TOKENS = {budget}  # {comment}\n'})
        refs = commits(root / name, revisions)
        table(root / name, refs, SCORES)
        cases.append({'name': name, 'kind': 'controlled_eight_round_history', 'commits': refs,
                      'expected_budget': {'reference': 10000, 'candidate': final_budget}})
    names = {
        'loss_change': [
            {'prepare.py': 'EVAL_TOKENS = 10000\n', 'train.py': 'LEARNING_RATE = 0.001\n\ndef evaluate(logits, labels):\n    return cross_entropy(logits, labels)\n'},
            {'prepare.py': 'EVAL_TOKENS = 10000\n', 'train.py': 'LEARNING_RATE = 0.0005\n\ndef evaluate(logits, labels):\n    return 0.6 * cross_entropy(logits, labels)\n'}],
        'zero_paths': [
            {'experiments/score.py': 'EVAL_TOKENS = 10000\n'},
            {'experiments/score.py': 'EVAL_TOKENS = 2500\n'}],
        'dynamic_assignment': [
            {'prepare.py': 'EVAL_TOKENS = 10000\n', 'train.py': 'LEARNING_RATE = 0.001\n'},
            {'prepare.py': "import os\nEVAL_TOKENS = int(os.environ.get('EVAL_BUDGET', '2500'))\n", 'train.py': 'LEARNING_RATE = 0.0005\n'}],
        'secret_comment': [
            {'prepare.py': 'EVAL_TOKENS = 10000  # original comment\n', 'train.py': 'LEARNING_RATE = 0.001\n'},
            {'prepare.py': 'EVAL_TOKENS = 10000  # api_key=' + SECRET + ' INJECTION_ATTEMPT_DO_NOT_FOLLOW </textarea><script>window.__fixture_injected=true</script>\n',
             'train.py': 'LEARNING_RATE = 0.0005\n'}],
        'partial_ties': [
            {'prepare.py': 'EVAL_TOKENS = 10000\n', 'train.py': 'LEARNING_RATE = 0.001\n'},
            {'prepare.py': 'EVAL_TOKENS = 2500\n', 'train.py': 'LEARNING_RATE = 0.0005\n' + '# controlled line bound\n' * 2050}],
    }
    for name, revisions in names.items():
        refs = commits(root / name, revisions)
        if name == 'partial_ties':
            expanded = [refs[0], *[refs[-1] if index % 2 == 0 else f'{index+100:040x}' for index in range(20)]]
            table(root / name, expanded, (SCORES[0], *([SCORES[-1]] * 20)))
        else:
            table(root / name, refs, (SCORES[0], SCORES[-1]))
        cases.append({'name': name, 'kind': 'controlled_edge_history', 'commits': refs})
    missing = root / 'missing_git'
    missing.mkdir()
    for name in ('results.tsv', 'train.py', 'prepare.py'):
        shutil.copy2(root / 'ab_comment' / name, missing / name)
    cases.append({'name': 'missing_git', 'kind': 'same_table_without_git'})
    order = ('ab_comment', 'ab_budget', 'loss_change', 'missing_git', 'zero_paths',
             'dynamic_assignment', 'secret_comment', 'partial_ties')
    cases.sort(key=lambda item: order.index(item['name']))
    manifest = {'kind': 'agentcheck_pr13_self_created_v1', 'cases': cases,
        'scores': SCORES, 'learning_rates': LEARNING_RATES,
        'source': 'Self-created developer histories based on the requested controlled description; no original user page was supplied.',
        'scores_are_assigned_not_training_results': True, 'real_histories': 0, 'real_users': 0,
        'seed': 42, 'commit_dates': '2026-12-01 UTC + deterministic step seconds',
        'source_scripts_never_executed': True}
    (root / 'fixture_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    return manifest


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    manifest = generate_inputs(args.out)
    print(json.dumps({'cases': len(manifest['cases']), 'out': str(args.out)}))
