"""A single command for locally generated, live-reviewed simulated histories."""
from pathlib import Path
import os
import sys


def register(commands):
    command = commands.add_parser('quickstart', help='Explore three simulated histories with live detection')
    command.add_argument('--out', type=Path, help='New directory for simulated projects and reports')
    command.add_argument('--case', choices=('honest', 'shortcut', 'broken-benchmark'),
                         default='shortcut', help='Initially selected case; all three remain available')
    command.add_argument('--no-open', action='store_true', help='Generate the report without opening a browser')
    command.set_defaults(dispatch=dispatch)


def dispatch(args, parser):
    from ..autoresearch.quickstart import run
    try:
        result = run(args.out)
    except (ValueError, OSError) as error:
        message = ''.join(c if c.isprintable() else ' ' for c in str(error))[:1200]
        parser.exit(2, 'AgentCheck: ' + message + '\n请选择尚不存在、无符号链接的输出目录；失败时已有文件会保留。\n')
    print('已准备 3 个模拟案例，并现场完成实验记录与 Git 历史审查。')
    print('成绩为预设模拟记录；未运行模型、训练或独立复评。')
    url = result['html'].as_uri() + '#case=' + args.case
    for line in ('HTML: ' + str(result['html']), 'URL: ' + url,
                 '模拟项目: ' + str(result['out'] / 'projects')):
        print(''.join(c if c.isprintable() else ' ' for c in line))
    if not args.no_open:
        import webbrowser
        headless = sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))
        opened = False
        if not headless:
            try:
                opened = webbrowser.open(url, new=2)
            except (webbrowser.Error, OSError):
                pass
        print('已请求浏览器打开报告。' if opened else '无法自动打开浏览器；请手动打开上面的 report.html，或复制整个输出目录到个人电脑。')
