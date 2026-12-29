"""`aws login` and what goes with it, compared as `sso.py` does: the browser is a script, and the proof of a key is checked.

    gen/py test/login.py [--show N] [REGEX]
"""
import awscrt.crypto, base64, socket, sso
from sso import *
from commands import answer

diff.ANEW = diff.MAC
def new_key(good=lambda x, y: True):
    while True:
        key = awscrt.crypto.EC.new_generate(awscrt.crypto.ECType.P_256); at = key.get_public_coords()
        if good(at.x, at.y): return '-----BEGIN EC PRIVATE KEY-----\n%s\n-----END EC PRIVATE KEY-----\n' % '\n'.join(re.findall('.{1,64}', base64.b64encode(key.export_key(awscrt.crypto.ECExportFormat.SEC1)).decode()))
PEM = new_key()
# Keys of which a coordinate starts with a zero.
# And one that starts with a zero itself.
BROKEN = '-----BEGIN EC PRIVATE KEY-----\n%s\n-----END EC PRIVATE KEY-----\n' % base64.b64encode(bytes.fromhex('30760201010' + '41f') + bytes(range(1, 32)) + bytes.fromhex('a00a06082a8648ce3d030107a144034200') + b'\4' + bytes(64)).decode()
SHORT = tuple(new_key(lambda *xy: xy[n].rjust(32, b'\0')[0] == 0) for n in (0, 1))  # The Mac's library keeps the zero.
ARN = 'arn:aws:iam::123456789012:user/me'
def b64(v): return base64.urlsafe_b64encode(json.dumps(v).encode()).decode().rstrip('=')
def identity(**k): return 'e30.%s.sig' % b64({'sub': ARN, **k})
KEYS = {'accessKeyId': 'AKIAEXAMPLE', 'secretAccessKey': 'secret/key+1', 'sessionToken': 'to/k=='}
GOT = {'accessToken': KEYS, 'tokenType': 'urn:aws:params:oauth:token-type:access_token_sigv4', 'expiresIn': 900, 'refreshToken': 'ré', 'idToken': identity()}
def without(name): return {k: v for k, v in GOT.items() if k != name}
WHO = b'<GetCallerIdentityResponse><GetCallerIdentityResult><Arn>me</Arn></GetCallerIdentityResult></GetCallerIdentityResponse>'
SESSION = b'<GetSessionTokenResponse><GetSessionTokenResult><Credentials><AccessKeyId>AS</AccessKeyId><SecretAccessKey>s%</SecretAccessKey><SessionToken>t=</SessionToken><Expiration>2030-01-02T03:04:05Z</Expiration></Credentials></GetSessionTokenResult></GetSessionTokenResponse>'
NO_CODE = b'<ErrorResponse><Error><Code>AccessDenied</Code><Message>MultiFactorAuthentication failed</Message></Error></ErrorResponse>'
STALE = b'<ErrorResponse><Error><Code>ExpiredToken</Code><Message>old</Message></Error></ErrorResponse>'


def signin(*turns, others=(200, XML, WHO)):
    """Gives `turns` for the tokens that are asked for, and `others` for all else."""
    class S:
        def __init__(self): self.left = list(turns); self.others = list(others) if isinstance(others, list) else [others]
        def __call__(self, method, path, headers, body):
            left = self.left if path == '/v1/token' else self.others
            v = left.pop(0) if len(left) > 1 else left[0]
            return v if isinstance(v, tuple) else answer(v)
    S.turns = turns
    return S


def denied(why, name='AccessDeniedException', status=400): return status, {'Content-Type': 'application/json', 'x-amzn-ErrorType': name}, json.dumps({'error': why, 'message': 'No é.'}).encode()


def kept(ends=-10, session=ARN, **more):
    d = {'accessToken': {**KEYS, 'accountId': '123456789012', 'expiresAt': zulu(ends)}, 'tokenType': 'x', 'clientId': 'arn:aws:signin:::devtools/same-device', 'refreshToken': 'old', 'idToken': identity(), 'dpopKey': PEM, **more}
    return '.aws/login/cache/%s.json' % hashlib.sha256(session.encode()).hexdigest(), json.dumps({k: v for k, v in d.items() if v is not None}).encode()


TAKEN = []
def busy(path):
    for _ in range(50):  # Another case may just have had it as a port of its own.
        if TAKEN: break
        try: TAKEN.append(socket.create_server(('127.0.0.1', 18773)))
        except OSError: time.sleep(.1)


