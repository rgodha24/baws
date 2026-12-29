"""Read-only commands against the real AWS: both programs at the same moment, with the same credentials.

    python3 test/real.py COMMANDS --home DIR --out DIR [--ours BINARY] [--reference BINARY] [--jobs N] [--times N] [--check] [REGEX]

COMMANDS has one command per line, `[NAME=value ...] aws ...`, quoted as for a shell. What isn't certain to only read is refused,
and so is what returns secrets. DIR/.aws has the credentials: give it a copy without refresh tokens. What differs is written to
--out, which gets private data; what may hold secrets is kept there as a hash only. `--check` runs nothing.
"""
import argparse, concurrent.futures, hashlib, json, os, re, shlex, shutil, statistics, subprocess, sys, tempfile, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/../gen')
import ref

ENV = {'AWS_PROFILE', 'AWS_REGION', 'AWS_DEFAULT_REGION', 'AWS_DEFAULT_OUTPUT', 'AWS_PAGER', 'AWS_MAX_ATTEMPTS'}
READS = re.compile(r'(describe|list|get|head|batch-get|search|lookup|filter)-[a-z0-9-]+$')
SECRET = re.compile(r'secret-value|password(?!-policy)|token|credential|api-key|access-details|data-key|private-key|random|parameters-for-import|get-sdk|get-export|get-media|snapshot-block')
HIDDEN = re.compile(r'(lambda (get-function|list-functions|list-versions)|ecs describe-task-def|ssm (get-param|get-command|list-command)|codebuild batch-get|cloudformation (describe-stacks|get-template)|configure |ec2 (describe-launch-template-v|describe-instance-attr|get-console)|amplify |apprunner |batch describe-job|glue get-(job|conn))')
FLAGS = {'--no-paginate', '--no-sign-request', '--no-cli-pager', '--no-cli-auto-prompt'}
VALUES = {'--profile', '--region', '--output', '--query', '--color', '--cli-read-timeout', '--cli-connect-timeout', '--cli-binary-format'}
NEVER = {'--endpoint-url', '--no-verify-ssl', '--debug', '--ca-bundle', '--cli-auto-prompt', '--with-decryption', '--follow', '--include-values', '--access-token', '--id-token', '--cli-input-json', '--cli-input-yaml', '--sse-c-key', '--sse-customer-key'}
MASKS = [(r'(authorization failure message: )[\w-]+', r'\1*'), (r'(?i)(request ?id: ?)[\w-]+', r'\1*'), (r'(X-Amz-(?:Date|Signature)=)\w+', r'\1*')]
SMALL = 5_000_000


def own_words(words):
    """The words without the options every command has."""
    own, i = [], 0
    while i < len(words):
        name = words[i].split('=')[0]
        if name in VALUES: i += '=' not in words[i]
        elif name not in FLAGS: own.append(words[i])
        i += 1
    return own


def refusal(words, env):
    """Why a command may not run, or None."""
    if set(env) - ENV: return 'environment'
    for w in words:
        name = w.split('=')[0]
        if name.startswith('--') and name not in ('--id', '--include') and any(n.startswith(name) for n in NEVER): return 'option ' + name  # The start of a name is enough for argparse.
        if re.match(r'(.*=)?(fileb?|https?)://', w): return 'reads a file or URL'
    own = own_words(words)
    if len(own) < 2 or own[0].startswith('-') or own[1].startswith('-'): return None if own == ['--version'] else 'no operation'
    service, op, rest = own[0], own[1], own[2:]
    plain = []  # The words before the first option: arguments without a name
    for w in rest:
        if w.startswith('--'): break
        plain.append(w)
    if service == 's3':
        if op in ('ls', 'presign'): return None
        if op != 'cp': return 'may change something'
        if len(plain) != 2 or not plain[0].startswith('s3://') or not (plain[1] == '-' or re.fullmatch(r'[\w.]+', plain[1])): return 'not a download to here'
        return None if set(w for w in rest if w.startswith('--')) <= {'--no-progress', '--quiet', '--only-show-errors'} else 'option of cp'
    if service == 'configure':
        if op == 'get': return None if len(plain) == 1 and not re.search('key|token|secret', plain[0]) else 'returns secrets'
        return None if op in ('list', 'list-profiles') else 'may change something'
    if service == 'logs' and op == 'tail': return None if len(plain) == 1 else 'form'
    if op == 'wait': return None if plain and all(re.fullmatch(r'[a-z0-9-]+', w) for w in plain) and len(plain) == 1 else 'form'
    if service == 'dynamodb' and op in ('query', 'scan'):
        sizes = [rest[k + 1] for k, w in enumerate(rest[:-1]) if w in ('--max-items', '--limit')]
        return None if any(s.isdigit() and int(s) <= 100 for s in sizes) else 'unbounded'
    if (service, op) == ('s3api', 'get-object'): return None if len([w for w in rest if re.fullmatch(r'out\.\w+', w)]) == 1 else 'not a download to here'
    if (service, op) == ('sts', 'get-caller-identity'): return None
    if not READS.match(op): return 'may change something'
    if SECRET.search(op) and not op.startswith(('list-', 'describe-')): return 'returns secrets'
    if service in ('sso', 'cognito-identity', 'codeartifact') and op.startswith('get-'): return 'returns secrets'
    return 'extra words' if plain else None


