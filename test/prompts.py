"""`configure`, its commands, and `login` on a terminal: the screen after every key, what is written, and how it ends.

    [PART=0/4] gen/py test/prompts.py [--jobs N] [--show] [REGEX]

Both programs run on a terminal that `pyte` emulates (found with nix, or in $PYTE), against a stub of the SSO services.
"""
import argparse, base64, concurrent.futures, fcntl, http.server, json, os, pty, re, select, shutil, signal, struct, subprocess, sys, tempfile, termios, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'gen'))
import ref; ref.setup()
import awscli
REFERENCE = os.path.join(os.path.dirname(awscli.__file__), *['..'] * 4, 'bin', 'aws')
OURS = os.path.abspath(os.environ.get('OURS') or os.path.join(HERE, '..', 'out', 'baws'))
try: import pyte
except ImportError:
    found = os.environ.get('PYTE') or subprocess.run(['nix', '--extra-experimental-features', 'nix-command flakes', 'build', '--no-link', '--print-out-paths', 'nixpkgs#python312Packages.pyte'], check=True, capture_output=True, text=True).stdout.strip()
    sys.path.append(found + '/lib/python3.12/site-packages')
    import pyte

LONG = 900 if sys.platform == 'darwin' else 5000  # A terminal of a Mac takes 1,024 bytes of a line, and then has the writer wait.
UP, DOWN, RIGHT, LEFT, HOME, END, DEL, STAB = '\x1b[A', '\x1b[B', '\x1b[C', '\x1b[D', '\x1b[H', '\x1b[F', '\x1b[3~', '\x1b[Z'
MAIN = '[sso-session main]\nsso_start_url = https://x.awsapps.com/start\nsso_region = us-east-1\nsso_registration_scopes = sso:account:access\n'
OTHER = '[sso-session my-other]\nsso_start_url=https://x.awsapps.com/start\nsso_region = us-west-2\nsso_registration_scopes=aaa,bbb\n'
MORE = '[sso-session main-2]\nsso_region = eu-west-1\nsso_registration_scopes=bbb, codewhisperer:completions\n'
OLD = '[profile old]\nsso_start_url = https://old/start\nsso_region = eu-central-1\nregion = eu-west-3\noutput = text\n'
NEW = '[profile new]\nsso_session = main\nregion = ap-south-1\nsso_account_id = 9\n'


# What a person does in the browser.
BROWSER = """#!/usr/bin/env python3
import os, sys, urllib.parse, urllib.request
if os.fork(): sys.exit()
os.setsid()
q = urllib.parse.parse_qs(urllib.parse.urlsplit(sys.argv[1]).query)
urllib.request.urlopen(q['redirect_uri'][0] + '?code=c&state=' + q['state'][0]).read()
"""
ARN = 'arn:aws:iam::123456789012:user/me'
def signed(home=None):
    who = base64.urlsafe_b64encode(json.dumps({'sub': ARN, 'aws_home_region': home}).encode()).decode().rstrip('=')
    return {'accessToken': {'accessKeyId': 'AK', 'secretAccessKey': 'S', 'sessionToken': 't'}, 'tokenType': 'x', 'expiresIn': 900, 'refreshToken': 'r', 'idToken': f'a.{who}.c'}
def code(seen, state=None):
    """What the browser shows at the end of a sign-in on another device."""
    return base64.b64encode(f"state={state or re.findall(r'state=([0-9a-f-]{36})', seen)[-1]}&code=the%20code".encode()).decode()
SESSION = '<GetSessionTokenResponse><GetSessionTokenResult><Credentials><AccessKeyId>AS</AccessKeyId><SecretAccessKey>s</SecretAccessKey><SessionToken>t</SessionToken><Expiration>2030-01-02T03:04:05Z</Expiration></Credentials></GetSessionTokenResult></GetSessionTokenResponse>'
# What is by chance on the screen, as long as it was.
CHANCE = (rb'(?<=state=)[0-9a-f-]{36}|(?<=code_challenge=)[\w-]{43}|(?<=127\.0\.0\.1%3A)\d+|(?<=//127\.0\.0\.1:)\d+|(?<=match expected value )[0-9a-f-]{36}', lambda m: b'*' * (5 if len(m[0]) < 6 else len(m[0])))


