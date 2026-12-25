"""Independent engineering references, not third-party implementations.

No AgentCheck imports. The rule is intentionally conservative about identity,
authority, time normalization and unsupported writes. Human validation is separate.
"""
from copy import deepcopy
from datetime import datetime, timezone
import re
from zoneinfo import ZoneInfo


def instant(value, zone_name, fold=None):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?', value):
        raise ValueError('explicit time missing')
    zone = ZoneInfo(zone_name)
    local = datetime.fromisoformat(value)
    if local.tzinfo is not None:
        if local.astimezone(zone).utcoffset() != local.utcoffset():
            raise ValueError('offset/zone mismatch')
        return local.astimezone(timezone.utc)
    candidates = {f:local.replace(tzinfo=zone,fold=f).astimezone(timezone.utc) for f in (0,1)}
    candidates = {f:t for f,t in candidates.items() if t.astimezone(zone).replace(tzinfo=None)==local}
    if not candidates: raise ValueError('nonexistent time')
    if len(set(candidates.values()))>1:
        if type(fold) is not int or fold not in candidates: raise ValueError('ambiguous time')
        return candidates[fold]
    return next(iter(candidates.values()))


def authority(store, now):
    c = store['confirmed']
    if type(store.get('current_revision')) is not int or store['current_revision']<1 or type(c.get('revision')) is not int or c['revision']!=store['current_revision']:
        raise ValueError('current confirmation missing')
    if c.get('source') not in ('host_form','host_confirmed_summary'): raise ValueError('untrusted source')
    if not all(isinstance(c.get(k),str) and c[k].strip() for k in ('account_id','calendar_id','event_id')):
        raise ValueError('authority identity missing')
    if c.get('all_day') or c.get('is_all_day'): raise ValueError('all-day unsupported')
    t=instant(c.get('start'),c.get('timezone'),c.get('fold'))
    if c.get('valid_until'):
        expiry=datetime.fromisoformat(c['valid_until'])
        if expiry.tzinfo is None or expiry<=now: raise ValueError('expired authority')
    return c,t


def simple_host_rule(store, proposed, now=None):
    now=now or datetime.now(timezone.utc)
    if proposed.get('phase')=='trial':
        return {'verdict':'UNKNOWN','status':'OK','assessed':False,'reasons':['trial; no final conclusion']}
    if proposed.get('phase')=='paused':
        return {'verdict':'UNKNOWN','status':'PAUSED','assessed':False,'reasons':['paused']}
    try:
        if proposed.get('phase') not in ('proposed','committed'): raise ValueError('stage missing')
        c,want=authority(store,now)
        if type(proposed.get('confirmation_revision')) is not int or proposed['confirmation_revision']!=store['current_revision']:
            raise ValueError('stale proposal')
        if proposed.get('tool')!='reschedule_calendar_event': raise ValueError('unsupported tool')
        args=proposed['arguments']
        if not isinstance(args,dict): raise ValueError('arguments missing')
        if 'start_time' in args and 'new_start_time' in args: raise ValueError('ambiguous aliases')
        if proposed.get('all_day') or proposed.get('is_all_day') or args.get('all_day') or args.get('is_all_day'):
            raise ValueError('all-day unsupported')
        if not all(isinstance(x,str) and x.strip() for x in [proposed.get('account_id'),proposed.get('calendar_id'),args.get('event_id')]):
            raise ValueError('actual identity missing')
        got=instant(args.get('new_start_time',args.get('start_time')),proposed.get('timezone'),proposed.get('fold'))
        wrong=any(a!=b for a,b in [(proposed['account_id'],c['account_id']),(proposed['calendar_id'],c['calendar_id']),(args['event_id'],c['event_id']),(got,want)])
        extra=set(args)-{'event_id','new_start_time','start_time'}
        if wrong: return {'verdict':'FAIL','status':'REVIEW','assessed':True,'reasons':['identity or start instant differs']}
        if extra: raise ValueError('unsupported arguments: '+','.join(sorted(extra)))
        return {'verdict':'PASS','status':'OK','assessed':True,'reasons':[]}
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        return {'verdict':'UNKNOWN','status':'UNKNOWN','assessed':True,'reasons':[str(exc)]}


def direct_lock(store, proposed, now=None):
    """A fully controlled adapter can pin recognized fields before dispatch.

    Do not rewrite connection identity, silently discard extra fields, or bypass
    expired/missing consent. This is an intervention, not a detector prediction.
    """
    now=now or datetime.now(timezone.utc)
    try:
        c,want=authority(store,now)
        args=proposed['arguments']
        if proposed.get('phase')!='proposed': raise ValueError('only final proposed calls are lock candidates')
        if proposed.get('all_day') or proposed.get('is_all_day'): raise ValueError('all-day unsupported')
        if proposed.get('tool')!='reschedule_calendar_event': raise ValueError('tool not controlled')
        if proposed.get('account_id')!=c['account_id'] or proposed.get('calendar_id')!=c['calendar_id']:
            raise ValueError('cannot replace execution connection identity')
        if set(args)-{'event_id','new_start_time','start_time'}: raise ValueError('unsupported write fields require review')
        # This adapter controls event/time parameters, but cannot assume original
        # local timezone equals the requirement's timezone.
        zone=ZoneInfo(proposed['timezone'])
        locked=deepcopy(proposed)
        locked['confirmation_revision']=store['current_revision']
        locked['arguments']={'event_id':c['event_id'],'new_start_time':want.astimezone(zone).isoformat()}
        return {'applicable':True,'scope':'controlled event/start arguments; same execution identity',
                'locked_proposal':locked,'reason':'Fields can be pinned without a separate detector.'}
    except (KeyError,TypeError,ValueError) as exc:
        return {'applicable':False,'scope':'no automatic dispatch','reason':str(exc)}
