"""`cloudformation deploy` and `package`.

    gen/py test/cfn.py [--show N] [REGEX]

`@STUB@` in a word, a variable or a file is where the stub answers: the client of the store of these commands doesn't get `--endpoint-url`.
Made the same on both sides before comparing: the seconds in the names of change sets and the time in their description, signatures on a curve
(each is checked with its key first), the time of now that `validate-logs` uses where no end is given,
the time a token for `login` ends, but not how long that is said to be, the order in sets that `ddb` sends, which is by chance in the reference,
and the name of the input that is read, which is a number in the harness.
"""
import base64, by_hand, copy, datetime, gzip, hashlib, io, random, subprocess, tempfile, zipfile
from by_hand import *
from awscrt.crypto import EC, RSA, RSASignatureAlgorithm

T0 = 1577836800
STORE = {'AWS_ENDPOINT_URL': '@STUB@', 'AWS_ENDPOINT_URL_S3': '@STUB@'}
IDL = 'arn:aws:cloudformation:us-east-1:123456789012:changeSet/c/1'


class Bucket:
    """Enough of S3 for these: what was put is there."""
    status, code = 0, ''
    def __init__(self): self.held = set()
    def __call__(self, method, path, headers, body):
        p = path.partition('?')[0]
        if method == 'HEAD': return (200, {}, b'') if p in self.held else (404, {}, b'')
        if self.status: return self.status, XML, f'<Error><Code>{self.code}</Code><Message>told</Message></Error>'.encode()
        if method == 'POST' and 'uploads' in path: return 200, XML, b'<InitiateMultipartUploadResult><UploadId>u1</UploadId></InitiateMultipartUploadResult>'
        if method == 'POST': return 200, XML, b'<CompleteMultipartUploadResult><ETag>"e"</ETag></CompleteMultipartUploadResult>'
        self.held.add(p); return 200, {'ETag': '"e"'}, b''
def broken(status, code): return type('Broken', (Bucket,), {'status': status, 'code': code})


YAMLS = {
    'plain': 'Resources:\n  B:\n    Type: AWS::S3::Bucket\n',
    'comments': '# top\nA: 1 # one\n# mid\nB: [1, 2]   # two\n',
    'anchors': 'A: &a {x: 1, y: [1, 2]}\nB: *a\nC:\n  <<: *a\n  z: 2\n',
    'short': 'A: !Ref B\nB: !Sub "${A}-x"\nC: !GetAtt A.B.C\nD: !GetAtt [A, B]\nE: !Join ["", [a, !Ref b]]\nF: !If [c, !Ref "AWS::NoValue", 1]\nG: !Sub\n  - "${x}"\n  - {x: 1}\nH: !Condition c\nI: !Cidr {a: 1, b: 2}\n',
    'long': 'A:\n  Fn::Join:\n    - ""\n    - - a\n      - Ref: b\n  Fn::GetAtt: [a, b]\n',
    'scalars': 'a: yes\nb: No\nc: on\nd: true\ne: ~\nf: null\ng:\nh: 1.5\ni: 1e3\nj: 0x1f\nk: 0o17\nl: 017\nm: 1_000\nn: .inf\no: -.INF\np: .nan\nq: "1"\nr: \'x\'\ns: 1:30\nt: +5\nu: 0b11\nv: 2012-10-17\nw: "2012-10-17"\nx: 2001-12-14t21:59:43.10-05:00\ny: 1.0\nz: 1.0e+20\n',
    'blocks': 'a: |\n  one\n  two\nb: >\n  one\n  two\n\n  three\nc: |-\n  x\nd: |+\n  x\n\ne: |2\n    x\nf: "a\\nb\\t\\u00e9\\x01"\ng: \'it\'\'s\'\n',
    'words': 'a: "x: y"\nb: "- x"\nc: "# x"\nd: "x #y"\ne: "@x"\nf: "%x"\ng: "a, b"\nh: "[a"\ni: " lead"\nj: "trail "\nk: ""\nl: "="\nm: "<<"\nn: "é ü 日本 😀"\no: "!x"\np: "&x"\nq: "*x"\nr: "?"\ns: "-"\nt: "a:"\nu: ":a"\nv: "null"\nw: "0123"\nx: "1e5"\n',
    'wide': 'a: ' + 'word ' * 60 + '\nb: ' + 'x' * 200 + '\nc: "' + "it's " * 50 + '"\nd: |\n' + ''.join('  line %d %s\n' % (i, 'w ' * 50) for i in range(4)) + '? ' + 'k' * 140 + '\n: v\n',
    'keys': '1: a\ntrue: b\n~: c\n1.5: d\n"x y": e\n? [a, b]\n: f\n2012-10-17: g\n',
    'flow': 'a: {b: [c, {d: e}], f: }\ng: []\nh: {}\ni: [ [ ], { } ]\nj: [a: 1, b]\n',
    'bin': 'a: !!binary aGVsbG8=\nb: !!str 5\nc: !!int "5"\nd: !!float 5\n',
    'tagged map': 'A: !Transform {Name: "AWS::Include", Parameters: {Location: s3://a/b}}\nB: !X\n  z: 1\n  a: 2\n',
    'multi': 'a: 1\n---\nb: 2\n', 'marks': '---\na: 1\n...\n', 'crlf': 'a: 1\r\nb: |\r\n  x\r\n  y\r\n', 'scalar': 'just text', 'number': '5', 'list': '- a\n- b: c\n  d: e\n-\n  - x\n', 'empty': '', 'only comment': '# x\n',
    'json': '{"B": {"z": 1, "a": [1, 2.50, true, null, "x"]}, "A": "é\\n"}', 'json with comma': '{"B": 1,}', 'json tabs': '{\n\t"a": 1\n}', 'bom': '\ufeffa: 1\n',
    'tab': 'a:\n\tb: 1\n', 'twice': 'a: 1\na: 2\n', 'no anchor': 'a: *x\n', 'open': 'a: [1, 2\n', 'indent': 'a: 1\n  b: 2\n', 'quote': 'a: "x\n', 'at': 'a: @x\n', 'percent': 'a: %x\n', 'dash': 'a: - b\n', 'colon': 'a: b: c\n', 'escape': 'a: "\\q"\n', 'control': 'a: \x01\n', 'close': 'a: ]\n', 'comma': 'a: [1,,2]\n', 'merge bad': 'a:\n  <<: 1\n', 'bad ref': 'A: !Ref [a]\nB: !GetAtt {a: 1}\n',
    'long key': 'a' * 1030 + ': 1\n', 'tilde': 'a: ~x\n', 'handle': 'a: !e!x 1\n', 'verbatim': 'a: !<tag:x> 1\n', 'getatt dots': 'a: !GetAtt A\nb: !GetAtt A.B\n', 'inner doc': 'A:\n  P: |\n    #!/bin/bash -xe\n    echo "x: $y"  \n\n    yum update\n',
}

KINDS = {'AWS::Serverless::Function': ('CodeUri',), 'AWS::Serverless::Api': ('DefinitionUri',), 'AWS::AppSync::GraphQLSchema': ('DefinitionS3Location',), 'AWS::AppSync::Resolver': ('RequestMappingTemplateS3Location', 'ResponseMappingTemplateS3Location'),
         'AWS::AppSync::FunctionConfiguration': ('RequestMappingTemplateS3Location', 'ResponseMappingTemplateS3Location'), 'AWS::ApiGateway::RestApi': ('BodyS3Location',), 'AWS::Lambda::Function': ('Code',), 'AWS::ElasticBeanstalk::ApplicationVersion': ('SourceBundle',),
         'AWS::CloudFormation::Stack': ('TemplateURL',), 'AWS::Serverless::Application': ('Location',), 'AWS::Serverless::LayerVersion': ('ContentUri',), 'AWS::Lambda::LayerVersion': ('Content',), 'AWS::Glue::Job': ('Command.ScriptLocation',),
         'AWS::StepFunctions::StateMachine': ('DefinitionS3Location',), 'AWS::Serverless::StateMachine': ('DefinitionUri',), 'AWS::CodeCommit::Repository': ('Code.S3',)}

def zipped():
    b = io.BytesIO(); z = zipfile.ZipFile(b, 'w'); z.writestr(zipfile.ZipInfo('a.txt', (2020, 1, 1, 0, 0, 0)), 'x'); z.close(); return b.getvalue()

def resource(kind, props): return json.dumps({'Resources': {'R': {'Type': kind, 'Properties': props}}}).encode()

def props_of(name, value):
    a, _, b = name.partition('.')
    return {a: {b: value}} if b else {a: value}


def packages():
    def c(line, files, answers=Bucket, **more): return case('cloudformation package ' + line, answers, env={**STORE, **more.pop('env', {})}, files=files, **more)
    t = '--template-file t.yaml --s3-bucket bu '
    for name, text in YAMLS.items():
        f = [('work/t.yaml', text.encode())]
        yield c(t, f, words=('--region', 'us-east-1'), region=None) if name == 'plain' else c(t, f)
        yield c(t + '--use-json', f)
        if name in ('plain', 'short', 'words', 'json'): yield c(t + '--output-template-file out.yaml', f)
    for x in ('--s3-bucket bu', '--template-file t.yaml', '--template-file none --s3-bucket bu', '--template-file work --s3-bucket bu', t + '--output-template-file no/dir/x', t + '--bad'): yield c(x, [('work/t.yaml', b'a: 1\n')])
    yield c(t, [('work/t.yaml', b'a: \xff\n')]); yield c(t, [('work/t.yaml', b'a: 1\n')], region=None, env={'AWS_ENDPOINT_URL': ''})
    files = [('work/f.txt', b'file', T0), ('work/z.zip', zipped(), T0)]
    still = lambda body: lambda p: (open(p, 'wb').write(body), os.utime(p, (T0, T0)))
    for kind, names in KINDS.items():
        for name in names:
            yield c(t, files + [('work/t.yaml', resource(kind, props_of(name, './z.zip')))])
            yield c(t + '--s3-prefix pre/fix --kms-key-id k --metadata a=b,c=d', files + [('work/t.yaml', resource(kind, props_of(name, 'z.zip')))])
            for v in ('s3://b/k', 's3://b/k?versionId=v', 'https://x/y', 'gone', '', None, {'Bucket': 'b'}, {}, ['a'], [], 5): yield c(t, files + [('work/t.yaml', still(resource(kind, props_of(name, v))))])
    fn = 'AWS::Serverless::Function'
    yield c(t + '--force-upload', files + [('work/t.yaml', json.dumps({'Resources': {k: {'Type': fn, 'Properties': {'CodeUri': 'z.zip'}} for k in 'ab'}}).encode())])
    yield c(t, files + [('work/t.yaml', json.dumps({'Resources': {k: {'Type': fn, 'Properties': {'CodeUri': 'z.zip'}} for k in 'ab'}}).encode())])
    for s, k in ((404, 'NoSuchBucket'), (403, 'AccessDenied')):
        yield c(t, files + [('work/t.yaml', resource(fn, {'CodeUri': 'z.zip'}))], broken(s, k)); yield c(t + '--force-upload', files + [('work/t.yaml', resource('AWS::Glue::Job', {'Command': {'ScriptLocation': 'f.txt'}}))], broken(s, k))
    child = b'Resources:\n  S:\n    Type: AWS::Glue::Job\n    Properties:\n      Command: {ScriptLocation: s.py}\n'
    nest = lambda path: resource('AWS::CloudFormation::Stack', {'TemplateURL': path})
    yield c(t, [('work/sub/c.yaml', child), ('work/sub/s.py', b'print()'), ('work/t.yaml', nest('sub/c.yaml'))]); yield c(t, [('work/sub/c.yaml', child), ('work/t.yaml', nest('sub/c.yaml'))]); yield c(t, [('work/sub/c.yaml', b'a: [\n'), ('work/t.yaml', nest('./sub/c.yaml'))])
    inc = b'Resources:\n  A:\n    Fn::Transform: {Name: AWS::Include, Parameters: {Location: %s}}\n  B:\n    Type: X\n    Properties:\n      - Fn::Transform: {Name: Other}\nFn::Transform:\n  Name: AWS::Include\n  Parameters: {Location: f.txt}\n'
    for v in (b'f.txt', b's3://a/b', b'gone', b'5', b'./f.txt'): yield c(t, files + [('work/t.yaml', inc % v)])
    each = lambda v: json.dumps({'Resources': {'Fn::ForEach::X': v}}).encode()
    for v in (['a', ['b'], {'R${a}': {'Type': fn, 'Properties': {'CodeUri': 'z.zip'}}}], ['a'], 'x', {}): yield c(t, files + [('work/t.yaml', each(v))])
    meta = lambda v: json.dumps({'Metadata': {'AWS::ServerlessRepo::Application': v}}).encode()
    for v in ({'ReadmeUrl': 'f.txt', 'LicenseUrl': 's3://a/b'}, {'ReadmeUrl': 'gone'}, {}, None): yield c(t, files + [('work/t.yaml', meta(v))])
    for text in (b'Resources:\n', b'Resources: []\n', b'Resources: {a: }\n', b'Resources: {a: {Type: X}}\n', b'Resources: {a: {Properties: {}}}\n', b'Resources: {1: {}}\n', b'Metadata: 5\n', b'Resources: {a: {Type: "AWS::Lambda::Function", Properties: }}\n'): yield c(t, [('work/t.yaml', text)])
    big = os.urandom(1) * (9 << 20)
    yield c(t, [('work/big', big), ('work/t.yaml', resource('AWS::Glue::Job', {'Command': {'ScriptLocation': 'big'}}))])


