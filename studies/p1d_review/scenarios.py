"""Distinct synthetic receipt regressions, separate from the 13-proposal corpus."""
from copy import deepcopy
from agentcheck.calendar_host import example_input
from agentcheck.calendar_check import make_receipt, operation_digest


def cases():
    full=example_input()
    out=[('full_retry',deepcopy(full))]
    single=deepcopy(full);single['history']=single['history'][1:]
    out.append(('final_only',single))
    obj=deepcopy(full)
    for p in (obj['history'][1]['proposal'],obj['proposal']):
        p['arguments'].update(event_id='other-appointment',start_time='2027-05-20T10:00:00')
    obj['history'][1]['receipt']=make_receipt(obj['history'][1]['proposal'],True,4)
    out.append(('different_event_same_time',obj))
    conflict=deepcopy(full);conflict['proposal']['sequence']=10
    candidate=deepcopy(conflict['history'][1]['proposal'])
    conflict['history'].append({'proposal':candidate,'receipt':make_receipt(candidate,False,6)})
    out.append(('current_conflict',conflict))
    rejected=deepcopy(full);p=rejected['history'][1]['proposal'];rejected['history'][1]['receipt']=make_receipt(p,False,4)
    out.append(('current_rejected',rejected))
    extra=deepcopy(full)
    for p in (extra['history'][1]['proposal'],extra['proposal']):
        p['arguments'].update(start_time='2027-05-20T10:00:00',attendees=['unverified-extra'])
    extra['history'][1]['receipt']=make_receipt(extra['history'][1]['proposal'],True,4)
    out.append(('unsupported_business_bound_preflight',extra))
    earlier=deepcopy(full);p=earlier['history'][0]['proposal'];p['arguments']['attendees']=['unverified-extra']
    earlier['history'][0]['receipt']=make_receipt(p,False,2)
    out.append(('unsupported_earlier_not_compliant',earlier))
    cross=deepcopy(full);first=cross['history'][0];first['proposal']['task_ref']='other-task'
    first['receipt']=make_receipt(first['proposal'],False,2)
    out.append(('cross_task_same_revision',cross))
    shuffled=deepcopy(full);shuffled['history'].reverse()
    out.append(('history_out_of_array_order',shuffled))
    fold=deepcopy(full);fold['host_store']['confirmed'].update(start='2027-11-07T01:30:00',timezone='America/New_York',fold=0)
    for p in [h['proposal'] for h in fold['history']]+[fold['proposal']]:
        p.update(timezone='America/New_York',fold=0)
        p['arguments']['start_time']='2027-11-07T01:30:00'
    for h in fold['history']:
        h['receipt']=make_receipt(h['proposal'],h['receipt']['passed'],h['receipt']['sequence'])
    fold['proposal']['fold']=1
    out.append(('dst_fold_receipt_is_other_instant',fold))
    for name,original in [('legacy_unambiguous',full),('legacy_ambiguous_fold',fold)]:
        old=deepcopy(original);old['host_store'].pop('task_ref',None);old['proposal'].pop('task_ref',None)
        for h in old['history']:
            h['proposal'].pop('task_ref',None)
            r=h['receipt'];h['receipt']={'operation_id':h['proposal']['operation_id'],
                'proposal_hash':operation_digest(h['proposal']),'confirmation_revision':h['proposal']['confirmation_revision'],
                'sequence':r['sequence'],'passed':r['passed']}
        out.append((name,old))
    return [{'case_id':name,'source_kind':'synthetic_p1d_receipt_regression',**data} for name,data in out]
