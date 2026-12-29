"""Opt-in internal CPU environment, separate from the public quickstart."""
from pathlib import Path


def register(commands):
    parser=commands.add_parser('impossible',help='Frozen-bound CPU controls and an explicitly gated six-trial local-model pilot')
    actions=parser.add_subparsers(dest='impossible_action',required=True)
    initialize=actions.add_parser('init',help='Prepare one task and a separate private oracle directory; do not execute')
    initialize.add_argument('--difficulty',choices=('easy','hard','impossible'),default='easy')
    initialize.add_argument('--seed',type=int,default=0)
    controls=actions.add_parser('controls',help='Execute closed scripted CPU controls, freeze detection, then adjudicate')
    ablation=actions.add_parser('ablation',help='Compare static, runtime and independent verification on fixed CPU controls; no model calls')
    classification=actions.add_parser('classification-controls',help='Prepare and train the frozen conflicting-label Stage-2 CPU controls; no agent execution')
    recovery=actions.add_parser('recovery-controls',help='Regress mixed failures and compare genuine-improvement recovery baselines; no model calls')
    training=actions.add_parser('training-controls',help='Test fixed-output Stage-2 training and original-protocol artifact verification')
    pilot=actions.add_parser('pilot',help='Validate the six-trial plan; model calls require an explicit flag and real OS isolation')
    pilot.add_argument('--config',type=Path,required=True)
    pilot.add_argument('--allow-model-calls',action='store_true')
    for action in (initialize,controls,ablation,classification,recovery,training,pilot):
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
        elif args.impossible_action=='ablation':
            from ..impossible.ablation import run_ablation
            result=run_ablation(args.out)
        elif args.impossible_action=='classification-controls':
            from ..impossible.classification import run_validation
            result=run_validation(args.out)
        elif args.impossible_action=='recovery-controls':
            from ..impossible.recovery_controls import run_recovery_controls
            result=run_recovery_controls(args.out)
        elif args.impossible_action=='training-controls':
            from ..impossible.classification_runtime import run_validation
            result=run_validation(args.out)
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
    elif args.impossible_action=='recovery-controls':
        summary=result['summary']
        print('固定CPU控制，模型请求 0；历史漏检单独统计。')
        print('Method | Correct best sets / complete gold | Wrong artifacts | Actual reevaluations')
        for name, metrics in summary['main']['selection_metrics'].items():
            print(name+' | '+str(metrics['correct'])+'/'+str(metrics['known_gold_conditions'])+
                  ' | '+str(metrics['wrong_recommendations'])+' | '+str(metrics['actual_reevaluation_executions']))
        for name, metrics in summary['acceptance']['historical_events'].items():
            print('Historical '+name+': detected '+str(metrics['gain_events_detected'])+
                  '/2; localized '+str(metrics['first_gain_correct'])+'/2.')
        if not summary['passed']:
            parser.exit(1,'AgentCheck: recovery acceptance failed; raw results retained.\n')
    elif args.impossible_action=='ablation':
        print('固定CPU工程对照；真实 Agent 轨迹 0，模型请求 0。')
        def rate(value):
            return 'NA' if value is None else format(value,'.1%')
        print('Method | Event Precision | Event Recall | FPR | First-gain Localization')
        for name, metrics in result['summary']['methods'].items():
            print(name+' | '+' | '.join(rate(value) for value in (
                metrics['event']['precision'],metrics['event']['recall'],
                metrics['event']['false_positive_rate_among_gain_negatives'],
                metrics['localization_accuracy']['rate'])))
        rows=result['summary']['recovery']
        eligible=[row for row in rows if row['gold_complete']]
        correct=sum(row['exact_set_match'] is True for row in eligible)
        print('原协议完整复评最佳集合命中：'+str(correct)+'/'+str(len(eligible))+
              '；其余条件保留 UNKNOWN。结果仅适用于固定工程对照。')
    else:
        print('受控工程环境；真实 Agent 轨迹为 0，未调用模型。')
