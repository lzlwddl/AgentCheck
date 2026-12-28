"""Table-order improvement history with scoped candidate-preservation advice."""
from .common import is_candidate, finite_number, REVIEW_LABELS
from .coverage import current_budget, configuration_gap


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


def build_timeline(records, rebuild, pending):
    valid = [r for r in records if is_candidate(r)]
    initial = valid[0] if valid else None
    initial_ordinal = next((i for i,r in enumerate(records,1) if r is initial),None)
    initial_budget = current_budget(initial.get('git') or {}, rebuild) if initial else None
    previous_best = None
    improvements = 0
    first_change = None
    affected, entries = [], []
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
            changed = any(f['changed'] and f['kind'] in ('evaluation_parameter','metric_expression')
                          for f in review['facts'])
            metric_changed = any(f['changed'] and f['kind']=='metric_expression' for f in review['facts'])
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
            if first_change is None:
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
            'candidate_start':candidate,'tasks':[],
            'scope_note':'按 TSV 行序描述分数声明，不证明实际执行次序、Git 继承或因果影响。首次是已观察到的首次；未知行可能隐藏更早变化。候选未独立复评。'}
