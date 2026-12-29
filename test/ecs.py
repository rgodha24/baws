"""The hand-made commands of ecs, deploy, lightsail, servicecatalog, configservice and gamelift.

    gen/py test/ecs.py [--show N] [--jobs N] [REGEX]
    gen/py test/ecs.py --terminal    on a terminal and by the real clock, which takes a minute

Made alike before they are compared: the time of day in what is printed and in the usual description of a bundle, random
names of files, and archives, which are compared by what is in them: names, modes, times and contents, sorted by name.
"""
import concurrent.futures, ctypes, hashlib, io, pty, random, signal, ssl, tempfile, zipfile
import by_hand, diff
from by_hand import *

def answer(v, status=200, kind=JSON): return status, kind, json.dumps(v).encode()
def no(code='AccessDeniedException', text='You may not.', status=400): return answer({'__type': code, 'message': text}, status)
def xml(text, status=200): return status, XML, text.encode()
def no_xml(code='AccessDenied', text='You may not.', status=403): return xml(f'<ErrorResponse><Error><Type>Sender</Type><Code>{code}</Code><Message>{text}</Message></Error><RequestId>r</RequestId></ErrorResponse>', status)
def no_s3(code='AccessDenied', text='Denied', status=403): return xml(f'<Error><Code>{code}</Code><Message>{text}</Message></Error>', status)
E_ = answer({})

def c(line, answers=(E_,), env=None, files=(), etc=None, region='us-east-1'):
    """STUB stands for where the stub is. The clients that `--endpoint-url` is not for find it in the environment."""
    words = shlex.split(line)
    if region and '--region' not in words: words += ['--region', region]
    return words, answers if callable(answers) else list(answers), {'AWS_ENDPOINT_URL': 'STUB', **(env or {})}, list(files), etc

