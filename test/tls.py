"""HTTPS: certificates, proxies, trailers, and the endpoints that services tell. Needs `openssl`, or nix to get it.

    gen/py test/tls.py
"""
import http.server, json, os, re, select, shutil, socket, ssl, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
if not os.environ.get('INSIDE'):  # A network of its own: nothing here can reach anyone.
    os.execvp('unshare', ['unshare', '-rn', 'sh', '-c', 'ip link set lo up; INSIDE=1 exec "$@"', 'sh', sys.executable, *sys.argv])
from diff import OURS
import awscli
REFERENCE = os.path.join(os.path.dirname(awscli.__file__), *['..'] * 4, 'bin', 'aws')

D = tempfile.mkdtemp(dir='/var/tmp'); HOME = D + '/home'; os.mkdir(HOME)
SEEN = []


def make_certificates():
    tool = os.environ.get('OPENSSL') or shutil.which('openssl')
    def run(*a): subprocess.run([tool, *a], cwd=D, check=True, capture_output=True)
    run('req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes', '-keyout', 'ca.key', '-out', 'ca.pem', '-days', '30', '-subj', '/CN=TestCA', '-addext', 'basicConstraints=critical,CA:TRUE')
    for name, hosts in (('good', ['s.localhost', '*.amazonaws.com', '*.us-east-1.amazonaws.com', '*.timestream.us-east-1.amazonaws.com']), ('other', ['other.example'])):
        run('req', '-newkey', 'rsa:2048', '-nodes', '-keyout', name + '.key', '-out', name + '.csr', '-subj', '/CN=' + name)
        open(f'{D}/{name}.ext', 'w').write('subjectAltName=' + ','.join('DNS:' + h for h in hosts) + '\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n')
        run('x509', '-req', '-in', name + '.csr', '-CA', 'ca.pem', '-CAkey', 'ca.key', '-CAcreateserial', '-days', '30', '-extfile', name + '.ext', '-out', name + '.pem')


