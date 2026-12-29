"""What keeps a connection open: event streams, live tail, and tunnels through a WebSocket.

    gen/py test/live.py [--show N] [--jobs N] [--list] [REGEX]

Made the same on both sides: signatures and the times in them, the times in the log, keys and temporary
folders. Of the frames of a tunnel the bytes are compared and not how they were cut, nor the empty frames
that the reference sends without end once its input is over.
"""
import binascii, ctypes, fcntl, ssl, struct
import by_hand, diff
from by_hand import *
from commands import answer

diff.RANDOM = re.compile(diff.RANDOM.pattern + rb'|ssh-ed25519 [\w+/=]+')
# It prints once a second what another thread has gathered, and drops what comes while it prints. `run_reference`
# lets nothing sleep, which makes that likely: this sleeps for real, but not for so long.
import types, awscli.customizations.logs.ui
awscli.customizations.logs.ui.time = types.SimpleNamespace(time=time.time, sleep=lambda s, sleep=time.sleep: sleep(.3))


# The folder for temporary files is looked up once, and here that was long before the environment of a case.
os.register_at_fork(after_in_child=lambda: setattr(tempfile, 'tempdir', None))


# Event streams.

def head(name, v):
    b = bytes([len(name.encode())]) + name.encode()
    if v is True: return b + b'\0'
    if v is False: return b + b'\1'
    if isinstance(v, tuple): return b + bytes([v[0]]) + v[1]
    v = v.encode() if isinstance(v, str) else v
    return b + b'\7' + struct.pack('!H', len(v)) + v


def event(payload=b'', *more, prelude=0, message=0, headers_size=None, **headers):
    """A frame. `prelude` and `message` are what their checksums are wrong by."""
    hs = b''.join(head(':' + k.replace('_', '-'), v) for k, v in headers.items()) + b''.join(head(*x) for x in more)
    b = struct.pack('!II', 16 + len(hs) + len(payload), len(hs) if headers_size is None else headers_size)
    b += struct.pack('!I', binascii.crc32(b) ^ prelude) + hs + payload
    return b + struct.pack('!I', binascii.crc32(b) ^ message)


def of(kind, payload=b'', **more): return event(payload if isinstance(payload, bytes) else json.dumps(payload).encode(), message_type='event', event_type=kind, **more)
def wrong(kind, message): return event(json.dumps(message).encode() if not isinstance(message, bytes) else message, message_type='exception', exception_type=kind)
FIRST = of('initial-response', {})
def update(*lines, **more): return of('sessionUpdate', {'sessionMetadata': {'sampled': False}, 'sessionResults': [{'message': x, 'timestamp': 1, 'ingestionTime': 2, 'logStreamName': 's', 'logGroupIdentifier': 'g'} for x in lines], **more})
END = of('End')
ODD = [('b', (2, b'\xff')), ('s', (3, b'\x80\0')), ('i', (4, b'\0\0\1\0')), ('l', (5, b'\x80' + b'\0' * 7)), ('y', (6, b'\0\2ab')), ('t', (8, b'\0' * 7 + b'\1')), ('u', (9, b'u' * 16)), ('yes', True), ('no', False)]
FAULTY = {
    'prelude': event(b'x', prelude=1, message_type='event', event_type='Records'), 'message': event(b'x', message=0xff, message_type='event', event_type='Records'),
    'twice': event(b'x', (':event-type', 'End'), message_type='event', event_type='Records'), 'long': event(b'x', headers_size=200000), 'kind': event(b'x', ('q', (12, b''))),
    'error': event(message_type='error', error_code='InternalError', error_message='We <broke>.'), 'bare error': event(message_type='error'), 'exception': wrong('SomeException', {'message': 'so'}),
}


class Pipe:
    """A server that says raw bytes, bit by bit: numbers in between are seconds to wait."""
    def __init__(self):
        self.seen, self.answers = [], []
        self.listener = socket.create_server(('127.0.0.1', 0)); self.url = f'http://{HOST}:{self.listener.getsockname()[1]}'
        threading.Thread(target=self.loop, daemon=True).start()
    def take(self): out, self.seen = self.seen, []; return out
    def loop(self):
        while True: threading.Thread(target=self.talk, args=(self.listener.accept()[0],), daemon=True).start()
    def talk(self, s):
        with contextlib.suppress(OSError), s:
            f = s.makefile('rb'); method, path, _ = f.readline().decode().split(' '); headers = []
            while (line := f.readline().decode('latin-1').strip()): headers.append(tuple(line.split(': ', 1)))
            self.seen.append((method, path, headers, f.read(int(low(headers).get('content-length') or 0))))
            for x in self.answers: time.sleep(x) if isinstance(x, (int, float)) else s.sendall(x)
            f.close()


def chunk(b): return b'%x\r\n%s\r\n' % (len(b), b)
CHUNKED = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n'


