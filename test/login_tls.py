"""Sign-ins at the names that AWS really has: company start URLs that lead elsewhere, and the region that `aws login` keeps.

    gen/py test/login_tls.py [REGEX]

Everything goes by a proxy to a server here, in a network that nobody else is in.
"""
import sys, tls
from tls import *
import base64, concurrent.futures, shlex
from commands import answer
from sso import BROWSER, REGISTERED, TOKEN, DEVICE, tidy

HOSTS = ['go.example', 'elsewhere.example'] + [f'{s}.{r}.amazonaws.com' for s in ('oidc', 'sts', 'portal.sso') for r in ('us-east-1', 'us-west-2', 'eu-west-1')] + ['*.signin.aws.amazon.com', 'signin.aws.amazon.com', '*.signin.aws']
WHO = 'arn:aws:iam::123456789012:user/me'
GOT = {'accessToken': {'accessKeyId': 'AKIAEXAMPLE', 'secretAccessKey': 'x', 'sessionToken': 't'}, 'tokenType': 'x', 'expiresIn': 900, 'refreshToken': 'new', 'idToken': 'a.%s.c' % base64.urlsafe_b64encode(json.dumps({'sub': WHO}).encode()).decode().rstrip('=')}


def make_certificate():
    tool = os.environ.get('OPENSSL') or shutil.which('openssl')
    def run(*a): subprocess.run([tool, *a], cwd=D, check=True, capture_output=True)
    ec = ['-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes']
    run('req', '-x509', *ec, '-keyout', 'ca.key', '-out', 'ca.pem', '-days', '30', '-subj', '/CN=TestCA', '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
    run('req', *ec, '-keyout', 'good.key', '-out', 'good.csr', '-subj', '/CN=good')
    open(D + '/good.ext', 'w').write('subjectAltName=' + ','.join('DNS:' + h for h in HOSTS) + '\nextendedKeyUsage=serverAuth\nkeyUsage=digitalSignature\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\nbasicConstraints=CA:FALSE\n')
    run('x509', '-req', '-in', 'good.csr', '-CA', 'ca.pem', '-CAkey', 'ca.key', '-CAcreateserial', '-days', '30', '-extfile', 'good.ext', '-out', 'good.pem')


def room(leads):
    """A server, and a proxy that leads to it, with what they saw. `leads` is what `go.example` answers to HEAD and GET."""
    seen = []
    class All(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def any(self):
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0)); host = self.headers['Host']
            kind = {k: v for k, v in self.headers.items() if k.lower() in ('accept-encoding', 'content-type', 'accept')}
            scope = re.sub(r'/\d{8}/', '/DAY/', (re.search(r'Credential=[^,]*', self.headers.get('Authorization', '')) or [''])[0])
            seen.append((self.command, host, self.path, tidy(body), kind, scope, 'DPoP' in self.headers))
            if host.endswith('.example'):
                status, more = leads.get(self.command, leads['HEAD']); out = status, more, b''
            elif self.path == '/client/register': out = answer(REGISTERED)
            elif self.path == '/device_authorization': out = answer(DEVICE)
            elif self.path == '/token': out = answer(TOKEN)
            elif self.path == '/v1/token': out = answer(GOT)
            else: out = 200, {'Content-Type': 'text/xml'}, b'<GetCallerIdentityResponse><GetCallerIdentityResult><Arn>me</Arn></GetCallerIdentityResult></GetCallerIdentityResponse>'
            self.send_response(out[0])
            for k, v in out[1].items(): self.send_header(k, v)
            self.send_header('Content-Length', str(len(out[2]))); self.end_headers()
            if self.command != 'HEAD': self.wfile.write(out[2])
        do_GET = do_POST = do_HEAD = any
        def log_message(self, *a): pass
    to = serve(All, 'good')
    class Way(http.server.BaseHTTPRequestHandler):
        def do_CONNECT(self):
            up = socket.create_connection(('127.0.0.1', to)); self.send_response(200); self.end_headers()
            while True:
                ready = select.select([self.connection, up], [], [], 5)[0]
                if not ready: return
                for x in ready:
                    data = x.recv(65536)
                    if not data: return
                    (up if x is self.connection else self.connection).sendall(data)
        def log_message(self, *a): pass
    return serve(Way), seen


