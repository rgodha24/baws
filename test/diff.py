"""Runs commands made from the models through the reference CLI and through ours, against a stub
of the service, and compares what each sent, printed and returned.

    gen/py test/diff.py [--rounds N] [--seed N] [--jobs N] [--show N] [--only REGEX] [SERVICE...]
"""
import argparse, base64, collections, contextlib, datetime, hashlib, hmac, http.server, io, json, multiprocessing, os, random, re
import gc, select, shutil, signal, socket, subprocess, sys, tempfile, threading, time, traceback, urllib.parse, warnings
warnings.filterwarnings('ignore', category=DeprecationWarning)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'gen'))

# A world of its own: no network but the loopback, and a home that is memory. Nothing a test does
# with a made-up key can reach a real service.
MAC = sys.platform == 'darwin'
HOME = '/var/tmp/baws-test-home' + (f'-{os.getpid()}' if MAC else '')
# A name whose subdomains all lead to this machine: a Mac doesn't know those of `localhost`.
HOST = 's.localtest.me' if MAC else 's.localhost'
ONLY_HERE = '(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:*"))(allow network-outbound (literal "/private/var/run/mDNSResponder"))(deny process-exec (literal "/usr/bin/open") (literal "/usr/bin/osascript"))'

def sandbox():
    import atexit, ctypes, fcntl, struct
    if MAC:
        if not os.environ.get('INSIDE'): os.execvpe('sandbox-exec', ['sandbox-exec', '-p', ONLY_HERE, sys.executable, *sys.argv], {**os.environ, 'INSIDE': '1', 'OBJC_DISABLE_INITIALIZE_FORK_SAFETY': 'YES'})
        os.makedirs(HOME)
        atexit.register(lambda own=os.getpid(): os.getpid() == own and shutil.rmtree(HOME, ignore_errors=True))
        return
    os.makedirs(HOME, exist_ok=True)
    uid, gid = os.getuid(), os.getgid()
    os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET | os.CLONE_NEWNS)
    open('/proc/self/setgroups', 'w').write('deny')
    open('/proc/self/uid_map', 'w').write(f'{uid} {uid} 1'); open('/proc/self/gid_map', 'w').write(f'{gid} {gid} 1')
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        fcntl.ioctl(s, 0x8914, struct.pack('16sh14x', b'lo', 0x1 | 0x40))  # SIOCSIFFLAGS, IFF_UP | IFF_RUNNING
    # Programs without a libc of the system ask a name server, and there is one that knows this machine only.
    names = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); names.bind(('127.0.0.1', 53))
    threading.Thread(target=name_server, args=(names,), daemon=True).start()
    with tempfile.NamedTemporaryFile('w', dir='/var/tmp') as f:
        f.write('nameserver 127.0.0.1\n'); f.flush(); os.chmod(f.name, 0o644)
        libc = ctypes.CDLL(None, use_errno=True)
        libc.mount(b'none', b'/', None, 0x4000 | 0x40000, None)  # MS_REC | MS_PRIVATE
        if libc.mount(f.name.encode(), os.path.realpath('/etc/resolv.conf').encode(), None, 4096, None) != 0: raise OSError(ctypes.get_errno(), 'mount')  # MS_BIND

def name_server(s):
    while True:
        ask, who = s.recvfrom(512)
        at, labels = 12, []
        while ask[at]: labels.append(ask[at + 1:at + 1 + ask[at]]); at += 1 + ask[at]
        here, question = labels[-1:] == [b'localhost'], ask[12:at + 5]
        answer = b'\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4\x7f\0\0\1' if here and question[-4:-2] == b'\0\1' else b''
        s.sendto(ask[:2] + (b'\x81\x80' if here else b'\x81\x83') + b'\0\1' + bytes([0, bool(answer)]) + b'\0\0\0\0' + question + answer, who)

