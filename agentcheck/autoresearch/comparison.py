"""Choose logical comparison peers from TSV order, never Git availability.

Rows are score claims, not established physical executions or ancestry. A chosen
but unavailable reference is never replaced by a more convenient later object.
"""
from .common import is_candidate

MAX_REFERENCE_LINKS = 4096


def plan_comparisons(records, mode='previous-best', pair=None, *, reference_limit=None):
    if mode not in ('previous-best','initial','pair'):
        raise ValueError('comparison must be previous-best, initial or pair')
    if pair is not None and mode!='pair':
        raise ValueError('A manual pair requires comparison=pair')
    reference_limit = MAX_REFERENCE_LINKS if reference_limit is None else reference_limit
    if type(reference_limit) is not int or not 1<=reference_limit<=131072:
        raise ValueError('Reference-link bound must be an integer from 1 through 131072')
    initial = next((row for row in records if is_candidate(row)),None)
    selected_reference = selected_current = None
    if mode=='pair':
        if not isinstance(pair,(list,tuple)) or len(pair)!=2 or any(type(value) is not int for value in pair):
            raise ValueError('Provide two distinct eligible record ordinals as the comparison pair')
        if pair[0]==pair[1] or any(value<1 or value>len(records) for value in pair):
            raise ValueError('Comparison ordinals must be distinct existing records')
        selected_reference,selected_current = (records[value-1] for value in pair)
        if not all(is_candidate(row) for row in (selected_reference,selected_current)):
            raise ValueError('Both manual comparison records must be complete valid keep claims')
    ordinals = {row['run_id']:index for index,row in enumerate(records,1)}
    metadata = {'mode':mode,'order_basis':'tsv_order',
        'reference_id':selected_reference['run_id'] if selected_reference else None,
        'candidate_id':selected_current['run_id'] if selected_current else None,
        'initial_reference_id':initial['run_id'] if initial else None,
        'note':'References follow score claims in table order; neither execution order nor Git ancestry is established.'}
    plans, preceding, best_score = [],[],None
    for ordinal,row in enumerate(records,1):
        eligible = is_candidate(row)
        improvement = eligible and best_score is not None and row['reported_bpb']<best_score
        if mode=='previous-best':
            refs = preceding
            kind = 'previous_best_valid_keep'
        elif mode=='initial':
            refs = [initial] if initial is not None else []
            kind = 'initial_valid_keep'
        else:
            refs = [selected_reference] if row['run_id']==selected_current['run_id'] else []
            kind = 'manual_pair'
        reference = refs[-1] if refs else None
        if mode=='pair' and row['run_id']!=selected_current['run_id']:
            status,code,reason = 'not_selected','comparison_not_selected','This record is outside the explicitly selected manual pair.'
        elif reference is None:
            status,code,reason = 'no_reference','no_previous_candidate','No preceding eligible keep reference exists in this comparison view.'
            if mode=='initial':
                code,reason = 'no_initial_candidate','No eligible initial keep claim exists.'
        elif reference['run_id']==row['run_id']:
            status,code,reason = 'self_reference','no_distinct_reference','A record cannot provide evidence by being compared with itself.'
        else:
            status,code,reason = 'ready',None,None
        plans.append({'candidate_id':row['run_id'],'candidate_ordinal':ordinal,
            'reference_id':reference['run_id'] if reference else None,
            'reference_ids':[],'reference_count':len(refs),'reference_ids_truncated':False,
            'reference_ordinal':ordinals[reference['run_id']] if reference else None,
            'reference_kind':kind,'reference_ambiguous':len(refs)>1,
            'selection_status':status,'selection_reason_code':code,'selection_reason':reason,
            'is_improvement':improvement,'is_initial_candidate':initial is not None and row['run_id']==initial['run_id'],
            '_references':refs})
        if eligible:
            score = row['reported_bpb']
            if best_score is None or score<best_score:
                preceding,best_score = [row],score
            elif score==best_score:
                preceding.append(row)
    by_id,links = {item['candidate_id']:item for item in plans},0
    for row,_tier in priority_order(records,plans):
        item = by_id[row['run_id']]
        refs,count = item.pop('_references'),item['reference_count']
        if links+count>reference_limit:
            item.update(reference_ids_truncated=True,reference_ambiguous=True)
            if item['selection_status']=='ready':
                item.update(selection_status='plan_limited',selection_reason_code='plan_reference_bound',
                    selection_reason='Reference-link bound reached; all score rows and the full reference count remain preserved.')
        else:
            item['reference_ids'] = [reference['run_id'] for reference in refs[:count]]
            links += count
    return {'comparison':metadata,'rows':plans}


def priority_order(records, plans):
    """Review best claims first, then the observed improvement chain."""
    by_id = {item['candidate_id']:item for item in plans}
    candidates = [row for row in records if is_candidate(row)]
    best = min((row['reported_bpb'] for row in candidates),default=None)
    def tier(row):
        if by_id[row['run_id']]['selection_status']=='not_selected':
            return 4
        if is_candidate(row) and row['reported_bpb']==best:
            return 0
        if by_id[row['run_id']]['is_improvement']:
            return 1
        return 2 if is_candidate(row) else 3
    labels = ('best_candidate','improvement_chain','candidate','other','not_selected')
    return [(row,labels[tier(row)]) for row in sorted(records,key=tier)]