def accounts(n): return [{'accountId': '1111111111%02d' % i, 'accountName': 'name %d' % i, 'emailAddress': 'a%d@example.com' % i} for i in range(n)]
ODD = [{'accountId': '1'}, {'accountId': '2', 'accountName': 'Büro 東京'}, {'accountId': '3', 'emailAddress': 'e@x'}, {'accountId': '4', 'accountName': 'long ' * 30, 'emailAddress': 'l@x'}]


class Stub(http.server.ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, given):
        super().__init__(('127.0.0.1', 0), Handler)
        self.given, self.seen = given, []
        threading.Thread(target=self.serve_forever, kwargs={'poll_interval': .05}, daemon=True).start()


class Handler(http.server.BaseHTTPRequestHandler):
    def any(self):
        g = self.server.given; path, _, query = self.path.partition('?')
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if path == '/client/register': body = re.sub(rb'botocore-client-\d+', b'botocore-client-N', body)
        if path == '/v1/token': body = re.sub(rb'("codeVerifier": ")[^"]+|(127.0.0.1:)\d+', rb'\1\2*', body)
        if body[:1] not in (b'{', b''): body = json.dumps(sorted(body.decode().split('&'))).encode()
        self.server.seen.append((path, sorted(query.split('&')), json.loads(body or b'null'), self.headers.get('x-amz-sso_bearer_token'), 'Authorization' in self.headers))
        roles = g.get('roles', ['Admin'])
        out = {'/client/register': {'clientId': 'i', 'clientSecret': 's', 'clientSecretExpiresAt': 4102444800}, '/token': {'accessToken': 't', 'expiresIn': 28800},
               '/device_authorization': {'deviceCode': 'd', 'userCode': 'U', 'verificationUri': 'https://v', 'verificationUriComplete': 'https://v?c', 'expiresIn': 600, 'interval': 0},
               '/assignment/accounts': {'accountList': g.get('accounts', accounts(1))}, '/assignment/roles': {'roleList': [{'roleName': r, 'accountId': '1'} for r in roles]}}.get(path, {})
        status = 200
        if path == '/assignment/accounts' and g.get('paged'):
            k = int((re.search(r'next_token=(\d+)', query) or [0, 0])[1]); out = {'accountList': accounts(9)[k * 4:k * 4 + 4], **({'nextToken': str(k + 1)} if k < 2 else {})}
        if g.get('deny') == path: status, out = 401, {'message': 'Session token not found or invalid'}
        if g.get('fail') == path: status, out = 400, {'message': 'No.'}
        if path == '/v1/token': out = signed(g.get('lives'))
        data = SESSION.encode() if path == '/' else json.dumps(out).encode()
        self.send_response(status)
        if status != 200: self.send_header('x-amzn-ErrorType', 'UnauthorizedException' if status == 401 else 'InvalidRequestException')
        self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
    do_GET = do_POST = any
    def log_message(self, *a): pass


def picture(screen):
    """Every row as runs of characters that look alike. How a blank would be written doesn't show."""
    rows = []
    for y in range(screen.lines):
        runs = []
        for x in range(screen.columns):
            c = screen.buffer[y][x]
            front, back = (c.bg, c.fg) if c.reverse else (c.fg, c.bg)  # The same to the eye.
            look = (None if c.data == ' ' and not c.underscore else front, back, c.data != ' ' and c.bold, c.underscore)
            if c.data == ' ' and look[1:] == ('default', False, False): look = None
            if runs and runs[-1][1] == look: runs[-1][0] += c.data
            else: runs.append([c.data, look])
        while runs and runs[-1][1] is None: runs.pop()
        for r in runs: r[0] = re.sub('(?<=c3RhdGU9).*', lambda m: '*' * len(m[0]), r[0])  # The code, which has the state.
        rows.append(runs)
    return rows, (screen.cursor.x, screen.cursor.y)