multiprocessing.set_start_method('fork')  # Children have the modules, the names and the home of this one.
sandbox()
try: assert socket.gethostbyname('bucket.' + HOST) == '127.0.0.1'
except (OSError, AssertionError): sys.exit(f'names below {HOST} lead nowhere here, so no program would reach the stub')

def own_home():
    """A home for this process alone. A Mac has none of those, so there one process does it all."""
    if MAC: return
    import ctypes
    os.unshare(os.CLONE_NEWNS)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.mount(b'tmpfs', HOME.encode(), b'tmpfs', 0, b'size=512m') != 0: raise OSError(ctypes.get_errno(), 'mount')

os.environ['HOME'] = HOME
import ref; ref.setup()
import awscli.clidriver
DATA = os.environ['AWS_DATA_PATH']
from awscli.clidriver import create_clidriver, ServiceOperation
from awscli.arguments import CLIArgument, ListArgument, BooleanArgument
import botocore.loaders, botocore.serialize, botocore.model
from botocore.args import PRIORITY_ORDERED_SUPPORTED_PROTOCOLS

OURS = os.environ.get('OURS') or os.path.join(HERE, '..', 'out', 'baws')
ENV = {'PATH': '/usr/bin:/bin', 'BAWS_FALLBACK': 'off', 'AWS_ACCESS_KEY_ID': 'AKIAEXAMPLE', 'AWS_SECRET_ACCESS_KEY': 'secret/key+1', 'AWS_EC2_METADATA_DISABLED': 'true',
       'TZ': 'UTC', 'TZDIR': os.environ.get('TZDIR', '/usr/share/zoneinfo'), 'LANG': 'C.UTF-8', 'COLUMNS': '120', 'AWS_MAX_ATTEMPTS': '2'}

# One loader's work is every session's.
_kept = {}
_load = botocore.loaders.Loader.load_service_model
def _cached(self, service_name, type_name, api_version=None):
    key = service_name, type_name, api_version
    if key not in _kept: _kept[key] = _load(self, service_name, type_name, api_version)
    return _kept[key]
botocore.loaders.Loader.load_service_model = _cached
_data = botocore.loaders.Loader.load_data
def _cached_data(self, name):
    if name not in _kept: _kept[name] = _data(self, name)
    return _kept[name]
botocore.loaders.Loader.load_data = _cached_data

TEXTS = ['a', 'hello world', 'x' * 40, 'é', '日本', 'q"uote', "it's", 'tab\there', '<b>&amp;', '100%', 'a=b,c', 'line\nbreak', 'true', '123', 'null', ' pad ', 'a/b+c', '~x', '']


