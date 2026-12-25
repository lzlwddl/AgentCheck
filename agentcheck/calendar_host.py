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

    def snapshot(self):
        from .calendar_check import check_calendar
        started = time.perf_counter()
        result = check_calendar(deepcopy(self._store), deepcopy(self.proposal), deepcopy(self.history))
        return {"source": self.source, "host_store": deepcopy(self._store), "proposal": deepcopy(self.proposal),
                "history": deepcopy(self.history), "result": result,
                "timing_ms": (time.perf_counter() - started) * 1000, "extra_model_calls": 0,
                "capabilities": {"real_calendar_write": False, "interception": False,
                                 "confirmation_store": "local_demo_host_memory"}}

    def receive_proposal(self, payload):
        """Executor entry: cannot submit or replace any confirmation fields."""
        if not isinstance(payload, dict) or set(payload) != {"proposal"}:
            raise ValueError("Only proposal accepted; confirmations and feedback history belong to the host")
        self.proposal = deepcopy(payload.get("proposal"))
        return self.snapshot()

    def confirm(self, fields, token):
        if not isinstance(token, str) or not hmac.compare_digest(token, self.ui_token):
            raise PermissionError("Confirmation requires the host user's session")
        allowed = {"account_id", "calendar_id", "event_id", "start", "timezone"}
        if not isinstance(fields, dict) or set(fields) != allowed:
            raise ValueError("Confirmation needs account, calendar, event, start and timezone")
        if not all(isinstance(v, str) and v.strip() for v in fields.values()):
            raise ValueError("Confirmation fields must be nonempty strings")
        revision = self._store["current_revision"] + 1
        self._store = {"current_revision": revision, "confirmed": {
            **deepcopy(fields), "revision": revision, "source": "host_form"}}
        return self.snapshot()


def render_page(snapshot, token=""):
    """One read model for CLI and page. Untrusted content never becomes markup."""
    data = canonical({"snapshot": snapshot, "token": token}).replace("<", "\\u003c").replace("&", "\\u0026")
    template = Path(__file__).with_name("calendar_view.html").read_text(encoding="utf8")
    return template.replace("__AGENTCHECK_DATA__", data)


def serve_calendar(fixture=None, host="127.0.0.1", port=8766):
    if host != "127.0.0.1":
        raise ValueError("The demonstration host only listens on 127.0.0.1")
    calendar = CalendarHost(fixture or example_input())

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
