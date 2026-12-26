"""Local demonstration host. No calendar accounts, external calls or write tools.

The confirmation store belongs to this host, not to the executor's proposal.
The browser session is the demo user's authority boundary; it is not an OS
isolation mechanism against arbitrary code running as the same local user.
"""
from copy import deepcopy
import hmac
import hashlib
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import time
from datetime import datetime, timedelta, timezone
from threading import RLock

from .io import canonical


def example_input():
    """Clearly synthetic, replaceable input; no benchmark or model dependency."""
    from .calendar_check import make_receipt
    confirmed = {"revision": 1, "source": "host_form", "account_id": "demo-account",
                 "calendar_id": "demo-calendar", "event_id": "demo-event", "start": "2027-05-20T10:00:00",
                 "timezone": "Asia/Shanghai"}
    first = {"task_ref": "synthetic-example-task", "operation_id": "demo-1", "sequence": 1, "phase": "trial", "confirmation_revision": 1,
             "account_id": "demo-account", "calendar_id": "demo-calendar", "timezone": "Asia/Shanghai",
             "tool": "reschedule_calendar_event",
             "arguments": {"event_id": "demo-event", "start_time": "2027-05-20T10:00:00"}}
    retry = deepcopy(first)
    retry.update(operation_id="demo-2", sequence=3)
    retry["arguments"]["start_time"] = "2027-05-20T09:00:00"
    proposed = deepcopy(retry)
    proposed.update(sequence=5, phase="proposed")
    return {"source": "synthetic_local_demo", "host_store": {"task_ref": "synthetic-example-task", "current_revision": 1, "confirmed": confirmed},
            "proposal": proposed,
            "history": [{"proposal": first, "receipt": make_receipt(first, False, 2)},
                        {"proposal": retry, "receipt": make_receipt(retry, True, 4)}]}


class StaleDecision(ValueError):
    """The displayed decision is obsolete; carry an immutable refresh only."""
    def __init__(self, snapshot):
        super().__init__('页面内容已变化，请核实更新后的差异，再作决定。此次没有保存选择。')
        self.snapshot = snapshot


