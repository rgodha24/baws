"""What came after 2.27.2 and shows in ordinary commands: checks of values, choices of signing, tries, formats of errors.

    gen/py test/newer.py [--show N] [REGEX]
"""
import by_hand
from by_hand import *

def no(code, message='no', status=400, **more): return status, JSON, json.dumps({'__type': code, 'message': message, **more}).encode()
def xml(body, status=200, **more): return status, {'Content-Type': 'text/xml', **more}, body.encode()

def cases():
    c = case
    keyless = {'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}
    # Labels of the host.
    for name in ('good-1.x', 'bad_name', 'a/b', '', 'é', 'a b'):
        yield c('kinesis-video-media get-media --stream-name s --start-selector StartSelectorType=NOW out')
        yield c(f"s3control get-public-access-block --account-id '{name}'"); yield c(f"iotfleetwise list-tags-for-resource --resource-arn '{name}'")
        yield c(f"s3control list-jobs --account-id '{name}'"); yield c(f"servicediscovery discover-instances --namespace-name '{name}' --service-name s"); yield c(f"location get-map-glyphs --map-name '{name}' --font-stack a --font-unicode-range 0-255.pbf out")
    # Parts of a second, in each place a time can be.
    for t in ('2024-01-01T12:00:00.123456Z', '1704110400.5', '2024-01-01T12:00:00Z', '1704110400', '2024-01-01T12:00:00.003691+01:00', '1970-01-01T00:00:00.1Z', '1969-12-31T23:59:59.5Z'):
        yield c(f'cloudwatch put-metric-data --namespace n --metric-data MetricName=m,Value=1,Timestamp={t}'); yield c(f'cloudwatch put-metric-data --namespace n --metric-name m --value 1 --timestamp {t}')
        yield c(f'kinesis get-shard-iterator --stream-name s --shard-id x --shard-iterator-type AT_TIMESTAMP --timestamp {t}'); yield c(f'logs create-export-task --log-group-name g --from 1 --to 2 --destination d')
        yield c(f'ec2 describe-spot-price-history --start-time {t}'); yield c(f'iam get-context-keys-for-custom-policy --policy-input-list {t}'); yield c(f's3api get-object --bucket b --key k --if-modified-since {t} out')
        yield c(f'lambda list-durable-executions-by-function --function-name f --started-after {t}'); yield c(f'backup list-backup-jobs --by-created-after {t}'); yield c(f'iot list-audit-tasks --start-time {t} --end-time {t}'); yield c(f'events put-events --entries Time={t},Source=s')
        yield c(f'context list-sessions --start-time {t}'); yield c(f'arc-region-switch list-plan-executions --plan-arn a --start-time {t}')
    # Nothing in lists and maps.
    for body in ('{"tags": {"a": null, "b": "c"}, "resourceArn": "x"}', '{"tags": null, "resourceArn": "x"}', '{"resourceArn": null}'): yield c('eks tag-resource --cli-input-json', words=[body])
    for body in ('{"TableName": "t", "Key": {"a": null}}', '{"TableName": "t", "Key": {"a": {"L": [null, {"S": "x"}]}}}', '{"TableName": "t", "AttributesToGet": ["a", null]}'): yield c('dynamodb get-item --cli-input-json', words=[body])
    for v in ({'Item': {'a': None, 'b': {'L': [None, {'S': 'x'}]}}}, {'Item': None}, {'Item': {'a': {'M': {'k': None}}}}):
        for o in ('json', 'yaml', 'text', 'table'): yield c(f'dynamodb get-item --table-name t --key {{}} --output {o}', [(200, JSON, json.dumps(v).encode())])
    yield c('sqs list-queues', [(200, JSON, b'{"QueueUrls": ["a", null, "b"]}')]); yield c('sqs list-queues --output text', [(200, JSON, b'{"QueueUrls": ["a", null, "b"]}')]); yield c("sqs list-queues --query 'QueueUrls[]'", [(200, JSON, b'{"QueueUrls": ["a", null, "b"]}')])
    # Which signature.
    for pref in ('sigv4a', 'sigv4', 'sigv4,sigv4a', ' sigv4a , sigv4 ', 'httpBearerAuth', 'noAuth', 'odd', 'odd,sigv4a', ''):
        for line in ('s3api list-objects-v2 --bucket b', 'dynamodb list-tables', 'eventbridge x', 'events put-events --entries Source=s', 'cloudfront-keyvaluestore describe-key-value-store --kvs-arn arn:aws:cloudfront::1:key-value-store/x', 'bedrock list-foundation-models', 'codecatalyst list-spaces', 'sts get-caller-identity',
                     'cognito-identity get-id --identity-pool-id p', 'sso list-accounts --access-token t'):
            if not line.endswith(' x'): yield c(line, env={'AWS_AUTH_SCHEME_PREFERENCE': pref})
        yield c('s3api list-objects-v2 --bucket b', env={'AWS_AUTH_SCHEME_PREFERENCE': pref, 'AWS_SIGV4A_SIGNING_REGION_SET': 'us-west-2,eu-west-1'}); yield c('s3api list-objects-v2 --bucket b', env={'AWS_AUTH_SCHEME_PREFERENCE': pref, 'AWS_SIGV4A_SIGNING_REGION_SET': '*'})
    yield c('s3api list-objects-v2 --bucket b', files=[('.aws/config', b'[default]\nauth_scheme_preference = sigv4a\nsigv4a_signing_region_set = us-*\n')])
    for line in ('bedrock list-foundation-models', 'bedrock-runtime converse --model-id m', 'bedrock-agent list-agents', 'dynamodb list-tables', 'bedrock-agentcore list-events --memory-id m --session-id s --actor-id a'):
        for env in ({}, keyless): yield c(line, env={'AWS_BEARER_TOKEN_BEDROCK': 'tok/en', **env})
        yield c(line, env={'AWS_BEARER_TOKEN_BEDROCK': 'tok/en', 'AWS_AUTH_SCHEME_PREFERENCE': 'sigv4'}); yield c(line, env={'AWS_BEARER_TOKEN_BEDROCK': ''}); yield c(line + ' --no-sign-request', env={'AWS_BEARER_TOKEN_BEDROCK': 'x'})
    # Sessions with directory buckets.
    keys = xml('<CreateSessionResult><Credentials><SessionToken>T</SessionToken><SecretAccessKey>S</SecretAccessKey><AccessKeyId>A</AccessKeyId><Expiration>2099-01-01T00:00:00Z</Expiration></Credentials></CreateSessionResult>')
    for v in ('true', 'false', 'TRUE', 'yes', '1', ''): yield c('s3api list-objects-v2 --bucket b--use1-az4--x-s3', [keys, xml('<ListBucketResult/>')], env={'AWS_S3_DISABLE_EXPRESS_SESSION_AUTH': v})
    yield c('s3api list-objects-v2 --bucket b--use1-az4--x-s3', [keys, xml('<ListBucketResult/>')], files=[('.aws/config', b'[default]\ns3_disable_express_session_auth = true\n')])
    # Where a redirect leads.
    for to in ('eu-west-1', 'eu west', 'evil.com/', '-x', 'a.b', ''):
        moved = xml('<Error><Code>PermanentRedirect</Code><Message>m</Message><Bucket>b</Bucket></Error>', 301, **{'x-amz-bucket-region': to})
        yield c('s3api list-objects-v2 --bucket b', [moved, xml('<ListBucketResult/>')]); yield c('s3api list-objects-v2 --bucket b', [xml(f'<Error><Code>AuthorizationHeaderMalformed</Code><Message>m</Message><Region>{to}</Region></Error>', 400), xml('<ListBucketResult/>')])
        yield c('s3api head-object --bucket b --key k', [(400, {}, b''), (200, {'x-amz-bucket-region': to}, b''), (200, {'ETag': '"e"'}, b'')])
    # Sums that are given or asked for.
    for a in ('MD5', 'SHA512', 'XXHASH64', 'XXHASH3', 'XXHASH128', 'CRC64NVME', 'SHA256', 'CRC32C'):
        yield c(f's3api put-object --bucket b --key k --body blob --checksum-algorithm {a}', files=[('work/blob', b'some bytes' * 9)]); yield c(f's3api put-object --bucket b --key k --body blob --checksum-{a.lower()} abc=', files=[('work/blob', b'x')])
        yield c(f's3api get-object --bucket b --key k --checksum-mode ENABLED out', [(200, {f'x-amz-checksum-{a.lower()}': 'AAAA'}, b'hello')])
        yield c(f's3api create-multipart-upload --bucket b --key k --checksum-algorithm {a}'); yield c(f's3api upload-part --bucket b --key k --upload-id u --part-number 1 --body blob --checksum-algorithm {a}', files=[('work/blob', b'x')])
    # Files only the owner reads.
    for there in ([], [('work/out', b'old')]):
        yield c('s3api get-object --bucket b --key k out', [(200, {}, b'hello')], files=there); yield c('lambda invoke --function-name f out', [(200, {}, b'"hello"')], files=there); yield c('s3api get-object --bucket b --key k none/out', [(200, {}, b'hello')], files=there)
        yield c('iot create-keys-and-certificate --private-key-outfile out --public-key-outfile p --certificate-pem-outfile c', [(200, JSON, b'{"certificatePem": "x", "keyPair": {"PublicKey": "p", "PrivateKey": "q"}}')], files=there)
        yield c('iam create-virtual-mfa-device --virtual-mfa-device-name n --bootstrap-method QRCodePNG --outfile out', [xml('<R><CreateVirtualMFADeviceResult><VirtualMFADevice><SerialNumber>s</SerialNumber><QRCodePNG>cG5n</QRCodePNG></VirtualMFADevice></CreateVirtualMFADeviceResult></R>')], files=there)
        yield c('ec2 get-password-data --instance-id i --priv-launch-key out', files=there)
    # Tries.
    more = {'AWS_MAX_ATTEMPTS': '3'}
    for status, code in ((429, 'Odd'), (429, ''), (400, 'ExpiredToken'), (400, 'ExpiredTokenException'), (400, 'ThrottlingException'), (500, 'X'), (503, 'SlowDown'), (400, 'RequestTimeout'), (408, 'x'), (400, 'PriorRequestNotComplete'), (400, 'IDPCommunicationError'), (501, 'x')):
        for line in ('dynamodb list-tables', 'eks list-clusters', 'iam list-users', 's3api list-buckets', 'sts get-caller-identity'):
            body = (status, {}, b'') if not code else no(code, status=status) if line[:3] in ('dyn', 'eks') else xml(f'<ErrorResponse><Error><Code>{code}</Code><Message>m</Message></Error></ErrorResponse>' if line[:2] != 's3' else f'<Error><Code>{code}</Code><Message>m</Message></Error>', status)
            yield c(line, [body] * 9, env=more)
    for mode in ('standard', 'adaptive', 'legacy', 'odd'): yield c('dynamodb list-tables', [no('X', status=500)] * 9, env={'AWS_RETRY_MODE': mode, 'AWS_MAX_ATTEMPTS': ''}); yield c('eks list-clusters', [no('X', status=500)] * 9, env={'AWS_RETRY_MODE': mode, 'AWS_MAX_ATTEMPTS': ''})
    for wait in ('100', '0', 'x', '30000'): yield c('eks list-clusters', [(500, {**JSON, 'x-amz-retry-after': wait}, b'{}'), (200, JSON, b'{"clusters": []}')])
    # Errors, each way they can be shown.
    fault = no('TransactionCanceledException', 'Cancelled', CancellationReasons=[{'Code': 'None'}, {'Code': 'X', 'Message': 'why'}]); flat = no('ResourceNotFoundException', 'Gone', resourceId='r', resourceType='t')
    for f in ('legacy', 'json', 'yaml', 'text', 'table', 'enhanced', 'odd', 'JSON'):
        yield c(f'dynamodb transact-write-items --transact-items [] --cli-error-format {f}'); yield c(f'dynamodb transact-write-items --transact-items Put={{TableName=t,Item={{}}}} --cli-error-format {f}', [fault])
        for how in ({'env': {'AWS_CLI_ERROR_FORMAT': f}}, {'files': [('.aws/config', f'[default]\ncli_error_format = {f}\n'.encode())]}):
            yield c('bedrock get-model-invocation-job --job-identifier x', [flat], **how); yield c('dynamodb nope', **how); yield c('dynamodb get-item', **how); yield c('dynamodb get-item --table-nam x', **how); yield c('dynamodb list-tables', env={**keyless, **how.get('env', {})}, files=how.get('files', []))
    for o in ('off', 'json', 'odd'): yield c(f'dynamodb list-tables --output {o}', [table(2)]); yield c(f'dynamodb list-tables --output {o}', [flat]); yield c('dynamodb list-tables', [table(1)], env={'AWS_DEFAULT_OUTPUT': o})
    # Words that nearly are one.
    for line in ('dynamodb list-tables --table x', 'dynamodb get-itm', 'dynamdb list-tables', 'ec2 describe-instances --filter Name=a,Values=b --instance-id i', 'ec2 describe-instances --instances i', 's3 cp a b --recursve', 's3 cpp a b', 'configure lst', '--profil x s3 ls', 'ec2 describe-instances --max-item 1 --quer x', 'ec2 describe-instances extra'): yield c(line)
    # Shorthand for lists of one thing.
    for x in ('ws-1', 'ws-1 ws-2', 'WorkspaceId=ws-1', 'WorkspaceId=ws-1 ws-2', 'a=b', 'WorkspaceId = x', ' WorkspaceId=x', '[{"WorkspaceId":"a"}]', 'Unknown=x'):
        for o, a in (('reboot-workspaces', 'reboot-workspace-requests'), ('rebuild-workspaces', 'rebuild-workspace-requests'), ('terminate-workspaces', 'terminate-workspace-requests')): yield c(f'workspaces {o} --{a} {x}')
    for x in ('YWJj YQ==', 'Data=YQ==', 'Data=YQ==,ExplicitHashKey=x', 'a=b'): yield c(f'firehose put-record-batch --delivery-stream-name d --records {x}'); yield c(f'elb remove-tags --load-balancer-names l --tags {x}')
    # Pages that begin in the middle.
    page = lambda n, **more: (200, JSON, json.dumps({'Items': [{'a': {'N': str(i)}} for i in range(n)], 'Count': n, 'ScannedCount': n * 2, **more}).encode())
    from botocore.paginate import TokenEncoder
    for skip in (1, 2, 9): token = TokenEncoder().encode({'ExclusiveStartKey': None, 'boto_truncate_amount': skip}); yield c(f'dynamodb scan --table-name t --starting-token {token}', [page(3)]); yield c(f'dynamodb scan --table-name t --starting-token {token} --max-items 1', [page(3, LastEvaluatedKey={'a': {'N': '1'}}), page(2)])
    yield c('dynamodb query --table-name t --page-size x', [page(1)]); yield c('dynamodb query --table-name t --page-size 0', [page(1)]); yield c('dynamodb query --table-name t --page-size 99999', [page(1)]); yield c('iam list-users --page-size 5000'); yield c('iam list-users --page-size 0'); yield c('ecs list-tasks --page-size -1')
    for n in ('0', '-1', 'x', '1.5', '1'): yield c('dynamodb list-tables', [no('X', status=500)] * 9, env={'AWS_MAX_ATTEMPTS': n}); yield c('dynamodb list-tables', [no('X', status=500)] * 9, files=[('.aws/config', f'[default]\nmax_attempts = {n}\n'.encode())], env={'AWS_MAX_ATTEMPTS': '3'})
    for s in ('1', '223132457', 'x'): yield c('dynamodb list-tables', [(200, {**JSON, 'x-amz-crc32': s}, b'abcd'), (200, {**JSON, 'x-amz-crc32': '2745614147'}, b'{}')]); yield c('dynamodb list-tables', [(200, {**JSON, 'x-amz-crc32': s}, b'{"TableNames": ["a"]}')] * 9)
    # A bundle of certificates that is nothing.
    for v in (' ', '', '/none'): yield c('dynamodb list-tables', env={'AWS_CA_BUNDLE': v}); yield c('dynamodb list-tables', env={'REQUESTS_CA_BUNDLE': v}); yield c('dynamodb list-tables --ca-bundle', words=[v]); yield c('dynamodb list-tables', files=[('.aws/config', f'[default]\nca_bundle = {v}\n'.encode())])
    cluster = lambda **more: [(200, JSON, json.dumps({'cluster': {'name': 'p', 'arn': 'arn:aws:eks:us-east-1:1:cluster/p', 'endpoint': 'https://x', 'certificateAuthority': {'data': 'LS0='}, 'status': 'ACTIVE', **more}}).encode())]
    for x in ('--proxy-url http://p:1', "--proxy-url ''", '--proxy-url http://p:1 --dry-run'): yield c(f'eks update-kubeconfig --name p {x}', cluster()); yield c(f'eks update-kubeconfig --name p {x}', cluster(id='i', outpostConfig={'outpostArns': ['a']})); yield c(f'eks update-kubeconfig --name p {x}', cluster(id='i', outpostConfig={'outpostArns': ['a'], 'etcdInstanceType': 'x'}))
    for w in ('wait image-version-created --image-name i --version-number 1', 'wait image-version-created --image-name i --version 1'): yield c(f'sagemaker {w}', [(200, JSON, b'{"ImageVersionStatus": "CREATED"}')])
    for o in ('get-o-tel-enrichment', 'get-otel-enrichment', 'stop-o-tel-enrichment', 'start-otel-enrichment'): yield c(f'cloudwatch {o}')
    for how in ('url',):
        for line in ('help', '--help', 'help topics', 'help config-vars', 'topics help', 's3 help', 's3 --help', 's3 cp help', 's3 cp --help', 'ec2 help', 'ec2 describe-instances --help', 'ec2 describe-instances help', 'ec2 wait help', 'ec2 wait instance-running --help', 'configure help', 'configure sso --help', 'configure sso-session help', 'dynamodb wizard help', 'ddb help', 'logs tail help', 'help nope', 'ecs deploy help', 's3 help --profile nope', 'events help'):
            yield c(line, files=[('.aws/config', f'[default]\ncli_help_output = {how}\n'.encode())], env={'PAGER': 'cat'}, region=None)
    yield c('dynamodb list-tables', files=[('.aws/config', b'[default]\ncli_help_output = odd\n')]); yield c('eventbridgev2 help'); yield c('--version --help'); yield c('--no-cli-auto-prompt dynamodb list-tables', env={'AWS_CLI_AUTO_PROMPT': 'odd'})
    # Sums that are no base64, and headers that are none.
    for sum in ('v60', 'v', 'v6', 'AAAA', '', '!', 'v60=', 'AAAAAA==x', 'maoG0wFHmNhgAcMkRo1Jfw==', 'maoG0wFHmNhgAcMkRo1Jfx==', 'maoG0wFHmNhgAcMkRo1Jfw', 'a-1'):
        for a in ('XXHASH128', 'SHA256'): yield c('s3api get-object --bucket b --key k --checksum-mode ENABLED out', [(200, {f'x-amz-checksum-{a.lower()}': sum}, b'')])
    for bad in ('x-amz-meta-a b', 'x-amz-meta-a', 'x-amz-meta-é', 'a b', 'x@y', '(x)'):
        for value in ('v', 'line\nbreak', 'a\n b', 'a\n\tb', '\n c: d', 'a\nb: c', 'a ', '  a\t ', '', ' ', 'a\r\n b', '\n  \n x', 'a\n '): yield c('s3api head-object --bucket b --key k', [(200, {'x-amz-meta-first': '1', bad: value, 'x-amz-meta-last': '2', 'ETag': '"e"'}, b'')])
    for name, value in (('Transfer-Encoding', 'chunked '), ('Connection', 'close '), ('Expires', 'Thu, 29 Feb 2024 12:34:56 GMT '), ('Last-Modified', 'Thu, 29 Feb 2024 12:34:56 GMT '), ('x-amz-delete-marker', 'true '), ('x-amz-mp-parts-count', '7 '), ('x-amz-storage-class', 'GLACIER ')):
        yield c('s3api head-object --bucket b --key k', [(200, {name: value}, b'')]); yield c('s3api get-object --bucket b --key k out', [(200, {name: value} if name[:2] not in ('Co', 'co', 'Tr') else {}, b'hello')])
    for x in ('', '--destination-region eu-west-1', '--destination-region us-east-1', '--destination-region ""', '--presigned-url x', '--presigned-url ""'): yield c(f'ec2 copy-snapshot --source-region us-west-2 --source-snapshot-id s {x}', [(200, {'Content-Type': 'text/xml'}, b'<R><snapshotId>s</snapshotId></R>')])
    for x in ('', '--source-region us-west-2', '--source-region us-west-2 --pre-signed-url x', '--source-region us-west-2 --pre-signed-url ""'): yield c(f'rds copy-db-snapshot --source-db-snapshot-identifier s --target-db-snapshot-identifier t {x}', [(200, {'Content-Type': 'text/xml'}, b'<R><CopyDBSnapshotResult/></R>')])
    # `--profile` and `--debug` are looked for before all else.
    for line in ('s3 ls --profile', '--profile', '--profile --debug', '--profile x --profile', 'ec2 --profile --region us-east-1', 's3 ls --prof', 's3 ls --p', 's3 ls --region', '--region', 's3 ls --debug=1', '--debug=1 s3 ls', 's3 ls --deb=', 'help --profile', '--version --profile', '--profile --version', '--profile --help',
                 'configure list --profile', '--profile -1 configure list', '--profile -- configure list', '-- --profile', 's3 ls -- --profile', '--profile= sts x', '--profile=x sts x', '--profile= configure list', '--profile= dynamodb list-tables', '--profile= configure get region', '--profile= configure list-profiles', '--profile=x dynamodb list-tables', '--profile=x configure list', '--cli-auto-prompt --no-cli-auto-prompt --profile', 'nope --profile', 'ec2 nope --profile', '--output json --profile'):
        for env in ({}, {'AWS_CLI_ERROR_FORMAT': 'json'}, {'AWS_CLI_ERROR_FORMAT': 'legacy'}, {'AWS_PROFILE': 'nope'}): yield c(line, env=env)
        yield c(line + ' --cli-error-format yaml'); yield c('--cli-error-format json ' + line)


if __name__ == '__main__': main(cases)
