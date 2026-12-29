"""The commands of `emr`, `emr-containers`, `datapipeline` and `dlm` that the reference has by hand.

    gen/py test/emr.py [--show N] [REGEX]
"""
import by_hand
from by_hand import *

NOWS = re.compile(rb'20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(?=")')
SPARE = re.compile(rb'/tmp/tmp\w{8}')
SOURCE = re.compile(rb'\S*(?=awscli/customizations/datapipeline/createdefaultroles.py)')


# The reference runs in a fork that already knows where temporary files go; it is to find out anew.
_main = awscli.clidriver.main
# And what it says to `stderr` goes out line by line, as it does where Python itself opened that.
def _anew(): tempfile.tempdir = None; sys.stderr.reconfigure(line_buffering=True); return _main()
awscli.clidriver.main = _anew


def ok(v): return 200, JSON, json.dumps(v).encode()
def no(code='ValidationException', text='It went <wrong>', status=400): return status, JSON, json.dumps({'__type': code, 'message': text}).encode()
def conf(text, more=b''): return [('.aws/config', b'[default]\nregion = eu-west-1\nemr =\n' + text + more)]


def cluster(state='WAITING', dns='ec2-1.example.com', **more):
    d = {'Id': 'j-1', 'Name': 'é', 'Status': {'State': state, 'Timeline': {'CreationDateTime': 1.5e9}}, **more}
    if dns: d['MasterPublicDnsName'] = dns
    return ok({'Cluster': {k: v for k, v in d.items() if v is not None}})


def cases():
    # Ours really waits half a minute here, so it goes first and is the only one that has to ask twice.
    yield case('emr ssh --cluster-id j-1 --key-pair-file k', [cluster('STARTING'), cluster('STARTING'), cluster('RUNNING')], env={'PATH': 'bin', 'TMPDIR': 'tmp'}, files=programs('ssh'))
    yield from simple(); yield from steps(); yield from creates(); yield from settings(); yield from reaches(); yield from roles(); yield from containers(); yield from pipelines()


