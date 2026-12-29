"""`aws sso login`, compared as `commands.py` does, with a browser that is a script.

    gen/py test/sso.py [--show N] [REGEX]
"""
import by_hand, base64, diff, datetime, hashlib, urllib.request
from by_hand import *
from commands import answer

URL = 'https://x.awsapps.com/start'
CONF = f'''[default]
region = us-east-1
[profile old]
sso_start_url = {URL}
sso_region = us-east-1
sso_account_id = 123456789012
sso_role_name = Admin
[profile new]
sso_session = s
sso_account_id = 123456789012
sso_role_name = Admin
[profile half]
sso_start_url = {URL}
[profile lost]
sso_session = nope
[profile both]
sso_session = bare
sso_start_url = {URL}
sso_region = eu-west-1
[profile empty]
sso_session =
sso_start_url = {URL}
sso_region = us-east-1
[sso-session s]
sso_region = eu-west-1
sso_start_url = {URL}
sso_registration_scopes = sso:account:access, codewhisperer:completions ,,
[sso-session plain é]
sso_region = us-east-1
sso_start_url = {URL}
[sso-session bare]
sso_region = us-east-1
[sso-session none]
sso_region = us-east-1
sso_start_url = {URL}
sso_registration_scopes = ,
'''.encode()

# Does what a person does: opens the address, agrees, and is sent back. `$HOW` says how it goes.
BROWSER = '''#!/usr/bin/env python3
import os, sys, urllib.parse, urllib.request
open(os.environ['HOME'] + '/opened', 'a').write(sys.argv[1] + '\\n')
q = urllib.parse.parse_qs(urllib.parse.urlsplit(sys.argv[1]).query)
if 'redirect_uri' not in q: sys.exit()
back, state, how = q['redirect_uri'][0], q['state'][0], os.environ.get('HOW', 'agree')
def go(url, **k):
    r = urllib.request.Request(url, **k)
    try: a = urllib.request.urlopen(r); open(os.environ['HOME'] + '/shown', 'ab').write(b'%d ' % a.status + a.read())
    except urllib.error.HTTPError as e: open(os.environ['HOME'] + '/shown', 'ab').write(b'%d\\n' % e.code)
busy = os.environ['HOME'] + '/busy'; open(busy, 'w').close()
if os.fork(): sys.exit()
if how == 'agree': go(back + '?code=the%2Bcode+1&state=' + state)
if how == 'deny': go(back + '?error=access_denied&error_description=no'); go(back + '?error=access_denied&error_description=no&state=' + state)
if how == 'forged': go(back + '?code=c&state=other'); go(back + '?code=c&state=' + state)
if how == 'slow': go(back.replace('/oauth/callback', '/favicon.ico')); go(back + '?code=c'); go(back + '?code=&state=x'); go(back, method='POST', data=b'x'); go(back + '?x=1&state=' + state + '&code=c&code=d#f')
os.remove(busy)
'''

def later(n): return int(time.time()) + n