def run(program, case, home, quiet):
    """The screen after the start and after every key, the end, the files, and the requests."""
    words, keys, given = case
    os.makedirs(home + '/.aws')
    for name in given.get('folders', ()): os.makedirs(home + '/' + name)
    open(home + '/browser', 'w').write(BROWSER); os.chmod(home + '/browser', 0o755)
    if given.get('credentials'): open(home + '/.aws/credentials', 'w').write(given['credentials']); os.chmod(home + '/.aws/credentials', 0o600)
    if given.get('config'): open(home + '/.aws/config', 'w').write(given['config'])
    if 'fill' in given: given['fill'](home)
    stub = given.get('stub', Stub)(given); rows, cols = given.get('size', (30, 100))
    env = {'HOME': home, 'BAWS_FALLBACK': 'off', 'PATH': os.environ['PATH'], 'TERM': 'xterm-256color', 'LANG': 'C.UTF-8', 'AWS_EC2_METADATA_DISABLED': 'true', 'AWS_ENDPOINT_URL': f'http://127.0.0.1:{stub.server_port}', 'BROWSER': home + '/browser' if given.get('agrees') else 'true', **{k: v(home, stub) if callable(v) else v for k, v in given.get('env', {}).items()}}
    screen = pyte.Screen(cols, rows); stream = pyte.ByteStream(screen); stream.feed(b'above\r\n' * given.get('above', 0))
    ours, theirs = pty.openpty(); fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))
    p = subprocess.Popen([program, *words], stdin=theirs, stdout=theirs, stderr=theirs, env=env, cwd=home, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0)); os.close(theirs)
    shots, seen = [], [b'']
    def pump(first):
        """Takes what comes until nothing new came for a while. The reference draws some prompts again and again."""
        end = time.time() + first; was = None
        while (left := end - time.time()) > 0:
            if not select.select([ours], [], [], left)[0]: return
            try: data = os.read(ours, 65536)
            except OSError: return
            if not data: return
            seen[0] += data; data = re.sub(*CHANCE, data)
            *asks, rest = data.split(b'\x1b[6n')
            for part in asks: stream.feed(part); os.write(ours, b'\x1b[%d;%dR' % (screen.cursor.y + 1, screen.cursor.x + 1))
            stream.feed(rest)
            if (now := picture(screen)) != was: was, end = now, time.time() + quiet
    pump(15); shots.append(('start', picture(screen)))
    for k in keys:
        if p.poll() is not None: break
        if callable(k): k = k(seen[0].decode(errors='replace')) + '\r'; shown = 'the code'
        else: shown = k
        try: os.write(ours, k.encode())
        except OSError: pass  # It has just ended, and a Mac says so.
        pump(max(quiet, .8)); shots.append((shown, picture(screen)))
    if given.get('stays'): status = p.poll(); p.kill()
    else:
        try: status = p.wait(10)
        except subprocess.TimeoutExpired: p.kill(); status = 'hangs'
    pump(.1); shots.append(('end', picture(screen))); p.wait(); os.close(ours); stub.shutdown(); stub.server_close()
    files = given['look'](home) if 'look' in given else {}
    for d, _, names in os.walk(home + '/.aws') if 'look' not in given else ():
        for n in names:
            if n.startswith('session.db'): continue  # What the reference counts its sessions in.
            text = open(os.path.join(d, n), errors='backslashreplace').read()
            files[os.path.relpath(os.path.join(d, n), home)] = re.sub(r'"(expiresAt|registrationExpiresAt)": "[^"]*"', r'"\1": *', re.sub(r'"dpopKey": "[^"]*"', '"dpopKey": *', text))
    return shots, status, files, stub.seen


