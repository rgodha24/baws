"""Every command of the reference, and which of them baws says it doesn't have.

    gen/py test/coverage.py
"""
import collections, concurrent.futures, os, subprocess, sys

if not os.environ.get('INSIDE') and sys.platform != 'darwin':  # Without a network, as these are all the commands there are.
    os.environ['INSIDE'] = '1'
    os.execvp('unshare', ['unshare', '-rn', 'sh', '-c', 'ip link set lo up; exec "$@"', 'sh', sys.executable, *sys.argv])
from diff import OURS, create_clidriver

HOME = '/nonexistent'

def walk(words, cmd):
    subs = {n: c for n, c in (getattr(cmd, 'subcommand_table', None) or {}).items() if n != 'help'}
    if not subs or type(cmd).__name__ == 'S3Command' and 0: yield words, type(cmd).__name__
    for n, c in subs.items(): yield from walk(words + [n], c)


def needs(cmd_words, driver):
    c = driver
    for w in cmd_words: c = c.subcommand_table[w]
    out = []
    for n, a in c.arg_table.items():
        if getattr(a, 'positional_arg', False): out.append('s3://b/k')
        elif a.required: out += ['--' + n, 'x']
    return out


def main():
    driver = create_clidriver([])
    rows = [r for n, c in driver.subcommand_table.items() if n != 'help' for r in walk([n], c)]
    ops = [r for r in rows if r[1] == 'ServiceOperation']
    rest = [r for r in rows if r[1] != 'ServiceOperation']
    env = {'HOME': HOME, 'BAWS_FALLBACK': 'off', 'PATH': os.environ['PATH'], 'AWS_EC2_METADATA_DISABLED': 'true', 'AWS_REGION': 'us-east-1', 'AWS_ACCESS_KEY_ID': 'x', 'AWS_SECRET_ACCESS_KEY': 'x', 'AWS_MAX_ATTEMPTS': '1'}
    def ask(r):
        try: p = subprocess.run([OURS] + r[0] + needs(r[0], driver), env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=10)
        except subprocess.TimeoutExpired: return False  # It waits for a browser or a server.
        if b'Could not connect' not in p.stderr and '-v' in sys.argv: print(p.returncode, r, p.stderr[-150:])
        return b'not supported by baws' in p.stderr
    with concurrent.futures.ThreadPoolExecutor(16) as pool: no = [r for r, bad in zip(rest, pool.map(ask, rest)) if bad]
    kinds = collections.Counter(k for _, k in rest)
    waits = kinds.pop('WaiterStateCommand', 0)
    print(f'{len(ops)} operations of {len({r[0][0] for r in ops})} services, {waits} waiters, {len(rest) - waits} commands of their own')
    print(f'{len(no)} not supported:')
    by = collections.defaultdict(list)
    for w, _ in no: by[w[0]].append(' '.join(w[1:]))
    for k, v in by.items(): print(f'  {k}: {", ".join(v)}')


if __name__ == '__main__': main()