def zulu(n): return datetime.datetime.fromtimestamp(later(n), datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


REGISTERED = {'clientId': 'id-1', 'clientSecret': 'se/cret', 'clientIdIssuedAt': 1, 'clientSecretExpiresAt': 4102444800}
DEVICE = {'deviceCode': 'dev', 'userCode': 'ABCD-EFGH', 'verificationUri': 'https://device.sso/', 'verificationUriComplete': 'https://device.sso/?user_code=ABCD-EFGH', 'expiresIn': 600, 'interval': 0}
TOKEN = {'accessToken': 'tok/en', 'expiresIn': 28800, 'tokenType': 'Bearer', 'refreshToken': 're'}


class Service:
    """The login service, which has `turns` for each try to get a token."""
    turns, over = ['ok'], {}
    def __init__(self): self.left = list(self.turns)
    def __call__(self, method, path, headers, body):
        if path in self.over: return answer(*self.over[path])
        if path == '/client/register': return answer(REGISTERED)
        if path == '/device_authorization': return answer(DEVICE)
        if path == '/token':
            turn = self.left.pop(0) if len(self.left) > 1 else self.left[0]
            if turn == 'ok': return answer(TOKEN)
            if isinstance(turn, dict): return answer(turn)
            return 400, {'Content-Type': 'application/json', 'x-amzn-ErrorType': turn}, json.dumps({'error': 'e', 'error_description': 'why é'}).encode()
        return answer({'message': 'what'}, 404)


def service(*turns, **over): return type('S', (Service,), {'turns': list(turns) or ['ok'], 'over': {'/' + k: v if isinstance(v, tuple) else (v,) for k, v in over.items()}})


def sha(s): return hashlib.sha1(s.encode()).hexdigest()


def cases():
    def script(path): open(path, 'w').write(BROWSER); os.chmod(path, 0o755)
    def c(line, turns=service(), env=None, files=()):
        env = {'BROWSER': HOME + '/work/browser', 'PATH': os.environ['PATH'], **(env or {})}
        return case(line, turns, env, [('.aws/config', CONF), ('work/browser', script)] + list(files), region=None)
    wait, slow, gone = 'AuthorizationPendingException', 'SlowDownException', 'ExpiredTokenException'
    sess = "sso login --sso-session 'plain é'"
    for line in ('sso login --profile old', 'sso login --profile new', 'sso login --profile new --use-device-code', sess, sess + ' --use-device-code', 'sso login --sso-session none', 'sso login --sso-session none --use-device-code', 'sso login --profile empty', 'sso login --profile old --sso-session s'):
        for x in ('', ' --no-browser'):
            if x and 'device' not in line and 'old' not in line and 'empty' not in line or x and '--sso-session s' in line: continue
            for turns in (service(), service(wait, 'ok'), service(wait, wait, wait, 'ok'), service(gone), service(wait, gone), service('InvalidGrantException'), service({k: v for k, v in TOKEN.items() if k != 'refreshToken'})): yield c(line + x, turns)
    yield c('sso login --profile old', service(wait, slow, 'ok'))
    for how in ('deny', 'forged', 'slow'): yield c(sess, env={'HOW': how})
    for e in ({'message': 'no é'}, 400), ({}, 500), ({'error': 'invalid', 'error_description': 'desc'}, 400):
        yield c(sess, service(**{'client/register': e})); yield c('sso login --profile old', service(**{'client/register': e})); yield c('sso login --profile old', service(device_authorization=e))
    yield c('sso login --profile old', service(device_authorization={k: v for k, v in DEVICE.items() if k != 'userCode'})); yield c('sso login --profile old', service(**{'client/register': {'clientId': 'x'}}))
    for line in ('sso login', 'sso login --profile half', 'sso login --profile lost', 'sso login --profile both', 'sso login --profile nope', 'sso login --sso-session nope', 'sso login --sso-session bare', 'sso login x', 'sso login --bad', 'sso', 'sso login --sso-session', "sso login --sso-session ''"): yield c(line)
    # What is kept from before.
    facts = lambda place, scopes, name: sha(json.dumps({'tool': 'botocore', 'startUrl': URL, 'region': place, 'scopes': scopes, 'session_name': name}, sort_keys=True))
    for place, scopes, name, line in (('us-east-1', None, None, 'sso login --profile old'), ('us-east-1', None, 'plain é', sess), ('us-east-1', None, 'plain é', sess + ' --use-device-code'), ('eu-west-1', ['sso:account:access', 'codewhisperer:completions'], 's', 'sso login --profile new')):
        for ends in (100, 86400 * 9):
            for more in ({}, {'grantTypes': ['authorization_code', 'refresh_token']}, {'grantTypes': []}):
                yield c(line, files=[('.aws/sso/cache/%s.json' % facts(place, scopes, name), json.dumps({'clientId': 'kept', 'clientSecret': 'kept', 'expiresAt': zulu(ends), **more}).encode())])
    yield c('sso login --profile old', files=[('.aws/sso/cache/%s.json' % sha(URL), json.dumps({'accessToken': 'a', 'expiresAt': zulu(9999)}).encode())])
    for p in ('old', 'new', 'half', 'lost', 'both', 'empty'):
        for line in ('sts get-caller-identity', 'dynamodb list-tables', 'configure list', 's3 ls', 'sso list-accounts --access-token t'): yield c(f'{line} --profile {p} --region us-east-1'); yield c(f'{line} --profile {p} --region us-east-1', env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''})
    # Browsers.
    # On a Mac these would end in the browser of who runs this.
    if not diff.MAC:
        for b in ('nothing-here', 'nothing-here:' + HOME + '/work/browser', HOME + "/work/browser '%s'", 'sh -c "echo $0" %s', 'false %s:echo two %s', ''): yield c('sso login --profile old', service(wait, 'ok'), env={'BROWSER': b, 'TERM': ''})


# What nobody can know beforehand: the state, the port, and the challenge; and times, which are compared to within a minute.
CHANCE = [(re.compile(rb'(?<=state=)[0-9a-f-]{36}'), b'STATE'), (re.compile(rb'(?<=127\.0\.0\.1%3A)\d+|(?<=127\.0\.0\.1:)\d+'), b'PORT'), (re.compile(rb'(?<=code_challenge=)[\w-]{43}(?!\w)'), b'CHALLENGE'),
          (re.compile(rb'(?<="codeVerifier": ")[\w.~-]{64}(?=")'), b'VERIFIER'), (re.compile(rb'(?<=botocore-client-)1[789]\d{8}'), b'TIME'), (re.compile(rb'(?<="expiresAt": ")20[23]\d-[^"]+(?=")'), b'TIME')]
def tidy(b):
    for find, put in CHANCE: b = find.sub(put, b)
    return b


def settled(run):
    """The browser has all of its answer a moment after the command ends."""
    def whole(*a, **k):
        out, until = run(*a, **k), time.time() + 5
        while os.path.exists(HOME + '/busy') and time.time() < until: time.sleep(.01)
        return out
    return whole
diff.run_reference, diff.run_ours = settled(diff.run_reference), settled(diff.run_ours)


def one(i):
    words, answers, env, files = by_hand.JOBS[i]
    if not hasattr(one, 'stub'): one.stub = Stub()
    stub, near, seen = one.stub, diff.comparable, []
    def comparable(got):
        seen.append(got)
        return near([(m, p, [(k, v) for k, v in h if k != 'Content-Length' or b'codeVerifier' not in b and b'botocore-client-1' not in b], tidy(b)) for m, p, h, b in got])
    diff.comparable = comparable
    try: wrong = compare(stub, words, answers, env={**env, 'AWS_ENDPOINT_URL': stub.url}, files=files, tidy=tidy)
    except Exception: wrong = [('harness', '', traceback.format_exc())]
    finally: diff.comparable = near
    for w in [w for w in wrong if w[0] == 'files']:
        a, b = ({k: ('' if k.endswith('opened') and len(v[0]) == 0 else tidy(v[0]), *v[1:]) for k, v in side.items()} for side in w[1:])
        if a == b: wrong.remove(w)
        else: wrong[wrong.index(w)] = ('files', {k: v for k, v in a.items() if b.get(k) != v}, {k: v for k, v in b.items() if a.get(k) != v})
    # The proof of the token call is that of the address the browser got.
    return words, answers if isinstance(answers, list) else ['turns', getattr(answers, 'turns', '')], wrong


if __name__ == '__main__': main(cases, one)
