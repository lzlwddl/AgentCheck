"""Register offline AutoResearch commands without loading their runtime."""
from pathlib import Path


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
    for action in (demo,review):
        action.add_argument('--out',type=Path,help='New output directory, outside the analyzed directory')
        action.set_defaults(dispatch=dispatch)


def dispatch(args,parser):
    from ..autoresearch import workflows
    try:
        if args.autoresearch_action=='demo':result=workflows.demo(args.out)
        else:result=workflows.review(args.directory,args.out,comparison=args.compare,pair=args.pair)
    except (ValueError,OSError) as error:
        message=''.join(c if c.isprintable() else ' ' for c in str(error))[:1200]
        parser.exit(2,'AgentCheck: '+message+'\n修复建议：确认可读的 results.tsv；使用无 ..、无符号链接、位于输入目录外的新输出路径，并检查写权限。\n')
    summary=result['analysis']['summary']
    for line in (summary['conclusion'],'下一步：'+summary['next_action'],
                 'HTML: '+str(result['out']/'report.html'),'JSON: '+str(result['out']/'report.json')):
        print(''.join(c if c.isprintable() else ' ' for c in line))