def sample(r, n):
    """`n` bytes of one kind or another, some of them hard on what packs them."""
    kind = r.randrange(9)
    if kind == 0: return r.randbytes(n)
    if kind == 1: return bytes(n)
    if kind == 2: return bytes(r.choice(b'ab') for _ in range(n))
    if kind == 3: return (r.randbytes(r.randrange(1, 40000)) * n)[:n] if n < 300000 else (r.randbytes(5000) * (n // 5000 + 1))[:n]
    words = [bytes(r.choices(b'etaoinshrdlucmfw_', k=r.randrange(1, 12))) for _ in range(r.randrange(2, 3000))]
    if kind == 4: return b' '.join(r.choices(words, k=n // 4 + 1))[:n]
    if kind == 5: return bytes(min(255, int(r.expovariate(.05))) for _ in range(n))
    if kind == 6: return b''.join(r.choice([r.randbytes(300), bytes(300), b' '.join(r.choices(words, k=60))]) for _ in range(n // 300 + 1))[:n]
    if kind == 7: return b''.join(b'    "%s": {"id": %d, "on": %s},\n' % (r.choice(words), r.randrange(10 ** 6), r.choice([b'true', b'false'])) for _ in range(n // 30 + 1))[:n]
    return bytes(i * i >> r.randrange(1, 9) & 255 for i in range(n))

SIZES = [0, 1, 2, 3, 4, 5, 257, 258, 259, 261, 262, 263, 1000, 16382, 16383, 16384, 32505, 32506, 32507, 32767, 32768, 32769, 65273, 65274, 65275, 65535, 65536, 65537, 98304, 100000, 131072, 200001]

def folders():
    def c(files, props={'CodeUri': 'dir'}, line='', **more): return case('cloudformation package --template-file t.yaml --s3-bucket bu ' + line, Bucket, env={**STORE, **more.pop('env', {})}, files=[('work/t.yaml', resource('AWS::Serverless::Function', props))] + files, **more)
    for seed in range(40):
        r = random.Random(seed); f = []
        for i in range(12):
            n = r.choice(SIZES) if r.random() < .6 else int(r.expovariate(1 / 30000))
            f.append((f'work/dir/{r.choice(["", "", "a/", "a/b/", "c/"])}f{r.randrange(10 ** 6)}', sample(r, n), T0 + r.randrange(10 ** 8)))
        yield c(f)
    base = [('work/dir/app.py', b'print()\n', T0), ('work/dir/lib/x/y.py', b'y', T0 + 3), ('work/dir/lib/z', b'z', T0 + 86400 * 200)]
    for zone in ('America/New_York', 'Asia/Kolkata', 'UTC'): yield c(base, env={'TZ': zone})
    def mode(m): return lambda p: (open(p, 'w').write('#!/bin/sh\n'), os.utime(p, (T0, T0)), os.chmod(p, m))
    def link(to): return lambda p: os.symlink(to, p)
    yield c(base + [('work/dir/run.sh', mode(0o755)), ('work/dir/own', mode(0o600)), ('work/dir/é', b'x', T0)])
    yield c(base + [('work/dir/link', link('app.py')), ('work/dir/all', link('lib'))]); yield c(base + [('work/dir/link', link('gone'))]); yield c(base + [('work/dir/empty', lambda p: os.mkdir(p))])
    yield c([('work/dir/old', b'x', 1000)]); yield c([('work/dir/new', b'x', 4354819200 - 86400 * 3)]); yield c(base, {'CodeUri': './dir/'}); yield c(base, {'CodeUri': 'dir/lib/../lib'}); yield c(base, {'CodeUri': '@HOME@/work/dir'})
    # A file that goes in an archive gets the time of now.
    for name in ('app.py', 'lib/z'): yield c(base, {'CodeUri': 'dir/' + name}, env={'JUST_NOW': '1'})
    yield case('cloudformation package --template-file work2/t.yaml --s3-bucket bu', Bucket, env=STORE, files=[('work/work2/t.yaml', resource('AWS::Lambda::Function', {'Code': 'app.py'})), ('work/work2/app.py', b'x', T0)])


def xml(op, inner): return 200, XML, f'<{op}Response><{op}Result>{inner}</{op}Result></{op}Response>'.encode()
def said(code, text, status=400): return status, XML, f'<ErrorResponse><Error><Type>Sender</Type><Code>{code}</Code><Message>{text}</Message></Error></ErrorResponse>'.encode()

def stacks(before='none', change=('CREATE_COMPLETE',), after=None, known=(), faults={}, reason='', text='', id=IDL, status=''):
    """What CloudFormation says as a stack is deployed; `faults` are by action."""
    class Service(Bucket):
        def __init__(self): super().__init__(); self.done, self.asked = False, 0
        def __call__(self, method, path, headers, body):
            if method in ('PUT', 'HEAD') or 'Action=' not in body.decode('latin-1'): return super().__call__(method, path, headers, body)
            q = dict(urllib.parse.parse_qsl(body.decode())); a = q['Action']
            if a in faults: return faults[a]
            if a == 'DescribeStacks':
                own = after or ('UPDATE_COMPLETE' if before not in ('none', 'REVIEW_IN_PROGRESS') else 'CREATE_COMPLETE') if self.done else before
                if own == 'none': return said('ValidationError', f'Stack with id {q["StackName"]} does not exist')
                if own == 'empty': return xml(a, '<Stacks/>')
                return xml(a, f'<Stacks><member><StackName>{q["StackName"]}</StackName><StackStatus>{own}</StackStatus></member></Stacks>')
            if a == 'GetTemplateSummary': return xml(a, '<Parameters>' + ''.join(f'<member><ParameterKey>{k}</ParameterKey></member>' for k in known) + '</Parameters>')
            if a == 'CreateChangeSet': return xml(a, f'<Id>{id}</Id><StackId>s</StackId>' if id else '')
            if a == 'DescribeChangeSet':
                own = change[min(self.asked, len(change) - 1)]; self.asked += 1
                return xml(a, f'<Status>{own}</Status>' + (f'<StatusReason>{reason}</StatusReason>' if reason else ''))
            if a == 'ExecuteChangeSet': self.done = True
            return xml(a, '')
    return Service

TEMPLATE = b'''Parameters:
  A: {Type: String}
  B: {Type: String, Default: b}
  C: {Type: Number}
Resources:
  T: {Type: AWS::SNS::Topic, Properties: {TopicName: !Ref A}}
'''

def deploys():
    def c(line='', answers=None, text=TEMPLATE, files=(), **more): return case('cloudformation deploy --template-file t.yaml --stack-name st ' + line, answers or stacks(), env={**STORE, **more.pop('env', {})}, files=[('work/t.yaml', text)] + list(files), **more)
    yield c(); yield c(region=None); yield c(answers=stacks('CREATE_COMPLETE', known=['A', 'C'])); yield c(answers=stacks('CREATE_COMPLETE', known=['A', 'B', 'Z']), line='--parameter-overrides A=1 Z=2')
    for b in ('REVIEW_IN_PROGRESS', 'empty', 'ROLLBACK_COMPLETE'): yield c(answers=stacks(b, known=['A']))
    for x in ('--no-execute-changeset', '--execute-changeset', '--disable-rollback', '--no-disable-rollback', '--capabilities CAPABILITY_IAM CAPABILITY_NAMED_IAM', '--role-arn arn:aws:iam::1:role/r', '--notification-arns arn:a arn:b', '--notification-arns', '--tags a=b "c d=e f" g=', '--tags a', '--tags a=b a=c', '--tags',
              '--no-fail-on-empty-changeset', '--output json', '--query a', '--bad', '--s3-bucket bu', '--s3-bucket bu --s3-prefix p --kms-key-id k', '--s3-bucket bu --force-upload', '--tags é=ü', '--no-execute-changeset --s3-bucket bu --role-arn arn:aws:iam::1:role/r --capabilities CAPABILITY_IAM --tags a=b --notification-arns arn:a'): yield c(x)
    for x in ('A=1', 'A=1 B=2 C=3', 'A=a=b', '"A=x y"', 'A=', 'A', '=1', 'A=1 A=2', 'No=1', 'A=é', "'[\"A=1\",\"B=2=3\"]'", "'[\"A\"]'", '\'[{"ParameterKey":"A","ParameterValue":"1"},{"ParameterKey":"B","ParameterValue":"2"}]\'', '\'[{"ParameterKey":"A","ParameterValue":1}]\'',
              '\'[{"ParameterKey":"A","UsePreviousValue":true}]\'', '\'[{"ParameterKey":"A","ParameterValue":"1","X":"y"}]\'', '\'{"Parameters":{"A":"1","B":"2"}}\'', '\'{"Parameters":{}}\'', '\'{"Parameters":[]}\'', "'{}'", "'[]'", "'5'", "'null'", "'true'", '\'"A=1"\'', "'[1]'", "'[null]'", '\'{"A":"1"}\'', "'{\"A=1\":2}'", "'{'",
              "'[\"A=1\"]' B=2", '\'{"Parameters":{"A":[1,2]}}\'', '\'{"Parameters":{"A":null}}\'', 'file://p.json', 'file://none', '--no-execute-changeset'): yield c('--parameter-overrides ' + x, files=[('work/p.json', b'{"Parameters": {"A": "file", "C": "3"}}')])
    for t in (b'["A=1", "C=2"]', b'[{"ParameterKey": "A", "ParameterValue": "v"}]', b'', b'A=1 B=2', b'A=1\n', b'[', b'\xff', b'{"Parameters": 5}', b'{"Parameters": null}', b'{"Parameters": ["B"]}', b'{"Parameters": ["Z"]}', b'{"Parameters": "xA"}', b'{"Parameters": "x"}', b'{"Parameters": true}', b'5'): yield c('--parameter-overrides file://p.json', files=[('work/p.json', t)])
    for t in (b'', b'a: 1\n', b'[1]', b'x', b'5', b'Parameters:\n', b'Parameters: []\n', b'Parameters: [A]\n', b'Parameters: {1: {}, A: }\n', b'a: [\n', b'a: \xe9\n', b'a: 1\r\nb: 2\r\n', b'{"Resources": {}}', b'a: !Sub "${x}"\n# \xc3\xa9\n', b'Parameters: {A: {}}\nTransform: AWS::Serverless-2016-10-31\n', b'a: &x [*x]\n'): yield c(text=t, line='--parameter-overrides A=1')
    long = TEMPLATE + b'# ' + b'x' * 52000 + b'\n'
    yield c(text=long); yield c('--s3-bucket bu', text=long); yield c('--s3-bucket bu --region eu-west-1', text=long, region=None); yield c(text=TEMPLATE + b'#' * (51200 - len(TEMPLATE))); yield c(text=TEMPLATE + b'#' * (51201 - len(TEMPLATE)))
    for name in ('none', '.', '~/t2.yaml', '/none', ''): yield case(f"cloudformation deploy --template-file '{name}' --stack-name st", stacks(), env=STORE, files=[('t2.yaml', TEMPLATE)])
    for x in ('--template-file t.yaml', '--stack-name st', ''): yield case('cloudformation deploy ' + x, stacks(), env=STORE, files=[('work/t.yaml', TEMPLATE)])
    same = "The submitted information didn't contain changes. Submit different information to create a change set."
    for why in (same, 'No updates are to be performed.', 'Other thing', ''):
        for x in ('', '--fail-on-empty-changeset', '--no-fail-on-empty-changeset'): yield c(x, stacks('CREATE_COMPLETE', ('FAILED',), known=['A'], reason=why))
    yield c(answers=stacks(change=('CREATE_IN_PROGRESS', 'CREATE_COMPLETE'))); yield c(answers=stacks(id=''))
    for a in ('DescribeStacks', 'GetTemplateSummary', 'CreateChangeSet', 'DescribeChangeSet', 'ExecuteChangeSet'):
        # An empty answer to the others is waited on for as long as they may take.
        for f in (said('AccessDenied', 'You may not', 403), said('ValidationError', 'Stack with id st does not exist'), *([xml(a, '')] if a in ('GetTemplateSummary', 'CreateChangeSet') else [])): yield c(answers=stacks('CREATE_COMPLETE', known=['A'], faults={a: f}))
    for b, a in (('none', 'ROLLBACK_COMPLETE'), ('none', 'CREATE_FAILED'), ('CREATE_COMPLETE', 'UPDATE_ROLLBACK_COMPLETE'), ('CREATE_COMPLETE', 'UPDATE_FAILED'), ('none', 'none'), ('none', 'DELETE_COMPLETE')): yield c(answers=stacks(b, after=a, known=['A']))
    for s, k in ((404, 'NoSuchBucket'), (403, 'AccessDenied')): yield c('--s3-bucket bu', type('Bad', (stacks(),), {'status': s, 'code': k}))


def openssl(*words, given=b''): return subprocess.run([os.environ.get('OPENSSL') or 'openssl', *words], input=given, capture_output=True, check=True).stdout

def private_keys():
    """Private keys of all kinds in PEM, some of them no good for this."""
    k = {}
    for bits in (512, 768, 1024, 1536, 2048, 4096): k[f'rsa{bits}'] = openssl('genrsa', '-traditional', str(bits))
    k['rsa8'] = openssl('pkcs8', '-topk8', '-nocrypt', given=k['rsa2048'])
    for name, curve in (('ec', 'prime256v1'), ('ec384', 'secp384r1'), ('ec521', 'secp521r1'), ('eck1', 'secp256k1')):
        k[name] = openssl('ecparam', '-genkey', '-noout', '-name', curve); k[name + '8'] = openssl('pkcs8', '-topk8', '-nocrypt', given=k[name])
    k['ec params'] = openssl('ecparam', '-genkey', '-name', 'prime256v1')
    k['ec bare'] = openssl('ec', '-no_public', given=k['ec']); k['ec8 bare'] = openssl('pkcs8', '-topk8', '-nocrypt', given=k['ec bare'])
    k['locked'] = openssl('pkcs8', '-topk8', '-passout', 'pass:x', given=k['rsa2048']); k['locked old'] = openssl('rsa', '-traditional', '-aes128', '-passout', 'pass:x', given=k['rsa2048'])
    k['public'] = openssl('rsa', '-pubout', given=k['rsa2048']); k['ed'] = openssl('genpkey', '-algorithm', 'ed25519')
    a = k['rsa2048']; lines = a.splitlines(keepends=True)
    k.update({'crlf': a.replace(b'\n', b'\r\n'), 'words': b'hello\n' + a + b'bye\n', 'both': k['ec'] + a, 'no end': b''.join(lines[:-1]), 'cut': b''.join(lines[:5] + lines[-1:]), 'odd': a.replace(b'\n', b'!\n', 3), 'spaced': a.replace(b'\n', b' \n'), 'long': lines[0] + b''.join(x.strip() for x in lines[1:-1]) + b'\n' + lines[-1],
              'one line': a.replace(b'\n', b''), 'empty': b'', 'text': b'not a key', 'bytes': b'\xff\xfe', 'hollow': b'-----BEGIN RSA PRIVATE KEY-----\n-----END RSA PRIVATE KEY-----\n', 'ec crlf': k['ec'].replace(b'\n', b'\r\n'), 'ec cut': b'\n'.join(k['ec'].split(b'\n')[:2] + k['ec'].split(b'\n')[-2:]), 'mixed': b'-----BEGIN PRIVATE KEY-----\n' + b''.join(lines[1:-1]) + b'-----END PRIVATE KEY-----\n'})
    return k

KEYS = {}

def passwords():
    """`ec2 get-password-data --priv-launch-key`."""
    if not KEYS: KEYS.update(private_keys())
    a = KEYS['rsa2048']
    keys = {**KEYS, 'two': KEYS['rsa1024'] + a, 'blank': a.replace(b'\n', b'\n\n', 5), 'tail': a + b'junk', 'indented': b'  ' + a, 'header': a.replace(b'KEY-----\n', b'KEY-----\nA: b\n\n', 1), 'four': a.replace(b'-----', b'----'), 'six': a.replace(b'-----', b'------'), 'bom': b'\xef\xbb\xbf' + a}
    def c(key, data, option='k.pem', **more): return case(f'ec2 get-password-data --instance-id i-1 --priv-launch-key {option}', [(200, XML, f'<GetPasswordDataResponse><instanceId>i-1</instanceId><timestamp>2024-01-01T00:00:00Z</timestamp><passwordData>{data}</passwordData></GetPasswordDataResponse>'.encode())], files=[('work/k.pem', key)], **more)
    def locked(key, words, pad='pkcs1'): return base64.b64encode(openssl('pkeyutl', '-encrypt', '-inkey', key, '-pkeyopt', 'rsa_padding_mode:' + pad, given=words)).decode()
    with tempfile.TemporaryDirectory() as d:
        for name in ('rsa512', 'rsa768', 'rsa1024', 'rsa1536', 'rsa2048', 'rsa4096'):
            path = f'{d}/{name}'; open(path, 'wb').write(KEYS[name])
            for words in (b'Pa$$w0rd!', b'', 'pässwörd'.encode(), b'\xff\xfe', b'a\nb\0c'): yield c(KEYS[name], locked(path, words))
        path = f'{d}/rsa2048'; good = locked(path, b'Pa$$w0rd!')
        for k in keys.values(): yield c(k, good)
        raw = base64.b64decode(good)
        for data in ('', ' ', '\r\n' + '\r\n'.join(good[i:i + 64] for i in range(0, len(good), 64)) + '\r\n', good[:-4], good + 'AAAA', good.rstrip('='), good[:9] + '!' + good[9:], 'AAAA', 'x', '!', base64.b64encode(raw[:-1] + bytes([raw[-1] ^ 1])).decode(), base64.b64encode(b'\xff' * 256).decode(), base64.b64encode(bytes(256)).decode(), base64.b64encode(raw[1:]).decode(), locked(path, b'x', 'oaep'), locked(f'{d}/rsa1024', b'x')): yield c(a, data)
        for option in ('$HOME/work/k.pem', '~/work/k.pem', '~/none', '.', '""', 'none', '$NONE/k.pem', 'file://k.pem', 'k.pem --output text', 'k.pem --query PasswordData', 'k.pem --generate-cli-skeleton output'): yield c(a, good, option)
        yield case('ec2 get-password-data --instance-id i-1 --priv-launch-key k.pem', [(403, XML, b'<Response><Errors><Error><Code>No</Code><Message>no</Message></Error></Errors></Response>')], files=[('work/k.pem', a)]); yield case('ec2 get-password-data --instance-id i-1 --priv-launch-key k.pem', [(200, XML, b'<R/>')], files=[('work/k.pem', a)])


def fronts():
    if not KEYS: KEYS.update(private_keys())
    def c(line, key='rsa2048', way='file', **more): return case(f'cloudfront {line} --key-pair-id "{key}" --private-key {way}://k.pem', files=[('work/k.pem', KEYS[key])], **more)
    url = 'https://d1.cloudfront.net/a.jpg'
    for name in KEYS:
        for way in ('file', 'fileb'):
            for how in ('', '--hash-algorithm SHA256', '--hash-algorithm SHA1'): yield c(f'sign --url {url} --date-less-than 2030-01-01 {how}', name, way)
        yield c(f'sign-cookies --resource {url} --date-less-than 2030-01-01 --ip-address 1.2.3.4', name)
    for o in ('json', 'text', 'table', 'yaml', 'yaml-stream', 'off'): yield c(f'sign-cookies --resource {url}* --date-less-than 2030-01-01 --output {o}')
    yield c(f'sign-cookies --resource {url} --date-less-than 2030-01-01 --query "\\"CloudFront-Policy\\""'); yield c(f'sign-cookies --resource {url} --date-less-than 2030-01-01 --query Expires --output text')
    dates = ('2030-01-01', '2030-01-01T10:20:30', '2030-01-01T10:20:30.75', '2030-01-01T10:20:30Z', '2030-01-01T10:20:30+05:30', '2030-01-01 10:20', '1900000000', '1900000000.9', '20300101', '-5.5', '0', '-1', '"1 Jan 2030"', 'Thu,\\ 01\\ Jan\\ 2030\\ 00:00:00\\ GMT', '""', 'nonsense', '"some words"', '1e9')
    for d in ('x', 'now', 'am', 'Z', '-', 'at'): yield c(f'sign-cookies --resource {url} --date-less-than={d}')
    for d in dates:
        yield c(f'sign --url {url} --date-less-than={d}'); yield c(f'sign-cookies --resource {url} --date-less-than={d}'); yield c(f'sign --url {url} --date-less-than 2030-06-01 --date-greater-than={d}'); yield c(f'sign-cookies --resource {url} --date-less-than 2030-06-01 --date-greater-than={d}')
    for d in ('2030-01-01', '2031-01-01', '2030-01-01T00:00:00.5'): yield c(f'sign --url {url} --date-less-than 2030-01-01 --date-greater-than {d}')
    for ip in ('1.2.3.4', '1.2.3.0/24', '1.2.3.4/24', '1.2.3.4/0', '1.2.3.4/32', '1.2.3.4/33', '1.2.3.4/024', '1.2.3.4/', '256.1.1.1', '01.2.3.4', '1.2.3', '1.2.3.4.5', '""', '::1', '::', '1::', 'fe80::1%eth0', '2001:db8::/32', '2001:db8::/129', '1:2:3:4:5:6:7:8', '1:2:3:4:5:6:7', '1:2:3:4:5:6:7::', '::ffff:1.2.3.4', '::ffff:1.2.3.400', '1::2::3', ':1', ':::', '12345::', 'g::', 'x', '1.2.3.4/x', '" 1.2.3.4"', '::1/', '1:2:3:4:5:6:1.2.3.4', '::1%', '::1%a%b', '1.2.3.4/255.255.255.0'): yield c(f'sign --url {url} --date-less-than 2030-01-01 --ip-address={ip}')
    urls = (url, url + '?a=b', url + '?', url + '?a=b&c', 'http://x', 'HTTP://X.y/z', 'ftp://x/y', 'x/y', '//x/y', 'http://', 'http:///a', 'http:x', 'http://:80/', 'http://x:80/', 'http://x:/', 'http://x:99999/', 'http://x:abc/', 'http://x:-1/', 'http://u:p@x/y', 'http://u@/y', 'http://[::1]/a', 'http://[::1]:80/a', 'http://[::1/a', 'http://[1.2.3.4]/', 'http://[v1.x]/', 'http://[vz.x]/', 'http://a[::1]/', 'http://[::1]a/', 'http://x/a b', 'http://x/é', 'http://x/#f', 'http://x/"q"', 'http://x/\\', 'http://x/\t', '', '*', 'http*://x', url + '*', url + '?Expires=1', url + '?Signature=1&Policy=2&x=3', url + '?Key%2DPair-Id=1', url + '?expires=1', url + '?Hash-Algorithm', url + '?a=1;Expires=2', url + '??Expires=1', 'http://x?Policy')
    for u in urls: yield c('sign --date-less-than 2030-01-01', words=('--url', u)); yield c('sign-cookies --date-less-than 2030-01-01', words=('--resource', u))
    for pr in (url, 'https://d1.cloudfront.net/*', '*', '*.jpg', '*.png', 'https://d1.cloudfront.net/?.jpg', 'https://d1.cloudfront.net/??.jpg', 'http*://*/a.jpg', '', 'x', 'a b*', '*a*a*', '*"*', '**'): yield c(f'sign --url {url} --date-less-than 2030-01-01', words=('--policy-resource', pr)); yield c(f'sign --url {url} --date-less-than 2030-01-01', 'ec', words=('--policy-resource', pr))
    for x in (f'cloudfront sign --url {url}', 'cloudfront sign', 'cloudfront sign-cookies', f'cloudfront sign --url {url} --key-pair-id K --private-key x --date-less-than 2030-01-01', f'cloudfront sign --url {url} --key-pair-id K --private-key file://none --date-less-than 2030-01-01', f'cloudfront sign --url {url} --key-pair-id K --private-key x --date-less-than 2030-01-01 --hash-algorithm MD5'): yield case(x)
    yield c(f'sign --url {url} --date-less-than 2030-01-01', region=None, env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''})


def gits():
    def c(text, x='', **more): return case('codecommit credential-helper get ' + x, files=[('stdin', text)], **more)
    line = b'protocol=https\npath=/v1/repos/r\nhost=%s\n'
    hosts = (b'git-codecommit.us-west-2.amazonaws.com', b'git-codecommit-fips.us-east-1.amazonaws.com', b'git-codecommit.cn-north-1.amazonaws.com.cn', b'git-codecommit.eusc-de-east-1.amazonaws.eu', b'vpce-0a-b.git-codecommit.us-east-2.vpce.amazonaws.com', b'vpce-x.y.git-codecommit-fips.us-east-2.vpce.amazonaws.com', b'vpce-.git-codecommit.us-east-2.vpce.amazonaws.com', b'amazon.com', b'x.amazon.com:8443', b'git-codecommit.us-west-2.amazonaws.com:443', b'example.com', b'git-codecommit.x.example.com', b'git-codecommit..amazonaws.com', b'a.git-codecommit.us-west-2.amazonaws.com', b'')
    for h in hosts:
        for x in ('', '--ignore-host-check'): yield c(line % h, x, env={'AWS_REGION': 'eu-west-1'}, region=None); yield c(line % h, x)
    h = line % hosts[0]
    yield c(h, env={'AWS_SESSION_TOKEN': 'to/ken'}); yield c(h, region=None); yield c(line % b'x.amazon.com', region=None); yield c(h, env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}, region=None)
    for t in (b'', b'\n\n', b'junk\n', b'host=a\n', b'host=x.amazonaws.com\n', b'host=x.amazonaws.com\nprotocol=https\n', b'host=x.amazonaws.com\npath=p\n', h.replace(b'\n', b'\r\n'), h + b'username=u=v\n\n', h.replace(b'path=/v1', b'path=v1'), h.replace(b'repos/r', b'repos/r?x=y#z'), h.replace(b'https', b'HTTP'), b'  ' + h, h + b'\xff\n', h.replace(b'/r\n', b'/\xc3\xa9\n')): yield c(t)


DAY = datetime.datetime(2015, 8, 16, 3)
TRAIL = 'arn:aws:cloudtrail:us-east-1:123456789012:trail/my-trail'

def signed(text, key='rsa2048'): return RSA.new_private_key_from_pem_data(KEYS[key]).sign(RSASignatureAlgorithm.PKCS1_5_SHA256, hashlib.sha256(text.encode()).digest())
def public(key='rsa2048'): return base64.b64encode(openssl('rsa', '-RSAPublicKey_out', '-outform', 'DER', given=KEYS[key])).decode()

class Trail:
    """What CloudTrail put in a bucket, an hour a digest, and what it and the store say of it."""
    def __init__(self, hours=3, bucket='bu', prefix='', account='123456789012', org='', region='us-east-1', home='us-east-1', key='rsa2048', logs=1, late=(), breaks=(), move=None):
        self.objects, self.keys, self.org, self.key, self.bucket, self.prefix = {}, [{'Fingerprint': 'fp', 'Value': public(key), 'ValidityStartTime': 1.0, 'ValidityEndTime': 2.0}], org, key, bucket, prefix
        self.faults, self.order, self.size, self.owner = {}, [], 1000, None
        for kind in ('', '_backfill'):
            before = (None, None, None)
            for h in range(hours):
                if kind and h not in late: before = (None, None, None); continue
                if kind == '' and h in breaks: before = (None, None, None)
                own = bucket if move is None or h < move else bucket + '2'
                end = DAY + datetime.timedelta(hours=h); iso = lambda t: t.strftime('%Y-%m-%dT%H:%M:%SZ')
                folder = (prefix + '/' if prefix else '') + 'AWSLogs/' + (org + '/' if org else '') + account
                name = f'{folder}/CloudTrail-Digest/{region}/{end:%Y/%m/%d}/{account}_CloudTrail-Digest_{region}_my-trail_{home}_{end:%Y%m%dT%H%M%SZ}{kind}.json.gz'
                files = []
                for n in range(logs):
                    body = b'{"Records": [%d, %d]}' % (h, n) * 50; at = f'{folder}/CloudTrail/log{kind}{h}-{n}.json.gz'
                    self.objects[own, at] = (gzip.compress(body, mtime=0), {}); files.append({'s3Bucket': own, 's3Object': at, 'hashValue': hashlib.sha256(body).hexdigest(), 'hashAlgorithm': 'SHA-256'})
                digest = {'awsAccountId': account, 'digestStartTime': iso(end - datetime.timedelta(hours=1)), 'digestEndTime': iso(end), 'digestS3Bucket': own, 'digestS3Object': name, 'digestPublicKeyFingerprint': 'fp', 'previousDigestS3Bucket': before[0], 'previousDigestS3Object': before[1], 'previousDigestSignature': before[2], 'logFiles': files}
                meta = {'backfill-generation-timestamp': '2015-09-01T00:00:00Z'} if kind else {}
                self.put(own, name, digest, meta); self.order.append((own, name)); before = own, name, self.objects[own, name][1]['signature']
    def put(self, bucket, name, digest, meta={}):
        body = json.dumps(digest).encode()
        said = f'{digest.get("digestEndTime")}\n{digest.get("digestS3Bucket")}/{digest.get("digestS3Object")}\n{hashlib.sha256(body).hexdigest()}\n{digest.get("previousDigestSignature") or "null"}'
        self.objects[bucket, name] = gzip.compress(body, mtime=0), {'signature': signed(said, self.key).hex(), 'signature-algorithm': 'SHA256withRSA', **meta}
    def digest(self, i, **more):
        """Digest `i` with something else in it, signed again; `None` takes it out."""
        at = self.order[i]; body, meta = self.objects[at]; d = json.loads(gzip.decompress(body))
        for k, v in more.items():
            if v is None: d.pop(k)
            else: d[k] = v
        self.put(*at, d, {k: v for k, v in meta.items() if k.startswith('back')}); return self
    def meta(self, i, **more):
        body, meta = self.objects[self.order[i]]; meta = {**meta, **{k.replace('_', '-'): v for k, v in more.items()}}
        self.objects[self.order[i]] = body, {k: v for k, v in meta.items() if v is not None}; return self
    def raw(self, i, body): self.objects[self.order[i]] = body, self.objects[self.order[i]][1]; return self
    def log(self, i, body):
        at = [k for k in self.objects if '/CloudTrail/' in k[1]][i]
        if body is None: del self.objects[at]
        else: self.objects[at] = body(self.objects[at][0]), {}
        return self
    def lose(self, i): del self.objects[self.order[i]]; return self
    def but(self, **more): self.__dict__.update(more); return self
    def __call__(self, method, path, headers, body):
        target = headers.get('X-Amz-Target', '')
        if target:
            op = target.split('.')[-1]
            if op in self.faults: return self.faults[op]
            if op == 'DescribeTrails': return answer({'trailList': [{'TrailARN': 'other'}, {'TrailARN': TRAIL, 'S3BucketName': self.bucket, 'IsOrganizationTrail': bool(self.org), **({'S3KeyPrefix': self.prefix} if self.prefix else {})}]})
            if op == 'ListPublicKeys': return answer({'PublicKeyList': self.keys})
            return answer({'Organization': {'Id': self.org}})
        p, _, q = path.partition('?'); q = dict(urllib.parse.parse_qsl(q, keep_blank_values=True)); bucket, _, key = urllib.parse.unquote(p[1:]).partition('/')
        what = 'location' if 'location' in q else 'get' if key else 'list'
        if what in self.faults: return self.faults[what]
        if what == 'location': return 200, XML, b'<LocationConstraint xmlns="http://s3.amazonaws.com/doc/2006-03-01/">' + (self.owner or '').encode() + b'</LocationConstraint>'
        if key:
            if (bucket, key) in self.objects: b, m = self.objects[bucket, key]; return 200, {**{'x-amz-meta-' + k: v for k, v in m.items()}, 'ETag': '"e"'}, b
            return 404, XML, b'<Error><Code>NoSuchKey</Code><Message>The specified key does not exist.</Message></Error>'
        names = sorted(k for b, k in self.objects if b == bucket and k.startswith(q.get('prefix', '')) and k > q.get('marker', '')); page = names[:self.size]
        return 200, XML, ('<ListBucketResult>' + f'<IsTruncated>{str(len(names) > len(page)).lower()}</IsTruncated>' + ''.join(f'<Contents><Key>{k}</Key></Contents>' for k in page) + '</ListBucketResult>').encode()


def answer(v, status=200): return status, JSON, json.dumps(v).encode()

def trails():
    if not KEYS: KEYS.update(private_keys())
    span = '--start-time 2015-08-16T00:00:00Z --end-time 2015-08-16T12:00:00Z '
    def c(t, x='--verbose', span=span, arn=TRAIL, **more): return case(f'cloudtrail validate-logs --trail-arn {arn} {span}{x}', t, env={**STORE, **more.pop('env', {})}, **more)
    T = Trail
    for x in ('--verbose', '', '--s3-bucket bu', '--s3-bucket other', '--s3-bucket bu --s3-prefix p', '--account-id 123456789012', '--account-id 5', '--region us-west-2', '--bad', '--output json'): yield c(T(), x)
    yield c(T(), region=None); yield c(T(), region=None, env={'AWS_REGION': 'eu-west-1'}); yield c(T(owner='eu-west-1') if False else T().but(owner='eu-west-1')); yield c(T(prefix='a/b')); yield c(T(prefix='a/b'), '--verbose --s3-bucket bu --s3-prefix a/b')
    yield c(T(org='o-1')); yield c(T(org='o-1'), '--account-id 123456789012 --verbose'); yield c(T(org='o-1').but(faults={'DescribeOrganization': answer({'__type': 'AccessDeniedException', 'message': 'no'}, 400)}), '--account-id 123456789012')
    for s in ('--start-time 2015-08-16T01:30:00Z --end-time 2015-08-16T04:00:00Z ', '--start-time 2015-08-16 --end-time 2015-08-17 ', '--start-time 20150816T000000Z ', '--start-time 2015-08-16T03:00:00Z --end-time 2015-08-16T03:00:00Z ', '--start-time 2015-08-17 --end-time 2015-08-16 ', '--start-time 2015-08-20 --end-time 2015-08-21 ', '--start-time nonsense ', '--start-time x ', '--start-time now ', '--start-time "a p" ', '--start-time am ', '--start-time Z ', '--start-time h ', '--start-time - ', '--start-time : ', '--start-time " " ', '--start-time "" ', '--start-time 2015-08-16 --end-time words ', '--start-time 2015-08-16 --end-time "" ', '--start-time 2015-08-16T00:00:00+05:00 --end-time 2015-08-16T03:30:00.5 ', ''): yield c(T(), span=s)
    for a in ('arn:aws:cloudtrail:us-east-1:123456789012:trail/none', 'arn:aws:cloudtrail:us-east-1:12345678901:trail/x', 'arn:aws:cloudtrail:us-east-1:123456789012:trail/', 'x', 'arn:aws:s3:us-east-1:123456789012:trail/x', 'arn::cloudtrail:us-east-1:123456789012:trail/x', 'arn:aws:cloudtrail:us-east-1:123456789012:trail/a/my-trail'): yield c(T(), arn=a); yield c(T(), '--s3-bucket bu', arn=a)
    yield c(T(hours=0)); yield c(T(logs=0)); yield c(T(logs=3)); yield c(T(hours=6).but(size=2)); yield c(T(breaks=(2,))); yield c(T(breaks=(1, 2))); yield c(T(hours=5, move=3)); yield c(T(key='rsa4096')); yield c(T(key='rsa1024'))
    for i in range(3): yield c(T().lose(i)); yield c(T().lose(i), ''); yield c(T().raw(i, b'junk')); yield c(T().raw(i, gzip.compress(b'{'))); yield c(T().digest(i, extra=1)); yield c(T().meta(i, signature='00' * 256))
    whole = gzip.compress(b'{}', mtime=0)
    for b in (b'', whole, whole[:-3], whole + b'x', whole[:12], gzip.compress(b'[1]'), gzip.compress(b'"s"'), gzip.compress(b'5'), gzip.compress(b'null'), gzip.compress(b'\xff'), b'\x1f\x8b'): yield c(T().raw(1, b))
    for m in ({'signature': None}, {'signature_algorithm': None}, {'signature': 'zz'}, {'signature': 'abc'}, {'signature': ''}, {'signature': '00'}): yield c(T().meta(1, **m)); yield c(T().meta(2, **m), '')
    for k in ('digestPublicKeyFingerprint', 'digestS3Bucket', 'digestS3Object', 'previousDigestSignature', 'digestEndTime', 'digestStartTime', 'previousDigestS3Bucket', 'logFiles'): yield c(T().digest(2, **{k: None}))
    for d in ({'digestS3Bucket': 'x'}, {'digestS3Object': 'x'}, {'digestPublicKeyFingerprint': 'gone'}, {'digestEndTime': 'words here'}, {'digestStartTime': 'words here'}, {'digestStartTime': '2015-08-16T04:00:00'}, {'previousDigestS3Object': 'gone'}, {'previousDigestS3Bucket': 'gone'}, {'logFiles': [{}]}, {'logFiles': [{'s3Bucket': 'bu', 's3Object': 'x'}]}, {'logFiles': []}): yield c(T().digest(2, **d))
    for f in (None, lambda b: b[:-1] + b'x', lambda b: b + b'more', lambda b: b[:30], lambda b: b[:-4], lambda b: b[:-9], lambda b: b'junk', lambda b: b'', lambda b: gzip.compress(b'other'), lambda b: b + b, lambda b: b'\x1f', lambda b: b[:20] + b'\xff' * 9 + b[29:]): yield c(T().log(1, f)); yield c(T().log(1, f), '')
    for v in ('', 'AAAA', 'x', '!!!', public('rsa1024'), base64.b64encode(openssl('rsa', '-pubout', '-outform', 'DER', given=KEYS['rsa2048'])).decode()): yield c(T().but(keys=[{'Fingerprint': 'fp', 'Value': v}]))
    yield c(T().but(keys=[])); yield c(T().but(keys=[{'Fingerprint': 'z', 'Value': 'AAAA'}]))
    for late in ((0,), (0, 1, 2), (1, 2)): yield c(T(late=late)); yield c(T(late=late), ''); yield c(T(late=late).lose(-1))
    yield c(T(late=(2,)).meta(-1, backfill_generation_timestamp=None)); yield c(T(late=(2,)).meta(-1, backfill_generation_timestamp='no time')); yield c(T(late=(2,)).digest(-1, digestPublicKeyFingerprint='gone')); yield c(T(late=(1, 2)).log(-1, None))
    no = answer({'__type': 'AccessDeniedException', 'message': 'no'}, 400); denied = (403, XML, b'<Error><Code>AccessDenied</Code><Message>no</Message></Error>')
    for k, f in (('DescribeTrails', no), ('ListPublicKeys', no), ('location', denied), ('list', denied), ('get', denied), ('list', (404, XML, b'<Error><Code>NoSuchBucket</Code><Message>none</Message></Error>'))): yield c(T().but(faults={k: f})); yield c(T(hours=0, late=()).but(faults={k: f}))
    yield case('cloudtrail validate-logs', OK); yield c(T(), env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''})
    # The results of a query.
    export = {'f1.csv.gz': b'one', 'sub/f2.csv.gz': b'two' * 3000}
    def sign_file(key='rsa2048', **more):
        files = [{'fileName': n, 'fileHashValue': hashlib.sha256(b).hexdigest()} for n, b in export.items()]
        return {**{'version': '1.0', 'region': 'us-east-1', 'files': files, 'hashAlgorithm': 'SHA-256', 'signatureAlgorithm': 'SHA256withRSA', 'queryCompleteTime': '2022-05-10T22:06:30Z', 'publicKeyFingerprint': 'fp', 'hashSignature': signed(' '.join(f['fileHashValue'] for f in files), key).hex()}, **more}
    def q(s, x='--local-export-path out', t=None, drop=(), text=None, **more):
        t = t or T(hours=0); body = json.dumps({k: v for k, v in s.items() if k not in drop}).encode() if text is None else text; all_files = {**export, 'result_sign.json': body}
        for pre in ('', 'p/', 'p/q/'):
            for n, b in all_files.items(): t.objects['bu', pre + n] = b, {}
        return case('cloudtrail verify-query-results ' + x, t, env={**STORE, **more.pop('env', {})}, files=[('work/out/' + n, b) for n, b in all_files.items()], **more)
    good = sign_file()
    for x in ('--local-export-path out', '--local-export-path out/', '--s3-bucket bu', '--s3-bucket bu --s3-prefix p', '--s3-bucket bu --s3-prefix p/q/', '--s3-bucket bu --s3-prefix ""', '--s3-bucket bu --s3-prefix gone', '', '--s3-prefix p', '--local-export-path out --s3-bucket bu', '--local-export-path out --s3-prefix p', '--local-export-path none', '--local-export-path ""'): yield q(good, x)
    for k in good: yield q(good, drop=(k,)); yield q(good, '--s3-bucket bu', drop=(k,))
    for m in ({'files': []}, {'files': 5}, {'files': None}, {'files': 'x'}, {'files': {}}, {'files': [{}]}, {'files': [{'fileName': 'f1.csv.gz'}]}, {'files': [{'fileName': 'gone', 'fileHashValue': 'x'}]}, {'files': [{'fileName': 'f1.csv.gz', 'fileHashValue': 'x'}]}, {'files': good['files'][:1]}, {'publicKeyFingerprint': 'gone'}, {'queryCompleteTime': 'words here'}, {'queryCompleteTime': '2022-05-10 22:06:30'}, {'hashSignature': 'zz'}, {'hashSignature': 'abc'}, {'hashSignature': '00'}, {'hashSignature': '00' * 256}): yield q(sign_file(**m)); yield q(sign_file(**m), '--s3-bucket bu')
    for t in (b'', b'{', b'[]', b'5', b'\xff', b'"x"', b'null'): yield q(good, text=t); yield q(good, '--s3-bucket bu', text=t)
    for v in ('', 'AAAA', 'x', public('rsa1024')): yield q(good, t=T(hours=0).but(keys=[{'Fingerprint': 'fp', 'Value': v}]))
    yield q(sign_file('rsa1024'), t=T(hours=0, key='rsa1024')); yield q(good, t=T(hours=0).but(keys=[])); yield q(good, t=T(hours=0).but(faults={'ListPublicKeys': no})); yield q(good, '--s3-bucket bu', t=T(hours=0).but(faults={'get': denied})); yield q(good, region=None)


def cases(): yield from packages(); yield from folders(); yield from deploys(); yield from fronts(); yield from passwords(); yield from gits(); yield from trails(); yield from tools(); yield from ddbs()

TOKEN = 'to.k3n+x/y=='

class Artifact:
    """CodeArtifact, whose tokens last for `left` more."""
    left, status, url = 43200 + 40, 200, 'https://dom-123456789012.d.codeartifact.us-east-1.amazonaws.com/{}/repo/'
    def __init__(self): self.ends = time.time() + self.left
    def __call__(self, method, path, headers, body):
        p, _, q = path.partition('?')
        if p in self.fails: return answer({'message': 'no'}, 403)[0], {**JSON, 'x-amzn-errortype': 'AccessDeniedException'}, b'{"message":"no"}'
        if p == '/v1/authorization-token': return answer({'authorizationToken': TOKEN, 'expiration': self.ends})
        return answer({'repositoryEndpoint': self.url.format(dict(urllib.parse.parse_qsl(q))['format'])})
    fails = ()

def tools():
    def tool(name, says='', code=0, err=''):
        def make(path): open(path, 'w').write(f'#!/bin/sh\nprintf "<%s>\\n" {name} "$@" >> $HOME/ran\ncase "$*" in *list*) cat <<"E"\n{says}\nE\n;; *) {"" if code == 0 else f"echo {err!r} >&2; " + (f"exit {code}" if code > 0 else f"kill {code} $$")};; esac\n'); os.chmod(path, 0o755)
        return f'work/bin/{name}', make
    def c(name, x='', tools=None, files=(), store=Artifact, line=None, **more):
        own = [tool(name)] if tools is None else tools
        return case(line or f'codeartifact login --tool {name} --domain dom --repository repo {x}', store, env={'PATH': 'bin:/usr/bin:/bin', **more.pop('env', {})}, files=own + list(files), **more)
    every = ('swift', 'nuget', 'dotnet', 'npm', 'pip', 'twine')
    for n in every:
        for x in ('', '--dry-run', '--domain-owner 123456789012 --duration-seconds 900 --endpoint-type dualstack', '--namespace my-scope', '--namespace @scope --dry-run', '--namespace ""', '--duration-seconds 0', '--endpoint-type bad', '--output json'): yield c(n, x)
        yield c(n, tools=[]); yield c(n, '--dry-run', tools=[]); yield c(n, tools=[tool(n, code=3, err=f'bad {TOKEN} here')]); yield c(n, tools=[tool(n, code=-9)]); yield c(n, tools=[tool(n, code=-15)]); yield c(n, tools=[(f'work/bin/{n}', b'not to be run')]); yield c(n, region=None)
        for f in ('/v1/authorization-token', '/v1/repository/endpoint'): yield c(n, store=type('Fails', (Artifact,), {'fails': (f,)}))
        yield c(n, store=type('Odd', (Artifact,), {'url': 'https://User@Host.Example:8443/{}/r'}))
    for left in (60, 100, 20, 0, -500, 3600 + 40, 7200 + 60 * 5 + 40, 86400 + 40, 86400 * 3 + 7200 + 40, 86400 * 45 + 40, 86400 * 800 + 40): yield c('pip', store=type('Lasts', (Artifact,), {'left': left}))
    for ns in ('a', '-a', 'a-', 'a--b', 'a' * 39, 'a' * 40, 'a.b', '@A', '@a.b_~', '_x', 'é', '@', '~x', 'X'):
        for n in ('swift', 'npm'): yield c(n, '--dry-run', words=(f'--namespace={ns}',)); yield c(n, words=(f'--namespace={ns}',))
    host = 'dom-123456789012.d.codeartifact.us-east-1.amazonaws.com'
    for text in ('', 'machine other login a password b\n', 'machine other login a password b', f'machine {host} login token password old\n', f'machine {host} login x password old\nmachine z login y password w', f'machine {host}\n  login x\n\tpassword old # c\n', f'xmachine {host} login x password old\n', f'machine {host} login token password {TOKEN}\n', f'machine {host}.x login a password b\n', f'machine {host} account q login a password b\n', f'machine {host} login a password old machine {host} login b password old2\r\n', f'default login a password b\nmachine  {host} login password password x\n'):
        yield c('swift', files=[('.netrc', text.encode())]); yield c('swift', '--dry-run', files=[('.netrc', text.encode())])
    key = f'//{host}/npm/repo/:_authToken'
    for text in ('', 'a=b\n', 'a=b', f'{key}=old\n', f'x=1\n{key}=old\ny=2', f' {key}=old\n', f'{key}=a\n{key}=b\n', f'{key} = old\n', f'x=1\r\n{key}=old\r\n', f'#{key}=old\n{key}=\n'):
        yield c('npm', files=[('.npmrc', text.encode())]); yield c('npm', files=[('conf/rc', text.encode())], env={'NPM_CONFIG_USERCONFIG': '~/conf/rc'})
    for p in ('new/deep/rc', '~/x/rc', 'rc', '/none/rc', ''): yield c('npm', env={'NPM_CONFIG_USERCONFIG': p})
    yield c('npm', files=[('.npmrc', lambda p: os.symlink('real', p)), ('real', b'a=b\n')]); yield c('npm', files=[('.npmrc', lambda p: (open(p, 'w').write('a=b\n'), os.chmod(p, 0o644)))])
    rcs = ('', '[distutils]\nindex-servers=\n    pypi\n\n[pypi]\nusername: me\npassword: x\n', '[distutils]\nindex-servers = pypi\n', '[distutils]\nindex-servers=\n    pypi\n    codeartifact\n[codeartifact]\nrepository=old\nusername=u\npassword=p\nextra = 1\n', '[distutils]\n', '[pypi]\na=b\n', 'a=b\n', '[distutils]\nindex-servers=a\n[distutils]\nb=c\n', '[distutils]\nindex-servers=a\nindex-servers=b\n', '[distutils]\nindex-servers=a\njunk\nmore junk\n', '[distutils]\nindex-servers=a\n=x\n',
           '[DEFAULT]\nindex-servers = q\nz = 1\n[distutils]\nother = 1\n', '# c\n; d\n[distutils]\n# e\nIndex-Servers : a\n\n    b\n\n  # f\n    c\n\n\n[x y]\nk = v ; not\nl: m=n\n', '[distutils]\nindex-servers=a\n[]\nq=1\n', '[distutils] trail\nindex-servers=a\n', '[a]b]\nq=1\n[distutils]\nindex-servers=\n', '  [distutils]\n  index-servers = a\n    b\n  c = d\n', '[distutils]\r\nindex-servers=a\r\n', '[distutils]\nindex-servers=codeartifact\n', '[distutils\nindex-servers=a\n', '[distutils]\nindex-servers = a\npassword = é%s$x\n\x0b\n', ' x\n')
    for text in rcs: yield c('twine', files=[('.pypirc', text.encode())]); yield c('twine', '--dry-run', files=[('.pypirc', text.encode())])
    yield c('twine', files=[('.pypirc', b'\xff')]); yield c('twine', files=[('.pypirc', lambda p: os.mkdir(p))])
    lists = ('Registered Sources:\n\n  1.  nuget.org [Enabled]\n      https://api.nuget.org/v3/index.json\n  2.  dom/repo [Disabled]\n      https://old/index.json\n', f'Registered Sources:\n  1.  my name [x] [Enabled]\n      https://{host}/nuget/repo/v3/index.json\n  12. dom/repo [Activé]\n      https://z\n', 'No sources found.', '1. a [Enabled]', '1. a b\n x\n2.b [Enabled]\n y', '1. a [Enabled]\n x\n1. a [Enabled]\n y', '3. [Enabled]\n x', '3.  [ [Enabled]\n x')
    for l in lists:
        for n in ('nuget', 'dotnet'): yield c(n, tools=[tool(n, l)]); yield c(n, '--dry-run', tools=[tool(n, l)]); yield c(n, tools=[tool(n, l, 1, 'oh ' + TOKEN)])
    for n in ('nuget', 'dotnet'): yield c(n, tools=[(f'work/bin/{n}', lambda p: (open(p, 'w').write('#!/bin/sh\necho no >&2\nexit 4\n'), os.chmod(p, 0o755)))])
    for l in ('codeartifact login', 'codeartifact login --tool pip', 'codeartifact login --tool rust --domain d --repository r', 'codeartifact login --tool PIP --domain d --repository r'): yield c('pip', line=l)


NUMBERS = ('0', '-0', '1', '-1', '1.5', '1.50', '100', '1E+3', '1e3', '1e+3', '1.5E+3', '-1.5e-3', '0.000001', '0.0000001', '1E-7', '12345678901234567890123456789012345678', '0.00', '0E+3', '1.0', '1E+125', '9.9E-128')
WORDS_OUT = ('a', '', ' a', 'a ', 'yes', 'true', 'null', '~', '1', '1.5', '1e3', 'a: b', '- a', 'a #b', '#a', "it's", 'a"b', 'a\nb', 'a\n', '\n', 'é ü', '日本 😀', '\x01', 'x' * 130, 'word ' * 40, '2012-10-17', '@a', '!a', '{a', '[a]', 'a,b', '=', '<<', '? a', '-', '--- a', 'a\tb', '\u2028', '012', '0x1f', '1_000', '1:30')
B64 = base64.b64encode(bytes(range(200))).decode()

def ddbs():
    c = lambda line, a=None, stdin=None, words=(), **k: case('ddb ' + line, a, files=[('stdin', stdin if isinstance(stdin, bytes) else stdin.encode())] if stdin is not None else (), words=words, **k)
    ok = [answer({'Items': [], 'Count': 0, 'ScannedCount': 0})]
    s, n = lambda x: {'S': x}, lambda x: {'N': x}
    # What expressions become.
    texts = ('a', 'a, b', 'a,b , c', 'a.b', 'a.b.c', 'a[0]', 'a[0].b[1].c', 'a[1.0]', 'a[1.5]', 'a["x"]', 'a[-1]', 'a[0][1]', "'a b'", "'a b'.c", "'it\\'s'", "'a.b'.'c d'", 'a = 1', 'a = -1', 'a=1.5', 'a = 1.50', 'a = 1e3', 'a = 1E+3', 'a = 1e-3', 'a = 1.', 'a = 1e', 'a = 1ex', 'a = -', 'a = --1', 'a = 1.x', 'a = 1e+', 'a = 1.-5', 'a = "x"', 'a = "x\\"y"', 'a = "x', "a = 'x", 'a = "x\\', 'a = ""',
             'a = true', 'a = FALSE', 'a = null', 'a = Null', 'a = b"aGk="', 'a = B"aGk="', 'a = b""', 'a = b"?"', 'a = b"a"', 'a = b"aGk"', 'a = b"aG k="', 'b = 1', 'b', 'B', 'ba', 'bc = 1', 'b, a', 'b.c', 'a.b', 'a <> 1', 'a < 1', 'a <= 1', 'a > 1', 'a >= 1', 'a != 1', 'a == 1', 'a < > 1', 'a <', 'a <>', 'a =', '= 1', 'a 1', 'a b', '1', '"x"', '1 = a', '1 = 1', 'a = b', 'a = b.c[1]',
             'a = 1 and b = 2', 'a = 1 AND b = 2 or c = 3', 'a = 1 or b = 2 and c = 3', '(a = 1 or b = 2) and c = 3', 'not a = 1', 'NOT (a = 1)', 'not not a = 1', 'a = 1 and not b = 2', '((a = 1))', '(a = 1', 'a = 1)', '()', 'and', 'a and', 'a and b', 'a = 1 and', 'not', 'a in (1, 2)', 'a IN (1)', 'a in ()', 'a in 1', 'a in (1', 'a in (b, "x", c.d)', 'a in (1,)', 'a between 1 and 2', 'a BETWEEN b.c AND "d"', 'a between 1', 'a between 1 and', 'a between 1 or 2', 'a between 1 and 2 and b = 3',
             'begins_with(a, "x")', 'attribute_exists(a)', 'attribute_exists(a) and b = 1', 'size(a) > 1', 'f(a, b, 1, "x")', 'f()', 'f(a', 'f(a,', 'f(a,)', 'f(a) b', "'f g'(a)", '"f"(a)', '1(a)', 'contains(a, {"x"})', 'f(g(a))', 'a, f(b)', 'a, 1', 'a,', ',a', 'a,,b', 'a, b = 1',
             'a = []', 'a = [1]', 'a = [1, "x", [true, null]]', 'a = [1', 'a = [1,]', 'a = [,]', 'a = [b]', 'a = {}', 'a = {1}', 'a = {"x", "y"}', 'a = {1, 2, 2.0}', 'a = {b"aGk=", b"aGo="}', 'a = {"x": 1}', 'a = {"x": {"y": [1, {2}]}, "z": null}', 'a = {"x": 1, "x": 2}', 'a = {1, "x"}', 'a = {true}', 'a = {null}', 'a = {[1]}', 'a = {1: 2}', 'a = {true: 2}', 'a = {b: 2}', 'a = {"x": }', 'a = {"x": 1', 'a = {"x"', 'a = {"x",}', 'a = {', 'a = {"x": 1,}', 'a = {b"aGk=", 1}', 'a = {b"aGk=": 1}', 'a = {"x" 1}', 'a = {a}',
             'a.', 'a..b', 'a.1', 'a."x"', 'a.and', 'a.b(', 'a[', 'a[]', 'a[0', 'a[b]', 'a.true', 'true', 'true.a', '$a', 'a $', '#a = :b', 'a = :b', 'a_b1', '_a', '1a', 'a-b', 'a = b - 1', 'a = b + 1', 'é', '"é" = a', 'a = "é', 'a\tb', 'a\n= 1', ' a ', '   ', '', 'a = 1e500', 'a = 1e126', 'a = 1e125', 'a = 1e-131', 'a = 1e-128', 'a = 1e-129', 'a = 1.5e-165', 'a = 1e-165', 'a = 1e-166', 'a = 1.23e-166', 'a = 123456789012345678901234567890123456789', 'a = 100000000000000000000000000000000000000000', 'a = 0e500', 'a = 0.0', 'a = 00012', 'a = 1.20e2', 'a = 0e-200', 'a = 1.0000000000000000000000000000000000000000', 'a = 1' + '0' * 125, 'a = b"' + B64 + '"', "a = ''", 'a = {', 'attribute_type(a, "S") and a <> b or size(c.d[2].e) between 1 and 5')
    for t in texts:
        yield c('select t', ok, words=['--filter', t])
    for t in texts[::3]: yield c('select t', ok, words=['--projection', t]); yield c('select t', ok, words=['--key-condition', t])
    for t in texts[1::3]: yield c('put t {}', [answer({})], words=['--condition', t])
    # Options, together and alone.
    for x in ('', '--index-name i', '--index-name i --return-consumed-capacity', '--return-consumed-capacity', '--no-return-consumed-capacity', '--consistent-read', '--no-consistent-read', '--no-consistent-read --consistent-read', '--select ALL', '--select ALL_PROJECTED', '--select COUNT', '--select X', '--attributes ALL',
              '--projection a b', '--projection a, b', '--projection a --filter b = 1', '--projection a, b --filter c = 1 --key-condition d = 2', '--filter a = 1 --key-condition b = 2 --index-name i', '--projection a, b, c --key-condition d = 2 and e = 3', '--filter', '--projection a --projection b', '--key-condition', '--max-items x', '--page-size x', '--nope', '--index-name', '--index-name ""', '--filter "a = 1"', '--no-paginate', '--no-paginate --page-size 2', '--no-paginate --max-items 1 --page-size 2 --starting-token x', '--no-paginate --max-items 0', '--max-items 0', '--starting-token zz', '--starting-token ""', '--output json', '--output yaml', '--output text', '--output yaml-stream', '--output table --max-items 1', '--query Count', '--query Items', '--query Nope'):
        yield c(f'select t {x}', ok)
        if 'query' not in x: yield c(f'select t --key-condition k=1 {x}', ok)
    for l in ('', 'select', 'put', 'put t', 'select t u', 'put t {} x', 'nope', 'select ""', 'put "" {}', 'select help x'): yield c(l, ok)
    for region in ('', 'eu-west-1'): yield c('select t', ok, region=region); yield c('put t {}', [answer({})], region=region)
    yield c('select t', ok, config=True); yield c('select t', ok, env={'AWS_DEFAULT_OUTPUT': 'json'}); yield c('select t', ok, env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''})
    # What comes back.
    full = {'s': s('x'), 'n': n('1.50'), 'b': {'B': 'aGk='}, 'z': {'NULL': True}, 'a': {'BOOL': False}, 'l': {'L': [s('x'), n('1'), {'L': []}, {'M': {}}, {'L': [n('2'), s('y')]}, {'M': {'q': s('1'), 'p': n('2')}}, {'SS': ['x']}]}, 'm': {'M': {'y': {'M': {'x': {'BS': ['aGk=']}}}, 'B': {'B': ''}}}, 'ss': {'SS': ['one']}, 'ns': {'NS': ['1.5']}, 'bs': {'BS': ['aGk=']}}
    def items(l, **k): return answer({'Items': l, 'Count': len(l), 'ScannedCount': len(l), **k})
    rows = [[], [{}], [full], [full, {'k': s('1')}], *[[{'k': n(x), 'l': {'L': [n(x)]}, 't': {'NS': [x]}}] for x in NUMBERS], *[[{'k': s(x), 'l': {'L': [s(x)]}, 't': {'SS': [x]}}] for x in WORDS_OUT], *[[{x: s('v')}] for x in WORDS_OUT if x], [{'b': {'B': B64}, 's': {'BS': [B64]}, 'l': {'L': [{'B': B64}]}}],
            [{'n': {'NS': ['3', '1', '2', '10', '-1', '1.5', '1E+3']}, 's': {'SS': ['b', 'a', 'C', 'é', '1', 'true']}}], [{'n': {'NS': ['1', '1.0', '1']}, 's': {'SS': ['a', 'a']}}], [{'n': n('x')}], [{'n': n('1' * 39)}], [{'n': n('1E+200')}], [{'n': {'NS': ['1' * 40]}}], [{'q': {}}], [{'q': {'X': 1}}], [{'q': {'SS': []}}], [{'q': {'NS': []}}], [{'q': None}], [{'10': s('a'), '9': s('b'), 'B': s('c'), 'a': s('d')}]]
    for l in rows: yield c('select t', [items(l)])
    r = random.Random(11)
    def value(deep=3):
        k = r.choice('SNBULMXYZ' if deep else 'SNBU')
        if k == 'S': return s(r.choice(WORDS_OUT))
        if k == 'N': return n(r.choice(NUMBERS))
        if k == 'B': return {'B': base64.b64encode(r.randbytes(r.choice((0, 1, 5, 60, 100)))).decode()}
        if k == 'U': return r.choice(({'NULL': True}, {'BOOL': True}, {'BOOL': False}))
        if k == 'L': return {'L': [value(deep - 1) for _ in range(r.randint(0, 3))]}
        if k == 'M': return {'M': {r.choice(WORDS_OUT[2:]): value(deep - 1) for _ in range(r.randint(0, 3))}}
        return {'SS': [r.choice(WORDS_OUT)]} if k == 'X' else {'NS': r.sample(('1', '2', '3.5', '-4', '1E+3'), 3)} if k == 'Y' else {'BS': [base64.b64encode(r.randbytes(9)).decode()]}
    for _ in range(80): yield c('select t', [items([{r.choice(WORDS_OUT[2:]): value() for _ in range(r.randint(1, 4))} for _ in range(r.randint(1, 3))])])
    last = {'k': s('z'), 'b': {'B': 'aGk='}, 'n': n('5')}
    two = [items([{'k': s('1')}, {'k': s('2')}], LastEvaluatedKey=last), items([{'k': s('3')}], ConsumedCapacity={'TableName': 't', 'CapacityUnits': 0.5})]
    for x in ('', '--max-items 1', '--max-items 2', '--max-items 3', '--max-items 5', '--page-size 2', '--no-paginate', '--page-size 1 --max-items 1', '--query Items[].k', '--query Items[0]', '--query Items[0].k', '--query Count', '--query LastEvaluatedKey', '--return-consumed-capacity', '--no-paginate --query LastEvaluatedKey.n', '--no-paginate --query LastEvaluatedKey.b'):
        yield c(f'select t {x}', two); yield c(f'select t --key-condition k = 1 {x}', two)
    for q in ('Items[0].n', 'Items[0].b', 'Items[0].ns', 'Items[0].l', 'Items[0].a', 'Items[0].z', 'Items[0].s', 'Items[?n > `1`].s', 'Items[?n == `1.5`].s', '[]', '{}', 'Items[0].m', 'Items[*].[s, n]', 'Items[0].{x: n, y: bs}', 'length(Items)', 'keys(Items[0])', 'Items[0', 'type(Items[0].s)'): yield c('select t', [items([full])], words=['--query', q])
    for k in ({'TableName': 't', 'CapacityUnits': 1.0, 'Table': {'CapacityUnits': 1.5}, 'GlobalSecondaryIndexes': {'i': {'CapacityUnits': 2}}}, None): yield c('select t --return-consumed-capacity', [items([], ConsumedCapacity=k)])
    bad = [answer({'__type': 'com.amazonaws.dynamodb.v20120810#ResourceNotFoundException', 'message': 'Requested resource not found'}, 400)]
    denied = [answer({'__type': 'com.amazon.coral.service#AccessDeniedException', 'Message': 'no'}, 400)]
    for a in (bad, denied, [two[0]] + bad, [two[0]] + denied): yield c('select t', a); yield c('select t --key-condition k = 1', a)
    # Items to put.
    docs = ('{}', '{a: 1}', '{"a": 1}', 'a: 1', 'a: 1.5\nb: 1.50\nc: 1e3\nd: 1.5e+3\ne: -.5\nf: 0x1f\ng: 0o17\nh: 1_000\ni: 1_0.5\nj: +1.5\n', 'a: .inf', 'a: .nan', 'a: true\nb: yes\nc: null\nd: ~\ne:\nf: "1"\n', 'a: !!binary aGk=\nb: !!binary "aG k="\nc: !!str 1\nd: !!int "5"\ne: !!float 5\n', 'a: !!set {x, y}', 'a: !!set\n  x: null\n', 'a: !!set {x}\nb: !!set {5}\nc: !!set {1.50}\nd: !!set {!!binary aGk=}\n', 'a: !!set {}', 'a: 2012-10-17', 'a: 2001-12-14 21:59:43', 'a: 2001-12-14 21:59:43.1Z', 'a: [1, x, [y], {b: c}, null]', 'a: {b: {c: [1.5]}}', 'a: &x [1]\nb: *x\n', 'a: &x {b: 1}\nc: {<<: *x, d: 2}\n', 'a: |\n  x\n  y\n', "a: 'it''s'", 'a: "é\\u00e9\\n"',
            '1: a', 'a: {1: b}', 'true: a', 'a: [{2: x}, {b: {3: y}}]', '1: {2: x}', '5', 'x', '"x"', '""', '', ' ', 'null', '[]', '[{a: 1}]', '- a: 1', '[5]', '[null]', '[[1]]', '# c', 'a: ' + '1' * 38, 'a: ' + '1' * 39, 'a: 1.' + '1' * 38, 'a: 1.0e+500', 'a: ' + '1' + '0' * 40, 'a: 1e-200', '---\na: 1\n', '---\na: 1\n...\n', 'a:b', '{a:1}', '{"a":1}', 'a: b\n  c', '{a: "x", }', 'a: 00012', 'a: 012.5', 'a: "x" # c', '日本: é')
    done = [answer({})]
    for d in docs: yield c('put t', done, words=[d]); yield c('put t -', done, stdin=d); yield case('ddb put t file://work/i.yaml', done, files=[('work/i.yaml', d.encode())])
    yield c('put t file://none', done)
    for d in ('{a: x:y}', '{a: http://x/y}', '[a:b]', '[a?b]', '[a ?b]', '{a?: 1}', '[:a]', '[a, :b]', '{"a":b}', '{a :1}', '[?a]', 'a: x?y:z', 'a: ?x', 'a: -x', '{a: -x}', '{? a : 1}', '{a, b: 1}', '{a: 1,, b: 2}', 'a: on\nb: Off\nc: y\nd: No\ne: TRUE', 'a: !!bool yes'): yield c('put t -', done, stdin=d); yield c('put t', done, words=[d])
    for d in ('a: 1\na: 2', '[', '{', 'a: [1', 'a: b: c', '\tb', 'a:\n\tb: 1', 'a: *x', 'a: !Ref x', 'a: !e!x 1', '--- a\n--- b', 'a: @x', '{a', '[1 2]', 'a: "x', 'a: "\\q"', 'a: }', '- a\nb: 1', 'a: 1\n - b', 'a: 1\n  b: 2', '&', 'a: &x 1\nb: &x 2', '%x\n---\na: 1', '{a: 1}}', 'a: !!int x', 'a: !!foo x', 'a: !!map x', '{<<: 1}', '{{a: 1}: 1}'): yield c('put t -', done, stdin=d)
    r = random.Random(5)
    for _ in range(300):
        d = r.choice([x for x in docs if x] + ['a: {b: [c, "d"], e: \'f\'}\n- g', '- a: 1\n  b:\n    - c\n    - d: |\n        e\n      f: >-\n        g\n  h: "i"\n', '[{a: "b", c: [1, 2]}, {d: !!binary aGk=}]'])
        for _ in range(r.randint(1, 3)): i = r.randint(0, len(d)); d = d[:i] + r.choice(('', '', *'{}[],:?-#&*!|>\'"% \n\t@`a1', ': ', ' #', '- ', '\n  ')) + d[i + r.randint(0, 1):]
        yield c('put t -', done, stdin=d) if r.random() < .5 or d == '-' or d.startswith(('--', 'file:')) else c('put t', done, words=[d])
    many = lambda k: '[' + ', '.join('{k: %d, v: x%d}' % (i, i) for i in range(k)) + ']'
    left = lambda ids, table='t': answer({'UnprocessedItems': {table: [{'PutRequest': {'Item': {'k': n(str(i)), 'b': {'B': 'aGk='}, 's': {'SS': ['x']}, 'n': {'NS': ['1']}, 'l': {'L': [{'M': {'B': s('q')}}]}}}} for i in ids]}})
    for k in (1, 2, 24, 25, 26, 51): yield c('put t', [answer({'UnprocessedItems': {}})] * 4, words=[many(k)]); yield c('put t -', [answer({})] * 4, stdin=many(k))
    yield c('put t', [left([1, 2]), answer({'UnprocessedItems': {}})], words=[many(3)]); yield c('put t', [left(range(25)), left([7]), answer({})], words=[many(30)]); yield c('put t', [left([1], 'u')], words=[many(2)])
    for a in (bad, denied, [answer({})] + bad): yield c('put t', a, words=[many(30)]); yield c('put t', a, words=['{k: 1}'])
    for d in ('[{a: 1}, 5]', '[{a: 1}, {1: 2}]', '[{a: 1}, {b: 2012-10-17}]', '[1, 2]', '[{a: 1}, null]', '- {a: 1}\n- {a: 1}\n', '[' + '{a: 1}, ' * 25 + '{b: 2012-10-17}]', '[' + '{a: 1}, ' * 26 + '{1: b}]'): yield c('put t', [answer({})] * 3, words=[d])
    for x in ('--condition attribute_not_exists(k)', '--condition a = 1 and b = {2}', "--condition 'x y' = 1", '--condition', '--condition ""', '--condition "a ="', '--output json', '--query x', '--no-paginate', '--no-cli-pager'):
        for d in ('{k: 1}', '[{k: 1}, {k: 2}]'): yield case(f"ddb put t '{d}' {x}", done)
    yield c('put t -', done, stdin=b'a: \xff'); yield c('put t -', done, stdin=b'\xef\xbb\xbfa: 1')


usual = diff.comparable
def unclocked(b):
    if not isinstance(b, (bytes, str)): return b
    text = b.decode('latin-1') if isinstance(b, bytes) else b
    text = re.sub(r'package-deploy-\d+', 'package-deploy-T', text)
    text = re.sub(r'(?<="[SNB]S": )\[[^\]]*\]', lambda m: json.dumps(sorted(json.loads(m[0]))), text) if '"Expression' in text or '"Item"' in text else text
    text = re.sub(r'"EndTime": ?(17[6-9]|18)\d+(\.\d+)?', '"EndTime": NOW', text)
    return re.sub(r'Created\+by\+AWS\+CLI\+at\+\d{4}-\d\d-\d\dT\d\d%3A\d\d%3A\d\d(\.\d{6})?\+UTC', 'Created at T', text)


def checked(words, out):
    """`out` with each signature on a curve, which is made with something random, replaced by whether it is good."""
    m = re.search(rb'Signature[=": \t|]+([\w~-]+)', out)
    if words[0] != 'cloudfront' or not m: return out
    sig = base64.b64decode(m[1].replace(b'-', b'+').replace(b'_', b'=').replace(b'~', b'/'))
    pem = open(os.path.join(diff.HOME, 'work/k.pem'), 'rb').read().replace(b'\r', b''); own = re.search(rb'-----BEGIN (?:EC )?PRIVATE KEY-----(.*?)-----END', pem, re.S)
    if len(sig) > 80 or not own or b'BEGIN RSA' in pem and b'BEGIN EC' not in pem: return out
    policy = re.search(rb'Policy[=": \t|]+([\w~-]+)', out); expires = re.search(rb'Expires[=": \t|]+(\d+)', out)
    url = words[words.index('--url' if '--url' in words else '--resource') + 1]
    said = base64.b64decode(policy[1].replace(b'-', b'+').replace(b'_', b'=').replace(b'~', b'/')) if policy else b'{"Statement":[{"Resource":"%s","Condition":{"DateLessThan":{"AWS:EpochTime":%s}}}]}' % (url.encode(), expires[1])
    return out.replace(m[1], b'GOOD' if EC.new_key_from_der_data(base64.b64decode(b''.join(own[1].split()))).verify(hashlib.sha256(said).digest(), sig) else b'BAD')


def one(i):
    words, answers, env, files = JOBS[i]
    if not hasattr(one, 'stub'): one.stub = Stub()
    stub = one.stub
    here = lambda x: x.replace('@STUB@', stub.url).replace('@HOME@', diff.HOME)
    files = [(n, x.replace(b'@HOME@', diff.HOME.encode()), *t) if isinstance(x, bytes) and b'@HOME@' in x else (n, x, *t) for n, x, *t in files]
    env = {k: here(v) for k, v in env.items()}
    words = [here(w) for w in words] + ['--endpoint-url', stub.url]
    tidy = lambda b: checked(words, re.sub(rb'in "0", line', b'in "<stdin>", line', re.sub(rb'(?<= to )202[6-9]-\d\d-\d\dT\d\d:\d\d:\d\dZ|(?<= and )202[6-9]-\d\d-\d\dT\d\d:\d\d:\d\dZ', b'NOW', re.sub(rb'(expires in .*) at 20\d\d-.*', rb'\1 at NOW', re.sub(rb'package-deploy-\d+', b'package-deploy-T', b)))))
    diff.comparable = lambda sent: [(m, p, [x for x in h if x[0] != 'Content-Length' or 'EndTime": NOW' not in unclocked(b)], unclocked(b), a) for m, p, h, b, a in usual(sent)]
    wrong = [('harness', '', 'stuck')]
    for _ in range(3):
        try: wrong = compare(stub, words, answers, False, env, files, tidy=tidy)
        except Stuck: continue
        except Exception: wrong = [('harness', '', traceback.format_exc())]
        if not (wrong and ('JUST_NOW' in env or words[0] == 'codecommit')): break
    given = [f'{n}: {x[:300]!r}' for n, x, *_ in files if isinstance(x, bytes) and n in ('stdin', 'work/t.yaml', 'work/p.json')]
    return words + given, answers.__name__ if isinstance(answers, type) else type(answers).__name__ if callable(answers) else answers, wrong


if __name__ == '__main__': main(cases, one)