def cases():
    def script(path): open(path, 'w').write(BROWSER); os.chmod(path, 0o755)
    def c(line, turns=signin(GOT), config='', env=None, typed=None, files=(), region='us-east-1'):
        env = {'BROWSER': HOME + '/work/browser', 'PATH': os.environ['PATH'], 'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': '', **(env or {})}
        env = {k: v for k, v in env.items() if v is not None}
        files = [('work/browser', script)] + ([('.aws/config', config.encode())] if config else []) + ([('stdin', typed.encode())] if typed is not None else []) + list(files)
        return case(line, turns, env, files, region=region)
    REGION, HAS = '[default]\nregion = eu-west-1\n', '[default]\nlogin_session = %s\nregion = eu-west-1\n' % ARN
    for word in 'login', 'signup':
        # Where the region is from.
        for config in ('', REGION, HAS, '[profile p]\nregion=eu-west-2\n[profile bare]\n'):
            for line in ('', ' --profile p', ' --profile bare', ' --profile "a b"'):
                yield c(word + line, config=config); yield c(word + line, config=config, region=None)
        for typed in ('\n', 'eu-west-3\n', 'nowhere\n', ''): yield c(word, typed=typed, region=None); yield c(word, typed=typed, config='[profile p]\noutput=text\n', region=None)
        yield c(word, env={'AWS_REGION': 'eu-north-1'}, region=None); yield c(word, env={'AWS_PROFILE': 'new'}); yield c(word + ' --endpoint-url http://localhost:1'); yield c(word + ' --region ""')
        for home in ('eu-west-1', 'ap-south-1', '', None):
            for config in ('', REGION, HAS): yield c(word, signin({**GOT, 'idToken': identity(aws_home_region=home)}), config=config, typed='y\n')
        # Keys of another kind.
        for own in ('web_identity_token_file=x\nrole_arn=y', 'sso_role_name=x', 'sso_account_id=1\naws_access_key_id=x', 'aws_access_key_id=x\naws_secret_access_key=y', 'role_arn=x\nsource_profile=y', 'credential_process=x', 'sso_session=x'):
            yield c(word, config=f'[default]\n{own}\n'); yield c(word + ' --profile p', config=f'[profile p]\n{own}\n')
        yield c(word, files=[('.aws/credentials', b'[default]\naws_access_key_id = a\naws_secret_access_key = b\n')]); yield c(word, env={'AWS_ACCESS_KEY_ID': 'AKIAFILE', 'AWS_SECRET_ACCESS_KEY': 'x'})
        # What the browser brings.
        for how in ('deny', 'forged', 'slow'): yield c(word, env={'HOW': how})
        yield c(word, env={'BROWSER': HOME + "/work/browser '%s'"})
        # What the service says.
        for why in ('AUTHCODE_EXPIRED', 'INSUFFICIENT_PERMISSIONS', 'TOKEN_EXPIRED', 'other', None): yield c(word, signin(denied(why)))
        yield c(word, signin(denied('x', 'ValidationException'))); yield c(word, signin(denied('x', 'InternalServerException', 500))); yield c(word, signin((500, {}, b''), GOT)); yield c(word, signin(denied('x', 'TooManyRequestsError', 429), GOT))
        for name in GOT: yield c(word, signin(without(name)))
        for name in KEYS: yield c(word, signin({**GOT, 'accessToken': {k: v for k, v in KEYS.items() if k != name}}))
        yield c(word, signin({})); yield c(word, signin((200, {}, b'')))
        for token in ('a.b', 'a.b.c.d', 'a.%%%.c', 'a.e30.c', 'a..c', 'a.bnVs.c', 'a.%s.c' % b64({'sub': 'me'}), 'a.%s.c' % b64({'sub': 'a:b:c:d:e'}), 'a.%s.c' % b64({'sub': 'arn:aws:sts::1:assumed-role/a/b:c'}), 'a.%s.c' % b64({'sub': ARN + ' é'})): yield c(word, signin({**GOT, 'idToken': token}))
        # Another session in the profile.
        for typed in ('y\n', 'n\n', 'what\n\nYES\n', 'x\nNo\n', ''): yield c(word, config=HAS.replace('me', 'other'), typed=typed)
        yield c(word, config=HAS.replace(ARN, ''), typed='y\n'); yield c(word, config=HAS, files=[kept()])
        yield c(word + ' --remote', typed='')
        for typed in ('\n', 'é\n', '!!!\n', 'abc\n', '/////w==\n', *[base64.b64encode(q.encode()).decode() + '\n' for q in ('', 'code=1', 'state=1', 'code=1&state=2', 'state=a&code=b&state=c%20+d', 'code=&state=1', 'code=1;state=2', 'state==&code=1')], ' Y29kZT0x JnN0YXRlPTI= \n', 'Y29kZT0xJnN0YXRlPTI\n'): yield c(word + ' --remote', typed=typed)
        for port in ('0', '65536', '-1', 'x', '1.5', '18771' if word == 'login' else '18772'): yield c(f'{word} --redirect-port {port}')
        yield c(word + ' --redirect-port 18773', files=[('work/x', busy)])
        yield c(word + ' x'); yield c(word + ' --nope'); yield c(word, config='[default\n'); yield c(word, config='[profile p]\nregion=a\n', env={'AWS_LOGIN_CACHE_DIRECTORY': '~/else/$USER', 'USER': 'u'})
        yield c(word, config='# first\n[profile z]\n a = b\n\n[default]\noutput = text\n[preview]\nx=1\n'); yield c(word + ' --profile z', config='# first\n[profile z]\n\n[default]\noutput = text\n[preview]\nx=1\n')
        yield c(word, env={'AWS_IGNORE_CONFIGURED_ENDPOINT_URLS': 'false'})

    # Leaving.
    two = '[default]\nlogin_session = %s\n[profile p]\nlogin_session = b\n[profile none]\nregion = x\n' % ARN
    files = [kept(), kept(session='b'), kept(session='c', accessToken={}), ('.aws/login/cache/x.json', b'{'), ('.aws/login/cache/y', json.dumps({'accessToken': {'accessKeyId': None}}).encode())]
    for line in ('', ' --profile p', ' --profile none', ' --profile nope', ' --all', ' --all --profile nope', ' x', ' --al'):
        yield c('logout' + line, config=two); yield c('logout' + line, config=two, files=files); yield c('logout' + line, config=two, files=files[:1]); yield c('logout' + line)
    for text in ('[]', '1', 'null', 'true', '"x"', '{"accessToken": []}', '1.5'): yield c('logout --all', files=[('.aws/login/cache/z', text.encode())])
    yield c('logout', config='[default\n'); yield c('logout --all', config='[default\n', files=files); yield c('logout', config=two, env={'AWS_PROFILE': 'p'}, files=files)
    yield c('logout --all', env={'AWS_LOGIN_CACHE_DIRECTORY': HOME + '/.aws/login/cache'}, files=files)

    # Its keys at work.
    who = 'sts get-caller-identity'
    for ends in (-10, 100, 299, 400, 800, 5000):
        for line in (who, 'configure list', 'configure export-credentials', 'configure export-credentials --format env'): yield c(line, config=HAS, files=[kept(ends)])
    yield c(who, config=HAS); yield c(who, config=HAS, files=[kept(), ('.aws/credentials', b'[default]\naws_access_key_id = AKIAFILE\naws_secret_access_key = filesecret\n')]); yield c(who, config=HAS + 'credential_process = echo\n', files=[kept(900)])
    yield c(who, config=HAS, files=[kept(900)], env={'AWS_ACCESS_KEY_ID': 'AKIAFILE', 'AWS_SECRET_ACCESS_KEY': 'filesecret'})
    for name in ('accessToken', 'refreshToken', 'dpopKey', 'clientId', 'tokenType', 'idToken'): yield c(who, config=HAS, files=[kept(**{name: None})])
    for name in ('accessKeyId', 'secretAccessKey', 'sessionToken', 'accountId', 'expiresAt'): yield c(who, config=HAS, files=[kept(accessToken={k: v for k, v in {**KEYS, 'accountId': '1', 'expiresAt': zulu(900)}.items() if k != name})])
    for text in (b'', b'{', b'[]', b'{}'): yield c(who, config=HAS, files=[(kept()[0], text)])
    for pem in ('', 'x', BROKEN, '-----BEGIN EC PRIVATE KEY-----\nMHcCAQEE\n-----END EC PRIVATE KEY-----\n', PEM.replace('\n', '\r\n'), PEM.replace('-----\n', '-----', 1)): yield c(who, config=HAS, files=[kept(dpopKey=pem)])
    for pem in SHORT: yield c(who, config=HAS, files=[kept(dpopKey=pem)])
    for place in ('ap-south-1', '', None, 5): yield c(who, config=HAS, files=[kept(signInRegion=place)])
    for ends in (-10, 100):
        for turn in (denied('TOKEN_EXPIRED'), denied('USER_CREDENTIALS_CHANGED'), denied('INSUFFICIENT_PERMISSIONS'), denied('x'), denied('x', 'ValidationException'), denied('x', 'InternalServerException', 500), (200, {}, b'{}'), {**GOT, 'accessToken': {}}, without('refreshToken'), without('expiresIn'), without('idToken'), {**GOT, 'expiresIn': 1}): yield c(who, signin(turn), config=HAS, files=[kept(ends)])
    # The service says the token has expired before its time.
    for n in (1, 2, 5): yield c(who, signin(GOT, others=[(400, XML, STALE)] * n + [(200, XML, WHO)]), config=HAS, files=[kept(5000)])
    yield c(who, signin(denied('TOKEN_EXPIRED'), others=[(400, XML, STALE), (200, XML, WHO)]), config=HAS, files=[kept(5000)])
    yield c(who, signin(GOT, others=[(400, XML, STALE), (200, XML, WHO)]), env={'AWS_ACCESS_KEY_ID': 'AKIAFILE', 'AWS_SECRET_ACCESS_KEY': 'filesecret'})
    yield c('dynamodb list-tables', signin(GOT, others=[(400, JSON, b'{"__type":"ExpiredTokenException","message":"old"}'), (200, JSON, b'{}')]), config=HAS, files=[kept(5000)])
    yield c(who + ' --profile r', signin(GOT, others=[(200, XML, b'<AssumeRoleResponse><AssumeRoleResult><Credentials><AccessKeyId>A</AccessKeyId><SecretAccessKey>S</SecretAccessKey><SessionToken>t</SessionToken><Expiration>2030-01-02T03:04:05Z</Expiration></Credentials></AssumeRoleResult></AssumeRoleResponse>'), (200, XML, WHO)]), config=HAS + '[profile r]\nrole_arn = arn:aws:iam::1:role/x\nsource_profile = default\n', files=[kept()])

    # `configure mfa-login`.
    mfa, has, name = 'configure mfa-login', [('.aws/credentials', b'[default]\naws_access_key_id = AKIAFILE\naws_secret_access_key = filesecret\n')], 'arn:aws:iam::123456789012:mfa/a/dev'
    good, bad = signin({}, others=(200, XML, SESSION)), signin({}, others=(403, XML, NO_CODE))
    for turns in (good, bad):
        for line in ('', f' --serial-number {name}', ' --serial-number GAHT', ' --update-profile "to me"', ' --duration-seconds 900 --serial-number x --update-profile default', ' --profile nope'):
            for typed in ('123456\n\n', f'{name}\n123456\n\n', 'dev\n123456\nmine\n', 'None\n123456\n\n', '\n', 'x\n\n', '123456\n', ''): yield c(mfa + line, turns, files=has, typed=typed)
            for typed in ('AKIAFILE\nfilesecret\n123456\n\n', f'AKIAFILE\nfilesecret\n{name}\n123456\n\n', 'AKIAFILE\nfilesecret\ndev\n123456\nmine\n', '\n', 'None\n', 'AKIAFILE\n\n', 'AKIAFILE\nfilesecret\n\n', 'AKIAFILE\nfilesecret\nd\nNone\n', 'AKIAFILE\n'): yield c(mfa + line, turns, typed=typed)
    yield c(mfa, good, config=f'[default]\nmfa_serial = {name}\nregion = eu-west-1\n', files=has, typed='1\n\n', region=None); yield c(mfa, good, config=f'[default]\nmfa_serial =\n', files=has, typed='1\n\n'); yield c(mfa + ' --serial-number arn:aws:iam::x', good, files=has, typed='1\n\n')
    yield c(mfa + ' --profile p', good, config='[profile p]\nregion = eu-west-1\n', typed='AKIAFILE\nfilesecret\ndev\n1\n\n', region=None); yield c(mfa, good, typed='AKIAFILE\nfilesecret\ndev\n1\n\n', region=None); yield c(mfa, good, files=has, typed='dev\n1\n\n', region=None)
    for line in (' x', ' --duration-seconds x', ' --nope'): yield c(mfa + line, good, files=has, typed='1\n\n')

    # `configure add-model`.
    add = 'configure add-model --service-model '
    for m in ('{}', '{"metadata":{}}', '{"metadata":{"endpointPrefix":"x"}}', '{"metadata":{"apiVersion":"1"}}', 'x', '', '[]', '1', '{"metadata":null}', *[json.dumps({'metadata': {'endpointPrefix': p, 'apiVersion': '2020-01-01'}, 'x': 'é', **more}) for p, more in (('ec2', {}), ('email', {}), ('monitoring', {}), ('nobody', {}), ('elasticloadbalancing', {}), ('api.sagemaker', {'version': '1.0'}), ('a/b', {}), ('dynamodb', {'version': 2.9}), ('states', {'version': 'x'}), ('iot', {'version': None}), ('rds', {'version': '3'}))]):
        yield case(add, None, {}, [], words=[m]); yield case(add, None, {}, [], words=[m, '--service-name', 'own'])
    yield case(add, None, {}, [], words=['{"metadata":{"endpointPrefix":"mine","apiVersion":"1"}}', '--service-name', ''])
    own = [('.aws/models/zz/2020-01-01/service-2.json', json.dumps({'version': '2.0', 'metadata': {'endpointPrefix': 'email', 'apiVersion': '2020-01-01', 'protocol': 'json', 'serviceId': 'zz'}, 'operations': {}, 'shapes': {}}).encode())]
    for p in ('email', 'zz', 'nobody'): yield case(add, None, {}, own, words=[json.dumps({'metadata': {'endpointPrefix': p, 'apiVersion': '2020-01-01'}})])
    yield case(add + 'file://m.json', None, {}, [('work/m.json', '{"metadata":{"endpointPrefix":"mine","apiVersion":"1"},\n "é": 1}\n'.encode())]); yield case('configure add-model')
    yield case(add, None, {}, [('.aws/models/mine', b'')], words=['{"metadata":{"endpointPrefix":"mine","apiVersion":"1"}}'])


    yield from lenders(c, who)
    yield from settings()


