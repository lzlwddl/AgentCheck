"""Run after installing AgentCheck: python app.py --port 8770. No demo imports."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock

from host import AppointmentAssistant, CASE_NAMES, StaleDecisionError, RecaptureUnavailableError, run_case


def render_page(host):
    data=json.dumps({'snapshot':host.snapshot(),'token':host.user_token,'cases':CASE_NAMES},ensure_ascii=False)
    data=data.replace('<',r'\u003c').replace('&',r'\u0026')
    return Path(__file__).with_name('view.html').read_text().replace('__DATA__',data)


def capture_call(host, body):
    """HTTP execution adapter: preserve all supplied business kwargs."""
    if not isinstance(body,dict) or not {'booking_key','starts_at'} <= set(body):
        raise ValueError('实际调用需要booking_key和starts_at')
    with host._lock:
        host.begin_execution()
        host.capture_move(**body)
        return host.submit_latest()


def serve(port):
    state = {'host':run_case('wrong_pass')}
    state_lock = RLock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_args):pass
        def reply(self,status,data,kind='application/json; charset=utf-8'):
            raw = data.encode() if isinstance(data,str) else json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status);self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers();self.wfile.write(raw)
        def do_GET(self):
            if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':return self.reply(403,{'error':'unexpected host'})
            if self.path!='/':return self.reply(404,{'error':'not found'})
            with state_lock:
                self.reply(200,render_page(state['host']),'text/html; charset=utf-8')
        def do_POST(self):
            with state_lock:
                self.handle_post()
        def handle_post(self):
            expected=f'http://127.0.0.1:{self.server.server_port}'
            if (self.headers.get('Host')!=expected.removeprefix('http://')
                    or self.headers.get('Origin',expected)!=expected
                    or self.headers.get('X-Host-Session')!=state['host'].user_token):return self.reply(403,{'error':'需要宿主用户会话'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=65536:raise ValueError('请求过大或为空')
                body=json.loads(self.rfile.read(size));host=state['host']
                if self.path=='/api/confirm':host.confirm(body,host.user_token)
                elif self.path=='/api/call':
                    capture_call(host,body)
                elif self.path=='/api/recheck':
                    if not isinstance(body,dict) or set(body)!={'decision_version'}:
                        raise StaleDecisionError('请刷新页面后重新核对')
                    host.recheck(body['decision_version'])
                elif self.path=='/api/case':
                    new=run_case(body['case']);new.user_token=host.user_token;state['host']=new
                else:return self.reply(404,{'error':'not found'})
                self.reply(200,state['host'].snapshot())
            except StaleDecisionError as exc:
                self.reply(409,{'error':str(exc),'snapshot':state['host'].snapshot()})
            except RecaptureUnavailableError as exc:
                self.reply(400,{'error':str(exc),'snapshot':state['host'].snapshot()})
            except (ValueError,KeyError,TypeError) as exc:self.reply(400,{'error':str(exc)})
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    print(f'Independent appointment app: http://127.0.0.1:{server.server_port}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description='第二个独立预约宿主；仅本地合成与只读建议')
    p.add_argument('--port',type=int,default=8770)
    serve(p.parse_args().port)
