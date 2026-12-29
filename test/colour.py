"""Usage errors in and out of a terminal: when they have colours, and which.

    gen/py test/colour.py
"""
import concurrent.futures, os, pty, select, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'gen'))
import ref

if not os.environ.get('INSIDE') and sys.platform != 'darwin':
    os.environ['INSIDE'] = '1'
    os.execvp('unshare', ['unshare', '-rn', 'sh', '-c', 'ip link set lo up; exec "$@"', 'sh', sys.executable, *sys.argv])
OURS = os.environ.get('OURS') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'baws')
ENV = {'HOME': '/nonexistent', 'PATH': '/usr/bin:/bin', 'AWS_EC2_METADATA_DISABLED': 'true', 'BAWS_FALLBACK': 'off', 'TERM': 'xterm-256color', 'LANG': 'C.UTF-8'}


def run(program, words, env, out, err):
    """What it writes, where its output and its errors are a terminal or a pipe."""
    ours, theirs = pty.openpty(); r, w = os.pipe()
    p = subprocess.Popen([program, *words], env=env, stdin=theirs, stdout=theirs if out else w, stderr=theirs if err else w)
    os.close(w)
    # A Mac forgets what a terminal was told once nobody has it open, so this end stays open until all is read.
    said = {ours: b'', r: b''}
    while True:
        done = p.poll() is not None
        ready = select.select([ours, r], [], [], 0 if done else .02)[0]
        got = [os.read(fd, 65536) for fd in ready]
        for fd, d in zip(ready, got): said[fd] += d
        if done and not any(got): break
    for fd in (ours, theirs, r): os.close(fd)
    return p.returncode, *said.values()


def both(job):
    words, env, out, err = job
    return [run(p, words, {**ENV, **env}, out, err) for p in (ref.find(), OURS)]


# The reference as it is tested here minds PYTHON_COLORS too, which the one Amazon builds doesn't.
WORDS = [], ['sts', 'x'], ['s3', 'cp'], ['--profile'], ['--cli-error-format', 'json', 'sts', 'x'], ['--color', 'off', 'sts', 'x'], ['--color', 'on', 'sts', 'x'], ['configure', 'x'], ['s3', 'ls', '--bad'], ['ec2', 'wait', 'x'], ['sts', 'assume-role']
ENVS = {}, {'NO_COLOR': '1'}, {'FORCE_COLOR': '1'}, {'AWS_CLI_ERROR_FORMAT': 'legacy'}, {'TERM': 'dumb'}, {'NO_COLOR': ''}, {'FORCE_COLOR': '1', 'NO_COLOR': '1'}, {'FORCE_COLOR': ''}, {'TERM': 'dumb', 'FORCE_COLOR': '1'}, {'TERM': ''}
JOBS = [(w, e, o, r) for i, w in enumerate(WORDS) for e in (ENVS if i < 2 else ENVS[:4]) for o in (True, False) for r in (True, False)]

if __name__ == '__main__':
    with concurrent.futures.ThreadPoolExecutor(8) as pool: done = list(pool.map(both, JOBS))
    bad = [(j, d) for j, d in zip(JOBS, done) if d[0] != d[1]]
    for j, (a, b) in bad[:10]: print(*j, f'\n  reference: {a}\n  ours:      {b}')
    print(f'{len(JOBS)} commands, {len(JOBS) - len(bad)} the same, {len(bad)} different')
    sys.exit(bool(bad))
