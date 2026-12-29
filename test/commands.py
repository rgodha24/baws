"""The commands that are no operation of a service, but for `s3`: see `s3.py`.

    gen/py test/commands.py [--show N] [REGEX]
"""
import base64, by_hand
from by_hand import *

NESTED = b'''[default]
region=us-west-2
s3 =
    max_concurrent_requests = 5
  multipart_threshold = 1MB
output = json
[profile "with space"]
region = eu-west-1
[profile plain]
# aws_x = 1
region : ap-south-1

[plugins]
cli_legacy_plugin_path = /x
'''
AUTH = base64.b64encode(b'AWS:pass-word').decode()

def cases():
    c = case
    keyless = {'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}
    n = dict(region=None)
    confs = {'nested': [('.aws/config', NESTED)], 'usual': [('.aws/config', CONFIG), ('.aws/credentials', CREDS)], 'none': [], 'short': [('.aws/config', b'[default]\nregion = a')], 'hollow': [('.aws/config', b'')],
             'windows': [('.aws/config', b'[default]\r\nregion = a\r\n')], 'bare': [('.aws/config', b'[default]\ns3 =\n')], 'broken': [('.aws/config', b'x')]}
    for files in confs.values():
        for k in ('region', 'output', 's3.max_concurrent_requests', 's3.new_one', 'default.region', 'default.s3.multipart_threshold', 'profile.plain.region', 'profile.new.region', 'profile.new.s3.a', 'plugins.x', 'aws_access_key_id',
                  'profile.other.aws_secret_access_key', 'new.thing', 'a.b.c.d', 'profile.with space.output', 'default', 'profile.x', 'in.x'):
            yield c(f"configure set '{k}' VALUE", files=files, **n)
            yield c(f"configure get '{k}'", files=files, **n)
        yield c("configure set region x --profile 'with space'", files=files, **n); yield c('configure set region x --profile plain', files=files, **n); yield c('configure set region x', env={'AWS_PROFILE': 'plain'}, files=files, **n)
        yield c('configure set s3.x.y z', files=files, **n); yield c('configure get region --profile plain', files=files, **n); yield c('configure get region --profile nope', files=files, **n)
        for e in ({}, keyless, {**keyless, 'AWS_PROFILE': 'plain'}, {**keyless, 'AWS_REGION': 'x-1'}, {**keyless, 'AWS_DEFAULT_REGION': 'y-1'}, {**keyless, 'AWS_PROFILE': 'other'}):
            yield c('configure list', env=e, files=files, **n)
        yield c('configure list --profile plain', env=keyless, files=files, **n); yield c('configure list --region q', env=keyless, files=files, **n); yield c('configure list-profiles', files=files, **n)
        yield c('configure', files=files + [('stdin', b'AKIANEW\nnewsecret\nus-east-2\ntext\n')], **n); yield c('configure', files=files + [('stdin', b'\n\n\n\n')], **n); yield c('configure', files=files + [('stdin', b'A\n')], **n)
        yield c('configure --profile zed', files=files + [('stdin', b'AKIANEW\n\nus-east-2\n\n')], **n); yield c('configure --profile other', files=files + [('stdin', b'\nxx \n\njson\n')], **n)
        for f in ('', '--format env', '--format env-no-export', '--format powershell', '--format windows-cmd', '--format process', '--format nope'): yield c(f'configure export-credentials {f}', env=keyless, files=files, **n)
        yield c('configure export-credentials --profile other', env=keyless, files=files, **n); yield c('configure export-credentials', files=files, **n)
    yield c('configure set region x', env={'AWS_CONFIG_FILE': 'some/dir/conf'}, **n); yield c('configure set aws_access_key_id x', env={'AWS_SHARED_CREDENTIALS_FILE': '~/creds'}, **n)
    for p in (b'{"Version":1,"AccessKeyId":"A","SecretAccessKey":"S","SessionToken":"T","Expiration":"2099-01-01T00:00:00Z"}', b'{"Version":1,"AccessKeyId":"A","SecretAccessKey":"S"}', b'{"Version":2}', b'x'):
        files = [('.aws/config', b'[default]\ncredential_process = /bin/sh -c "cat $HOME/keys; echo $_AWS_CLI_PROFILE_CHAIN >&2"\n'), ('keys', p)]
        for f in ('process', 'env'): yield c(f'configure export-credentials --format {f}', env=keyless, files=files, **n)
        yield c('configure list', env=keyless, files=files, **n)
    for chain in ('a', 'default', 'a,b,c,d', 'a,b,c'): yield c('configure export-credentials', env={'_AWS_CLI_PROFILE_CHAIN': chain}, **n)
    head = b'User Name,Access Key ID,Secret Access Key\n'
    for text in (head + b'u1,AK1,SK1\nu2 , AK2 , SK2\n', head + b'u1,,SK1\nu2,AK2,SK2', b'', b'User name,Access key ID\na,b\n', b'\xef\xbb\xbf' + head + b'u,a,s\r\n', head):
        for x in ('', '--skip-invalid', '--profile-prefix p-'): yield c(f'configure import --csv file://in.csv {x}', files=[('work/in.csv', text), ('.aws/credentials', b'[u1]\naws_access_key_id = old\nregion = keep\n')], **n)
    yield c('configure import', **n); yield c('configure import --csv file://none', **n)
    for x in ('configure nope', 'configure get', 'configure set a', 'configure set a b c', 'configure get a --bad', 'configure list extra', 'configure list-profiles x y', 'ecr get-login-password x', 'codecommit credential-helper', 'codecommit credential-helper store', 'servicecatalog generate',
              'ddb', 'history', 'eks get-token --cluster-name a --cluster-id b', 'eks get-token', 'rds generate-db-auth-token --hostname h', 'rds generate-db-auth-token --hostname h --port x --username u', 'dsql generate-db-connect-auth-token'): yield c(x)
    yield c('ecr get-login-password', [(200, JSON, json.dumps({'authorizationData': [{'authorizationToken': AUTH}]}).encode())]); yield c('ecr get-login-password', [(400, JSON, b'{"__type":"AccessDeniedException","message":"no"}')])
    yield c('ecr-public get-login-password', [(200, JSON, json.dumps({'authorizationData': {'authorizationToken': AUTH}}).encode())]); yield c('ecr get-login-password', [(200, JSON, json.dumps({'authorizationData': [{'authorizationToken': 'YQ=='}]}).encode())])
    for e in ({}, {'AWS_SESSION_TOKEN': 'to/ken'}, keyless):
        yield c('rds generate-db-auth-token --hostname db.example.com --port 5432 --username me', env=e); yield c("rds generate-db-auth-token --hostname DB.example.com --port 5432 --username 'a b/+é'", env=e)
        yield c('dsql generate-db-connect-auth-token --hostname x.dsql.us-east-1.on.aws', env=e); yield c('dsql generate-db-connect-admin-auth-token --hostname x.dsql.us-east-1.on.aws --expires-in 60', env=e)
        for r in ('us-east-1', 'eu-west-1', 'cn-north-1', 'us-gov-west-1'): yield c(f'eks get-token --cluster-name my-cluster --region {r}', env=e, **n)
        yield c('eks get-token --cluster-id my-cluster --output text', env=e); yield c('eks get-token --cluster-id my-cluster --query status', env=e)
        for a in ('v1', 'v1beta1', 'v1alpha1', 'v9'): yield c('eks get-token --cluster-name a', env={**e, 'KUBERNETES_EXEC_INFO': json.dumps({'apiVersion': 'client.authentication.k8s.io/' + a})})
        yield c('eks get-token --cluster-name a', env={**e, 'KUBERNETES_EXEC_INFO': '{'})
    yield c('rds generate-db-auth-token --hostname h --port 1 --username u', region=None)
    yield c('dsql generate-db-connect-auth-token --hostname h', region=None, env={'AWS_REGION': 'eu-west-2'})
    yield from sessions(c); yield from tails(c); yield from kubes(c); yield from tokens(c)
    yield c('sso logout', files=[('.aws/sso/cache/a.json', b'{"accessToken":"t"}'), ('.aws/sso/cache/b.json', b'{"x":1}'), ('.aws/sso/cache/c.json', b'nojson')], **n); yield c('sso logout', **n)


def answer(v, status=200, kind=JSON): return status, kind, json.dumps(v).encode()


def sessions(c):
    """A plugin that says what it was given."""
    def plugin(version='1.2.553.0', code=0):
        def make(path): open(path, 'w').write(f'#!/bin/sh\nif [ "$1" = --version ]; then echo "{version}"; exit; fi\nprintf "<%s>\\n" "$@" "$AWS_SSM_START_SESSION_RESPONSE"\nexit {code}\n'); os.chmod(path, 0o755)
        return [('work/bin/session-manager-plugin', make)]
    path = {'PATH': 'bin:' + os.environ['PATH']}
    begun = answer({'SessionId': 's-1', 'TokenValue': 'to/k', 'StreamUrl': 'wss://é', 'Other': 1}); no = answer({'__type': 'TargetNotConnected', 'message': 'i-1 is not connected.'}, 400)
    ran = answer({'clusterArn': 'arn:aws:ecs:us-east-1:1:cluster/c1', 'taskArn': 'arn:aws:ecs:us-east-1:1:task/c1/t1', 'containerName': 'web', 'session': {'sessionId': 'e-1', 'streamUrl': 'wss://x', 'tokenValue': 't'}, 'interactive': True})
    tasks = answer({'tasks': [{'containers': [{'name': 'side', 'runtimeId': 'r0'}, {'name': 'web', 'runtimeId': 'r1'}]}]})
    for v in ('1.2.553.0', '1.2.497.0', '1.2.3', '2', 'odd', '1.2.497.0.1', ' 1.3 '):
        yield c('ssm start-session --target i-1', [begun], env=path, files=plugin(v))
    port = '--document-name AWS-StartPortForwardingSession --parameters portNumber=80,localPortNumber=8080'
    for x in ('', port, '--profile other', '--reason "a é"', '--region eu-west-1', '--output text --query SessionId', '--generate-cli-skeleton', '--generate-cli-skeleton output', '--bad'):
        yield c('ssm start-session --target i-1 ' + x, [begun], env=path, files=plugin() + [('.aws/config', CONFIG), ('.aws/credentials', CREDS)])
    yield c('ssm start-session --target i-1', [begun], env=path, files=plugin(code=3)); yield c('ssm start-session --target i-1', [no], env=path, files=plugin()); yield c('ssm start-session', [no], env=path, files=plugin())
    yield c('ssm start-session --target i-1', [begun, answer({'SessionId': 's-1'})]); yield c('ssm start-session --target i-1', [begun, no])
    e = 'ecs execute-command --cluster c1 --task t1 --interactive --command /bin/sh'
    for x in ('', '--container web', '--profile other', '--generate-cli-skeleton output'): yield c(f'{e} {x}', [ran, tasks], env=path, files=plugin() + [('.aws/config', CONFIG), ('.aws/credentials', CREDS)])
    yield c(e, [ran, tasks], env={**path, 'AWS_PROFILE': 'plain'}, files=plugin() + [('.aws/config', CONFIG), ('.aws/credentials', CREDS)])
    yield c(e, [ran, answer({'tasks': []})], env=path, files=plugin()); yield c(e, [ran, answer({'tasks': [{'containers': []}]})], env=path, files=plugin()); yield c(e, [no], env=path, files=plugin()); yield c(e, [ran, tasks], env=path, files=plugin(code=2)); yield c(e, [ran, tasks])


def tails(c):
    ev = lambda i, at, text, stream='s/é': {'eventId': str(i), 'timestamp': at, 'ingestionTime': at + 5, 'message': text, 'logStreamName': stream}
    one = answer({'events': [ev(1, 1577836800123, 'plain line\n'), ev(2, 1577836801000, '{"a": [1, 2.50], "é": "x"}'), ev(3, 1577836802001, '  spaces  \n\n')], 'nextToken': 'n1'})
    two = answer({'events': [ev(4, 1577836803999, '12'), ev(5, -1500, 'old'), ev(6, 0, '')]}); no = answer({'__type': 'ResourceNotFoundException', 'message': 'no group'}, 400)
    day = '2020-01-01T00:00:00Z'
    for f in ('', '--format short', '--format json', '--format detailed', '--format nope', '--color on', '--color on --format short', '--color on --format json', '--color off', '--filter-pattern ERROR', '--log-stream-names a b', '--log-stream-name-prefix p', '--output json --query x'):
        yield c(f'logs tail /g --since {day} {f}', [one, two])
    for s in ('1577836800', '1577836800.5', '2020-01-01', '2020-01-01T01:02:03.456+02:00', 'x', '', '5x'): yield c(f"logs tail /g --since '{s}'", [two])
    yield c(f'logs tail /g --since {day}', [no]); yield c('logs tail'); yield c(f'logs tail /g --since {day}', [one]); yield c(f'logs tail /g --since {day}', [answer({'events': []})]); yield c(f'logs tail /g --since {day}', [two], region=None)
    yield c(f'logs tail /g --since {day} --follow', [one, two, one, no]); yield c(f'logs tail /g --since {day} --follow --format short', [answer({'events': []}), two, no])


def kubes(c):
    arn = 'arn:aws:eks:eu-west-1:123456789012:cluster/prod'
    def cluster(**more): return answer({'cluster': {'name': 'prod', 'arn': arn, 'endpoint': 'https://X.eks.amazonaws.com', 'certificateAuthority': {'data': 'LS0tCg=='}, 'status': 'ACTIVE', **more}})
    ok = [cluster()]
    old = b"""apiVersion: v1
clusters:
- cluster:
    certificate-authority-data: AAAA
    server: https://old
  name: %s
- name: other   # a comment
  cluster: {server: "https://o\\u00e9", insecure-skip-tls-verify: true}
contexts:
- context: {cluster: other, user: other, namespace: 'it''s'}
  name: other
current-context: other
kind: Config
preferences: {}
users:
- name: other
  user:
    token: "012"
    exec:
      args: [a, "b c", 1, null, ~]
      env:
      - name: X
        value: "yes"
      - {name: Y, value: 'no'}
extra: 0
list-of-lists:
  - - a
    - b
  -
    k: v
""" % arn.encode()
    at = lambda b: [('.kube/config', b)]
    for x in ('', '--dry-run', '--verbose', '--alias me', '--user-alias u', '--alias me --user-alias u --verbose', '--role-arn arn:aws:iam::1:role/r', '--kubeconfig some/deep/conf', "--kubeconfig '~/k'", '--profile other', '--region eu-west-1'):
        for files in ([], at(old), at(b'')): yield c('eks update-kubeconfig --name prod ' + x, ok, files=files + [('.aws/config', CONFIG), ('.aws/credentials', CREDS)])
    for b in (old.replace(arn.encode(), b'x'), b'apiVersion: v1\n', b'clusters:\nusers: []\n', b'clusters: x\n', b'- a\n', b'text', b'clusters: [a]\n', b'users: {}\n', b'preferences: []\n', b'# nothing\n', b'---\nkind: Config\n', b'kind: 1\n', b"'clusters': [{name: a}]\n\"users\": []\n",
              json.dumps({'apiVersion': 'v1', 'clusters': [{'name': arn, 'cluster': {}}], 'users': []}).encode(), b'clusters:\n  - name: a\n    cluster:\n      server: "x:y"\n      proxy-url: http://p:1\n'):
        yield c('eks update-kubeconfig --name prod', ok, files=at(b)); yield c('eks update-kubeconfig --name prod --dry-run', ok, files=at(b))
    for k in ('one', 'one:two', ':', 'none:two', '~/one::two'): yield c('eks update-kubeconfig --name prod', ok, env={'KUBECONFIG': k}, files=[('work/one', b'kind: Config\n'), ('work/two', old)])
    for s in ('CREATING', 'UPDATING', 'FAILED'): yield c('eks update-kubeconfig --name prod', [cluster(status=s)])
    yield c('eks update-kubeconfig --name prod', [cluster(outpostConfig={'outpostArns': ['a'], 'controlPlaneInstanceType': 'm'}, id='the-id')]); yield c('eks update-kubeconfig'); yield c('eks update-kubeconfig --name prod', [answer({'message': 'none'}, 404, {**JSON, 'x-amzn-ErrorType': 'ResourceNotFoundException'})])


def tokens(c):
    """Pages whose tokens have blobs in them."""
    key = {'id': {'B': 'AP8Q'}, 'n': {'L': [{'B': 'AAE='}, {'S': 'x'}]}}
    page = lambda k, **m: answer({'Items': [{'id': {'S': k}}, {'id': {'S': k + k}}], 'Count': 2, 'ScannedCount': 2, **m})
    pages = [page('a', LastEvaluatedKey=key), page('b', LastEvaluatedKey={'id': {'B': 'AAAA'}}), page('c')]
    for x in ('', '--max-items 1', '--max-items 2', '--max-items 3', '--max-items 4', '--max-items 5', '--page-size 1', '--cli-binary-format raw-in-base64-out', '--max-items 3 --cli-binary-format raw-in-base64-out', '--no-paginate', '--output text', '--output yaml-stream'):
        yield c('dynamodb scan --table-name t ' + x, pages)
    for t in ({'ExclusiveStartKey': {'id': {'B': 'AP8Q'}}, 'boto_encoded_keys': [['ExclusiveStartKey', 'id', 'B']]}, {'ExclusiveStartKey': {'id': {'B': 'AP8Q'}}, 'boto_truncate_amount': 1, 'boto_encoded_keys': [['ExclusiveStartKey', 'id', 'B']]}, {'ExclusiveStartKey': {'id': {'B': 'AP8Q'}}}):
        t = base64.b64encode(json.dumps(t).encode()).decode()
        for x in ('', '--max-items 1', '--max-items 3'): yield c(f'dynamodb scan --table-name t --starting-token {t} {x}', pages)


if __name__ == '__main__': main(cases)
