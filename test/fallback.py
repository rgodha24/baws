"""What baws passes on to the real `aws`: that it does, and with the same words, input, output and exit code.

    gen/py test/fallback.py
"""
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'gen'))
import ref

if not os.environ.get('INSIDE'):  # A network of its own, or none: nothing here can reach anyone.
    os.environ['INSIDE'] = '1'
    if sys.platform == 'darwin': os.execvp('sandbox-exec', ['sandbox-exec', '-p', '(version 1)(allow default)(deny network*)', sys.executable, *sys.argv])
    os.execvp('unshare', ['unshare', '-rn', 'sh', '-c', 'ip link set lo up; exec "$@"', 'sh', sys.executable, *sys.argv])
OURS = os.path.realpath(os.environ.get('OURS') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'baws'))
REAL = os.path.realpath(ref.find())

D = tempfile.mkdtemp(); USUAL = os.path.dirname(shutil.which('sh')) + ':' + os.path.dirname(shutil.which('cat'))
def put(path, text, mode=0o755):
    path = f'{D}/{path}'; os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'w').write(text); os.chmod(path, mode); return path
# Says what it was given, and ends in a way of its own.
put('fake/aws', '#!/bin/sh\necho "FAKE $# [$*] $BAWS_FALLBACK"\ncat\nexit 7\n')
put('plain/aws', 'not a program\n', 0o644)
os.makedirs(D + '/baws'); shutil.copy(OURS, D + '/baws/aws'); os.makedirs(D + '/link'); os.symlink(OURS, D + '/link/aws')
os.makedirs(D + '/dir/aws'); os.makedirs(D + '/real'); os.symlink(REAL, D + '/real/aws')
put('shim/aws', f'#!/bin/sh\nexec {OURS} "$@"\n')
template = put('t.yaml', 'Resources:\n  A:\n    Type: AWS::SNS::Topic\n', 0o644)
anchors = put('anchors.yaml', 'TableName: &x t\nKey: {a: {S: *x}}\n', 0o644)
kube = put('kube', 'kind: |\n  Config\n', 0o644)

def run(program, words, path=(), given=b'', **env):
    env = {'HOME': D, 'PATH': ':'.join([f'{D}/{p}' for p in path] + [USUAL]), 'LANG': 'C.UTF-8', 'AWS_EC2_METADATA_DISABLED': 'true', 'AWS_REGION': 'us-east-1', 'AWS_ACCESS_KEY_ID': 'x',
           'AWS_SECRET_ACCESS_KEY': 'x', 'AWS_MAX_ATTEMPTS': '1', **env}
    p = subprocess.run([program, *words], env={k: v for k, v in env.items() if v is not None}, input=given, capture_output=True, cwd=D, timeout=60)
    return p.returncode, p.stdout, p.stderr

good = total = 0
def check(name, ok, *more):
    global good, total
    total += 1; good += bool(ok)
    if not ok: print('WRONG', name, *more)

def passed(words, given=b'some input', path=('fake',), said='off', **env):
    r = run(OURS, words, path, given, **env)
    check(f'passes on {words} {env}', r == (7, f'FAKE {len(words)} [{" ".join(words)}] {said}\n'.encode() + given, b''), r)

def kept(words, given=b'some input', path=('fake',), **env):
    r = run(OURS, words, path, given, **env); alone = run(OURS, words, (), given, **{**env, 'BAWS_FALLBACK': 'off'})
    check(f'keeps {words} {path} {env}', b'FAKE' not in r[1] and r == alone, r, alone)