def streams():
    c = case
    s3 = lambda *events, **more: [(200, {}, b''.join(events))]
    q = 's3api select-object-content --bucket bbb --key k --expression SELECT --expression-type SQL --input-serialization {} --output-serialization {} '
    stats = of('Stats', b'<Stats><BytesScanned>1</BytesScanned></Stats>')
    rows = [of('Records', b'a,b\n', content_type='application/octet-stream'), of('Cont'), of('Records', b'\x00\xffx' * 9000), of('Progress', b'<Progress><BytesScanned>1</BytesScanned></Progress>'), stats, END]
    for x in ('', '--output text', '--output table', '--output yaml', '--output yaml-stream', '--output off', '--query Payload', '--output text --query a', '--request-progress Enabled=true', '--scan-range Start=1,End=5'): yield c(q + 'out ' + x, s3(*rows))
    for a in ([], rows[:1], [of('Records', b'')], [of('New', b'what')], rows[:1] + [rows[0][:-3]], rows[:1] + [b'123'], [event(b'r', *ODD, message_type='event', event_type='Records')], [of('Stats', b'junk')], [of('End', b'<a')], [event(b'none')]): yield c(q + 'out', s3(*a))
    for k in FAULTY: yield c(q + 'out', s3(rows[0], FAULTY[k], rows[0]))
    for f in ('', '--cli-error-format json', '--cli-error-format legacy'): yield c(q + 'out ' + f, s3(rows[0], FAULTY['error']))
    yield c(q + 'no/dir/out', s3(*rows)); yield c(q, s3(*rows)); yield c(q + 'out', s3(*rows), files=[('work/out', b'old' * 9)]); yield c(q + 'out more', s3(*rows)); yield c('s3api select-object-content out')
    yield c(q + 'out', [(400, XML, b'<Error><Code>InvalidTextEncoding</Code><Message>no</Message></Error>')], files=[('work/out', b'old')]); yield c(q + 'out', [(500, {}, b''), *s3(*rows)])
    yield c(q + 'out', [(307, {'x-amz-bucket-region': 'eu-west-1'}, b''), *s3(*rows)]); yield c(q + 'out --generate-cli-skeleton output', s3(*rows)); yield c(q + 'out', s3(*rows), env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''})

    t = 'logs start-live-tail --log-group-identifiers arn:aws:logs:us-east-1:1:log-group:g '
    say = lambda *events: [(200, {'Content-Type': 'application/vnd.amazon.eventstream'}, b''.join(events))]
    lines = [FIRST, of('sessionStart', {'sessionId': 'x'}), update('one', 'two\n', ' é\t'), update(), update('{"a": 1}', '')]
    for x in ('', '--mode print-only', '--mode nope', '--mode interactive', '--mode interactive --color off', '--log-stream-names a b', '--log-stream-name-prefixes p', '--log-event-filter-pattern ERROR', '--color on', '--output text --query x', '--bad', '--region eu-west-1'): yield c(t + x, say(*lines))
    yield c('logs start-live-tail', say(*lines)); yield c('logs start-live-tail --log-group-identifiers a b --log-stream-names x --log-stream-name-prefixes y', say(*lines)); yield c(t, say(*lines), region=None)
    for a in ([], lines[1:], [FIRST], [FAULTY['prelude']], [FAULTY['error']], [FIRST, of('new', {'a': 1}), update('x')], [FIRST, of('sessionUpdate', b'nojson')], [FIRST, of('sessionUpdate')], [FIRST, of('sessionUpdate', {'sessionMetadata': {}})],
              [FIRST, of('sessionUpdate', {'sessionMetadata': {'sampled': True}})], [FIRST, of('sessionUpdate', {'sessionMetadata': {'sampled': True}, 'sessionResults': [{'message': 'got'}, {'timestamp': 1}, {'message': 'never'}]})], [FIRST, update('x'), update('y')[:-5]]): yield c(t, say(*a))
    for k in FAULTY: yield c(t, say(FIRST, update('before'), FAULTY[k], update('after')))
    for k in ('SessionTimeoutException', 'SessionStreamingException'):
        for m in ({'message': 'Session é is over.'}, {'Message': 'capital'}, {}, b'', b'text'): yield c(t, say(*lines, wrong(k, m), update('after')))
    yield c(t + '--mode interactive', say(FIRST, wrong('SessionTimeoutException', {'message': 'm'}))); yield c(t + '--mode interactive', say())
    for a in (answer({'__type': 'ResourceNotFoundException', 'message': 'none'}, 400), answer({'__type': 'LimitExceededException', 'message': 'many'}, 400)): yield c(t, [a]); yield c(t, [a], env={'AWS_MAX_ATTEMPTS': '1'})
    yield c(t, [(500, {}, b''), *say(*lines)])


def pieces():
    """The same, from a server that says it bit by bit, or stops."""
    c = case
    q = 's3api select-object-content --bucket bbb --key k --expression SELECT --expression-type SQL --input-serialization {} --output-serialization {} out '
    t = 'logs start-live-tail --log-group-identifiers g '
    rows, lines = [of('Records', b'a' * 700), of('Records', b'b'), END], [FIRST, update('one'), update('two', 'three')]
    length = lambda n: b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n' % n
    for cmd, all in ((q, rows), (t, lines)):
        b = b''.join(all)
        yield c(cmd, [CHUNKED, *(chunk(x) for x in all), b'0\r\n\r\n']); yield c(cmd, [CHUNKED + chunk(b[:9]), .05, chunk(b[9:40]), .05, chunk(b[40:]) + b'0\r\n\r\n']); yield c(cmd, [b'HTTP/1.1 200 OK\r\n\r\n', *all])
        yield c(cmd, [length(len(b)), *(x for i in range(0, len(b), 301) for x in (b[i:i + 301], .02))]); yield c(cmd, [length(len(b) + 9), b]); yield c(cmd, [CHUNKED, *(chunk(x) for x in all)]); yield c(cmd, [CHUNKED, chunk(all[0]), chunk(all[1])[:-9]])
        yield c(cmd + '--cli-read-timeout 1', [CHUNKED, *(chunk(x) for x in all), 1.6])


# SSH, by way of a script that says what it was given.

SSH = b'''#!/bin/sh
echo "ssh=$0"; for a in "$@"; do echo "<$a>"; [ "$last" = -i ] && key=$a; last=$a; done
case $key in */private-key) stat -c '%a' "$key" "${key%/*}"; sed 's/^[^-].*/KEY/' "$key"; ls "${key%/*}";; esac
read x; echo "read $x"; echo err >&2
[ -z "$DIES" ] || kill -$DIES $$
exit ${CODE:-0}
'''

def ec2(private='10.0.0.5', public=None, six=None, vpc='vpc-1', subnet='subnet-1'):
    tag = lambda n, v: f'<{n}>{v}</{n}>' if v else ''
    return 200, XML, f'<R><reservationSet><item><instancesSet><item><instanceId>i-1</instanceId>{tag("vpcId", vpc)}{tag("subnetId", subnet)}{tag("privateIpAddress", private)}{tag("ipAddress", public)}{tag("ipv6Address", six)}</item></instancesSet></item></reservationSet></R>'.encode()