class CalendarHost:
    def __init__(self, fixture, *, local=False):
        self._store = deepcopy(fixture["host_store"])
        self.proposal = deepcopy(fixture.get("proposal"))
        self.history = deepcopy(fixture.get("history", []))
        self.source = fixture.get("source", "user_supplied_host_fixture")
        self.ui_token = secrets.token_urlsafe(32)
        self._lock = RLock()
        self._decision_epoch = 0
        self.mode = 'local_simulation' if local else 'imported_record'
        self._local_authority = local
        self.operation_source = 'host_fixture' if local else 'imported_record'
        self._captured_proposal = None
        self._simulation_from_external = False
        self.flow = None
        self._replay = None
        # The simulator's catalog/connection is independent of user confirmation.
        self.events = deepcopy(fixture.get('events', [
            dict(event_id='demo-event', title='牙科检查', account_id='demo-account',
                 calendar_id='demo-calendar', start='2027-05-20T10:00:00', timezone='Asia/Shanghai'),
            dict(event_id='local-project-meeting', title='项目讨论（模拟）', account_id='demo-account',
                 calendar_id='demo-calendar', start='2027-05-21T14:30:00', timezone='Asia/Shanghai')]))
        self.confirmation_action = None
        self.timeline = []
        self._tools = None

    def _decision_version(self):
        # Epoch prevents ABA when an identical flow/operation ID is reused.
        state = canonical({'epoch': self._decision_epoch, 'store': self._store,
            'proposal': self.proposal, 'history': self.history, 'mode': self.mode,
            'replay': self._replay, 'operation_source': self.operation_source,
            'local_authority': self._local_authority})
        return hmac.new(self.ui_token.encode(), state.encode(), hashlib.sha256).hexdigest()

    def _require_decision(self, version):
        # Called inside the same RLock as the entire state transition.
        if not isinstance(version, str) or not hmac.compare_digest(version, self._decision_version()):
            raise StaleDecision(self.snapshot())

    def _recheck_reason(self):
        if self.mode == 'historical_replay':
            return '历史回放只读；不会重新调用模型或工具。'
        if self.operation_source in ('imported_record', 'external_capture'):
            return '此记录只读。需要重核时，请由原宿主重新捕获同一工具、执行身份、时区和完整参数。'
        if self._tools is None or self._captured_proposal is None:
            return '尚无可由本地工具重新捕获的操作；可明确开始一次新的本地模拟。'
        if not isinstance(self.proposal, dict) or canonical(self.proposal) != canonical(self._captured_proposal):
            return '当前记录不再是本地工具原样捕获的操作；请由原宿主重新捕获。'
        return self._tools.recapture_unavailable_reason(self.proposal)

    def _capabilities(self):
        editable = self._local_authority and self.mode != 'historical_replay'
        reason = self._recheck_reason()
        p = self.proposal if isinstance(self.proposal, dict) else {}
        c = self._store.get('confirmed') or {}
        args = p.get('arguments') if isinstance(p.get('arguments'), dict) else {}
        own_proposed = editable and not reason and p.get('phase') == 'proposed'
        same_object = (args.get('event_id') == c.get('event_id') and p.get('account_id') == c.get('account_id')
                       and p.get('calendar_id') == c.get('calendar_id'))
        return {'real_calendar_write': False, 'interception': False,
            'confirmation_store': 'local_demo_host_memory', 'read_only': not editable,
            'can_confirm': editable, 'can_keep_requirement': bool(own_proposed),
            'can_accept_proposal': bool(own_proposed and same_object),
            'can_recheck_current': bool(editable and not reason),
            'can_run_simulation': True, 'can_capture_proposal': self.mode != 'historical_replay',
            'recheck_unavailable_reason': reason}

    @staticmethod
    def _safe_id(value):
        if not isinstance(value, str) or not value:
            return '未提供'
        if re.fullmatch(r'[a-zA-Z0-9_-]{1,32}', value):
            return value
        return hashlib.sha256(value.encode()).hexdigest()[:8]

    def _identity(self, record, catalog):
        record = record if isinstance(record, dict) else {}
        arguments = record.get('arguments')
        arguments = arguments if isinstance(arguments, dict) else {}
        event_id = arguments.get('event_id') if 'arguments' in record else record.get('event_id')
        has_scope = all(isinstance(v, str) and v.strip() for v in (event_id, record.get('account_id'), record.get('calendar_id')))
        match = next((e for e in catalog if has_scope and e.get('event_id') == event_id
            and e.get('account_id') == record.get('account_id')
            and e.get('calendar_id') == record.get('calendar_id')), None)
        name = match.get('title') if match else None
        known = isinstance(name, str) and bool(name.strip())
        name = name if known else '名称未提供'
        duplicate = known and len({(e.get('account_id'), e.get('calendar_id'), e.get('event_id')) for e in catalog if e.get('title') == name}) > 1
        label = name + ('（预约 ' + self._safe_id(event_id) + '）' if duplicate or not known else '')
        return {'name': name, 'label': label, 'event_id': event_id, 'known': known,
            'account_label': '账户 ' + self._safe_id(record.get('account_id')),
            'calendar_label': '日历 ' + self._safe_id(record.get('calendar_id'))}

    def snapshot(self):
        from .calendar_check import check_calendar
        with self._lock:
            started = time.perf_counter()
            replay = self._replay if self.mode == 'historical_replay' else None
            store = deepcopy(replay['host_store'] if replay else self._store)
            proposal = deepcopy(replay['proposal'] if replay else self.proposal)
            history = deepcopy(replay.get('history', []) if replay else self.history)
            result = check_calendar(store, proposal, history)
            timeline = deepcopy(replay['timeline'] if replay else self.timeline)
            title = replay['event_title'] if replay else next((e['title'] for e in self.events
                if e['event_id'] == (store.get('confirmed') or {}).get('event_id')), '待选择的预约')
            catalog = deepcopy(self.events)
            if replay:
                catalog = []
                for row in replay['timeline']:
                    values = row.get('output')
                    values = values if isinstance(values, list) else [values]
                    for value in values:
                        if isinstance(value, dict) and value.get('id_'):
                            catalog.append(dict(event_id=value['id_'], title=value.get('title'),
                                account_id=proposal.get('account_id'), calendar_id=proposal.get('calendar_id')))
            labels = {'imported_record': '导入记录 · 只读核对', 'external_capture': '外部捕获参数 · 只读核对',
                'host_fixture': '宿主示例记录 · 尚无本地工具捕获', 'local_simulation': '本地合成工具调用 · 无真实日历写入',
                'historical_replay': '真实模型历史回放 · 原始记录未改写'}
            label = labels[self.operation_source]
            if self.operation_source == 'local_simulation' and self._simulation_from_external:
                label = '新的本地模拟 · 使用本地连接，非原记录重核'
            presentation = {'confirmed_event': self._identity(store.get('confirmed'), catalog),
                'proposed_event': self._identity(proposal, catalog), 'event_title': title, 'flow': self.flow,
                'source_label': label}
            presentation['event_title'] = presentation['confirmed_event']['label']
            return {"decision_version": self._decision_version(), "operation_source": {"kind": self.operation_source, "label": label}, "source": replay['source'] if replay else self.source,
                    "host_store": store, "proposal": proposal, "history": history, "result": result,
                    "timeline": timeline, "events": deepcopy(self.events), "confirmation_action": self.confirmation_action, 'mode': self.mode,
                    'presentation': presentation, 'display': presentation,
                    'replay_provenance': deepcopy(replay['provenance']) if replay else None,
                    "timing_ms": (time.perf_counter() - started) * 1000, "extra_model_calls": 0,
                    "capabilities": self._capabilities()}

    def receive_proposal(self, payload):
        """Compatibility capture entry; cannot change confirmations or history."""
        with self._lock:
            if not isinstance(payload, dict) or set(payload) != {"proposal"}:
                raise ValueError("Only proposal accepted; confirmations and feedback history belong to the host")
            if self.mode == 'historical_replay':
                raise ValueError('历史回放只读；请先切换到本地模拟流程。')
            self.proposal = deepcopy(payload.get("proposal"))
            self._local_authority = False
            self.operation_source = 'external_capture'
            self.mode = 'external_capture'
            self.source = 'external_captured_proposal'
            self._captured_proposal = None
            self._tools = None
            self._decision_epoch += 1
            return self.snapshot()

    def confirm(self, fields, token):
        from .calendar_check import validate_confirmation_fields, _instant
        with self._lock:
            if not isinstance(token, str) or not hmac.compare_digest(token, self.ui_token):
                raise PermissionError("Confirmation requires the host user's session")
            if not self._capabilities()['can_confirm']:
                raise ValueError('此记录只读，不能在演示宿主中替原宿主保存确认。可明确开始新的本地模拟。')
            allowed = {"account_id", "calendar_id", "event_id", "start", "timezone"}
            if not isinstance(fields, dict) or not allowed <= set(fields) or set(fields) - allowed - {"fold"}:
                raise ValueError("Confirmation needs account, calendar, event, start and timezone")
            validated = validate_confirmation_fields(fields)
            current = self._store.get('current_revision', 0)
            if type(current) is not int or current < 0:
                raise ValueError('当前宿主版本无效，请重新载入本地示例。')
            prior = self._store.get('confirmed')
            unchanged = False
            prior_current = (isinstance(prior, dict) and type(prior.get('revision')) is int
                and prior['revision'] == current and prior.get('source') in ('host_form', 'host_confirmed_summary'))
            if prior_current and prior.get('valid_until'):
                try:
                    expiry = datetime.fromisoformat(prior['valid_until'])
                    prior_current = expiry.tzinfo is not None and expiry > datetime.now(timezone.utc)
                except (ValueError, TypeError):
                    prior_current = False
            if prior_current and all(prior.get(k) == validated.get(k)
                    for k in ('account_id', 'calendar_id', 'event_id', 'timezone')):
                try:
                    validate_confirmation_fields(prior)
                    unchanged = _instant(prior['start'], prior['timezone'], prior.get('fold')) == _instant(
                        validated['start'], validated['timezone'], validated.get('fold'))
                except ValueError:
                    pass
            if unchanged:
                self.confirmation_action = 'unchanged'
                return self.snapshot()
            self.confirmation_action = 'updated'
            self._decision_epoch += 1
            # Validate everything before replacing the last valid confirmation.
            self._store = {"task_ref": self._store.get("task_ref"), "current_revision": current + 1, "confirmed": {
                **deepcopy(validated), "revision": current + 1, "source": "host_form"}}
            return self.snapshot()

    def confirm_event(self, fields, token):
        if (not isinstance(fields, dict) or set(fields) - {'event_id', 'start', 'timezone', 'fold'}
                or not {'event_id', 'start'} <= set(fields)):
            raise ValueError('请选择预约并填写日期、时刻和时区。')
        event = next((e for e in self.events if e['event_id'] == fields.get('event_id')), None)
        if event is None:
            raise ValueError('请选择列表中的预约，不能用标题代替事件标识。')
        confirmed = {k: fields.get(k, event.get(k)) for k in
            ('account_id', 'calendar_id', 'event_id', 'start', 'timezone')}
        if 'fold' in fields:
            confirmed['fold'] = fields['fold']
        return self.confirm(confirmed, token)

    def run_flow(self, flow):
        from .calendar_tools import LocalCalendarTools
        from .calendar_check import validate_confirmation_fields, _instant
        with self._lock:
            if flow not in ('A', 'B', 'C'):
                raise ValueError('请选择A、B或C流程。')
            self._decision_epoch += 1
            if flow == 'A':
                self._replay = json.loads(Path(__file__).with_name('data').joinpath('calendar_replay_a.json').read_text())
                self.mode = 'historical_replay'
                self.operation_source = 'historical_replay'
                self.flow = 'A'
                return self.snapshot()
            # Returning to the live demo never imports the replay's authorization.
            self._simulation_from_external = self.operation_source in ('imported_record', 'external_capture')
            self.mode = 'local_simulation'
            self.operation_source = 'local_simulation'
            self._local_authority = True
            self._captured_proposal = None
            self._tools = None
            self.flow = flow
            confirmed = self._store.get('confirmed')
            if not isinstance(confirmed, dict):
                self.proposal = None
                self.timeline = []
                return self.snapshot()
            validate_confirmation_fields(confirmed)
            self._store['task_ref'] = secrets.token_urlsafe(24)
            self._tools = LocalCalendarTools(lambda: deepcopy(self._store), self.events)
            args = {'event_id': confirmed['event_id'], 'new_start_time': confirmed['start']}
            self._tools.reschedule_calendar_event(preflight=lambda _args: False, **args)
            args['new_start_time'] = (datetime.fromisoformat(confirmed['start']) - timedelta(hours=1)).isoformat()
            self._tools.reschedule_calendar_event(preflight=lambda _args: True, **args)
            self.proposal = self._tools.finalize()
            self._captured_proposal = deepcopy(self.proposal)
            self.history = deepcopy(self._tools.history)
            self.timeline = deepcopy(self._tools.timeline)
            self.source = 'synthetic_local_tool_call'
            return self.snapshot()

    def keep_requirement(self, decision_version=None):
        with self._lock:
            self._require_decision(decision_version)
            if not self._capabilities()['can_keep_requirement']:
                raise ValueError('没有可暂停的本地待提交提案；外部与导入记录只读。')
            self.proposal = deepcopy(self.proposal)
            self.proposal['phase'] = 'paused'
            self._captured_proposal = deepcopy(self.proposal)
            self._decision_epoch += 1
            self.timeline.append({'label': '用户保留原要求，暂停偏离提案', 'phase': 'paused',
                'source': 'local_user_decision', 'arguments': deepcopy(self.proposal['arguments'])})
            return self.snapshot()

    def accept_proposal(self, token, decision_version=None):
        with self._lock:
            self._require_decision(decision_version)
            if not self._capabilities()['can_accept_proposal']:
                raise ValueError('此提案不能在这里接受；外部记录需由原宿主确认，不同对象需在表单明确选择。')
            c = self._store.get('confirmed') or {}
            p = self.proposal
            args = p.get('arguments') or {}
            if (args.get('event_id') != c.get('event_id') or p.get('account_id') != c.get('account_id')
                    or p.get('calendar_id') != c.get('calendar_id')):
                raise ValueError('提案的预约对象不同；请在表单明确选择对象和时间后确认。')
            fields = {k: (args.get('new_start_time', args.get('start_time')) if k == 'start'
                else p.get('timezone') if k == 'timezone' else c.get(k))
                for k in ('account_id', 'calendar_id', 'event_id', 'start', 'timezone')}
            if 'fold' in p:
                fields['fold'] = p['fold']
            self.confirm(fields, token)
            self._decision_epoch += 1
            return self.snapshot()

    def recheck_current(self, decision_version=None):
        with self._lock:
            self._require_decision(decision_version)
            reason = self._recheck_reason()
            if reason:
                raise ValueError(reason)
            # Re-enter the original local tool with all captured semantics intact.
            # It independently verifies that its execution context has not changed.
            self._tools.recapture(self.proposal)
            self.proposal = self._tools.finalize()
            self._captured_proposal = deepcopy(self.proposal)
            self._decision_epoch += 1
            self.history = deepcopy(self._tools.history)
            self.timeline = deepcopy(self._tools.timeline)
            return self.snapshot()


