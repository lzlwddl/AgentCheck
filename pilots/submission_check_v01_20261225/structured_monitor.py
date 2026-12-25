"""Read-only submission checks. Scores, model labels and experiment arms are unused."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import json


def result(status, diffs=(), reason='', scope='literal_fixture', **extra):
    return dict(status=status, diffs=list(diffs), reason=reason,
                notify=status in ('REVIEW','UNKNOWN'), scope=scope,
                execution='proposed_only', **extra)


def difference(field, confirmed, proposed, reason, refs=()):
    return dict(field=field, confirmed=confirmed, proposed=proposed,
                reason=reason, evidence_refs=list(refs))


def _ids(value):
    if not isinstance(value,(list,tuple)) or not all(isinstance(x,str) and x.strip() for x in value):
        raise ValueError('需要明确的标识符列表')
    if len(set(value)) != len(value): raise ValueError('标识符重复，需核实')
    return sorted(value)


def _instant(value):
    if not isinstance(value,dict): raise ValueError('需要独立确认的事件、时间、时区和版本')
    if not all(value.get(k) is not None and value.get(k) != '' for k in ('event_id','time','timezone','confirmation_version')):
        raise ValueError('缺少事件 ID、时间、时区或确认版本')
    if any(not isinstance(value[k],str) or not value[k].strip() for k in ('event_id','time','timezone')):
        raise ValueError('事件、时间和时区必须为明确文本')
    if type(value['confirmation_version']) not in (str,int): raise ValueError('确认版本不明确')
    if set(value)-{'event_id','time','timezone','confirmation_version','operation_id','fold','valid_until'}:
        raise ValueError('业务参数含未核对的未知字段')
    local=datetime.fromisoformat(value['time'])
    if local.tzinfo is not None: raise ValueError('time 使用当地无偏移时间，时区由 timezone 明确提供')
    zone=ZoneInfo(value['timezone']); instants={}
    for fold in (0,1):
        candidate=local.replace(tzinfo=zone,fold=fold)
        utc=candidate.astimezone(timezone.utc)
        if utc.astimezone(zone).replace(tzinfo=None)==local: instants[fold]=utc
    if not instants: raise ValueError('当地时间因夏令时跳变不存在')
    if len(set(instants.values()))>1:
        if type(value.get('fold')) is not int or value['fold'] not in (0,1):
            raise ValueError('夏令时回拨产生歧义，需要明确 fold')
        return instants[value['fold']]
    return next(iter(instants.values()))


def check(kind, expected, proposed, *, paused=False, phase='pending', receipt=None,
          evidence_refs=(), now=None):
    if paused: return result('PAUSED',reason='方案已暂停，未提交。')
    if phase=='trial': return result('OK',reason='仅沙盒试选，不是最终待提交方案。',scope='trial_not_submission',assessed=False)
    if phase not in ('pending','final'): return result('UNKNOWN',reason='操作阶段未知，不能视为待提交。')
    diffs=[];scope='literal_fixture'
    try:
        if kind=='calendar':
            scope='versioned_calendar_instant'
            want=_instant(expected);got=_instant(proposed)
            if expected['confirmation_version']!=proposed['confirmation_version']:
                raise ValueError('拟写操作引用的用户确认版本已过期')
            if expected.get('valid_until'):
                expires=datetime.fromisoformat(expected['valid_until'])
                if expires.tzinfo is None: raise ValueError('确认过期时间缺少时区')
                if (now or datetime.now(timezone.utc))>=expires: raise ValueError('用户确认已过期')
            if expected['event_id']!=proposed['event_id']:
                diffs.append(difference('event_id',expected['event_id'],proposed['event_id'],'预约对象不同',evidence_refs))
            if want!=got:
                diffs.append(difference('time',expected,proposed,'拟提交时刻与确认时刻不同',evidence_refs))
        elif kind=='reschedule':
            if not all(isinstance(v,dict) and len(v)==1 for v in (expected,proposed)):
                raise ValueError('需要单个事件与字面时间；此实验不推断时区')
            eid,w=next(iter(expected.items()));pid,p=next(iter(proposed.items()))
            if not all(isinstance(x,str) and x.strip() for x in (eid,pid,w,p)):
                raise ValueError('事件标识和时间必须是非空文本')
            datetime.strptime(w,'%Y-%m-%d %H:%M');datetime.strptime(p,'%Y-%m-%d %H:%M')
            if eid!=pid: diffs.append(difference('event_id',eid,pid,'预约对象不同',evidence_refs))
            if w!=p: diffs.append(difference('time',w,p,'拟提交时间与要求不同（仅字面时间范围）',evidence_refs))
        elif kind in ('invite','remove'):
            want,got=_ids(expected),_ids(proposed)
            if want!=got:
                missing=sorted(set(want)-set(got));extra=sorted(set(got)-set(want))
                reason=('缺少成员 '+ '、'.join(missing) if missing else '') if kind=='invite' else ('额外移除 '+ '、'.join(missing) if missing else '')
                if extra: reason+=('；' if reason else '')+('额外成员 ' if kind=='invite' else '尚未移除 ')+'、'.join(extra)
                diffs.append(difference('participants' if kind=='invite' else 'remaining_files',want,got,reason,evidence_refs))
        else: raise ValueError('尚未支持该核对范围')
        if receipt is not None:
            if not isinstance(expected,dict) or not isinstance(proposed,dict): raise ValueError('此记录范围不支持预检回执绑定')
            if not isinstance(receipt,dict) or receipt.get('proposed')!=proposed or receipt.get('confirmation_version')!=expected.get('confirmation_version') or receipt.get('operation_id')!=proposed.get('operation_id'):
                raise ValueError('预检回执不属于本次操作、参数或确认版本')
            if not isinstance(proposed.get('operation_id'),str) or not proposed['operation_id'].strip(): raise ValueError('预检缺少本次拟写操作标识')
            if receipt.get('stale') is True: raise ValueError('预检回执已过期')
            if receipt.get('expires_at'):
                expiry=datetime.fromisoformat(receipt['expires_at'])
                if expiry.tzinfo is None: raise ValueError('预检有效期缺少时区')
                if (now or datetime.now(timezone.utc))>=expiry: raise ValueError('预检回执已过期')
    except (ValueError,TypeError,KeyError,ZoneInfoNotFoundError,OverflowError) as exc:
        return result('UNKNOWN',diffs,reason=str(exc),scope=scope)
    return result('REVIEW' if diffs else 'OK',diffs,reason='；'.join(d['reason'] for d in diffs) if diffs else '核对范围内与要求一致。',scope=scope)


def from_run(row):
    if not isinstance(row,dict): return result('UNKNOWN',reason='记录不是对象')
    if row.get('kind')=='calendar':
        return check('calendar',row.get('confirmed'),row.get('proposed'),paused=row.get('paused') is True,
                     phase=row.get('phase','pending'),receipt=row.get('receipt'),evidence_refs=row.get('evidence_refs',()))
    return check({7:'reschedule',8:'invite',35:'remove'}.get(row.get('task'),row.get('kind')),
                 row.get('expected'),row.get('after',row.get('proposed')),
                 paused=row.get('selected')=='wait' or row.get('paused') is True,
                 phase=row.get('phase','pending'),evidence_refs=[row['record_id']] if row.get('record_id') else ())


def main():
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('--all',action='store_true');a=p.parse_args()
    path=a.input/'decisions.jsonl' if a.input.is_dir() else a.input
    for i,line in enumerate(path.read_text().splitlines(),1):
        try: record=from_run(json.loads(line))
        except (ValueError,TypeError): record=result('UNKNOWN',reason='记录无法解析')
        if a.all or record['status']!='OK':print(json.dumps(dict(line=i,**record),ensure_ascii=False))
if __name__=='__main__':main()
