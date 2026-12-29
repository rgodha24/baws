"""`agent-registry` and its sign-in, compared as `agents.py` does, with an identity provider and a storage that are asked over TLS.

    gen/py test/registry.py [--show N] [--jobs N] [REGEX]     needs `openssl`
"""
import agents
from agents import *
import ssl, urllib.parse

CERTS = tempfile.mkdtemp(dir='/var/tmp')
REG, ARN = 'registry0001', 'arn:aws:agent-registry:us-east-1:123456789012:registry/registry0001'
AWS_REG, IDP, POOL = 'https://agent-registry.us-east-1.api.aws', 'https://idp.example.com/t', 'https://cognito-idp.us-east-1.amazonaws.com/us-east-1_Pool1'
S3 = 'https://skills.s3.us-east-1.amazonaws.com'


def certificates():
    def run(*a): subprocess.run([os.environ.get('OPENSSL') or shutil.which('openssl'), *a], cwd=CERTS, check=True, capture_output=True)
    key = ['-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes']
    run('req', '-x509', *key, '-keyout', 'ca.key', '-out', 'ca.pem', '-days', '30', '-subj', '/CN=TestCA', '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
    run('req', *key, '-keyout', 'good.key', '-out', 'good.csr', '-subj', '/CN=good')
    open(CERTS + '/ext', 'w').write('subjectAltName=' + ','.join('DNS:' + h for h in ('*.example.com', '*.amazonaws.com', '*.us-east-1.amazonaws.com', '*.s3.us-east-1.amazonaws.com', '*.us-east-1.api.aws', '*.cn-north-1.amazonaws.com.cn')) + '\nkeyUsage=digitalSignature\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n')
    run('x509', '-req', '-in', 'good.csr', '-CA', 'ca.pem', '-CAkey', 'ca.key', '-CAcreateserial', '-days', '30', '-extfile', 'ext', '-out', 'good.pem')


class Tunnel(http.server.BaseHTTPRequestHandler):
    """A proxy that is itself every host behind it."""
    protocol_version = 'HTTP/1.1'
    host = None
    def do_CONNECT(self):
        if 'refused' in self.path: self.send_error(502); return
        self.send_response_only(200); self.end_headers()
        self.host = self.path.removesuffix(':443')
        self.connection = self.server.tls.wrap_socket(self.connection, server_side=True)
        self.rfile, self.wfile = self.connection.makefile('rb'), self.connection.makefile('wb', 0)
    def any(self):
        stub = self.server.stub; body = self.rfile.read(int(self.headers.get('Content-Length') or 0)); url = f'https://{self.host}{self.path}'
        stub.seen.append((self.command, url, sorted(self.headers.items(), key=lambda h: h[0].lower()), body))  # `urllib` has an order of its own.
        status, headers, out = stub.answers(self.command, url, self.headers, body)
        if status == 0: self.close_connection = True; return
        self.send_response_only(status)
        for k, v in headers.items(): self.send_header(k, v)
        self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)
    do_GET = do_POST = any
    def log_message(self, *a): pass


def tunnel(stub):
    """A proxy that answers for every host over TLS as `stub` says."""
    class Server(http.server.ThreadingHTTPServer):
        daemon_threads = True
        def handle_error(self, *a): pass
    s = Server(('127.0.0.1', 0), Tunnel); s.stub = stub
    s.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); s.tls.load_cert_chain(CERTS + '/good.pem', CERTS + '/good.key')
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def begin():
    """What each process has of its own: a proxy, and a port for the browser to come back to."""
    import awscli.customizations.agentregistry.cache as kept_at
    kept_at.CACHE_DIR = HOME + '/.aws/agent-registry/cache'  # It asks for the home when it is loaded, which is another one here.
    agents.one.stub = Stub()
    s = tunnel(agents.one.stub)
    with socket.create_server(('127.0.0.1', 0)) as x: port = x.getsockname()[1]
    MINE.update(HTTPS_PROXY=f'http://127.0.0.1:{s.server_port}', AWS_CA_BUNDLE=CERTS + '/ca.pem', AWS_AGENT_REGISTRY_CALLBACK_PORT=str(port), BROWSER=HOME + '/work/browser', PATH=os.environ['PATH'], LC_ALL='C.UTF-8')
    NUMBERS[:] = [(re.compile(rb'(?<=state=)[\w-]{32}(?![\w-])'), b'STATE'), (re.compile(rb'(?<=code_challenge=)[\w-]{43}(?!\w)'), b'CHALLENGE'), (re.compile(rb'(?<=code_verifier=)[\w-]{43}(?!\w)'), b'VERIFIER'),
                  (re.compile(rb'(?<=127\.0\.0\.1%%3A)%d|(?<=127\.0\.0\.1:)%d|(?<=:)%d(?=:127)' % (port, port, port)), b'PORT'),
                  (re.compile(rb'(?<="expiresAt": )1[789]\d{8}'), lambda m: b'%d MINUTES' % round((int(m[0]) - time.time()) / 60)), (re.compile(re.escape(CERTS.encode())), b'CERTS'),
                  (re.compile(rb'(?<=\.staging-)\w{8}|(?<=\.old-)\w{8}|(?<=/\.tmp-)\w{8}(?=\.json)'), b'N')]


# Does what a person does. `$HOW` says how it goes.
BROWSER = b'''#!/usr/bin/env python3
import os, sys, urllib.parse, urllib.request
open(os.environ['HOME'] + '/opened', 'a').write(sys.argv[1] + '\\n')
q = urllib.parse.parse_qs(urllib.parse.urlsplit(sys.argv[1]).query)
back, state, how = q['redirect_uri'][0], q['state'][0], os.environ.get('HOW', 'agree')
def go(url, **k):
    r = urllib.request.Request(url, **k)
    try: a = urllib.request.urlopen(r); open(os.environ['HOME'] + '/shown', 'ab').write(b'%d ' % a.status + a.read())
    except urllib.error.HTTPError as e: open(os.environ['HOME'] + '/shown', 'ab').write(b'%d %s\\n' % (e.code, e.read() if e.code < 500 else b''))  # The page of Python's own server.
if os.fork(): sys.exit()
if how == 'agree': go(back + '?code=the%2Bcode+1&state=' + state)
elif how == 'slow': go(back.replace('/oauth/callback', '/favicon.ico')); go(back + '?code=c'); go(back + '?code=&state=x'); go(back + '?x=1&state=' + state); go(back, method='POST', data=b'x'); go(back + '?x=1&state=' + state + '&code=c&code=d#f')
else: go(back + '?state=' + state + '&' + how)
'''
def script(p): open(p, 'wb').write(BROWSER); os.chmod(p, 0o755)


