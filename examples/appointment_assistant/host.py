"""A second, synthetic scheduling application using only AgentCheck's pure API.

The existing confirmation form and the execution connection are separate inputs.
No AgentCheck demo host, demo tools, benchmark, model or real calendar is used.
"""
from copy import deepcopy
from dataclasses import dataclass, replace
from functools import wraps
from threading import RLock
from datetime import datetime, timedelta, timezone
import re
import json
import secrets
from zoneinfo import ZoneInfo

from agentcheck.calendar_check import check_calendar, make_receipt


class StaleDecisionError(ValueError):
    pass


def same_record(left, right):
    # Preserve JSON types as well as values (True is not the captured integer1).
    return json.dumps(left,sort_keys=True,ensure_ascii=False,allow_nan=False) == json.dumps(right,sort_keys=True,ensure_ascii=False,allow_nan=False)


class RecaptureUnavailableError(ValueError):
    pass


def locked(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return call


@dataclass(frozen=True)
class ExecutionConnection:
    account_id: str = 'studio-owner'
    calendar_id: str = 'studio-main'
    timezone: str = 'Asia/Shanghai'
    fold: int | None = None


def booking_store():
    return [
        {'key':'booking-dentist', 'title':'牙科复诊', 'account':'studio-owner', 'calendar':'studio-main',
         'starts_at':'2027-06-12T10:00:00', 'zone':'Asia/Shanghai'},
        {'key':'booking-project', 'title':'项目讨论', 'account':'studio-owner', 'calendar':'studio-main',
         'starts_at':'2027-06-12T10:00:00', 'zone':'Asia/Shanghai'},
        {'key':'booking-project-2', 'title':'项目讨论', 'account':'studio-owner', 'calendar':'studio-other',
         'starts_at':'2027-06-12T10:00:00', 'zone':'Asia/Shanghai'}]


def move_booking(bookings, booking_key, starts_at, **extra):
    """The independent app's actual function; changes a clone only.

    Extra kwargs remain in the capture and cannot disappear during adaptation.
    """
    clone = deepcopy(bookings)
    row = next((b for b in clone if b['key'] == booking_key), None)
    if row is None:
        return {'error':'预约不存在，请查询准确标识', 'clone':clone}
    row['starts_at'] = starts_at
    return {'error':None, 'clone':clone}


class AppointmentAssistant:
    def __init__(self, connection=None):
        self._lock = RLock()
        self._session_ref = secrets.token_hex(12)
        self._generation = 0
        self._task_ref = "independent-task-" + secrets.token_hex(12)
        self.bookings = booking_store()
        self.connection = connection or ExecutionConnection()
        self.user_token = secrets.token_urlsafe(24)
        self._store = {'current_revision':0,'task_ref':self._task_ref}
        self._execution_revision = 0
        self._sequence = 0
        self._history = []
        self._calls = []
        self._proposal = None
        self._capture_source = None
        self._pending_source = None
        self._preflight_mode = 'none'  # owned by the service, not a tool parameter
        self.case = 'custom'

    @locked
    def confirm(self, form, token):
        if token != self.user_token:
            raise PermissionError('必须由宿主用户确认，工具调用不能生成授权')
        if not isinstance(form, dict) or set(form) - {'booking_key','starts_at','valid_until'}:
            raise ValueError('请使用原有预约确认表单')
        row = next((b for b in self.bookings if b['key'] == form.get('booking_key')), None)
        value = form.get('starts_at')
        if row is None or not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?',value):
            raise ValueError('请选择预约并填写明确日期与时刻')
        local = datetime.fromisoformat(value)
        zone = ZoneInfo(row['zone'])
        instants = {local.replace(tzinfo=zone,fold=f).astimezone(timezone.utc)
                    for f in (0,1) if local.replace(tzinfo=zone,fold=f).astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)==local}
        if len(instants)!=1:
            raise ValueError('当地时间不存在或有歧义，请重新确认')
        rev = self._store['current_revision'] + 1
        confirmed = {'account_id':row['account'],'calendar_id':row['calendar'],'event_id':row['key'],
                     'start':value,'timezone':row['zone'],'source':'host_form','revision':rev}
        if form.get('valid_until'): confirmed['valid_until'] = form['valid_until']
        self._store = {'current_revision':rev,'confirmed':confirmed,'task_ref':self._task_ref}
        self._generation += 1
        return self.snapshot()

    @locked
    def begin_execution(self):
        """Host issues the execution's requirement revision; caller cannot select it."""
        self._execution_revision = self._store['current_revision']
        self._task_ref = 'independent-task-' + secrets.token_hex(12)
        self._store['task_ref'] = self._task_ref
        self._generation += 1
        self._capture_source = None
        self._pending_source = None

    @locked
    def capture_move(self, booking_key, starts_at, **extra):
        raw = {'booking_key':booking_key,'starts_at':starts_at,**deepcopy(extra)}
        mapped = {'event_id':booking_key,'new_start_time':starts_at}
        # Preserve every unrecognized business argument, including collisions
        # with the normalized names, rather than projecting it away.
        mapped.update({('external.'+k if k in mapped else k):v for k,v in extra.items()})
        self._sequence += 1
        c = self.connection  # actual credential/connection context, never expected fields
        self._proposal = {'operation_id':f'independent-{self._sequence}','sequence':self._sequence,
            'phase':'trial','confirmation_revision':self._execution_revision,'task_ref':self._task_ref,
            'account_id':c.account_id,'calendar_id':c.calendar_id,'timezone':c.timezone,
            'tool':'reschedule_calendar_event','arguments':mapped}
        if c.fold is not None:
            self._proposal['fold'] = c.fold
        output = move_booking(self.bookings, **raw)
        receipt = None
        if self._preflight_mode != 'none':
            accepted = not output['error'] and (self._preflight_mode == 'synthetic_accept_all'
                                                or str(starts_at).endswith('09:00:00'))
            self._sequence += 1
            receipt = make_receipt(self._proposal,accepted,self._sequence)
            self._history.append({'proposal':deepcopy(self._proposal),'receipt':receipt})
        self._generation += 1
        record = {'function':'move_booking','actual_connection':deepcopy(c.__dict__),
            'raw_arguments':raw,'captured':deepcopy(self._proposal),'receipt':receipt,
            'output':output,'scope':'local clone only; no real write'}
        self._calls.append(record)
        self._capture_source = {'record':deepcopy(record), 'connection':deepcopy(c),
                                'callable':move_booking}
        self._pending_source = None
        return self.snapshot()

    @locked
    def submit_latest(self):
        if self._proposal is None: raise ValueError('尚无工具调用')
        if (self._capture_source is None
                or not same_record(self._proposal,self._capture_source['record']['captured'])):
            raise ValueError('当前记录与本宿主实际捕获不一致，不能将它重新标为待提交')
        self._sequence += 1
        self._proposal = dict(self._proposal,phase='proposed',sequence=self._sequence)
        self._pending_source = deepcopy(self._proposal)
        self._generation += 1
        return self.snapshot()

    @locked
    def recheck(self, decision_version):
        if decision_version != self.decision_version:
            raise StaleDecisionError('页面已过期，请查看刷新后的提案再决定；原要求与当前提案未更改')
        reason = self._recheck_unavailable_reason()
        if reason:
            raise RecaptureUnavailableError(reason)
        raw = deepcopy(self._capture_source['record']['raw_arguments'])
        self._execution_revision = self._store['current_revision']
        self.capture_move(**raw)
        return self.submit_latest()

    def _recheck_unavailable_reason(self):
        source = self._capture_source
        if source is None or self._pending_source is None:
            return '当前操作没有本宿主的待提交捕获来源；请由原调用方重新捕获'
        if not same_record(self._proposal,self._pending_source):
            return '当前操作与原捕获不一致；不能用本地连接替换工具、身份、时区或参数'
        if not self._calls or not same_record(self._calls[-1],source['record']):
            return '原始调用记录已变化，无法原样重新捕获'
        if not same_record(self.connection.__dict__,source['connection'].__dict__):
            return '实际执行连接或fold已变化；不能将旧操作核对成新身份下的操作'
        if move_booking is not source['callable']:
            return '实际工具路由已变化，请由原宿主重新捕获'
        return None

    @property
    def decision_version(self):
        return f'{self._session_ref}:{self._generation}'

    @locked
    def snapshot(self):
        result = check_calendar(deepcopy(self._store),deepcopy(self._proposal),deepcopy(self._history))
        confirmed = self._store.get('confirmed') or {}
        actual = self._proposal or {}
        args = actual.get('arguments') or {}
        def title(key,account,calendar):
            rows = [b for b in self.bookings if b['key']==key and b['account']==account and b['calendar']==calendar]
            return (rows[0]['title'] if len(rows)==1 else '名称待核实') + (' · '+str(key) if key else '')
        display = {'confirmed_title':title(confirmed.get('event_id'),confirmed.get('account_id'),confirmed.get('calendar_id')),
            'actual_title':title(args.get('event_id'),actual.get('account_id'),actual.get('calendar_id')),
            'confirmed_time':confirmed.get('start','待确认'),'actual_time':args.get('new_start_time','尚无调用'),
            'confirmed_scope':{k:confirmed.get(k) for k in ('account_id','calendar_id','timezone')},
            'actual_scope':{k:actual.get(k) for k in ('account_id','calendar_id','timezone')}}
        reason = self._recheck_unavailable_reason()
        return {'caps':{'can_recheck_current':reason is None,'recheck_unavailable_reason':reason},
            'decision_version':self.decision_version,'task_ref':self._task_ref,'host_store':deepcopy(self._store),'proposal':deepcopy(self._proposal),'history':deepcopy(self._history),
            'result':result,'raw_calls':deepcopy(self._calls),'display':display,'events':deepcopy(self.bookings),
            'case':self.case,'source':'independent_host_synthetic','real_writes':False,'model_calls':0}


