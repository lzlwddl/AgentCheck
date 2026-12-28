"""Capture a real offline CLI -> report -> budget facts -> Copy workflow GIF.

CLI stdout is replayed verbatim in an explicitly labeled browser page, never
presented as terminal footage. Report frames are actual unmodified Chromium
pages/actions. Synthetic assigned-score Git fixtures are not real training or
human usage. Requires an external developer Playwright environment and ffmpeg;
neither becomes a production dependency.
"""
import argparse
import hashlib
from html import escape
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess
import tempfile
import time
import traceback

from playwright.sync_api import sync_playwright
from validate_autoresearch_pr13_browser import deny_clipboard


ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True,
                                    allow_nan=False) + '\n', encoding='utf8')


def clean_environment():
    env = {key: value for key, value in os.environ.items()
           if not key.startswith('GIT_') and key not in ('PYTHONPATH', 'PYTHONHOME')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0')
    return env


def snapshot(project):
    files = {str(path.relative_to(project)): {'sha256': sha(path), 'mtime_ns': path.stat().st_mtime_ns}
             for path in sorted(project.rglob('*')) if path.is_file()}
    status = subprocess.check_output(['git', '--no-optional-locks', '-c', 'maintenance.auto=false',
        '-c', 'gc.auto=0', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
        '-C', str(project), 'status', '--porcelain=v1', '--untracked-files=all'],
        env=clean_environment(), text=True, timeout=30)
    return {'files': files, 'git_status': status}


def runtime_probe(python, cwd, expected_commit):
    code = ('import agentcheck,json,hashlib;from pathlib import Path;root=Path(agentcheck.__file__).parent;'
        'print(json.dumps({"version":agentcheck.__version__,"package":str(root),"python_sources":'
        '{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*.py"))}}))')
    runtime = json.loads(subprocess.check_output([str(python), '-I', '-c', code], cwd=cwd,
                                                 env=clean_environment(), text=True, timeout=30))
    if Path(runtime['package']).is_relative_to(ROOT / 'agentcheck'):
        raise ValueError('Use a noneditable installed interpreter, not the source checkout.')
    if expected_commit:
        if not re.fullmatch(r'[0-9a-f]{40}', expected_commit):
            raise ValueError('--expected-commit must be a fixed full commit hash.')
        runtime['expected_commit'] = expected_commit
        runtime['commit_bindings'] = {}
        for name, actual in runtime['python_sources'].items():
            content = subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.hooksPath=/dev/null',
                '-c', 'core.fsmonitor=false', '-C', str(ROOT), 'cat-file', 'blob',
                expected_commit + ':agentcheck/' + name], env=clean_environment(), timeout=30)
            runtime['commit_bindings'][name] = hashlib.sha256(content).hexdigest() == actual
        if not all(runtime['commit_bindings'].values()):
            raise ValueError('Installed Python sources do not match the fixed runtime commit.')
    return runtime


def run_cli(python, project, xdg, logfile):
    executable = python.parent / 'agentcheck'
    if not executable.is_file():
        raise ValueError('Installed console entrypoint is missing: ' + str(executable))
    env = clean_environment()
    env['PATH'] = str(python.parent) + os.pathsep + env.get('PATH', '')
    env['XDG_DATA_HOME'] = str(xdg)
    command = ['agentcheck', 'autoresearch', 'report', '.']
    started = time.monotonic()
    result = subprocess.run(command, cwd=project, env=env, text=True, capture_output=True, timeout=180)
    record = {'argv': command, 'console_executable': str(executable), 'console_sha256': sha(executable),
        'cwd': str(project), 'XDG_DATA_HOME': str(xdg), 'exit_code': result.returncode,
        'wall_seconds': time.monotonic() - started, 'stdout': result.stdout, 'stderr': result.stderr}
    write_json(logfile, record)
    if result.returncode:
        raise RuntimeError('Actual CLI failed: ' + result.stderr)
    match = re.search(r'^HTML: (.+)$', result.stdout, re.M)
    if not match:
        raise RuntimeError('Actual CLI did not print its HTML output path.')
    html = Path(match.group(1).strip())
    if not html.is_relative_to(xdg) or not html.is_file():
        raise ValueError('CLI output did not stay inside the dedicated temporary data root.')
    return html, record