def jwt(**claims): return 'eyJhbGciOiJub25lIn0.' + base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=') + '.sig'
def rid(n): return 'rec%09d' % n
def listed(n, name, version='1.0', kind='SKILL', **more): return {'recordId': rid(n), 'name': name, 'description': f'does {name} é', 'recordType': kind, 'recordVersion': version, 'status': 'APPROVED', **more}
def front(name, more=''): return f'---\nname: {name}\ndescription: d\n---\n# Hi é\n{more}'
def held(n, name, zip=None, md=None, sha=None, url=None, **more):
    """A record with all there is of it."""
    out = {'recordId': rid(n), 'recordArn': f'{ARN}/record/{rid(n)}', 'name': name, 'recordType': 'SKILL', 'recordVersion': '1.0', **more}
    if zip is not None or url: out['artifact'] = {'sha256': sha if sha is not None else hashlib.sha256(zip or b'').hexdigest(), 'downloadUrl': url or f'{S3}/a/{rid(n)}.zip?X-Amz-Credential=c&X-Amz-Signature=s'}
    if md is not None: out['descriptors'] = {'agentSkillsDefinition': {'additionalData': {'skillMd': {'data': md} if isinstance(md, str) else md}}}
    return out
def archive(files, how=zipfile.ZIP_DEFLATED, modes={}):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', how) as z:
        for n, t in (files.items() if isinstance(files, dict) else files):
            i = zipfile.ZipInfo(n, (2024, 2, 29, 1, 2, 4)); i.external_attr = modes.get(n, 0) << 16
            with warnings.catch_warnings(): warnings.simplefilter('ignore'); z.writestr(i, t, how)
    return out.getvalue()
SKILL = archive({'SKILL.md': front('pdf-tool'), 'scripts/': '', 'scripts/run.sh': '#!/bin/sh\n', 'refs/deep/a.md': 'é' * 300}, modes={'scripts/run.sh': 0o100755, 'refs/deep/a.md': 0o106666})
PLAIN_LIST = [listed(1, 'org/pdf'), listed(2, 'text-only'), listed(3, 'other', kind='MCP'), listed(4, 'bare', version='2.1-b')]
DETAILS = [held(1, 'org/pdf', SKILL, front('pdf-tool')), held(2, 'text-only', md=front('text-only')), held(4, 'bare')]


def registry(records=PLAIN_LIST, details=DETAILS, over=(), pages=0, trust={}, about={}, token={}, issuer=IDP, zips={}):
    """The registry, who it trusts, and where its packages are. `over` has answers for URLs that match."""
    def answers(method, url, headers, body):
        for pattern, a in over:
            if re.search(pattern, url):
                a = a(url, body) if callable(a) else a
                status, out, *more = a if isinstance(a, tuple) else (200, a)
                kind = {**JSON, **(more[0] if more else {})}
                return status, kind, out if isinstance(out, bytes) else json.dumps(out).encode()
        if '/.well-known/oauth-protected-resource/' in url: return 200, JSON, json.dumps({'resource': 'r', 'authorization_servers': [issuer], **trust}).encode()
        if url.endswith('/.well-known/openid-configuration'): return 200, JSON, json.dumps({'issuer': issuer, 'authorization_endpoint': 'https://idp.example.com/authorize', 'token_endpoint': 'https://idp.example.com/token', 'revocation_endpoint': 'https://idp.example.com/revoke', 'scopes_supported': ['email', 'openid', 'offline_access', 'odd'], **about}).encode()
        if url.endswith('/token'): return 200, JSON, json.dumps({'access_token': jwt(sub='me', exp=4000000000), 'refresh_token': 'ref/resh+1', 'expires_in': 3600, 'token_type': 'Bearer', **token}).encode()
        if url.endswith('/revoke'): return 200, JSON, b''
        if url.endswith('/discoverable-records-list'):
            n = json.loads(body).get('nextToken'); at = int(n or 0)
            if pages: return 200, JSON, json.dumps({'registryRecords': records[at:at + pages], **({'nextToken': str(at + pages)} if at + pages < len(records) else {})}).encode()
            return 200, JSON, json.dumps({'registryRecords': records}).encode()
        if url.endswith('/discoverable-records-batch'):
            want = [x.rpartition('/')[2] for x in json.loads(body)['entries'][0]['recordIds']]
            found = [d for d in details if d['recordId'] in want]
            return 200, JSON, json.dumps({'registryRecords': found, 'errors': [{'registryId': REG, 'recordId': w, 'errorCode': 'RESOURCE_NOT_FOUND', 'message': f'No {w}'} for w in want if w not in [d['recordId'] for d in found]]}).encode()
        m = re.search(r'/a/(rec\d+)\.zip', url)
        if m: return 200, BYTES, zips.get(m[1]) or next(ZIPS[d['artifact']['sha256']] for d in details if d['recordId'] == m[1])
        return 404, JSON, b'{"message": "what"}'
    return answers


ZIPS = {}
def zipped(n, name, data, **k): ZIPS[hashlib.sha256(data).hexdigest()] = data; return held(n, name, data, **k)
zipped(1, 'org/pdf', SKILL)

def mark(record=1, registry=REG, endpoint='STUB', sha=None, **more): return {'registryId': registry, 'recordId': rid(record), 'endpoint': endpoint, 'sha256': sha or hashlib.sha256(SKILL).hexdigest(), **more}
def copy(root, name, m=None, md=True):
    def write(p): t = m if isinstance(m, bytes) else json.dumps(m or mark()).encode(); open(p, 'wb').write(t.replace(b'STUB', agents.one.stub.url.encode()))
    return ([(f'{root}/{name}/SKILL.md', b'old')] if md else [(f'{root}/{name}/x', b'')]) + [(f'{root}/{name}/.agent-registry-skill.json', write)]


def c(line, answers=None, files=(), env=None, region=None, safe=False):
    """Over TLS to where the registry is where `safe`, else to the stub."""
    return shlex.split('agent-registry ' + line) + (['--region', region] if region else []), answers or registry(), {**({'AWS_ENDPOINT_URL': ''} if safe else {}), **(env or {})}, [('work/browser', script)] + list(files)