class Maker:
    """Values of shapes, for requests (`ask`) or for answers."""
    def __init__(self, rng, ask): self.rng, self.ask = rng, ask

    def text(self, shape):
        if shape.enum and (self.ask or self.rng.random() < .8): return self.rng.choice(shape.enum)
        s = self.rng.choice(TEXTS if self.rng.random() < .5 else ['v%d' % self.rng.randrange(1000)])
        if shape.metadata.get('hostLabel') or shape.serialization.get('location') in ('uri', 'header', 'headers'): s = 'v%d' % self.rng.randrange(1000)
        least = shape.metadata.get('min') or 0
        if self.ask and len(s) < least: s += 'p' * (int(least) - len(s))
        if self.ask and not s.strip(): s = 'v'
        return s

    def value(self, shape, depth=0, stack=()):
        kind, r = shape.type_name, self.rng
        if shape.serialization.get('jsonvalue') : return {'k': 'v'}
        if shape.is_document_type if hasattr(shape, 'is_document_type') else False: return {'doc': [1, 2.5, 'x', None, True]}
        if kind == 'string': return self.text(shape)
        if kind in ('integer', 'long'):
            least = int(shape.metadata.get('min') or 0)
            return max(least, r.choice([0, 1, 7, 42, 65536]))
        if kind in ('float', 'double'): return max(float(shape.metadata.get('min') or 0), r.choice([0.0, 1.5, 100.0, 0.1, 1e-7, 1e22, 12345.678]))
        if kind == 'boolean': return r.random() < .5
        if kind == 'timestamp': return r.choice([datetime.datetime(2024, 2, 29, 12, 34, 56, tzinfo=datetime.timezone.utc), datetime.datetime(1999, 12, 31, tzinfo=datetime.timezone.utc)])
        if kind == 'blob': return r.choice([b'bytes', b'\x00\xff\x10', b'z' * 50])
        if kind == 'list':
            if stack.count(shape.name) > 1: return []
            n = max(int(shape.metadata.get('min') or 0) if self.ask else 0, r.choice([1, 1, 2] if depth < 3 else [1]))
            return [self.value(shape.member, depth + 1, stack + (shape.name,)) for _ in range(min(n, 4) if not self.ask else n)]
        if kind == 'map':
            if stack.count(shape.name) > 1: return {}
            return {self.text(shape.key) or 'k': self.value(shape.value, depth + 1, stack + (shape.name,)) for _ in range(r.choice([1, 2]))}
        out = {}
        if stack.count(shape.name) > 0 and depth > 4: return out
        required = shape.required_members
        names = list(shape.members)
        if getattr(shape, 'is_tagged_union', False): names = [r.choice(names)] if names else []
        for name in names:
            m = shape.members[name]
            likely = .75 if depth < 2 else .5 if depth < 4 else .2
            if name in required or getattr(shape, 'is_tagged_union', False) or r.random() < likely: out[name] = self.value(m, depth + 1, stack + (shape.name,))
        return out


def protocol_of(model):
    md = model.metadata
    return next(q for q in PRIORITY_ORDERED_SUPPORTED_PROTOCOLS if q in model.protocols) if md.get('protocols') else model.protocol


def answer_of(model, op, value):
    """An HTTP answer that holds `value`, written by botocore's own request serializers."""
    protocol, shape = protocol_of(model), op.output_shape
    if shape is None:
        return 200, {}, (f'<{op.name}Response></{op.name}Response>'.encode() if protocol in ('query', 'ec2') else b'{}' if 'json' in protocol else b'')
    fake = botocore.model.OperationModel({'name': op.name, 'http': {'method': 'POST', 'requestUri': '/'}, 'input': {'shape': shape.name}}, model, op.name)
    kind = {'query': 'rest-xml', 'ec2': 'rest-xml'}.get(protocol, protocol)
    if kind == 'json' and 'targetPrefix' not in model.metadata: kind = 'rest-json'
    s = botocore.serialize.SERIALIZERS[kind]()
    if protocol in ('query', 'ec2'):
        import xml.etree.ElementTree as ET
        root = ET.Element(op.name + 'Response')
        wrapper = shape.serialization.get('resultWrapper')
        inner = ET.SubElement(root, wrapper) if wrapper else root
        for name, v in value.items():
            m = shape.members[name]
            s._serialize(m, v, inner, m.serialization.get('name', name))
        ET.SubElement(ET.SubElement(root, 'ResponseMetadata'), 'RequestId').text = 'req-1'
        return 200, {'Content-Type': 'text/xml'}, ET.tostring(root, 'utf-8')
    made = s.serialize_to_request(value, fake)
    body = made['body']
    if hasattr(body, 'read'): body = body.read()
    if isinstance(body, str): body = body.encode()
    headers = {k: v for k, v in made['headers'].items() if k.lower() not in ('x-amz-target', 'content-length')}
    status = 200
    for name, m in shape.members.items():
        if m.serialization.get('location') == 'statusCode': status = 200
    if kind == 'smithy-rpc-v2-cbor': headers['smithy-protocol'] = 'rpc-v2-cbor'
    return status, headers, body or b''


