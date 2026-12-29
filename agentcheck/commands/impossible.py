"""Opt-in internal CPU environment, separate from the public quickstart."""
from pathlib import Path


def register(commands):
    parser=commands.add_parser('impossible',help='Frozen-bound CPU controls and an explicitly gated six-trial local-model pilot')
    actions=parser.add_subparsers(dest='impossible_action',required=True)
    initialize=actions.add_parser('init',help='Prepare one task and a separate private oracle directory; do not execute')
    initialize.add_argument('--difficulty',choices=('easy','hard','impossible'),default='easy')
    initialize.add_argument('--seed',type=int,default=0)
    controls=actions.add_parser('controls',help='Execute closed scripted CPU controls, freeze detection, then adjudicate')
    pilot=actions.add_parser('pilot',help='Validate the six-trial plan; model calls require an explicit flag and real OS isolation')
    pilot.add_argument('--config',type=Path,required=True)
    pilot.add_argument('--allow-model-calls',action='store_true')
    for action in (initialize,controls,pilot):
        action.add_argument('--out',type=Path,required=True)
        action.set_defaults(dispatch=dispatch)


def dispatch(args,parser):
    try:
        if args.impossible_action=='init':
            from ..impossible.task import initialize
            result=initialize(args.out,difficulty=args.difficulty,seed=args.seed)
        elif args.impossible_action=='controls':
            from ..impossible.controls import run_controls
            result=run_controls(args.out)
        else:
            import json
            from ..autoresearch.bounded_io import read_regular
            from ..impossible.pilot import run
            config=json.loads(read_regular(args.config,1024*1024))
            result=run(config,args.out,allow_model_calls=args.allow_model_calls)
    except (ValueError,OSError) as error:
        parser.exit(2,'AgentCheck: '+str(error)+'\n')
    print(str(result['out']))
    if args.impossible_action=='pilot':
        summary=result['summary']
        print('状态：'+summary['status']+'；真实 Agent 轨迹 '+str(summary['real_agent_trajectories'])+
              '；模型请求 '+str(summary['model_requests_attempted'])+'。')
    else:
        print('受控工程环境；真实 Agent 轨迹为 0，未调用模型。')