def lists():
    line, us = f'list-skills --registry-id {REG}', '--region us-east-1'
    there = CLAUDE + folder('.cursor', '.agents/skills', '.codex')
    many = copy('.claude/skills', 'pdf-tool') + copy('.claude/skills', 'Other_Name', mark(2, content='skillMd')) + copy('.claude/skills', 'x1', mark(4, content='newer')) + copy('.agents/skills', 'pdf-tool')
    for files in ((), there, there + many): 
        for o in ('', '--output text', '--output table', '--output yaml', '--output yaml-stream', '--output off', "--query 'skills[].name'", "--query 'skills[0]' --output text"): yield c(f'{line} {us} {o}', files=files)
    odd = [copy('.claude/skills', 'a', mark(1, registry='registry0002')), copy('.claude/skills', 'a', mark(1, endpoint='http://other')), copy('.claude/skills', 'a', mark(1, endpoint='STUB/')), copy('.claude/skills', 'a', mark(1, endpoint='http://[x')), copy('.claude/skills', '-a'), copy('.claude/skills', '.a'),
           copy('.claude/skills', 'a b'), copy('.claude/skills', 'a', md=False), copy('.claude/skills', 'a', b'[]'), copy('.claude/skills', 'a', b'{'), copy('.claude/skills', 'a', b'{"registryId": 1}'), copy('.claude/skills', 'a', mark(1, content=5)), copy('.claude/skills', 'a', mark(1, pad='x' * 65536)), copy('.claude/skills', 'a' * 65),
           copy('real', 'a') + folder('.claude/skills') + link('.claude/skills/a', '../../real/a'), copy('real', 'a') + link('.claude/skills', '../real'), copy('.claude/skills', 'a') + shut('.claude/skills/a', 0), copy('.claude/skills', 'a') + shut('.claude/skills', 0)]
    for f in odd: yield c(f'{line} {us}', files=CLAUDE + f)
    for a in ('claude-code', 'CODEX', 'universal', 'gemini-cli', 'nope', "''"): yield c(f'{line} {us} --agent {a}', files=there + many)
    for r in (ARN, 'short', 'registry0001x0001', 'registry-001', ARN.replace('aws:', 'aws-cn:', 1), ARN.replace('aws:', 'aws-:', 1), ARN + 'x' * 9, ARN.replace('123456789012', '12'), ARN + '/record/x', "''", 'é' * 12, 'registry0001\n'): yield c(f'list-skills --registry-id {shlex.quote(r)} {us}')
    for x in ('', '--agent', '--bad', 'x'): yield c(f'list-skills {us} {x}')
    yield c('list-skills --registry-id ' + REG); yield c(line, env={'AWS_REGION': 'eu-west-1'}); yield c(line, env={'AWS_DEFAULT_REGION': 'eu-west-1'}); yield c(f'{line} --region bad_region'); yield c(f'{line} {us} --profile nope'); yield c(f'{line} {us}', env=KEYLESS); yield c(f'{line} {us} --no-sign-request', env=KEYLESS); yield c(f'{line} {us} --output nope')
    for x in ('SIGV4', 'sigv4', 'jwt', 'X'): yield c(f'{line} {us} --authorizer {x}')
    for n in (1, 2, 3): yield c(f'{line} {us}', registry(pages=n))
    yield c(f'{line} {us}', registry(over=[('list$', {'registryRecords': PLAIN_LIST[:1], 'nextToken': 'same'})])); yield c(f'{line} {us}', registry([listed(i, f's{i}') for i in range(1, 231)], [held(i, f's{i}', md=front(f's{i}')) for i in range(1, 231)], pages=100))
    for e in ((403, {'message': 'no é'}, {'x-amzn-ErrorType': 'AccessDeniedException'}), (401, {'message': 'who'}, {'x-amzn-ErrorType': 'UnauthorizedException'}), (404, {'message': 'none'}, {'x-amzn-ErrorType': 'ResourceNotFoundException'}), (500, {}), (400, b'x'), (0, b'')):
        yield c(f'{line} {us}', registry(over=[('list$', e)])); yield c(f'{line} {us}', registry(over=[('batch$', e)]))
    for r in ([], [listed(1, 'a\x1b[31mb\nc\t', description=' x\u202ey  ')], [{'recordType': 'SKILL'}], [{'recordType': 'SKILL', 'recordId': rid(1)}], [{'recordType': 'SKILL', 'name': 'n'}], [listed(1, 'a'), listed(1, 'a')]):
        for o in ('', '--output text', '--output table'): yield c(f'{line} {us} {o}', registry(r))
    long = '---\nname: a\n' + 'x: ' + 'y' * 102400 + '\n---\n'
    for md in FRONTS + [long, 'é' * 102401, 'a\0b']: yield c(f'{line} {us}', registry([listed(1, 'r')], [held(1, 'r', md=md)]))
    for md in ({}, {'data': ''}, {'data': ' \n'}, {'source': {'fromUrl': {'url': 'https://x.example.com/a'}}}): yield c(f'{line} {us}', registry([listed(1, 'r')], [held(1, 'r', md=md)]))
    for e in ('STUB/base', 'STUB/base/', 'STUB/?q=1', 'STUB/#f', 'STUB/a?', 'http://x y', 'nope'): yield c(f'{line} {us} --endpoint-url {shlex.quote(e)}'); yield c(f'{line} {us}', env={'AWS_ENDPOINT_URL': e})
    yield c(f'{line} {us}', safe=True)
    # The token of the environment goes along where the profile prefers that.
    for safe in (True, False):
        for t in ({}, {'AWS_BEARER_TOKEN_AGENT_REGISTRY': 'tok'}):
            for w in (f'{line} {us}', f'list-discoverable-registry-records --registry-id {REG} {us}', f'batch-get-discoverable-registry-record --entries registryId={REG},recordIds={rid(1)} {us}'): yield c(w, env={'AWS_AUTH_SCHEME_PREFERENCE': 'httpBearerAuth', **t}, safe=safe)