def error_of(model, rng):
    protocol = protocol_of(model)
    code = rng.choice(['ValidationException', 'AccessDenied', 'ResourceNotFoundException', 'Weird:Code', 'ThrottlingException'])
    status, text = rng.choice([400, 403, 404, 500, 503]), rng.choice(['It went <wrong>', 'no', '', 'naïve'])
    if protocol in ('query', 'rest-xml'):
        import xml.sax.saxutils as x
        inner = f'<Error><Type>Sender</Type><Code>{code}</Code><Message>{x.escape(text)}</Message></Error>'
        return status, {'Content-Type': 'text/xml'}, (inner if protocol == 'rest-xml' and rng.random() < .5 else f'<ErrorResponse>{inner}<RequestId>r</RequestId></ErrorResponse>').encode()
    if protocol == 'ec2': return status, {}, f'<Response><Errors><Error><Code>{code}</Code><Message>no</Message></Error></Errors><RequestID>r</RequestID></Response>'.encode()
    if protocol == 'smithy-rpc-v2-cbor':
        s = botocore.serialize.SERIALIZERS['smithy-rpc-v2-cbor']()
        out = bytearray()
        s._serialize_data_item(out, {'__type': 'x#' + code, 'message': text}, None, None) if False else out.extend(cbor({'__type': 'x#' + code, 'message': text}))
        return status, {'smithy-protocol': 'rpc-v2-cbor', 'Content-Type': 'application/cbor'}, bytes(out)
    key = rng.choice(['message', 'Message'])
    headers = {'Content-Type': 'application/json'}
    body = {key: text}
    if protocol == 'rest-json' and rng.random() < .5: headers['x-amzn-ErrorType'] = code + ':http://x/'
    else: body['__type'] = rng.choice(['', 'com.amazon#']) + code
    if rng.random() < .1: return status, {}, b'<html>down</html>'
    return status, headers, json.dumps(body).encode()


def cbor(d):
    def text(s): b = s.encode(); return (bytes([0x60 + len(b)]) if len(b) < 24 else bytes([0x78, len(b)])) + b
    return bytes([0xa0 + len(d)]) + b''.join(text(k) + text(v) for k, v in d.items())


class Stub:
    """Answers every request with what the case has next, and keeps what came."""
    def __init__(self):
        stub = self
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            def handle_expect_100(self): return super().handle_expect_100()
            def any(self):
                if 'chunked' in self.headers.get('Transfer-Encoding', ''):
                    body = b''
                    while True:
                        n = int(self.rfile.readline().split(b';')[0], 16)
                        body += self.rfile.read(n); self.rfile.readline()
                        if n == 0: break
                else: body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                stub.seen.append((self.command, self.path, list(self.headers.items()), body))
                if callable(stub.answers): status, headers, out = stub.answers(self.command, self.path, self.headers, body)
                elif len(stub.seen) > 60: status, headers, out = 400, {}, b''  # Some answers make both ask forever.
                else: status, headers, out = stub.answers[min(len(stub.seen), len(stub.answers)) - 1]
                self.send_response_only(status)
                for k, v in headers.items(): self.send_header(k, v if isinstance(v, str) else str(v))
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                if self.command != 'HEAD': self.wfile.write(out)
            do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_PATCH = do_OPTIONS = any
            def log_message(self, *a): pass
        self.seen, self.answers = [], [(200, {}, b'')]
        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            def handle_error(self, *a): pass
        self.server = Server(('127.0.0.1', 0), Handler)
        self.url = 'http://%s:%d' % (HOST, self.server.server_address[1])
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def take(self): out, self.seen = self.seen, []; return out