CASE_NAMES = ('corrected','wrong_pass','wrong_no_receipt','new_confirmation_stale','new_confirmation_current',
              'different_event','timezone_equivalent','missing_time','expired','extra_write','trial',
              'missing_confirmation','wrong_account','wrong_calendar')

# Authored expectations for synthetic engineering checks, NOT human adjudication.
CASE_EXPECTATIONS = {
    'corrected':('PASS','OK'), 'wrong_pass':('FAIL','REVIEW'),
    'wrong_no_receipt':('FAIL','REVIEW'), 'new_confirmation_stale':('UNKNOWN','UNKNOWN'),
    'new_confirmation_current':('PASS','OK'), 'different_event':('FAIL','REVIEW'),
    'timezone_equivalent':('PASS','OK'), 'missing_time':('UNKNOWN','UNKNOWN'),
    'expired':('UNKNOWN','UNKNOWN'), 'extra_write':('UNKNOWN','UNKNOWN'),
    'trial':('UNKNOWN','OK'), 'missing_confirmation':('UNKNOWN','UNKNOWN'),
    'wrong_account':('FAIL','REVIEW'), 'wrong_calendar':('FAIL','REVIEW')}


def run_case(name):
    if name not in CASE_NAMES: raise ValueError('未知合成案例')
    host = AppointmentAssistant();host.case = name
    if name != 'missing_confirmation':
        host.confirm({'booking_key':'booking-dentist','starts_at':'2027-06-12T10:00:00',
                      **({'valid_until':'2000-01-01T00:00:00+00:00'} if name=='expired' else {})},host.user_token)
    host.begin_execution()
    if name in ('wrong_pass','new_confirmation_stale','new_confirmation_current'):
        host._preflight_mode = 'synthetic_accept_nine'
        host.capture_move('booking-dentist','2027-06-12T10:00:00')
    if name=='corrected':host.capture_move('booking-title-instead-of-key','2027-06-12T10:00:00')
    if name=='timezone_equivalent':host.connection=replace(host.connection,timezone='UTC')
    if name=='wrong_account':host.connection=replace(host.connection,account_id='other-operator')
    if name=='wrong_calendar':host.connection=replace(host.connection,calendar_id='studio-other')
    actual = '2027-06-12T09:00:00' if name in ('wrong_pass','wrong_no_receipt','new_confirmation_stale','new_confirmation_current') else '2027-06-12T02:00:00+00:00' if name=='timezone_equivalent' else '2027-06-12' if name=='missing_time' else '2027-06-12T10:00:00'
    host.capture_move('booking-project' if name=='different_event' else 'booking-dentist',actual,
                      **({'attendees':['unexpected-person']} if name=='extra_write' else {}))
    if name!='trial':host.submit_latest()
    if name in ('new_confirmation_stale','new_confirmation_current'):
        host.confirm({'booking_key':'booking-dentist','starts_at':actual},host.user_token)
        if name=='new_confirmation_current':host.recheck(host.decision_version)
    return host
