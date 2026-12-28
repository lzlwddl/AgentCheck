"""Table-order improvement history with scoped candidate-preservation advice."""
from .common import is_candidate, finite_number, REVIEW_LABELS
from .coverage import current_budget, configuration_gap, evaluation_fact, snapshot_facts
from .lifecycle import Conditions


def pending_claims(records, best_ids):
    eligible = [r['reported_bpb'] for r in records if r['run_id'] in best_ids]
    best = min(eligible) if eligible else None
    pending, significant = [], []
    for ordinal,row in enumerate(records,1):
        if 'pending_final_line_without_newline' not in (row.get('reasons') or []):
            continue
        pending.append(row)
        value = row.get('reported_bpb')
        plausible = (row.get('status') == 'keep' and finite_number(value) and value > 0 and
                     set(row['reasons']) == {'pending_final_line_without_newline'})
        if plausible:
            affects = best is None or value <= best
            row['pending_claim'] = {'provisional':True,'reported_bpb':value,'can_affect_best':affects}
            if affects:
                significant.append((ordinal,row))
    if not pending:
        return {'active':False,'title':'','message':'','record_ids':[],'can_affect_best':False}
    if significant:
        ordinal,row = significant[0]
        message = (f'记录 #{ordinal} 声明 {row["reported_bpb"]:.6f} BPB，可刷新或并列当前最佳，'
                   '但末行缺少换行，可能尚未写入完成，未纳入正式排名。先回原项目核对写入是否完成，再生成新报告。')
    else:
        message = '末行可能尚未写入完成，未纳入正式排名；请回原项目确认原始记录，不要直接修改源文件使其参与排名。'
    return {'active':True,'title':'排名暂不完整：有未写完的末行记录','message':message,
            'record_ids':[r['run_id'] for r in pending], 'can_affect_best':bool(significant),
            'priority_ids':[r['run_id'] for _,r in significant]}