def ways(*ids, token='', host='eice.s.localhost', fips=''):
    item = lambda i, net: f'<item><instanceConnectEndpointId>eice-{i}</instanceConnectEndpointId><dnsName>{host}</dnsName>{f"<fipsDnsName>{fips}</fipsDnsName>" if fips else ""}<subnetId>{net}</subnetId><vpcId>vpc-1</vpcId></item>'
    return 200, XML, f'<R><instanceConnectEndpointSet>{"".join(item(*i) for i in ids)}</instanceConnectEndpointSet>{f"<nextToken>{token}</nextToken>" if token else ""}</R>'.encode()

SENT = answer({'RequestId': 'r', 'Success': True}); NONE = 200, XML, b'<R><reservationSet/></R>'
DENIED = 403, XML, b'<Response><Errors><Error><Code>UnauthorizedOperation</Code><Message>no</Message></Error></Errors><RequestID>r</RequestID></Response>'

def ssh():
    def make(name): return lambda path: (open(path, 'wb').write(SSH), os.chmod(path, 0o755))
    files = [('work/bin/ssh', make('ssh')), ('stdin', b'typed\n'), ('work/key', b'mine')]
    def c(x, answers, instance='i-0123456789', env={}, files=files, **more): return case(f'ec2-instance-connect ssh --instance-id {instance} {x}', answers, env={'PATH': 'bin:' + os.environ['PATH'], 'AWS_ENDPOINT_URL_EC2_INSTANCE_CONNECT': 'STUB', **env}, files=files, **more)
    one, near = ways((1, 'subnet-1')), ways((1, 'subnet-9'), (2, 'subnet-1'), (3, 'subnet-1'))
    hosts = [dict(public='1.2.3.4'), {}, dict(private=None, six='fd00::1'), dict(public='1.2.3.4', six='fd00::1'), dict(private=None)]
    for h in hosts:
        for x in ('', '--connection-type direct', '--connection-type eice', '--eice-options maxTunnelDuration=60'):
            goes = 'eice' in x or h == {}
            yield c(x + ' --private-key-file key', [ec2(**h), one] if goes else [ec2(**h)])
    yield c('', [ec2(public='1.2.3.4'), SENT]); yield c('', [ec2(), one, SENT]); yield c('--os-user "a b"', [ec2(), one, SENT]); yield c('', [ec2(public='1.2.3.4'), answer({'__type': 'AuthException', 'message': 'no'}, 400)])
    k = '--private-key-file key '
    for x in ('--ssh-port 2222', '--ssh-port x', '--local-forwarding 1:h:2', '--os-user root', '--instance-ip 9.9.9.9', '--instance-ip 9.9.9.9 --connection-type direct', '--instance-ip 9.9.9.9 --connection-type eice', '--profile other', '--region eu-west-1', '--connection-type nope', '--bad',
              '--eice-options endpointId=eice-7', '--eice-options endpointId=eice-7,dnsName=x.y', '--eice-options dnsName=x.y', '--eice-options endpointId=nope', '--eice-options endpointId=eice-7,dnsName=x_y', '--eice-options maxTunnelDuration=0', '--eice-options maxTunnelDuration=3601',
              "--eice-options '{\"maxTunnelDuration\": 3600}'", '--eice-options maxTunnelDuration=x', '--eice-options other=1', '--connection-type direct --eice-options endpointId=eice-7', '--connection-type eice'):
        yield c(k + x, [ec2(), near], files=files + [('.aws/config', CONFIG), ('.aws/credentials', CREDS)])
    for i in ('i-', 'x-1', 'i-1_2', "''"): yield c(k, [ec2()], instance=i)
    yield case('ec2-instance-connect ssh', [ec2()]); yield c(k, [NONE]); yield c(k, [DENIED]); yield c(k, [ec2(), DENIED]); yield c(k, [ec2(), ways()]); yield c(k + '--eice-options endpointId=eice-7', [ec2(), ways()]); yield c(k, [ec2(vpc=None), one]); yield c(k, [ec2(subnet=None), one])
    yield c(k, [ec2(), ways((1, 'subnet-9'), token='t1'), ways((2, 'subnet-1'), token='t2'), ways((3, 'subnet-1'))]); yield c(k, [ec2(), ways((1, 'subnet-9'), token='t1'), ways((2, 'subnet-8'))])
    for f in ('', 'fips.s.localhost'): yield c(k, [ec2(), ways((1, 'subnet-1'), fips=f)], env={'AWS_USE_FIPS_ENDPOINT': 'true'})
    yield c(k, [ec2(public='1.2.3.4')], env={'CODE': '7'}); yield c('', [ec2(public='1.2.3.4'), SENT], env={'CODE': '255'}); yield c(k, [ec2(public='1.2.3.4')], env={'DIES': 'TERM'})
    yield c(k, [ec2(public='1.2.3.4')], env={'PATH': '/none'}); yield c('', [ec2(public='1.2.3.4'), SENT], env={'PATH': '/none'}); yield c('', [ec2(public='1.2.3.4'), SENT], env={'TMPDIR': 'STUBHOME/tmp'}, files=files + [('tmp/x', b'')])


def typed():
    """What is typed goes on to the programs that are run."""
    script = lambda path: (open(path, 'w').write('#!/bin/sh\n[ "$1" = --version ] && { echo 1.2.764.0; exit; }\nread a; read b; echo "got $a and $b"\n'), os.chmod(path, 0o755))
    files = [('work/bin/session-manager-plugin', script), ('stdin', b'one\ntwo\n'), ('.aws/cli/alias', b'[toplevel]\nup = !tr a-z A-Z\n[command sts]\nup = !cat\n')]
    env = {'PATH': 'bin:' + os.environ['PATH']}
    yield case('ssm start-session --target i-1', [answer({'SessionId': 's-1', 'TokenValue': 't', 'StreamUrl': 'wss://x'})], env=env, files=files)
    yield case('ecs execute-command --cluster c1 --task t1 --interactive --command /bin/sh', [answer({'clusterArn': 'a:cluster/c1', 'taskArn': 'a:task/c1/t1', 'containerName': 'w', 'session': {'sessionId': 'e'}}), answer({'tasks': [{'containers': [{'name': 'w', 'runtimeId': 'r'}]}]})], env=env, files=files)
    yield ['up'], OK, env, files; yield ['sts', 'up'], OK, env, files


