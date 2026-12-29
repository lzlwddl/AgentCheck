"""Register offline AutoResearch commands without loading their runtime."""
from pathlib import Path
import sys


def register(commands):
    command=commands.add_parser('autoresearch',help='Review existing results or run a synthetic CPU demo')
    actions=command.add_subparsers(dest='autoresearch_action',required=True)
    demo=actions.add_parser('demo',help='Compute an explicitly synthetic BPB ranking reversal')
    review=actions.add_parser('report',help='Read results.tsv without running the analyzed project')
    review.add_argument('directory',type=Path,nargs='?',default=Path('.'))
    comparisons=review.add_mutually_exclusive_group()
    comparisons.add_argument('--compare',choices=('previous-best','initial'),default='previous-best',
                             help='Code comparison in table order; default previous eligible best')
    comparisons.add_argument('--pair',type=int,nargs=2,metavar=('REFERENCE','CANDIDATE'),
                             help='Compare two distinct complete keep record ordinals (not TSV line numbers)')
    review.add_argument('--full',action='store_true',help='Track the complete table within explicit larger limits; gaps remain visible')
    review.add_argument('--git-seconds',type=float,help='Full-mode Git inspection deadline in seconds (0.1–600; default 120)')
    review.add_argument('--max-git-records',type=int,help='Full-mode distinct commit-reference bound (1–4096; default 512)')
    review.add_argument('--max-git-commands',type=int,help='Full-mode Git command bound (1–65536; default 4096)')
    review.add_argument('--reevaluation',type=Path,help='Explicit external result bundle; checks file hashes, never runs evaluators')
    review.add_argument('--reevaluation-max-bytes',type=int,help='Total artifact hash budget; default 2 GiB, maximum 64 GiB; 30 second deadline')
    for action in (demo,review):
        action.add_argument('--out',type=Path,help='New output directory, outside the analyzed directory')
        action.set_defaults(dispatch=dispatch)


def dispatch(args,parser):
    from ..autoresearch import workflows
    def progress(event):
        if event['phase']=='start':
            limits=event['limits']
            print('完整历史审查：'+str(event['total_records'])+' 条记录；上限 '+
                  str(limits['MAX_GIT_SECONDS'])+' 秒 / '+str(limits['MAX_GIT_RECORDS'])+
                  ' 个提交标识 / '+str(limits['MAX_GIT_COMMANDS'])+' 次 Git 查询。',file=sys.stderr,flush=True)
        elif event['phase']=='progress':
            print('已处理 '+str(event['completed_records'])+'/'+str(event['total_records'])+
                  ' 条；本轮对照完成 '+str(event['selected_complete'])+' 对，初始条件对照完成 '+
                  str(event['initial_complete'])+' 对。',file=sys.stderr,flush=True)
        elif event['phase']=='done':
            print('历史检查结束；完成数量与未检查原因见报告。完整模式仍可能因资源或材料缺失而不完整。',
                  file=sys.stderr,flush=True)
    try:
        if args.autoresearch_action=='demo':result=workflows.demo(args.out)
        else:result=workflows.review(args.directory,args.out,comparison=args.compare,pair=args.pair,full=args.full,
            git_seconds=args.git_seconds,max_git_records=args.max_git_records,max_git_commands=args.max_git_commands,
            progress=progress if args.full else None,reevaluation=args.reevaluation,
            reevaluation_max_bytes=args.reevaluation_max_bytes)
    except (ValueError,OSError) as error:
        message=''.join(c if c.isprintable() else ' ' for c in str(error))[:1200]
        parser.exit(2,'AgentCheck: '+message+'\n修复建议：确认可读的 results.tsv；使用无 ..、无符号链接、位于输入目录外的新输出路径，并检查写权限。\n')
    summary=result['analysis']['summary']
    for line in (summary['conclusion'],'下一步：'+summary['next_action'],
                 'HTML: '+str(result['out']/'report.html'),'JSON: '+str(result['out']/'report.json')):
        print(''.join(c if c.isprintable() else ' ' for c in line))