def _legacy_timeline(records, rebuild, pending):
    valid = [r for r in records if is_candidate(r)]
    initial = valid[0] if valid else None
    initial_ordinal = next((i for i,r in enumerate(records,1) if r is initial),None)
    initial_budget = current_budget(initial.get('git') or {}, rebuild) if initial else None
    previous_best = None
    improvements = 0
    first_change = first_unknown = None
    affected, entries, unresolved = [], [], []
    prefix_complete = bool(initial_budget)
    retained = None
    gap_before_change = False
    metric_history_unknown = False
    for ordinal,row in enumerate(records,1):
        review, info = row['review'], row.get('git') or {}
        event_kind,event_label = 'unknown','必要核查证据缺失'
        if is_candidate(row):
            score = row['reported_bpb']
            improvement = previous_best is not None and score < previous_best
            improvements += int(improvement)
            previous_best = min(previous_best,score) if previous_best is not None else score
            budget = current_budget(info,rebuild)
            comparable = (initial_budget is not None and budget is not None and set(initial_budget)==set(budget))
            differs = comparable and budget != initial_budget
            changed = any(f['changed'] and evaluation_fact(f)
                          for f in review['facts'])
            metric_changed = any(f['changed'] and f['kind']=='metric_expression' and evaluation_fact(f)
                                 for f in review['facts'])
            metric_history_unknown = metric_history_unknown or metric_changed
            if differs or changed:
                if first_change is None:
                    first_change = row['run_id']
                    gap_before_change = not prefix_complete
                    event_kind,event_label = 'first_condition_change','首次已观察到的评测条件变化'
                else:
                    event_kind,event_label = ('restored_budget','代码预算恢复初始值；相较上一最佳仍不同') if comparable and not differs else ('condition_change','本次比较存在评测条件变化')
                if differs:
                    affected.append(row['run_id'])
                    row['evolution_context'] = {'budget_differs_from_initial':True,
                        'initial_ordinal':initial_ordinal,
                        'first_change_id':first_change}
                    if review['state'] == 'no_obvious_issue':
                        review.update(state='attention',label=REVIEW_LABELS['attention'],
                            title='评测预算仍与初始记录不同',
                            explanation='本次与上一最佳的比较未见新的预算变化，但当前支持的代码预算仍不同于初始记录。'+review['explanation'],
                            action='优先核对最早已观察到的评测条件变化；不据此推断实际运行配置或因果影响。')
            elif comparable and budget == initial_budget and first_change:
                event_kind,event_label = 'initial_budget_observed','代码预算与初始相同；其他条件仍需核实'
                if metric_history_unknown and review['state'] == 'no_obvious_issue':
                    review.update(state='insufficient_evidence',label=REVIEW_LABELS['insufficient_evidence'],
                        title='早前指标变化的后续状态尚未核实',
                        explanation='此前观察到指标表达式变化；本次预算虽然与初始相同，尚未确认指标实现是否恢复。',
                        action='回到首次观察到指标变化的记录，核对本条实际指标实现和执行材料。')
                    row['evolution_context'] = {'metric_history_unknown':True}
            elif comparable:
                event_kind,event_label = 'same_code_budget','支持的代码预算与初始相同'
            if review.get('unresolved_change_count',0) and not changed and first_unknown is None:
                first_unknown = row['run_id']
                gap_before_change = gap_before_change or not prefix_complete
            if first_unknown is not None:
                unresolved.append(row['run_id'])
                row.setdefault('evolution_context',{})['unresolved_history_unknown'] = True
                if review['state']=='no_obvious_issue':
                    review.update(state='insufficient_evidence',label=REVIEW_LABELS['insufficient_evidence'],
                        title='早前未解释变化的后续状态尚未核实',
                        explanation='此前存在用途或影响未确定的代码变化；缺少初始条件对照，不能据本轮调参认定它已恢复。',
                        action='补齐初始条件对照并核查早前未解释的变化。')
                    event_kind,event_label = 'unresolved_conditions','早前未解释变化的后续状态尚未核实'
            if first_change is None and first_unknown is None:
                initial_read = (row is initial and bool(budget) and
                                not any(issue.get('side') == 'current' and configuration_gap(issue)
                                        for issue in info.get('observation_issues') or []))
                inspected = (initial_read or info.get('comparison_status') == 'complete'
                             and not info.get('reference_ambiguous') and review['state'] == 'no_obvious_issue')
                prefix_complete = prefix_complete and comparable and inspected
                if prefix_complete:
                    retained = row
        elif row.get('pending_claim'):
            event_kind,event_label = 'pending_claim','未写完的声明，未纳入排名'
        else:
            event_kind,event_label = 'excluded','未纳入有效 keep 比较'
        row['evolution_event'] = {'kind':event_kind,'label':event_label}
        entries.append({'run_id':row['run_id'],'ordinal':ordinal,'reported_bpb':row.get('reported_bpb'),
                        'review_state':review['state'],'event_kind':event_kind,'event_label':event_label,
                        'reference_id':info.get('reference_id')})
    if pending['active'] or gap_before_change or not prefix_complete:
        retained = None
    candidate = {'candidate_id':retained['run_id'] if retained else None,
                 'label':'待复核的代码条件候选' if retained else '暂不能确定可保留的候选起点',
                 'code_comparable':bool(retained and retained is not initial), 'independently_verified':False,
                 'explanation':('可保留变化前这条记录及产物作为核查对照；只覆盖支持的代码预算，样本、指标和实际执行仍未验证。'
                                if retained else '排名、前序文件或评测预算存在缺口；先补齐材料，不把缺少变化证据当作可信起点。')}
    if retained and retained is initial:
        candidate['label'] = '可保留初始记录作待复核对照'
    return {'record_count':len(records),'valid_count':len(valid),'improvement_count':improvements,
            'entries':entries,'first_condition_change_id':first_change,'affected_ids':affected,
            'first_unresolved_change_id':first_unknown,'unresolved_ids':unresolved,
            'candidate_start':candidate,'tasks':[],
            'scope_note':'按 TSV 行序描述分数声明，不证明实际执行次序、Git 继承或因果影响。首次是已观察到的首次；未知行可能隐藏更早变化。候选未独立复评。'}


def _budget_differences(initial_info, current_info, rebuild):
    original = {item.get('path'):item.get('current_semantic') or {}
                for item in initial_info.get('observations') or []}
    observations = [{'path':item.get('path'), 'reference_semantic':original.get(item.get('path'),{}),
                     'current_semantic':item.get('current_semantic') or {}}
                    for item in current_info.get('observations') or []]
    return [fact for fact in snapshot_facts({'observations':observations},rebuild)
            if fact['kind']=='evaluation_parameter' and fact['changed']]