# Commands, options and parameters that aren't here, or that only a newer one may have.
get = ['dynamodb', 'get-item', '--table-name', 't', '--key', '{"a":{"S":"b"}}']
for w in (['history', 'show', '--include', 'file:///dev/stdin'], ['logs', 'start-live-tail', '--mode', 'interactive', '--color', 'on', '--log-group-identifiers', 'a b', ''],
          ['iam', 'wizard', 'new-role'], ['ec2', 'new-command', '--x', 'y'], ['newservice', 'list-things'], ['newservice', 'help'], ['ec2', 'new-command', 'help'], ['s3', 'new-thing'],
          ['configure', 'new-thing'], get + ['--new-option', 'v'], ['s3', 'ls', '--new-option'],
          ['ec2', 'describe-vpcs', '--generate-cli-skeleton', 'yaml-input'], ['s3', 'ls', '--no-verify-ssl'], ['s3', 'ls', '--cli-auto-prompt'], ['s3', 'ls', '--output', 'new'],
          ['dynamodb', 'get-item', '--cli-input-yaml', f'file://{anchors}'], ['ec2', 'run-instances', '--placement', 'NewThing=1'], ['logs', 'tail', 'g', '--since', '5m30s'],
          ['ec2', 'describe-instance-status', '--new', 'é\n"$x" *']): passed(w)
passed(['s3', 'ls'], AWS_CLI_AUTO_PROMPT='on'); passed(['s3', 'ls'], HTTPS_PROXY='https://127.0.0.1:9')
# What is here, or is wrong for both.
for w in (['--version'], ['s3', 'cp', 'x', 'y'], ['ec2', 'describe-instances'], ['ec2', 'describe-instances', 'help'], ['cloudformation', 'deploy', 'help'], ['ec2', 'terminate-instances'], [], ['help'],
          ['configure', 'list'], ['s3', 'cp', '-', 's3://b/k']): kept(w)
kept(['configure', 'list'], HTTPS_PROXY='https://127.0.0.1:9'); kept(['s3', 'ls'], HTTPS_PROXY='http://127.0.0.1:9')
# The input is gone once it was read.
kept(['dynamodb', 'get-item', '--cli-input-json', 'file:///dev/stdin'], given=b'{"TableName": "t", "Key": {}, "NewThing": 1}')
kept(['dynamodb', 'get-item', '--cli-input-yaml', 'file:///dev/stdin'], given=b'TableName: &x t\n')
# Which one it is.
no = ['history', 'show', 'x']
for p in ((), ('baws',), ('link',), ('plain',), ('dir',), ('baws', 'link', 'plain', 'dir', 'none')): kept(no, path=p); passed(no, path=(*p, 'fake'))
r = run(OURS, no, ('shim',)); check('a shim that leads back', r[0] == 255 and b'is not supported by baws' in r[2], r)
kept(no, BAWS_FALLBACK='off'); passed(no, path=(), BAWS_FALLBACK=f'{D}/fake/aws'); passed(no, path=('real',), BAWS_FALLBACK=f'{D}/fake/aws')
r = run(OURS, no, (), BAWS_FALLBACK=f"sh '{D}/fake/aws' -- 'a b'"); check('a command with words', r[1].startswith(b'FAKE 5 [-- a b history show x]'), r)
r = run(OURS, no, (), BAWS_FALLBACK='nothing-here x'); check('a command that is none', r[0] == 255 and b"can't run 'nothing-here'" in r[2] and b'is not supported by baws' in r[2], r)
# The real one, by itself and through baws.
for w in (['cloudformation', 'package', '--template-file', template, '--s3-bucket', 'b'], ['cloudformation', 'deploy', '--template-file', template, '--stack-name', 's'], ['ec2', 'describe-vpcs', '--generate-cli-skeleton', 'yaml-input'],
          ['ec2', 'new-command'], ['newservice', 'x'], get + ['--new-option', 'v'], ['ec2', 'run-instances', '--placement', 'NewThing=1'], ['s3', 'ls', '--output', 'new'], ['logs', 'start-live-tail', '--mode', 'interactive', '--color', 'on', '--log-group-identifiers', 'a'],
          ['emr', 'ssh', '--cluster-id', 'j-1', '--key-pair-file', 'k'], ['dynamodb', 'get-item', '--cli-input-yaml', f'file://{anchors}'],
          ['history', 'list'], ['ddb', 'select', 't']):
    a, b = run(REAL, w), run(OURS, w, ('real',)); check(f'the real one: {w}', a == b, a, b)
shutil.rmtree(D)
print(f'{good} of {total} the same')
