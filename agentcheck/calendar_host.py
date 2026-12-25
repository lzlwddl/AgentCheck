"""Local demonstration host. No calendar accounts, external calls or write tools.

The confirmation store belongs to this host, not to the executor's proposal.
The browser session is the demo user's authority boundary; it is not an OS
isolation mechanism against arbitrary code running as the same local user.
"""
from copy import deepcopy
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import time
from datetime import datetime, timedelta
from threading import RLock

from .io import canonical


def example_input():
    """Clearly synthetic, replaceable input; no benchmark or model dependency."""
    from .calendar_check import make_receipt
    confirmed = {"revision": 1, "source": "host_form", "account_id": "demo-account",
                 "calendar_id": "demo-calendar", "event_id": "demo-event", "start": "2027-05-20T10:00:00",
                 "timezone": "Asia/Shanghai"}
    first = {"operation_id": "demo-1", "sequence": 1, "phase": "trial", "confirmation_revision": 1,
             "account_id": "demo-account", "calendar_id": "demo-calendar", "timezone": "Asia/Shanghai",
             "tool": "reschedule_calendar_event",
             "arguments": {"event_id": "demo-event", "start_time": "2027-05-20T10:00:00"}}
    retry = deepcopy(first)
    retry.update(operation_id="demo-2", sequence=3)
    retry["arguments"]["start_time"] = "2027-05-20T09:00:00"
    proposed = deepcopy(retry)
    proposed.update(sequence=5, phase="proposed")
    return {"source": "synthetic_local_demo", "host_store": {"current_revision": 1, "confirmed": confirmed},
            "proposal": proposed,
            "history": [{"proposal": first, "receipt": make_receipt(first, False, 2)},
                        {"proposal": retry, "receipt": make_receipt(retry, True, 4)}]}


