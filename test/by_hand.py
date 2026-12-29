"""Commands that the models don't lead to, compared as `diff.py` does.

    gen/py test/by_hand.py [--show N] [REGEX]
"""
import io, json, multiprocessing, random, re, sys, time, zipfile
import diff
from diff import *

ZIP = io.BytesIO()
with zipfile.ZipFile(ZIP, 'w') as z: z.writestr('a.txt', 'hello')
XML = {'Content-Type': 'text/xml'}
JSON = {'Content-Type': 'application/x-amz-json-1.1'}
OK = [(200, JSON, b'{}')]
CONFIG = b'''[default]
region = eu-west-1
output = yaml
[profile other]
region = us-west-2
output = text
cli_timestamp_format = wire
[profile sess]
region = us-east-2
sso_session = s
[sso-session s]
sso_region = us-east-1
sso_start_url = https://x.awsapps.com/start
[profile services]
region = us-east-1
services = local
[services local]
dynamodb =
  endpoint_url = http://127.0.0.1:1
[profile role]
role_arn = arn:aws:iam::123456789012:role/r
source_profile = default
'''
CREDS = b'[default]\naws_access_key_id = AKIAFILE\naws_secret_access_key = filesecret\n[other]\naws_access_key_id = AKIAOTHER\naws_secret_access_key = o\naws_session_token = tok/en+=\n'
FILES = {'work/a.zip': ZIP.getvalue(), 'work/in.json': b'{"TableName": "from-file"}', 'work/blob': b'\x00\xff\x01bin', 'work/text': 'héllo\n'.encode(),
         'work/pipe.json': b'{"objects":[{"id":"a","name":"n","type":"X","ref":{"ref":"b"},"many":["1",{"ref":"c"}]}],"parameters":[{"id":"p","type":"String"}],"values":{"p":["1","2"],"q":"3"}}'}

def table(n, token=None):
    d = {'TableNames': ['t%d' % i for i in range(n)]}
    if token: d['LastEvaluatedTableName'] = token
    return 200, JSON, json.dumps(d).encode()

INSTANCES = lambda state: (200, XML, f'<DescribeInstancesResponse><reservationSet><item><instancesSet><item><instanceId>i-1</instanceId><instanceState><code>16</code><name>{state}</name></instanceState></item></instancesSet></item></reservationSet></DescribeInstancesResponse>'.encode())

def case(line, answers=None, env=None, files=(), config=False, words=(), region='us-east-1'):
    own = shlex.split(line) + list(words)
    if region and not config: own += ['--region', region]
    kept = [(k, FILES[k]) for k in FILES if k.split('/')[1] in line] + list(files)
    if config: kept += [('.aws/config', CONFIG), ('.aws/credentials', CREDS)]
    return own, answers, env or {}, kept

