"""Non-discoverable same-origin HTTP on loopback or the exact Pi AP address."""
import hmac
import ipaddress
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import os
import re
from socketserver import ThreadingMixIn
import stat
import threading

AP_IP = '10.42.71.1'
AP_NET = ipaddress.IPv4Network('10.42.71.0/24')
TOKEN = re.compile(r'[A-Za-z0-9_-]{32,80}')
STATIC = {
    '/': ('index.html','text/html; charset=utf-8'),
    '/app.js': ('app.js','text/javascript; charset=utf-8'),
    '/style.css': ('style.css','text/css; charset=utf-8'),
}


def load_token(path):
    # Keys belong to the operator, never to Git or the command line.
    fd = os.open(Path(path).expanduser(), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as src:
        s=os.fstat(src.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or (s.st_mode & 0o077):
            raise ValueError('token file must be owned by this user, regular and mode 0600')
        t=src.read(100).decode('ascii').strip()
    if not TOKEN.fullmatch(t):
        raise ValueError('token needs 32–80 URL-safe characters; create with the documented generator')
    return t


class BoundedHTTP(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    request_queue_size = 8
    allow_reuse_address = True
    def __init__(self, host, port, token, guard, static=None):
        if host not in ('127.0.0.1', AP_IP) or not 0 <= port <= 65535:
            raise ValueError('panel binds only loopback or exact Sirius AP address')
        self.ip=host
        self.token=token.encode('ascii')
        self.guard=guard
        self.slots=threading.BoundedSemaphore(8)
        self.assets={}
        base=Path(static) if static else Path(__file__).parent/'static'
        for route,(name,typ) in STATIC.items():
            self.assets[route]=(typ,(base/name).read_bytes())
        super().__init__((host, port), Handler)

    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(1.0)
        return conn,addr

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self,request,address):
        try:
            super().process_request_thread(request,address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.0'
    server_version='Sirius-Panel'
    sys_version=''
    def log_message(self,*args):
        pass  # Never log tokens, pressed controls, or phone IP.

    def emit(self,status,typ,body):
        self.send_response(status)
        self.send_header('Content-Type',typ)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def j(self,status,data):
        self.emit(status,'application/json',json.dumps(data,allow_nan=False,separators=(',',':')).encode())

    def base_ok(self):
        s=self.server
        addr=ipaddress.IPv4Address(self.client_address[0])
        here=f'{s.ip}:{s.server_port}'
        host=self.headers.get_all('Host') or []
        return ((addr==ipaddress.IPv4Address('127.0.0.1') if s.ip=='127.0.0.1' else addr in AP_NET)
                and host==[here])

    def do_GET(self):
        if not self.base_ok():
            return self.j(403,dict(error='not local'))
        if self.path=='/api/status':
            return self.j(200,self.server.guard.status())
        if self.path not in self.server.assets:
            return self.j(404,dict(error='not found'))
        t,b=self.server.assets[self.path]
        self.emit(200,t,b)

    def do_POST(self):
        s=self.server
        if not self.base_ok() or self.headers.get_all('Origin') != [f'http://{s.ip}:{s.server_port}']:
            return self.j(403,dict(error='wrong origin'))
        if self.path!='/api/control':
            return self.j(404,dict(error='not found'))
        auth=self.headers.get_all('Authorization') or []
        if len(auth)!=1 or not hmac.compare_digest(auth[0].encode('utf-8'),b'Bearer '+s.token):
            return self.j(401,dict(error='bad operator token'))
        lengths=self.headers.get_all('Content-Length') or []
        if (self.headers.get('Transfer-Encoding') is not None or len(lengths)!=1
                or not re.fullmatch(r'[0-9]{1,3}',lengths[0])
                or not 1<=int(lengths[0])<=768
                or self.headers.get('Content-Type')!='application/json'):
            return self.j(400,dict(error='bad control request'))
        try:
            b=self.rfile.read(int(lengths[0]))
            if len(b)!=int(lengths[0]):
                return self.j(400,dict(error='short request'))
            allowed=s.guard.handle(json.loads(b))
        except (ValueError,TypeError,TimeoutError,RecursionError):
            return self.j(400,dict(error='bad control packet'))
        return self.j(200 if allowed else 409,s.guard.status())