def tidy(b):
    b = b.replace(OURS.encode(), b'aws')
    b = re.sub(rb'(?m)^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} ', b'WHEN ', b)
    return re.sub(rb'/[\w./-]*/tmp[a-z0-9_]{8}\b', b'TMP', b)


def of_stub(kind):
    """The stub of this process for such cases."""
    held = of_stub.__dict__.setdefault('held', {})
    if kind not in held: held[kind] = Pipe() if kind == 'pieces' else Stub()
    return held[kind]


def commanded(kind, job):
    words, answers, env, files = job
    stub = of_stub(kind)
    env = {k: v.replace('STUBHOME', diff.HOME).replace('STUB', stub.url) for k, v in env.items()}
    if answers is None: answers = OK
    for turn in range(3):
        try: return compare(stub, words + (['--endpoint-url', stub.url] if len(words) > 2 else []), answers, words[:1] == ['s3api'], env, files, tidy=tidy)
        except Stuck: pass
    return [('harness', '', 'the reference never ended')]


# Tunnels.

def own_net():
    """A network for this process alone, so that each has a port 443."""
    own_home()
    os.unshare(os.CLONE_NEWNET)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: fcntl.ioctl(s, 0x8914, struct.pack('16sh14x', b'lo', 0x1 | 0x40))
    names = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); names.bind(('127.0.0.1', 53))
    threading.Thread(target=diff.name_server, args=(names,), daemon=True).start()


def make_certificates(d):
    tool = os.environ.get('OPENSSL') or shutil.which('openssl')
    def run(*a): subprocess.run([tool, *a], cwd=d, check=True, capture_output=True)
    run('req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes', '-keyout', 'ca.key', '-out', 'ca.pem', '-days', '30', '-subj', '/CN=TestCA', '-addext', 'basicConstraints=critical,CA:TRUE')
    run('req', '-newkey', 'rsa:2048', '-nodes', '-keyout', 'good.key', '-out', 'good.csr', '-subj', '/CN=good')
    open(d + '/good.ext', 'w').write('subjectAltName=DNS:*.s.localhost\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n')
    run('x509', '-req', '-in', 'good.csr', '-CA', 'ca.pem', '-CAkey', 'ca.key', '-CAcreateserial', '-days', '30', '-extfile', 'good.ext', '-out', 'good.pem')


def trust(path):
    """Puts our authority in place of those of the machine: the reference asks no setting for them."""
    libc = ctypes.CDLL(None, use_errno=True)
    found = {os.path.realpath(p) for p in ('/etc/ssl/certs/ca-certificates.crt', '/etc/ssl/certs/ca-bundle.crt', '/etc/pki/tls/certs/ca-bundle.crt', '/etc/ssl/cert.pem') if os.path.exists(p)}
    for p in found:
        if libc.mount(path.encode(), p.encode(), None, 4096, None) != 0: raise OSError(ctypes.get_errno(), 'mount')


def frame(op, data=b'', fin=1, mask=b''):
    n = len(data); b = bytes([fin << 7 | op])
    b += bytes([(128 if mask else 0) | (n if n < 126 else 126 if n < 65536 else 127)]) + (b'' if n < 126 else struct.pack('!H', n) if n < 65536 else struct.pack('!Q', n))
    return b + mask + (bytes(x ^ mask[i % 4] for i, x in enumerate(data)) if mask else data)

def closing(code, why=b''): return frame(8, struct.pack('!H', code) + why)


class Tunnels:
    """The endpoint. `how` is what it does with a socket: a function of the server's end of it."""
    def __init__(self, d, newest=None):
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); self.context.load_cert_chain(d + '/good.pem', d + '/good.key')
        if newest: self.context.maximum_version = newest
        self.how, self.log, self.count = None, [], 0
        for port, run in ((443, self.socket), (8888, self.proxy)):
            threading.Thread(target=self.loop, args=(socket.create_server(('127.0.0.1', port)), run), daemon=True).start()
    def loop(self, l, run):
        while True: threading.Thread(target=self.guarded, args=(run, l.accept()[0]), daemon=True).start()
    def guarded(self, run, s):
        with contextlib.suppress(OSError, ssl.SSLError): run(s)
    def proxy(self, s):
        ask = b''
        while b'\r\n\r\n' not in ask: ask += s.recv(4096)
        self.log.append(('proxy', ask)); s.sendall(b'HTTP/1.1 200 OK\r\n\r\n'); self.socket(s)
    def socket(self, s):
        End(self, self.context.wrap_socket(s, server_side=True)).serve()


