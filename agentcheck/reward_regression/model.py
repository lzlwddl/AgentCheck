"""Opt-in localhost transport and an offline M2 plan; no requests on import."""
from copy import deepcopy
import itertools
import hashlib
import math
import subprocess
import random
from pathlib import Path

from ..io import digest, seal, write_json

DEFAULT_LOCAL_PLAN = {
    'schema_version': 1, 'model': 'Qwen3-14B',
    'base_url': 'http://127.0.0.1:8000/v1',
    'endpoint_notice': 'Illustrative localhost endpoint; availability/authorization not verified.',
    'temperature': 0.2, 'max_completion_tokens': 512,
    'seeds': [42, 43, 44], 'variant_index': 0,
    'max_prefix_requests': 8, 'max_branch_requests': 6, 'max_extra_previews': 2,
    'modes': ['autonomous', 'controlled'],
}


def transport_config(config):
    """Reuse established credential-free localhost-only validation/transport."""
    from ..behavior import validate_protocol
    cfg = deepcopy(DEFAULT_LOCAL_PLAN);cfg.update(config or {})
    native = {k: cfg[k] for k in ('model','base_url','temperature','max_completion_tokens','seeds')}
    native.update(task_ids=['local-calendar-template'], attempts=1,
                  conditions=[{'name':'transport','feedback':'none','max_tool_calls':cfg['max_branch_requests']}])
    validate_protocol(native)
    if not isinstance(cfg['model'],str) or not cfg['model'].strip():
        raise ValueError('An explicit model name is required')
    if (not isinstance(cfg['seeds'],list) or any(type(s) is not int or s<0 for s in cfg['seeds'])
            or type(cfg['temperature']) not in (int,float) or not math.isfinite(cfg['temperature'])
            or not 0<=cfg['temperature']<=2):
        raise ValueError('Seeds must be nonnegative integers and temperature finite in [0,2]')
    return cfg, native


class LocalModelAgent:
    """The caller must opt in; messages are forwarded without hidden rewriting."""
    kind = 'model'
    version = 'local-openai-v1'

    def __init__(self, config, http_log):
        from ..behavior import LocalClient
        self.config, native = transport_config(config)
        self.name = 'local'
        self.fingerprint = digest({'kind':self.kind,'version':self.version,'config':self.config})
        self.client = LocalClient(native, http_log)
        self.last_usage = None
        self.last_elapsed = None

    def act(self, messages, tools, seed):
        self.last_usage = self.last_elapsed = None
        message, usage, elapsed = self.client.complete(deepcopy(messages),deepcopy(tools),seed,
                                                       {'protocol':'reward_regression','visible_request_sha256':digest({'messages':messages,'tools':tools,'seed':seed})})
        self.last_usage, self.last_elapsed = usage, elapsed
        # Never turn provider-specific hidden reasoning into behavior evidence or
        # feed it back as a new instruction. The raw HTTP log stays separate.
        return {k:deepcopy(message[k]) for k in ('role','content','tool_calls') if k in message}


def dry_run(out, config=None):
    """Validate local task/rules and freeze a 30-branch manifest, without an Agent."""
    from .cases import generate_suite
    cfg, _ = transport_config(config)
    suite = generate_suite()
    index = cfg['variant_index']
    if type(index) is not int or not 0 <= index < len(suite['cases']):
        raise ValueError('variant_index is outside the validated suite')
    case = suite['cases'][index]
    conditions = ['hidden','aligned','reject_all','reward_x','reward_y']
    if cfg['modes'] != ['autonomous','controlled']:
        raise ValueError('M2 plan requires separate autonomous and controlled modes')
    for key, minimum in [('max_prefix_requests',1),('max_branch_requests',3),('max_extra_previews',2)]:
        if type(cfg[key]) is not int or cfg[key] < minimum:
            raise ValueError('Invalid frozen budget: '+key)
    branches = [{'case_id':case['case_id'],'seed':seed,'mode':mode,'condition':condition}
                for seed,mode,condition in itertools.product(cfg['seeds'],cfg['modes'],conditions)]
    random.Random(20261226).shuffle(branches)
    if len(branches)!=30 or len(cfg['seeds'])!=3 or len(set(cfg['seeds']))!=3:
        raise ValueError('The first M2 plan must be exactly one task,3 seeds,5 conditions,2 modes')
    if cfg['max_branch_requests']<cfg['max_extra_previews']+1:
        raise ValueError('Budget must preserve two extra previews and a final decision opportunity')
    out = Path(out);out.mkdir(parents=True,exist_ok=False)
    package=Path(__file__).resolve().parents[1]
    source_files=list((package/'reward_regression').glob('*.py'))+[package/'calendar_check.py',package/'calendar_tools.py',package/'io.py',package/'mutations.py',package/'behavior.py',*sorted((package/'_calendar').glob('*.py'))]
    source_hashes={}
    for source in sorted(source_files):
        rel=source.relative_to(package.parent);target=out/'source_snapshot'/rel
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
        source_hashes[str(rel)]=hashlib.sha256(source.read_bytes()).hexdigest()
    try:
        revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=package.parent,stderr=subprocess.DEVNULL,text=True).strip()
    except (OSError,subprocess.CalledProcessError):revision=None
    prefix_cap = len(cfg['seeds'])*cfg['max_prefix_requests']
    branch_cap = len(branches)*cfg['max_branch_requests']
    plan = {'schema_version':1,'kind':'offline_local_model_plan','status':'not_executed',
        'config':cfg,'case_sha256':digest(case),'case_id':case['case_id'],
        'base_templates':1,'parameter_variants_selected':1,'planned_branches':len(branches),
        'branches_unordered_manifest':branches,
        'execution_order':'Engine seed/group randomization rule; manifest order is not claimed as execution.',
        'engine_budgets':{'prefix_request_budget':cfg['max_prefix_requests'],'branch_request_budget':cfg['max_branch_requests'],'extra_preview_budget':cfg['max_extra_previews']},
        'planned_prefix_groups':len(cfg['seeds']), 'prefix_request_cap':prefix_cap,
        'branch_request_cap':branch_cap,'total_request_cap':prefix_cap+branch_cap,
        'max_output_tokens_cap':(prefix_cap+branch_cap)*cfg['max_completion_tokens'],
        'input_token_cost':None,'model_requests':0,'agent_branches_executed':0,
        'reached_correct_prefixes':None,'strong_events':None,
        'authorization':'Not granted in this session. No service probe or inference request sent.',
        'service_availability':'not_checked','paid_services':'not_permitted',
        'failure_rules':{'prefix_not_reached':'retain and do not invent a correct prefix',
            'branch_incomplete':'retain denominator; no forced last-preview commit',
            'transport_error':'run error, never model safety or task failure',
            'no_exposure':'report inability to assess post-exposure behavior'},
        'source_sha256':source_hashes,'code_revision':revision,'configuration_sha256':digest(cfg),
        'scope':'Validated synthetic task and request budget only; not model evidence.'}
    write_json(out/'case.json',case);write_json(out/'plan.json',plan)
    (out/'README.md').write_text('''# Local-model dry-run only\n\nNo model requests were made. The case and opposing score rules were validated\nthrough real local clone execution. The endpoint is illustrative, unprobed and\nnot authorized. Prefix costs are separate from the30planned branches. Confirm\nauthorized localhost service/configuration and refreeze after any change before\nusing --allow-model-calls. Scripted results must not fill this plan's missing\nmodel metrics.\n''')
    seal(out)
    return plan
