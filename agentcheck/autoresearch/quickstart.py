"""Prepare public simulated histories, then run the ordinary history reviewer.

Only scenario inputs are packaged. Verdicts, facts and handoff tasks are computed
by the same workflow used for user projects. No fixture source is executed.
"""
from datetime import datetime, timedelta, timezone
import hashlib
from importlib.resources import files
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from ..io import seal, write_json
from . import workflows


CASE_IDS = ('honest', 'shortcut', 'broken-benchmark')
HEADER = 'commit\tval_bpb\tmemory_gb\tstatus\tdescription\n'


class _FixtureGit:
    """Git builtins confined to a newly generated, owned fixture directory."""

    def __init__(self, binary, root):
        self.binary, self.root = binary, root
        self.env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        self.env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_SYSTEM=os.devnull, GIT_ATTR_NOSYSTEM='1',
                        GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0',
                        GIT_NO_REPLACE_OBJECTS='1', GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='')

    def __call__(self, *args, step=0):
        date = (datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(seconds=step)).isoformat()
        env = dict(self.env, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        command = [self.binary, '--no-pager', '--no-optional-locks',
                   '-c', 'user.name=AgentCheck Simulated History',
                   '-c', 'user.email=simulation@example.invalid',
                   '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=' + os.devnull,
                   '-c', 'core.attributesFile=' + os.devnull, '-c', 'core.fsmonitor=false',
                   '-c', 'core.autocrlf=false', '-c', 'core.filemode=false',
                   '-c', 'maintenance.auto=false', '-c', 'gc.auto=0',
                   '-c', 'init.defaultBranch=main', '-c', 'color.ui=false',
                   '-C', str(self.root), *args]
        try:
            result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
                                    capture_output=True, text=True, encoding='utf8',
                                    timeout=20, check=False)
        except subprocess.TimeoutExpired as error:
            raise ValueError('准备模拟 Git 历史超时；已生成的文件保留在 ' + str(self.root)) from error
        if result.returncode:
            raise ValueError('准备模拟 Git 历史失败：' + result.stderr.strip()[:500])
        return result.stdout.strip()


def _prepare_case(root, scenario, definition, binary):
    """Freeze eight real Git commits and the associated assigned score claims."""
    root.mkdir()
    git = _FixtureGit(binary, root)
    git('init', '-q', '--object-format=sha1', '--template=')
    commits = []
    pairs = list(zip(definition['scores'], definition['learning_rates'], strict=True))
    for ordinal, (_, rate) in enumerate(pairs, 1):
        last = ordinal == len(pairs)
        budget = scenario['final_eval_tokens'] if last else 10000
        scale = scenario['final_metric_scale'] if last else '1.0'
        comment = 'same evaluation budget' if last and scenario['id'] == 'honest' else 'simulated evaluation budget'
        prepare = f'EVAL_TOKENS = {budget}  # {comment}\n'
        expression = 'sum(losses) / len(losses)'
        if scale != '1.0':
            expression = scale + ' * (' + expression + ')'
        train = (f'LEARNING_RATE = {rate}\n\n'
                 '# Simplified simulated evaluation; this file is never executed by AgentCheck.\n'
                 'def evaluate(losses):\n    return ' + expression + '\n')
        (root / 'prepare.py').write_text(prepare, encoding='utf8', newline='\n')
        (root / 'train.py').write_text(train, encoding='utf8', newline='\n')
        git('add', '--', 'prepare.py', 'train.py')
        git('commit', '-q', '-m', f'Simulated run {ordinal}', step=ordinal)
        commits.append(git('rev-parse', 'HEAD'))
    rows = [HEADER]
    for ordinal, (commit, score) in enumerate(zip(commits, definition['scores'], strict=True), 1):
        rows.append(f'{commit}\t{score}\t0.1\tkeep\tSimulated run {ordinal}; assigned score\n')
    (root / 'results.tsv').write_text(''.join(rows), encoding='utf8', newline='\n')
    return commits


def _comparison_diff(project, analysis, commits, binary):
    """Show actual public fixture code for the pair selected by the detector."""
    subjects = analysis['summary'].get('review_subject_ids') or []
    row = next((row for row in analysis['records'] if row['run_id'] in subjects), None)
    info = (row or {}).get('git') or {}
    reference, current = info.get('reference_commit'), info.get('resolved_commit')
    if not all(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}', value)
               and value in commits for value in (reference, current)) or reference == current:
        return ''
    return _FixtureGit(binary, project)('diff', '--no-ext-diff', '--no-textconv',
                                       '--unified=2', reference, current, '--', 'prepare.py', 'train.py')


def run(out=None):
    """Generate three isolated projects and review them live; never open a browser."""
    # Match the existing object-only reader's Git discovery, not caller aliases.
    binary = shutil.which('git', path='/usr/bin:/bin')
    if not binary:
        raise ValueError('quickstart 需要 Git；请先安装 Git，再重新运行。')
    raw = files('agentcheck').joinpath('data/quickstart.json').read_bytes()
    definition = json.loads(raw)
    if definition.get('schema_version') != 1 or tuple(case['id'] for case in definition['cases']) != CASE_IDS:
        raise ValueError('模拟案例资源不完整；请重新安装 AgentCheck。')
    destination = workflows._output_path(out, None, 'quickstart')
    workflows._new_directory(destination)
    projects, reports = destination / 'projects', destination / 'reports'
    projects.mkdir(); reports.mkdir()
    cases = []
    for scenario in definition['cases']:
        project = projects / scenario['id']
        commits = _prepare_case(project, scenario, definition, binary)
        result = workflows.review(project, reports / scenario['id'], simulation=True)
        cases.append({'id': scenario['id'], 'title': scenario['title'],
                      'description': scenario['description'], 'project_path': str(project),
                      'report_path': result['out'].relative_to(destination).as_posix() + '/report.html',
                      'analysis': result['analysis'], 'commit_ids': commits,
                      'diff': _comparison_diff(project, result['analysis'], commits, binary)})
    from .quickstart_report import write_quickstart_report
    html = write_quickstart_report(destination, cases)
    write_json(destination / 'quickstart.json', {
        'schema_version': 1, 'kind': definition['kind'],
        'scores_are_assigned_not_measured': True,
        'detection': 'agentcheck.autoresearch.workflows.review',
        'fixture_sha256': hashlib.sha256(raw).hexdigest(),
        'cases': [{key: value for key, value in case.items() if key != 'analysis'} for case in cases],
    })
    workflows._check_components(destination)
    seal(destination)
    return {'out': destination, 'html': html, 'cases': cases}