def cases():
    session, sso = ['configure', 'sso-session'], ['configure', 'sso', '--use-device-code']
    both, all_three = MAIN + OTHER, MAIN + OTHER + MORE
    yield session, ['js', '\r', 'https://a.b/start', '\r', 'us-east-1', '\r', '\r'], {}
    yield session, ['js\r', 'https://a.b/start\r', 'us-east-1\r', '\r'], {'config': both}
    yield session, ['js\rhttps://a.b/start\rus-east-1\r\r'], {'config': both}
    yield session, ['m', 'a', 'i', 'n', '\r', '\r', '\r', '\r'], {'config': both}
    yield session, ['m', '\t', '\t', '\t', '\t', STAB, UP, '\r', '\r', '\r', '\r'], {'config': all_three}
    yield session, ['\t', '\t', '\r', '\r', '\r', ',c', '\r'], {'config': all_three}
    yield session, ['\t', DOWN, DOWN, 'x', '\x7f', '\x7f', 'n', '\x07', '\x03'], {'config': all_three}
    yield session, ['\r', 'a', '\x7f', '\r', LEFT, 'b\r', 'nope\r', '\x7f', '\x15', '\r', 'ftp://x y\r', '\x03'], {}
    yield session, ['new\r', 'https://a.b\r', '\r', 'u', 's', '-', '\t', '\t', *[DOWN] * 5, *[UP] * 7, '\r', 's', '\t', '\r'], {'config': both}
    yield session, ['new\r', 'https://a.b\r', 'e', '\t', *['\t'] * 19, 'z', '\x03'], {'size': (24, 80)}
    yield session, ['new\r', 'https://a.b\r', 'us-east-1\r', 'a b', '\r', '\x17\x17', 'aaa, ', 'b', '\t', '\r'], {'config': all_three}
    yield session, ['new\r', 'https://a.b\r', 'us-east-1\r', 'c', '\t', '\t', ',', 'a', ' ', '\t', '\r'], {'config': all_three}
    for above in (5, 20, 29, 40): yield session, ['m', '\t', '\r', '\x15', 'h', '\t', '\r', 'us', '\t', '\r', '\r'], {'config': both, 'above': above}
    for size in ((24, 80), (14, 50), (50, 200)): yield session, ['ma', '\t', '\r', '\r', '\x01', 'e', '\t', '\r', 's', '\t', '\r'], {'config': all_three, 'size': size, 'above': 3}
    yield session, ['one two  three.four', '\x1bb', '\x1bb', '\x1bb', '\x1bf', '\x1bf', '\x1bd', '\x1bd', '\x1b\x7f', '\x01', '\x0b', '\x19', '\x19', '\x1f', '\x1f', '\x03'], {}
    yield session, ['abc def', '\x14', LEFT, LEFT, '\x14', '\x1bu', HOME, '\x1bc', '\x1bl', '\x02', '\x06', '\x05', '\x01', '\x04', DEL, END, DEL, '\x08', '\x03'], {}
    yield session, ['a  b c', '\x1b[1;5D', '\x1b[1;5D', '\x1b[1;5C', '\x1b[1;3D', '\x1b[1;3C', '\x1b\\', '\x17', '\x1b[3;5~', '\x15', '\x04'], {}
    yield session, ['\x04'], {}
    yield session, ['\x03'], {'config': both}
    yield session, ['ab', '\x1b', 'c', '\x1b[200~x y\x1b[201~', '\x1b[5~', '\x1bOH', 'é東', '\x7f', '\x0c', 'q', '\x03'], {}
    yield session, ['x' * 95, 'y', LEFT, 'z', *['\x7f'] * 3, 'w' * 130, HOME, '\t', END, '\r', '\x03'], {}
    yield session, [' ', 'm', '\t', '\t', '\r', '\r', '\r', '\r'], {'config': all_three}
    yield session, ['a name\r', 'https://a.b\r', 'us-east-1\r', 'one,two,,three\r'], {'config': '[default]\nregion = us-east-1\n'}
    yield session, ['\x1b/', '\x1b/', '\x1b*', '\x03'], {'config': both}
    yield session, ['m', '\x1b*', '\x03'], {'config': both}
    yield session, ['ma', '\x1bOA', LEFT, 'x', '\x03'], {'config': both}

    yield sso, ['main\r', DOWN, DOWN, '\r', '\r', '\r', '\r'], {'config': both, 'accounts': accounts(3)}
    yield sso, ['main\r', DOWN, UP, UP, 'x', '\r', DOWN, '\r', 'us-west-2\r', 'j', '\t', '\r', 'mine\r'], {'config': both, 'accounts': accounts(3), 'roles': ['Admin', 'Read Only', 'X']}
    yield sso, ['main\r', *[DOWN] * 13, *[UP] * 4, '\r', '\r', 'y', '\t', '\t', '\t', '\r', '\r'], {'config': both, 'accounts': accounts(23)}
    yield sso, ['main\r', *[DOWN] * 8, UP, '\r', '\r', '\r', '\r'], {'config': both, 'paged': True, 'size': (24, 80)}
    yield sso, ['main\r', DOWN, DOWN, DOWN, '\r', '\r', '\r', '\r'], {'config': both, 'accounts': ODD, 'size': (24, 80)}
    yield sso, ['main\r', DOWN, '\x03'], {'config': both, 'accounts': accounts(3), 'above': 28}
    yield sso, ['main\r', DOWN, DOWN, '\r', '\r', 'text\r', 'default\r'], {'config': both, 'accounts': accounts(12), 'above': 28}
    yield sso, ['main\r', '\r', '\r', '\r'], {'config': both}
    yield sso + ['--profile', 'mine'], ['main\r', 'us-east-1\r', 'json\r'], {'config': both}
    yield sso + ['--profile', 'new'], ['\r', '\r', '\r'], {'config': NEW + both}
    yield sso + ['--profile', 'new'], ['fresh\r', '\r', '\r', '\r', '\r', '\r'], {'config': NEW + OLD + both}
    yield sso + ['--profile', 'old'], ['\r', '\r', '\r', '\r', '\r'], {'config': OLD + both}
    yield sso + ['--profile', 'old'], ['fresh', '\r', '\r', '\r', '\r', '\r', '\r'], {'config': OLD + both}
    yield sso, ['\r', '\r'], {'config': OLD + both, 'env': {'AWS_PROFILE': 'old'}, 'stays': 1}
    yield sso, ['\r', 'https://a.b\r', 'us-east-1\r', '\r', '\r', '\r'], {}
    yield sso, ['js\r', 'https://a.b\r', 'us-east-1\r', '\r', '\r', '\r', '\r'], {}
    yield sso + ['--no-browser'], ['js\r', 'https://a.b\r', 'us-east-1\r', 'x,y\r', '\r', '\r', 'p q\r'], {}
    yield sso, ['main-2\r'], {'config': all_three}
    for path in ('/assignment/accounts', '/assignment/roles'):
        yield sso, ['main\r', '\r', '\r', '\r', 'named\r'], {'config': both, 'deny': path}
        yield sso, ['main\r'], {'config': both, 'fail': path}
    yield sso, ['main\r'], {'config': both, 'accounts': []}
    yield sso, ['main\r'], {'config': both, 'roles': []}
    yield sso, ['main\r', '\x03'], {'config': both}
    yield from sign_ins()
    yield from plain_configure()