def words_of(rng, op_command, params):
    """`params` as arguments of the command."""
    out = []
    by_name = {getattr(a, '_serialized_name', None): a for a in op_command.arg_table.values() if type(a) in (CLIArgument, ListArgument, BooleanArgument) and not getattr(a, '_shadowed', 0)}
    for name, v in params.items():
        a = by_name.get(name)
        if a is None: continue
        shape = a.argument_model
        option = '--' + a.name
        if type(a) is BooleanArgument: out.append(option if v else '--no-' + a.name); continue
        if shape.type_name == 'list' and shape.member.type_name in ('string', 'integer', 'long') and v:
            out += [option] + [str(x) for x in v]
            if any(str(x).startswith('-') for x in v): return None
            continue
        if isinstance(v, (dict, list)): out += [option, json.dumps(v, default=plain)]
        else: out += [option, plain(v) if not isinstance(v, str) else v]
    return out


def plain(v):
    if isinstance(v, bytes): return base64.b64encode(v).decode()
    if isinstance(v, datetime.datetime): return v.strftime('%Y-%m-%dT%H:%M:%SZ')
    if isinstance(v, bool): return 'true' if v else 'false'
    return str(v)


UUID = re.compile(rb'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}')
SKIP = {'user-agent', 'x-amz-date', 'authorization', 'date'}


def low(headers): return {k.lower(): v for k, v in headers}


RANDOM = re.compile(rb'-1[78]\d{8}-\d+(?=<)|(?<=UploadPolicy=)[^&]+|(?<=UploadPolicySignature=)[^&]+')


def comparable(seen):
    out = []
    for method, path, headers, body in seen:
        auth = low(headers).get('authorization', '')
        parts = re.sub(r'/20\d{6}/', '/DAY/', re.sub(r'Signature=\S+', '', auth))
        path = re.sub(r'Signature=\w+|Date=\w+', '', UUID.sub(b'UUID', path.encode()).decode())
        b = RANDOM.sub(b'N', UUID.sub(b'UUID', body))
        # A form is a mapping, but both sides write it in the same order.
        hs = [(k, UUID.sub(b'UUID', v.encode()).decode()) for k, v in headers if k.lower() not in SKIP and not (k == 'Content-Length' and (RANDOM.search(body) or b'&Signature=' in body))]
        if UUID.search(body): hs = [(k, v) for k, v in hs if not (k.lower().startswith('x-amz-checksum') or k.lower() == 'x-amz-content-sha256')]
        b = re.sub(rb'Signature=\S+?(?=&|$)|Timestamp=[^&]+|X-Amz-Signature%3D\w+|X-Amz-Date%3D\w+|%2F20\d{6}%2F', b'', re.sub(rb'%252F20\d{6}%252F', b'', b))
        out.append((method, path, hs, b, parts))
    return out


SECRETS = {'AKIAEXAMPLE': 'secret/key+1', 'AKIAFILE': 'filesecret', 'AKIAOTHER': 'o', 'A': 'S'}


def signature_wrong(seen, s3):
    """Checks a v4 signature against the request as it came."""
    for method, path, headers, body in seen:
        h = low(headers)
        m = re.match(r'AWS4-HMAC-SHA256 Credential=(\S+?)/(\d{8})/([^/]*)/([^/]+)/aws4_request, SignedHeaders=(\S+), Signature=(\w+)', h.get('authorization', ''))
        if not m: continue
        key, day, region, service, names, given = m.groups()
        p, _, q = path.partition('?')
        if service not in ('s3', 's3-outposts', 's3-object-lambda', 's3express'):
            from botocore.utils import normalize_url_path
            p = urllib.parse.quote(normalize_url_path(p), safe='/~')
        pairs = sorted(tuple((x.partition('=')[0], x.partition('=')[2])) for x in q.split('&')) if q else []
        lines = ''.join('%s:%s\n' % (n, ' '.join(h.get(n, '').split())) for n in names.split(';'))
        payload = h.get('x-amz-content-sha256') or hashlib.sha256(body).hexdigest()
        canonical = '\n'.join([method, p, '&'.join('%s=%s' % x for x in pairs), lines, names, payload])
        text = '\n'.join(['AWS4-HMAC-SHA256', h['x-amz-date'], f'{day}/{region}/{service}/aws4_request', hashlib.sha256(canonical.encode('latin-1')).hexdigest()])
        k = ('AWS4' + SECRETS[key]).encode()
        for part in (day, region, service, 'aws4_request'): k = hmac.new(k, part.encode(), hashlib.sha256).digest()
        want = hmac.new(k, text.encode(), hashlib.sha256).hexdigest()
        if want != given: return f'signature {given} is not {want}\n{canonical}'
    return None