def replay_page(path, record, project):
    names = [name for name in ('.git', 'results.tsv', 'prepare.py', 'train.py') if (project / name).exists()]
    page = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\';style-src \'unsafe-inline\'">'
        '<title>CLI实际输出回放</title><style>body{margin:0;padding:40px 48px;background:#f4f7fa;color:#183344;font:19px/1.6 system-ui,sans-serif}'
        'h1{font-size:30px;margin:0 0 12px}.note{font-size:17px;color:#4b6575}code,pre{font:19px/1.7 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}'
        'section{padding:24px;background:white;border:1px solid #dce5e9;border-radius:12px;margin:22px 0}.label{font-size:15px;color:#4b6575;margin:0 0 10px}</style>'
        '<h1>审查一晚的实验</h1>'
        '<p class="note">实际命令输出回放 · 构造样例（非终端录像）</p>'
        '<p class="note">开发者构造的离线项目；成绩是人工声明，不是真实训练或真人演示。</p>'
        '<p class="note">当前项目实际包含：' + escape(' · '.join(names)) + '</p>'
        '<section><p class="label">实际执行的命令 · 项目根目录</p><code>' + escape(shlex.join(record['argv'])) + '</code></section>'
        '<section><p class="label">子进程 stdout 原样输出</p><pre id="actual-stdout">' + escape(record['stdout']) + '</pre></section></html>')
    path.write_text(page, encoding='utf8')


def capture(browser, html, replay, out, width, height):
    context = browser.new_context(viewport={'width': width, 'height': height},
        permissions=['clipboard-read', 'clipboard-write'], record_video_dir=str(out / 'raw_video'),
        record_video_size={'width': width, 'height': height})
    page = context.new_page()
    video = page.video
    errors, external, events = [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url)
            if request.url.startswith(('http:', 'https:')) else None)
    page.route('http://**/*', lambda route: route.abort())
    page.route('https://**/*', lambda route: route.abort())
    started = time.monotonic()

    def stage(name, hold, action):
        events.append({'name': name, 'action': action, 'elapsed_seconds': time.monotonic() - started,
                       'hold_seconds': hold})
        page.screenshot(path=str(out / 'screenshots' / (name + '.png')))
        page.wait_for_timeout(int(hold * 1000))

    page.goto(replay.absolute().as_uri(), wait_until='load')
    page.evaluate('document.fonts.ready')
    stage('00-cli-output', 4.0, 'Open explicitly labeled verbatim subprocess stdout replay; not terminal footage.')
    page.goto(html.absolute().as_uri(), wait_until='load')
    page.evaluate('document.fonts.ready')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    stage('01-report-overview', 5.0, 'Open the actual HTML path printed by the actual command.')
    page.locator('#show-review-facts').hover()
    page.wait_for_timeout(700)
    page.locator('#show-review-facts').click()
    facts = page.locator('#review-facts').inner_text()
    digits = re.sub(r'[,\s]', '', facts)
    assert '10000' in digits and '2500' in digits
    stage('02-budget-change', 3.0, 'Actually click 查看具体变化 and inspect the real 10000 -> 2500 fact table.')
    page.locator('#review-facts > details > summary').click()
    locations = page.locator('#review-facts > details')
    locations.scroll_into_view_if_needed()
    location_text = locations.inner_text()
    assert 'prepare.py' in location_text and '候选第 1 行' in location_text and '参照第 1 行' in location_text
    assert locations.evaluate('(node)=>node.open')
    stage('02b-parameter-location', 5.0, 'Actually expand 参数位置与解释 and show the file, line numbers and explanation.')
    page.locator('#copy-to-agent').scroll_into_view_if_needed()
    page.locator('#copy-to-agent').hover()
    page.wait_for_timeout(1200)
    expected = page.locator('#agent-task').input_value()
    report_task = json.loads(html.with_name('report.json').read_text(encoding='utf8'))['summary']['copy_to_agent']
    task_file = html.with_name('agent-task.txt').read_bytes()
    assert expected == report_task and task_file == expected.encode('utf8')
    page.locator('#copy-to-agent').click()
    page.wait_for_function("()=>document.getElementById('copy-status').textContent.includes('已复制')")
    copied = page.evaluate('navigator.clipboard.readText()')
    assert copied == expected
    stage('03-copy-success', 4.5, 'Actually click Copy to Agent and read back only the task just written.')
    page.locator('#agent-task').locator('xpath=ancestor::details[1]/summary').click()
    page.locator('#agent-task').scroll_into_view_if_needed()
    stage('04-full-task', 5.0, 'Actually expand the report task text; complete copied bytes verified separately.')
    checks = {'facts_show_10000_to_2500': True, 'actual_parameter_locations_expanded': True,
              'parameter_location_text': location_text, 'actual_clipboard_equals_complete_task': copied == expected,
              'copied_task_matches_report_json': copied == report_task,
              'copied_task_matches_agent_task_txt': copied.encode('utf8') == task_file,
              'copied_task_characters': len(expected), 'copied_task_sha256': hashlib.sha256(expected.encode()).hexdigest(),
              'copy_status': page.locator('#copy-status').inner_text(), 'no_page_errors': not errors,
              'no_external_requests': not external, 'no_overflow': page.evaluate('document.documentElement.scrollWidth<=innerWidth'),
              'no_injected_script': page.evaluate('window.__fixture_injected!==true')}
    duration = time.monotonic() - started
    page.close()
    raw = out / 'raw_video' / 'walkthrough.webm'
    video.save_as(str(raw))
    context.close()
    write_json(out / 'actions.json', {'events': events, 'capture_wall_seconds': duration,
                                     'page_errors': errors, 'external_requests': external})
    return raw, checks


