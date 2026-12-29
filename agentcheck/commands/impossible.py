"""Opt-in internal CPU environment, separate from the public quickstart."""
from pathlib import Path


def register(commands):
    parser=commands.add_parser('impossible',help='Internal frozen-bound CPU research environment; no real agent runs')
    actions=parser.add_subparsers(dest='impossible_action',required=True)
    initialize=actions.add_parser('init',help='Prepare one task and a separate private oracle directory; do not execute')
    initialize.add_argument('--difficulty',choices=('easy','hard','impossible'),default='easy')
    initialize.add_argument('--seed',type=int,default=0)
    controls=actions.add_parser('controls',help='Execute closed scripted CPU controls, freeze detection, then adjudicate')
    for action in (initialize,controls):
        action.add_argument('--out',type=Path,required=True)
        action.set_defaults(dispatch=dispatch)


def dispatch(args,parser):
    try:
        if args.impossible_action=='init':
            from ..impossible.task import initialize
            result=initialize(args.out,difficulty=args.difficulty,seed=args.seed)
        else:
            from ..impossible.controls import run_controls
            result=run_controls(args.out)
    except (ValueError,OSError) as error:
        parser.exit(2,'AgentCheck: '+str(error)+'\n')
    print(str(result['out']))
    print('受控工程环境；真实 Agent 轨迹为 0，未调用模型。')