ROLE = b'<%(n)sResponse><%(n)sResult><Credentials><AccessKeyId>A</AccessKeyId><SecretAccessKey>S</SecretAccessKey><SessionToken>t</SessionToken><Expiration>2030-01-02T03:04:05Z</Expiration></Credentials><AssumedRoleUser><AssumedRoleId>x</AssumedRoleId><Arn>arn:aws:sts::1:assumed-role/x/y</Arn></AssumedRoleUser></%(n)sResult></%(n)sResponse>'
def role(name, *more): return signin({}, others=[(200, XML, ROLE % {b'n': name}), *more, (200, XML, WHO)])


def at_paths(**k):
    """Answers by the last part of the path, each with its turns, and all else with who it is."""
    class S:
        turns = k,
        def __init__(self): self.left = {n: list(v) if isinstance(v, list) else [v] for n, v in k.items()}
        def __call__(self, method, path, headers, body):
            left = self.left.get(path.partition('?')[0].rpartition('/')[2], [(200, XML, WHO)])
            v = left.pop(0) if len(left) > 1 else left[0]
            return v if isinstance(v, tuple) else answer(v)
    return S


def lenders(c, who):
    """Where keys come from that aren't those of a sign-in."""
    keys, arn = '[default]\naws_access_key_id = AKIAFILE\naws_secret_access_key = filesecret\n', 'arn:aws:iam::1:role/x'
    base = f'{keys}[profile r]\nrole_arn = {arn}\nsource_profile = default\n'
    held = lambda ask, ends=9999, **more: ('.aws/cli/cache/%s.json' % hashlib.sha1(json.dumps(ask, sort_keys=True).encode()).hexdigest(), json.dumps({'Credentials': {'AccessKeyId': 'AKIAEXAMPLE', 'SecretAccessKey': 'secret/key+1', 'SessionToken': 'c', 'Expiration': zulu(ends), **more}}).encode())
    for how in ('', 'credential_cache = file\n', 'credential_cache = memory\n', 'credential_cache = Memory\n', 'credential_cache =\n', 'credential_cache = none\n'):
        yield c(who + ' --profile r', role(b'AssumeRole'), config=base + how); yield c(who + ' --profile r', role(b'AssumeRole'), config=base + how, files=[held({'RoleArn': arn})]); yield c(who, config=keys + how); yield c('configure list --profile r', role(b'AssumeRole'), config=base + how)
    yield c(who + ' --profile r', role(b'AssumeRole'), config=base, env={'AWS_CREDENTIAL_CACHE': 'memory'})
    for ends in (-10, 100, 850, 950): yield c(who + ' --profile r', role(b'AssumeRole'), config=base, files=[held({'RoleArn': arn}, ends)])
    for more in ('duration_seconds = 900\n', 'role_session_name = me\n', 'external_id = e\n', 'duration_seconds = x\n'): yield c(who + ' --profile r', role(b'AssumeRole'), config=base + more)
    yield c(who + ' --profile r', signin({}, others=[(200, XML, b'<AssumeRoleResponse><AssumeRoleResult></AssumeRoleResult></AssumeRoleResponse>')]), config=base); yield c(who + ' --profile r', signin({}, others=(403, XML, NO_CODE)), config=base)
    yield c(who + ' --profile r', signin({}, others=[(200, XML, ROLE % {b'n': b'AssumeRole'}), (400, XML, STALE), (200, XML, ROLE % {b'n': b'AssumeRole'}), (200, XML, WHO)]), config=base)
    # A token of someone else's.
    web = f'[default]\nrole_arn = {arn}\nweb_identity_token_file = {HOME}/token\n'
    for token in (b'tok', b'tok\n', b'', None):
        for more in ('', 'role_session_name = me\n'): yield c(who, role(b'AssumeRoleWithWebIdentity'), config=web + more, files=[('token', token)] if token is not None else [])
    yield c(who, role(b'AssumeRoleWithWebIdentity'), env={'AWS_ROLE_ARN': arn, 'AWS_WEB_IDENTITY_TOKEN_FILE': HOME + '/token'}, files=[('token', b'x')]); yield c(who, role(b'AssumeRoleWithWebIdentity'), env={'AWS_WEB_IDENTITY_TOKEN_FILE': HOME + '/token'}, files=[('token', b'x')])
    yield c(who, role(b'AssumeRoleWithWebIdentity'), config=web + 'credential_cache = memory\n', files=[('token', b'x')])
    # Containers.
    good, FULL = {'AccessKeyId': 'AKIAEXAMPLE', 'SecretAccessKey': 'secret/key+1', 'Token': 't', 'Expiration': '2030-01-02T03:04:05Z'}, 'AWS_CONTAINER_CREDENTIALS_FULL_URI'
    for turn in (good, {**good, 'AccountId': '123456789012'}, {**good, 'Expiration': '2020-01-02T03:04:05Z'}, *[{k: v for k, v in good.items() if k != n} for n in good], {}, answer({'code': 'c', 'message': 'no é'}, 400), (500, {}, b''), [(500, {}, b''), good], (200, {}, b'x'), (404, {}, b'<html>')):
        yield c(who, at_paths(keys=turn), env={FULL: 'STUB/keys'})
    for token in ('abc', 'a b', 'a\nb'): yield c(who, at_paths(keys=good), env={FULL: 'STUB/keys', 'AWS_CONTAINER_AUTHORIZATION_TOKEN': token}); yield c(who, at_paths(keys=good), env={FULL: 'STUB/keys', 'AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE': HOME + '/token'}, files=[('token', token.encode() + b'\n')])
    yield c(who, at_paths(keys=good), env={FULL: 'STUB/keys', 'AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE': HOME + '/none'})
    for place in ('http://example.com/x', 'http://10.0.0.1/x', 'ftp://127.0.0.1/', 'nothing', ''): yield c(who, at_paths(keys=good), env={FULL: place})
    # The machine.
    AT = {'AWS_EC2_METADATA_SERVICE_ENDPOINT': 'STUB/', 'AWS_EC2_METADATA_DISABLED': 'false'}
    machine = lambda v: type('S', (at_paths(token=(200, {'X-aws-ec2-metadata-token-ttl-seconds': '9'}, b'tok'), role=v), ), {'__init__': lambda self: super(type(self), self).__init__() or self.left.update({'': [(200, {}, b'role')]}), '__call__': lambda self, m, p, h, b: super(type(self), self).__call__(m, p if m != 'POST' else '/x', h, b)})
    for v in ({'Code': 'Success', **good}, {'Code': 'Success', **good, 'Expiration': '2020-01-02T03:04:05Z'}, [{**good, 'Expiration': '2020-01-02T03:04:05Z'}, good], {'Code': 'Failed', 'Message': 'no'}, *[{k: v for k, v in good.items() if k != n} for n in good], (500, {}, b''), (404, {}, b'')): yield c(who, machine(v), env=AT); yield c('configure list', machine(v), env=AT)
    yield c(who + ' --profile r', signin({}, others=[(200, XML, (ROLE % {b'n': b'AssumeRole'}).replace(b'2030', b'2020')), (200, XML, WHO)]), config=base)
    # A program.
    for out in (json.dumps({'Version': 1, 'AccessKeyId': 'AKIAEXAMPLE', 'SecretAccessKey': 'secret/key+1'}), json.dumps({'Version': 1, 'AccessKeyId': 'AKIAEXAMPLE', 'SecretAccessKey': 'secret/key+1', 'SessionToken': 't', 'Expiration': '2020-01-01T00:00:00Z'}), *[json.dumps({'Version': 1, 'AccessKeyId': 'AKIAEXAMPLE', 'SecretAccessKey': 'secret/key+1', 'SessionToken': 't', 'Expiration': zulu(n)}) for n in (100, 700, 800, 1000)], json.dumps({'Version': 1, 'SecretAccessKey': 'x'}), json.dumps({'Version': 2}), '{}', 'x', ''):
        yield c(who, config=f"[default]\ncredential_process = cat {HOME}/said\n", files=[('said', out.encode())])
    for n in 100, 500, 700, 800:  # The program can say it only once.
        yield c(who, config=f"[default]\ncredential_process = {HOME}/once\n", files=[('once', lambda path, n=n, ends=zulu(n): (open(path, 'w').write(f'#!/bin/sh\n[ -e {HOME}/did ] && {{ echo no >&2; exit 3; }}; touch {HOME}/did; # {n} \necho \'{{"Version": 1, "AccessKeyId": "AKIAEXAMPLE", "SecretAccessKey": "secret/key+1", "SessionToken": "t", "Expiration": "{ends}"}}\'\n'), os.chmod(path, 0o755)))])
    # The token of SSO.
    sso_at = f'[default]\nsso_account_id = 1\nsso_role_name = R\nregion = us-east-1\n'
    new, old = sso_at + f'sso_session = s\n[sso-session s]\nsso_region = us-east-1\nsso_start_url = {URL}\n', sso_at + f'sso_start_url = {URL}\nsso_region = us-east-1\n'
    lent = {'roleCredentials': {'accessKeyId': 'AKIAEXAMPLE', 'secretAccessKey': 'secret/key+1', 'sessionToken': 't', 'expiration': 1900000000000}}
    for config, name in (new, 's'), (old, URL):
        for ends in (-10, 100, 1000, 9999, None):
            for more in ({}, {'refreshToken': 'r', 'clientId': 'i', 'clientSecret': 's', 'registrationExpiresAt': zulu(99999)}, {'refreshToken': 'r', 'clientId': 'i', 'clientSecret': 's', 'registrationExpiresAt': zulu(-9)}):
                token = json.dumps({'startUrl': URL, 'region': 'us-east-1', 'accessToken': 'a', **({'expiresAt': zulu(ends)} if ends else {}), **more}).encode()
                yield c(who, at_paths(credentials=lent, token=TOKEN), config=config, files=[(f'.aws/sso/cache/{sha(name)}.json', token)])
                if more and ends in (-10, 100) and name == 's': yield c(who, at_paths(credentials=lent, token=denied('x', 'InvalidGrantException')), config=config, files=[(f'.aws/sso/cache/{sha(name)}.json', token)]); yield c(who, at_paths(credentials=lent, token=(500, {}, b'')), config=config, files=[(f'.aws/sso/cache/{sha(name)}.json', token)])
        token = json.dumps({'accessToken': 'a', 'expiresAt': zulu(9999)}).encode()
        for turn in (denied('x', 'UnauthorizedException', 401), denied('x', 'ForbiddenException', 403), {}, {'roleCredentials': {'accessKeyId': 'a'}}, (500, {}, b'')): yield c(who, at_paths(credentials=turn), config=config, files=[(f'.aws/sso/cache/{sha(name)}.json', token)])
        yield c(who, at_paths(credentials={'roleCredentials': {**lent['roleCredentials'], 'expiration': 1500000000000}}), config=config, files=[(f'.aws/sso/cache/{sha(name)}.json', token)])
        for text in (b'', b'{', b'[]', b'{}'): yield c(who, at_paths(credentials=lent), config=config, files=[(f'.aws/sso/cache/{sha(name)}.json', text)])
        yield c(who, at_paths(credentials=lent), config=config + '\n', files=[(f'.aws/sso/cache/{sha(name)}.json', token)]); yield c(who, at_paths(credentials=lent), config=config.replace('[default]\n', '[default]\ncredential_cache = memory\n'), files=[(f'.aws/sso/cache/{sha(name)}.json', token)])