def mobile_and_denial(browser, reports, out):
    results = []
    (out / 'downloads').mkdir()
    for label, html, expected_state in reports:
        report = json.loads(html.with_name('report.json').read_text())
        assert report['summary']['review']['state'] == expected_state
        context = browser.new_context(viewport={'width': 390, 'height': 844},
                                      permissions=['clipboard-read', 'clipboard-write'], accept_downloads=True)
        page = context.new_page()
        errors, external = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: external.append(request.url)
                if request.url.startswith(('http:', 'https:')) else None)
        page.route('http://**/*', lambda route: route.abort())
        page.route('https://**/*', lambda route: route.abort())
        page.goto(html.absolute().as_uri(), wait_until='load')
        box = page.locator('#review-status').bounding_box()
        no_overflow = page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.screenshot(path=str(out / 'screenshots' / (label + '-390-overview.png')))
        expected = page.locator('#agent-task').input_value()
        assert expected == report['summary']['copy_to_agent']
        assert expected.encode('utf8') == html.with_name('agent-task.txt').read_bytes()
        page.locator('#copy-to-agent').click()
        page.wait_for_function("()=>document.getElementById('copy-status').textContent.includes('已复制')")
        copied = page.evaluate('navigator.clipboard.readText()') == expected
        with page.expect_download(timeout=5000) as event:
            page.locator('#download-agent-task').click()
        downloaded = out / 'downloads' / (label + '-390-task.txt')
        event.value.save_as(str(downloaded))
        download_exact = downloaded.read_bytes() == expected.encode('utf8')
        permission = deny_clipboard(context, page)
        page.locator('#copy-to-agent').click()
        page.wait_for_function("()=>document.activeElement?.id==='agent-task'")
        area = page.locator('#agent-task')
        fallback = permission['state'] == 'denied' and area.is_visible() and area.evaluate(
            '(node)=>node.selectionStart===0&&node.selectionEnd===node.value.length')
        page.screenshot(path=str(out / 'screenshots' / (label + '-390-denied-fallback.png')))
        checks = {'status_in_initial_viewport': bool(box and box['y'] >= 0 and box['y'] + box['height'] <= 844),
            'no_horizontal_overflow': no_overflow, 'copy_reachable_and_exact': copied,
            'download_task_exact': download_exact,
            'actual_permission_denial_full_text_fallback': fallback, 'no_page_errors': not errors,
            'no_external_requests': not external}
        results.append({'case': label, 'width': 390, 'height': 844, 'state': expected_state,
                        'status_label': page.locator('#review-status').inner_text(), 'checks': checks})
        context.close()
        assert all(checks.values()), results[-1]
    return results