def parse(line):
    words, env = shlex.split(line), {}
    while words and re.match(r'[A-Z_]+=', words[0]): k, _, v = words.pop(0).partition('='); env[k] = v
    if words[:1] != ['aws']: raise ValueError('not an aws command: ' + line)
    return words[1:], env


class Runner:
    def __init__(self, o): self.o = o

    def run(self, binary, words, env):
        """Exit code, output, errors, files left behind, seconds."""
        with tempfile.TemporaryDirectory(dir=self.o.out) as cwd:
            t = time.monotonic()
            try: p = subprocess.run([binary, *words], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=self.o.timeout,
                                    env={'PATH': os.environ['PATH'], 'BAWS_FALLBACK': 'off', 'HOME': self.o.home, 'LANG': 'C.UTF-8', 'AWS_EC2_METADATA_DISABLED': 'true', **env})
            except subprocess.TimeoutExpired: return 'timeout', b'', b'', {}, self.o.timeout
            t = time.monotonic() - t
            return p.returncode, mask(p.stdout), mask(p.stderr), {f: open(os.path.join(cwd, f), 'rb').read() for f in sorted(os.listdir(cwd))}, t

    def small(self, words, env):
        """Whether the object a command downloads is."""
        if words[:2] == ['s3', 'cp']: bucket, _, key = words[2][5:].partition('/')
        else: bucket, key = (words[words.index(n) + 1] for n in ('--bucket', '--key'))
        same = [w for i, w in enumerate(words) if i and words[i - 1] in ('--profile', '--region') or w in ('--profile', '--region', '--no-sign-request')]
        p = self.run(self.o.reference, ['s3api', 'head-object', '--bucket', bucket, '--key', key, '--query', 'ContentLength', '--output', 'text', *same], env)
        return p[0] != 0 or int(p[1]) < SMALL

    def both(self, words, env):
        with concurrent.futures.ThreadPoolExecutor(2) as pool: return [f.result() for f in [pool.submit(self.run, b, words, env) for b in (self.o.reference, self.o.ours)]]

    def compare(self, line):
        words, env = parse(line)
        if ('get-object' in words[:2] or words[:2] == ['s3', 'cp']) and not self.small(words, env): return 'too large', None
        r, c = first = self.both(words, env)
        verdict = 'same'
        if r[0] == 'timeout': return 'timeout', None
        if r[:4] != c[:4]:
            for _ in range(2):  # Live data moves: only what the reference says twice counts.
                r, c, r2 = (self.run(b, words, env) for b in (self.o.reference, self.o.ours, self.o.reference))
                verdict = judge(r, c, r2)
                if verdict != 'undecided': break
            if verdict == 'same' and first[1][0] != first[0][0]: verdict, (r, c) = 'different at first', first  # It comes and goes.
        if verdict != 'different' and words[:2] == ['s3', 'presign'] and r[0] == 0:
            plain = [subprocess.run([b, *words], capture_output=True, text=True, env={'PATH': os.environ['PATH'], 'BAWS_FALLBACK': 'off', 'HOME': self.o.home, **env}).stdout.strip() for b in (self.o.reference, self.o.ours)]
            codes = [status(u) for u in plain]
            if codes[0] != codes[1]: return 'different', (r, c, f'GET gives {codes}')
        return verdict, (r, c, '')