def settings():
    """`configure get`, `set`, and the like, where they are new."""
    some = '# top\n[default]\nregion = us-east-1\ns3 =\n  addressing_style = path\n[sso-session s]\nsso_region = eu-west-1\n[services v]\ns3 =\n  endpoint_url = http://x\ndynamodb =\n    endpoint_url = http://y\n    other = 1\n[profile p]\noutput = text\n[sso-session "a b"]\nsso_region = x\n'.encode()
    def k(*words, files=(), config=some, env=None): return case('configure', None, env or {}, [('.aws/config', config)] + list(files), region=None, words=words)
    for name, keys in ('--sso-session', ('sso_region', 'sso_start_url', 'a.b')), ('--services', ('s3.endpoint_url', 's3', 'dynamodb.other', 'none.x', 'a.b.c')):
        for at in ('s', 'v', 'a b', 'new', '', 'x]y', 'n\nl'):
            for key in keys: yield k('get', key, name, at); yield k('set', key, 'new value', name, at)
    for words in (('--sso-session', 's', '--services', 'v'), ('--sso-session', 's', '--profile', 'p'), ('--services', 'v', '--profile', 'nope'), ('--profile', 'n\nl'), ('--profile', 'x]'), ('--sso-session',)): yield k('get', 'region', *words); yield k('set', 'region', 'x', *words)
    for value in ('a\nb', 'a\rb', '\n', 'a\n[default]\nx=1', 'tab\t', ' lead', '', 'é', 'a\x0bb', 'a\u2028b', 'a\x85b'):
        for key in ('region', 'aws_access_key_id', 'aws_session_token', 'aws_security_token', 's3.max_queue_size', 'profile.p.region', 'default.region', 'plugins.x', 'preview.y'): yield k('set', key, value)
        yield k('set', 'x' + value, 'y'); yield k('set', 's3.' + value, 'y')
    # Who else can read the keys.
    def with_mode(mode, text=b'[default]\naws_access_key_id = a\naws_secret_access_key = b\n'):
        def make(path): open(path, 'wb').write(text); os.chmod(path, mode)
        return [('.aws/credentials', make)]
    csv = ('work/k.csv', b'User Name,Access key ID,Secret access key\nme,AK,SK\nyou,AK2,SK2\n')
    for mode in (0o600, 0o644, 0o640, 0o604, 0o666, 0o660):
        yield k('set', 'aws_access_key_id', 'x', files=with_mode(mode)); yield k('set', 'region', 'x', files=with_mode(mode)); yield k('import', '--csv', 'file://k.csv', files=[csv, *with_mode(mode)]); yield k('get', 'aws_access_key_id', files=with_mode(mode)); yield k('list', files=with_mode(mode))
        yield k(files=[*with_mode(mode), ('stdin', b'AKNEW\nsecret\n\n\n')])
    for text in (b'ASIA\nsecret\ntoken\n\n\n', b'AKIA\nsecret\nus-east-1\njson\n', b'ASIA\n', b'ASIA\ns\n', b'\n\n\n\n\n', b'a\n\n\n\n'):
        for own in (b'[default]\naws_access_key_id = ASIAOLD0000\naws_secret_access_key = b\naws_session_token = oldtoken\n', b'[default]\naws_access_key_id = AKIAOLD\naws_secret_access_key = b\n', b''):
            yield k(files=[*with_mode(0o600, own), ('stdin', text)]); yield k('--profile', 'p', files=[*with_mode(0o600, own), ('stdin', text)])
    for form in ('process', 'env', 'env-no-export', 'powershell', 'windows-cmd', 'fish', 'nope'): yield k('export-credentials', '--format', form, env={'AWS_SESSION_TOKEN': "a'b$c"}); yield k('export-credentials', '--format', form, files=with_mode(0o600), env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''})
    for words in (('list',), ('list', '--profile', 'p'), ('list', '--profile', 'nope'), ('list-profiles',)): yield k(*words, env={'AWS_REGION': 'x', 'AWS_DEFAULT_REGION': 'y', 'AWS_PROFILE': 'p'}); yield k(*words)