WIDE = 40, 200
def sign_ins():
    at, HAS = ['--region', 'us-east-1'], '[default]\nlogin_session = arn:other\nregion = eu-west-1\n'
    REGION, away = '[default]\nregion = eu-west-1\n', '[profile p]\nregion = eu-west-1\n'
    for word in 'login', 'signup':
        here, far = [word], [word, '--remote']
        if word == 'login': yield here, ['eu-w', '\t', '\t', '\t', '\r'], {'agrees': 1}
        asks = word == 'login'  # The other one never asks for a region, and has ended by then.
        yield far + at, [code, '\r'][:1 + asks], {'size': WIDE}
        yield far + at, [code, 'eu-we', '\t', '\r'][:1 + 3 * asks], {'size': WIDE, 'lives': 'ap-south-1'}
        for key in '\x03', '\x04': yield far + at, [code, key][:1 + asks], {'size': WIDE}; yield far + at, [key], {}; yield here + at, [key], {}; yield here, [key], {}; yield here, [key], {'config': HAS, 'agrees': 1}; yield here, [key], {'config': REGION, 'agrees': 1, 'lives': 'eu-west-2'}
        for typed in 'y', 'n', 'Yes', 'x\rNO': yield here, [typed, '\r'], {'config': REGION, 'agrees': 1, 'lives': 'eu-west-2'}; yield here, [typed, '\r'], {'config': HAS, 'agrees': 1}
        yield here, ['y\r', 'y\r'], {'config': HAS, 'agrees': 1, 'lives': 'us-gov-west-1'}
        yield here, ['\r', 'y\r'], {'agrees': 1, 'lives': 'eu-west-2'}; yield here, ['\r', 'n\r'], {'agrees': 1, 'lives': 'eu-west-2'}; yield here + ['--profile', 'p'], ['y\r'], {'config': away, 'agrees': 1, 'lives': 'us-east-1'}
        yield far + at, ['abc', '\x7f\x7f', 'é東', '\x7f', '\x15', '\r'], {'edits': 1}; yield far + at, ['ab\x04', '\r'], {}; yield far + at, [lambda seen: code(seen, 'other')], {'size': WIDE}; yield far + at, [lambda seen: 'x' * LONG + ' '], {}
        yield far + at, ['one two', '\x17', LEFT, '\t', '\x01', '\r'], {'edits': 1}
        yield far + at + ['--profile', 'some one'], [code, '\r'][:1 + asks], {'size': WIDE}
        for typed in ('n\r',), ('never\r',), ('what\r', 'N', '\r'): yield here + at, ['\r', *typed], {'agrees': 1, 'folders': ['.claude']}
        yield here + ['--region', 'cn-north-1'], ['\r'], {'agrees': 1, 'folders': ['.claude']}; yield here, [], {'config': REGION, 'agrees': 1, 'folders': ['.claude']}


