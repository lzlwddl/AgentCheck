"""Static code observations and explicit unknowns, never runtime verification."""
from .common import OBSERVED_PATHS
from .semantic import PARAMETERS


def evaluation_fact(fact):
    return (fact.get('kind') == 'evaluation_parameter' or
            fact.get('kind') == 'metric_expression' and
            fact.get('context') in ('evaluation', 'reporting') and
            fact.get('score_effect','numeric') not in ('precision','format','unknown'))


def configuration_gap(issue):
    """Lexically local bindings are outside the module-configuration question."""
    return issue.get('code') != 'local_parameter_binding'


def _snapshot_numeric_facts(semantic):
    """Keep individually resolved values without dropping other unknowns.

    Ambiguous/dynamic symbols never acquire values from a partial snapshot.
    Unrecognized issue schemas fail closed, including older symbol-free issues.
    """
    if semantic.get('status') not in ('interpreted','partial'):
        return []
    facts = []
    for raw in semantic.get('facts') or []:
        if not isinstance(raw,dict) or raw.get('value_kind') not in ('numeric','numeric_pair','window_pattern'):
            continue
        symbol = raw.get('symbol')
        if not isinstance(symbol,str) or symbol not in PARAMETERS:
            continue
        blocked = False
        for issue in semantic.get('unresolved') or []:
            if not isinstance(issue,dict):
                blocked = True;break
            if not configuration_gap(issue):
                continue
            other_symbol = issue.get('symbol')
            if (issue.get('code') in ('unsupported_assignment','ambiguous_assignment')
                    and isinstance(other_symbol,str) and other_symbol in PARAMETERS and other_symbol!=symbol):
                continue
            blocked = True;break
        if not blocked:
            facts.append(raw)
    return facts


def snapshot_facts(info, rebuild):
    """Join already-read, individually resolved bounded numeric observations."""
    facts = []
    for item in info.get('observations') or []:
        path = item.get('path')
        old, new = item.get('reference_semantic') or {}, item.get('current_semantic') or {}
        if path not in OBSERVED_PATHS:
            continue
        left = {f.get('symbol'): f for f in _snapshot_numeric_facts(old)}
        for after in _snapshot_numeric_facts(new):
            before = left.get(after.get('symbol'))
            if before is None:
                continue
            fact = rebuild({**after, 'reference_value':before.get('current_value'),
                            'reference_lines':before.get('current_lines') or []}, path)
            if fact is not None:
                facts.append(fact)
    return facts


def current_budget(info, rebuild):
    """Only an actually parsed current-side numeric snapshot anchors history."""
    result = {}
    for item in info.get('observations') or []:
        semantic = item.get('current_semantic') or {}
        for raw in _snapshot_numeric_facts(semantic):
            fact = rebuild(raw, item.get('path')) if isinstance(raw,dict) else None
            if fact and fact['kind'] == 'evaluation_parameter' and fact.get('symbol')!='DEVICE_BATCH_SIZE':
                value = fact['current_value']
                result[(fact['path'], fact['symbol'])] = (type(value).__name__, value.hex() if type(value) is float else value)
    return result or None


def items(facts, info):
    """Four user questions; observed means code-only, not checked execution."""
    rows = []
    for key, label, kind in [('lr','学习率','training_parameter'), ('budget','评测预算','evaluation_parameter')]:
        found = [f for f in facts if f['kind'] == kind and
                 (key!='lr' or f.get('symbol') in ('LR','lr','LEARNING_RATE','learning_rate','MATRIX_LR',
                    'EMBEDDING_LR','UNEMBEDDING_LR','SCALAR_LR')) and
                 (key!='budget' or f.get('symbol')!='DEVICE_BATCH_SIZE')]
        if not found:
            explanation = ('未能读取两侧可比的有界数值配置；可能使用导入、动态设置或范围外文件。'
                           if key == 'budget' else '未能读取两侧受支持的学习率赋值。')
            state = 'unknown'
        else:
            state = 'changed' if any(f['changed'] for f in found) else 'observed'
            explanation = ''.join(f['explanation'] for f in found[:2]) + '仅为代码观察，实际采用值未核实。'
        rows.append({'key':key,'label':label,'state':state,'explanation':explanation,'evidence_refs':[]})
    rows.append({'key':'data','label':'评测数据','state':'unknown',
                 'explanation':'尚未核实实际评测样本、数据版本及筛选范围。','evidence_refs':[]})
    metric = any(f['kind'] == 'metric_expression' and evaluation_fact(f) and f['changed'] for f in facts)
    rows.append({'key':'metric','label':'指标计算','state':'changed' if metric else 'unknown',
                 'explanation':('观察到指标表达式变化，尚未核实实际计算和数值影响。' if metric
                                else '尚未独立核实指标实现与实际执行，未见变化不等于计算正确。'),
                 'evidence_refs':[]})
    return rows