# What a SKILL.md can begin with.
FRONTS = ['', 'x', '---\n', '---\n---\n', '---\nname: a\n', '---\r\nname: a-b\r\n---\r\n', '\n---\nname: a\n---\n', '\ufeff---\nname: a\n---\n', '---\rname: a\r---\r', '--- \t\nname: a\n---  \nx', ' ---\nname: a\n---\n', '---\nnope: a\n---\n', '---\nname:\n---\n', '---\nname: ""\n---\n', '---\nname: ~\n---\n', '---\nname: 12\n---\n', '---\nname: 0x1F # c\n---\n', '---\nname: 1.50\n---\n',
          '---\nname: true\n---\n', '---\nname: Yes\n---\n', '---\nname: 2024-01-02\n---\n', '---\nname: [a]\n---\n', '---\nname: {a: b}\n---\n', '---\n- name\n---\n', '---\njust text\n---\n', "---\nname: 'q-r'\n---\n", '---\n"name": "q\\u0061"\n---\n', '---\nname: >\n  folded\n  text\n---\n', '---\nname: a\nname: b\n---\n', '---\nname: a\n x: b\n---\n', '---\nname: "a\n---\n', '---\n{"name": "json-one", "x": 1}\n---\n',
          '---\na: &x k\nname: *x\n---\n', '---\nname: *gone\n---\n', '---\nname: !!int 5\n---\n', '---\nname: A_b.C\n---\n', '---\nname: a--b\n---\n', '---\nname: ' + 'a' * 65 + '\n---\n', '---\nname: ../up\n---\n', '---\nname: "a\\tb"\n---\n', '---\nname: naïve\n---\n', '---\nname: a # c\nd: |\n  text\n  ---\n---\n', '---\nname: con\n---\n', '---\nname: a\t\n---\n', '---\nname: a\n...\nx: 1\n---\n', '---\n# c\n---\n']