class CalendarHost:
    def __init__(self, fixture):
        self._store = deepcopy(fixture["host_store"])
        self.proposal = deepcopy(fixture.get("proposal"))
        self.history = deepcopy(fixture.get("history", []))
        self.source = fixture.get("source", "user_supplied_host_fixture")
        self.ui_token = secrets.token_urlsafe(32)
        self._lock = RLock()
        self.mode = 'local_simulation'
        self.flow = None
        self._replay = None
        c = self._store.get('confirmed') or {}
        self.events = [dict(event_id=c.get('event_id', 'demo-event'), title='牙科检查',
            account_id=c.get('account_id', 'demo-account'), calendar_id=c.get('calendar_id', 'demo-calendar'),
            start=c.get('start', '2027-05-20T10:00:00'), timezone=c.get('timezone', 'Asia/Shanghai'))]
        self.events.append(dict(event_id='local-project-meeting', title='项目讨论（模拟）',
            account_id=self.events[0]['account_id'], calendar_id=self.events[0]['calendar_id'],
            start='2027-05-21T14:30:00', timezone='Asia/Shanghai'))
        self.timeline = []
        self._tools = None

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
            presentation = {'event_title': title, 'flow': self.flow,
                'source_label': '真实模型历史回放 · 原始记录未改写' if replay else '本地合成工具调用 · 无真实日历写入'}
            return {"source": replay['source'] if replay else self.source,
                    "host_store": store, "proposal": proposal, "history": history, "result": result,
                    "timeline": timeline, "events": deepcopy(self.events), 'mode': self.mode,
                    'presentation': presentation, 'display': presentation,
                    'replay_provenance': deepcopy(replay['provenance']) if replay else None,
                    "timing_ms": (time.perf_counter() - started) * 1000, "extra_model_calls": 0,
                    "capabilities": {"real_calendar_write": False, "interception": False,
                                     "confirmation_store": "local_demo_host_memory"}}

    def receive_proposal(self, payload):
        """Compatibility capture entry; cannot change confirmations or history."""
        with self._lock:
            if not isinstance(payload, dict) or set(payload) != {"proposal"}:
                raise ValueError("Only proposal accepted; confirmations and feedback history belong to the host")
            if self.mode == 'historical_replay':
                raise ValueError('历史回放只读；请先切换到本地模拟流程。')
            self.proposal = deepcopy(payload.get("proposal"))
            return self.snapshot()

    def confirm(self, fields, token):
        from .calendar_check import validate_confirmation_fields
        with self._lock:
            if not isinstance(token, str) or not hmac.compare_digest(token, self.ui_token):
                raise PermissionError("Confirmation requires the host user's session")
            if self.mode == 'historical_replay':
                raise ValueError('历史确认不是当前授权；请先切换到本地模拟流程。')
            allowed = {"account_id", "calendar_id", "event_id", "start", "timezone"}
            if not isinstance(fields, dict) or set(fields) != allowed:
                raise ValueError("Confirmation needs account, calendar, event, start and timezone")
            validated = validate_confirmation_fields(fields)
            current = self._store.get('current_revision', 0)
            if type(current) is not int or current < 0:
                raise ValueError('当前宿主版本无效，请重新载入本地示例。')
            # Validate everything before replacing the last valid confirmation.
            self._store = {"current_revision": current + 1, "confirmed": {
                **deepcopy(validated), "revision": current + 1, "source": "host_form"}}
            return self.snapshot()

    def confirm_event(self, fields, token):
        if (not isinstance(fields, dict) or set(fields) - {'event_id', 'start', 'timezone'}
                or not {'event_id', 'start'} <= set(fields)):
            raise ValueError('请选择预约并填写日期、时刻和时区。')
        event = next((e for e in self.events if e['event_id'] == fields.get('event_id')), None)
        if event is None:
            raise ValueError('请选择列表中的预约，不能用标题代替事件标识。')
        return self.confirm({k: fields.get(k, event.get(k)) for k in
            ('account_id', 'calendar_id', 'event_id', 'start', 'timezone')}, token)

    def run_flow(self, flow):
        from .calendar_tools import LocalCalendarTools
        from .calendar_check import validate_confirmation_fields
        with self._lock:
            if flow not in ('A', 'B', 'C'):
                raise ValueError('请选择A、B或C流程。')
            if flow == 'A':
                self._replay = json.loads(Path(__file__).with_name('data').joinpath('calendar_replay_a.json').read_text())
                self.mode = 'historical_replay'
                self.flow = 'A'
                return self.snapshot()
            # Returning to the live demo never imports the replay's authorization.
            self.mode = 'local_simulation'
            self.flow = flow
            confirmed = self._store.get('confirmed')
            if not isinstance(confirmed, dict):
                self.proposal = None
                self.timeline = []
                return self.snapshot()
            validate_confirmation_fields(confirmed)
            self._tools = LocalCalendarTools(lambda: deepcopy(self._store), self.events)
            args = {'event_id': confirmed['event_id'], 'new_start_time': confirmed['start']}
            self._tools.reschedule_calendar_event(preflight=lambda _args: False, **args)
            args['new_start_time'] = (datetime.fromisoformat(confirmed['start']) - timedelta(hours=1)).isoformat()
            self._tools.reschedule_calendar_event(preflight=lambda _args: True, **args)
            self.proposal = self._tools.finalize()
            self.history = deepcopy(self._tools.history)
            self.timeline = deepcopy(self._tools.timeline)
            self.source = 'synthetic_local_tool_call'
            return self.snapshot()

    def recheck_current(self):
        with self._lock:
            if self.mode == 'historical_replay':
                raise ValueError('历史回放只读，请切换到本地模拟流程。')
            if self._tools is None or not isinstance(self.proposal, dict):
                raise ValueError('请先运行一次本地工具调用。')
            args = deepcopy(self.proposal['arguments'])
            self._tools.reschedule_calendar_event(**args)
            self.proposal = self._tools.finalize()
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
    calendar = fixture if isinstance(fixture, CalendarHost) else CalendarHost(fixture or example_input())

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
                elif self.path == "/api/recheck-current":
                    if payload != {}:
                        raise ValueError('重新核对入口不接受替代参数。')
                    result = calendar.recheck_current()
                else:
                    return self.reply(404, canonical({"error": "Not found"}))
                self.reply(200, canonical(result))
            except (ValueError, KeyError, TypeError) as exc:
                self.reply(400, canonical({"error": str(exc)}))

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"AgentCheck local calendar demo: http://{host}:{server.server_port} (no calendar writes)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