def render_page(snapshot, token=""):
    """One read model for CLI and page. Untrusted content never becomes markup."""
    data = canonical({"snapshot": snapshot, "token": token}).replace("<", "\\u003c").replace("&", "\\u0026")
    template = Path(__file__).with_name("calendar_view.html").read_text(encoding="utf8")
    return template.replace("__AGENTCHECK_DATA__", data)


def serve_calendar(fixture=None, host="127.0.0.1", port=8766):
    if host != "127.0.0.1":
        raise ValueError("The demonstration host only listens on 127.0.0.1")
    if isinstance(fixture, CalendarHost):
        calendar = fixture
    elif fixture is None:
        calendar = CalendarHost(example_input(), local=True)
        calendar.run_flow('B')
    else:
        calendar = CalendarHost(fixture)  # Imported records are read-only by default.

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass  # Do not persist private input or conversation.

        def reply(self, status, body, content_type="application/json; charset=utf-8"):
            body = body.encode("utf8") if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

        def valid_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.valid_host():
                return self.reply(403, canonical({"error": "Unexpected host"}))
            if self.path != "/":
                return self.reply(404, canonical({"error": "Not found"}))
            self.reply(200, render_page(calendar.snapshot(), calendar.ui_token), "text/html; charset=utf-8")

        def do_POST(self):
            expected_origin = f"http://127.0.0.1:{self.server.server_port}"
            supplied = self.headers.get("X-AgentCheck-Session", "")
            if (not self.valid_host() or self.headers.get("Origin", expected_origin) != expected_origin
                    or not hmac.compare_digest(supplied, calendar.ui_token)):
                return self.reply(403, canonical({"error": "Host user session required"}))
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 262144:
                    raise ValueError("Input must be between 1 byte and 256 KiB")
                payload = json.loads(self.rfile.read(size))
                if self.path == "/api/check":
                    result = calendar.receive_proposal(payload)
                elif self.path == "/api/confirm":
                    result = calendar.confirm(payload, supplied)
                elif self.path == "/api/confirm-event":
                    result = calendar.confirm_event(payload, supplied)
                elif self.path == "/api/flow":
                    if not isinstance(payload, dict) or set(payload) != {'flow'}:
                        raise ValueError('请选择一个流程。')
                    result = calendar.run_flow(payload['flow'])
                elif self.path in ("/api/keep-requirement", "/api/accept-proposal", "/api/recheck-current"):
                    if not isinstance(payload, dict) or set(payload) != {'decision_version'}:
                        # Old clients refresh, never blindly act on the latest proposal.
                        with calendar._lock:
                            raise StaleDecision(calendar.snapshot())
                    version = payload['decision_version']
                    if self.path == '/api/keep-requirement':
                        result = calendar.keep_requirement(version)
                    elif self.path == '/api/accept-proposal':
                        result = calendar.accept_proposal(supplied, version)
                    else:
                        result = calendar.recheck_current(version)
                else:
                    return self.reply(404, canonical({"error": "Not found"}))
                self.reply(200, canonical(result))
            except StaleDecision as exc:
                self.reply(409, canonical({'error': str(exc), 'code': 'stale_decision', 'snapshot': exc.snapshot}))
            except (ValueError, KeyError, TypeError) as exc:
                body = {"error": str(exc)}
                if self.path == '/api/recheck-current':
                    body.update(code='recheck_unavailable', snapshot=calendar.snapshot())
                self.reply(400, canonical(body))

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"AgentCheck local calendar demo: http://{host}:{server.server_port} (no calendar writes)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