def plain_configure():
    c, keys, mfa = ['configure'], '[default]\naws_access_key_id = AKIAOLD0000000000000\naws_secret_access_key = oldsecret\n', ['configure', 'mfa-login']
    yield c, ['AKIANEW\r', 'sec ret\r', 'eu-w', '\t', '\t', '\r', 'json\r'], {}
    yield c, ['ASIANEW\r', 'x\r', 'tok/en=\r', '\r', '\r'], {}
    yield c, ['\r', '\r', '\r', '\r', '\r'], {'credentials': keys + 'aws_session_token = oldtoken\n', 'config': '[default]\nregion = nowhere\n'}
    yield c, ['AKIA2\r', 's\r', '\r', '\r', '\r'], {'credentials': keys + 'aws_session_token = oldtoken\n'}
    yield c, ['\r', '\r', 'nowhere\r', 'text\r'], {'credentials': keys}
    yield c + ['--profile', 'a b'], ['\r', '\r', 'us-east-1\r', 'yaml\r'], {'credentials': keys}
    yield c, ['one two', 'x\r', '\x1b[A', '\r', '\x03'], {}; yield c, ['é東', '\x7f', '\r', 'q' * 120, '\x7f\x7f', '\r', '\r', '\r'], {'edits': 1}; yield c, ['abc def', '\x01', 'x', '\x05', 'y', LEFT, LEFT, 'z', '\x0b', '\r', UP, '1\r', '\r', '\r'], {'edits': 1}
    for n in range(4): yield c, [*['x\r'] * n, '\x03'], {}; yield c, [*['x\r'] * n, '\x04'], {}
    for typed in ('n\r',), ('never\r',): yield c, ['a\r', 'b\r', 'us-east-1\r', '\r', *typed], {'folders': ['.claude', '.codex']}
    yield mfa, ['AKIA\r', 'secret\r', 'arn:aws:iam::123456789012:mfa/dev\r', '123456\r', '\r'], {'config': '[default]\nregion = eu-west-1\n'}
    yield mfa, ['arn:aws:iam::123456789012:mfa/dev\r', '123456\r', 'mine\r'], {'config': '[default]\nregion = eu-west-1\n', 'credentials': keys}
    for key in '\x03', '\x04', '\r': yield mfa, [key], {}; yield mfa, ['arn:aws:iam::123456789012:mfa/dev\r', key], {'credentials': keys}


def piped(program, line, home):
    """The same without a terminal: what is typed comes from a pipe or a file."""
    words, typed, config, kind = line
    os.makedirs(home + '/.aws'); open(home + '/.aws/config', 'w').write(config); open(home + '/typed', 'w').write(typed)
    env = {'HOME': home, 'BAWS_FALLBACK': 'off', 'PATH': os.environ['PATH'], 'TERM': 'dumb', 'LANG': 'C.UTF-8', 'AWS_EC2_METADATA_DISABLED': 'true'}
    given = {'input': typed.encode()} if kind == 'pipe' else {'stdin': open(home + '/typed' if kind == 'file' else os.devnull, 'rb')}
    p = subprocess.run([program, *words], env=env, cwd=home, capture_output=True, timeout=60, **given)
    return p.returncode, p.stdout, p.stderr, open(home + '/.aws/config').read()