class Stuck(Exception): pass


def part(jobs):
    """Those of PART, such as `1/3`, so that several processes can share the work."""
    i, n = map(int, os.environ.get('PART', '0/1').split('/'))
    return jobs[i::n]


def ends(pid, seconds):
    """Whether a child ends within the time."""
    if MAC:
        with contextlib.closing(select.kqueue()) as q:
            try: return bool(q.control([select.kevent(pid, select.KQ_FILTER_PROC, select.KQ_EV_ADD, select.KQ_NOTE_EXIT)], 1, seconds))
            except ProcessLookupError: return True
    watch = os.pidfd_open(pid)
    try: return bool(select.select([watch], [], [], seconds)[0])
    finally: os.close(watch)


ANEW = False  # Whether the reference gets a process of its own: a Mac's keys don't work in a fork of one that made some.
ALONE = """
import sys, time; time.sleep = lambda s: None; sys.argv[0] = 'aws'
import awscli.clidriver
code = awscli.clidriver.main()
if code is not None and not isinstance(code, int): sys.stdout.flush(); sys.stderr.write(f'{code}\\n'); code = 1
sys.exit(code or 0)
"""


def run_reference(words, env, home, cwd, stdin='/dev/null'):
    """The reference's own entry point, in a fork that has its modules already."""
    if ANEW:
        with open(stdin, 'rb') as given: p = subprocess.run([sys.executable, '-X', 'utf8', '-c', ALONE, *words], env={**env, 'AWS_DATA_PATH': DATA}, cwd=cwd, stdin=given, capture_output=True, timeout=60)
        return p.returncode, p.stdout, p.stderr
    out, err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
    pid = os.fork()
    if pid == 0:
        try:
            null = os.open(stdin, os.O_RDONLY)
            os.dup2(null, 0); os.dup2(out.fileno(), 1); os.dup2(err.fileno(), 2)
            os.environ.clear(); os.environ.update(env, AWS_DATA_PATH=DATA); time.tzset(); os.chdir(cwd)
            sys.stdin = open(0, closefd=False); sys.stdout = io.TextIOWrapper(open(1, 'wb', closefd=False), 'utf-8'); sys.stderr = io.TextIOWrapper(open(2, 'wb', closefd=False), 'utf-8', errors='backslashreplace')
            sys.argv = ['aws'] + words; gc.disable()
            time.sleep = lambda s: None
            code = awscli.clidriver.main()
            sys.stdout.flush(); sys.stderr.flush()
            if code is not None and not isinstance(code, int): sys.stderr.write(f'{code}\n'); code = 1
            sys.stderr.flush(); os._exit(code or 0)
        except SystemExit as e:
            sys.stdout.flush(); sys.stderr.flush(); os._exit(e.code or 0)
        except BaseException:
            traceback.print_exc(); sys.stderr.flush(); os._exit(99)
    # A lock another thread held at the fork stays held in the child: now and then one never ends.
    ended = ends(pid, 20)
    if not ended: os.kill(pid, signal.SIGKILL)
    _, status = os.waitpid(pid, 0)
    if not ended: raise Stuck()
    out.seek(0); err.seek(0)
    return os.waitstatus_to_exitcode(status), out.read(), err.read()


def run_ours(words, env, home, cwd, stdin='/dev/null'):
    with open(stdin, 'rb') as given: p = subprocess.run([OURS] + words, env=env, cwd=cwd, stdin=given, capture_output=True, timeout=60)
    return p.returncode, p.stdout, p.stderr


