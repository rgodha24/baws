"""`lambda-web deploy`: what it prints, sends and packs, and the starter it writes.

    gen/py test/lambda_web.py [--show N] [--jobs N] [REGEX]
"""
import agents
from agents import *
from awscrt import checksums

ROLE = 'arn:aws:iam::123456789012:role/r'
TRUST = {'Version': '2012-10-17', 'Statement': [{'Effect': 'Allow', 'Principal': {'Service': 'lambda.amazonaws.com'}, 'Action': 'sts:AssumeRole'}]}
ARN = 'arn:aws:lambda:us-east-1:123456789012:web-function:web'
OLD = {'functionArn': ARN, 'revisionArn': ARN + ':1', 'revisionId': 'old1', 'description': 'was', 'kmsKeyArn': 'arn:aws:kms:us-east-1:1:key/k', 'state': 'Active', 'stateReason': '', 'createdAt': '2026-01-02T03:04:05Z',
       'buildConfig': {'codeConfig': {'s3Object': {'bucket': 'had', 'key': 'k/1.zip', 'versionId': 'v0'}}, 'runtimeConfig': {'runtime': 'nodejs24.x'}},
       'serviceConfig': {'executionRoleArn': ROLE, 'timeoutSeconds': 30, 'environmentVariables': {'A': '1', 'B': 'é'}, 'telemetryConfig': {'loggingConfig': {'logGroup': '/own', 'systemLogLevel': 'INFO'}}}}