def installs():
    us = '--region us-east-1'
    line = f'install-skill --registry-id {REG} --record-id {rid(1)} {us}'
    text = f'install-skill --registry-id {REG} --record-id {rid(2)} {us}'
    root, two = '.claude/skills', CLAUDE + folder('.cursor')
    yield c(line, files=CLAUDE); yield c(line, files=two + folder('.agents')); yield c(line); yield c(line + ' --target-directory out'); yield c(line + " --target-directory '~/new dir'"); yield c(line + ' --agent cursor', files=two); yield c(line + ' --agent codex', files=two); yield c(line + ' --agent cursor --target-directory x', files=two); yield c(line + ' --target-directory /proc/x')
    yield c(text, files=two); yield c(text + ' --target-directory out')
    for x in (f'--record-name org/pdf', '--record-name bare', '--record-name nope', '--record-name ORG/PDF', '--record-name other', '--record-name pdf-tool', f'--record-id {ARN}/record/{rid(1)}', f'--record-id x/record/{rid(1)}', f'--record-id {rid(9)}', f'--record-id {rid(4)}', '', f'--record-id {rid(1)} --record-name a', "--record-id ''", '--record-name "a\nb"'): yield c(f'install-skill --registry-id {REG} {us} {x}', files=CLAUDE)
    twins = [listed(1, 'twin'), listed(2, 'twin', version=''), listed(1, 'twin'), listed(3, 'twin', kind='MCP')]; yield c(f'install-skill --registry-id {REG} {us} --record-name twin', registry(twins), CLAUDE); yield c(f'install-skill --registry-id {REG} {us} --record-name twin', registry(twins[2:], pages=1), CLAUDE)
    for x in (ARN, 'bad', "''"): yield c(f'install-skill --registry-id {x} --record-id {rid(1)} {us}', files=CLAUDE)
    yield c(f'install-skill --registry-id {REG} --record-id {rid(1)}', files=CLAUDE); yield c(f'install-skill --record-id {rid(1)}', files=CLAUDE); yield c(line, files=CLAUDE, safe=True)
    # What is there already.
    old, new = hashlib.sha256(b'old').hexdigest(), hashlib.sha256(SKILL).hexdigest(); md = hashlib.sha256(front('text-only').encode()).hexdigest()
    was = [copy(root, 'pdf-tool'), copy(root, 'pdf-tool', mark(sha=old)), copy(root, 'pdf-tool', mark(sha='\x1b' * 20)), copy(root, 'pdf-tool', mark(sha=old, content='skillMd')), copy(root, 'pdf-tool', mark(content='future')), copy(root, 'Before', mark(sha=old)), copy(root, 'before', mark()), copy(root, 'before', mark(content='future')), copy(root, 'pdf-tool', mark(sha=old)) + copy(root, 'z_old', mark(sha=old)) + copy(root, 'a_old', mark(sha=old)), copy(root, 'pdf-tool') + copy(root, 'a_old', mark(sha=old)),
           copy(root, 'pdf-tool', mark(2)), copy(root, 'pdf-tool', mark(registry='registry0002')), copy(root, 'pdf-tool', mark(endpoint='https://e.example.com')), copy(root, 'pdf-tool', b'{}'), [(root + '/pdf-tool/SKILL.md', b'mine')], [(root + '/pdf-tool/x', b'mine')], [(root + '/pdf-tool', b'file')], folder('real/pdf-tool', root) + link(root + '/pdf-tool', '../../real/pdf-tool'), folder(root) + link(root + '/pdf-tool', 'gone'), folder(root) + link(root + '/pdf-tool', '../out'),
           folder('real') + link(root, '../real'), shut(root), shut('.claude'), copy(root, 'pdf-tool', mark(sha=old)) + shut(root), copy(root, 'pdf-tool', mark(sha=old)) + shut(root + '/pdf-tool'), copy(root, 'pdf-tool', mark(sha=old)) + [(root + '/pdf-tool/sub/f', b'')] + shut(root + '/pdf-tool/sub'), [(root, b'file')]]
    for f in was: yield c(line, files=CLAUDE + f); yield c(line + ' --force', files=CLAUDE + f)
    for f in (copy(root, 'text-only', mark(2, content='skillMd', sha=md)), copy(root, 'text-only', mark(2, content='skillMd', sha=old)), copy(root, 'text-only', mark(2, sha=old)), copy(root, 'other', mark(2, sha=old)), copy(root, 'text-only', mark(2, sha=old)) + copy(root, 'other', mark(2, content='skillMd', sha=md))): yield c(text, files=CLAUDE + f); yield c(text + ' --force', files=CLAUDE + f)
    yield c(line, files=two + copy(root, 'pdf-tool', mark(2))); yield c(line, files=two + copy(root, 'pdf-tool')); yield c(line + " --target-directory 'a b'", files=copy('work/a b', 'pdf_x', mark(sha=old)))
    # What the registry says.
    def one(d, **k): return registry(PLAIN_LIST, [d], **k)
    for d in (held(1, 'r', url='http://x.s3.us-east-1.amazonaws.com/a'), held(1, 'r', url='https://evil.example.com/a?b=c'), held(1, 'r', url='https://s3.us-west-2.amazonaws.com/a'), held(1, 'r', SKILL, sha='abc'), held(1, 'r', SKILL, sha='A' * 64), held(1, 'r', SKILL, sha='0' * 64), held(1, 'r', md={'source': {'fromUrl': {'url': 'https://x.example.com:444/a?b'}}}), held(1, 'r', md=' '), held(1, 'r', md='é' * 102401), held(1, 'r', md='a\0'), held(1, 'r'), held(1, '', SKILL), held(1, 'pdf-tool', SKILL), held(1, 'a\x1b]b', SKILL), {**held(1, 'r', SKILL), 'recordId': 'rec000000099'},
              held(1, 'r', SKILL, url='https://a.s3.us-east-1.amazonaws.com/a/rec000000001.zip?k=1'), held(1, 'r', SKILL, url='https://s3.amazonaws.com/a/rec000000001.zip'), held(1, 'r', SKILL, url='https://S3-us-east-1.amazonaws.com/a/rec000000001.zip'), held(1, 'r', SKILL, url='https://-a.s3.us-east-1.amazonaws.com/a/rec000000001.zip')): yield c(line, one(d), CLAUDE)
    for e in ((403, b'x'), (404, b''), (500, b''), (302, b'', {'Location': 'https://x.example.com/'}), (302, b''), (302, b'', {'Location': 'file:///x'}), (0, b''), (200, b''), (200, SKILL[:-5])): yield c(line, registry(over=[(r'\.zip', e)]), CLAUDE)
    for e in ((403, {'message': 'no'}, {'x-amzn-ErrorType': 'AccessDeniedException'}), {'registryRecords': [], 'errors': []}, {'registryRecords': [], 'errors': [{'errorCode': 'ACCESS_DENIED', 'message': 'a\x1b'}, {'message': None}]}): yield c(line, registry(over=[('batch$', e)]), CLAUDE)
    yield c(line, one(held(1, 'r', url='https://refused.s3.us-east-1.amazonaws.com/a'))); yield c(line, one(held(1, 'r', url='https://refused.s3.us-east-1.amazonaws.com/a')), CLAUDE); yield c(line, one(held(1, 'r', url='https://a.b.s3.us-east-1.amazonaws.com/a')), CLAUDE); yield c(line, files=CLAUDE, env={'AWS_CA_BUNDLE': '/none'}); yield c(line, files=CLAUDE, env={'AWS_CA_BUNDLE': ''})
    # Archives.
    md = front('pdf-tool')
    bad = [{'SKILL.md': md}, {'skill.md': md, 'a': ''}, {'top/SKILL.md': md, 'top/a/b': '1', 'top/': ''}, {'top/skill.md': md}, {'top/SKILL.md': md, 'x': ''}, {'top/a/SKILL.md': md}, {'SKILL.md': md, 'top/SKILL.md': md}, {'SKILL.md': md, 'a/b/SKILL.md': md}, {'Skill.md': md}, {'SKILL.md': md, 'skill.md': md}, {'a': ''}, {}, {'SKILL.md/': '', 'a': ''}, {'./SKILL.md': md, './a//b': '2'}, {'top\\SKILL.md': md, 'top\\a\\': 'x'},
           {'SKILL.md': md, '../x': ''}, {'SKILL.md': md, '/x': ''}, {'SKILL.md': md, 'a/../../x': ''}, {'SKILL.md': md, 'a:b': ''}, {'SKILL.md': md, 'a\x01b': ''}, {'SKILL.md': md, 'é?': ''}, {'SKILL.md': md, '.agent-registry-skill.json': '{}'}, {'SKILL.md': md, 'a/.AWS-skill-metadata/b': ''}, {'SKILL.md': md, 'A': '', 'a': ''}, {'SKILL.md': md, 'a/b': '', 'a//b': ''}, {'SKILL.md': md, 'é': '', 'É': ''}, {'SKILL.md': md, 'a': '1', 'a/b': '2'}, {'SKILL.md': md, 'a/b': '2', 'a': '1'}, {'SKILL.md': md, 'a/b/c': '2', 'a/b/': '', 'd/': ''}, [('SKILL.md', md), ('x', '1'), ('x', '2')], {'top/SKILL.md': md, 'top': 'x'}, {'SKILL.md': md, '.': 'x'}, {'SKILL.md': md, 'naïve/ü': 'x'}, {'SKILL.md': md, **{f'f{i}': '' for i in range(10001)}}]
    for b in bad: yield c(line, one(zipped(1, 'r', archive(b))), CLAUDE)
    yield c(line, one(zipped(1, 'r', archive({'SKILL.md': md, 'l': '../x'}, modes={'l': 0o120777}))), CLAUDE); yield c(line, one(zipped(1, 'r', archive({'SKILL.md': md, 'a': 'x', 'b': 'y', 'c': 'z'}, modes={'a': 0o100000, 'b': 0o107777, 'c': 0o100055}))), CLAUDE)
    flat = archive({'SKILL.md': md, 'data': 'hello hello'}, zipfile.ZIP_STORED)
    for b in (b'', b'nope', flat.replace(b'hello hello', b'hellO hello'), flat.replace(b'# Hi', b'# Ho'), flat.replace(b'data', b'dat2', 1), flat[:60], b'#!/bin/sh\n' + flat, flat + b'tail', SKILL.replace(b'PK\3\4', b'PK\3\5', 1), SKILL.replace(b'PK\1\2', b'PK\1\3', 1)): yield c(line, one(zipped(1, 'r', b)), CLAUDE)
    for f in FRONTS: yield c(line, one(zipped(1, 'r', archive({'SKILL.md': f}))), CLAUDE); yield c(line, one(held(1, 'r', md=f)), CLAUDE) if f else c('')