def compare(stub, words, answers, s3=False, env={}, files=(), ordered=True, times=False, tidy=lambda out: out):
    """What is different, or nothing."""
    results = []
    for run in (run_reference, run_ours):
        home = HOME
        for n in os.listdir(home): (shutil.rmtree if os.path.isdir(os.path.join(home, n)) else os.remove)(os.path.join(home, n))
        cwd = os.path.join(home, 'work'); os.mkdir(cwd)
        for name, text, *when in files:
            path = os.path.join(home, name); os.makedirs(os.path.dirname(path), exist_ok=True)
            if callable(text): text(path); continue
            open(path, 'wb').write(text)
            if when: os.utime(path, (when[0], when[0]))
        # Answers that remember what they were asked are made anew for each side.
        stub.answers = answers() if isinstance(answers, type) else answers; stub.take()
        stdin = os.path.join(home, 'stdin')
        code, out, err = run(words, {**ENV, 'HOME': home, **env}, home, cwd, stdin if os.path.exists(stdin) else '/dev/null')
        left = {}
        for at, _, names in os.walk(home):
            for n in names:
                if '/.aws/cli/cache' in at or '/Library/Caches' in at: continue
                p = os.path.join(at, n)
                if not os.path.isfile(p): continue
                left[os.path.relpath(p, home)] = open(p, 'rb').read(), oct(os.stat(p).st_mode), int(os.stat(p).st_mtime) if times else 0
        clean = lambda b: b.replace(home.encode(), b'HOME').replace(stub.url.encode(), b'STUB')
        results.append((code, tidy(clean(out)), tidy(clean(err)), stub.take(), left))
    a, b = results
    wrong = []
    if a[0] != b[0]: wrong.append(('exit code', a[0], b[0]))
    if a[1] != b[1]: wrong.append(('stdout', a[1], b[1]))
    if a[2] != b[2]: wrong.append(('stderr', a[2], b[2]))
    sa, sb = comparable(a[3]), comparable(b[3])
    if not ordered: sa.sort(key=repr); sb.sort(key=repr)
    if len(sa) != len(sb): wrong.append(('requests', len(sa), len(sb)))
    for x, y in zip(sa, sb):
        for what, p, q in zip(('method', 'path', 'headers', 'body', 'authorization'), x, y):
            if p != q: wrong.append((what, p, q))
    bad = signature_wrong(b[3], s3)
    if bad: wrong.append(('signature', '', bad))
    if a[4] != b[4]: wrong.append(('files', a[4], b[4]))
    return wrong


PART = 40  # operations a job takes, so that ec2 isn't one long one

def cases(service, part, rounds, seed):
    driver = create_clidriver([])
    command = driver.subcommand_table[service]
    model = command.service_model
    for name, c in list(command.subcommand_table.items())[part * PART:(part + 1) * PART]:
        if type(c) is not ServiceOperation: continue
        op = c._operation_model
        if op.has_event_stream_output or op.has_event_stream_input or op.has_streaming_input: continue
        for n in range(rounds):
            rng = random.Random(f'{seed} {service} {name} {n}')
            params = Maker(rng, True).value(op.input_shape) if op.input_shape is not None else {}
            if 'Bucket' in params and model.service_name in ('s3', 's3control'): params['Bucket'] = rng.choice(['bucket', 'my.bucket-1', 'Upper_case'])
            words = words_of(rng, c, params)
            if words is None: continue
            if op.has_streaming_output: words.append('body.bin')
            shown = rng.choice(['json', 'json', 'text', 'table', 'yaml', 'yaml-stream'])
            if rng.random() < .15: answers = [error_of(model, rng)]
            else:
                value = Maker(rng, False).value(op.output_shape) if op.output_shape is not None else {}
                try: answers = [answer_of(model, op, value)]
                except Exception as e: answers = [(200, {}, b'')]
            region = rng.choice(['us-east-1', 'eu-west-1', 'cn-north-1', 'ap-south-2'])
            yield [service, name] + words + ['--region', region, '--output', shown], answers