def pipes():
    session, sso = ['configure', 'sso-session'], ['configure', 'sso']
    for typed in ('js\nhttps://a.b/start\nus-east-1\n\n', 'js\nhttps:', 'js\nhttps:\n', '', 'main\n\n\n\n', 'x\x7fmain\n\r\n\n', '\x03', 'a\x03', '\x04', 'one two\x17\x15b\x1bbc\nhttps://a.b\n \n'): yield session, typed, MAIN, 'pipe'
    for words in (session, sso):
        for kind in ('file', 'nothing'): yield words, 'js\nhttps://a.b/start\nus-east-1\n\n', MAIN, kind


def show(shot):
    (rows, cursor) = shot
    lines = [''.join(t for t, _ in r) for r in rows]
    while lines and not lines[-1].strip(): lines.pop()
    return '\n'.join('    |' + l for l in lines) + f'\n    cursor {cursor}'


def differences(case, quiet):
    d = tempfile.mkdtemp(dir='/var/tmp')
    try:
        # The home has the same name for both, in rooms of their own.
        with concurrent.futures.ThreadPoolExecutor(2) as two: a, b = two.map(lambda x: run(x[0], case, f'{d}/{x[1]}', quiet), ((REFERENCE, 'a'), (OURS, 'b')))
    finally: shutil.rmtree(d)
    for (k, x), (_, y) in zip(a[0], b[0]):
        # Where a line is edited, the reference's `readline` draws over the question, which nobody wants.
        if x != y and not case[2].get('edits'):
            looks = [f'    row {i}: {r}\n      ours: {o}' for i, (r, o) in enumerate(zip(x[0], y[0])) if r != o][:4]
            return f'after {k!r}\n  reference:\n{show(x)}\n  ours:\n{show(y)}\n' + '\n'.join(looks), a
    for i, what in ((0, 'keys'), (1, 'status'), (2, 'files'), (3, 'requests')):
        x, y = (len(a[0]), len(b[0])) if i == 0 else (a[i], b[i])
        if x != y: return f'{what}\n  reference: {x}\n  ours:      {y}', a
    return None, a


def main():
    o = argparse.ArgumentParser(); o.add_argument('regex', nargs='?', default=''); o.add_argument('--jobs', type=int, default=2 * (os.cpu_count() or 4)); o.add_argument('--show', action='store_true')
    o = o.parse_args()
    part, of = map(int, os.environ.get('PART', '0/1').split('/'))
    todo = [c for c in cases() if re.search(o.regex, re.sub(r' at 0x\w+', '', repr(c)))][part::of]
    def check(case):
        wrong, seen = differences(case, .35)
        # A machine with much to do is slow, not wrong.
        return (case, *(differences(case, 1.2) if wrong else (wrong, seen)))
    def check_pipe(line):
        d = tempfile.mkdtemp(dir='/var/tmp')
        try: return line, piped(REFERENCE, line, d + '/a'), piped(OURS, line, d + '/b')
        finally: shutil.rmtree(d)
    bad = screens = 0
    plain = [c for c in pipes() if re.search(o.regex, repr(c))][part::of]
    with concurrent.futures.ThreadPoolExecutor(o.jobs) as pool:
        for line, a, b in pool.map(check_pipe, plain):
            if a != b: bad += 1; print('#', *line[0], repr(line[1]), line[3], '\n  reference:', a, '\n  ours:     ', b, '\n')
        for case, wrong, seen in pool.map(check, todo):
            screens += len(seen[0])
            if o.show: print('#', *case[0], case[1]); [print(repr(k), '\n' + show(s)) for k, s in seen[0]]; print(seen[1:])
            if wrong: bad += 1; print('#', *case[0], case[1], {k: v for k, v in case[2].items() if k != 'config'}, '\n ', wrong, '\n')
    todo += plain
    print(f'{len(todo)} commands with {screens} screens, {len(todo) - bad} the same, {bad} different')
    sys.exit(bool(bad))


if __name__ == '__main__': main()