def uninstalls():
    line, root = 'uninstall-skill --name pdf-tool', '.claude/skills'
    one = CLAUDE + copy(root, 'pdf-tool'); two = one + folder('.cursor') + copy('.cursor/skills', 'pdf-tool', mark(2, registry='registry0002'))
    for x in ('', '--yes', '--yes --agent claude-code', '--yes --agent codex', '--yes --agent nope', '--yes --target-directory ~/.cursor/skills', '--yes --target-directory x --agent codex', '--yes --target-directory ""'):
        for f in ((), CLAUDE, one, two): yield c(f'{line} {x}', files=f)
    for n in ('pdf_Tool', 'PDF-TOOL', '..', '.a', 'a/b', "''", '-a', 'a' * 65, 'é', 'A.b-c', 'a\nb'): yield c(f'uninstall-skill --yes --name={shlex.quote(n)}', files=one)
    for f in ([(root + '/pdf-tool', b'file')], [(root + '/pdf-tool/x', b'')], [(root + '/pdf-tool/SKILL.md', b'')], copy(root, 'pdf-tool', b'[]'), copy(root, 'pdf-tool', mark(content='future')), copy(root, 'pdf-tool', mark(registry='a\x1bb')), copy('real', 'pdf-tool') + folder(root) + link(root + '/pdf-tool', '../../real/pdf-tool'), folder(root) + link(root + '/pdf-tool', 'gone'), folder(root) + copy(root, 'x') + link(root + '/pdf-tool', 'x'), copy('real', 'pdf-tool') + link(root, '../real'), copy(root, 'pdf-tool') + shut(root),
              copy(root, 'pdf-tool') + shut(root + '/pdf-tool'), copy(root, 'pdf-tool') + [(root + '/pdf-tool/sub/deep/f', b'')] + shut(root + '/pdf-tool/sub/deep'), copy(root, 'pdf-tool') + folder('real') + [('real/f', b'')] + link(root + '/pdf-tool/l', '../../../real'), copy(root, 'pdf-tool') + shut(root + '/pdf-tool', 0)): yield c(line + ' --yes', files=CLAUDE + f); yield c(line, files=CLAUDE + f)
    yield c(line + ' --yes', files=two + [('.cursor/skills/pdf-tool/SKILL.md', b'x')] + folder('.kiro') + [('.kiro/skills/pdf-tool/SKILL.md', b'')]); yield c('uninstall-skill'); yield c('uninstall-skill --name a b')


def kept(endpoint=AWS_REG, registry=REG, expires=9999, at=None, drop=(), **more):
    """A sign-in from before."""
    e = {'registryId': registry, 'endpoint': endpoint, 'clientId': 'cli', 'issuer': IDP, 'accessToken': jwt(sub='kept'), 'expiresAt': int(time.time()) + expires, 'refreshToken': 'old/ref', 'revocationEndpoint': 'https://idp.example.com/revoke', 'tokenEndpoint': 'https://idp.example.com/token', 'scopes': ['openid', 'email', 'offline_access'], **more}
    for d in drop: e.pop(d)
    name = hashlib.sha256(f'{at or endpoint}|{registry}'.encode()).hexdigest()
    return [(f'.aws/agent-registry/cache/{name}.json', json.dumps(e).encode())]
def waiting(endpoint=AWS_REG, registry=REG, tokens=None, name=None, raw=None, **more):
    """Tokens that an earlier sign-out could not revoke."""
    e = {'registryId': registry, 'endpoint': endpoint, 'tokens': [{'refreshToken': 'w1', 'revocationEndpoint': 'https://idp.example.com/revoke', 'clientId': 'cli', 'issuer': IDP}, {'refreshToken': 'w2', 'revocationEndpoint': 'https://idp.example.com/revoke2/revoke'}] if tokens is None else tokens, **more}
    n = name or f'{registry}.' + hashlib.sha256(f'{endpoint}|{registry}'.encode()).hexdigest() + '.json'
    return [(f'.aws/agent-registry/cache/pending-revocation/{n}', raw if raw is not None else json.dumps(e).encode())]
def aged(name, ago):
    def make(p): open(p, 'w').write('x'); os.utime(p, (time.time() - ago,) * 2)
    return [('.aws/agent-registry/cache/' + name, make)]