def mask(b):
    for a, z in MASKS: b = re.sub(a.encode(), z.encode(), b)
    return b


def judge(r, c, r2):
    if c[:4] in (r[:4], r2[:4]): return 'same'
    if r[:4] == r2[:4]: return 'different'
    if c[0] not in (r[0], r2[0]): return 'different' if r[0] == r2[0] else 'undecided'
    return 'same but for what moves' if all(moves(r[k], c[k], r2[k]) for k in (1, 2)) and set(r[3]) == set(c[3]) else 'undecided'


def moves(r, c, r2):
    """Whether the clone agrees wherever the reference agrees with itself, or has the same lines in another order."""
    if c in (r, r2): return True
    lines = lambda b: sorted(x.strip().rstrip(b',') for x in b.splitlines())
    if lines(r) == lines(r2) == lines(c): return True
    a, b, d = (re.split(rb'([^\s",]+)', x) for x in (r, r2, c))
    return len(a) == len(b) == len(d) and all(x != y or x == z for x, y, z in zip(a, b, d))


def status(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as x: return x.status
    except urllib.error.HTTPError as e: return e.code


def main():
    a = argparse.ArgumentParser(); a.add_argument('commands'); a.add_argument('only', nargs='?', default=''); a.add_argument('--home'); a.add_argument('--out')
    a.add_argument('--ours', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '../out/baws')); a.add_argument('--reference', default=ref.find())
    a.add_argument('--jobs', type=int, default=3); a.add_argument('--times', type=int, default=0); a.add_argument('--timeout', type=int, default=60); a.add_argument('--check', action='store_true')
    o = a.parse_args()
    lines = [l.rstrip('\n') for l in open(o.commands) if l.strip() and not l.startswith('#') and re.search(o.only, l)]
    allowed = []
    for l in lines:
        why = refusal(*parse(l))
        if why: print('refused:', why, '|', l)
        else: allowed.append(l)
    print(f'{len(lines)} commands, {len(allowed)} allowed')
    if o.check: return
    if not (o.home and o.out): sys.exit('--home and --out are needed')
    o.home, o.out, o.ours = (os.path.abspath(p) for p in (o.home, o.out, o.ours)); os.makedirs(o.out, mode=0o700, exist_ok=True)
    run = Runner(o)
    if o.times:
        for l in allowed:
            t = [[], []]
            for _ in range(o.times):
                for side, b in zip(t, (o.reference, o.ours)): side.append(run.run(b, *parse(l))[4])
            print(f'{statistics.median(t[0]) * 1000:7.0f} ms {statistics.median(t[1]) * 1000:7.0f} ms  {l}')
        return
    counts = {}
    with open(os.path.join(o.out, 'results.jsonl'), 'a') as log, concurrent.futures.ThreadPoolExecutor(o.jobs) as pool:
        for l, (verdict, sides) in zip(allowed, pool.map(run.compare, allowed)):
            counts[verdict] = counts.get(verdict, 0) + 1
            row = {'command': l, 'verdict': verdict}
            if sides:
                row['exit'] = [s[0] for s in sides[:2]]; row['seconds'] = [round(s[4], 3) for s in sides[:2]]; row['note'] = sides[2]
                show = hash_of if HIDDEN.match(' '.join(own_words(parse(l)[0])) + ' ') else lambda b: b.decode('utf8', 'replace')
                if not verdict.startswith('same'): row['sides'] = [{'stdout': show(s[1]), 'stderr': show(s[2]), 'files': {f: hash_of(b) for f, b in s[3].items()}} for s in sides[:2]]
            log.write(json.dumps(row) + '\n'); log.flush()
            if not verdict.startswith('same'): print(f'{verdict}: {l}', flush=True)
    print(', '.join(f'{n} {v}' for v, n in counts.items()))
    sys.exit(any(v.startswith('different') for v in counts))


def hash_of(b): return f'{len(b)} bytes, sha256 {hashlib.sha256(b).hexdigest()}'


if __name__ == '__main__': main()