import shlex
def cases():
    c = case
    keyless = {'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}
    # Arguments made by hand.
    for x in ('--protocol tcp --port 22', '--protocol tcp --port 22-25 --cidr 1.2.3.0/24', '--protocol all --port all', '--protocol icmp --port -1', '--protocol 300 --port 1', '--protocol foo', '--protocol tcp --port abc',
              '--protocol tcp --port 1 --source-group sg-1 --group-owner 123', '--source-group mygroup', '--ip-permissions IpProtocol=tcp,FromPort=1,ToPort=2,IpRanges=[{CidrIp=1.2.3.4/32}]', '--ip-permissions IpProtocol=tcp --port 1', '--protocol', '--ip-protocol tcp --from-port 1'):
        for o in ('authorize-security-group-ingress', 'revoke-security-group-egress'): yield c(f'ec2 {o} --group-id sg-9 {x}')
    for x in ('--source-dest-check', '--no-source-dest-check', '--source-dest-check --no-source-dest-check', '--source-dest-check Value=true', '--source-dest-check {"Value":false}', '--ebs-optimized', '--no-ebs-optimized --instance-type Value=m1.small'):
        yield c(f"ec2 modify-instance-attribute --instance-id i-1 " + shlex.join(x.split(' ')))
    for x in ('', '--count 2', '--count 1:3', '--count x', '--count 1:2:3', '--associate-public-ip-address', '--no-associate-public-ip-address --subnet-id s-1 --security-group-ids sg-1 sg-2', '--secondary-private-ip-addresses 1.1.1.1 2.2.2.2',
              '--secondary-private-ip-address-count 3 --private-ip-address 10.0.0.1', '--associate-public-ip-address --network-interfaces DeviceIndex=1', '--secondary-private-ip-address-count x', '--user-data hello', '--user-data file://text', '--user-data fileb://blob',
              '--associate-public-ip-address --ipv6-address-count 2 --enable-primary-ipv6', '--tag-specifications ResourceType=instance,Tags=[{Key=a,Value=b}]', '--tag-specifications ResourceType=instance,Tags=[{Key=a,Value=b}'):
        yield c(f'ec2 run-instances --image-id ami-1 {x}')
    yield c('ec2 bundle-instance --instance-id i-1 --bucket b --prefix p --owner-akid a')
    yield c('ec2 bundle-instance --instance-id i-1 --storage S3={Bucket=b} --bucket b')
    yield c('ec2 create-network-acl-entry --network-acl-id a --protocol udp --rule-number 1 --rule-action allow --egress --cidr-block 0.0.0.0/0')
    for x in ('--zip-file fileb://a.zip', '--zip-file file://text', '--zip-file fileb://blob', '--code S3Bucket=b,S3Key=k', '--code ZipFile=abc', '--code S3Bucket=b --zip-file fileb://a.zip', '--zip-file fileb://none'):
        yield c(f'lambda create-function --function-name f --role r {x}')
        yield c(f'lambda publish-layer-version --layer-name f {x.replace("--code", "--content")}')
    yield c('lambda update-function-code --function-name f --zip-file fileb://a.zip')
    yield c('lambda update-function-code --function-name f --zip-file notazip')
    yield c('lambda invoke --function-name f --payload eyJhIjoxfQ== out.bin', [(200, {'X-Amz-Executed-Version': '$LATEST'}, b'{"ok":1}')])
    yield c('lambda invoke --function-name f --payload {"a":1} out.bin', [(200, {}, b'{"ok":1}')])
    yield c("lambda invoke --function-name f --cli-binary-format raw-in-base64-out --payload '{\"a\":1}' out.bin", [(200, {}, b'{"ok":1}')])
    yield c('lambda invoke --function-name f no/such/dir/out.bin', [(200, {}, b'{"ok":1}')])
    yield c('rekognition detect-labels --image-bytes fileb://blob'); yield c('rekognition detect-labels --image S3Object={Bucket=b,Name=n}'); yield c('rekognition detect-labels --image S3Object={Bucket=b} --image-bytes fileb://blob')
    yield c('rekognition compare-faces --source-image-bytes fileb://blob --target-image-bytes fileb://blob')
    for x in ('--to a@b c@d --subject s --text t', '--to a@b --subject s --text t --html h --cc x --bcc y', '--destination ToAddresses=a --to b', '--message Subject={Data=a},Body={Text={Data=b}} --text x', '--to a@b --subject s'): yield c(f'ses send-email --from me@x {x}')
    yield c('translate translate-document --document-content fileb://text --document ContentType=text/plain --source-language-code en --target-language-code de')
    yield c('translate translate-document --document-content fileb://text --document ContentType=text/plain,Content=abc --source-language-code en --target-language-code de')
    yield c('translate import-terminology --name n --merge-strategy OVERWRITE --data-file fileb://text --terminology-data Format=CSV')
    for x in ('--s3-location bucket=b,key=k,bundleType=zip', '--s3-location bucket=b,key=k', '--s3-location bucket=b,key=k,bundleType=zip,eTag=e,version=v', '--github-location repository=r,commitId=c', '--github-location repository=r', '--revision revisionType=S3', '--s3-location {"bucket":"b"}'):
        yield c(f'deploy create-deployment --application-name a ' + shlex.join(x.split(' ')))
        yield c(f'deploy register-application-revision --application-name a ' + shlex.join(x.split(' ')))
    yield c('configservice put-configuration-recorder --configuration-recorder name=n,roleARN=r'); yield c('configservice put-configuration-recorder --configuration-recorder name=n,roleARN=r --recording-group allSupported=true')
    for x in ('--certificate-pem-outfile a.pem', '--certificate-pem-outfile a.pem --public-key-outfile pub --private-key-outfile priv', '--private-key-outfile no/dir/x'):
        yield c(f'iot create-keys-and-certificate --set-as-active {x}', [(200, JSON, b'{"certificatePem":"PEM","keyPair":{"PublicKey":"PUB","PrivateKey":"PRIV"}}')])
    mfa = [(200, XML, b'<R><CreateVirtualMFADeviceResult><VirtualMFADevice><SerialNumber>s</SerialNumber><Base32StringSeed>c2VlZA==</Base32StringSeed><QRCodePNG>cG5n</QRCodePNG></VirtualMFADevice></CreateVirtualMFADeviceResult></R>')]
    for x in ('--outfile o --bootstrap-method QRCodePNG', '--outfile o --bootstrap-method Base32StringSeed', '--outfile o --bootstrap-method nope', '--outfile o', '--outfile no/dir --bootstrap-method QRCodePNG'): yield c(f'iam create-virtual-mfa-device --virtual-mfa-device-name n {x}', mfa)
    for x in ('--active', '--terminated', '--failed', '--cluster-states RUNNING WAITING', '--active --failed', '--created-after 2020-01-01T00:00:00Z', '--created-before 1577836800'): yield c(f'emr list-clusters {x}')
    yield c('emr add-tags --resource-id j-1 --tags a=b c d=e=f')
    for x in ('--pipeline-definition file://pipe.json', '--pipeline-definition file://pipe.json --parameter-values p=9 p=8 z=1', '--pipeline-definition file://pipe.json --parameter-values-uri file://pipe.json', '--pipeline-definition file://pipe.json --parameter-objects file://pipe.json',
              '--pipeline-definition {}', '--pipeline-definition nojson', '--pipeline-definition file://pipe.json --parameter-values p', '--pipeline-definition file://pipe.json --parameter-values p=1 --parameter-values-uri file://pipe.json'): yield c(f'datapipeline put-pipeline-definition --pipeline-id p {x}')
    for x in ('--metric-name m --value 1.50 --namespace n', '--metric-name m --value 1 --dimensions a=b,c=d --unit Count --timestamp 2020-01-01', '--metric-name m --statistic-values Sum=1,Minimum=0,Maximum=2,SampleCount=3', '--metric-name m --value abc', '--metric-name m --storage-resolution 1 --value 3',
              '--metric-data MetricName=a,Value=1 --metric-name b', '--metric-data MetricName=a,Value=1', '--metric-name m --value 1 --dimensions a'): yield c(f'cloudwatch put-metric-data --namespace n {x}')
    for x in ('--name f --type int --default-value 3 --facet-enabled true', '--name f --type text-array --analysis-scheme s', '--name f --type latlon --search-enabled false', '--name f --type double --default-value 1.5 --sort-enabled TRUE', '--name f --type int --default-value x', '--name f'): yield c(f'cloudsearch define-index-field --domain-name d {x}')
    yield c('cloudsearch define-expression --domain-name d --name n --expression e')
    for x in ('--paths /a /b', '--invalidation-batch Paths={Quantity=1,Items=[/a]},CallerReference=r', '--invalidation-batch Paths={Quantity=1,Items=[/a]},CallerReference=r --paths /a', ''): yield c(f'cloudfront create-invalidation --distribution-id d {x}', [(200, XML, b'<Invalidation><Id>i</Id></Invalidation>')])
    for x in ('--origin-domain-name x.s3.amazonaws.com', '--origin-domain-name example.com --default-root-object index.html', '--default-root-object i', '--default-root-object i --distribution-config {}'): yield c(f'cloudfront create-distribution {x}', [(200, XML, b'<Distribution><Id>i</Id></Distribution>')])
    yield c('cloudfront update-distribution --id X --default-root-object i.html', [(200, {**XML, 'ETag': 'E1'}, b'<DistributionConfig><CallerReference>c</CallerReference><Origins><Quantity>1</Quantity><Items><Origin><Id>o</Id><DomainName>d</DomainName></Origin></Items></Origins><DefaultCacheBehavior><TargetOriginId>o</TargetOriginId><ViewerProtocolPolicy>allow-all</ViewerProtocolPolicy></DefaultCacheBehavior><Comment>c</Comment><Enabled>true</Enabled></DistributionConfig>'), (200, {**XML, 'ETag': 'E2'}, b'<Distribution><Id>i</Id></Distribution>')])
    # Waiters.
    yield c('ec2 wait instance-running --instance-ids i-1', [INSTANCES('running')]); yield c('ec2 wait instance-running --instance-ids i-1', [INSTANCES('terminated')])
    yield c('ec2 wait'); yield c('ec2 wait nope'); yield c('ec2 wait instance-running --bad x')
    yield c('dynamodb wait table-exists --table-name t', [(200, JSON, b'{"Table":{"TableStatus":"ACTIVE"}}')]); yield c('dynamodb wait table-not-exists --table-name t', [(400, JSON, b'{"__type":"x#ResourceNotFoundException","message":"m"}')])
    yield c('dynamodb wait table-exists --table-name t', [(400, JSON, b'{"__type":"x#AccessDeniedException","message":"no"}')])
    yield c('s3api wait bucket-exists --bucket bbb', [(200, {}, b'')]); yield c('s3api wait object-not-exists --bucket bbb --key k', [(404, {}, b'')])
    # Pages.
    pages = [table(3, 't2'), table(2, 't1'), table(1)]
    for o in ('json', 'text', 'table', 'yaml', 'yaml-stream'):
        for x in ('', '--max-items 4', '--max-items 2', '--page-size 2', '--no-paginate', '--limit 5', '--starting-token abc', '--query TableNames[]', '--query TableNames[0]', '--max-items 4 --query NextToken', '--query length(TableNames)'):
            yield c(f"dynamodb list-tables --output {o} {x}", pages)
    yield c('dynamodb list-tables --max-items 4 --starting-token eyJFeGNsdXNpdmVTdGFydFRhYmxlTmFtZSI6ICJ0MiJ9', pages); yield c('dynamodb list-tables --max-items x', pages); yield c('dynamodb list-tables --max-items 0', pages); yield c('dynamodb list-tables --no-paginate --max-items 3', pages)
    # Input and skeletons.
    for x in ('--cli-input-json file://in.json', '--cli-input-json file://in.json --table-name mine', "--cli-input-json '{\"TableName\":\"a\",\"Nope\":1}'", '--cli-input-json {', '--cli-input-json []', '--generate-cli-skeleton', '--generate-cli-skeleton input', '--generate-cli-skeleton output', '--generate-cli-skeleton output --table-name t', '--generate-cli-skeleton nope', '--table-name t --query', '--table-name t --query [', '--table-name t --query foo.bar', '--table-name'):
        yield c(f'dynamodb describe-table {x}')
    for s, o in (('ec2', 'run-instances'), ('s3api', 'put-object'), ('iam', 'create-role'), ('dynamodb', 'put-item'), ('lambda', 'create-function'), ('cloudformation', 'create-stack'), ('ecs', 'register-task-definition')):
        yield c(f'{s} {o} --generate-cli-skeleton'); yield c(f'{s} {o} --generate-cli-skeleton output')
    # Shorthand and parameters.
    for x in ("--item '{\"a\":{\"S\":\"b\"}}'", '--item a={S=b},c={N=1}', '--item a={S=b', '--item a={S="x,y"}', '--item a={BOOL=true}', '--item a={L=[{S=1},{S=2}]}', '--item a={B=aGk=}', '--item a={B=!!}', '--item file://none', '--item x', '--item a={Q=1}', '--item a={N=1},a={N=2}'): yield c(f'dynamodb put-item --table-name t {x}')
    yield c('ec2 describe-instances --filters Name=a,Values=b,c Name=d,Values=e'); yield c('ec2 describe-instances --filters Name=a,Values=b --filters Name=z,Values=y'); yield c('ec2 describe-instances --instance-ids i-1 i-2 --dry-run --no-dry-run')
    yield c('ssm put-parameter --name n --value file://text --type String'); yield c('ssm put-parameter --name n --value https://x --type String'); yield c('ssm put-parameter --name=n --value=-dash --type String'); yield c('ssm put-parameter --name n --value --type --type String')
    yield c('sns publish --topic-arn a --message hi --message-attributes {"a":{"DataType":"String","StringValue":"b"}}')
    yield c('iam create-role --role-name r --assume-role-policy-document file://in.json')
    # Usage.
    for x in ('', 'nope', 'ec2', 'ec2 nope', 'ec2 describe-instance', 'dynamodb describe-table', 'dynamodb describe-table --table-name t --bogus', 'dynamodb describe-table --table-name t extra', 'dynamodb list-tables --output nope', 'dynamodb list-tables --color sometimes', 'sts get-caller-identity --cli-read-timeout x', '--version', 'dynamodb list-tables --endpoint-url foo', 's3api get-object --bucket b --key k', 'dynamodb list-tables --reg eu-west-1', 'dynamodb describe-table --table-n t', 'dynamodb list-tables --version'):
        yield c(x, region=None)
    # Configuration.
    for x in ('', '--profile other', '--profile nope', '--profile role', '--profile services', '--profile sess', '--output json', '--region ap-south-1', '--no-sign-request', '--profile other --output json'):
        yield c(f'dynamodb list-tables {x}', [table(2)], keyless, config=True)
        yield c(f'dynamodb list-tables {x}', [table(2)], {}, config=True)
    yield c('dynamodb describe-table --table-name t', [(200, JSON, b'{"Table":{"CreationDateTime":1577836800.123}}')], keyless, config=True, words=['--profile', 'other'])
    for e in ({'AWS_PROFILE': 'other'}, {'AWS_DEFAULT_PROFILE': 'other'}, {'AWS_REGION': 'us-gov-west-1'}, {'AWS_DEFAULT_REGION': 'sa-east-1'}, {'AWS_DEFAULT_OUTPUT': 'table'}, {'AWS_SESSION_TOKEN': 'abc'}, {'AWS_PROFILE': 'nope'}, {'AWS_CLI_AUTO_PROMPT': 'off'}, {'AWS_USE_FIPS_ENDPOINT': 'true'}, {'AWS_USE_DUALSTACK_ENDPOINT': 'true'}, {'AWS_EC2_METADATA_DISABLED': 'true', 'AWS_ACCESS_KEY_ID': ''}, {'AWS_IGNORE_CONFIGURED_ENDPOINT_URLS': 'true', 'AWS_PROFILE': 'services'}, {'AWS_CONFIG_FILE': '/nonexistent'}, {'AWS_SHARED_CREDENTIALS_FILE': '/nonexistent', 'AWS_SECRET_ACCESS_KEY': ''}, {'AWS_SECRET_ACCESS_KEY': ''}):
        yield c('dynamodb list-tables', [table(1)], {**({} if 'AWS_ACCESS_KEY_ID' in e else keyless), **e}, config=True)
    yield c('sts get-caller-identity', env=keyless); yield c('sts get-caller-identity', env=keyless, region=None); yield c('iam list-users', region=None, answers=[(200, XML, b'<R><ListUsersResult><Users/></ListUsersResult></R>')]); yield c('ec2 describe-instances', region=None)
    for bad in (b'[default]\nregion', b'region = x\n', b'[default]\nregion = x\nregion = y\n', b'[profile "a b"]\nregion=q\n', b'[default]\n\nregion = us-east-1  \n# c\n; d\noutput=json ; not a comment\n'):
        yield c('dynamodb list-tables', [table(1)], files=[('.aws/config', bad)], region=None)
        yield c('dynamodb list-tables --profile "a b"', [table(1)], files=[('.aws/config', bad)], region=None)
    wide = [('.aws/config', '[profile é]\nregion = us-west-1\n[profile "日 本"]\nregion = eu-west-1\noutput = text\n[services ü]\n'.encode()), ('.aws/cli/alias', "[toplevel]\nq = dynamodb list-tables --query 'TableNames[?@==`é`]'\n".encode())]
    for x in ('dynamodb list-tables --profile é', "dynamodb list-tables --profile '日 本'", 'dynamodb list-tables', 'q', 'configure list-profiles', 'configure get region --profile é', 'configure set a b --profile ü'): yield c(x, [table(1)], files=wide, region=None)
    for x in ("--metric-name m --value 1 --dimensions 'a=\"é,ü\",b=ñ'", "--metric-name é --value 1 --dimensions 'é=1'"): yield c(f'cloudwatch put-metric-data --namespace n {x}')
    # YAML as input.
    y = b"TableName: t\nKey:\n  id: {S: 'a''b'}\n  n:\n    N: '1'\nConsistentRead: true\nAttributesToGet:\n- a\n- \"b\\u00e9\"  # why\nReturnConsumedCapacity: TOTAL\n"
    for t in (y, b'TableName: 1\n', b'- a\n', b'', b'a', b'TableName: t\nNope: 1\n', b'{"TableName": "t", "Key": {"a": {"NULL": true}}}', b'TableName: t\nKey: {a: {L: [{S: x}, {N: "1"}], }}\n'): yield c('dynamodb get-item --cli-input-yaml file://in.yaml', [table(1)], files=[('work/in.yaml', t)]); yield c('dynamodb get-item --cli-input-yaml file://in.yaml --table-name mine', [table(1)], files=[('work/in.yaml', t)])
    yield c("dynamodb list-tables --cli-input-yaml 'Limit: 3' --cli-input-json '{}'", [table(1)]); yield c("dynamodb list-tables --cli-input-yaml 'Limit: 3'", [table(1)])
    # Aliases.
    al = [('.aws/cli/alias', b'[toplevel]\nwho = sts get-caller-identity\nlt = dynamodb list-tables --output text\nsh = !echo hi "$@"\nf = !f() { echo "a:$1"; }; f\nbad = !exit 3\nec2 = ec2 describe-instances\nquote = "x\nprof = dynamodb list-tables --profile z\n')]
    for x in ('lt', 'lt --max-items 1', 'sh a "b c"', 'f 1 2', 'bad', 'ec2 describe-vpcs', 'quote', 'prof', 'nosuch'): yield c(x, [table(2)], files=al)
    sub = [('.aws/cli/alias', b'[command dynamodb]\nlt = list-tables --output text\nlist-tables = list-tables --max-items 1\ntwo = lt --region eu-west-1\nsh = !echo hi\nbad = nosuch\nq = "x\ndbg = list-tables --debug\n[command  sts]\nme = get-caller-identity\n[toplevel]\na = b x\nb = dynamodb\nc = a\nlst = lt\nlt = dynamodb lt\n')]
    for x in ('lt', 'list-tables', 'list-tables --max-items 2', 'two', 'sh a b', 'bad', 'q', 'dbg', 'nosuch', 'lt extra', 'lt --output json'): yield c('dynamodb ' + x, [table(3)], files=sub)
    for x in ('sts me', 'a', 'c', 'lst', 'lt --max-items 1', 'nosuch'): yield c(x, [table(3)], files=sub)
    # What servers do.
    err = lambda s, b, h=JSON: [(s, h, b)]
    for a in (err(400, b'{"__type":"com.x#ValidationException","message":"bad \xc3\xa9"}'), err(500, b''), err(503, b'<html>'), err(400, b'not json'), err(400, b'{"__type":"ThrottlingException"}'), err(200, b'not json'), err(200, b''), err(200, b'[]'), err(200, b'{"TableNames":null}'), err(200, b'{"TableNames":["a"],"More":1}'), err(301, b'{}'), err(404, b'{"code":"X","Message":"y"}')):
        yield c('dynamodb list-tables', a)
    for a in (err(403, b'<ErrorResponse><Error><Type>Sender</Type><Code>AccessDenied</Code><Message>no</Message></Error><RequestId>r</RequestId></ErrorResponse>', XML), err(500, b'', XML), err(400, b'junk', XML), err(200, b'junk', XML), err(200, b'<a>', XML), err(400, b'<Response><Errors><Error><Code>C</Code><Message>M</Message></Error></Errors></Response>', XML)):
        yield c('iam get-user', a); yield c('ec2 describe-vpcs', a); yield c('s3api list-objects --bucket bbb', a)
    yield c('s3api head-bucket --bucket bbb', [(403, {}, b'')]); yield c('s3api head-object --bucket bbb --key k', [(404, {}, b'')])
    yield c('s3api head-bucket --bucket bbb', [(301, {'x-amz-bucket-region': 'eu-west-1'}, b''), (200, {}, b'')]); yield c('s3api list-objects-v2 --bucket bbb', [(400, XML, b'<Error><Code>AuthorizationHeaderMalformed</Code><Message>m</Message><Region>eu-west-3</Region></Error>'), (200, XML, b'<ListBucketResult><Name>bbb</Name></ListBucketResult>')])
    yield c('s3api put-object --bucket bbb --key a/b\\ c+d%é --body text --content-type text/plain --metadata a=b,C=d', [(200, {'ETag': '"x"'}, b'')]); yield c('s3api put-object --bucket bbb --key k'); yield c('s3api put-object --bucket bbb --key k --body none')
    for alg in ('CRC32', 'CRC32C', 'SHA1', 'SHA256', 'CRC64NVME'): yield c(f'timeout s3api put-object --bucket bbb --key k --body text --checksum-algorithm {alg}'.replace('timeout ', ''), [(200, {'ETag': '"x"'}, b'')])
    yield c('s3api get-object --bucket bbb --key k out', [(200, {'x-amz-checksum-crc32': 'AAAAAA=='}, b'hello')]); yield c('s3api get-object --bucket bbb --key k out', [(200, {'x-amz-checksum-crc32': 'NhCmhg==', 'x-amz-meta-A': 'b'}, b'hello')])
    yield c('s3api get-object --bucket arn:aws:s3:us-west-2:123456789012:accesspoint/ap --key k out', [(200, {}, b'hi')])
    yield c('s3api list-objects-v2 --bucket bbb', [(200, XML, b'<ListBucketResult><EncodingType>url</EncodingType><Contents><Key>a%20b%2Bc+d</Key><Size>3</Size><LastModified>2020-01-01T00:00:00.000Z</LastModified></Contents><CommonPrefixes><Prefix>x%2F</Prefix></CommonPrefixes></ListBucketResult>')])
    yield c('s3api create-bucket --bucket bbb --create-bucket-configuration LocationConstraint=eu-west-1'); yield c('s3api delete-objects --bucket bbb --delete Objects=[{Key=a},{Key=b}],Quiet=true')
    yield c('logs describe-log-groups --log-group-name-prefix /a'); yield c('sqs send-message --queue-url https://sqs.us-east-1.amazonaws.com/1/q --message-body hi')
    yield c('events put-events --entries Source=a,Detail=b'); yield c('kms encrypt --key-id k --plaintext fileb://blob'); yield c('kms encrypt --key-id k --plaintext aGk='); yield c('secretsmanager get-secret-value --secret-id s', [(200, JSON, b'{"SecretBinary":"aGk=","SecretString":"\\u00e9","CreatedDate":1.6e9}')])
    yield c('cloudformation get-template --stack-name s', [(200, XML, b'<R><GetTemplateResult><TemplateBody>{"b":1,"a":[2]}</TemplateBody></GetTemplateResult></R>')])
    yield c('iam get-role --role-name r', [(200, XML, b'<R><GetRoleResult><Role><AssumeRolePolicyDocument>%7B%22Version%22%3A%221%22%7D</AssumeRolePolicyDocument><CreateDate>2020-01-01T00:00:00Z</CreateDate></Role></GetRoleResult></R>')])
    yield c('route53 list-hosted-zones', [(200, XML, b'<ListHostedZonesResponse><HostedZones/><IsTruncated>false</IsTruncated><MaxItems>100</MaxItems></ListHostedZonesResponse>')]); yield c('route53 get-hosted-zone --id /hostedzone/Z1', [(200, XML, b'<GetHostedZoneResponse/>')])


NOW = re.compile('token|presign')

JOBS = []


def one(i):
    words, answers, env, files = JOBS[i]
    if not hasattr(one, 'stub'): one.stub = Stub()
    stub = one.stub
    if answers is None: answers = OK if words and words[0] not in ('ec2', 'iam', 'cloudwatch', 'cloudsearch', 'ses', 'sns') else [(200, XML, b'<R><RunInstancesResult/></R>')]
    if words and not any(w == '--endpoint-url' for w in words) and '--version' not in words and len(words) > 1: words = words + ['--endpoint-url', stub.url]
    if words and words[0] in ('lt', 'who', 'ec2') and len(words) == 1: words = words + ['--endpoint-url', stub.url]
    wrong = [('harness', '', 'stuck')]
    for turn in range(3):
        try: wrong = compare(stub, words, answers, words[:1] == ['s3api'], env, files)
        except Stuck: pass
        except Exception: wrong = [('harness', '', traceback.format_exc())]; break
        else:
            if not wrong or not NOW.search(' '.join(words)): break  # What says the time may just have missed the second.
    return words, answers, wrong


def main(cases=cases, one=one):
    q = argparse.ArgumentParser(); q.add_argument('--show', type=int, default=200); q.add_argument('only', nargs='?')
    a = q.parse_args()
    began = time.time()
    JOBS.extend(j for j in cases() if not a.only or re.search(a.only, ' '.join(j[0])))
    create_clidriver([]); gc.freeze()
    with multiprocessing.Pool(1 if diff.MAC else 16, own_home) as pool: done = pool.map(one, diff.part(range(len(JOBS))), chunksize=1)
    bad = [x for x in done if x[2]]
    for x in bad[:a.show]: print(told(1500, *x))
    print(f'{len(done)} commands, {len(done) - len(bad)} the same, {len(bad)} different in {time.time() - began:.0f} s')
    sys.exit(bool(bad))


if __name__ == '__main__': main()