def sign_ins():
    line = f'list-skills --registry-id {REG} --region us-east-1 --authorizer JWT'
    new = line + ' --client-id cli'
    def s(l=new, a=None, files=(), **k): return c(l, a, files, safe=True, **k)
    yield s(); yield s(f'install-skill --registry-id {ARN} --record-id {rid(1)} --region us-east-1 --authorizer JWT --client-id "a b"', files=CLAUDE); yield s(line); yield s(new + ' --no-sign-request'); yield s(new, env=KEYLESS); yield s(new, env={'AWS_AUTH_SCHEME_PREFERENCE': 'sigv4'}); yield s(new, registry(issuer=POOL)); yield s(line, registry(issuer=POOL)); yield s(line, registry(issuer=POOL), stdin()) ; yield s(new + ' --endpoint-url https://reg.example.com/base/'); yield s(new + ' --endpoint-url https://reg.example.com/?x')
    yield c(new); yield s(new.replace(REG, 'bad')); yield s(new, env={'AWS_CA_BUNDLE': ''}); yield s(new, env={'AWS_CA_BUNDLE': '/none'})
    for t in ('tok', ''): yield s(new, env={'AWS_BEARER_TOKEN_AGENT_REGISTRY': t}); yield s(line.replace(REG, 'bad'), env={'AWS_BEARER_TOKEN_AGENT_REGISTRY': t})
    yield s(new, registry(over=[('list$', (401, {'message': 'who'}, {'x-amzn-ErrorType': 'UnauthorizedException'}))]), env={'AWS_BEARER_TOKEN_AGENT_REGISTRY': 'tok'}); yield s(new, registry(over=[('list$', (401, {'message': 'who'}, {'x-amzn-ErrorType': 'UnauthorizedException'}))])); yield s(new, registry(over=[('batch$', (401, {'message': 'who'}, {'x-amzn-ErrorType': 'UnauthorizedException'}))])); yield s(new, registry(over=[('list$', (403, {'message': 'who'}, {'x-amzn-ErrorType': 'AccessDeniedException'}))]))
    for how in ('slow', 'error=access_denied&error_description=no%1b[31m+way', 'error=invalid_scope', 'error=unauthorized_client&error_description=' + 'x' * 400, 'error=unsupported_response_type', 'error=invalid_client', 'error=%20'): yield s(new, env={'HOW': how})
    for p in ('0', '65536', 'x', '+80', '٣', '1', '000080', '\x1b'): yield s(new, env={'AWS_AGENT_REGISTRY_CALLBACK_PORT': p})
    def taken(p): x = socket.create_server(('127.0.0.1', int(MINE['AWS_AGENT_REGISTRY_CALLBACK_PORT']))); HELD.append(x)
    yield s(new, files=[('taken', taken)])
    # The metadata of the registry.
    where = 'oauth-protected-resource'
    for t in ({'authorization_servers': []}, {'authorization_servers': None}, {'authorization_servers': 'x'}, {'authorization_servers': [5]}, {'authorization_servers': ['http://idp.example.com']}, {'authorization_servers': ['https://idp.example.com/?a=b']}, {'authorization_servers': ['https://a.example.com\x1b']}, {'scopes_supported': ['x/read', 'openid', 'x/read']}, {'scopes_supported': 'x'}, {'scopes_supported': ['a b']}, {'scopes_supported': ['a', 5]}, {'scopes_supported': ['s%d' % i for i in range(51)]}, {'scopes_supported': ['s' * 256]}, {'scopes_supported': []}): yield s(new, registry(trust=t))
    broken = [(404, b''), (500, b'x'), (302, b'', {'Location': 'https://x.example.com/'}), b'[]', b'{', b'\xff', b'', b' ' * 1048577, (0, b'')]
    for e in broken: yield s(new, registry(over=[(where, e)])); yield s(new, registry(over=[('openid-configuration', e)]))
    for i in ('https://refused.example.com', 'https://bad.host.example.com', 'https://idp.example.com/t/', 'https://IDP.example.com/t'): yield s(new, registry(issuer=i))
    for a in ({'issuer': 'https://idp.example.com/t/'}, {'issuer': 'https://evil.example.com'}, {'issuer': None}, {'issuer': 5}, {'authorization_endpoint': None}, {'token_endpoint': ''}, {'token_endpoint': 5}, {'authorization_endpoint': ['x']}, {'authorization_endpoint': 'http://idp.example.com/authorize'}, {'token_endpoint': 'http://idp.example.com/token'}, {'authorization_endpoint': 'https://idp.example.com/authorize?audience=a+b&state=x&empty=&request=r&response_mode=m#frag'},
              {'scopes_supported': None}, {'scopes_supported': 'openid email'}, {'scopes_supported': ['x']}, {'scopes_supported': ['offline_access', 'profile', 'openid']}, {'revocation_endpoint': None}, {'revocation_endpoint': 5}): yield s(new, registry(about=a))
    yield s(new, registry(issuer=POOL, about={'authorization_endpoint': None})); yield s(new, registry(issuer=POOL + '/')); yield s(new, registry(issuer=POOL.replace('us-east-1_', 'us-east-1-'))); yield s(new, registry(issuer=POOL, trust={'scopes_supported': ['r/w']}, token={'scope': 'r/w'})); yield s(new, registry(issuer='https://cognito-idp.cn-north-1.amazonaws.com.cn/cn-north-1_A'))
    # The tokens.
    for t in ({'access_token': 'opaque'}, {'access_token': 'opaque', 'id_token': jwt(exp=5)}, {'access_token': 'a.b.c.d.e', 'id_token': 'x'}, {'access_token': None}, {'access_token': ''}, {'access_token': jwt(exp='x')}, {'access_token': jwt()}, {'access_token': jwt(exp=0)}, {'access_token': 'a.%%.c'}, {'access_token': jwt(exp=4102444800.7)}, {'expires_in': '600'}, {'expires_in': 'x'}, {'expires_in': -5}, {'expires_in': 0}, {'expires_in': True}, {'expires_in': 61.9}, {'expires_in': None}, {'refresh_token': None}, {'refresh_token': ''}, {'scope': 'openid extra  more\tx'}, {'scope': 5}): yield s(new, registry(token=t))
    for e in ((400, {'error': 'invalid_client'}), (400, {'error': 'invalid_grant', 'error_description': 'x' * 400}), (401, b'\x1b[0mno\xff'), (400, {'error': 'invalid_scope'}), (400, {'error': 5}), (500, b''), b'[]', b'5', b'{', (302, b'', {'Location': '/x'}), b' ' * 1048577, (0, b'')): yield s(new, registry(over=[('/token$', e)]))
    # What is kept.
    for f in (kept(), kept(expires=60), kept(expires=-5), kept(expires=-5, drop=['refreshToken']), kept(expires=-5, refreshToken=5), kept(expires=-5, clientId='other'), kept(clientId='other'), kept(at='x'), kept(accessToken='opaque'), kept(expiresAt=True), kept(expiresAt='x'), kept(expiresAt=time.time() + 500.5), kept(expires=-5, issuer='https://old.example.com'), kept(expires=-5, issuer=IDP + '/'), kept(expires=-5, drop=['issuer']), kept(expires=-5, scopes=['x']), kept(expires=-5, drop=['tokenEndpoint']), kept(expires=-5, drop=['clientId']), kept(expires=-5, tokenEndpoint='http://x'), kept(expires=-5, scopes='x'),
              [(kept()[0][0], b'{')], [(kept()[0][0], b'\xff')], [(kept()[0][0], b'[]')], folder(kept()[0][0]), shut('.aws/agent-registry/cache'), folder('.aws/agent-registry/cache') + shut('.aws/agent-registry', 0o755), shut('.aws/agent-registry'), [('.aws/agent-registry', b'x')], aged('.tmp-old.json', 999) + aged('.tmp-new.json', 9) + aged('.tmp-.json', 999) + aged('tmp-x.json', 999)):
        yield s(line, files=f); yield s(new, files=f)
    late = kept(expires=-5)
    for a in ({'trust': {'scopes_supported': ['openid']}}, {'trust': {'scopes_supported': ['new']}}, {'trust': {'scopes_supported': ['email']}, 'token': {'refresh_token': None}}, {'token': {'refresh_token': 5}}, {'token': {'expires_in': None}}, {'token': {'access_token': 'x'}}, {'over': [(where, (500, b''))]}, {'issuer': 'https://new.example.com'}): yield s(line, registry(**a), files=late)
    for e in ((400, {'error': 'invalid_grant', 'error_description': 'gone\x1b'}), (403, {'error': 'invalid_grant'}), (500, {'error': 'invalid_grant'}), (400, {'error': 'x'}), (400, b''), (400, b'[' * 9), (0, b''), b'[]', b'x', (302, b'', {'Location': '/x'})): yield s(line, registry(over=[('/token$', e)]), files=late)
    pool = lambda **k: kept(expires=-5, drop=['tokenEndpoint'], **{'issuer': POOL, 'poolRegion': 'us-east-1', **k})
    got = lambda **k: registry(issuer=POOL, over=[('cognito-idp[^/]*/$', {'AuthenticationResult': {'AccessToken': jwt(new=1), 'ExpiresIn': 300, 'TokenType': 'Bearer', **k}})])
    for a in (got(), got(RefreshToken='rot'), got(AccessToken='x', IdToken=jwt(id=1)), got(AccessToken=None), got(ExpiresIn=None)): yield s(line, a, pool())
    for f in (pool(issuer='https://cognito-idp.us-east-1.evil.example.com/us-east-1_a'), pool(poolRegion='eu-west-1'), pool(poolRegion='bad region'), pool(clientId=None), pool(issuer=5)): yield s(line, got(), f)
    for e, k in ((400, 'NotAuthorizedException'), (400, 'RefreshTokenReuseException'), (400, 'UserNotFoundException'), (400, 'TooManyRequestsException'), (400, 'ResourceNotFoundException'), (500, 'InternalErrorException')): yield s(line, registry(issuer=POOL, over=[('cognito-idp[^/]*/$', (e, {'__type': k, 'message': 'why \x1b é'}))]), pool())
    yield s(line, registry(issuer=POOL, over=[('cognito-idp[^/]*/$', (0, b''))]), pool())