KEYLESS = {'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}
CONFIGS = [('.aws/config', CONFIG), ('.aws/credentials', CREDS)]


# ecs deploy
CLUSTER = 'arn:aws:ecs:us-east-1:1:cluster/prod'; SERVICE = 'arn:aws:ecs:us-east-1:1:service/prod/web'
SPEC = b'version: 0.0\nResources:\n  - TargetService:\n      Type: AWS::ECS::Service\n      Properties:\n        TaskDefinition: "<TASK>"\n        LoadBalancerInfo:\n          ContainerName: "caf\xc3\xa9"\n          ContainerPort: 80\n'

def ecs_deploys():
    task = {'family': 'web', 'containerDefinitions': [{'name': 'web', 'image': 'nginx', 'memory': 128, 'environment': [{'name': 'é', 'value': 'x'}]}]}
    def group(ready=5, end=60, platform='ECS', services=({'serviceName': 'web', 'clusterName': 'prod'},), **more):
        d = {'deploymentGroupInfo': {'computePlatform': platform, 'ecsServices': list(services), 'blueGreenDeploymentConfiguration': {'deploymentReadyOption': {'actionOnTimeout': 'CONTINUE_DEPLOYMENT', 'waitTimeInMinutes': ready}, 'terminateBlueInstancesOnDeploymentSuccess': {'action': 'TERMINATE', 'terminationWaitTimeInMinutes': end}}}}
        d['deploymentGroupInfo'].update(more); return answer({k: v for k, v in d.items()})
    found = lambda **m: answer({'services': [{**{'serviceArn': SERVICE, 'serviceName': 'web', 'clusterArn': CLUSTER}, **m}]})
    app = lambda p='ECS': answer({'application': {'applicationName': 'a', 'computePlatform': p}})
    made = answer({'taskDefinition': {'taskDefinitionArn': 'arn:aws:ecs:us-east-1:1:task-definition/web:7'}}); began = answer({'deploymentId': 'd-1'})
    state = lambda s: answer({'deploymentInfo': {'status': s}})
    ok = [found(), app(), group(), made, began, state('Succeeded')]
    line = 'ecs deploy --service web --task-definition task.json --codedeploy-appspec spec'
    def files(spec=SPEC, t=json.dumps(task).encode()): return [('work/task.json', t), ('work/spec', spec)]
    for x in ('', '--cluster prod', "--cluster ''", '--codedeploy-application app', '--codedeploy-deployment-group dg', '--codedeploy-application app --codedeploy-deployment-group dg --cluster c', '--endpoint-url STUB/own', '--output text --query x', '--bad', 'extra'): yield c(f'{line} {x}', ok, files=files())
    yield c('ecs deploy'); yield c('ecs deploy --service web'); yield c(line, ok, files=files(), region=None); yield c(line, ok, files=files(), env=KEYLESS); yield c(line, ok, files=files() + CONFIGS, env={'AWS_PROFILE': 'plain'})
    yield c(line, ok, files=files(json.dumps({'version': 0.0, 'Resources': [{'a': {'properties': {'taskdefinition': None, 'x': [1, 2.50, True, None, '<é>']}}}, {'b': {'Properties': {'TaskDefinition': 'old'}}}], 'Hooks': [{'BeforeInstall': 'f'}]}).encode()))
    for spec in (b'', b'{}', b'[]', b'"text"', b'3', b'null', b'{"resources": null}', b'{"resources": 3}', b'{"resources": {}}', b'{"resources": {"a": 1}}', b'{"resources": "x"}', b'{"resources": []}', b'{"resources": [null]}', b'{"resources": [["a"]]}', b'{"resources": [[]]}', b'{"resources": ["x"]}', b'{"resources": [{}]}', b'{"resources": [{"a": null}]}',
                 b'{"resources": [{"a": {}}]}', b'{"resources": [{"a": []}]}', b'{"resources": [{"a": {"properties": null}}]}', b'{"resources": [{"a": {"properties": {}}}]}', b'{"resources": [{"a": {"PROPERTIES": {"x": 1}}}]}', b'{"resources": [{"a": {"properties": "s"}}]}', b'\xff', b'\xef\xbb\xbf{}', b'version: 0.0\r\nresources:\r\n- a: {properties: {taskDefinition: x}}\r\n'): yield c(line, ok, files=files(spec))
    for t in (b'', b'{', b'[1]', b'"x"', b'{"family": "f"}', b'{"family": "f", "containerDefinitions": [], "nope": 1}', b'a\xc3', b'ab\xe2\x28', b'\xe2\x82\x28', b'\xe2\x82', b'\x80', b'null'): yield c(line, ok, files=files(t=t))
    yield c(line, ok); yield c(line, ok, files=files()[:1]); yield c(line.replace('task.json', '~/work/task.json').replace(' spec', ' $HOME/work/spec'), ok, files=files()); yield c(line.replace('task.json', '.'), ok, files=files())
    for i in range(5): yield c(line, ok[:i] + [no()], files=files()); yield c(line, ok[:i] + [E_], files=files())
    yield c(line, ok[:5] + [no()], files=files())
    yield c(line, [answer({'services': []})], files=files()); yield c(line + ' --cluster c9', [answer({'services': [], 'failures': [{'arn': 'a', 'reason': 'MISSING'}]})], files=files()); yield c(line, [found(clusterArn='x')], files=files())
    long = 'n' * 40 + 'é' * 20; yield c(line, [found(serviceName=long, clusterArn='a/' + long)] + ok[1:2] + [group(services=({'serviceName': long, 'clusterName': long},))] + ok[3:], files=files())
    yield c(line, [found(), app('Server')], files=files()); yield c(line, [found(), app('Server'), group()], files=files()); yield c(line, [found(), app(), group(platform='Lambda')], files=files())
    for s in ([], [{'serviceName': SERVICE, 'clusterName': CLUSTER}], [{'serviceName': 'x', 'clusterName': 'prod'}], [{'serviceName': 'web', 'clusterName': 'x'}], [{'serviceName': 'web', 'clusterName': 'prod'}, {'serviceName': 'x', 'clusterName': 'y'}]): yield c(line, [found(), app(), group(services=s)] + ok[3:], files=files())
    for a, b in ((0, 0), (15, 5), (15, 6), (300, 50), (300, 51), (2880, 2880)): yield c(line, [found(), app(), group(a, b)] + ok[3:], files=files())
    yield c(line, [found(), app(), group(blueGreenDeploymentConfiguration={'deploymentReadyOption': {'actionOnTimeout': 'x'}})] + ok[3:], files=files())
    for s in ('Failed', 'Stopped'): yield c(line, ok[:5] + [state(s)], files=files())
    yield c(line, ok[:5] + [state('InProgress'), state('Succeeded')], files=files())


# ecs monitor-express-gateway-service and --monitor-resources
def res(name, status='ACTIVE', at=1700000000, **more): return {'arn': 'arn:' + name, 'status': status, 'updatedAt': at, **more}

def rev(name='r1', **made):
    return {'serviceRevisionArn': 'arn:' + name, 'taskDefinition': 'arn:task:' + name, 'ecsManagedResources': made}

class Gate:
    """The service, with what each look at it finds. A tick begins with DescribeExpressGatewayService."""
    ticks, view = [], {}
    def __init__(self): self.n = -1
    def __call__(self, command, path, headers, body):
        op = headers['X-Amz-Target'].split('.')[1]; ask = json.loads(body)
        if op == 'DescribeExpressGatewayService': self.n += 1
        now = {**self.view, **self.ticks[min(self.n, len(self.ticks) - 1)]} if self.n >= 0 else self.view
        v = now.get(op)
        if callable(v): v = v(ask)
        if v == 'interrupt':
            for p in os.listdir('/proc'):
                try:
                    if p.isdigit() and open(f'/proc/{p}/stat').read().rsplit(')', 1)[1].split()[1] == str(os.getpid()): os.kill(int(p), signal.SIGINT)
                except (FileNotFoundError, ProcessLookupError): pass
            time.sleep(.5); v = {'service': GATE}
        return v if isinstance(v, tuple) else answer(v if v is not None else {})

GATE = {'cluster': 'prod', 'serviceName': 'web', 'serviceArn': SERVICE, 'status': {'statusCode': 'ACTIVE'}, 'activeConfigurations': [{'serviceRevisionArn': 'arn:r1'}]}
STOP = {'DescribeExpressGatewayService': no('ServerNope', 'That is all.')}

def gate(*ticks, **view):
    usual = {'DescribeExpressGatewayService': {'service': GATE}, 'DescribeServices': {'services': [{'serviceArn': SERVICE, 'events': [{'id': '1', 'message': '(service web) has begun é.'}, {'id': '0', 'message': 'old'}]}]}}
    return type('Now', (Gate,), {'view': {**usual, **view}, 'ticks': list(ticks) + [STOP]})

def monitors():
    line = 'ecs monitor-express-gateway-service --service-arn ' + SERVICE
    full = dict(ingressPaths=[{'accessType': 'PUBLIC', 'endpoint': 'https://web.example/', 'loadBalancer': res('lb'), 'loadBalancerSecurityGroups': [res('sg1', 'PROVISIONING'), res('sg2', 'FAILED', statusReason='No room.\nNone')], 'certificate': res('cert', 'DELETED'), 'listener': res('listen', 'DEPROVISIONING'), 'rule': res('rule'), 'targetGroups': [res('tg1'), res('tg2', at=1700000000.75)]}],
                autoScaling={'scalableTarget': res('st'), 'applicationAutoScalingPolicies': [res('p1'), res('p2', at=0)]}, metricAlarms=[res('alarm')], serviceSecurityGroups=[res('ssg')], logGroups=[res('logs', statusReason='é')])
    two = {'service': {**GATE, 'activeConfigurations': [{'serviceRevisionArn': 'arn:r1'}, {'serviceRevisionArn': 'arn:r2'}]}}
    revs = lambda *r, **m: {'serviceRevisions': list(r), **m}
    one = {'DescribeServiceRevisions': revs(rev(**full))}
    for x in ('', '--mode TEXT-ONLY', '--resource-view RESOURCE', '--color on', '--color off', '--mode INTERACTIVE', '--mode x', '--resource-view x', '--timeout x', '--timeout 1.5', '--timeout 0', '--timeout -1', '--timeout 2', '--output text --query a', '--endpoint-url STUB/own', '--bad'): yield c(f'{line} {x}', gate(one))
    yield c('ecs monitor-express-gateway-service'); yield c(line, gate(one), region=None); yield c(line, gate(one), env=KEYLESS); yield c(line, gate(one), env={'TZ': 'Asia/Tokyo'})
    for f in (b'[default]\ncli_timestamp_format = wire\n',): yield c(line, gate(one), files=[('.aws/config', f)]); yield c(line, gate(one, {'DescribeServiceRevisions': revs(rev(logGroups=[res('logs', at=1700000000.25)]))}), files=[('.aws/config', f)])
    # What changes from look to look.
    yield c(line, gate(one, one, {'DescribeServiceRevisions': revs(rev(logGroups=[res('logs', 'ACTIVE', 1700000001)], metricAlarms=[res('alarm'), res('new')])), 'DescribeServices': {'services': [{'events': []}]}}, one))
    yield c(line, gate({'DescribeServiceRevisions': revs()}, one)); yield c(line, gate({'DescribeServiceRevisions': revs(rev())}, {'DescribeServiceRevisions': {'serviceRevisions': [{'serviceRevisionArn': 'x'}]}}))
    for s in ({}, {'service': {}}, {'service': {'serviceArn': SERVICE}}, {'service': {**GATE, 'activeConfigurations': []}}): yield c(line, gate({**one, 'DescribeExpressGatewayService': s}))
    yield c(line, gate(one, {**one, 'DescribeExpressGatewayService': {}}, one))
    gone = no('InvalidParameterException', 'Cannot call DescribeServiceRevisions for a service that is INACTIVE.')
    yield c(line, gate(one, {'DescribeServiceRevisions': gone}, one)); yield c(line, gate({'DescribeExpressGatewayService': gone})); yield c(line, gate({'DescribeServiceRevisions': no('InvalidParameterException', 'Something else.')})); yield c(line, gate({'DescribeServiceRevisions': no()})); yield c(line, gate({**one, 'DescribeServices': no()}))
    # Several revisions together.
    late = lambda n, at, **m: res(n, at=at, **m)
    for a, b in ((dict(logGroups=[late('l', 5)]), dict(logGroups=[late('l', 6, statusReason='newer')])), (dict(logGroups=[late('l', 6)]), dict(logGroups=[late('l', 5)])), (dict(logGroups=[late('l', 6)]), dict(logGroups=[{'arn': 'arn:l'}])), (dict(logGroups=[{'arn': 'arn:l'}]), dict(logGroups=[late('l', 6)])), (dict(logGroups=[{'status': 'PROVISIONING'}, res('x')]), dict(logGroups=[late('l', 6)])),
                 (dict(ingressPaths=[{'endpoint': 'a', 'loadBalancer': res('lb')}]), dict(ingressPaths=[{'endpoint': 'a', 'loadBalancer': res('lb2'), 'rule': res('r')}, {'endpoint': 'b', 'rule': res('r', at=9)}])), (dict(ingressPaths=[{'loadBalancer': res('lb')}]), dict(ingressPaths=[{'endpoint': 'a', 'loadBalancer': res('lb2')}])), (full, full), ({}, full), (full, {})):
        yield c(line, gate({'DescribeExpressGatewayService': two, 'DescribeServiceRevisions': revs(rev('r1', **a), rev('r2', **b))}))
        depl = {'ListServiceDeployments': {'serviceDeployments': [{'serviceDeploymentArn': 'arn:d1'}]}, 'DescribeServiceDeployments': {'serviceDeployments': [{'serviceDeploymentArn': 'arn:d1', 'status': 'IN_PROGRESS', 'statusReason': 'why', 'targetServiceRevision': {'arn': 'arn:r2'}, 'sourceServiceRevisions': [{'arn': 'arn:r1'}]}]},
                'DescribeServiceRevisions': lambda ask, a=a, b=b: revs(rev('r2', **b) if ask['serviceRevisionArns'] == ['arn:r2'] else rev('r1', **a))}
        yield c(line + ' --resource-view DEPLOYMENT', gate(depl))
    yield c(line, gate({'DescribeExpressGatewayService': two, 'DescribeServiceRevisions': revs(rev())}))
    d = line + ' --resource-view DEPLOYMENT'
    def deployment(**m): return {**depl, 'DescribeServiceDeployments': {'serviceDeployments': [{'serviceDeploymentArn': 'arn:d1', 'status': 'SUCCESSFUL', 'targetServiceRevision': {'arn': 'arn:r2'}, **m}]}}
    for t in (deployment(), deployment(sourceServiceRevisions=[]), deployment(sourceServiceRevisions=[{'arn': 'arn:r1'}, {'arn': 'arn:r0'}]), deployment(targetServiceRevision={}), {**depl, 'DescribeServiceDeployments': {'serviceDeployments': []}}, {**depl, 'DescribeServiceDeployments': {}}, {**depl, 'ListServiceDeployments': {'serviceDeployments': []}}, {**depl, 'ListServiceDeployments': {'serviceDeployments': [{'status': 'x'}]}}, {**depl, 'ListServiceDeployments': {}},
              {**depl, 'DescribeServiceRevisions': revs()}, {**depl, 'DescribeServiceRevisions': lambda ask: revs(rev('r2')) if ask['serviceRevisionArns'] == ['arn:r2'] else revs()}, {**deployment(sourceServiceRevisions=[]), 'DescribeServiceRevisions': lambda ask: revs(rev('r2')) if ask['serviceRevisionArns'] else revs()}): yield c(d, gate(t)); yield c(d + ' --color on', gate(t, t))
    for op in ('ListServiceDeployments', 'DescribeServiceDeployments', 'DescribeServiceRevisions', 'DescribeServices'):
        yield c(d, gate({**depl, op: no()}))
        for f in ([{'arn': 'a', 'reason': 'MISSING'}], [{'arn': 'a', 'reason': 'BROKEN'}, {'arn': 'b', 'reason': 'MISSING'}, {'arn': 'c', 'reason': 'é'}], [{'arn': 'a'}], [{'reason': 'x'}]): yield c(d, gate({**depl, op: {'failures': f, 'serviceDeployments': [], 'serviceRevisions': [], 'services': []}}))
        yield c(d, gate({**depl, op: {}}))
    yield c(line, gate(one, {'DescribeExpressGatewayService': 'interrupt'})); yield c(line + ' --color on', gate({'DescribeExpressGatewayService': 'interrupt', **one}))

    created = {'service': {**GATE, 'createdAt': 1700000000}}
    for name, op, args in (('create', 'CreateExpressGatewayService', '--execution-role-arn e --infrastructure-role-arn i --primary-container image=x'), ('update', 'UpdateExpressGatewayService', f'--service-arn {SERVICE} --cpu 256'), ('delete', 'DeleteExpressGatewayService', f'--service-arn {SERVICE}')):
        base = f'ecs {name}-express-gateway-service {args}'
        for x in ('', '--monitor-resources', '--monitor-resources --monitor-mode', '--monitor-resources --monitor-mode INTERACTIVE', '--monitor-resources --monitor-mode TEXT-ONLY', '--monitor-resources RESOURCE --monitor-mode TEXT-ONLY', '--monitor-resources DEPLOYMENT --monitor-mode TEXT-ONLY --color on', '--monitor-mode TEXT-ONLY', '--monitor-mode', '--monitor-resources x', '--monitor-mode x', '--monitor-mode TEXT-ONLY --monitor-resources --output text',
                  '--monitor-resources --monitor-mode TEXT-ONLY --output yaml --endpoint-url STUB/own', '--monitor-resources --monitor-resources RESOURCE --monitor-mode TEXT-ONLY', '--monitor-mode TEXT-ONLY --monitor-resources --generate-cli-skeleton', '--monitor-resources --generate-cli-skeleton output', '--monitor-mode TEXT-ONLY --monitor-resources --generate-cli-skeleton output'):
            yield c(f'{base} {x}', gate({**depl}, **{op: created}))
        yield c(f'{base} --monitor-resources --monitor-mode TEXT-ONLY', gate(one, **{op: no()})); yield c(f'{base} --monitor-resources --monitor-mode TEXT-ONLY', gate(one, **{op: {}})); yield c(f'{base} --monitor-resources --monitor-mode TEXT-ONLY', gate({**depl, 'DescribeServices': {}}, **{op: created}))
    yield c('ecs create-express-gateway-service --monitor-resources'); yield c('ecs list-clusters --monitor-resources')


# deploy push
def tree(path):
    """More than files: links, modes and what is no file."""
    os.makedirs(path + '/scripts/deep')
    for n, t, m in (('appspec.yml', 'version: 0.0\n', 0o644), ('scripts/run.sh', '#!/bin/sh\n' + 'echo again\n' * 400, 0o755), ('scripts/deep/é.txt', 'x', 0o600), ('.hidden', 'h', 0o644), ('empty', '', 0o444)):
        with open(f'{path}/{n}', 'w') as f: f.write(t)
        os.chmod(f'{path}/{n}', m); os.utime(f'{path}/{n}', (1700000001, 1700000001.7))
    os.mkdir(path + '/.git'); open(path + '/.git/HEAD', 'w').write('ref'); os.utime(path + '/.git/HEAD', (1e9, 1e9)); os.mkdir(path + '/none')
    os.symlink('appspec.yml', path + '/link'); os.symlink('scripts', path + '/linked-dir')

def noise(n):
    def make(path): open(path, 'wb').write(random.Random(5).randbytes(n)); os.utime(path, (1e9, 1e9))
    return make

def pushes():
    up = 200, {'ETag': '"tag1"'}, b''; ver = 200, {'ETag': '"tag1"', 'x-amz-version-id': 'v 1'}, b''
    app = [('work/app', tree)]; line = 'deploy push --application-name App --s3-location s3://bkt/dir/key.zip'
    for x in ('--source app', '--source app --ignore-hidden-files', '--source app --no-ignore-hidden-files', '--source app --ignore-hidden-files --no-ignore-hidden-files', '--source ./app/', "--source app --description 'my é'", "--source app --description ''", '--source app/scripts/..', '--source app/scripts', '--source none', '--source app/appspec.yml', "--source ''", '', '--source app --endpoint-url STUB/own', '--source app --output text', '--source app --bad'): yield c(f'{line} {x}', [up, E_], files=app); yield c(f'{line} {x}', [ver, E_], files=app)
    yield c(line, [up, E_], files=[('work/appspec.yml', b'x', 1700000000)]); yield c(line + ' --source app', [up, E_], files=app, env={'TZ': 'Asia/Tokyo'}); yield c(line + ' --source app', [up, E_], files=app, env=KEYLESS); yield c(line + ' --source app', [up, E_], files=app, region=None); yield c(line + ' --source app --no-sign-request', [up, E_], files=app)
    for l in ('', 's3://', 's3://b', 's3://b/', 's3:///k', 's3:///a/b', 's3://b//', 'b/k', 's3://b/k/', 's3://b/a?b c', 'S3://b/k'): yield c(f"deploy push --application-name App --s3-location '{l}' --source app", [up, E_], files=app)
    yield c('deploy push'); yield c('deploy push --application-name a')
    s = line + ' --source app'
    yield c(s, [no_s3()], files=app); yield c(s, [(200, {}, b'')], files=app); yield c(s, [up, no()], files=app); yield c(s, [no_s3('NoSuchBucket', 'No bucket', 404)], files=app)
    def gone(path): tree(path); os.symlink('nowhere', path + '/z-broken')
    def old(path): tree(path); os.utime(path + '/empty', (3e8, 3e8))
    def shut(path): tree(path); os.chmod(path + '/empty', 0); os.chmod(path + '/none', 0)
    for t in (gone, old, shut): yield c(s, [up, E_], files=[('work/app', t)])
    # In parts.
    begin = xml('<InitiateMultipartUploadResult><UploadId>u/1</UploadId></InitiateMultipartUploadResult>'); done = xml('<CompleteMultipartUploadResult><ETag>"all"</ETag></CompleteMultipartUploadResult>'); part = 200, {'ETag': '"p"'}, b''
    big = [('work/app/appspec.yml', b'x', 1700000000), ('work/app/big', noise(14_000_000))]
    for a in ([begin, part, part, part, done, E_], [no_s3()], [begin, part, no_s3(), (204, {}, b'')], [begin, no_s3(), no_s3('NoSuchUpload', 'gone', 404)], [begin, part, part, part, no_s3(), (204, {}, b'')], [begin, part, part, part, (200, {'x-amz-version-id': 'v2', **XML}, done[2]), E_], [E_]): yield c(s, a, files=big)
    yield c(s, [up, E_], files=[('work/app/appspec.yml', b'x', 1700000000), ('work/app/big', noise(6_000_000))])


# deploy register, deregister, install, uninstall
def instances():
    arn = 'arn:aws:iam::123456789012:user/AWS/CodeDeploy/box'
    user = xml(f'<CreateUserResponse><CreateUserResult><User><Path>/AWS/CodeDeploy/</Path><UserName>box</UserName><Arn>{arn}</Arn></User></CreateUserResult></CreateUserResponse>')
    key = xml('<CreateAccessKeyResponse><CreateAccessKeyResult><AccessKey><UserName>box</UserName><AccessKeyId>AKIANEW</AccessKeyId><SecretAccessKey>s/e+c</SecretAccessKey></AccessKey></CreateAccessKeyResult></CreateAccessKeyResponse>')
    fine = xml('<R><ResponseMetadata><RequestId>r</RequestId></ResponseMetadata></R>')
    all_ = [user, key, fine, E_, E_]; line = 'deploy register --instance-name box'
    for x in ('', '--tags Key=a,Value=b Key=é,Value=', f'--iam-user-arn {arn}', f'--iam-user-arn {arn} --tags Key=a,Value=b', '--tags \'[{"Key":"a","Value":"b"}]\'', '--tags Key=a', '--tags x', '--iam-user-arn bad', f"--iam-user-arn '{arn} x'", "--iam-user-arn ''", '--iam-user-arn arn:aws:iam::123456789012:user/', '--endpoint-url STUB/own', '--bad', '--tags ' + ' '.join(f'Key={i},Value=v' for i in range(10)), '--tags ' + ' '.join(f'Key={i},Value=v' for i in range(11)),
              f"--tags Key={'k' * 129},Value=v", f"--tags Key=k,Value={'é' * 256}", f"--tags Key=k,Value={'v' * 257}"): yield c(f'{line} {x}', [E_, E_] if 'user/AWS' in x else all_)
    for n in ('i-1', 'a b', 'é', '', 'x' * 100, 'x' * 101, "a\n", 'A+=,.@_-9'): yield c(f"deploy register --instance-name '{n}'", all_)
    yield c('deploy register'); yield c(line, all_, region=None); yield c(line, all_, region=None, env={'AWS_REGION': 'eu-west-1'}); yield c(line, all_, region=None, files=CONFIGS, env=KEYLESS); yield c(line, all_, env=KEYLESS)
    for i in range(5):
        bad = no_xml('EntityAlreadyExists', 'User with name box already exists.', 409) if i < 3 else no()
        yield c(line + ' --tags Key=a,Value=b', all_[:i] + [bad])
    yield c(line, [fine]); yield c(line, [user, fine]); yield c(line, all_, files=[('work/codedeploy.onpremises.yml', b'old')]); yield c(line, all_, files=[('work/codedeploy.onpremises.yml/x', b'')])

    def info(**m): return answer({'instanceInfo': {'instanceName': 'box', 'iamUserArn': arn, 'tags': [], **m}})
    def rows(kind, names, marker=''):
        inner = ''.join(f'<member>{n}</member>' if kind == 'Policies' else f'<member><AccessKeyId>{n}</AccessKeyId></member>' for n in names); tag, op = ('PolicyNames', 'ListUserPolicies') if kind == 'Policies' else ('AccessKeyMetadata', 'ListAccessKeys')
        return xml(f'<{op}Response><{op}Result><{tag}>{inner}</{tag}><IsTruncated>{"true" if marker else "false"}</IsTruncated>' + (f'<Marker>{marker}</Marker>' if marker else '') + f'</{op}Result></{op}Response>')
    line = 'deploy deregister --instance-name box'; none = no_xml('NoSuchEntity', 'none', 404)
    gone = [info(), E_, rows('Policies', ['p1', 'p/2']), fine, fine, rows('Keys', ['AKIA' + 'K' * 12]), fine, fine]
    for x in ('', '--no-delete-iam-user', '--endpoint-url STUB/own', '--bad'): yield c(f'{line} {x}', gone)
    yield c(line, [info(tags=[{'Key': 'a', 'Value': 'b'}, {'Key': 'é', 'Value': ''}]), E_] + gone[1:]); yield c(line, [info(iamUserArn='plain')] + gone[1:]); yield c('deploy deregister'); yield c('deploy deregister --instance-name i-1'); yield c(line, gone, region=None); yield c(line, gone, env=KEYLESS)
    yield c(line, [info(), E_, rows('Policies', ['p1'], 'm/1='), fine, rows('Policies', ['p2']), fine, rows('Keys', ['AKIA' + 'K' * 12], 'm2'), fine, rows('Keys', []), fine])
    for a in ([no()], [answer({'instanceInfo': {'iamSessionArn': 'x'}})], [answer({'instanceInfo': {'iamUserArn': arn}})], [info(), no()], [info(), E_, none, none, none], [info(), E_, no_xml()], [info(), E_, rows('Policies', ['p']), none, no_xml()], [info(), E_, rows('Policies', []), rows('Keys', []), no_xml()], [info(tags=[{'Key': 'a', 'Value': 'b'}]), no()], [E_]): yield c(line, a)
    yield c(line, [info(tags=[{'Key': 'a'}]), E_])


def programs(**codes):
    """Programs that say how they were called, and end with a code."""
    out = []
    for name in ('apt-get', 'yum', 'dpkg', 'service'):
        if codes.get(name.replace('-', '_')) is None and name.replace('-', '_') in codes: continue
        def make(path, name=name, code=codes.get(name.replace('-', '_'), 0)):
            open(path, 'w').write(f'#!/bin/sh\necho "{name}: $*"; echo "{name} on stderr" >&2\n' + (f'kill -{-code} $$\n' if code < 0 else f'exit {code}\n')); os.chmod(path, 0o755)
        out.append(('work/bin/' + name, make))
    return out

UBUNTU = {'lsb-release': 'DISTRIB_ID=Ubuntu\nDISTRIB_RELEASE=22.04\nDISTRIB_CODENAME=jammy\nDISTRIB_DESCRIPTION="Ubuntu 22.04"\n'}; RHEL = {'redhat-release': 'Red Hat Enterprise Linux Server release 7.9 (Maipo)\n'}

def agents():
    path = {'PATH': 'bin:' + os.environ['PATH'], 'AWS_SESSION_TOKEN': 'to/k'}; conf = [('work/conf.yml', b'---\nregion: x\n')]
    got = 200, {'ETag': '"x"'}, b'#!/bin/sh\necho "installer: $*"; env | grep ^AWS_ | grep -v -e DATA_PATH -e ENDPOINT | sort\nls -l install 2>/dev/null | cut -c1-10\nexit ${CODE:-0}\n'
    line = 'deploy install --config-file conf.yml'; inst = 'codedeploy-agent/conf/codedeploy.onpremises.yml'
    for sys_ in (UBUNTU, RHEL):
        for x in ('', '--override-config', '--agent-installer s3://b/some/tool', '--agent-installer b/tool', "--agent-installer ''", '--agent-installer s3://b/dir/', '--endpoint-url STUB/own', '--bad'): yield c(f'{line} {x}', [got], env=path, files=conf + programs(), etc=sys_)
        yield c(line, [got], env={**path, 'CODE': '3'}, files=conf + programs(), etc=sys_); yield c(line, [no_s3()], env=path, files=conf + programs(), etc=sys_); yield c(line, [got], env={k: v for k, v in path.items() if 'TOKEN' not in k}, files=conf + programs(), etc=sys_)
        for p in (programs(apt_get=100, yum=1), programs(apt_get=None, yum=None), programs(service=1), programs(service=None), programs(apt_get=-15, yum=-9)): yield c(line, [got], env={**path, 'PATH': 'bin:/usr/bin:/bin'}, files=conf + p, etc=sys_)
        for old in ('x', None):
            etc = {**sys_, inst: 'old'}
            yield c(line, [got], env=path, files=conf + programs(), etc=etc); yield c(line + ' --override-config', [got], env=path, files=conf + programs(), etc=etc); yield c(f'deploy install --config-file /etc/{inst} --override-config', [got], env=path, files=programs(), etc=etc)
        yield c(line, [got], env=path, files=programs(), etc=sys_); yield c(f'deploy install --config-file /etc/{inst}', [got], env=path, files=programs(), etc=sys_); yield c(line, [got], env=path, files=conf + programs(), etc={**sys_, 'codedeploy-agent/conf/': '777'}); yield c(line, [got], env=path, files=conf + programs(), etc={**sys_, 'codedeploy-agent': 'a file'})
        yield c(line, [got], env={**path, **KEYLESS}, files=conf + programs(), etc=sys_); yield c(line, [got], env=path, files=conf + programs(), etc=sys_, region=None); yield c(line, [got], env=path, files=conf + programs(), etc=sys_, region='eu-west-1')
        for p in (programs(), programs(service=1), programs(service=None), programs(dpkg=2, yum=2)):
            for etc in (sys_, {**sys_, inst: 'old'}, {**sys_, inst + '/': '755'}): yield c('deploy uninstall', env={**path, 'PATH': 'bin:/usr/bin:/bin'}, files=p, etc=etc)
        yield c('deploy uninstall', env=path, files=programs(), etc=sys_, region=None); yield c('deploy uninstall --bad', etc=sys_)
        # What answers there is a machine of EC2.
        for status in (200, 404): yield c('deploy uninstall', [(status, {}, b'ami-id')], env={**path, 'http_proxy': 'STUB', 'no_proxy': 'localhost'}, files=programs(), etc=sys_)
    for etc in ({}, {'lsb-release': 'DISTRIB_ID=NixOS\nDISTRIB_RELEASE="26.05"\nDISTRIB_CODENAME=x\n'}, {'lsb-release': 'DISTRIB_ID=Ubuntu\n'}, {'lsb-release': 'DISTRIB_ID = "Ubuntu Core"\nDISTRIB_RELEASE = 1\nDISTRIB_CODENAME=\n'}, {'debian_version': '12.1\n'}, {'redhat-release': 'Red Hat Enterprise Linux release 9.3 (Plow)\n'}, {'redhat-release': 'Red Hat Enterprise Linux Server 5.1\n'}, {'redhat-release': 'Red Hat Enterprise Linux Server\n'}, {'redhat-release': ''},
                {'arch-release': '', **RHEL}, {'system-release': 'Ubuntu 1', 'centos-release': 'CentOS Linux release 7.9.2009 (Core)\n'}, {**UBUNTU, **RHEL}): yield c('deploy uninstall', env=path, files=programs(), etc=etc)
    yield c('deploy install'); yield c('deploy uninstall', env=path, files=programs(), etc=UBUNTU, region=None)


# lightsail push-container-image
def lightsail():
    def tool(code=0, reads=True):
        def make(path): open(path, 'w').write('#!/bin/sh\necho "$@"\n' + ('cat; echo\n' if reads else '') + 'echo err >&2\n' + (f'kill {code}\n' if code < 0 else f'exit {code}\n').replace('kill -', 'kill -s ').replace('-s 9', '-9 $$')); os.chmod(path, 0o755)
        return [('work/bin/lightsailctl', make)]
    path = {'PATH': 'bin:/usr/bin:/bin'}; line = 'lightsail push-container-image --service-name svc --image img:é --label lbl'
    for x in ('', '--debug', '--endpoint-url https://x.example', '--no-paginate', '--output text', '--query a.b', '--profile other', '--profile none', '--region eu-west-1', '--no-sign-request', '--ca-bundle /some/ca', "--ca-bundle ''", '--cli-read-timeout 5', '--cli-connect-timeout 0', '--cli-read-timeout 0 --cli-connect-timeout 7', '--cli-binary-format raw-in-base64-out', '--color on', '--no-cli-pager', '--bad'):
        if x == '--debug': continue  # Its log is another matter.
        for r in ('us-east-1', None): yield c(f'{line} {x}', env=path, files=tool() + CONFIGS, region=r)
    yield c(line, env={**path, 'AWS_PROFILE': 'other'}, files=tool() + CONFIGS, region=None); yield c(line, env={**path, 'AWS_CA_BUNDLE': '/env/ca', 'AWS_REGION': 'x-1'}, files=tool(), region=None); yield c(line, env=path, files=tool() + [('.aws/config', b'[default]\nca_bundle = /conf/ca\n')], region=None); yield c(line, env={**path, **KEYLESS}, files=tool(), region=None)
    yield c(line, env=path, files=tool(3)); yield c(line, env=path, files=tool(-9)); yield c(line, env=path, files=tool(0, False)); yield c(line, env=path); yield c(line, env=path, files=[('work/bin/lightsailctl', b'not to be run')]); yield c('lightsail push-container-image'); yield c('lightsail push-container-image --service-name a --image b')


# servicecatalog generate
def catalog():
    up = 200, {'ETag': '"t"'}, b''; version = {'Id': 'pa-1', 'Name': 'é', 'CreatedTime': 1700000000.5}
    ok = [up, answer({'ProductViewDetail': {'ProductViewSummary': {'ProductId': 'p-1', 'Name': 'n'}, 'CreatedTime': 1700000000}, 'ProvisioningArtifactDetail': version, 'Tags': []})]; files = [('work/dir/t.json', b'{"Resources": {}}')]
    art = "--file-path dir/t.json --bucket-name bkt --provisioning-artifact-name v1 --provisioning-artifact-description 'd é' --provisioning-artifact-type CLOUD_FORMATION_TEMPLATE"
    p = f'servicecatalog generate product --product-name n --product-owner me --product-type CLOUD_FORMATION_TEMPLATE {art}'; a = f'servicecatalog generate provisioning-artifact --product-id prod-1 {art}'
    for x in ('', '--tags Key=a,Value=b', '--tags Key=a,Value=b Key=c,Value=d', '--tags a=b', '--tags x', '--tags Key=a=b', "--tags ''", '--tags \'["Key=a,Value=b"]\'', '--support-description s --support-email e@x --product-description d --product-distributor D', "--support-email ''", '--endpoint-url STUB/own', '--output text --query Tags', '--bad'): yield c(f'{p} {x}', ok, files=files)
    done = [up, answer({'ProvisioningArtifactDetail': version, 'Info': {'TemplateUrl': 'u'}, 'Status': 'CREATING'})]
    for x in ('', '--endpoint-url STUB/own', '--output yaml'): yield c(f'{a} {x}', done, files=files)
    for r in sorted(REGIONS): yield c(a, done, files=files, region=r)
    for l in (p, a):
        yield c(l, ok, files=files, region=None); yield c(l, ok, files=files, region=None, env={'AWS_REGION': 'mars-1'}); yield c(l, ok, files=files, region=None, env={'AWS_DEFAULT_REGION': 'eu-west-1'}); yield c(l, ok, files=files, env=KEYLESS); yield c(l, ok); yield c(l.replace('dir/t.json', 'dir'), ok, files=files); yield c(l.replace('dir/t.json', '~/work/dir/t.json'), ok, files=files)
        yield c(l, [no_s3()], files=files); yield c(l, [no_s3('NoSuchBucket', 'none', 404)], files=files); yield c(l, [up, no()], files=files); yield c(l, ok, files=[('work/dir/t.json', b'')]); yield c(l, ok, files=[('work/dir/t.json', noise(700_000))]); yield c(l, ok, files=files, env={'AWS_REQUEST_CHECKSUM_CALCULATION': 'when_required'})
        yield c(l.replace('TEMPLATE', 'x'), ok, files=files)
        def parts(bad=None):
            def f(command, path, headers, body):
                if (command, path.split('=')[0]) == bad: return no_s3()
                if 'X-Amz-Target' in headers: return ok[1]
                if command == 'POST' and 'uploads' in path: return xml('<InitiateMultipartUploadResult><UploadId>u1</UploadId></InitiateMultipartUploadResult>')
                if command == 'POST': return xml('<CompleteMultipartUploadResult><ETag>"a"</ETag></CompleteMultipartUploadResult>')
                return 200, {'ETag': '"%s"' % hashlib.md5(body).hexdigest(), **({'x-amz-checksum-crc64nvme': headers['x-amz-checksum-crc64nvme']} if headers.get('x-amz-checksum-crc64nvme') else {})}, b''
            return f
        for bad in (None, ('POST', '/bkt/t.json?uploads'), ('POST', '/bkt/t.json?uploadId')): yield c(l, parts(bad), files=[('work/dir/t.json', noise(17_000_000))])
    yield c('servicecatalog generate'); yield c('servicecatalog generate product'); yield c('servicecatalog generate provisioning-artifact'); yield c('servicecatalog generate x')

REGIONS = [r for part in ('aws', 'aws-cn', 'aws-us-gov') for r in create_clidriver([]).session.get_available_regions('ec2', part)]


# configservice subscribe and get-status
def configs():
    topic = xml('<CreateTopicResponse><CreateTopicResult><TopicArn>arn:aws:sns:us-east-1:1:t</TopicArn></CreateTopicResult></CreateTopicResponse>'); here_ = 200, {}, b''
    shown = [answer({'ConfigurationRecorders': [{'name': 'default', 'roleARN': 'é', 'recordingGroup': {'allSupported': True, 'resourceTypes': []}}]}), answer({'DeliveryChannels': [{'name': 'default', 's3BucketName': 'b'}]})]
    line = 'configservice subscribe --s3-bucket {} --sns-topic {} --iam-role arn:aws:iam::1:role/r'
    for b in ('bkt', 'bkt/pre/fix', 's3://bkt/x', 'arn:aws:s3:us-west-2:123456789012:accesspoint/ap', ''):
        for t in ('topic', 'arn:aws:sns:us-east-1:1:old'):
            l = line.format(f"'{b}'", t); mid = [topic] if t == 'topic' else []
            yield c(l, [here_] + mid + [E_] * 3 + shown); yield c(l, [(404, {}, b'')] + [here_] + mid + [E_] * 3 + shown); yield c(l, [(403, {}, b'')] + mid + [E_] * 3 + shown, region='eu-west-1'); yield c(l, [(404, {}, b''), here_] + mid + [E_] * 3 + shown, region='eu-west-1')
    l = line.format('b', 't'); full = [here_, topic, E_, E_, E_] + shown
    for x in ('--endpoint-url STUB/own', '--output text', '--bad'): yield c(f'{l} {x}', full)
    for i in range(1, 7): yield c(l, full[:i] + [no() if i > 1 else no_xml()]); yield c(l, full[:i] + [E_ if i > 1 else xml('<R/>')])
    yield c(l, [(404, {}, b''), no_s3('BucketAlreadyExists', 'taken', 409)]); yield c(l, full, region=None); yield c(l, full, env=KEYLESS); yield c('configservice subscribe'); yield c('configservice subscribe --s3-bucket b')

    rec = lambda **m: answer({'ConfigurationRecordersStatus': [{'name': 'default', 'recording': True, 'lastStatus': 'SUCCESS', **m}]})
    chan = lambda *l: answer({'DeliveryChannelsStatus': list(l)}); ok = {'lastStatus': 'SUCCESS'}; bad = {'lastStatus': 'FAILURE', 'lastErrorCode': 'E1', 'lastErrorMessage': 'é no'}
    way = lambda a={}, b={}, d={}, n='default': {'name': n, 'configStreamDeliveryInfo': a, 'configHistoryDeliveryInfo': b, 'configSnapshotDeliveryInfo': d}
    line = 'configservice get-status'
    for r in (rec(), rec(recording=False), rec(**bad), rec(lastStatus='FAILURE'), rec(lastStatus='PENDING'), answer({'ConfigurationRecordersStatus': []}), answer({'ConfigurationRecordersStatus': [{'name': 'a', 'recording': True}]}), answer({'ConfigurationRecordersStatus': [{'name': 'a'}]}), answer({'ConfigurationRecordersStatus': [{}]}), E_, no()): yield c(line, [r, chan(way(ok, bad, ok), way(n='é'))])
    for d in (chan(), chan(way()), chan(way(ok)), chan(way(b=ok)), chan(way(d=bad)), chan(way({'lastStatus': 'FAILURE'})), chan(way({'lastErrorCode': 'x'})), chan({'name': 'x'}), E_, no()): yield c(line, [rec(), d])
    yield c(line + ' --endpoint-url STUB/own', [rec(), chan()]); yield c(line, [rec(), chan()], region=None); yield c(line + ' x')


# gamelift upload-build and get-game-session-log
def games():
    made = answer({'Build': {'BuildId': 'build-1', 'Name': 'n'}}); lent = answer({'UploadCredentials': {'AccessKeyId': 'AKIAOTHER', 'SecretAccessKey': 'o', 'SessionToken': 'to/k'}, 'StorageLocation': {'Bucket': 'bkt', 'Key': 'some/key'}}); up = 200, {'ETag': '"t"'}, b''
    line = 'gamelift upload-build --name n --build-version v --build-root app'; app = [('work/app', tree)]; ok = [made, lent, up]
    for x in ('', '--tags a=b', '--tags a=b c d=e=f =', '--operating-system AMAZON_LINUX_2', "--operating-system '' --server-sdk-version 5.0", '--server-sdk-version 4.0.2 --tags x', '--endpoint-url STUB/own', '--output text', '--no-sign-request', '--bad'): yield c(f'{line} {x}', ok, files=app)
    for r in ('none', 'app/none', 'app/empty', "''", './app/', '.', 'app/linked-dir', '~/work/app'): yield c(line.replace('root app', 'root ' + r), ok, files=app)
    for a in ([no()], [made, no()], [made, lent, no_s3()], [E_], [made, E_], [made, answer({'UploadCredentials': {'AccessKeyId': 'a'}, 'StorageLocation': {'Bucket': 'b', 'Key': 'k'}})]): yield c(line, a, files=app)
    yield c(line, ok, files=app, region=None); yield c(line, ok, files=app, env=KEYLESS); yield c(line, ok, files=app, env={'TZ': 'America/St_Johns'}); yield c('gamelift upload-build'); yield c(line, ok, files=app, env={'AWS_REQUEST_CHECKSUM_CALCULATION': 'when_required'})
    for n in (100_000, 3_000_000): yield c(line, ok, files=[('work/app/big', noise(n))])
    def parts(bad=None):
        def f(command, path, headers, body):
            if 'X-Amz-Target' in headers: return made if headers['X-Amz-Target'].endswith('CreateBuild') else lent
            if (command, path.split('=')[0]) == bad: return no_s3()
            if command == 'POST' and 'uploads' in path: return xml('<InitiateMultipartUploadResult><UploadId>u1</UploadId></InitiateMultipartUploadResult>')
            if command == 'POST': return xml('<CompleteMultipartUploadResult><ETag>"a"</ETag></CompleteMultipartUploadResult>')
            return 200, {'ETag': '"p%s"' % re.sub(r'\D', '', path.split('partNumber=')[-1].split('&')[0])}, b''
        return f
    for bad in (None, ('POST', '/bkt/some/key?uploads'), ('POST', '/bkt/some/key?uploadId'), ('PUT', '/bkt/some/key?uploadId')): yield c(line, parts(bad), files=[('work/app/big', noise(20_000_000))])
    log = 'gamelift get-game-session-log --game-session-id s-é --save-as out.zip'; url = lambda: [answer({'PreSignedUrl': 'URL/logs/x.zip?X-Sig=1&b=%20'}), (200, {}, b'PK-not\x00\xff' * 500)]
    yield c(log, url()); yield c(log, url(), files=[('work/out.zip', b'old' * 5000)]); yield c(log.replace('out.zip', 'no/out.zip'), url()); yield c(log.replace('out.zip', '.'), url()); yield c(log, [no()]); yield c(log, [E_]); yield c(log + ' --endpoint-url STUB/own', url()); yield c(log, url(), region=None); yield c('gamelift get-game-session-log')
    for s in (403, 404, 500, 503): yield c(log, url()[:1] + [(s, {}, b'<Error/>')])


def tls():
    """What only HTTPS shows: sums after a body, and bodies that are not signed."""
    up = 200, {'ETag': '"t"'}, b''; env = {'TLS': '1'}; app = [('work/app', tree)]; big = [('work/app/appspec.yml', b'x', 1700000000), ('work/app/big', noise(3_000_000))]
    made = answer({'Build': {'BuildId': 'build-1'}}); lent = answer({'UploadCredentials': {'AccessKeyId': 'AKIAOTHER', 'SecretAccessKey': 'o', 'SessionToken': 'to/k'}, 'StorageLocation': {'Bucket': 'bkt', 'Key': 'k'}})
    cat = "servicecatalog generate provisioning-artifact --product-id prod-1 --file-path t.json --bucket-name bkt --provisioning-artifact-name v1 --provisioning-artifact-description d --provisioning-artifact-type CLOUD_FORMATION_TEMPLATE"
    for e in (env, {**env, 'AWS_REQUEST_CHECKSUM_CALCULATION': 'when_required'}):
        for files in (app, big): yield c('deploy push --application-name App --s3-location s3://bkt/k --source app', [up, E_], env=e, files=files); yield c('gamelift upload-build --name n --build-version v --build-root app', [made, lent, up], env=e, files=files)
        for n in (0, 1000, 300_000, 3_000_000): yield c(cat, [up, E_], env=e, files=[('work/t.json', noise(n))])
    yield c('gamelift get-game-session-log --game-session-id s --save-as o', [answer({'PreSignedUrl': 'URL/x?y=1'}), (200, {}, b'data')], env=env)


def cases():
    for part in (tls, ecs_deploys, monitors, pushes, instances, agents, lightsail, catalog, configs, games): yield from part()


# What the harness needs beyond `diff.py`.
def contents(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        return repr(sorted((i.filename, i.date_time, oct(i.external_attr >> 16), i.external_attr & 0xffff, i.compress_type, i.create_system, i.create_version, i.extract_version, i.flag_bits, i.extra, i.comment, i.file_size, hashlib.sha256(z.read(i)).hexdigest()) for i in z.infolist())).encode()

SUMS = re.compile(r'x-amz-checksum-|x-amz-content-sha256|content-md5|content-length', re.I)

def unchunked(body):
    out, at = b'', 0
    while True:
        end = body.index(b'\r\n', at); n = int(body[at:end].split(b';')[0], 16)
        if n == 0: return out
        out += body[end + 2:end + 2 + n]; at = end + 4 + n

def seen_alike(seen, own=diff.comparable):
    out, parts = [], {}
    for method, path, headers, body in seen:
        m = re.search(r'partNumber=(\d+)', path)
        if diff.low(headers).get('x-amz-trailer'): body, headers = unchunked(body), [h for h in headers if h[0].lower() not in ('transfer-encoding', 'content-length')]  # Both cut a body into chunks as they like.
        if m: parts[int(m[1])] = body
        if body[:4] == b'PK\3\4': body = contents(body) if not m else b''
        elif m: body = b''
        else: body = re.sub(rb'(Uploaded by AWS CLI )[-\d]+T[\d:.]+', rb'\1NOW', body); out.append((method, path, headers, body)); continue
        out.append((method, path, [(k, '' if (SUMS.match(k) or k.lower() == 'x-amz-decoded-content-length') and v != 'UNSIGNED-PAYLOAD' and not v.startswith('STREAMING') else v) for k, v in headers], body))
    whole = b''.join(parts[k] for k in sorted(parts))
    if whole[:4] == b'PK\3\4':
        try: whole = contents(whole)
        except zipfile.BadZipFile: whole = b'in part'
    if whole: out.append(('PARTS', '', [], hashlib.sha256(whole).hexdigest().encode() if len(whole) > 5000 else whole))
    return own(out)
diff.comparable = seen_alike

def said_alike(b):
    b = re.sub(rb'\[20\d\d-\d\d-\d\d \d\d:\d\d:\d\dZ\]', b'[NOW]', b)
    return re.sub(rb'/tmp\S*/tmp[a-z0-9_]{8}(build-1\.zip)', rb'TEMP\1', b)

class Clock:
    """Time for the reference's monitor, which goes on by itself when it sleeps."""
    ahead = 0
    def time(self): return time.time() + self.ahead
    def sleep(self, s): self.ahead += s
import awscli.customizations.ecs.expressgateway.display_strategy as _a, awscli.customizations.ecs.serviceviewcollector as _b, awscli.customizations.ecs.monitorexpressgatewayservice as _c
_a.time = _b.time = _c.time = Clock()

ETC = {}
def with_etc(run):
    """Fills /etc as the case wants it, and afterwards shows what became of it beside the other files."""
    def f(words, env, home, cwd, stdin='/dev/null'):
        if ETC.get('now') is None: return run(words, env, home, cwd, stdin)
        for n in os.listdir('/etc'): (shutil.rmtree if os.path.isdir('/etc/' + n) else os.remove)('/etc/' + n)
        for n, text in {**KEPT, **ETC['now']}.items():
            path = '/etc/' + n; os.makedirs(os.path.dirname(path), exist_ok=True)
            if n.endswith('/'): os.chmod(path, int(text, 8))
            else: open(path, 'w').write(text)
        done = run(words, env, home, cwd, stdin)
        with open(home + '/etc-after', 'w') as out:
            for at, dirs, names in sorted(os.walk('/etc/codedeploy-agent')):
                for n in ['.'] + sorted(names): s = os.stat(f'{at}/{n}'); print(at, n, oct(s.st_mode), '' if n == '.' else open(f'{at}/{n}').read(), file=out)
        return done
    return f
diff.run_reference, diff.run_ours = with_etc(diff.run_reference), with_etc(diff.run_ours)

KEPT = {n: open('/etc/' + n).read() for n in ('resolv.conf', 'hosts', 'nsswitch.conf') if os.path.exists('/etc/' + n)}

def own_machine():
    """Beside a home, an /etc of its own, where this process is root."""
    own_home(); signal.signal(signal.SIGINT, signal.default_int_handler)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.mount(b'tmpfs', b'/etc', b'tmpfs', 0, b'size=16m') != 0: raise OSError(ctypes.get_errno(), 'mount')
    for n, text in KEPT.items(): open('/etc/' + n, 'w').write(text)
    uid, gid = os.getuid(), os.getgid()
    os.unshare(os.CLONE_NEWUSER)
    open('/proc/self/setgroups', 'w').write('deny'); open('/proc/self/uid_map', 'w').write(f'0 {uid} 1'); open('/proc/self/gid_map', 'w').write(f'0 {gid} 1')

ALL = []

CERTS = tempfile.mkdtemp(dir='/var/tmp')
def make_certificate():
    def ssl_(*w): subprocess.run([os.environ.get('OPENSSL') or 'openssl', *w], check=True, capture_output=True, cwd=CERTS)
    key = '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes', '-days', '30'
    ssl_('req', '-x509', *key, '-keyout', 'ca.key', '-out', 'pem', '-subj', '/CN=stub ca', '-addext', 'keyUsage=critical,keyCertSign')
    ssl_('req', '-x509', *key, '-CA', 'pem', '-CAkey', 'ca.key', '-keyout', 'key', '-out', 'leaf', '-subj', '/CN=stub', '-addext', 'subjectAltName=DNS:s.localhost', '-addext', 'basicConstraints=critical,CA:FALSE')

def tls_stub():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(CERTS + '/leaf', CERTS + '/key')
    stub = Stub(); stub.server.socket = ctx.wrap_socket(stub.server.socket, server_side=True); stub.url = stub.url.replace('http:', 'https:')
    return stub

def one(i):
    words, answers, env, files, etc = ALL[i]
    if not hasattr(one, 'plain'): one.plain, one.tls = Stub(), tls_stub()
    env = {**env, 'AWS_CA_BUNDLE': CERTS + '/pem', 'SSL_CERT_FILE': CERTS + '/pem'} if env.get('TLS') else env
    one.stub = one.tls if env.get('TLS') else one.plain
    url = one.stub.url; ETC['now'] = etc
    words = [w.replace('STUB', url) for w in words]; env = {k: v.replace('STUB', url) for k, v in env.items()}
    if isinstance(answers, list): answers = [(s, h, b.replace(b'URL/', url.encode() + b'/')) for s, h, b in answers]
    many = callable(answers) and not isinstance(answers, type)  # Parts go at once, so what is said of them has no order.
    def tidy(b):
        b = said_alike(b)
        if words[:2] == ['gamelift', 'upload-build']:
            # The archives differ by some bytes, and so do the sizes shown.
            b = re.sub(rb'[\d.]+ (Bytes|[KMG]iB)|\([\d.]+%\)', b'N', b)
        return b'\r'.join(sorted(set(b.split(b'\r')))) if many else b
    wrong = [('harness', '', 'stuck')]
    for turn in range(3):
        try: wrong = compare(one.stub, words, answers, True, env, files, ordered=not many, tidy=tidy)
        except Stuck: continue
        except Exception: wrong = [('harness', '', traceback.format_exc())]
        if not wrong or not many: break
    return words, repr(answers), wrong


def on_terminal(program, line, halt):
    """What a program shows on a terminal, how it ends, and what it asked. `halt`: seconds until Ctrl-C."""
    stub = Stub(); full = rev(logGroups=[res('logs')], serviceSecurityGroups=[res('sg', 'PROVISIONING')], metricAlarms=[res('alarm', 'FAILED', statusReason='No.')])
    stub.answers = gate(*[{'DescribeServiceRevisions': {'serviceRevisions': [full]}}] * 1000, DeleteExpressGatewayService={'service': GATE})(); stub.seen.clear()
    ours, theirs = pty.openpty(); home = tempfile.mkdtemp()
    p = subprocess.Popen([program, *line.split(), '--region', 'us-east-1'], stdin=theirs, stdout=theirs, stderr=theirs, cwd=home, start_new_session=True, env={**ENV, 'HOME': home, 'AWS_ENDPOINT_URL': stub.url, 'TERM': 'xterm-256color', 'LANG': 'C.UTF-8'}); os.close(theirs)
    if halt: threading.Timer(halt, p.send_signal, [signal.SIGINT]).start()
    out = b''; began = time.time()
    while True:
        try: data = os.read(ours, 65536)
        except OSError: break
        if not data: break
        out += data
    code = p.wait(); shutil.rmtree(home)
    return code, said_alike(out), sorted({h['X-Amz-Target'].split('.')[1] for _, _, h, _ in ((a, b, dict(h), d) for a, b, h, d in stub.seen)}), time.time() - began

def terminals():
    watch, delete = f'ecs monitor-express-gateway-service --service-arn {SERVICE}', f'ecs delete-express-gateway-service --service-arn {SERVICE} --monitor-resources'
    lines = [(watch + ' --mode TEXT-ONLY', 9), (watch + ' --mode TEXT-ONLY --color off', 9), (watch + ' --mode TEXT-ONLY --timeout 1', 0), (delete + ' --monitor-mode TEXT-ONLY', 9)]
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        both = [[pool.submit(on_terminal, w, *l) for w in (os.environ['AWS_REF'], diff.OURS)] for l in lines]
        full = [pool.submit(on_terminal, diff.OURS, l, 9) for l in (watch, watch + ' --mode INTERACTIVE', delete)]
        for l, (a, b) in zip(lines, both):
            a, b = a.result(), b.result(); same = a[:3] == b[:3] and (l[1] or abs(a[3] - b[3]) < 6); bad += not same
            print(l[0], 'the same' if same else f'DIFFERENT\n  reference {a}\n  ours      {b}')
        for f in full:
            code, out, asked, _ = f.result(); same = code != 0 and not asked and b'INTERACTIVE' in out; bad += not same
            print('left to the fallback' if same else 'DIFFERENT', code, out, asked)
    return bad


def main():
    if sys.argv[1:] == ['--terminal']: sys.exit(bool(terminals()))
    q = argparse.ArgumentParser(); q.add_argument('--show', type=int, default=200); q.add_argument('--jobs', type=int, default=6); q.add_argument('only', nargs='?')
    a = q.parse_args()
    began = time.time()
    ALL.extend(j for j in cases() if not a.only or re.search(a.only, ' '.join(j[0])))
    make_certificate(); create_clidriver([]); gc.freeze()
    with multiprocessing.Pool(a.jobs, own_machine) as pool: done = pool.map(one, diff.part(range(len(ALL))), chunksize=1)
    bad = [x for x in done if x[2]]
    for x in bad[:a.show]: print(told(1500, *x))
    print(f'{len(done)} commands, {len(done) - len(bad)} the same, {len(bad)} different in {time.time() - began:.0f} s')
    shutil.rmtree(CERTS)
    sys.exit(bool(bad))


if __name__ == '__main__': main()
