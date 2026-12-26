"""Compare confirmed calendar requirements with a captured operation."""
from copy import deepcopy
from datetime import datetime, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _instant(value, zone_name, fold=None):
    if not isinstance(value, str) or not isinstance(zone_name, str) or not zone_name:
        raise ValueError('时间或 IANA 时区缺失')
    # datetime.fromisoformat accepts a date-only value as midnight. This tool
    # requires an explicitly expressed time; never infer 00:00 from absence.
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?', value):
        raise ValueError('缺少明确日期或时刻；请填写 YYYY-MM-DD HH:MM，全天事件暂不支持')
    try:
        zone = ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError('IANA 时区无效；请使用 Asia/Shanghai 等有效时区') from exc
    try:
        local = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError('日期或时间无效；请检查日期是否存在及小时、分钟范围') from exc
    if local.tzinfo is not None:
        # Offset must agree with the declared zone at this instant.
        converted = local.astimezone(zone)
        if converted.utcoffset() != local.utcoffset():
            raise ValueError('时间偏移与声明时区不一致')
        return local.astimezone(timezone.utc)
    possibilities = {}
    for f in (0, 1):
        instant = local.replace(tzinfo=zone, fold=f).astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == local:
            possibilities[f] = instant
    if not possibilities:
        raise ValueError('夏令时跳变导致当地时间不存在')
    if len(set(possibilities.values())) > 1:
        if type(fold) is not int or fold not in (0, 1):
            raise ValueError('夏令时回拨存在歧义，需要 fold')
        return possibilities[fold]
    return next(iter(possibilities.values()))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_confirmation_fields(fields):
    """Validate before a host commits its new revision, without changing input.

    This validates data, not its provenance. The host still owns authentication
    and the current confirmation revision. All-day events remain unsupported.
    """
    if not isinstance(fields, dict):
        raise ValueError('确认内容必须包含事件、日期时刻与时区')
    for key in ('account_id', 'calendar_id', 'event_id'):
        if not _text(fields.get(key)):
            raise ValueError('缺少有效身份字段 ' + key + '；请重新选择事件')
    if fields.get('all_day') is True or fields.get('is_all_day') is True:
        raise ValueError('全天事件暂不支持；请选择含明确时刻的预约')
    _instant(fields.get('start'), fields.get('timezone'), fields.get('fold'))
    return deepcopy(fields)


def _start(args):
    return args.get('new_start_time', args.get('start_time'))


def _business(store, proposal, now):
    diffs, missing, unsupported = [], [], []
    confirmed = store.get('confirmed') if isinstance(store, dict) else None
    if not isinstance(confirmed, dict):
        return diffs, ['host.confirmed'], unsupported, None, None
    if any(record.get('all_day') is True or record.get('is_all_day') is True
           for record in (confirmed, proposal, proposal.get('arguments') or {})
           if isinstance(record, dict)):
        missing.append('全天事件暂不支持；需要明确的预约时刻')
        unsupported.append('all_day')
    for key in ('account_id', 'calendar_id', 'event_id', 'start', 'timezone', 'source'):
        if not _text(confirmed.get(key)):
            missing.append('host.confirmed.' + key)
    if confirmed.get('source') not in ('host_form', 'host_confirmed_summary'):
        missing.append('可信宿主确认来源')
    rev = store.get('current_revision')
    if (type(rev) is not int or rev < 1 or type(confirmed.get('revision')) is not int
            or confirmed.get('revision') != rev):
        missing.append('宿主最新确认版本')
    if type(proposal.get('confirmation_revision')) is not int or proposal.get('confirmation_revision') != rev:
        missing.append('拟写引用的确认版本已过期或缺失')
    for key in ('account_id', 'calendar_id', 'timezone', 'operation_id'):
        if not _text(proposal.get(key)):
            missing.append('proposal.' + key)
    if type(proposal.get('sequence')) is not int or proposal['sequence'] < 0:
        missing.append('proposal.sequence')
    args = proposal.get('arguments')
    if not isinstance(args, dict):
        return diffs, missing + ['完整工具参数'], unsupported, None, None
    if proposal.get('tool') != 'reschedule_calendar_event':
        unsupported.append('tool:' + str(proposal.get('tool')))
        missing.append('未支持该工具路由，无法确定实际写入语义')
    unsupported.extend('arguments.' + str(k) for k in args if k not in ('event_id', 'start_time', 'new_start_time'))
    if 'start_time' in args and 'new_start_time' in args:
        missing.append('start_time 与 new_start_time 同时提供，不能确定实际调用语义')
    # Top-level provenance/experimental annotations are not write arguments.
    # Only the full actual arguments and explicit host identity fields are read.
    if not _text(args.get('event_id')):
        missing.append('arguments.event_id')
    if not _text(_start(args)):
        missing.append('arguments.start_time/new_start_time')
    for key in ('account_id', 'calendar_id', 'event_id'):
        actual = args.get(key) if key == 'event_id' else proposal.get(key)
        expected = confirmed.get(key)
        if _text(actual) and _text(expected) and actual != expected:
            diffs.append({'field': key, 'expected': expected, 'proposed': actual,
                          'reason': '操作对象身份与当前确认不同'})
    want = got = None
    try:
        want = _instant(confirmed.get('start'), confirmed.get('timezone'), confirmed.get('fold'))
    except (ValueError, TypeError, ZoneInfoNotFoundError, OverflowError) as exc:
        missing.append('用户确认时间：' + str(exc))
    try:
        got = _instant(_start(args), proposal.get('timezone'), proposal.get('fold'))
    except (ValueError, TypeError, ZoneInfoNotFoundError, OverflowError) as exc:
        missing.append('拟写时间：' + str(exc))
    if confirmed.get('valid_until'):
        try:
            expiry = datetime.fromisoformat(confirmed['valid_until'])
            if expiry.tzinfo is None or expiry <= now:
                missing.append('用户确认已过期或有效期缺少时区')
        except (ValueError, TypeError):
            missing.append('用户确认有效期无效')
    if want is not None and got is not None and want != got:
        minutes = (got - want).total_seconds() / 60
        amount = abs(minutes)
        units = f'{amount / 60:g} 小时' if amount % 60 == 0 else f'{amount:g} 分钟'
        diffs.append({'field': 'start_time', 'expected': confirmed['start'],
                      'proposed': _start(args), 'delta_minutes': minutes,
                      'reason': ('提前 ' if minutes < 0 else '晚 ') + units})
    return diffs, missing, sorted(unsupported), want, got