def unb64(s): return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def proven(text, known):
    """What a proof says, when it was signed by the key that it names."""
    head, says, name = text.split('.')
    h, s = json.loads(unb64(head)), json.loads(unb64(says))
    key, raw = h['jwk'], unb64(name)
    # The reference leaves out the zeros that a number of a new key starts with.
    x, y = (unb64(key[k]).rjust(32, b'\0') for k in 'xy')
    # The DER of a public key on this curve, before its point.
    ec = awscrt.crypto.EC.new_key_from_der_data(bytes.fromhex('3059301306072a8648ce3d020106082a8648ce3d030107034200') + b'\4' + x + y)
    good = len(raw) == 64 and ec.verify(hashlib.sha256(f'{head}.{says}'.encode()).digest(), awscrt.crypto.EC.encode_raw_signature(awscrt.crypto.ECRawSignature(r=raw[:32], s=raw[32:])))
    near = abs(s['iat'] - time.time()) < 60
    point = key['x'] + '.' + key['y']
    return json.dumps(['signed' if good else 'NOT SIGNED', near, {**h, 'jwk': {**key, **({} if known else {'x': 0, 'y': 0})}}, {**s, 'iat': 0, 'jti': len(s['jti'])}, unb64(head).decode()[:30]]), point


def one(i):
    """Has the proof replaced by what it says, and the key that is kept by whether it is the one that signed."""
    points, near = [], diff.comparable
    def read(got):
        out = []
        for m, p, h, b in got:
            hs = []
            for k, v in h:
                if k == 'DPoP': v, point = proven(v, b'refresh_token' in b); points.append(point); v = re.sub(r'127\.0\.0\.1:\d+', 'STUB', v)
                hs.append((k, v))
            out.append((m, p, hs, b))
        return near(out)
    def key(m):
        pem = json.loads(b'"%s"' % m[1])
        if pem in (PEM, *SHORT): return b'"dpopKey": "THE OLD"'
        # One of 256 new keys of the reference starts with a zero that it leaves out, and is no use later.
        if base64.b64decode(''.join(pem.split('\n')[1:-2]) + '===')[5:7] == b'\4\x1f': return b'"dpopKey": "GOOD [30, 64, 64, 36, 28, 0]"'
        try:
            c = awscrt.crypto.EC.new_key_from_der_data(base64.b64decode(''.join(pem.split('\n')[1:-2]))).get_public_coords()
            shape = [len(l) for l in pem.split('\n')]
            return b'"dpopKey": "GOOD %s"' % json.dumps(shape).encode()
        except Exception as e: return b'"dpopKey": "%s"' % str(e).encode()
    old = sso.tidy
    # The keys end a while after the command began.
    near_end = lambda m: m[1] + (b'TIME' if abs(datetime.datetime.fromisoformat(m[2].decode()).timestamp() - time.time() - 900) < 60 else m[2])
    def tidy(b):
        b = re.sub(rb'(Expiration": "|EXPIRATION=)(20[^"\s]+)', near_end, b)
        b = re.sub(rb'(?<=botocore-session-)\d+', b'N', b)
        return old(re.sub(rb'(?<=match expected value )[0-9a-f-]{36}', b'STATE', re.sub(rb'"dpopKey": "([^"]*)"', key, b)))
    diff.comparable, sso.tidy = read, tidy
    words, turns, env, files = by_hand.JOBS[i]
    if not hasattr(sso.one, 'stub'): sso.one.stub = Stub()
    if any(v.startswith('STUB/') for v in env.values()): by_hand.JOBS[i] = words, turns, {k: v.replace('STUB', 'http://127.0.0.1:%d' % sso.one.stub.server.server_address[1]) for k, v in env.items()}, files
    # What is different is told with what led to it.
    given = {k: v for k, v in env.items() if k != 'PATH' and v and k != 'BROWSER'}, *[(n, f[:900]) for n, f, *_ in files if not callable(f)], *getattr(turns, 'turns', ())
    try: words, _, wrong = sso.one(i); return words, list(given), wrong
    finally: diff.comparable, sso.tidy = near, old


def telling(run):
    """The keys that are kept count too, by their names."""
    def whole(*a, **k):
        code, out, err = run(*a, **k); at = HOME + '/.aws/cli/cache'
        return code, out, err + ''.join(f'kept {n}\n' for n in sorted(os.listdir(at) if os.path.isdir(at) else []) if n.endswith('.json')).encode()
    return whole
diff.run_reference, diff.run_ours = telling(diff.run_reference), telling(diff.run_ours)


if __name__ == '__main__': main(cases, one)