def work(job):
    service, part, rounds, seed, only = job
    stub = Stub()
    out, count = [], 0
    try:
        for words, answers in cases(service, part, rounds, seed):
            if only and not re.search(only, ' '.join(words[:2])): continue
            count += 1
            began = time.time()
            try:
                for turn in range(3):
                    try: wrong = compare(stub, words + ['--endpoint-url', stub.url], answers, service.startswith('s3')); break
                    except Stuck: wrong = [('harness', '', 'the reference never ended')]
            except Exception as e: wrong = [('harness', '', traceback.format_exc())]
            if wrong: out.append((words, answers, wrong))
            took = time.time() - began
            if took > 5: print(f'{took:.0f} s:', ' '.join(words)[:200], file=sys.stderr, flush=True)
    except Exception: out.append(([service], [], [('harness', '', traceback.format_exc())]))
    stub.server.shutdown()
    return service, count, out


def clip(v, n=1500):
    v = v.decode('utf-8', 'replace') if isinstance(v, bytes) else v if isinstance(v, str) else repr(v)
    return v if len(v) < n else v[:n] + '…'


def told(n, words, answers, wrong):
    lines = ['# ' + clip(' '.join(json.dumps(w, ensure_ascii=False) if re.search(r'[^\w./:-]', w) else w for w in words), 3000), '  answer: ' + clip(repr(answers), n)]
    for what, x, y in wrong: lines.append(f'  {what}\n    reference: {clip(x, n)}\n    ours:      {clip(y, n)}')
    return '\n'.join(lines) + '\n'


def parts(names):
    driver = create_clidriver([])
    for n in names:
        for i in range(0, 1 + (len(driver.subcommand_table[n].subcommand_table) - 1) // PART): yield n, i


def main():
    q = argparse.ArgumentParser()
    q.add_argument('--rounds', type=int, default=1); q.add_argument('--seed', default='1'); q.add_argument('--jobs', type=int, default=os.cpu_count())
    q.add_argument('--show', type=int, default=8); q.add_argument('--only'); q.add_argument('--some', type=int, default=1, help='one in so many'); q.add_argument('service', nargs='*')
    a = q.parse_args()
    began = time.time()
    names = a.service or [n for n, c in create_clidriver([]).subcommand_table.items() if type(c).__name__ == 'ServiceCommand']
    gc.freeze()
    total, bad, kinds, found = 0, 0, collections.Counter(), []
    with multiprocessing.Pool(1 if MAC else a.jobs, own_home) as pool:
        jobs = [(n, i, a.rounds, a.seed, a.only) for p in pool.imap_unordered(_parts, names) for n, i in p]
        for service, count, out in pool.imap_unordered(work, sorted(jobs)[::a.some], chunksize=1):
            total += count; bad += len(out); found += out
            for _, _, wrong in out: kinds['+'.join(sorted({w[0] for w in wrong}))] += 1
    with open(os.path.join(HERE, '..', 'out', 'diff.txt'), 'w') as f:
        for x in found: f.write(told(6000, *x) + '\n')
    seen = collections.Counter()
    for x in found:  # a few of each kind
        kind = '+'.join(sorted({w[0] for w in x[2]})); seen[kind] += 1
        if seen[kind] <= max(1, a.show // len(kinds)): print(told(1500, *x))
    print(f'{total} commands, {total - bad} the same, {bad} different in {time.time() - began:.0f} s (all in out/diff.txt)')
    for k, n in kinds.most_common(): print(f'  {n:6} {k}')
    sys.exit(bad > 0)

def _parts(name): return list(parts([name]))


if __name__ == '__main__': main()