def cases():
    def start(url, place='eu-west-1'):
        at = f'sso_start_url = {url}\n' + (f'sso_region = {place}\n' if place else '')
        return f'[default]\nregion = us-east-1\n[profile old]\nregion = us-east-1\nsso_account_id = 1\nsso_role_name = r\n{at}[sso-session s]\n{at}'
    to = lambda url, status=302: {'HEAD': (status, {'Location': url})}
    one, two, three = 'https://d-1.awsapps.com/start', 'https://ssoins-1.portal.us-west-2.app.aws/start/', 'https://ssoins-1.us-west-2.portal.amazonaws.com/a/?q=1#f'
    go = 'https://go.example/sso'
    lines = 'sso login --sso-session s', 'sso login --profile old', 'sso login --sso-session s --use-device-code'
    for url in (one, two, three):
        for line in lines:
            for place in ('eu-west-1', 'us-west-2', ''): yield line, start(go, place), to(url), {}
    for leads in (*[to(one, n) for n in (301, 303, 307, 308, 300, 200, 404, 500)], {'HEAD': (302, {})}, *[to(u) for u in ('/there', 'there', '//d-1.awsapps.com/x', 'http://d-1.awsapps.com/start', 'https://elsewhere.example:444/a/', 'https://D-1.AWSAPPS.COM:443/start//', 'https://evilawsapps.com', 'https://awsapps.com.', '')],
                  *[{'HEAD': (n, {}), 'GET': (302, {'Location': two})} for n in (405, 501)], {'HEAD': (405, {}), 'GET': (405, {})}): yield lines[0], start(go), leads, {}
    for url in ('http://go.example/', 'go.example', 'https:///x', 'HTTPS://GO.example', two): yield lines[0], start(url), to(one), {}; yield lines[1], start(url, ''), to(one), {}

    plain, none = '[default]\nregion = us-west-2\n', {'HEAD': (404, {})}
    for line in ('login', 'login --region eu-west-1', 'signup', 'signup --region eu-west-1', 'login --profile p --region us-east-1'): yield line, plain, none, {}
    yield 'login', plain + '[profile p]\nservices = x\n[services x]\nsignin =\n  endpoint_url = https://eu-west-1.signin.aws.amazon.com\n', none, {'AWS_PROFILE': 'p', 'AWS_REGION': 'us-east-1'}
    yield 'login', plain, none, {'AWS_ENDPOINT_URL_SIGNIN': 'https://eu-west-1.signin.aws.amazon.com'}; yield 'login', plain, none, {'AWS_ENDPOINT_URL_SIGNIN': 'https://eu-west-1.signin.aws.amazon.com', 'AWS_IGNORE_CONFIGURED_ENDPOINT_URLS': 'true'}
    yield 'login', plain, none, {'AWS_ENDPOINT_URL_STS': 'https://sts.us-east-1.amazonaws.com'}
    for region in ('eu-west-1', ''): yield 'sts get-caller-identity', plain + f'login_session = {WHO}\n', none, {'KEPT': region}
    yield 'sts get-caller-identity --endpoint-url https://sts.us-east-1.amazonaws.com', plain + f'login_session = {WHO}\n', none, {'KEPT': 'eu-west-1'}


def run(program, case, home):
    line, config, leads, env = case; env = dict(env)
    os.makedirs(home + '/.aws/login/cache'); open(home + '/.aws/config', 'w').write(config)
    open(home + '/browser', 'w').write(BROWSER); os.chmod(home + '/browser', 0o755)
    if (region := env.pop('KEPT', None)) is not None:
        import hashlib, login
        open(f'{home}/.aws/login/cache/{hashlib.sha256(WHO.encode()).hexdigest()}.json', 'w').write(login.kept(signInRegion=region)[1].decode())
    way, seen = room(leads)
    p = subprocess.run([program, *shlex.split(line)], cwd=home, capture_output=True, timeout=60, stdin=subprocess.DEVNULL, env={'PATH': os.environ['PATH'], 'BAWS_FALLBACK': 'off', 'HOME': home, 'AWS_CA_BUNDLE': D + '/ca.pem', 'SSL_CERT_FILE': D + '/ca.pem', 'HTTPS_PROXY': f'http://127.0.0.1:{way}', 'BROWSER': home + '/browser', 'AWS_EC2_METADATA_DISABLED': 'true', **env})
    until = time.time() + 5
    while os.path.exists(home + '/busy') and time.time() < until: time.sleep(.01)
    left = {}
    for at, _, names in os.walk(home + '/.aws'):
        for n in names:
            if not n.startswith('session.db'): left[os.path.relpath(at + '/' + n, home)] = re.sub(rb'"dpopKey": "[^"]*"', b'KEY', tidy(open(at + '/' + n, 'rb').read()))
    return p.returncode, tidy(p.stdout), tidy(p.stderr).replace(home.encode(), b'HOME'), seen, left


def main():
    make_certificate()
    todo = [c for c in cases() if re.search(sys.argv[1] if len(sys.argv) > 1 else '', repr(c))]
    def both(i): return [run(program, todo[i], f'{D}/{i}{side}') for side, program in (('a', REFERENCE), ('b', OURS))]
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool: done = list(pool.map(both, range(len(todo))))
    bad = 0
    for c, (a, b) in zip(todo, done):
        if a == b: continue
        bad += 1; print('#', c[0], c[2], c[3], repr(c[1][-120:]))
        for what, x, y in zip(('exit code', 'stdout', 'stderr', 'requests', 'files'), a, b):
            if x != y: print(f'  {what}\n    reference: {repr(x)[:1200]}\n    ours:      {repr(y)[:1200]}')
    shutil.rmtree(D)
    print(f'{len(todo)} commands, {len(todo) - bad} the same, {bad} different')
    sys.exit(bool(bad))


if __name__ == '__main__': main()