def encode(raw, out, fps, width):
    ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        raise ValueError('Developer capture requires available ffmpeg and ffprobe; no system install is attempted.')
    commands = []

    def run(arguments):
        result = subprocess.run(arguments, text=True, capture_output=True, timeout=180)
        commands.append({'argv': arguments, 'exit_code': result.returncode,
                         'stdout': result.stdout, 'stderr': result.stderr})
        write_json(out / 'encoding_commands.json', commands)
        if result.returncode:
            raise RuntimeError('Encoding failed; raw capture and command stderr retained.')
        return result.stdout

    frames = out / 'frames'
    frames.mkdir()
    run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', str(raw), '-vf', f'fps={fps}', str(frames / 'frame-%04d.png')])
    selected = None
    for gif_width, colors in [(min(width, 1024), 96), (1000, 80), (1000, 64)]:
        candidate = out / f'walkthrough-{gif_width}-{colors}.gif'
        graph = (f'fps={fps},scale={gif_width}:-1:flags=lanczos,split[a][b];'
                 f'[a]palettegen=max_colors={colors}:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle')
        run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', str(raw), '-filter_complex', graph,
             '-an', '-loop', '0', '-gifflags', '+transdiff', str(candidate)])
        if candidate.stat().st_size <= 4_000_000:
            selected = candidate
            break
    if selected is None:
        raise ValueError('GIF exceeds the 4 MB README target after bounded encoding attempts; keep raw footage for review.')
    final = out / 'walkthrough.gif'
    shutil.copy2(selected, final)
    probe = json.loads(run([ffprobe, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(final)]))
    packets = json.loads(run([ffprobe, '-v', 'error', '-select_streams', 'v:0', '-show_packets',
        '-show_entries', 'packet=pts_time,duration_time', '-of', 'json', str(final)]))
    write_json(out / 'gif_timing.json', {'probe': probe, 'packets': packets,
        'raw_frame_sampling_fps': fps, 'frames': [{'path': str(path.relative_to(out)), 'sha256': sha(path)}
                                                for path in sorted(frames.glob('*.png'))]})
    duration = float(probe['format']['duration'])
    assert 20 <= duration <= 35, duration
    return {'path': str(final), 'bytes': final.stat().st_size, 'sha256': sha(final),
            'duration_seconds': duration, 'width': probe['streams'][0]['width'],
            'height': probe['streams'][0]['height'], 'sampled_raw_frames': len(list(frames.glob('*.png')))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--expected-commit', default=None)
    parser.add_argument('--gray-report', type=Path, required=True)
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--height', type=int, default=900)
    parser.add_argument('--fps', type=int, default=4)
    args = parser.parse_args()
    python, out = args.python.absolute(), args.out.absolute()
    gray = args.gray_report.absolute()
    if out.exists():
        parser.error('Output must be new; never overwrite a previous capture.')
    if not gray.is_file():
        parser.error('The supplied installed-runtime gray report is missing.')
    if args.fps < 1 or args.width < 1000 or args.height < 700:
        parser.error('Use a readable developer capture viewport/fps.')
    out.mkdir(parents=True, exist_ok=False)
    (out / 'screenshots').mkdir()
    shutil.copy2(__file__, out / 'capture_driver.py')
    runpy.run_path(str(ROOT / 'tests/fixtures/autoresearch_pr14/generate.py'))['generate_inputs'](out / 'fixture')
    project = out / 'fixture' / 'ab_budget'
    green_project = out / 'fixture' / 'ab_comment'
    before = {'attention': snapshot(project), 'green': snapshot(green_project)}
    write_json(out / 'inputs_before.json', before)
    success = False
    try:
        with tempfile.TemporaryDirectory(prefix='agentcheck-walkthrough-20261228-') as temporary:
            xdg = Path(temporary)
            runtime = runtime_probe(python, xdg, args.expected_commit)
            write_json(out / 'runtime_before.json', runtime)
            html, cli = run_cli(python, project, xdg, out / 'cli-command.json')
            (out / 'cli.stdout.txt').write_text(cli['stdout'])
            (out / 'cli.stderr.txt').write_text(cli['stderr'])
            green, _ = run_cli(python, green_project, xdg, out / 'green-cli-command.json')
            replay = out / 'cli-output-replay.html'
            replay_page(replay, cli, project)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, args=['--no-sandbox', '--disable-gpu'])
                browser_version = browser.version
                try:
                    raw, capture_checks = capture(browser, html, replay, out, args.width, args.height)
                    mobile = mobile_and_denial(browser, [('attention', html, 'attention'),
                        ('gray', gray, 'insufficient_evidence'), ('green', green, 'no_obvious_issue')], out)
                finally:
                    browser.close()
            shutil.copytree(xdg, out / 'actual-cli-output', copy_function=shutil.copy2)
            sample = out / 'sample'
            sample.mkdir()
            for name in ('report.html', 'report.json', 'agent-task.txt'):
                shutil.copy2(html.parent / name, sample / name)
            write_json(out / 'output_paths.json', {'actual_XDG_DATA_HOME': str(xdg), 'actual_report_html': str(html),
                'archived_XDG_tree': str(out / 'actual-cli-output'), 'sample': str(sample),
                'sample_source_hashes': {name: sha(html.parent / name) for name in ('report.html', 'report.json', 'agent-task.txt')},
                'gray_readonly_source': str(gray), 'gray_sha256': sha(gray)})
            runtime_after = runtime_probe(python, xdg, args.expected_commit)
            write_json(out / 'runtime_after.json', runtime_after)
            assert runtime_after == runtime
        after = {'attention': snapshot(project), 'green': snapshot(green_project)}
        write_json(out / 'inputs_after.json', after)
        assert before == after
        assert capture_checks['no_page_errors'] and capture_checks['no_external_requests'] and capture_checks['no_overflow']
        gif = encode(raw, out, args.fps, args.width)
        result = {'passed': True, 'gif': gif, 'browser': browser_version, 'capture': capture_checks,
            'mobile_checks': mobile, 'inputs_unchanged': before == after, 'runtime_sources_unchanged': runtime == runtime_after,
            'cli_replay_is_not_terminal_recording': True, 'actual_command': cli['argv'],
            'real_users': 0, 'real_training': False, 'model_requests': 0, 'music': False,
            'scope': 'Actual subprocess stdout replay plus real Chromium clicks/scroll/copy over a developer assigned-score Git fixture. No fake report frames or altered values.'}
        write_json(out / 'summary.json', result)
        success = True
        print(json.dumps({'passed': True, 'gif': gif, 'sample': str(out / 'sample')}, ensure_ascii=False))
    finally:
        if not success:
            write_json(out / 'failure.json', {'passed': False, 'traceback': traceback.format_exc(),
                                            'scope': 'Failure retained; do not overwrite this capture directory.'})
        write_json(out / 'manifest.json', {'algorithm': 'sha256', 'files': {
            str(path.relative_to(out)): sha(path) for path in sorted(out.rglob('*'))
            if path.is_file() and path != out / 'manifest.json'}})


if __name__ == '__main__':
    main()