class Server(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    failing = False
    def any(self):
        if 'chunked' in self.headers.get('Transfer-Encoding', ''):
            body = b''
            while n := int(self.rfile.readline().split(b';')[0], 16): body += self.rfile.read(n); self.rfile.readline()
            while (line := self.rfile.readline()) != b'\r\n': body += line
        else: body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if self.headers.get('X-Amz-Trailer'): body = b'+trailer'  # Both cut a body into chunks as they like.
        target = self.headers.get('X-Amz-Target', '')
        scope = re.sub(r'/\d{8}/', '/DAY/', (re.search(r'Credential=[^,]*', self.headers.get('Authorization', '')) or [''])[0])
        SEEN.append((self.command, self.headers['Host'].split(':')[0], self.path, target, body, scope, self.headers.get('X-Amz-Content-SHA256'), self.headers.get('X-Amz-Trailer')))
        status = 400 if Server.failing and 'DescribeEndpoints' in target else 200
        out = b'{"Endpoints":[{"Address":"cell1.timestream.us-east-1.amazonaws.com","CachePeriodInMinutes":9}]}' if 'DescribeEndpoints' in target and status == 200 else b'{"TableNames": ["t"], "Databases": []}' if self.command == 'POST' else b'x' * 300000 if self.command in ('GET', 'HEAD') else b''
        self.send_response(status); self.send_header('Content-Length', str(len(out))); self.send_header('ETag', '"e"'); self.send_header('Last-Modified', 'Wed, 01 Jan 2020 00:00:00 GMT'); self.end_headers()
        if self.command != 'HEAD': self.wfile.write(out)
    do_GET = do_POST = do_PUT = do_HEAD = any
    def log_message(self, *a): pass


class Proxy(http.server.BaseHTTPRequestHandler):
    """Takes every host to the server here."""
    def do_CONNECT(self):
        SEEN.append(('CONNECT', re.sub(r':(?!443$)\d+$', '', self.path), self.headers.get('Proxy-Authorization')))
        up = socket.create_connection(('127.0.0.1', PORTS['pages' if self.path.endswith(f':{PORTS["pages"]}') else 'good'])); self.send_response(200); self.end_headers()
        while True:
            ready = select.select([self.connection, up], [], [], 5)[0]
            if not ready: return
            for x in ready:
                data = x.recv(65536)
                if not data: return
                (up if x is self.connection else self.connection).sendall(data)
    def log_message(self, *a): pass


class Pages(http.server.BaseHTTPRequestHandler):
    """Six pages of tables. What is compared is also which connection each was asked for on."""
    protocol_version = 'HTTP/1.1'
    count = 0
    def setup(self):
        super().setup(); Pages.count += 1; self.number = Pages.count
    def do_POST(self):
        how = Ending.how
        ask = json.loads(self.rfile.read(int(self.headers['Content-Length']))); page = int(ask.get('ExclusiveStartTableName', 'page0')[4:])
        # Who drops a connection without a word races the next request: only the answers are compared.
        SEEN.append((page, 0 if 'drop' in how else self.number))
        out = json.dumps({'TableNames': [f't{page}' + 'x' * (90000 if 'big' in how else 0)], **({'LastEvaluatedTableName': f'page{page + 1}'} if page < 5 else {})}).encode()
        if 'old' in how: self.protocol_version = 'HTTP/1.0'
        self.send_response(200)
        if 'chunked' in how:
            self.send_header('Transfer-Encoding', 'chunked'); self.end_headers()
            for i in range(0, len(out), 7000): self.wfile.write(b'%x\r\n%s\r\n' % (len(out[i:i + 7000]), out[i:i + 7000]))
            self.wfile.write(b'0\r\n\r\n')
        elif 'endless' in how: self.end_headers(); self.wfile.write(out); self.close_connection = True
        else:
            self.send_header('Content-Length', str(len(out)))
            if 'close' in how: self.send_header('Connection', 'close')
            self.end_headers(); self.wfile.write(out)
        if 'drop' in how: self.close_connection = True
    def log_message(self, *a): pass


def serve(handler, certificate=None):
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler); s.handle_error = lambda *a: None
    if certificate:
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(f'{D}/{certificate}.pem', f'{D}/{certificate}.key')
        s.socket = c.wrap_socket(s.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_port


def main():
    make_certificates()
    PORTS.update(good=serve(Server, 'good'), other=serve(Server, 'other'), proxy=serve(Proxy), ending=Ending().port, pages=serve(Pages, 'good'), plain=serve(Pages))
    open(HOME + '/up', 'wb').write(b'q' * 3000000)
    os.makedirs(HOME + '/.aws', exist_ok=True); open(HOME + '/.aws/config', 'w').write('[default]\ns3 =\n  preferred_transfer_client = classic\n')
    ca, at = {'AWS_CA_BUNDLE': D + '/ca.pem'}, lambda n: ['--endpoint-url', f'https://s.localhost:{PORTS[n]}']
    via = {**ca, 'HTTPS_PROXY': f'http://127.0.0.1:{PORTS["proxy"]}'}
    tables, bases = ['dynamodb', 'list-tables'], ['timestream-write', 'list-databases']
    cases = [(tables + at('good'), ca, 0), (tables + at('good') + ['--ca-bundle', D + '/ca.pem'], {}, 0), (tables + at('good'), {}, 0), (tables + at('other'), ca, 0), (tables + at('good'), {'AWS_CA_BUNDLE': '/none'}, 0),
             (['s3', 'cp', 'up', 's3://b/k', '--no-progress'] + at('good'), ca, 0), (['s3', 'cp', 's3://b/k', 'down', '--no-progress'] + at('good'), ca, 0), (['s3api', 'put-object', '--bucket', 'b', '--key', 'k', '--body', 'up'] + at('good'), ca, 0),
             (tables + at('good'), {**via, 'HTTPS_PROXY': f'http://me:p%40w@127.0.0.1:{PORTS["proxy"]}'}, 0), (tables + at('good'), {**via, 'NO_PROXY': 'localhost'}, 0), (tables, via, 0), (['s3', 'ls', 's3://b'], via, 0),
             (bases, via, 0), (bases, via, 1), (['timestream-write', 'describe-endpoints'], via, 0), (bases + at('good'), ca, 0)]
    for how in ('true', 'false', 'auto', 'TRUE', 'odd'): cases += [(bases, {**via, 'AWS_ENDPOINT_DISCOVERY_ENABLED': how}, 0), (tables, {**via, 'AWS_ENDPOINT_DISCOVERY_ENABLED': how}, 0)]
    cases += [(['ecs', 'list-services', '--query', 'length(serviceArns)'] + at('ending'), ca, f'{what} {how}') for what in ('ok', 'ok big', 'bad') for how in ('together', 'split', 'apart', 'silent')]
    cases += [(tables + (at('pages') if safe else ['--endpoint-url', f'http://127.0.0.1:{PORTS["plain"]}']), {**ca, 'AWS_MAX_ATTEMPTS': '5'}, how) for safe in (1, 0) for how in ('keep', 'keep big', 'chunked', 'chunked big', 'close', 'drop', 'old', 'endless')]
    cases += [(tables + at('pages'), {**via, 'AWS_MAX_ATTEMPTS': '5'}, 'keep')]
    bad = 0
    for words, env, Server.failing in cases:
        Ending.how = str(Server.failing)
        sides = []
        for binary in (REFERENCE, OURS):
            SEEN.clear(); Pages.count = 0
            p = subprocess.run([binary, *words, '--region', 'us-east-1'], cwd=HOME, capture_output=True, text=True, timeout=60,
                               env={'PATH': os.environ['PATH'], 'BAWS_FALLBACK': 'off', 'HOME': HOME, 'AWS_ACCESS_KEY_ID': 'AKIAEXAMPLE', 'AWS_SECRET_ACCESS_KEY': 'x', 'AWS_MAX_ATTEMPTS': '1', **env})
            sides.append((p.returncode, p.stdout, re.sub(r"doesn't match .*", "doesn't match", p.stderr).replace('_ssl.c:1085', '_ssl.c:1087'), list(SEEN)))
        if sides[0] != sides[1]: bad += 1; print('#', *words, Server.failing or '', {k: v for k, v in env.items() if k not in via}, '\n  reference:', repr(sides[0])[:900], '\n  ours:     ', repr(sides[1])[:900])
    shutil.rmtree(D)
    print(f'{len(cases)} commands, {len(cases) - bad} the same, {bad} different')
    sys.exit(bool(bad))


class Ending:
    """Ends each answer the way `how` says: all at once with the goodbye, bit by bit, or without one."""
    how = ''
    def __init__(self):
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); self.context.load_cert_chain(f'{D}/good.pem', f'{D}/good.key')
        self.listener = socket.create_server(('127.0.0.1', 0)); self.port = self.listener.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()
    def loop(self):
        while True: threading.Thread(target=self.answer, args=(self.listener.accept()[0],), daemon=True).start()
    def answer(self, c):
        came, going = ssl.MemoryBIO(), ssl.MemoryBIO(); s = self.context.wrap_bio(came, going, server_side=True)
        def pump(step):
            while True:
                try: return step()
                except ssl.SSLWantReadError:
                    if going.pending: c.sendall(going.read())
                    if not (data := c.recv(65536)): return b''
                    came.write(data)
        def flush(): c.sendall(going.read())
        def goodbye():
            try: s.unwrap()
            except ssl.SSLError: pass
        pump(s.do_handshake); flush()
        ask = b''
        while b'\r\n\r\n' not in ask: ask += pump(lambda: s.read(65536))
        # All of it: what is left unread when the connection closes takes the answer away with it.
        while len(ask) < ask.index(b'\r\n\r\n') + 4 + int(re.search(rb'(?i)content-length: (\d+)', ask)[1]): ask += pump(lambda: s.read(65536))
        how, bad = Ending.how, 'bad' in Ending.how
        body = b'{"__type": "ClusterNotFoundException", "message": "No."}' if bad else b'{"serviceArns": ["' + b'x' * (300000 if 'big' in how else 5) + b'"]}'
        head = b'HTTP/1.1 %d X\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % (400 if bad else 200, len(body))
        if 'together' in how: s.write(head + body); goodbye(); flush()
        if 'split' in how: s.write(head); flush(); time.sleep(.05); s.write(body); goodbye(); flush()
        if 'apart' in how: s.write(head + body); flush(); time.sleep(.2); goodbye(); flush()
        if 'silent' in how: s.write(head + body); flush()
        c.close()


PORTS = {}
if __name__ == '__main__': main()