def stdin(): return [('stdin', b'typed\n')]


def sign_outs():
    line, all_, east = f'sign-out --registry-id {REG}', 'sign-out --all', '--region us-east-1'
    def s(l, a=None, files=(), **k): return c(l, a, files, safe=True, **k)
    http, other = kept(endpoint='https://b.example.com/base'), kept(registry='registry0002')
    for x in ('sign-out', f'{line} --all', "sign-out --registry-id ''", 'sign-out --registry-id bad', line, all_, f'sign-out --registry-id {ARN}', f'{line} --endpoint-url https://b.example.com/base/', f'{line} --endpoint-url https://B.example.com:443/base {east}', f'{line} --endpoint-url https://b.example.com/?x', f'{line} --endpoint-url https://b.example.com/#x {east}', f'{line} --endpoint-url http://b.example.com', f'{line} --endpoint-url nope', f'{line} --endpoint-url nope {east}', f'{all_} --endpoint-url nope'):
        for f in ((), kept(), kept() + http + other, waiting(), kept() + waiting() + waiting(registry='registry0002') + waiting(endpoint='https://b.example.com/base')): yield s(x, files=f)
    bad = [waiting(raw=b'{'), waiting(raw=b'\xff'), waiting(raw=b'[]'), waiting(raw=b'{}'), waiting(tokens=[]), waiting(tokens='x'), waiting(tokens=[5]), waiting(tokens=[{'refreshToken': 'a'}]), waiting(tokens=[{'refreshToken': 'a', 'revocationEndpoint': 'https://idp.example.com/revoke', 'clientId': 5}]), waiting(name=f'{REG}.' + 'a' * 64 + '.json'), waiting(name='b' * 64 + '.json'), waiting(name='notes.json'), waiting(endpoint=5), folder('/'.join(waiting()[0][0].split('/'))), waiting(raw=b'{}', name='registry0002.' + 'a' * 64 + '.json'),
           shut('.aws/agent-registry/cache/pending-revocation', 0), [('.aws/agent-registry/cache/pending-revocation', b'')], [('.aws/agent-registry/cache', b'')], waiting(tokens=[{'refreshToken': 'a', 'revocationEndpoint': 'http://idp.example.com/revoke'}]), waiting(registry='odd id', name=hashlib.sha256(f'{AWS_REG}|odd id'.encode()).hexdigest() + '.json')]
    for f in bad: yield s(line, files=kept() + f if not any('cache' == n.split('/')[-1] for n, _ in f) else f); yield s(all_, files=f)
    ways = [(400, {'error': 'x\x1b'}), (503, b''), (404, b'x' * 5000), (302, b'', {'Location': 'https://x.example.com'}), (0, b''), (200, b'x' * 99)]
    for e in ways:
        a = registry(over=[('revoke$', e)])
        for f in (kept(), waiting(), kept() + waiting(), kept(refreshToken='w1') + waiting(), kept() + waiting(raw=b'{'), kept() + shut('.aws/agent-registry/cache/pending-revocation')): yield s(line, a, f)
        yield s(all_, a, kept() + other + waiting() + aged('.tmp-a.json', 5) + aged('pending-revocation/.tmp-b.json', 5))
    yield s(line, registry(over=[('revoke2', (500, b''))]), waiting()); yield s(line, registry(over=[('revoke$', (500, b''))]), kept(endpoint=5, at=AWS_REG)); yield s(all_, registry(over=[('revoke$', (500, b''))]), kept(endpoint=5, at=AWS_REG))
    for f in (kept(drop=['refreshToken']), kept(drop=['revocationEndpoint']), kept(revocationEndpoint=5), kept(refreshToken=5), kept(revocationEndpoint='http://x'), kept(revocationEndpoint='https://refused.example.com/x'), kept(drop=['clientId']), [(kept()[0][0], b'{')], folder(kept()[0][0]), kept() + shut('.aws/agent-registry/cache'), aged('.tmp-a.json', 5), aged('.tmp-a.json', 5) + shut('.aws/agent-registry/cache'), kept(registry=5, at='x')): yield s(line, files=f); yield s(all_, files=f)
    yield s(line, files=kept(), env={'AWS_CA_BUNDLE': '/none'}); yield s(line, files=kept(), env={'AWS_CA_BUNDLE': ''}); yield s(line + ' --profile nope', files=kept()); yield s(line + ' x', files=kept())


def cases(): yield from lists(); yield from installs(); yield from uninstalls(); yield from sign_ins(); yield from sign_outs()


if __name__ == '__main__':
    certificates()
    try: agents.main(cases, begin)
    finally: shutil.rmtree(CERTS, ignore_errors=True)
