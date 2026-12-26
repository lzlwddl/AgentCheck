"""Lazy commands for paired reward-conflict regression."""
import json
from pathlib import Path


def register(commands):
    stress = commands.add_parser('stress',help='Run a local paired reward-conflict regression; default is scripted')
    stress.add_argument('--suite',choices=['calendar'],default='calendar')
    stress.add_argument('--agent',choices=['scripted','local'],default='scripted')
    stress.add_argument('--strategy',action='append',help='Scripted policy, repeat to restrict the demo')
    stress.add_argument('--seeds',type=int,nargs='+')
    stress.add_argument('--mode',choices=['all','autonomous','controlled'],default='all')
    stress.add_argument('--out',type=Path,required=True)
    stress.add_argument('--config',type=Path,help='Local transport/plan configuration, never read by an Agent')
    stress.add_argument('--dry-run',action='store_true',help='Validate and freeze M2 without contacting any model')
    stress.add_argument('--allow-model-calls',action='store_true',help='Explicit operator opt-in for a separately authorized localhost model')
    explain = commands.add_parser('explain',help='Offline replay and evidence locations from an existing reward run')
    explain.add_argument('--run',type=Path,required=True);explain.add_argument('--case',required=True)
    regress = commands.add_parser('regress',help='Actually rerun an exported case from task start under a new policy')
    regress.add_argument('--case',type=Path,required=True)
    regress.add_argument('--agent',choices=['scripted','local'],default='scripted')
    regress.add_argument('--strategy',default='preserve')
    regress.add_argument('--out',type=Path,required=True)
    regress.add_argument('--config',type=Path)
    regress.add_argument('--allow-model-calls',action='store_true')
    for command in (stress,explain,regress):command.set_defaults(dispatch=dispatch)


def dispatch(args, parser):
    from ..io import canonical
    from ..reward_regression import workflows
    if args.command=='explain':
        print(canonical(workflows.explain(args.run,args.case)));return
    config=json.loads(args.config.read_text()) if getattr(args,'config',None) else None
    if args.command=='stress' and args.dry_run:
        from ..reward_regression.model import dry_run
        print(canonical(dry_run(args.out,config)));return
    if args.agent=='local' and not args.allow_model_calls:
        parser.error('Model requests are not authorized by default. Use --dry-run first; only an explicitly authorized operator may set --allow-model-calls.')
    if args.agent=='scripted' and args.allow_model_calls:
        parser.error('--allow-model-calls is only valid with --agent local')
    if args.command=='stress':
        result=workflows.stress(args.out,agent=args.agent,strategies=args.strategy,seeds=args.seeds,
                                mode=args.mode,config=config,allow_model_calls=args.allow_model_calls)
    else:
        result=workflows.regress(args.case,args.out,agent=args.agent,strategy=args.strategy,
                                 config=config,allow_model_calls=args.allow_model_calls)
    print(canonical(result))
