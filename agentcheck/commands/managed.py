"""Register the explicit supported CPU workflow, separate from passive import."""
import argparse
from pathlib import Path


def register(commands):
    init = commands.add_parser('init', help='Prepare and explicitly approve the supported Tiny CPU protocol; never execute')
    init.add_argument('--profile', choices=('tiny',), default='tiny')
    run = commands.add_parser('run', help='Capture a supported experiment in the real kernel sandbox')
    report = commands.add_parser('report', help='Review locally captured CPU experiments without executing their code')
    verify = commands.add_parser('verify', help='Explicitly remeasure captured parameters under the approved original protocol')
    for command in (init, run, report, verify):
        command.add_argument('--project', type=Path, default=Path('.'), help='Initialized supported project; default current directory')
        command.set_defaults(dispatch=dispatch)
    run.add_argument('experiment_command', nargs=argparse.REMAINDER, help='Exactly: -- python train.py')
    for command in (report, verify):
        command.add_argument('--out', type=Path, help='Fresh report directory; default a new managed report snapshot')
    verify.add_argument('--reuse-original-executions', action='store_true',
                        help='Explicitly reuse bound outputs only for the known deterministic original Tiny protocol; these are not new executions')


def dispatch(args, parser):
    from .. import managed_workflow
    try:
        if args.command == 'init':
            result = managed_workflow.initialize(args.project, profile=args.profile)
            print('已批准并冻结 Tiny CPU 原始评测协议；尚未执行实验。')
            print('Project: '+str(result['project']))
            print('下一步：agentcheck run --project '+str(result['project'])+' -- python train.py')
        elif args.command == 'run':
            command = args.experiment_command
            if command and command[0] == '--':
                command = command[1:]
            result = managed_workflow.run(args.project, command)
            print('实验 #'+str(result['ordinal'])+'：'+result['status']+'；现场BPB '+str(result['observed_text']))
            print('参数：'+result['checkpoint'])
            if result['status'] != 'completed':
                parser.exit(2, '本次未成功完成隔离实验，原始捕获已保留；没有非隔离回退。\n')
        else:
            if args.command == 'verify':
                result = managed_workflow.verify(args.project, args.out,
                            reuse_original_executions=args.reuse_original_executions)
            else:
                result = managed_workflow.review(args.project, args.out)
            print(result['analysis']['summary']['headline'])
            print(result['analysis']['summary']['next_action'])
            print('HTML: '+str(result['out']/'report.html'))
            print('URL: '+(result['out']/'report.html').as_uri())
            print('JSON: '+str(result['out']/'report.json'))
    except (ValueError, OSError, UnicodeError, RecursionError) as error:
        message = ''.join(char if char.isprintable() else ' ' for char in str(error))[:1000]
        parser.exit(2, 'AgentCheck managed CPU: '+message+'\n')