class End:
    def __init__(self, owner, s): self.owner, self.s, self.buffer, self.data, self.ends = owner, s, b'', b'', []
    def serve(self):
        ask = b''
        while b'\r\n\r\n' not in ask: ask += self.s.recv(4096)
        lines = ask.decode().split('\r\n'); url = lines[0].split(' ')[1]
        bad = url_wrong(url, low(x.split(': ', 1) for x in lines[1:] if x)['host'])
        if bad: self.owner.log.append(('signature', re.sub(r'\d{8}(T\d{6}Z)?', '', bad)))
        self.owner.log.append(('asked', [re.sub(r'Date=\w+|Signature=\w+|%2F20\d{6}%2F|(?<=Key: ).*|(?<=Agent: ).*', '', x) for x in lines]))
        key = re.search(r'Sec-WebSocket-Key: (\S+)', ask.decode()).group(1); assert len(base64.b64decode(key)) == 16
        self.proof = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest())
        try: self.owner.how(self)
        finally:
            if self.data or self.ends: self.owner.log.append(('got', self.data if len(self.data) < 5000 else (len(self.data), hashlib.sha256(self.data).hexdigest()), self.ends))
            with contextlib.suppress(OSError, ssl.SSLError): self.s.close()
    def open(self, more=b''): self.s.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ' + self.proof + b'\r\n\r\n' + more)
    def say(self, *frames): self.s.sendall(b''.join(frames))
    def hear(self, size=1, seconds=5):
        """Reads frames until there are so many bytes of data, or a close."""
        self.s.settimeout(seconds); until = time.time() + seconds
        with contextlib.suppress(TimeoutError):
            while len(self.data) < size and not (self.ends and self.ends[-1][0] == 8) and time.time() < until:
                b = self.buffer; at = 2
                if len(b) >= 2:
                    n = b[1] & 127
                    if n == 126 and len(b) >= 4: n, at = struct.unpack('!H', b[2:4])[0], 4
                    if n == 127 and len(b) >= 10: n, at = struct.unpack('!Q', b[2:10])[0], 10
                    if len(b) >= at + 4 + n:
                        assert b[1] & 128, 'a frame without a mask'
                        m = b[at:at + 4]; body = b[at + 4:at + 4 + n]
                        body = (int.from_bytes(body, 'big') ^ int.from_bytes((m * (n // 4 + 1))[:n], 'big')).to_bytes(n, 'big')
                        self.buffer = b[at + 4 + n:]
                        if b[0] == 0x82: assert n <= 65000; self.data += body
                        else: self.ends.append((b[0] & 15, body))
                        continue
                x = self.s.recv(65536)
                if not x: return
                self.buffer += x


def url_wrong(url, host):
    """Checks the signature of a URL."""
    path, _, q = url.partition('?'); pairs = [x.split('=', 1) for x in q.split('&')]; d = {k: urllib.parse.unquote(v) for k, v in pairs}
    key, day, region, service, last = d['X-Amz-Credential'].split('/')
    canonical = '\n'.join(['GET', path, '&'.join(sorted(f'{k}={v}' for k, v in pairs if k != 'X-Amz-Signature')), f'host:{host}\n', 'host', hashlib.sha256(b'').hexdigest()])
    text = '\n'.join(['AWS4-HMAC-SHA256', d['X-Amz-Date'], f'{day}/{region}/{service}/{last}', hashlib.sha256(canonical.encode()).hexdigest()])
    k = ('AWS4' + SECRETS[key]).encode()
    for x in (day, region, service, last): k = hmac.new(k, x.encode(), hashlib.sha256).digest()
    return hmac.new(k, text.encode(), hashlib.sha256).hexdigest() != d['X-Amz-Signature'] and canonical


BIG = bytes(random.Random(1).randbytes(3_000_000))
# What the endpoint does.
def echo(e): e.open(); e.hear(3); e.say(frame(2, e.data)); e.say(closing(1000)); e.hear(9, 1)
def early(e): e.open(frame(2, b'hel') + frame(2, b'lo')); e.hear(3, 1); e.say(frame(8)); e.hear(9, 1)
def split(e): e.open(); e.say(frame(2, b'a', 0), frame(9, b'pp'), frame(10, b'x'), frame(0, b'b', 0), frame(0, b'c'), frame(2)); e.hear(3); e.say(closing(1000, b'bye')); e.hear(9, 1)
def slowly(e):
    e.open(); e.hear(3)
    for b in frame(2, b'q' * 200) + closing(1000): e.say(bytes([b]))
    e.hear(9, 1)
def masked(e): e.open(frame(2, b'masked', mask=b'abcd')); e.hear(3); e.say(closing(1000)); e.hear(9, 1)
def big(e): e.open(); e.hear(len(BIG), 20); e.say(*(frame(2, BIG[i:i + 70000]) for i in range(0, len(BIG), 70000))); e.say(closing(1000)); e.hear(len(BIG) + 1, 2)
def whole(e): e.open(); e.say(frame(2, BIG)); e.say(closing(1000)); e.hear(9, 1)
def ends(*frames):
    def run(e): e.open(); e.hear(3); e.say(frame(2, b'before'), *frames); e.hear(9, 1)
    return run
def answers(raw):
    def run(e): e.say(raw); time.sleep(.2)
    return run
def cut(e): e.open(); e.hear(3); time.sleep(.1); e.s.close()
def wait(e): e.open(); e.hear(1 << 30, 30)
def greets(e): e.open(frame(2, b'hello')); e.hear(1 << 30)
def drops(e): e.open(); e.hear(3); e.say(closing(1011, 'why é'.encode())); e.hear(1 << 30, 2)

BASE = 'ec2-instance-connect open-tunnel --instance-connect-endpoint-id eice-1 --instance-connect-endpoint-dns-name eice.s.localhost --private-ip-address 10.0.0.1'
FORBIDDEN = b'HTTP/1.1 403 Forbidden\r\nContent-Length: 6\r\nx-amzn-RequestId: r\r\n\r\nno \xc3\xa9!'

def tunnels():
    """name, words, what the endpoint does, what is typed, the environment, answers of EC2"""
    def c(name, how, words=BASE, typed=b'abc', env={}, answers=()): return name, shlex.split(words), how, typed, env, list(answers)
    for how in (echo, early, split, slowly, masked, whole): yield c(how.__name__, how)
    yield c('big', big, typed=BIG); yield c('no input', early, typed=b'')
    for name, f in {'1001': [closing(1001, b'going')], '1011': [closing(1011, 'é'.encode())], 'no reason': [closing(4000)], 'half a code': [frame(8, b'\3')], 'text': [frame(1, b'hi')], 'empty text': [frame(1), closing(1000)], 'bad kind': [frame(3, b'x')], 'bad rest': [frame(0, b'x')],
                    'long ping': [frame(9, b'x' * 200)], 'split ping': [frame(9, b'x', 0)], 'not finished': [frame(2, b'x', 0), frame(2, b'y')], 'both': [closing(1011, b'first'), frame(2, b'late')]}.items(): yield c('ends: ' + name, ends(*f))
    yield c('cut', cut)
    for name, raw in {'403': FORBIDDEN, '403 empty': b'HTTP/1.1 403 X\r\nContent-Length: 0\r\n\r\n', 'chunks': b'HTTP/1.1 500 X\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n2\r\nde\r\n0\r\n\r\n', '200': b'HTTP/1.1 200 X\r\nContent-Length: 0\r\n\r\n',
                      'bad proof': b'HTTP/1.1 101 X\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: AAAA\r\n\r\n'}.items(): yield c('refused: ' + name, answers(raw))
    for x in ('--remote-port 2222 --max-tunnel-duration 60', '--local-port 0', '--region eu-west-1', '--instance-id i-1'): yield c('option: ' + x, echo, f'{BASE} {x}')
    yield c('session token', echo, env={'AWS_SESSION_TOKEN': 'a/b+='}); yield c('IPv6', echo, BASE.replace('10.0.0.1', 'fd00::1')); yield c('capitals', echo, BASE.replace('eice.s', 'EICE.S')); yield c('no keys', echo, env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''})
    for x in ('--max-tunnel-duration 0', '--max-tunnel-duration 3601', '--max-tunnel-duration x', '--local-port 70000', '--local-port 443', '--max-websocket-connections 0', '--bad'): yield c('wrong: ' + x, echo, f'{BASE} {x}')
    o = 'ec2-instance-connect open-tunnel '
    for x in ('', '--instance-id i-1 --instance-connect-endpoint-dns-name x', '--private-ip-address 1.1.1.1', '--instance-connect-endpoint-id eice-1'): yield c('missing: ' + x, echo, o + x)
    one = ways((1, 'subnet-1'))
    for name, a in {'near': [ec2(), ways((1, 'subnet-9'), (2, 'subnet-1'))], 'far': [ec2(), ways((4, 'subnet-9'))], 'pages': [ec2(), ways((1, 'subnet-9'), token='t'), ways((2, 'subnet-1'))], 'none': [ec2(), ways()], 'IPv6': [ec2(private=None, six='fd00::2'), one], 'no address': [ec2(private=None), one],
                    'nothing': [NONE], 'denied': [DENIED], 'denied later': [ec2(), DENIED], 'no network': [ec2(vpc=None), one]}.items(): yield c('instance: ' + name, echo, o + '--instance-id i-1', answers=a)
    yield c('instance: own endpoint', echo, o + '--instance-id i-1 --instance-connect-endpoint-id eice-3', answers=[ec2(), ways((3, 'subnet-5'))]); yield c('instance: no own endpoint', echo, o + '--instance-id i-1 --instance-connect-endpoint-id eice-3', answers=[ec2(), ways()])
    for f in ('', 'fips.s.localhost'): yield c('fips: ' + f, echo, o + '--instance-id i-1', env={'AWS_USE_FIPS_ENDPOINT': 'true'}, answers=[ec2(), ways((1, 'subnet-1'), fips=f)])
    p = 'http://127.0.0.1:8888'
    for name, e in {'https': {'HTTPS_PROXY': p}, 'http': {'HTTP_PROXY': p, 'HTTPS_PROXY': 'http://127.0.0.1:1'}, 'user': {'HTTP_PROXY': 'http://me:p%40w@127.0.0.1:8888'}, 'small': {'https_proxy': 'http://127.0.0.1:1'}, 'not for': {'HTTP_PROXY': 'http://127.0.0.1:1', 'NO_PROXY': 'a,xeice.s.localhost'},
                    'no port': {'HTTP_PROXY': 'http://127.0.0.1'}, 'no scheme': {'HTTP_PROXY': '127.0.0.1:8888'}}.items(): yield c('proxy: ' + name, echo, env=e)


# Clients of `--local-port`.

def dial(): s = socket.create_connection(('127.0.0.1', 7000)); s.settimeout(5); return s
def one_client(s, told): s.sendall(b'one'); time.sleep(.2); s.sendall(b'two'); time.sleep(.2); s.close()
def silent(s, told): time.sleep(.3); s.close()
def reads(s, told): told.append(s.recv(9)); s.sendall(b'thanks'); time.sleep(.2); s.close()
def reads_last(s, told): s.sendall(b'one'); told.append(s.recv(9)); time.sleep(.6); s.close()
def dropped(s, told): s.sendall(b'one'); time.sleep(.6); s.close()
def three(s, told):
    told.append(s.recv(9)); all = [s, dial(), dial()]
    for x in all[1:]: told.append(x.recv(9)); time.sleep(.2)
    for i in (1, 0, 2): all[i].sendall(b'client %d' % i); time.sleep(.2); all[i].close(); time.sleep(.3)
def one_too_many(s, told):
    told.append(s.recv(9)); other = dial(); told.append(other.recv(9)); other.close(); s.close(); time.sleep(.4)
    again = dial(); told.append(again.recv(9)); again.close()

def listeners():
    for name, how, client, more in (('one', wait, one_client, ''), ('silent', wait, silent, ''), ('reads', greets, reads, ''), ('dropped', drops, dropped, ''), ('three', greets, three, ''), ('one too many', greets, one_too_many, '--max-websocket-connections 1'),
                                    ('cut', cut, dropped, ''), ('refused', answers(FORBIDDEN), silent, ''), ('text', ends(frame(1, b'x')), reads_last, '')):
        yield name, shlex.split(f'{BASE} --local-port 7000 {more}'), how, client


def server():
    if not hasattr(server, 'it'):
        server.dir = tempfile.mkdtemp(dir='/tmp'); make_certificates(server.dir); trust(server.dir + '/ca.pem'); server.it = Tunnels(server.dir)
    return server.it


def start(binary, words, env, **how):
    base = {**ENV, 'HOME': HOME, 'AWS_REGION': 'us-east-1', 'PATH': os.environ['PATH']}
    return subprocess.Popen([binary] + words, env={**base, **env}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **how)


def ended(p, seconds=15):
    try: out, err = p.communicate(timeout=seconds)
    except subprocess.TimeoutExpired: p.kill(); return ('it never ended', *p.communicate())
    return p.returncode, out if len(out) < 5000 else (len(out), hashlib.sha256(out).hexdigest()), tidy(err)


def both(run):
    """What the two sides made of it, where they differ."""
    a, b = run(REFERENCE), run(OURS)
    return [(what, a[what], b[what]) for what in a if a[what] != b[what]]


def tunnelled(job):
    name, words, how, typed, env, given = job
    s, stub = server(), of_stub('ec2')
    def run(binary):
        s.how, s.log, stub.answers = how, [], given or OK; stub.take()
        p = start(binary, words, {'AWS_ENDPOINT_URL_EC2': stub.url, **env}, stdin=subprocess.PIPE)
        def type_it():
            with contextlib.suppress(OSError): kept.write(typed); kept.flush()
        # The input stays open, as that of a proxy command does. `communicate` would close it.
        kept, p.stdin = p.stdin, None
        if typed: threading.Thread(target=type_it, daemon=True).start()
        else: kept.close()
        r = ended(p)
        with contextlib.suppress(OSError): kept.close()
        time.sleep(.05)
        return {'end': r, 'endpoint': list(s.log), 'EC2': comparable(stub.take())}
    return both(run)


def listened(job):
    name, words, how, client = job
    s = server()
    def run(binary):
        s.how, s.log = how, []; told = []
        p = start(binary, words, {}, stdin=subprocess.DEVNULL)
        until = time.time() + 8
        while True:
            try: first = dial(); break
            except OSError:
                if time.time() > until or p.poll() is not None: return {'end': ended(p, 1), 'told': 'nobody listens'}
                time.sleep(.03)
        with contextlib.suppress(OSError): client(first, told)
        time.sleep(.5)
        if p.poll() is None: p.send_signal(signal.SIGINT)
        r = ended(p, 6); time.sleep(.05)
        return {'end': r, 'endpoint': list(s.log), 'told': told}
    # Which thread of the reference sees the end first is luck, and changes its words: it has three goes.
    for turn in range(3):
        wrong = both(run)
        if not wrong: break
    return wrong


def unread():
    """`logs tail` whose reader goes after the first line."""
    for x in ('', '--follow', '--format short --follow'): yield 'tail ' + x, shlex.split('logs tail /g --since 2020-01-01T00:00:00Z ' + x)
    yield 'live tail', shlex.split('logs start-live-tail --log-group-identifiers g')

def left_alone(job):
    name, words = job
    stub, pipe = of_stub('logs'), of_stub('pieces')
    page = lambda i: answer({'events': [{'eventId': f'{i}-{n}', 'timestamp': 1577836800000 + i, 'ingestionTime': 1, 'message': f'{i} {n} ' + 'x' * 3000, 'logStreamName': 's'} for n in range(9)], 'nextToken': f'n{i}'})
    def run(binary):
        count = [0]
        def next_page(*_): count[0] += 1; time.sleep(.1); return page(count[0]) if count[0] < 12 else (400, JSON, b'{"__type":"X","message":"no more"}')
        stub.answers = next_page; stub.take()
        pipe.answers = [CHUNKED, chunk(FIRST)] + [x for i in range(12) for x in (chunk(update(f'{i}' + 'x' * 3000)), .4)]
        p = start(binary, words + ['--endpoint-url', (stub if words[1] == 'tail' else pipe).url], {}, stdin=subprocess.DEVNULL)
        line = p.stdout.readline(); p.stdout.close(); p.stdout = None
        err = p.stderr.read(); return {'end': (p.wait(12), line[:60], err), 'soon': count[0] < 8}
    return both(run)


# What only we can be asked, or where the reference never ends.

def fails_cleanly(words=BASE, env={}, says='Could not connect to the endpoint URL: "wss://', how=answers(b'')):
    s = server(); s.how, s.log = how, []
    r = ended(start(OURS, shlex.split(words), env, stdin=subprocess.PIPE), 12)
    return [] if r[0] == 255 and r[1] == b'' and says.encode() in r[2] else [('end', f'255 and {says}', r)]

def key_is_real():
    """OpenSSH reads the key, and it is the one the instance was told of."""
    tool = shutil.which('ssh-keygen'); assert tool, 'there is no ssh-keygen here'
    stub = of_stub('key'); stub.answers = [ec2(public='1.2.3.4'), SENT]; stub.take()
    home = tempfile.mkdtemp(dir=HOME); open(home + '/ssh', 'w').write(f'#!/bin/sh\nwhile [ "$1" != -i ]; do shift; done\n{tool} -y -f "$2"\n{tool} -l -f "$2"\n'); os.chmod(home + '/ssh', 0o755)
    r = ended(start(OURS, ['ec2-instance-connect', 'ssh', '--instance-id', 'i-0123456789', '--endpoint-url', stub.url], {'AWS_ENDPOINT_URL_EC2_INSTANCE_CONNECT': stub.url, 'PATH': home + ':' + os.environ['PATH']}, stdin=subprocess.DEVNULL))
    told = json.loads(stub.take()[1][3])['SSHPublicKey']
    left = [x for x in os.listdir('/tmp') if re.fullmatch(r'tmp[a-z0-9_]{8}', x) and os.path.exists(f'/tmp/{x}/private-key')]
    return [] if r[0] == 0 and r[1].decode().startswith(told) and b'(ED25519)' in r[1] and not left else [('key', told, (r, left))]

def whole_way():
    """`ssh` runs its proxy command, which is the program itself."""
    s = server(); s.how, s.log = echo, []; stub = of_stub('key'); stub.answers = [ec2(), ways((1, 'subnet-1')), SENT]; stub.take()
    home = tempfile.mkdtemp(dir=HOME); os.symlink(OURS, home + '/aws')
    open(home + '/ssh', 'w').write('#!/bin/sh\nfor a in "$@"; do case $a in ProxyCommand=*) (printf "through the tunnel"; sleep 1) | sh -c "${a#ProxyCommand=}";; esac; done\n'); os.chmod(home + '/ssh', 0o755)
    r = ended(start('aws', ['ec2-instance-connect', 'ssh', '--instance-id', 'i-0123456789', '--endpoint-url', stub.url], {'AWS_ENDPOINT_URL_EC2_INSTANCE_CONNECT': stub.url, 'PATH': home + ':' + os.environ['PATH']}, stdin=subprocess.DEVNULL, executable=OURS))
    return [] if r[:2] == (0, b'through the tunnel') else [('end', 'through the tunnel', r)]

def both_at_once():
    """Much goes each way at the same moment, and nobody reads until all of it is written."""
    def how(e):
        e.open(); t = threading.Thread(target=lambda: e.say(*(frame(2, BIG[i:i + 65000]) for i in range(0, len(BIG), 65000)))); t.start()
        e.hear(len(BIG), 10); t.join(); e.say(closing(1000)); e.hear(1 << 30, 1)
    s = server(); s.how, s.log = how, []
    p = start(OURS, shlex.split(BASE), {}, stdin=subprocess.PIPE)
    p.stdin.write(BIG); p.stdin.flush(); out = p.stdout.read(); p.stdin.close(); p.wait(5); time.sleep(.1)
    got = [x for x in s.log if x[0] == 'got']
    return [] if out == BIG and got and got[0][1] == (len(BIG), hashlib.sha256(BIG).hexdigest()) else [('bytes', len(BIG), (len(out), got))]

def tail_until(end):
    """Lines are there as they come, and a signal ends it well."""
    pipe = of_stub('pieces'); pipe.answers = [CHUNKED, chunk(FIRST + update('first')), .7, chunk(update('second')), .5, chunk(update('third')), 5]
    began = time.time(); p = start(OURS, shlex.split(f'logs start-live-tail --log-group-identifiers g --endpoint-url {pipe.url}'), {}, stdin=subprocess.DEVNULL)
    line = p.stdout.readline(); took = time.time() - began
    time.sleep(.2); p.send_signal(end); r = ended(p, 3)
    return [] if line == b'first\n' and took < .6 and r[0] == 0 and r[2] == b'' else [('end', 'first line at once', (line, took, r))]

ALONE = {
    'nobody there': lambda: fails_cleanly(BASE.replace('eice.s.localhost', 'eice.s.localhost'), {'HTTP_PROXY': 'http://127.0.0.1:9'}), 'no such name': lambda: fails_cleanly(BASE.replace('eice.s.localhost', 'none.invalid')),
    'wrong name': lambda: fails_cleanly(BASE.replace('eice.s', 'a.b.s')), 'no answer': lambda: fails_cleanly(), 'junk': lambda: fails_cleanly(how=answers(b'junk\r\n\r\n')),
    'interactive is passed on': lambda: fails_cleanly('logs start-live-tail --log-group-identifiers g --mode interactive --color on', says='is not supported by baws'),
    'the key is real': key_is_real, 'the whole way': whole_way, 'both ways at once': both_at_once, 'tail and SIGINT': lambda: tail_until(signal.SIGINT), 'tail and SIGTERM': lambda: tail_until(signal.SIGTERM),
}

REFERENCE = os.environ.get('AWS_REF') or os.path.join(os.path.dirname(awscli.__file__), *['..'] * 4, 'bin', 'aws')
KINDS = {'streams': (streams, commanded), 'pieces': (pieces, commanded), 'ssh': (ssh, commanded), 'typed': (typed, commanded), 'tunnel': (tunnels, tunnelled), 'listen': (listeners, listened), 'unread': (unread, left_alone), 'alone': (lambda: [(k,) for k in ALONE], None)}
JOBS = []

def name_of(kind, job): return f'{kind}: ' + (shlex.join(job[0]) if KINDS[kind][1] is commanded else job[0])

def one(i):
    kind, job = JOBS[i]; began = time.time()
    try: wrong = commanded(kind, job) if KINDS[kind][1] is commanded else ALONE[job[0]]() if kind == 'alone' else KINDS[kind][1](job)
    except Exception: wrong = [('harness', '', traceback.format_exc())]
    return name_of(kind, job), job[1:2], wrong, time.time() - began


def main():
    q = argparse.ArgumentParser(); q.add_argument('--show', type=int, default=200); q.add_argument('--jobs', type=int, default=6); q.add_argument('--list', action='store_true'); q.add_argument('only', nargs='?')
    a = q.parse_args(); began = time.time()
    JOBS.extend((k, j) for k in KINDS for j in KINDS[k][0]() if not a.only or re.search(a.only, name_of(k, j)))
    if a.list: [print(name_of(*j)) for j in JOBS]; return
    create_clidriver([]); gc.freeze()
    # The long ones first.
    order = sorted(range(len(JOBS)), key=lambda i: ['alone', 'unread', 'listen', 'tunnel', 'pieces', 'ssh', 'typed', 'streams'].index(JOBS[i][0]))
    with multiprocessing.Pool(a.jobs, own_net) as pool: done = pool.map(one, order, chunksize=1)
    bad = [x for x in done if x[2]]
    for name, about, wrong, _ in bad[:a.show]: print(told(1500, [name], about, wrong))
    print(f'{len(done)} cases, {len(done) - len(bad)} the same, {len(bad)} different in {time.time() - began:.0f} s; the longest took {max(x[3] for x in done):.1f} s')
    sys.exit(bool(bad))


if __name__ == '__main__': main()