def simple():
    c = case
    groups, fleets, acts = ok({'InstanceGroups': [{'Id': 'ig-1', 'RunningInstanceCount': 1}]}), ok({'InstanceFleets': [{'Id': 'if-1'}], 'Marker': 'm'}), ok({'BootstrapActions': [{'Name': 'b', 'ScriptPath': 's3://b', 'Args': ['x']}]})
    for o in ('json', 'text', 'table', 'yaml', 'yaml-stream'): yield c(f'emr describe-cluster --cluster-id j-1 --output {o}', [cluster(), groups, acts])
    yield c('emr describe-cluster --cluster-id j-1', [cluster(InstanceCollectionType='INSTANCE_FLEET'), fleets, acts]); yield c('emr describe-cluster --cluster-id j-1', [cluster(InstanceCollectionType='INSTANCE_GROUP'), ok({}), ok({})])
    yield c('emr describe-cluster --cluster-id j-1 --query Cluster.InstanceGroups', [cluster(), groups, acts])
    for n in range(3): yield c('emr describe-cluster --cluster-id j-1', [cluster(), groups, acts][:n] + [no()])
    yield c('emr describe-cluster --cluster-id j-1', [ok({}), groups, acts]); yield c('emr describe-cluster'); yield c('emr describe-cluster --cluster-id j-1 --bad'); yield c("emr describe-cluster --cluster-id ''", [cluster(), groups, acts])
    keyless = {'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}
    for x in ('describe-cluster --cluster-id j-1', 'terminate-clusters --cluster-ids j-1', 'ssh --cluster-id j-1 --key-pair-file k', 'create-default-roles', 'create-hbase-backup --cluster-id j-1 --dir d', 'create-cluster --release-label emr-5 --instance-type m'):
        yield c('emr ' + x, env=keyless); yield c('emr ' + x, region=None); yield c('emr ' + x, env=keyless, region=None); yield c(f'emr {x} --no-sign-request', [cluster()] if 'ssh' in x else [cluster(), groups, acts], env=keyless); yield c(f'emr {x} --profile nope')
    yield c('emr terminate-clusters --cluster-ids j-1 j-2', [ok({})]); yield c('emr terminate-clusters --cluster-ids j-1', [no()]); yield c('emr terminate-clusters'); yield c('emr terminate-clusters --cluster-ids'); yield c('emr terminate-clusters --cluster-ids j-1 --output text', [ok({})])
    names = ('visible-to-all-users', 'termination-protected', 'auto-terminate', 'unhealthy-node-replacement')
    for n in names:
        for x in (f'--{n}', f'--no-{n}', f'--{n} --no-{n}'): yield c(f'emr modify-cluster-attributes --cluster-id j-1 {x}', [ok({})])
    yield c('emr modify-cluster-attributes --cluster-id j-1 ' + ' '.join('--' + n for n in names), [ok({})]); yield c('emr modify-cluster-attributes --cluster-id j-1 ' + ' '.join('--no-' + n for n in names), [ok({}), ok({}), no()])
    yield c('emr modify-cluster-attributes --cluster-id j-1'); yield c('emr modify-cluster-attributes --auto-terminate')
    g = 'emr add-instance-groups --cluster-id j-1 --instance-groups '
    made = ok({'JobFlowId': 'j-1', 'InstanceGroupIds': ['ig-1', 'ig-2'], 'ClusterArn': 'arn:x'})
    for x in ('InstanceGroupType=TASK,InstanceType=m1.large,InstanceCount=2', 'InstanceGroupType=task,InstanceType=m1.large,InstanceCount=2,BidPrice=0.1,Name=n InstanceGroupType=CORE,InstanceType=m,InstanceCount=1,BidPrice=OnDemandPrice',
              'InstanceGroupType=TASK,InstanceType=m', 'InstanceGroupType=TASK,InstanceType=m,InstanceCount=x', 'InstanceGroupType=TASK,InstanceType=m,InstanceCount=1,Odd=1', 'x', '{', '[]',
              """'[{"InstanceGroupType":"CORE","InstanceType":"m","InstanceCount":3,"CustomAmiId":"ami","EbsConfiguration":{"EbsOptimized":true,"EbsBlockDeviceConfigs":[{"VolumeSpecification":{"VolumeType":"gp2","SizeInGB":10}}]},"Configurations":[{"Classification":"c","Properties":{"a":"b"}}],"AutoScalingPolicy":{"Constraints":{"MinCapacity":1,"MaxCapacity":2},"Rules":[]}}]'"""):
        yield c(g + x, [made])
    one = 'InstanceGroupType=TASK,InstanceType=m,InstanceCount=1'
    yield c(g + one, [no()]); yield c(g + one, [ok({'JobFlowId': 'j-1', 'InstanceGroupIds': []})]); yield c(g + one, [ok({'JobFlowId': 'j-1'})]); yield c(g + one + ' --output text', [made]); yield c(g + one + ' --output table', [made])
    # The commands for clusters of old.
    did = ok({'StepIds': ['s-1']}); old = cluster(); new = cluster(ReleaseLabel='emr-5.0.0')
    for x in ('restore-from-hbase-backup --dir s3://b', 'restore-from-hbase-backup --dir s3://b --backup-version v', 'restore-from-hbase-backup', 'create-hbase-backup --dir s3://b', 'create-hbase-backup --dir s3://b --consistent', 'create-hbase-backup',
              'disable-hbase-backups --full', 'disable-hbase-backups --incremental --full', 'disable-hbase-backups', 'schedule-hbase-backup --type full --dir d --interval 10 --unit Hours', 'schedule-hbase-backup --type Incremental --dir d --interval 10 --unit days --start-time 2014-04-21T05:26:10Z --consistent',
              'schedule-hbase-backup --type x --dir d --interval 10 --unit y', 'schedule-hbase-backup --type full --dir d --interval 10 --unit y', 'schedule-hbase-backup --type full', 'install-applications --applications Name=hive Name=PIG', 'install-applications --applications Name=Hive,Args=[a,--hive-site=s3://x,--hive-site=y]',
              'install-applications --applications Name=Hbase', 'install-applications --applications Name=nope', 'install-applications --applications Args=[a]', 'install-applications'):
        yield c(f'emr {x} --cluster-id j-1', [old, did]); yield c(f'emr {x} --cluster-id j-1', [new, did])
    yield c('emr create-hbase-backup --dir d --cluster-id j-1', [no()]); yield c('emr create-hbase-backup --dir d --cluster-id j-1', [old, no()]); yield c('emr create-hbase-backup --dir d --cluster-id j-1', [ok({}), did])
    yield c('emr install-applications --cluster-id j-1 --applications Name=hive Name=PIG --region cn-north-1', [old, did], region=None)


def steps():
    c = case
    did = ok({'StepIds': ['s-1', 's-2']})
    for x in ('Type=CUSTOM_JAR,Jar=s3://j,Name=n,ActionOnFailure=TERMINATE_CLUSTER,Args=[a,b],MainClass=M,Properties="k=v,l,m=n=o"', 'Jar=j', 'Name=n', 'Jar=j,LogUri=s3://l', 'Jar=j,EncryptionKeyArn=arn', 'Jar=j,LogUri=s3://l,EncryptionKeyArn=arn Jar=k', 'Jar=j,Properties=',
              'Type=STREAMING,Args=[-mapper,m]', 'Type=Streaming', 'Type=STREAMING,Args=', 'Type=STREAMING,Args=[" "]', 'Type=STREAMING,Args=["",a]', 'Type=HIVE,Args=[-f,s3://q]', 'Type=HIVE,Name=n,ActionOnFailure=CONTINUE,Args=[a],LogUri=l', 'Type=HIVE', 'Type=HIVE,Args=[""]',
              'Type=PIG,Args=[-f,s3://q]', 'Type=PIG', 'Type=IMPALA,Args=[-f,s3://q]', 'Type=IMPALA', 'Type=SPARK,Args=[--class,X,a.jar]', 'Type=spark', 'Type=SPARK,Args=[""]', 'Type=ODD', 'Odd=1', 'Jar=j,Jar=k', '[]', '{}', 'file://steps.json', 'file://none.json'):
        for label in (None, 'emr-5.0.0'): yield c('emr add-steps --cluster-id j-1 --steps ' + x, [cluster(ReleaseLabel=label), did], files=[('work/steps.json', b'[{"Type":"HIVE","Args":["\xc3\xa9"],"Name":""}]')])
    for x in ('', '--execution-role-arn arn:r', "--execution-role-arn ''", '--output text'): yield c('emr add-steps --cluster-id j-1 --steps Jar=j ' + x, [cluster(), did])
    yield c('emr add-steps --cluster-id j-1 --steps Jar=j', [no()]); yield c('emr add-steps --cluster-id j-1 --steps Jar=j', [cluster(), no()]); yield c('emr add-steps --cluster-id j-1'); yield c('emr add-steps --steps Type=HIVE,Args=[a] --cluster-id j-1 --region cn-north-1', [cluster(), did], region=None)


def creates():
    made = [ok({'JobFlowId': 'j-1', 'ClusterArn': 'arn:x'})]
    new, old, small = 'emr create-cluster --release-label emr-5.36.0 ', 'emr create-cluster --ami-version 3.11 ', '--instance-type m1.large '
    c = lambda line, answers=made, **k: case(line, answers, **k)
    for x in ('', small, old[19:] + new[19:] + small): yield c('emr create-cluster ' + x)
    for v in ('3.1', '2.4', '2.0', '.1', '10.1', 'latest', '3', '', '3.0.4'):
        yield c(f"emr create-cluster --ami-version '{v}' {small}"); yield c(f"emr create-cluster --ami-version '{v}' {small} --applications Name=HBase")
    yield c("emr create-cluster --release-label '' " + small + '--steps Jar=j')
    for x in ('', small, small + '--instance-count 1', small + '--instance-count 3', small + '--instance-count 0', small + '--instance-count -4', small + '--instance-count x', "--instance-count 2", small + "--instance-count ' 1_0 '",
              '--instance-groups InstanceGroupType=master,InstanceType=m,InstanceCount=1 InstanceGroupType=CORE,InstanceType=m,InstanceCount=2,BidPrice=1', small + '--instance-groups InstanceGroupType=master,InstanceType=m,InstanceCount=1', '--instance-count 1 --instance-groups InstanceGroupType=master,InstanceType=m,InstanceCount=1',
              '--instance-groups InstanceGroupType=master,InstanceType=m,InstanceCount=1 --instance-fleets InstanceFleetType=MASTER', '--instance-fleets InstanceFleetType=MASTER,TargetOnDemandCapacity=1,InstanceTypeConfigs=[{InstanceType=m}] InstanceFleetType=CORE,Name=n,TargetSpotCapacity=2',
              """--instance-fleets '[{"InstanceFleetType":"CORE","Context":"x","LaunchSpecifications":{"OnDemandSpecification":{"AllocationStrategy":"lowest-price"},"SpotSpecification":{"TimeoutDurationMinutes":5,"TimeoutAction":"TERMINATE_CLUSTER"}},"ResizeSpecifications":{"SpotResizeSpecification":{"TimeoutDurationMinutes":9}}}]'""",
              '--instance-fleets Name=x', """--instance-groups '[{"InstanceGroupType":"CORE","InstanceType":"m","InstanceCount":3,"AutoScalingPolicy":{"Constraints":{"MinCapacity":1,"MaxCapacity":2},"Rules":[]}}]'""",
              """--auto-scaling-role r --instance-groups '[{"InstanceGroupType":"CORE","InstanceType":"m","InstanceCount":3,"AutoScalingPolicy":{"Constraints":{"MinCapacity":1,"MaxCapacity":2},"Rules":[]}}]'"""): yield c(new + x)
    pairs = [(n, f'--{n}', f'--no-{n}') for n in ('auto-terminate', 'termination-protected', 'unhealthy-node-replacement', 'visible-to-all-users', 'extended-support', 'session-enabled', 'enable-debugging')]
    for n, a, b in pairs:
        for x in (a, b, f'{a} {b}'): yield c(new + small + x)
    log = '--log-uri s3://l '
    for x in ('--enable-debugging', '--enable-debugging --steps Jar=j', '--no-enable-debugging'): yield c(new + small + log + x); yield c(old + small + log + x)
    apps = ('Name=Hive', 'Name=Hive,Args=[--hive-site=s3://x,b] Name=pig Name=ganglia', 'Name=HBase', 'Name=Impala', 'Name=impala,Args=[a,b=c]', 'Name=MapR,Args=[a,b]', 'Name=HUE Name=Spark', 'Args=[a]', 'Name=odd', '[]')
    for a in apps: yield c(new + small + '--applications ' + a); yield c(old + small + '--applications ' + a)
    for x in ('--service-role r', '--use-default-roles', '--use-default-roles --service-role r', '--use-default-roles --ec2-attributes KeyName=k', '--use-default-roles --ec2-attributes InstanceProfile=p', '--name n', "--name ''", '--additional-info {}', '--os-release-label 2', '--log-encryption-kms-key-id k', log, "--log-uri ''",
              '--auto-scaling-role a', '--scale-down-behavior TERMINATE_AT_TASK_COMPLETION', '--security-configuration s', '--custom-ami-id ami', '--ebs-root-volume-size 10 --ebs-root-volume-iops 3000 --ebs-root-volume-throughput 125', '--ebs-root-volume-size x', '--ebs-root-volume-size 0', '--ebs-root-volume-iops 1.5',
              '--repo-upgrade-on-boot NONE', '--kerberos-attributes Realm=R,KdcAdminPassword=p', '--step-concurrency-level 10', '--step-concurrency-level x', '--step-concurrency-level 0', '--step-execution-role-arn arn:r', '--managed-scaling-policy ComputeLimits={MinimumCapacityUnits=1,MaximumCapacityUnits=5,UnitType=Instances}',
              '--managed-scaling-policy ComputeLimits={UnitType=x}', '--placement-group-configs InstanceRole=MASTER InstanceRole=CORE,PlacementStrategy=SPREAD', '--auto-termination-policy IdleTimeout=100', '--auto-termination-policy IdleTimeout=x', '--tags', '--tags a=b c d=e=f ""', '--tags a', '--output text', '--output table', '--query ClusterId', '--bad 1'): yield c(new + small + x)
    for x in ('KeyName=k,SubnetId=s,InstanceProfile=p', 'SubnetIds=[a,b]', 'SubnetId=a,SubnetIds=[a]', 'AvailabilityZone=a', 'AvailabilityZones=[a,b]', 'AvailabilityZone=a,AvailabilityZones=[a]', 'AvailabilityZone=a,SubnetId=s', 'AvailabilityZones=[a],SubnetIds=[s]', 'AvailabilityZone=', 'KeyName=', 'InstanceProfile=', 'Odd=1',
              'EmrManagedMasterSecurityGroup=a,EmrManagedSlaveSecurityGroup=b,ServiceAccessSecurityGroup=c,AdditionalMasterSecurityGroups=[d],AdditionalSlaveSecurityGroups=[e,f]'): yield c(new + small + '--ec2-attributes ' + x)
    for x in ('[{"Classification":"a","Properties":{"k":"v"}}]', '[]', '{}', 'x', '', '"s"', '3', 'null', '[1]', '[null]', '[{"Classification":"emrfs-site"}]', '[{"Classification":"a","Configurations":[{"Classification":"b"}]}]', '{"a":1}', 'file://conf.json', '[NaN]'):
        for m in ('', '--emrfs Consistent=true'): yield c(new + small + m, words=['--configurations', x], files=[('work/conf.json', b'[{"Classification":"f"}]')])
    yield c(old + small + '--configurations x')
    ba = 'Path=s3://b,Name=n,Args=[a,b]'
    for x in (ba, 'Path=p', 'Name=n', 'Path=p,Args=', ' '.join(['Path=p'] * 16), ' '.join(['Path=p'] * 17), '[]'): yield c(new + small + '--bootstrap-actions ' + x); yield c(old + small + '--applications Name=ganglia --bootstrap-actions ' + x)
    for x in ('Consistent=true', 'Consistent=false,RetryCount=3,RetryPeriod=5', 'RetryCount=3', 'RetryPeriod=1,RetryCount=3', 'SSE=true', 'SSE=false', 'SSE=true,Encryption=ServerSide', 'Encryption=ServerSide', 'Encryption=x', 'Encryption=ClientSide', 'Encryption=ClientSide,ProviderType=x', 'Encryption=ClientSide,ProviderType=KMS',
              'Encryption=ClientSide,ProviderType=kms,KMSKeyId=k', 'Encryption=ClientSide,ProviderType=Custom', 'Encryption=ClientSide,ProviderType=Custom,CustomProviderClass=c', 'Encryption=ClientSide,ProviderType=Custom,CustomProviderClass=c,CustomProviderLocation=l', 'Encryption=ClientSide,ProviderType=Custom,CustomProviderClass=c,CustomProviderLocation=l,KMSKeyId=k',
              'KMSKeyId=k', 'CustomProviderClass=c,CustomProviderLocation=l', 'ProviderType=KMS', 'Consistent=true,Args=[a=b,c,fs.s3.consistent=z,d=e=f]', 'Args=[a=]', 'Consistent=x', 'RetryCount=x', 'Consistent=true,SSE=true,Args=[k=é]'):
        yield c(new + small + '--emrfs ' + x); yield c(old + small + '--emrfs ' + x)
    for x in ('Type=HIVE,Args=[a]', 'Type=hive,Args=[a] --applications Name=hive', 'Type=PIG,Args=[a] Jar=j', 'Type=IMPALA,Args=[a]', 'Type=IMPALA,Args=[a] --applications Name=Impala', 'Type=SPARK,Args=[a]', 'Jar=j', 'Type=x'): yield c(new + small + '--steps ' + x); yield c(old + small + '--steps ' + x)
    for x in ('Dir=d', 'Dir=d,BackupVersion=v', 'BackupVersion=v', 'Dir=d --applications Name=HBase', 'Dir=d,BackupVersion=v --applications Name=hbase Name=hive'): yield c(new + small + '--restore-from-hbase-backup ' + x); yield c(old + small + '--restore-from-hbase-backup ' + x)
    kinds = ('system-logs', 'application-logs', 'persistent-ui-logs')
    for p in ({'system-logs': 'disabled', 'application-logs': 'disabled'}, {'system-logs': 'emr-managed'}, {'odd': 'x'}, {'system-logs': 'x'}, {'persistent-ui-logs': 'on-customer-s3only'}, {'system-logs': 'disabled'}, dict.fromkeys(kinds, 'disabled'), dict.fromkeys(kinds, 'emr-managed'), {}):
        for l in ('', log, "--log-uri ' '"): yield c(new + small + l, words=['--monitoring-configuration', json.dumps({'S3LoggingConfiguration': {'LogTypeUploadPolicy': p}})])
    for x in ('CloudWatchLogConfiguration={Enabled=true,LogGroupName=g,LogTypes={A=[b,c]}}', 'CloudWatchLogConfiguration={LogGroupName=g}', 'S3LoggingConfiguration={}'): yield c(new + small + '--monitoring-configuration ' + x)
    yield c(new + small, [no()]); yield c(new + small, [ok({})]); yield c(new + small, [ok({'JobFlowId': 'j'})]); yield c(new + small + '--region cn-north-1 --enable-debugging --log-uri l', region=None)
    yield c(old + small + '--region cn-north-1 --enable-debugging --log-uri l --applications Name=hive,Args=[--hive-site=x] Name=hbase Name=impala Name=ganglia --emrfs SSE=true --steps Type=PIG,Args=[a] Type=HIVE,Args=[b] --applications Name=pig Name=hive', region=None)


def settings():
    """The section `emr` of a profile."""
    made = [ok({'JobFlowId': 'j-1', 'ClusterArn': 'arn:x'})]
    roles = b'  service_role = SR\n  instance_profile = IP\n'
    everything = roles + b'  log_uri = s3://conf\n  key_name = KN\n  enable_debugging = True\n  key_pair_file = ~/key.pem\n'
    new = 'emr create-cluster --release-label emr-5.36.0 --instance-type m '
    for t in (roles, everything, b'  key_name = KN\n', b'  enable_debugging = true\n', b'  enable_debugging = FALSE\n', b'  enable_debugging = maybe\n', b'  enable_debugging =\n', b'  service_role =\n', b'  name = x\n  release_label = y\n'):
        for x in ('', '--use-default-roles', '--service-role mine', '--ec2-attributes KeyName=mine', '--ec2-attributes InstanceProfile=mine,SubnetId=s', '--no-enable-debugging', '--log-uri mine'): yield case(new + x, made, files=conf(t), region=None)
    yield case(new + '--profile p', made, files=[('.aws/config', b'[profile p]\nregion = us-east-2\nemr =\n  enable_debugging = maybe\n')], region=None); yield case(new, made, files=[('.aws/config', b'[profile p]\nregion = us-east-2\nemr =\n  enable_debugging = maybe\n')], env={'AWS_PROFILE': 'p'}, region=None)
    for t in (b'emr = service_role\n', b'emr = text\n', b'emr =\n', b'emr = xcluster_idx\n'):
        for x in (new, 'emr describe-cluster', 'emr list-steps'): yield case(x, made, files=[('.aws/config', b'[default]\nregion = eu-west-1\n' + t)], region=None)
    # What the config has isn't needed on the command line, whatever the command.
    for x in ('ssh --cluster-id j-1', 'ssh', 'ssh --key-pair-file k', 'describe-cluster', 'list-steps', 'list-instances --cluster-id j-1', 'wait cluster-running', 'add-steps', 'describe-step --step-id s', 'terminate-clusters', 'add-tags'):
        for t in (everything, b'  cluster_id = j-9\n', b'  cluster_ids = j-9\n  resource_id = r\n  steps = s\n'): yield case('emr ' + x, [cluster()] if 'ssh' in x else [cluster(), ok({})], files=conf(t), region=None)


def programs(*names, code=0, new_ssh=True, ends=''):
    """Programs that say what they were given: arguments, environment, input, signals and the spare file."""
    def make(name):
        def write(path):
            asked = f'if [ "$1" = -G ]; then echo "asked $*" >> $HOME/asked; echo out; echo err >&2; exit {0 if new_ssh else 255}; fi\n'
            open(path, 'w').write(f'#!/bin/sh\n{asked}printf "{name} <%s>\\n" "$@"\necho "in: $(cat)"\necho "to stderr" >&2\ngrep -E "^Sig(Blk|Ign|Cgt)" /proc/self/status\nfor f in $TMPDIR/tmp*; do stat -c "%A %s" $f; done\nenv | grep -v "^_=\\|^PWD\\|^SHLVL\\|^OLDPWD\\|^AWS_DATA_PATH\\|^__CF_USER" | sort\n{ends}\nexit {code}\n'); os.chmod(path, 0o755)
        return write
    return [(f'work/bin/{n}', make(n)) for n in names] + [('work/bin/' + n, lambda path, n=n: os.symlink(shutil.which(n), path)) for n in ('cat', 'grep', 'stat', 'env', 'sort', 'sh', 'sleep') if shutil.which(n)] + [('stdin', b'typed\n'), ('work/tmp/.keep', b'')]


def reaches():
    env = {'PATH': 'bin', 'TMPDIR': 'tmp'}
    up = [cluster()]
    def c(line, answers=up, names=('ssh', 'scp'), files=(), **k):
        more = {**env, **k.pop('env', {})}
        return case(line, answers, env=more, files=programs(*names, **k) + list(files))
    lines = {'ssh': ('', '--command ls', "--command 'ls -l | wc'", "--command ''"), 'socks': ('',), 'put': ('--src a/b.txt', '--src a/b.txt --dest /tmp/x', '--src b', "--src a/ --dest ''", ''), 'get': ('--src a/b.txt', '--src a/b.txt --dest /tmp/x', '--src a/', '')}
    options = ('', '--ssh-options ConnectTimeout=30 Port=2', '--ssh-options stricthostkeychecking=no A=b', '--ssh-options')
    exe = [('ssh', 'scp'), ('ssh', 'scp', 'putty', 'pscp', 'putty.exe', 'pscp.exe'), ('putty', 'pscp', 'putty.exe', 'pscp.exe'), ('putty.exe', 'pscp.exe'), ('ssh.exe', 'scp.exe'), ('putty', 'pscp'), (), ('scp',)]
    for kind, all_ in lines.items():
        base = f'emr {kind} --cluster-id j-1 --key-pair-file '
        for x in all_:
            for o in options: yield c(f'{base}k.pem {x} {o}')
        first = all_[0]
        for names in exe:
            for key in ('k.pem', 'k.ppk'):
                for o in options[:2]: yield c(f'{base}{key} {all_[1] if kind == "ssh" else first} {o}', names=names); yield c(f'{base}{key} {first} {o}', names=names)
        yield c(f'{base}k {first}', new_ssh=False); yield c(f'{base}k {first} --ssh-options A=b', new_ssh=False)
        for n in (1, 3, 255): yield c(f'{base}k {first}', code=n)
        # Somebody presses ctrl-c: a program that goes on is stopped after a moment.
        for e in ('kill -INT $PPID; sleep 5; echo late', 'kill -INT $PPID; exit 3'): yield c(f'{base}k {first}', ends=e)
        for e in ('', 'kill -INT $PPID; sleep 5; echo late'): yield c(f'{base}k {first}', ends=e, env={'TTY': 'yes'})
        yield c(f'{base}k {first}', ends='kill -TERM $$'); yield c(f'{base}k {first}', ends='kill -KILL $$')
        for s in ('STARTING', 'BOOTSTRAPPING'): yield c(f'{base}k {first}', [cluster(s), cluster('RUNNING')])
        for s in ('TERMINATED', 'TERMINATING', 'TERMINATED_WITH_ERRORS'): yield c(f'{base}k {first}', [cluster(s)])
        yield c(f'{base}k {first}', [cluster('ODD'), cluster()])
        yield c(f'{base}k {first}', [cluster('STARTING'), cluster('TERMINATING')]); yield c(f'{base}k {first}', [cluster('STARTING'), no()]); yield c(f'{base}k {first}', [no()]); yield c(f'{base}k {first}', [cluster(), cluster(), no()])
        yield c(f'{base}k {first}', [cluster(dns=None)]); yield c(f'{base}k {first}', [ok({})]); yield c(f'{base}k {first}', [ok({'Cluster': {}})]); yield c(f'{base}k {first}', [ok({'Cluster': {'Status': {}}})])
        yield c(f'emr {kind} --cluster-id j-1 {first}'); yield c(f'emr {kind} --key-pair-file k {first}'); yield c(f'{base}k {first} --odd')
        yield case(f'emr {kind} --cluster-id j-1 {first}', up, env=env, files=programs('ssh', 'scp') + conf(b'  key_pair_file = conf.pem\n'), region=None)
    yield c('emr ssh --cluster-id j-1 --key-pair-file k', env={'PATH': '"bin":'}); yield c('emr ssh --cluster-id j-1 --key-pair-file k', env={'PATH': '/none::bin'}); yield c('emr ssh --cluster-id j-1 --key-pair-file k', env={'TMPDIR': 'none'})


def iam(*there, policy=True, fail=None):
    """IAM that knows some roles and profiles, and keeps those it is told to make."""
    class Answers:
        def __init__(self): self.known, self.n = set(there), 0
        def __call__(self, method, path, headers, body):
            self.n += 1
            q = dict(urllib.parse.parse_qsl(body.decode(), keep_blank_values=True)); op = q.get('Action')
            say = lambda inner: (200, XML, f'<{op}Response><{op}Result>{inner}</{op}Result><ResponseMetadata><RequestId>r</RequestId></ResponseMetadata></{op}Response>'.encode())
            bad = lambda code, status=404: (status, XML, f'<ErrorResponse><Error><Type>Sender</Type><Code>{code}</Code><Message>no {op}</Message></Error><RequestId>r</RequestId></ErrorResponse>'.encode())
            if fail == op or fail == self.n: return bad('AccessDenied', 403)
            name = q.get('InstanceProfileName') if 'InstanceProfile' in op else q.get('RoleName')
            role = f'<Role><Path>/</Path><RoleName>{name}</RoleName><CreateDate>2020-01-01T00:00:00Z</CreateDate><AssumeRolePolicyDocument>%7B%22Version%22%3A%22x%22%7D</AssumeRolePolicyDocument></Role>'
            if op in ('GetRole', 'GetInstanceProfile'): return say(role) if (op, name) in self.known or op in self.known else bad('NoSuchEntity')
            if op == 'GetPolicy': return say('<Policy><PolicyName>p</PolicyName><DefaultVersionId>v7</DefaultVersionId></Policy>') if policy else bad('NoSuchEntity')
            if op == 'GetPolicyVersion': return say('<PolicyVersion><Document>%7B%22Version%22%3A%222012-10-17%22%2C%22Statement%22%3A%5B%7B%22a%22%3A%22%C3%A9%22%7D%5D%7D</Document><VersionId>v7</VersionId></PolicyVersion>')
            return say(role)
    return Answers


def roles():
    # EMR's own endpoint is only read for its name.
    line = 'emr create-default-roles --iam-endpoint STUB --endpoint-url '
    mine = [('.aws/config', CONFIG)]
    hosts = ('http://elasticmapreduce.us-west-2.amazonaws.com', 'https://us-west-2.elasticmapreduce.amazonaws.com/x/y', 'http://elasticmapreduce.cn-north-1.amazonaws.com.cn', 'https://elasticmapreduce.x', 'http://127.0.0.1:1', 'http://elasticmapreduce-fips.us-east-1.amazonaws.com', 'https://elasticmapreduce', 'nothing', 'http://a.b.elasticmapreduce.c/')
    for h in hosts: yield case(line + h, iam())
    usual = line + hosts[0]
    for o in ('json', 'text', 'table', 'yaml'): yield case(f'{usual} --output {o}', iam())
    for files in ([], mine, [('.aws/config', b'')], conf(b'  service_role = a\n'), conf(b'  instance_profile = a\n'), conf(b'  key_name = a\n', b'[profile z]\nregion = q\n'), [('.aws/config', b'[default]\nemr = service_role\n')], [('.aws/config', b'[default]\nemr = x\n')], [('.aws/config', b'[default]\nregion = us-east-1')]):
        yield case(usual, iam(), files=files)
        yield case(usual, iam('GetRole', 'GetInstanceProfile'), files=files)
    for p in ('other', 'with space', 'default', 'nope'):
        yield case(usual, iam(), files=[('.aws/config', b'[default]\nregion = a\n[profile other]\nregion = b\n[profile "with space"]\nregion = c\n')], words=['--profile', p]); yield case(usual, iam(), files=[('.aws/config', b'[profile other]\nregion = b\n')], env={'AWS_PROFILE': p})
    yield case(usual, iam(), env={'AWS_CONFIG_FILE': '~/deep/conf'})
    for n in range(1, 21): yield case(usual, iam(fail=n))
    for t in (('GetRole', 'EMR_DefaultRole'), ('GetRole', 'EMR_EC2_DefaultRole'), ('GetInstanceProfile', 'EMR_EC2_DefaultRole'), 'GetRole'): yield case(usual, iam(t))
    for r in ('cn-north-1', 'us-gov-west-1', 'eu-west-1'): yield case(f'{usual} --region {r}', iam(), region=None); yield case(f'emr create-default-roles --iam-endpoint STUB --region {r}', iam(), region=None); yield case(f'dlm create-default-role --iam-endpoint STUB --region {r}', iam(), region=None)
    for e in ({'AWS_USE_FIPS_ENDPOINT': 'true'}, {'AWS_USE_DUALSTACK_ENDPOINT': 'true'}): yield case('emr create-default-roles --iam-endpoint STUB', iam(), env=e)
    yield case(usual, iam(), region=None); yield case('emr create-default-roles --iam-endpoint nothing --endpoint-url ' + hosts[0], iam())
    for x in ('', '--resource-type image', '--resource-type snapshot', '--resource-type x', '--output text', '--output table'): yield case('dlm create-default-role --iam-endpoint STUB ' + x, iam())
    d = 'dlm create-default-role --iam-endpoint STUB'
    yield case(d, iam('GetRole')); yield case(d, iam(policy=False)); yield case(d, iam(), region=None); yield case(d, iam('GetRole'), region=None)
    for n in range(1, 7): yield case(d, iam(fail=n))
    p = 'datapipeline create-default-roles'
    for o in ('json', 'text', 'table', 'yaml'): yield case(f'{p} --output {o}', iam())
    for t in ((), ('GetRole',), ('GetRole', 'GetInstanceProfile'), (('GetRole', 'DataPipelineDefaultRole'),), ('GetInstanceProfile',)): yield case(p, iam(*t))
    for n in range(1, 15): yield case(p, iam(fail=n))
    yield case(p, iam(), region=None); yield case(p + ' --x'); yield case('dlm create-default-role x')


def containers():
    arn = 'arn:aws:eks:us-east-1:123456789012:cluster/c'
    there = ok({'cluster': {'name': 'c', 'arn': arn, 'identity': {'oidc': {'issuer': 'https://oidc.eks.us-east-1.amazonaws.com/id/ABC'}}}})
    eks = lambda *a: {'env': {'AWS_ENDPOINT_URL': 'STUB'}}
    base = '--cluster-name c --namespace ns --role-name myRole '
    def bound(n, **more): return ok({'association': {'clusterName': 'c', 'namespace': 'ns', 'associationId': f'a-{n}', 'createdAt': 1.6e9, 'tags': {}, **more}})
    def err(code, status=400): return status, {**JSON, 'x-amzn-ErrorType': code}, json.dumps({'message': f'é {code}'}).encode()
    kinds = ('', *('--type ' + k for k in ('start_job_run', 'interactive_endpoint', 'spark_operator', 'flink_operator', 'livy', 'odd')))
    for k in kinds:
        for x in ('', '--operator-namespace op', '--service-account-name sa', "--service-account-name '' --operator-namespace ''"):
            yield case(f'emr-containers create-role-associations {base}{k} {x}', [there, bound(1), bound(2), bound(3)], **eks()); yield case(f'emr-containers delete-role-associations {base}{k} {x}', [there, ok({'associations': [{'associationId': 'a-1'}, {'associationId': 'a-2'}]}), bound(1)] * 3, **eks())
    make, drop = 'emr-containers create-role-associations ' + base, 'emr-containers delete-role-associations ' + base
    for a in ([there, err('ResourceInUseException', 409)], [there, bound(1), err('ResourceInUseException', 409), bound(3)], [there, err('AccessDeniedException', 403)], [there, bound(1), bound(2), err('InvalidParameterException'), bound(1), bound(2)], [there, bound(1), bound(2), err('InvalidParameterException'), bound(1), err('ServerX', 418)],
              [err('ResourceNotFoundException', 404)], [ok({'cluster': {}})], [ok({'cluster': {'arn': 'a:b'}})], [ok({})]): yield case(make, a, **eks()); yield case(drop, a, **eks())
    yield case(drop, [there, ok({'associations': []})], **eks()); yield case(drop, [there, ok({'associations': [{'associationId': 'a-1'}]}), err('NotFound', 404)], **eks()); yield case(drop, [there, ok({}), ok({'associations': [{'associationId': 'a-1'}]}), bound(1)], **eks())
    for l in (make, drop):
        yield case(l + '--region cn-north-1', [there, bound(1)], region=None, **eks()); yield case(l, [there, bound(1)], region=None, **eks()); yield case(l + '--output text --query x', [there, bound(1)], **eks())
    for r in ('R', 'a' * 64, 'x é日', '0', "''"): yield case(f'emr-containers create-role-associations --cluster-name c --namespace n --role-name {shlex.quote(r) if r != chr(39) * 2 else r}', [there, bound(1)], **eks())
    for l in ('create-role-associations', 'delete-role-associations', 'update-role-trust-policy'): yield case('emr-containers ' + l); yield case(f'emr-containers {l} {base} x')
    own = {'Effect': 'Allow', 'Principal': {'Federated': 'arn:aws:iam::123456789012:oidc-provider/oidc.eks.us-east-1.amazonaws.com/id/ABC'}, 'Action': 'sts:AssumeRoleWithWebIdentity', 'Condition': {'StringLike': {'oidc.eks.us-east-1.amazonaws.com/id/ABC:sub': 'system:serviceaccount:ns:emr-containers-sa-*-*-123456789012-2k5vmlmwc9b9'}}}
    import importlib; own['Condition']['StringLike'] = {k: v[:v.rindex('-') + 1] + importlib.import_module('awscli.customizations.emrcontainers.base36').Base36().encode('myRole') for k, v in own['Condition']['StringLike'].items()}
    def role(doc): return 200, XML, ('<GetRoleResponse><GetRoleResult><Role><RoleName>r</RoleName>' + ('' if doc is None else f'<AssumeRolePolicyDocument>{urllib.parse.quote(json.dumps(doc))}</AssumeRolePolicyDocument>') + '</Role></GetRoleResult></GetRoleResponse>').encode()
    done = 200, XML, b'<UpdateAssumeRolePolicyResponse/>'; bad = 403, XML, b'<ErrorResponse><Error><Code>AccessDenied</Code><Message>no</Message></Error></ErrorResponse>'
    other = {'Effect': 'Allow', 'Principal': {'Service': 'é'}, 'Action': 'x'}
    trust = 'emr-containers update-role-trust-policy ' + base
    for doc in ({'Version': '2012-10-17', 'Statement': [other]}, {'Statement': [other, own]}, {'Statement': [{**own, 'Action': 'x'}]}, {'Statement': [{**own, 'Condition': {'StringLike': {'a': 'b'}}}]}, {'Statement': [{**own, 'Principal': '*'}]}, {'Version': 'x'}, {'Statement': []}, {'Statement': other}, {'Statement': 'x'}, {}, None):
        for x in ('', '--dry-run', '--iam-endpoint STUB'): yield case(trust + x, [there, role(doc), done], **eks())
    yield case(trust, [there, bad], **eks()); yield case(trust, [there, role({}), bad], **eks()); yield case(trust + '--region cn-north-1', [there, role({}), done], region=None, **eks()); yield case(trust + '--region us-gov-west-1 --dry-run', [there, role({}), done], region=None, **eks())
    for a in ([ok({'cluster': {'arn': arn}})], [ok({'cluster': {'arn': arn, 'identity': {'oidc': {'issuer': 'http://x'}}}})], [ok({'cluster': {}})], [err('ResourceNotFoundException', 404)]): yield case(trust, a, **eks())
    yield case('emr-containers update-role-trust-policy --cluster-name c --role-name r', [there, role({}), done], words=['--namespace', 'a"b'], **eks()); yield case('emr-containers update-role-trust-policy --cluster-name c --role-name r --dry-run', [there, role({}), done], words=['--namespace', 'a\\u00e9*'], **eks())


def pipelines():
    def run(i, start='2020-01-01T00:00:00', **more):
        f = {'@componentParent': f'Act{i}', '@status': 'FINISHED', '@actualStartTime': '2020-01-02T00:00:00', '@actualEndTime': '2020-01-03T00:00:00', **more}
        if start: f['@scheduledStartTime'] = start
        return {'id': f'@Act{i}_x', 'name': f'n{i}', 'fields': [{'key': k, **({'refValue': v} if k == '@componentParent' else {'stringValue': v})} for k, v in f.items() if v is not None]}
    def runs(*all_): return [ok({'ids': [r['id'] for r in all_], 'hasMoreResults': False}), ok({'pipelineObjects': list(all_)})]
    l = 'datapipeline list-runs --pipeline-id df-1 '
    some = runs(run(2), run(1), run(3, '2019-01-01T00:00:00'), run(4, **{'@status': 'x' * 40, '@componentParent': 'é' * 60}), run(5, **{'@actualStartTime': None, '@actualEndTime': None}))
    for x in ('', '--status finished', '--status " finished , waiting_for_runner"', '--status odd', '--status ""', '--status FINISHED', '--start-interval 2015-01-01,2015-02-01', '--start-interval "a , b,c"', '--start-interval x', '--schedule-interval a,b', '--schedule-interval a,b --start-interval c,d --status failed',
              '--output json', '--output text', '--output table', '--output yaml', '--query [0].name', "--query '[?name==`n1`]'", '--query [*].name', '--query nope', '--query [0]', '--query length(@)', '--query [[*].name]', "--query '[?name==`x`]'", '--query [*].nope', '--query [[0].name,`1`]', '--query [`1`]', '--query [`null`]', '--output json --query [0].name', '--output off'): yield case(l + x, some)
    yield case(l, some, config=True); yield case(l, some, env={'AWS_DEFAULT_OUTPUT': 'text'}); yield case(l, some, region=None); yield case('datapipeline list-runs'); yield case(l + '--bad'); yield case(l, [no()]); yield case(l, [some[0], no()])
    yield case(l, runs()); yield case(l, runs(run(1, None), run(2, None))); yield case(l, runs(run(1), run(2, None))); yield case(l, runs(run(1, None), run(2))); yield case(l, runs(run(1, **{'@componentParent': None}))); yield case(l, runs(run(2), run(1, **{'@status': None}), run(0)))
    yield case(l, [ok({'ids': ['a', 'b'], 'hasMoreResults': True, 'marker': 'm'}), ok({'ids': ['c'], 'hasMoreResults': False}), some[1]]); yield case(l, [ok({'ids': [f'i{n}' for n in range(230)], 'hasMoreResults': False}), some[1], runs(run(9))[1], runs(run(7))[1]]); yield case(l, [ok({'hasMoreResults': False})])
    # The two that translate definitions.
    objs = {'pipelineObjects': [{'id': 'a', 'name': 'n', 'fields': [{'key': 'type', 'stringValue': 'X'}, {'key': 'ref', 'refValue': 'b'}, {'key': 'many', 'stringValue': '1'}, {'key': 'many', 'refValue': 'c'}, {'key': 'many', 'stringValue': '3'}, {'key': 'id', 'stringValue': 'again'}]}],
            'parameterObjects': [{'id': 'p', 'attributes': [{'key': 'type', 'stringValue': 'String'}, {'key': 'type', 'stringValue': 'é'}]}], 'parameterValues': [{'id': 'p', 'stringValue': '1'}, {'id': 'p', 'stringValue': '2'}, {'id': 'q', 'stringValue': '3'}]}
    for v in (objs, {'pipelineObjects': []}, {}, {'parameterValues': []}):
        for x in ('', '--output text', '--query objects', '--pipeline-version latest'): yield case('datapipeline get-pipeline-definition --pipeline-id df-1 ' + x, [ok(v)])
    put = 'datapipeline put-pipeline-definition --pipeline-id df-1 '
    done = [ok({'errored': False, 'validationErrors': [], 'validationWarnings': []})]
    texts = [json.dumps({'objects': [{'id': 'a', 'z': '1', 'b': {'ref': 'x'}, 'c': ['1', {'ref': 'y'}], 'name': 'n'}, {'id': 'only'}], 'parameters': [{'id': 'p', 'type': 'String', 'l': ['a', 'b']}], 'values': {'p': '1', 'q': ['2', '3']}}), '{"objects":[]}', '{}', '[]', 'x', '', '{"objects":[{"name":"n"}]}', '{"objects":[],"parameters":[{"x":1}]}', '{"objects":[{"id":"a","n":5}]}', '{"objects":[{"id":"a","n":{"ref":"a","b":1}}]}']
    for t in texts:
        yield case(put, done, words=['--pipeline-definition', t])
        for x in (['--parameter-values', 'p=9', 'p=8', 'r=a=b'], ['--parameter-values', 'bad'], ['--parameter-values-uri', '{"values":{"u":"1"}}'], ['--parameter-values-uri', '{}'], ['--parameter-values-uri', '{"values":{"u":"1"}}', '--parameter-values', 'a=b'], ['--parameter-objects', '{"parameters":[{"id":"o","t":"x"}]}'], ['--parameter-objects', '{}']):
            if t in texts[:3]: yield case(put, done, words=['--pipeline-definition', t] + x)
            if t == texts[0]: yield case('datapipeline activate-pipeline --pipeline-id df-1', [ok({})], words=x)


def tidy(out): return SOURCE.sub(b'', SPARE.sub(b'SPARE', re.sub(rb'(?<=tmp/)tmp\w{8}', b'SPARE', NOWS.sub(b'NOW', out) if b'BETWEEN' in out else out)))


def one(i):
    words, answers, env, files = by_hand.JOBS[i]
    if not hasattr(one, 'stub'): one.stub = Stub()
    stub = one.stub
    words, env = [w.replace('STUB', stub.url) for w in words], {k: v.replace('STUB', stub.url) for k, v in env.items()}
    if '--endpoint-url' not in words and 'AWS_ENDPOINT_URL' not in env and '--iam-endpoint' not in words: words += ['--endpoint-url', stub.url]
    if env.pop('TTY', ''): return words, answers, on_terminal(stub, words, answers, env, files)
    wrong = [('harness', '', 'stuck')]
    for turn in range(3):
        try: wrong = [w for w in settled(compare(stub, words, answers or OK, env=env, files=files, tidy=tidy))]
        except Stuck: pass
        except Exception: wrong = [('harness', '', traceback.format_exc())]; break
        else: break
    return words, answers.__name__ if isinstance(answers, type) else answers, wrong


def on_terminal(stub, words, answers, env, files):
    """Both programs with a terminal for all they read and write: their output and how they end."""
    import pty
    done = []
    for program in ([os.environ['AWS_REF']], [OURS]):
        home = tempfile.mkdtemp(dir=HOME); cwd = home + '/work'; stub.answers = answers; stub.take()
        for name, text in files:
            path = os.path.join(home, name); os.makedirs(os.path.dirname(path), exist_ok=True)
            text(path) if callable(text) else open(path, 'wb').write(text)
        pid, fd = pty.fork()
        if pid == 0:
            for n in (signal.SIGPIPE, signal.SIGXFSZ): signal.signal(n, signal.SIG_DFL)  # Python's own habit would be handed on.
            os.chdir(cwd); os.execve(program[0], program + words, {**ENV, 'HOME': home, **env, 'AWS_DATA_PATH': DATA})
        os.write(fd, b'typed\n\x04'); out = b''
        with contextlib.suppress(OSError):
            while more := os.read(fd, 65536): out += more
        code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]); os.close(fd)
        left = sorted(re.sub(r'tmp\w{8}$', 'SPARE', n) + oct(os.stat(f'{cwd}/tmp/{n}').st_mode) for n in os.listdir(cwd + '/tmp'))
        done.append((code, tidy(out.replace(home.encode(), b'HOME')), comparable(stub.take()), left))
    return [(what, a, b) for what, a, b in zip(('exit code', 'stdout', 'requests', 'files'), *done) if a != b]


def settled(wrong):
    """Leaves out what differs by the time of asking or by the random name of the spare file alone."""
    for what, a, b in wrong:
        if what == 'body': a, b = NOWS.sub(b'NOW', a), NOWS.sub(b'NOW', b)
        if what == 'headers': a, b = ([(k, v) for k, v in x if k.lower() != 'x-amz-content-sha256'] for x in (a, b))
        if what == 'files':
            a, b = ({re.sub(r'(?<=tmp/)tmp\w{8}$', 'SPARE', k): v for k, v in x.items()} for x in (a, b))
        if a != b: yield what, a, b


if __name__ == '__main__': main(cases, one)