def end(name='dev', mode='LatestRevision', **more): return {'functionArn': ARN, 'endpointArn': ARN + '/' + name, 'endpointName': name, 'endpointType': 'HomeRegion', 'domainName': f'{name}.example.com', 'authType': 'ApplicationManaged', 'autoDeploymentMode': mode, 'revisionWeights': [], 'regions': ['us-east-1'], 'state': 'Active', 'stateReason': 'why', 'regionalEndpoints': {}, 'createdAt': '2026-01-02T03:04:05Z', 'updatedAt': '2026-01-02T03:04:05Z', **more}
def pin(*ids): return [{'revisionId': i, 'weight': 100 // len(ids)} for i in ids]
def error(status, code, message='No.'): return status, {**JSON, 'x-amzn-ErrorType': code}, json.dumps({'message': message}).encode()
def xerror(status, code, message='No.'): return status, XML, f'<ErrorResponse><Error><Type>Sender</Type><Code>{code}</Code><Message>{message}</Message></Error><RequestId>r</RequestId></ErrorResponse>'.encode()
def serror(status, code): return status, XML, f'<Error><Code>{code}</Code><Message>No.</Message></Error>'.encode()
def role(trust=TRUST): return 200, XML, f'<R><GetRoleResult><Role><RoleName>r</RoleName><Arn>arn:aws:iam::123456789012:role/found</Arn><AssumeRolePolicyDocument>{urllib.parse.quote(trust if isinstance(trust, str) else json.dumps(trust))}</AssumeRolePolicyDocument></Role></GetRoleResult></R>'.encode()
MADE = 200, XML, b'<R><CreateRoleResult><Role><RoleName>r</RoleName><Arn>arn:aws:iam::123456789012:role/made</Arn></Role></CreateRoleResult></R>'


def world(old=None, ends=(), **over):
    """The services. `old` is the revision there is; `over` has answers in place of those by the name of a call: one, or one after the other."""
    left = {}
    def again(): left.update({k: list(v) if isinstance(v, list) else None for k, v in over.items()})
    def pick(name, usual):
        if name not in over: return usual() if callable(usual) else usual
        a = (left[name].pop(0) if len(left[name]) > 1 else left[name][0]) if left[name] is not None else over[name]
        return (200, JSON, json.dumps(a).encode()) if isinstance(a, dict) else a
    def ok(v, status=200): return status, JSON, json.dumps(v).encode()
    def answers(method, path, headers, body):
        text = body.decode('utf-8', 'replace'); path, _, query = path.partition('?')
        form = dict(urllib.parse.parse_qsl(text)) if 'form' in headers.get('Content-Type', '') else {}
        match form.get('Action'):
            case 'GetCallerIdentity': return pick('sts', (200, XML, b'<R><GetCallerIdentityResult><Account>123456789012</Account></GetCallerIdentityResult></R>'))
            case 'GetRole': return pick('role', xerror(404, 'NoSuchEntity'))
            case 'CreateRole': return pick('make_role', MADE)
            case 'PutRolePolicy': return pick('policy', (200, XML, b'<R/>'))
        if path.startswith('/2025-03-07/'):
            part = path.removeprefix('/2025-03-07/').split('/')
            if part[0] == 'tags': return pick('tag', (204, {}, b''))
            if len(part) == 1: return pick('create', ok({'functionArn': ARN}, 202))
            if len(part) == 2: return pick('get', ok({'functionArn': ARN, 'functionName': part[1]}) if old else error(404, 'ResourceNotFoundException'))
            if part[2] == 'list-revisions': return pick('revisions', ok({'revisions': [{k: old[k] for k in ('revisionArn', 'revisionId', 'state', 'stateReason', 'createdAt')}]} if old else {}))
            if part[2] == 'list-endpoints': return pick('endpoints', ok({'endpoints': list(ends)}))
            if part[2] == 'revisions': return pick('revise', ok({'functionArn': ARN, 'revisionArn': ARN + ':2', 'revisionId': 'new2'}, 202)) if method == 'POST' else pick('old', ok(old)) if part[3] == 'old1' else pick('revision', ok({**(old or OLD), 'revisionId': part[3], 'state': 'Active'}))
            if part[2] == 'endpoints': return pick('add', ok(end('new'), 202)) if method == 'PUT' else pick('change', ok(end(urllib.parse.unquote(part[3])), 202)) if method == 'PATCH' else pick('endpoint', ok(end(urllib.parse.unquote(part[3]), updateStatus='Successful')))
        if method == 'HEAD': return pick('bucket' if path.count('/') == 1 or path.endswith('/') and path.count('/') == 2 else 'object', (200, {'x-amz-version-id': 'v1'}, b''))
        if 'policy' in query: return pick('bucket_policy', (204, {}, b''))
        if 'versioning' in query: return pick('versioning', (200, {}, b''))
        if method == 'PUT' and path.count('/') > 1 and path.strip('/').count('/'): return pick('upload', (200, {'ETag': '"e"'}, b''))
        if method == 'PUT': return pick('make_bucket', (200, {}, b''))
        if method == 'POST' and query.startswith('uploads'): return pick('parts', (200, XML, b'<R><UploadId>u</UploadId></R>'))
        if method == 'POST': return pick('whole', (200, XML, b'<R><ETag>"e"</ETag></R>'))
        return 204, {}, b''
    answers.again = again
    return answers


def unpacked(path, headers, body):
    """The package, with 'now' for the time of what the run itself made. Its sum has to be its own."""
    out = []
    sums = {k.lower(): v for k, v in headers}
    if 'x-amz-checksum-crc64nvme' in sums and base64.b64encode(checksums.crc64nvme(body).to_bytes(8, 'big')).decode() != sums['x-amz-checksum-crc64nvme']: out.append('wrong sum')
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        for i in z.infolist():
            data = z.read(i)
            out.append((i.filename, 'now' if abs(time.mktime((*i.date_time, 0, 0, -1)) - time.time()) < 60 else i.date_time, oct(i.external_attr), i.compress_type, i.flag_bits, i.compress_size, i.create_version, data))
    return [(k, v) for k, v in headers if k.lower() not in ('x-amz-checksum-crc64nvme', 'x-amz-content-sha256')], repr(out).encode()


def comparable(seen, usual=agents.comparable):
    out = []
    for method, path, headers, body in seen:
        if body.startswith(b'PK\x03\x04') and zipfile.is_zipfile(io.BytesIO(body)): headers, body = unpacked(path, headers, body)
        out.append((method, path, headers, body))
    return usual(out)


class Clock:
    """The time as the reference sees it while it waits: a sleep is over at once, and has still lasted."""
    slept = 0
    def monotonic(self): return time.monotonic() + self.slept
    def sleep(self, seconds): self.slept += seconds


def begin():
    import awscli.customizations.lambdaweb.wait as waits
    waits.time = Clock()
    agents.comparable = comparable
    NUMBERS[:] = [(re.compile(rb'\d{8}T\d{6}Z-[0-9a-f]{8}(?=\.zip)'), b'WHEN')]


NODE = [('work/app/index.js', b'x'), ('work/app/package.json', b'{"name": "x"}')]
PY = [('work/app/main.py', b'app = 1\n'), ('work/app/requirements.txt', b'# none\n')]
DEPLOY = 'lambda-web deploy --name web '
APP = DEPLOY + '--code app '
NEW = APP + '--create --no-wait '
FULL = {'role': role()}
def files(*names, **more): return [('work/app/' + n, b'x') for n in names] + [('work/app/' + k, v.encode() if isinstance(v, str) else v) for k, v in more.get('text', {}).items()]


def lock(name): return [('work/app/' + name, lambda p: os.chmod(p, 0))]
def still(work):
    """Files as old as each other, on both sides."""
    for at, dirs, names in os.walk(work):
        for n in names: os.utime(os.path.join(at, n), (1780000001, 1780000001), follow_symlinks=False)


def cases():
    def c(line, answers=None, files=NODE, region='us-east-1', **more): return case(line, answers or world(**FULL), files=[*files, ('work', still)], region=None if '--region' in line else region, **more)
    there = world(OLD, [end()])
    # The arguments.
    for name in ('w', 'a' * 65, '-ab', 'ab_', 'a.b', '', 'é' * 3, 'ab', 'a' * 64, 'a' * 46, 'a' * 47, 'a_-b'): yield c(f"lambda-web deploy --code app --create --no-wait '--name={name}'", world())
    yield c('lambda-web deploy'); yield c(DEPLOY); yield c(DEPLOY + "--code ''"); yield c(DEPLOY + '--code none'); yield c(DEPLOY + '--code app/index.js'); yield c(NEW + '--region xx'); yield c(NEW + '--region us-east-1x')
    yield c(NEW, region=None); yield c(NEW, region='cn-north-1'); yield c(NEW, region='us-gov-west-1'); yield c(NEW, world(), region='eu-west-1'); yield c(NEW, world(), region='mx-new-1'); yield c(NEW, region='us-iso-east-1'); yield c(NEW + '--no-sign-request')
    yield c(NEW, env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}); yield c(NEW, world(sts=xerror(403, 'AccessDenied')))
    for e in ('A=1', 'A=1 --env B=2 --env A=3', 'A=', '=1', 'A', 'A=b=c', '1A=1', 'A-B=1', '_A=1', 'é=1', "'A B=1'", 'a1_=é', 'AWS_LAMBDA_NODEJS_ENTRYPOINT=index.js', 'file://none', 'file://app/index.js'): yield c(NEW + '--env ' + e); yield c(DEPLOY + '--env ' + e, there); yield c(NEW + '--tags ' + e)
    yield c(NEW + '--tags A= --tags B=2')
    for u in ('A', "' B '", "''", 'A --unset-env B', 'Z'): yield c(NEW + '--unset-env ' + u); yield c(DEPLOY + '--no-wait --unset-env ' + u, there); yield c(DEPLOY + '--no-wait --env A=2 --env C=3 --unset-env ' + u, there)
    for flag, values in (('timeout-seconds', (2, 3, 900, 901, 'x', -1)), ('max-concurrency-per-environment', (0, 1, 128, 129)), ('max-environments', (1, 2, 10000, 10001)), ('rate-limit', (-1, 0, 7, 99999999999)), ('activation-timeout', (0, -5, 1)), ('progress-frequency', (0, -5, 1))):
        for v in values: yield c(f'{NEW}--{flag} {v}'); yield c(f'{DEPLOY}--no-wait --{flag} {v}', there)
    for r in ('us-east-1', 'us-west-2', "' us-east-1 , us-east-1,'", 'us-east-1,us-west-2', 'xx', 'us-east-10', 'US-east-1', 'us-gov-west-1', ',', "''", 'a-b-1'):
        for t in ('', '--endpoint-type HomeRegion', '--endpoint-type MultiRegion', '--endpoint-type PerRegion'): yield c(f'{NEW}{t} --regions {r}')
    for t in ('MultiRegion', 'PerRegion', 'x'): yield c(f'{NEW}--endpoint-type {t}'); yield c(f'{NEW}--endpoint-type {t} --regions us-west-2 --auto-deployment-mode LatestRevision'); yield c(f'{NEW}--endpoint-type {t} --regions us-west-2 --auto-deployment-mode Disabled')
    for x in ('--auth-type IamAuth', '--auth-type x', '--auto-deployment-mode Disabled', "--description 'd é'", "--description ''", '--endpoint-name e', "--endpoint-name ''", '--revision-description r', '--kms-key-arn k', "--kms-key-arn ''", '--application-log-level DEBUG', '--application-log-level NO', '--system-log-level WARN --application-log-level FATAL', '--execution-role-arn ' + ROLE, '--execution-role-arn r', '--bucket-name mine', "--bucket-name ''"):
        yield c(NEW + x); yield c(DEPLOY + '--no-wait ' + x, there); yield c(DEPLOY + '--no-wait ' + x, world(OLD, [end(mode='Disabled', revisionWeights=pin('old1'), description='d é', authType='IamAuth')]))
    # The format of what is printed.
    for o in ('', '--output json', '--output text', '--output yaml', '--output table', '--query functionArn', '--query functionArn --output text', '--output yaml-stream', '--output off', '--query nope', "--query 'a['"):
        yield c(f'{NEW}{o}'); yield c(f'{APP}--create {o}'); yield c(f'{DEPLOY}{o}', there); yield c(f'{APP}--create {o} --endpoint-type PerRegion --regions us-west-2,us-east-1', world(**FULL, endpoint=end(regionalEndpoints={'us-west-2': {'domainName': 'w.example.com', 'state': 'Active'}, 'us-east-1': {'domainName': 'https://e.example.com'}, 'x': {}})))
    for f in ('json', 'text', 'yaml', 'table', 'legacy', 'enhanced'): yield c(f'{DEPLOY}--code none --cli-error-format {f}'); yield c(f'{APP} --cli-error-format {f}'); yield c(f'{NEW} --cli-error-format {f}', world(create=error(400, 'ValidationException'), **FULL)); yield c(f'{DEPLOY}--code none --cli-error-format {f} --color on')
    yield c(f'{NEW}', env={'AWS_DEFAULT_OUTPUT': 'text'})
    # Where Node.js begins.
    for f in ('index.js', 'index.mjs', 'index.cjs', 'server.js', 'server.mjs', 'server.cjs', 'dist/index.js', 'dist/server.js', 'build/index.js', 'build/server.js', 'other.js'): yield c(NEW, files=files(f)); yield c(NEW, files=files(f, 'package.json'))
    for j in ('{"main": "a.js"}', '{"main": "./a.js"}', '{"main": "lib/../a.js"}', '{"main": "no.js"}', '{"main": ""}', '{"main": 5}', '{"main": "/a.js"}', '{"main": "../app/a.js"}', '[]', '3', '{', '{"a": 1,\n "b" 2}', '', '\ufeff{"main": "a.js"}', '{"main": "a é.js"}', '{"a": 1}x', "{'a': 1}", '{"a":\r\n\r\n x}',
              *('{"exports": %s}' % e for e in ('"./a.js"', '"a.js"', '{".": "./a.js"}', '{".": {"import": "./no.js", "require": "./a.js"}}', '{".": {"require": "./a.js"}}', '{"import": "./a.js"}', '{"node": {"import": "./a.js"}}', '[null, "./a.js"]', '{"./x": "./a.js"}', '"../app/a.js"', '"/a.js"', 'null', '5', '{".": null, "import": "./a.js"}', '{"default": [{"x": 1}, {"module": "lib/b.js"}]}', '"./lib//b.js"', '[[[[[[[[["./a.js"]]]]]]]]]'))):
        yield c(NEW, files=files('a.js', 'a é.js', 'lib/b.js', text={'package.json': j})); yield c(NEW, files=files('a.js', 'lib/b.js', 'server.js', text={'package.json': j}))
    yield c(NEW, files=files('index.js', text={'package.json': b'\xff{}'})); yield c(NEW, files=files('index.js', 'package.json') + lock('package.json')); yield c(NEW, files=files('index.js', 'package.json/x'))
    for e in ('a.js', './a.js', 'lib/b.js', 'lib/../a.js', '../app/a.js', '/a.js', 'no.js', 'lib', "''", 'index.js', '.hidden.js', 'a.pem', "'a é.js'"): yield c(f'{NEW}--entry-point {e}', files=files('a.js', 'lib/b.js', '.hidden.js', 'a.pem', 'a é.js')); yield c(f'{APP}--no-wait --entry-point {e}', there, files=files('a.js', 'lib/b.js', 'index.js'))
    for e in ('a.js', './a.js', '.\\\\lib\\\\b.js', 'lib//b.js', '/a.js', '../a.js', 'no.js', './no.js', 'no.js#x', 'a.js?x', "' no.js'", 'lib', '.', 'c:/x.js', '//h/s/x.js', 'x/../a.js'):
        yield c(f"{NEW}--env AWS_LAMBDA_NODEJS_ENTRYPOINT={e}", files=files('a.js', 'lib/b.js')); yield c(f"{NEW}--entry-point a.js --env AWS_LAMBDA_NODEJS_ENTRYPOINT={e}", files=files('a.js', 'lib/b.js'))
        yield c(f'{APP}--no-wait', world({**OLD, 'serviceConfig': {**OLD['serviceConfig'], 'environmentVariables': {'AWS_LAMBDA_NODEJS_ENTRYPOINT': e.strip("'")}}}, [end()]), files=files('a.js', 'lib/b.js'))
    had = lambda name, value, runtime='nodejs24.x': world({**OLD, 'buildConfig': {**OLD['buildConfig'], 'runtimeConfig': {'runtime': runtime}}, 'serviceConfig': {**OLD['serviceConfig'], 'environmentVariables': {name: value, 'Z': 'z'}}}, [end()])
    for name, runtime, value, entry in (('AWS_LAMBDA_NODEJS_ENTRYPOINT', 'nodejs24.x', 'a.js', 'a.js'), ('AWS_LAMBDA_PYTHON_ENTRYPOINT', 'python3.15', 'app.x:y', 'main:app'), ('AWS_LAMBDA_PYTHON_ENTRYPOINT', 'python3.15', 'no:y', 'main:other'), ('AWS_LAMBDA_PYTHON_ENTRYPOINT', 'python3.15', 'bad', 'main.py')):
        for x in ('', f'--entry-point {entry}', f'--unset-env {name}', f'--unset-env {name} --entry-point {entry}', f'--env {name}={value}', f'--env {name}={value} --entry-point {entry}', f'--env {name}={value} --unset-env {name}'): yield c(f'{APP}--no-wait {x}', had(name, value, runtime), files=files('a.js', 'index.js', 'app/x.py', 'main.py')); yield c(f'{DEPLOY}--no-wait {x}', had(name, value, runtime))
    # Where Python begins.
    for f in ('main.py', 'app.py', 'application.py', 'asgi.py', 'wsgi.py', 'server.py', 'src/main.py', 'app/main.py', 'x.py', 'setup.py', 'manage.py', 'Pipfile', 'uv.lock'): yield c(NEW, files=files(f)); yield c(f'{NEW}--runtime python', files=files(f))
    for t in ('app = 1', 'app=1', 'app: X = 1', 'app : X=1', 'app: X', 'application = 1', 'application=app=1', ' app = 1', 'def app(): pass', 'async def app(x): pass', 'async  def  application(): pass', 'class application: pass', 'class App: pass', 'def apps(): pass', 'from x import app', 'from .x import y, application', 'from x import application as z', 'import app', 'import application, app', 'import app, application', 'import appx',
              'from x import (\n app)', 'def create_app():\n  app = 1', '# app = 1', '', 'x = 1\napp = 2', 'x\rapplication = 1', 'app\n\n= 1', 'app == 1', 'x = app = 1', 'from  x  import  y ,app', 'importapp', 'import my_app', 'import a.app', 'app:=1', 'class\napp', 'éapp = 1', 'import éapp', 'from x import application # app'):
        yield c(NEW, files=files('requirements.txt', text={'main.py': t})); yield c(f'{NEW}--entry-point lib/m.py', files=files('requirements.txt', text={'lib/m.py': t}))
    yield c(NEW, files=files(text={'main.py': b'\xffapp = 1'})); yield c(NEW, files=files('main.py') + lock('main.py'))
    for e in ('main:app', 'main:other', 'pkg.mod:app', 'pkg:app', 'space:app', 'none:app', 'asgi:main:app', 'wsgi:pkg.mod:a.b', 'x:main:app', 'main', ':app', 'main:', 'a:b:c:d', 'main.py', 'main.py:app', 'main.py:x.y', 'pkg/mod.py', 'pkg/mod.py:app', './pkg/mod.py', 'pkg/../main.py', '../app/main.py', '/main.py', 'asgi:main.py', 'asgi:main.py:app', 'asgi:pkg/mod.py', 'my-mod.py', 'class.py', 'class:app', 'main:class', '1a:app', 'main:1', 'pkg/__init__.py', '__init__.py', 'no.py', 'pkg/mod', 'pkg/mod:app', 'é:app', 'main.py:', 'main:app:', 'pkg/mod.pyx:a', "''"):
        yield c(f"{NEW}--runtime python --entry-point {e}", files=files('main.py', 'pkg/mod.py', 'pkg/__init__.py', 'space/a.py', 'my-mod.py', 'class.py', '__init__.py', 'é.py')); yield c(f"{NEW}--runtime python --env AWS_LAMBDA_PYTHON_ENTRYPOINT={e}", files=files('main.py', 'pkg/mod.py', 'pkg/__init__.py', 'space/a.py', 'é.py'))
    site = "os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'site.settings.x')"
    for t in (site, site.replace("'", '"'), site.replace(', ', ' ,\n '), site.replace('site', '1x'), site.replace('site.', 'lib.'), 'DJANGO_SETTINGS_MODULE', '', b'\xff', "DJANGO_SETTINGS_MODULE', x\nDJANGO_SETTINGS_MODULE','site'"):
        for more in (('site/asgi.py',), ('site/wsgi.py',), ('site/wsgi.py', 'site/asgi.py'), ('lib/settings.py', 'lib/wsgi.py'), ('lib/settings/x.py', 'lib/asgi.py', 'site/settings.py'), ()): yield c(NEW, files=files(*more, text={'manage.py': t}))
    # Runtimes.
    for r in ('node', 'nodejs', 'nodejs24.x', 'nodejs22.x', 'python', 'python3.15', 'python3.13', 'python3', 'ruby3', 'Python', "''"):
        for f in (NODE, PY, NODE + PY, files('x')): yield c(f'{NEW}--runtime {r}', files=f)
        yield c(f'{APP}--no-wait --runtime {r}', there); yield c(f'{DEPLOY}--no-wait --runtime {r}', there); yield c(f'{DEPLOY}--hello-world --no-wait --runtime {r}', files=[]); yield c(f'{APP}--no-wait', had('Z', 'z', r.strip("'")), files=PY); yield c(f'{APP}--no-wait', had('Z', 'z', r.strip("'"))); yield c(f'{DEPLOY}--no-wait', had('Z', 'z', r.strip("'")))
    yield c(NEW, files=NODE + PY); yield c(APP + '--no-wait', there, files=NODE + PY)
    # Dependencies.
    wheel = lambda *tags, pure='false': 'Wheel-Version: 1.0\nRoot-Is-Purelib: %s\n%s' % (pure, ''.join(f'Tag: {t}\n' for t in tags))
    for name, t in (('requirements.txt', 'flask'), ('requirements.txt', '--index-url x\n'), ('requirements.txt', '-r x'), ('requirements.txt', '--requirement=x'), ('requirements.txt', '-e .'), ('requirements.txt', '-rx'), ('requirements.txt', '  # x\n\n x\n'), ('requirements.txt', b'\xff'), ('uv.lock', ''), ('poetry.lock', ''), ('Pipfile.lock', ''), ('Pipfile', ''), ('pyproject.toml', '[project]\ndependencies = ["a"]'),
                    ('pyproject.toml', 'dependencies = []'), ('pyproject.toml', "x = 1\n\n  dependencies=[\n  # x\n 'a']"), ('pyproject.toml', "dependencies=[\n\n 'a']"), ('pyproject.toml', '[tool.poetry.dependencies]\npython = "3"'), ('pyproject.toml', '[tool.poetry.dependencies]\n# x\n"python"="3"\nflask = "1"\n[x]'), ('pyproject.toml', '[x]\nflask = 1'), ('pyproject.toml', b'\xff')):
        for more in ((), ('uv.lock',), ('requirements.txt',), ('pyproject.toml',)):
            if name not in more: yield c(f'{NEW}--runtime python', files=files('main.py', *more, text={name: t}), env={'PATH': '/none'})
    yield c(NEW, files=files('main.py', text={'requirements.txt': 'a'}) + [('bin/uv', lambda p: (open(p, 'w').close(), os.chmod(p, 0o755)))], env={'PATH': HOME + '/bin'})
    for tags in (('cp315-cp315-manylinux_2_28_aarch64',), ('cp315-cp315-macosx_11_0_arm64',), ('cp313-cp313-manylinux2014_aarch64',), ('cp39-abi3-manylinux2014_aarch64',), ('cp316-abi3-linux_aarch64',), ('cp315-none-any',), ('py3-none-any',), ('cp315-cp315t-linux_aarch64',), ('odd',), ('cp315-cp315-musllinux_1_2_aarch64', 'cp315-cp315-manylinux_2_17_x86_64'), ('cp313-cp313-any', 'cp313-cp313-win_amd64'), (), ('cp315-cp315-manylinux_aarch64',), ('cp315-cp315-manylinux-x_aarch64',)):
        for r in ('python', 'python3', 'python3.13'): yield c(f'{NEW}--runtime {r}', files=files('main.py', text={'a-1.dist-info/WHEEL': wheel(*tags)}), env={'PATH': '/none'})
        yield c(f'{NEW}--runtime python', files=files('main.py', text={'a-1.dist-info/WHEEL': wheel(*tags, pure='TRUE')}))
    yield c(NEW, files=files('main.py', '.x.dist-info/WHEEL', 'z.dist-info', text={f'{n}.dist-info/WHEEL': wheel('cp3-cp3-win32') for n in 'gfedcab'}))
    # What is packed.
    odd = files('index.js', '.env', '.env.local', '.git/x', 'a/.git/x', 'a/b.pyc', 'a/__pycache__/x', 'k.PEM', 'x.key', 'id_rsa', 'id_rsa.pub', '.npmrc', '.next/a/.b', '.next/.env', '.yarn/x', 'node_modules/.cache/x', 'a/node_modules/.cache/x', 'node_modules/m/index.js', '.hid/x', '.hid2', 'a/.hid3', 'a/.hid4', '.hid5', '.hid6', '.pnp.cjs', '.DS_Store', '.venv/x', 'venv/x', '.coverage', 'e.egg-info/x', '.aws/credentials', 'big é.txt')
    for x in ('', '--include-hidden-files', '--force-include .env', '--force-include .env --force-include k.PEM --force-include ./.env', '--force-include .git/x', '--force-include .hid/x', '--force-include .hid/x --include-hidden-files', '--force-include none', '--force-include a', '--force-include ../app/.env', '--force-include /x', "--force-include ''", '--force-include .', '--force-include index.js', '--force-include l', '--runtime python --entry-point m:x', '--entry-point .next/a/.b', '--entry-point .hid2', '--entry-point .hid2 --include-hidden-files', '--entry-point a/.hid3'):
        yield c(NEW + x, files=odd + files('m.py') + link('work/app/l', 'index.js')); yield c(APP + '--no-wait ' + x, there, files=odd + files('m.py'))
    yield c(NEW, files=files('index.js') + sum((link(f'work/app/l{i}', t) for i, t in enumerate(('index.js', 'none', '.', '..', '/', 'index.js'))), [])); yield c(NEW + '--runtime python', files=files('main.py') + link('work/app/l', 'x')); yield c(NEW, files=files('real.js') + link('work/app/index.js', 'real.js'))
    yield c(NEW + '--entry-point server.js', files=files('server.js', 'index.js')); yield c(NEW + '--entry-point server.js', files=files('server.js') + link('work/app/index.js', 'x')); yield c(NEW, files=files('index.js', 'a/b') + shut('work/app/a', 0)); yield c(NEW, files=files('index.js', 'a') + lock('a'))
    yield c(DEPLOY + '--code ./app/ --create --no-wait'); yield c(DEPLOY + '--code ../work//app --create --no-wait --entry-point no'); yield c(NEW, files=files('index.js/x')); yield c(NEW, files=files('index.js', text={'big': random.Random(1).randbytes(9000000)}), answers=world(**FULL, upload=(200, {'ETag': '"e"'}, b'')))
    yield c(NEW, files=files('index.js', text={'big': random.Random(1).randbytes(9000000)}), answers=world(**FULL, upload=serror(403, 'AccessDenied')))
    # The bucket and the role.
    for status in (200, 400, 403, 404, 500):
        yield c(NEW, world(bucket=(status, {}, b''), **FULL)); yield c(NEW + '--bucket-name mine', world(bucket=(status, {}, b''), **FULL)); yield c(NEW, world(bucket=(status, {}, b''), **FULL), region='eu-west-1')
    gone = {'bucket': (404, {}, b''), **FULL}
    for code in ('AccessDenied', 'TooManyBuckets', 'BucketAlreadyOwnedByYou', 'BucketAlreadyExists'): yield c(NEW, world(**gone, make_bucket=serror(409, code)))
    yield c(NEW, world(**gone, bucket_policy=serror(403, 'AccessDenied'))); yield c(NEW, world(**gone, versioning=serror(403, 'AccessDenied'))); yield c(NEW, world(**FULL, upload=serror(403, 'AccessDenied'))); yield c(NEW, world(**FULL, object=(403, {}, b''))); yield c(NEW, world(**FULL, object=(200, {}, b''))); yield c(APP + '--no-wait', world(OLD, [end()], object=(200, {}, b'')))
    say = lambda who, **more: role({'Statement': [{'Effect': 'Allow', 'Principal': who, **more}]})
    for r in (role({}), role({'Statement': TRUST['Statement'][0]}), say('*'), say({'Service': ['x', 'lambda.amazonaws.com']}), say({'Service': ['x', 5]}), say({'AWS': "it's"}), say({'Service': 'lambda.amazonaws.com'}, Effect='Deny'), say({}), role('{'), role('[]'), xerror(403, 'AccessDenied'), xerror(400, 'Odd')):
        yield c(NEW, world(role=r)); yield c(NEW, world(role=[xerror(404, 'NoSuchEntity'), r], make_role=xerror(409, 'EntityAlreadyExists')))
        yield c(f'{NEW}--execution-role-arn {ROLE}', world(role=r)); yield c(f'{DEPLOY}--no-wait --execution-role-arn {ROLE}', world(OLD, [end()], role=r))
    yield c(NEW, world(make_role=xerror(409, 'EntityAlreadyExists'))); yield c(NEW, world(make_role=xerror(403, 'AccessDenied'))); yield c(NEW, world(policy=xerror(403, 'AccessDenied'))); yield c(f'{DEPLOY}--no-wait --execution-role-arn {ROLE}', there)
    # Making it.
    yield c(NEW, world(get=error(403, 'AccessDeniedException'))); yield c(NEW, world(**FULL, create=error(400, 'ValidationException', 'Bad'))); yield c(NEW, world(**FULL, create=[error(400, 'ValidationException', 'The role cannot be assumed; retry'), {'functionArn': ARN}])); yield c(NEW, world(**FULL, create={}))
    yield c(NEW + '--endpoint-name slow', world(**FULL, create=error(400, 'ValidationException', 'It cannot be assumed'))); yield c(APP + '--no-wait'); yield c(APP + '--no-wait', files=NODE + [('stdin', b'\n')])
    yield c(APP + '--create'); yield c(APP + '--create --endpoint-name e'); yield c(APP + '--create', world(**FULL, endpoint=[end(state='Creating'), end()])); yield c(APP + '--create --progress-frequency 2', world(**FULL, endpoint=[end(state='Creating'), end()])); yield c(APP + '--create --progress-frequency 60', world(**FULL, endpoint=[end(state='Creating'), end()])); yield c(APP + '--create --activation-timeout 1', world(**FULL, endpoint=end(state='Creating')))
    yield c(APP + '--create', world(**FULL, endpoint=end(state='Failed'))); yield c(APP + '--create', world(**FULL, endpoint={k: v for k, v in end(state='Failed').items() if k != 'stateReason'})); yield c(APP + '--create', world(**FULL, endpoint=error(403, 'AccessDeniedException'))); yield c(APP + '--create --activation-timeout 1', world(**FULL, endpoint=error(429, 'TooManyRequestsException'))); yield c(APP + '--create', world(**FULL, endpoint=end(domainName='')))
    # A new revision.
    for x in ('', '--no-wait', '--no-wait --timeout-seconds 9 --max-concurrency-per-environment 5 --application-log-level WARN --system-log-level DEBUG --revision-description r --kms-key-arn k --runtime nodejs22.x --env A=9 --unset-env B', '--no-wait --tags A=1 --tags B='):
        yield c(DEPLOY + x, there); yield c(APP + x, there); yield c(DEPLOY + x, world(OLD)); yield c(APP + x, world(OLD, [end(mode='Disabled', revisionWeights=pin('old1'))])); yield c(DEPLOY + x, world(OLD, [end('a', 'Disabled', revisionWeights=pin('a', 'b')), end('b', 'Disabled')])); yield c(DEPLOY + x, world(OLD, [end('a', 'Disabled'), end('b')])); yield c(DEPLOY + x + ' --endpoint-name a', world(OLD, [end('a', 'Disabled', revisionWeights=pin('new2')), end('b')]))
        yield c(DEPLOY + x + ' --endpoint-name new', there); yield c(DEPLOY + x + ' --endpoint-name new --create', there); yield c(DEPLOY + x + ' --endpoint-name new --create --auto-deployment-mode Disabled --rate-limit 0 --max-environments 5', there); yield c(DEPLOY + x + ' --endpoint-name new --create', world(OLD, add=error(400, 'ValidationException')))
    for bare in ({'buildConfig': {}}, {'buildConfig': {'runtimeConfig': {'runtime': 'nodejs24.x'}}}, {'buildConfig': {'codeConfig': {'s3Object': {'bucket': 'b', 'key': 'k'}}}}, {'serviceConfig': {}}, {'serviceConfig': {'executionRoleArn': ROLE}}, {'kmsKeyArn': ''},
                 *({'errors': [{'attribute': 'x'}, {'attribute': 'serviceConfig.environmentVariables', **e}]} for e in ({}, {'errorCode': 'C', 'errorMessage': 'It is bad'}, {'errorMessage': 'Bad! '}, {'errorCode': 'C', 'errorMessage': 'Bad.'})), {'errors': [{'attribute': 'x'}]}):
        for x in (DEPLOY, APP): yield c(x + '--no-wait --env X=1 --application-log-level WARN', world({**OLD, **bare}, [end()])); yield c(f'{x}--no-wait --runtime python --execution-role-arn {ROLE}', world({**OLD, **bare}, [end()], **FULL), files=PY)
    some = lambda *rows: {'revisions': [{'revisionArn': 'a', 'revisionId': i, 'state': s, 'stateReason': '', **({'createdAt': t} if t else {})} for i, s, t in rows]}
    for r in (some(), some(('a', 'Failed', 5), ('b', 'Active', 1), ('c', 'Active', 3)), some(('a', 'Failed', 5), ('b', 'Creating', 7)), some(('a', 'Active', None), ('b', 'Active', 1)), some(('a', 'Active', 2), ('b', 'Active', 2)), some(('a', 'Failed', None), ('b', 'Failed', None)), {}): yield c(DEPLOY + '--no-wait', world(OLD, [end()], revisions=r))
    yield c(DEPLOY + '--no-wait', world(OLD, revisions=error(403, 'AccessDeniedException'))); yield c(DEPLOY + '--no-wait --endpoint-name b', world(OLD, endpoints=[{'endpoints': [end('a')], 'nextToken': 't'}, {'endpoints': [end('b')]}])); yield c(DEPLOY + '--no-wait', world(OLD, endpoints={}))
    for s in ('Creating', 'Failed', 'Active', ''): yield c(DEPLOY + '--no-wait', world(OLD, [end(state=s)]))
    wide = end(endpointType='PerRegion', mode='Disabled', regions=['us-east-1', 'us-west-2'], regionalEndpoints={'us-west-2': {'domainName': 'w'}, 'us-east-1': {'domainName': 'e'}})
    for x in ('--endpoint-type PerRegion', '--endpoint-type HomeRegion', '--regions us-west-2', '--regions us-west-2,us-east-1', '--regions us-west-2 --endpoint-type MultiRegion', '--auto-deployment-mode LatestRevision', '--auto-deployment-mode Disabled', '--auth-type IamAuth --description x --max-environments 9 --rate-limit 0'):
        yield c(DEPLOY + '--no-wait ' + x, world(OLD, [wide])); yield c(DEPLOY + '--no-wait ' + x, there); yield c(DEPLOY + '--no-wait ' + x, world(OLD)); yield c(DEPLOY + x, world(OLD, [end(scalingConfig={'maxEnvironments': 9}, throttleConfig={'rateLimit': 0}, description='x')]))
    yield c(DEPLOY + '--tags A=1', world(OLD, [end()], tag=error(403, 'AccessDeniedException', 'No  way.\n Sorry..'))); yield c(DEPLOY + '--no-wait --tags A=1', world(OLD, [end()], tag=error(400, 'ValidationException', '')))
    yield c(APP + '--no-wait', world(OLD, [end()], revise=error(400, 'ValidationException'))); yield c(DEPLOY + '--no-wait', world(OLD, [end()], revise=error(400, 'ValidationException'))); yield c(DEPLOY + '--no-wait', world(OLD, [end()], revise={'functionArn': 'a'}))
    pinned = [end(mode='Disabled', revisionWeights=pin('old1'))]
    for state in ({'state': 'Failed', 'stateReason': 'Broken.'}, {'state': 'Creating', 'stateReason': ''}):
        for x in ('', '--no-wait'): yield c(DEPLOY + '--activation-timeout 1 ' + x, world(OLD, pinned, revision={**OLD, **state})); yield c(DEPLOY + '--activation-timeout 1 --create --endpoint-name new ' + x, world(OLD, pinned, revision={**OLD, **state}))
    race = error(409, 'ConflictException', 'There is a Newer update of it')
    for change in (race, [race, end()], error(409, 'ConflictException', 'Other'), error(409, 'Other', 'newer update')): yield c(DEPLOY, world(OLD, pinned, change=change))
    yield c(DEPLOY + '--no-wait', world(OLD, pinned, change=[race, end()], endpoint=end(mode='Disabled', revisionWeights=pin('new2')))); yield c(DEPLOY + '--no-wait', world(OLD, pinned, change=[race, end()], endpoint=end(mode='Disabled', revisionWeights=pin('x', 'y'))))
    for s in ({'updateStatus': 'InProgress'}, {'updateStatus': 'Failed', 'updateStatusReason': 'x'}, {'updateStatus': 'Failed'}, {}): yield c(DEPLOY + '--activation-timeout 1', world(OLD, pinned, endpoint=end(**s)))
    # The starter.
    hello = DEPLOY + '--hello-world --no-wait '
    for r in ('', '--runtime python'):
        yield c(hello + r, files=[]); yield c(hello + r + ' --code new/deep', files=[]); yield c(hello + r + ' --code there', files=folder('work/there')); yield c(hello + r + ' --code app'); yield c(hello + r + ' --code app/index.js'); yield c(hello + r + ' --code there', files=folder('work/there') + shut('work/there')); yield c(hello + r + ' --code ro/new', files=folder('work/ro') + shut('work/ro', 0o555)); yield c(hello + r + ' --code there', files=folder('work/there') + shut('work/there', 0o555)); yield c(hello + r, there, files=[])
        for name in ('ab', 'a' * 30, 'a-b_' * 15 + 'cd'): yield c(f'lambda-web deploy --hello-world --no-wait {r} --name {name}', files=[])
    for x in ('--entry-point a', '--force-include a', '--include-hidden-files', '--env A=1', '--unset-env A', '--runtime nodejs22.x', '--create', '--env AWS_LAMBDA_NODEJS_ENTRYPOINT=x.ts', '--env AWS_LAMBDA_NODEJS_ENTRYPOINT=server.ts', '--endpoint-type PerRegion'): yield c(hello + x, files=[])


if __name__ == '__main__': agents.main(cases, begin)
