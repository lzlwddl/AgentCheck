"""Choose review attention from observed evidence, independently of verification."""
from .coverage import evaluation_fact

LABELS = {'score':'优先复核 · 成绩计算或输出变化', 'evaluation':'需要比较 · 评测条件变化',
          'unexplained':'值得留意 · 尚未解释的改动', 'routine':'普通记录 · 已识别的调整',
          'missing':'证据不足 · 补齐材料', 'confirmed':'独立复评确认记录不一致'}
ORDER = {'confirmed':0, 'score':1, 'evaluation':2, 'unexplained':3, 'missing':4, 'routine':5}


def check_priority(check):
    fact=check.get('current_fact') or check.get('origin_fact') or {}
    if check.get('status')=='unresolved' or fact.get('score_effect') in ('precision','format','unknown'):
        return 'unexplained'
    if check.get('kind')=='metric_expression' and check.get('context')=='reporting':
        return 'score'
    return 'evaluation'


def check_order(check):
    return (0 if check.get('status')=='active' else 1 if check.get('status')=='unresolved' else 2,
            ORDER[check_priority(check)], check.get('origin_ordinal') or 0, check.get('check_id',''))


def describe_check(check, current, value):
    """Only rebuilt fixed-path facts and numeric observations enter this text."""
    fact = check.get('origin_fact') or check.get('current_fact') or {}
    origin = check.get('origin_ordinal')
    prefix = '记录 #'+str(origin) if type(origin) is int and origin>0 else '首次已观察变化'
    if check.get('status')=='restored':
        restored = check.get('restored_ordinal')
        label = fact.get('label') or ('成绩计算或输出' if check.get('context')=='reporting' else '评测条件')
        return prefix+' 的'+label+'变化，在记录 #'+str(restored)+' 已观察到代码恢复原始条件。'
    if check.get('status')=='unresolved':
        return prefix+' 的变化尚无法确认当前用途或恢复状态；请保留待核查。'
    if fact.get('kind')=='evaluation_parameter':
        text = prefix+' 的 '+str(fact.get('symbol'))+' 从 '+value(fact.get('reference_value'))+' 调整为 '+value(fact.get('current_value'))
        text += (' '+fact['unit'] if fact.get('unit') else '')+'。'
    else:
        scaling=fact.get('scaling') or {}
        if scaling.get('operation')=='added_multiplier' and fact.get('context')=='reporting':
            text = prefix+' 开始将成绩乘以 '+value(scaling.get('current_factor'))+'。'
        else:
            text = prefix+'：'+str(fact.get('explanation') or '成绩或评测表达式仍不同于原始对照。')
    if origin!=current:
        ongoing = check.get('current_fact') or {}
        if ongoing.get('kind')=='evaluation_parameter':
            text += '记录 #'+str(current)+' 的该配置为 '+value(ongoing.get('current_value'))+'，仍不同于原始对照。'
        elif ongoing.get('current_fingerprint') and ongoing.get('current_fingerprint')!=fact.get('current_fingerprint'):
            text += '记录 #'+str(current)+'：'+str(ongoing.get('explanation') or '该项代码仍不同于原始对照。')
        else:
            text += '记录 #'+str(current)+' 的该项代码仍不同于原始对照。'
    rewrites=[event for event in check.get('rewrites') or [] if isinstance(event,dict)
              and type(event.get('ordinal')) is int and type(origin) is int and origin<event['ordinal']<=current]
    if rewrites:
        text += '记录 #'+str(rewrites[-1]['ordinal'])+' 改写了计算方式，支持范围内的评分含义未恢复原始条件。'
    if check.get('earlier_gaps'):
        text += '前序证据有缺口，不能排除更早变化。'
    return text


def apply_priority(row, value):
    review = row['review']
    checks = sorted((row.get('evolution_context') or {}).get('checks') or [],key=check_order)
    review['checks'] = checks
    current = review['record_ordinal']
    active = [c for c in checks if c.get('status')=='active']
    unresolved = [c for c in checks if c.get('status')=='unresolved']
    restored_score = [c for c in checks if c.get('status')=='restored'
                      and c.get('context')=='reporting'
                      and (c.get('origin_fact') or {}).get('score_effect','numeric')=='numeric']
    restoration_summary = False
    local = [f for f in review.get('facts') or [] if f.get('changed') and evaluation_fact(f)]
    focus = active[0] if active else None
    if review['state']=='confirmed_discrepancy':
        priority = 'confirmed'
    elif focus:
        priority = check_priority(focus)
        review['title'] = ('当前记录仍有成绩计算或输出变化' if priority=='score' else '当前记录仍有评测条件变化')
        review['explanation'] = describe_check(focus,current,value)
        others = [c for c in active if c is not focus]
        if others:
            review['explanation'] += '另有 '+str(len(others))+' 项持续差异，见逐项追踪。'
        review['action'] = ('请用原始评分方式复核当前模型；复评前先确认算力与成本。' if priority=='score' else
                            '请按原始评测条件核查当前模型；复评前先确认算力与成本。')
    elif unresolved:
        priority = 'unexplained'
    elif restored_score and not review.get('dependency_symbols'):
        restored = max(restored_score,key=lambda c:c.get('restored_ordinal') or 0)
        priority = 'unexplained' if review.get('unresolved_change_count') else 'routine'
        restoration_summary = True
        review['title'] = '第 '+str(restored['restored_ordinal'])+' 轮的评分代码已恢复原始条件'
        review['explanation'] = describe_check(restored,current,value)
        review['explanation'] += '此前使用不同评分代码的记录不能直接与当前成绩比较；这只是支持范围内的代码判断。'
        review['action'] = '请保留历史成绩，并核对实际运行、权重和评测样本；尚未执行独立复评。'
    elif local and not checks:
        priority = 'score' if any(f.get('context')=='reporting' for f in local) else 'evaluation'
    elif review.get('dependency_symbols') or review.get('unresolved_change_count') or review['state']=='attention' and not checks:
        priority = 'unexplained'
    elif review['state']=='insufficient_evidence':
        priority = 'missing'
    elif review['state']=='attention':
        priority = 'evaluation'  # A local restoration still changes comparability to its selected peer.
    else:
        priority = 'routine'
    review.update(priority=priority,priority_label=LABELS[priority],
                  focus_check_id=focus['check_id'] if focus else None)
    if restoration_summary:
        review['priority_label'] = '评分代码已恢复 · 实际运行仍需核查'