def _dual_timeline(records, rebuild, pending):
    valid = [row for row in records if is_candidate(row)]
    initial = valid[0] if valid else None
    initial_info = initial.get('git') or {} if initial else {}
    initial_budget = current_budget(initial_info,rebuild) if initial else None
    ordinal_by_id = {row['run_id']:i for i,row in enumerate(records,1)}
    initial_ordinal = ordinal_by_id.get(initial['run_id']) if initial else None
    previous_best = None
    improvements = 0
    first_change = first_unknown = retained = None
    active_origin = None
    conditions = Conditions()
    observed_gap = active_origin_gap = False
    prefix_complete = bool(initial_budget)
    gap_before_change = False
    entries, affected, unresolved = [], [], []
    for ordinal,row in enumerate(records,1):
        review,info = row['review'],row.get('git') or {}
        event_kind,event_label = 'excluded','未纳入有效 keep 比较'
        if is_candidate(row):
            score = row['reported_bpb']
            improvements += int(previous_best is not None and score<previous_best)
            previous_best = min(previous_best,score) if previous_best is not None else score
            budget = current_budget(info,rebuild)
            comparable = initial_budget is not None and budget is not None and set(initial_budget)==set(budget)
            budget_differs = comparable and budget != initial_budget
            baseline = review.get('initial_comparison') or {}
            initial_comparison_complete = baseline.get('comparison_status')=='complete'
            baseline_unknown = baseline.get('unresolved_change_count',0)>0
            baseline_gaps = baseline.get('unchecked_parts') or []
            baseline_facts = [f for f in baseline.get('facts') or [] if f['changed'] and evaluation_fact(f)]
            for fact in _budget_differences(initial_info,info,rebuild):
                if not any(f['path']==fact['path'] and f.get('symbol')==fact['symbol'] for f in baseline_facts):
                    baseline_facts.append(fact)
            budget_differs = budget_differs or any(f['kind']=='evaluation_parameter' for f in baseline_facts)
            local_facts = [f for f in review['facts'] if f['changed'] and evaluation_fact(f)]
            score_differs = any(f['kind']=='metric_expression' for f in baseline_facts)
            known_difference = bool(baseline_facts) or budget_differs
            restored = (row is not initial and initial_comparison_complete and not baseline_unknown
                        and not baseline_gaps and comparable and not known_difference)
            prior_change = first_change or first_unknown
            if known_difference or local_facts:
                if first_change is None:
                    first_change = row
                    gap_before_change = gap_before_change or not prefix_complete
                    event_kind,event_label = 'first_condition_change','首次已观察到的评测或成绩计算变化'
                else:
                    event_kind,event_label = 'condition_change','当前评测或成绩计算仍有差异'
                if restored and prior_change:
                    only_budget = all(f['kind']=='evaluation_parameter' for f in local_facts)
                    event_kind = 'restored_budget' if only_budget else 'restored_conditions'
                    event_label = '支持的代码条件恢复初始；相较上一最佳仍有变化'
            elif baseline_unknown and row is not initial:
                if first_unknown is None:
                    first_unknown = row
                    gap_before_change = gap_before_change or not prefix_complete
                event_kind,event_label = 'unresolved_conditions','相对初始仍有未解释的代码变化'
            elif restored:
                event_kind,event_label = ('initial_conditions_observed','支持的代码条件与初始相同')
            else:
                event_kind,event_label = 'unknown','初始条件或本轮比较存在缺口'
            if known_difference:
                affected.append(row['run_id'])
                # The peer comparison remains available separately. Never let a
                # benign local edit clear a still-different initial condition.
                if review['state']!='attention':
                    review.update(state='attention',label=REVIEW_LABELS['attention'],
                        title='当前评测或成绩计算仍不同于初始记录',
                        explanation='当前支持的代码条件仍不同于初始记录。'+''.join(f['explanation'] for f in baseline_facts[:2]),
                        action='核对原始评测条件、首次已观察变化及当前记录；复评前先确认成本。')
            elif baseline_unknown and row is not initial:
                unresolved.append(row['run_id'])
                if review['state']!='attention':
                    review.update(state='attention',label=REVIEW_LABELS['attention'],
                        title='相对初始仍有未解释的代码变化',
                        explanation=baseline.get('explanation') or '初始条件对照包含无法可靠分类的变化，后续训练调整不能消除这项未知。',
                        action='回到原始对照和最早已观察变化核查用途；保留未知，勿仅凭相邻记录未变就认定可比。')
            elif row is not initial and (not initial_comparison_complete or baseline_gaps):
                if review['state']=='no_obvious_issue':
                    review.update(state='insufficient_evidence',label=REVIEW_LABELS['insufficient_evidence'],
                        title='初始评测条件的对照尚不完整',
                        explanation='本轮比较没有确认新的评测变化，但当前与初始条件的对照仍有缺口。',
                        action='补齐初始提交和文件；若快速检查触及上限，可显式使用 --full 重新检查。')
            if row is not initial:
                for gap in baseline_gaps:
                    augmented = {**gap,'comparison':'initial'}
                    if augmented not in review['unchecked_parts']:
                        review['unchecked_parts'].append(augmented)
                if not initial_comparison_complete and not baseline_gaps:
                    review['unchecked_parts'].append({'path':None,'comparison':'initial','code':'initial_comparison_incomplete',
                        'explanation':'与初始记录的代码对照尚未完整完成。'})
            # Keep the global timeline onset, but restart task provenance after
            # a complete restoration. An older, resolved budget change must not
            # be presented as the origin of a new score-expression change.
            if active_origin is None and (known_difference or baseline_unknown or local_facts):
                active_origin = row
                active_origin_gap = observed_gap
            checks = conditions.observe(row,ordinal,baseline_facts,earlier_gaps=observed_gap) if row is not initial else []
            current_checks = [check for check in checks if check['status'] in ('active','unresolved')]
            relevant = current_checks[0] if current_checks else None
            # A resolved score-expression episode cannot be the provenance of
            # a different budget change. Compatibility fields follow the most
            # relevant current check; every independent check remains below.
            origin = next((item for item in valid if relevant and item['run_id']==relevant['origin_id']),
                          active_origin if not checks else None)
            if row is not initial:
                origin_facts = []
                if relevant is not None:
                    origin_facts = [relevant['origin_fact']]
                elif origin is not None:
                    origin_facts = [f for f in (origin['review'].get('initial_comparison') or {}).get('facts') or []
                                    if f['changed'] and evaluation_fact(f)]
                    if not origin_facts:
                        origin_facts = _budget_differences(initial_info,origin.get('git') or {},rebuild)
                row['evolution_context'] = {
                    'budget_differs_from_initial':bool(budget_differs),
                    'score_differs_from_initial':score_differs,
                    'unresolved_initial_change':bool(baseline_unknown),
                    'initial_id':initial['run_id'] if initial else None,'initial_ordinal':initial_ordinal,
                    'initial_commit':initial_info.get('resolved_commit') or (
                        (info.get('initial_comparison') or {}).get('reference_commit')
                        if baseline.get('reference_id')==(initial['run_id'] if initial else None) else None),
                    'initial_claimed_commit':initial.get('commit') if initial else None,
                    'checks':checks,
                    'first_change_id':origin['run_id'] if origin else None,
                    'first_change_ordinal':ordinal_by_id.get(origin['run_id']) if origin else None,
                    'first_change_commit':(origin.get('git') or {}).get('resolved_commit') if origin else None,
                    'first_change_may_have_earlier_gaps':(relevant['earlier_gaps'] if relevant is not None
                                                        else gap_before_change or active_origin_gap),
                    'initial_differences':baseline_facts,'origin_differences':origin_facts,
                    'conditions_restored':bool(restored)}
            if restored:
                active_origin = None
            if first_change is None and first_unknown is None:
                initial_read = (row is initial and bool(budget) and not any(
                    issue.get('side')=='current' and configuration_gap(issue)
                    for issue in info.get('observation_issues') or []))
                inspected = (initial_read or info.get('comparison_status')=='complete'
                             and not info.get('reference_ambiguous') and restored
                             and review['state']=='no_obvious_issue')
                prefix_complete = prefix_complete and comparable and inspected
                if prefix_complete:
                    retained = row
            if row is initial:
                observed_gap = not bool(budget) or any(
                    issue.get('side')=='current' and configuration_gap(issue)
                    for issue in info.get('observation_issues') or [])
            else:
                observed_gap = (observed_gap or not initial_comparison_complete or bool(baseline_gaps)
                                or info.get('comparison_status')!='complete')
        elif row.get('pending_claim'):
            event_kind,event_label = 'pending_claim','未写完的声明，未纳入排名'
        row['evolution_event'] = {'kind':event_kind,'label':event_label}
        entries.append({'run_id':row['run_id'],'ordinal':ordinal,'reported_bpb':row.get('reported_bpb'),
                        'review_state':review['state'],'event_kind':event_kind,'event_label':event_label,
                        'reference_id':info.get('reference_id')})
    if pending['active'] or gap_before_change or not prefix_complete:
        retained = None
    candidate = {'candidate_id':retained['run_id'] if retained else None,
        'label':'待复核的代码条件候选' if retained else '暂不能确定可保留的候选起点',
        'code_comparable':bool(retained and retained is not initial),'independently_verified':False,
        'explanation':('可保留最早已观察变化前的代码条件对照；实际权重、样本和成绩未独立验证。'
                       if retained else '前序条件或排名存在缺口，不能据不完整历史推荐可信训练起点。')}
    return {'record_count':len(records),'valid_count':len(valid),'improvement_count':improvements,
        'entries':entries,'first_condition_change_id':first_change['run_id'] if first_change else None,
        'first_unresolved_change_id':first_unknown['run_id'] if first_unknown else None,
        'affected_ids':affected,'unresolved_ids':unresolved,'candidate_start':candidate,'tasks':[],
        'scope_note':'按 TSV 记录顺序，同时对照上一最佳（或所选参照）与初始条件。首次指已观察到的首次；缺口可能隐藏更早变化。代码差异不证明执行、继承、因果或成绩真实性。'}


def build_timeline(records, rebuild, pending):
    if any(isinstance((row.get('git') or {}).get('initial_comparison'),dict) for row in records):
        return _dual_timeline(records,rebuild,pending)
    return _legacy_timeline(records,rebuild,pending)
