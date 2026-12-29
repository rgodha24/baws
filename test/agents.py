"""`agent-toolkit` and `configure agent-toolkit`: what they print and send, and every file, link, mode and lock they leave.

    gen/py test/agents.py [--show N] [--jobs N] [REGEX]
"""
import prompts  # First: it may ask nix for `pyte`, which the room without a network can't.
import fcntl, itertools, pty, shlex, struct, termios
import by_hand
from by_hand import *

BYTES = {'Content-Type': 'application/octet-stream'}
PLAIN = {'Content-Type': 'text/plain'}
HELD = []  # Locks that a case holds against the command.


def packed(files, how=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', how) as z:
        for n, t in files.items(): z.writestr(zipfile.ZipInfo(n, (2024, 2, 29, 1, 2, 4)), t, how)
    return out.getvalue()


def skill(name, version): return packed({'SKILL.md': f'---\nname: {name}\n---\n{version}\n' * 40, 'references/a.md': 'é\n', 'scripts/': '', 'scripts/run.sh': '#!/bin/sh\n'})


def service(catalog={'aws-one': 'v2', 'aws-two': 'v3'}, zips={}, sums={}, fail={}, pages=False):
    """The catalog. `fail` has the status for paths that match."""
    def answers(method, path, headers, body):
        path, _, query = path.partition('?')
        for pattern, status in fail.items():
            if re.search(pattern, path): return status, {**JSON, 'x-amzn-ErrorType': {404: 'NotFoundException', 429: 'ThrottlingException', 400: 'ValidationException'}.get(status, 'InternalServerException')}, json.dumps({'message': f'No {path}'}).encode()
        if path == '/api/skills':
            rows = [{'name': n, 'description': 'd', 'skillVersion': v, 'categories': ['aws-core']} for n, v in catalog.items()]
            if pages: return 200, JSON, json.dumps({'skills': rows[1:]} if 'next_token' in query else {'skills': rows[:1], 'nextToken': 'n/1'}).encode()
            return 200, JSON, json.dumps({'skills': rows}).encode()
        m = re.fullmatch(r'/skills/([^/]+)/(latest|versions/([^/]+)/files/(.+?))(/checksum)?', path)
        if not m or m[1] not in {**catalog, **zips}: return 404, {**JSON, 'x-amzn-ErrorType': 'NotFoundException'}, b'{"message":"No such skill"}'
        if m[2] == 'latest': return 200, PLAIN, (catalog.get(m[1], 'v1') + '\n').encode()
        data = zips.get(m[1]) or skill(m[1], m[3])
        if m[5]: return 200, PLAIN, sums.get(m[1], hashlib.sha256(data).hexdigest().upper() + '  skill.zip\n').encode()
        if m[4] != 'download': return 200, BYTES, {'odd.bin': b'ok \xff', 'cut.md': b'ok \xe2\x82'}.get(m[4], f'{m[1]} {m[3]} {m[4]} é\n'.encode())
        return 200, BYTES, data
    return answers


# What a home starts with.

def folder(*names): return [(n, lambda p: os.makedirs(p, exist_ok=True)) for n in names]
def link(name, to): return [(name, lambda p: os.symlink(to, p))]
def text(name, t, mode=None):
    def make(p): open(p, 'wb').write(t if isinstance(t, bytes) else (t if isinstance(t, str) else json.dumps(t)).encode()); mode is None or os.chmod(p, mode)
    return [(name, make)]
def shut(name, mode=0o555): return [(name, lambda p: (os.makedirs(p, exist_ok=True), os.chmod(p, mode)))]
def held(name):
    def make(p): f = open(p, 'w'); fcntl.flock(f, fcntl.LOCK_EX); HELD.append(f)
    return [(name, make)]
def has(root, name, version='v1', whole=True):
    mark = version if isinstance(version, bytes) else json.dumps({'version': version}).encode()
    return ([(f'{root}/{name}/SKILL.md', b'old')] if whole else []) + [(f'{root}/{name}/.aws-skill-metadata', mark), (f'{root}/{name}/old.md', b'old')]
def state(**d): return text('.aws/cli/agent-toolkit/state.json', d)
def run_of(ago, good, home=HOME, root='.claude/skills'):
    # Far enough from the edge for a slow machine.
    return {f'{home}/{root}': {'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - ago)), 'is_successful': good, 'summary': 's'}}

EVERY = ['.claude', '.cline', '.codex', '.cursor', '.config/devin', '.gemini', '.kiro', '.openclaw', '.config/opencode', '.pi/agent', '.codeium/windsurf']
CLAUDE = folder('.claude')
KEYLESS = {'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}
LINE = lambda a: f'aws agent-toolkit update-skill --hook --agent {a} --no-cli-auto-prompt || true'


def case(line, answers=None, files=(), env=None, region=None): return shlex.split(line) + (['--region', region] if region else []), answers or service(), env or {}, list(files)


def toolkit():
    c, kit = case, 'agent-toolkit '
    add, up = kit + 'add-skill --skill-name aws-one', kit + 'update-skill '
    both = has('.claude/skills', 'aws-one') + has('.claude/skills', 'aws-two', 'v3')
    # Which agents there are.
    for d in EVERY + ['.agents']: yield c(add, files=folder(d))
    yield c(add); yield c(add, files=folder(*EVERY, '.agents')); yield c(add, files=folder(*EVERY))
    for a in ('claude-code', 'CODEX', 'universal', 'cursor', 'nope', ''): yield c(f"{add} --agent '{a}'", files=folder('.claude', '.codex', '.agents'))
    yield c(add, files=folder('.claude', 'other/dir'), env={'CLAUDE_CONFIG_DIR': '~/other/dir/'}); yield c(add, files=CLAUDE, env={'CLAUDE_CONFIG_DIR': '~/none'}); yield c(add, files=folder('g/.gemini'), env={'GEMINI_CLI_HOME': '~/g'}); yield c(add, files=folder('.gemini', 'cx'), env={'CODEX_HOME': HOME + '/cx'})
    yield c(add, files=text('.claude', 'a file'))
    # What is in the way.
    yield c(add, files=both); yield c(add, files=folder('.claude/skills/aws-one')); yield c(add, files=text('.claude/skills/aws-one', 'x')); yield c(add, files=has('.claude/skills', 'aws-one', whole=False)); yield c(add, files=link('.claude/skills/aws-one', 'nowhere'))
    for mark in (b'{}', b'[]', b'nojson', b'', b'{"version": 3}', b'{"version": null}', b'\xff'):
        yield c(add, files=has('.claude/skills', 'aws-one', mark)); yield c(up + '--all', files=has('.claude/skills', 'aws-one', mark)); yield c(kit + 'check-skill-updates --all', files=has('.claude/skills', 'aws-one', mark))
    yield c(add, files=folder('.claude', '.cursor', 'shared') + link('.claude/skills', '../shared') + link('.cursor/skills', '../shared')); yield c(add, files=folder('.claude', '.cursor') + has('.cursor/skills', 'aws-one'))
    yield c(add, files=folder('.claude', '.codex', '.agents') + [('.agents/skills/mine/SKILL.md', b'x')])
    yield c(add, files=shut('.claude')); yield c(add, files=shut('.claude/skills')); yield c(up + '--all', files=both + shut('.claude/skills'))
    # Changes that were cut short.
    left = lambda kind, n=1, name='aws-one', root='.claude/skills': [(f'{root}/.{name}.aws-cli-{kind}-{n:016x}/{f}', b'left') for f in ('SKILL.md', '.aws-skill-metadata')]
    for line in (add, up + '--skill-name aws-one', kit + 'remove-skill --skill-name aws-one', kit + 'list-installed-skills', kit + 'check-skill-updates'):
        for files in (left('staging'), left('backup'), left('trash'), left('backup') + both, left('staging') + left('trash') + left('backup', name='aws-two'), left('backup') + left('odd') + [('.claude/skills/.aws-one.aws-cli-trash-12/x', b'')], left('backup') + held('.claude/skills/.aws-cli-skills.lock') if 'list' in line else both):
            yield c(line, files=CLAUDE + files)
        yield c(line, files=CLAUDE + folder('real', '.claude/skills') + left('backup', root='real', name='gone') + link('.claude/skills/aws-one', '../../real/gone'))
        yield c(line, files=CLAUDE + folder('.claude/skills') + has('real', 'aws-one') + link('.claude/skills/aws-one', '../../real/aws-one'))
    # What is wrong with what comes.
    odd = {'nozip': b'not a zip', 'bare': packed({'readme.md': 'x'}), 'out': packed({'SKILL.md': 'x', '../evil': 'x'}), 'root': packed({'SKILL.md': 'x', '/etc/x': 'x'}), 'big': packed({'SKILL.md': b'0' * (10 << 20) + b'1'}), 'store': packed({'./SKILL.md': 'x', 'a/../b': 'y'}, zipfile.ZIP_STORED),
           'folder': packed({'SKILL.md/': ''}), 'cp': packed({'SKILL.md': 'x', 'AAAA.md': 'x'}).replace(b'AAAA', b'\x81\x82\x9c\xe1'), 'crc': packed({'SKILL.md': 'hello hello'}, zipfile.ZIP_STORED).replace(b'hello hello', b'hellO hello'), 'front': b'#!/bin/sh\n' + packed({'SKILL.md': 'x'}), 'empty': b''}
    for n in odd: yield c(f'{kit}add-skill --skill-name {n}', service(zips=odd), CLAUDE)
    for s in ('0' * 64, 'abc', hashlib.sha256(b'').hexdigest() + 'x', ' \n', ''): yield c(add, service(sums={'aws-one': s}), CLAUDE)
    for path in ('latest', 'download$', 'checksum'):
        for status in (400, 404, 429, 500): yield c(add, service(fail={path: status}), CLAUDE); yield c(up + '--all', service(fail={'aws-one.*' + path: status}), CLAUDE + both)
    yield c(add + ' --skill-version v7', files=CLAUDE); yield c(add + ' --skill-version latest', files=CLAUDE); yield c(add + ' --skill-version v7 --region eu-west-1', files=CLAUDE); yield c(add, files=CLAUDE, env={'AWS_REGION': 'eu-west-1'}); yield c(add, files=CLAUDE, env=KEYLESS); yield c(add + ' --no-sign-request', files=CLAUDE)
    yield c(add + ' --profile none', files=CLAUDE); yield c(kit + 'add-skill', files=CLAUDE); yield c(kit + "add-skill --skill-name ''", files=CLAUDE); yield c(add + ' --bad', files=CLAUDE); yield c(kit + "add-skill --skill-name 'a/b c'", files=CLAUDE)
    # The others.
    many = folder('.claude', '.codex', '.cursor', '.agents') + both + has('.agents/skills', 'aws-one', 'v2') + has('.agents/skills', 'zed') + has('.cursor/skills', 'aws-one', 'v9') + has('.agents/skills', 'aws-one-b')
    for line in ('list-installed-skills', 'check-skill-updates', 'check-skill-updates --all'):
        for x in ('', '--output text', '--output table', '--output yaml', '--output yaml-stream', '--output off', '--agent cursor', '--agent nope', '--query skills[].name', '--output nope'): yield c(f'{kit}{line} {x}', files=many)
        yield c(kit + line); yield c(kit + line, files=CLAUDE); yield c(kit + line, service(fail={'latest': 500}), many)
    for x in ('--skill-name aws-one', '--skill-name aws-one --agent codex', '--skill-name aws-one --agent pi', '--skill-name none', '--skill-name aws-one --agent nope', ''): yield c(f'{kit}remove-skill {x}', files=many); yield c(f'{up}{x}', files=many); yield c(f'{up}{x} --all', files=many)
    yield c(kit + 'remove-skill --skill-name aws-one', files=both + shut('.claude/skills')); yield c(kit + 'remove-skill --skill-name aws-one', files=both + held('.claude/skills/.aws-cli-skills.lock'))
    yield c(up + '--all', files=CLAUDE); yield c(up + '--all'); yield c(up + '--skill-name aws-one', files=has('.claude/skills', 'aws-one', 'v2')); yield c(up + '--all', files=has('.claude/skills', 'aws-one', 'v2')); yield c(up + '--all', service({}), many); yield c(up + '--skill-name zed', files=many)
    yield c(up + '--all', service(zips=odd), CLAUDE + sum((has('.claude/skills', n) for n in odd), []) + both); yield c(up + '--all', service(sums={'aws-one': '0' * 64}), many)
    for x in ('--file-path SKILL.md', '--file-path a/b.md --skill-version v1', '--file-path odd.bin', '--file-path cut.md', '', "--file-path ''", '--file-path a --output text'): yield c(f'{kit}get-skill-file --skill-name aws-one {x}')
    yield c(kit + 'get-skill-file --skill-name none --file-path a')
    yield c(kit + 'list-available-skills', service(pages=True)); yield c(kit + 'get-skill-metadata --name x'); yield c(kit + 'list-skills'); yield c(kit + 'nope'); yield c(kit)


def hooks():
    c, up = case, 'agent-toolkit update-skill --hook'
    on = state(agent_toolkit_auto_update=True)
    olds = has('.claude/skills', 'aws-one')
    yield c(up, files=olds); yield c(up, files=olds + state(agent_toolkit_auto_update=1)); yield c(up, files=olds + text('.aws/cli/agent-toolkit/state.json', 'x')); yield c(up, files=on); yield c(up, files=on + CLAUDE)
    for a in ('claude-code', 'gemini-cli', 'codex', 'cursor', 'kiro', 'pi', 'nope'):
        root = {'claude-code': '.claude/skills', 'cursor': '.cursor/skills', 'kiro': '.kiro/skills', 'pi': '.pi/agent/skills'}.get(a, '.agents/skills')
        files = on + folder('.gemini', '.codex') + has(root, 'aws-one')
        yield c(f'{up} --agent {a}', files=files); yield c(f'{up} --agent {a}', service(fail={'aws-one.*latest': 500}), files); yield c(f'{up} --agent {a}', service(fail={'/api/skills': 500}), files); yield c(f'{up} --agent {a}', service({'aws-one': 'v1'}), files)
    for x in ('--all', '--skill-name a', '--agent Claude-Code --all'): yield c(f'{up} {x}', files=on + olds)
    for ago, good in ((60, True), (60, False), (3000, False), (4000, False), (4000, True), (86000, True), (87000, True), (-500, True), (-500, False)): yield c(up, files=olds + state(agent_toolkit_auto_update=True, last_hook_run=run_of(ago, good), zz=[1.5, {'b': 1, 'a': 'é'}]))
    for run in ({'timestamp': '2020-1-2T3:4:5Z', 'is_successful': True, 'summary': 's'}, {'timestamp': 'x', 'is_successful': True, 'summary': 's'}, {'timestamp': '2099-01-01T00:00:00Z', 'is_successful': True}, {}, None, []): yield c(up, files=olds + state(agent_toolkit_auto_update=True, last_hook_run={HOME + '/.claude/skills': run}))
    yield c(up, files=olds + state(agent_toolkit_auto_update=True, last_hook_run=[1]))
    more = {'aws-one': 'v2', 'aws-two': 'v3', 'aws-three': 'v1'}
    yield c(up, service(more), on + olds); yield c(up, service(more, fail={'aws-two.*download': 404}), on + olds); yield c(up, service(more, fail={'aws-t.*download': 404}), on + olds); yield c(up, service(more, sums={'aws-two': 'x'}), on + olds)
    yield c(up, service(more), on + olds + folder('.claude/skills/aws-two')); yield c(up, service(more), on + folder('.cursor', '.codex', '.agents') + olds + has('.agents/skills', 'aws-two')); yield c(up, service({}), on + olds); yield c(up, service(pages=True), on + olds)
    yield c(up, files=on + olds + shut('.claude/skills')); yield c(up, files=on + olds + held('.aws/cli/agent-toolkit/hook.lock')); yield c(up, files=on + olds, env=KEYLESS); yield c(up + ' --profile none', files=on + olds); yield c(up, files=on + olds, env={'AWS_MAX_ATTEMPTS': '5'})


def wizard():
    c, line = case, 'configure agent-toolkit'
    yield c(line); yield c(line + ' --yes'); yield c(line, files=CLAUDE); yield c(line + ' --yes --bad', files=CLAUDE); yield c(line + ' --no-auto-update', files=CLAUDE)
    for d in EVERY: yield c(line + ' --yes', files=folder(d)); yield c(line + ' --yes --no-auto-update', files=folder(d))
    yield c(line + ' --yes', files=folder(*EVERY, '.agents')); yield c(line + ' --yes', files=folder(*EVERY)); yield c(line + ' --yes', service(pages=True), CLAUDE); yield c(line + ' --yes', service({}), CLAUDE); yield c(line + ' --yes', service({}), olds := has('.claude/skills', 'x'))
    yield c(line + ' --yes', files=folder('.claude', 'c'), env={'CLAUDE_CONFIG_DIR': '~/c'}); yield c(line + ' --yes', files=folder('g/.gemini'), env={'GEMINI_CLI_HOME': '~/g'})
    for r in ('eu-west-1', 'ap-south-1', 'us-gov-west-1', 'odd'): yield c(line + ' --yes', files=CLAUDE, env={'AWS_REGION': r}); yield c(line + ' --yes', files=CLAUDE, region=r)
    yield c(line + ' --yes', files=CLAUDE + [('.aws/config', b'[default]\nregion = eu-west-2\n')]); yield c(line + ' --yes --profile none', files=CLAUDE); yield c(line + ' --yes', files=CLAUDE, env=KEYLESS)
    for f in ({'/api/skills': 500}, {'latest': 404}, {'download$': 500}): yield c(line + ' --yes', service(fail=f), CLAUDE)
    yield c(line + ' --yes', service(sums={'aws-one': 'x'}), CLAUDE); yield c(line + ' --yes', service(sums={'aws-one': 'x', 'aws-two': 'y'}), CLAUDE); yield c(line + ' --yes', files=CLAUDE + folder('.claude/skills/aws-one'))
    # The programs of agents.
    def codex(get, add): return folder('.codex') + text('work/bin/codex', f'#!/bin/sh\necho "$@"; echo err >&2; [ "$2" = get ] && exit {get}; exit {add}\n', 0o755)
    path = {'PATH': 'bin:/usr/bin:/bin:' + os.path.dirname(shutil.which('sh'))}
    for g, a in ((0, 0), (1, 0), (1, 3)): yield c(line + ' --yes', files=codex(g, a), env=path)
    yield c(line + ' --yes', files=folder('.codex', 'work/bin/codex'), env=path); yield c(line + ' --yes', files=folder('.codex') + text('work/bin/codex', 'x', 0o644), env=path)
    # What is in their files already.
    for t in ('{}', '', ' \n', '{', '[]', 'null', '3', '"x"', '{"mcpServers": []}', '{"mcpServers": ["aws-mcp"]}', '{"mcpServers": null}', '{"mcpServers": "a"}', '{"mcpServers": "has aws-mcp"}', '{"mcpServers": 4}', '{"mcpServers": {"aws-mcp": 1}, "z": 1}', '{"z": [1, 2.50, 1e30, "é\\u0001", {}, []], "mcpServers": {"a": {}}}', b'\xff', '\ufeff{}'):
        yield c(line + ' --yes', files=CLAUDE + text('.claude.json', t, 0o640))
    ours = lambda a: {'type': 'command', 'command': LINE(a), 'timeout': 60}
    other = {'type': 'command', 'command': 'x'}
    for t in ('', ' ', 'nojson', f'// {LINE("x")}', '[]', '{}', b'\xff', {'hooks': []}, {'hooks': None}, {'hooks': {}}, {'hooks': {'SessionStart': {}}}, {'hooks': {'SessionStart': None, 'Stop': [1]}}, {'hooks': {'SessionStart': []}}, {'hooks': {'SessionStart': [{'matcher': 'startup', 'hooks': [ours('claude-code')]}]}},
              {'a': 1, 'hooks': {'SessionStart': [{'hooks': [other, ours('claude-code')]}, {'hooks': [other]}, 3, {'hooks': 1}]}, 'b': 'é'}, {'hooks': {'SessionStart': [{'hooks': [ours('x')]}, {'hooks': [other]}], 'Stop': []}}, {'hooks': {'SessionStart': [{'hooks': [{'command': 3}, 'x', None]}]}}):
        for y in ('--yes', '--yes --no-auto-update'): yield c(f'{line} {y}', files=CLAUDE + text('.claude/settings.json', t, 0o640) + state(agent_toolkit_auto_update=True))
    for t in ('{}', {'version': 2}, {'hooks': {'sessionStart': [other, {'command': LINE('cursor')}]}}, {'version': 1, 'hooks': {'sessionStart': [{'command': LINE('cursor')}]}}, {'version': 1, 'hooks': {'sessionStart': [{'command': LINE('cursor')}], 'x': 1}}, 'x'):
        for y in ('--yes', '--yes --no-auto-update'): yield c(f'{line} {y}', files=folder('.cursor') + text('.cursor/hooks.json', t))
    yield c(line + ' --yes', files=folder('.claude', 'dots') + text('dots/s.json', '{}', 0o644) + link('.claude/settings.json', '../dots/s.json')); yield c(line + ' --yes', files=folder('.claude') + link('.claude/settings.json', 'none')); yield c(line + ' --yes', files=folder('.claude/settings.json'))
    # Kiro has two kinds of them.
    default = text('.kiro/settings/cli.json', {'chat.defaultAgent': 'me'})
    for files in ([], default, text('.kiro/settings/cli.json', 'x'), text('.kiro/settings/cli.json', {'chat.defaultAgent': ''}), default + text('.kiro/agents/me.json', '{}'), default + text('.kiro/agents/me.json', ''), default + text('.kiro/agents/me.json', 'x'), default + text('.kiro/agents/a.json', {'name': 'me', 'hooks': {'agentSpawn': [other]}}) + text('.kiro/agents/me.json', '{}'),
                  default + text('.kiro/agents/me.json', {'hooks': []}), default + text('.kiro/agents/me.json', {'hooks': {'agentSpawn': [{'command': LINE('kiro')}]}}) + text('.kiro/agents/b.json', f'{{ {LINE("kiro")}') + text('.kiro/agents/c.json', {'hooks': [{'command': LINE('kiro')}]}) + folder('.kiro/agents/d.json') + link('.kiro/agents/e.json', 'none'),
                  text('.kiro/hooks/aws-agent-toolkit.json', LINE('kiro'), 0o600), text('.kiro/hooks/aws-agent-toolkit.json', 'mine', 0o600), text('.kiro/hooks', 'a file'), folder('.kiro/hooks/aws-agent-toolkit.json')):
        for y in ('--yes', '--yes --no-auto-update'): yield c(f'{line} {y}', files=folder('.kiro') + files)
    yield c(line + ' --yes --no-auto-update', files=CLAUDE + state(agent_toolkit_auto_update=True, hint_dismissed=True)); yield c(line + ' --yes', files=CLAUDE + shut('.aws')); yield c(line + ' --yes', files=CLAUDE + text('.aws/cli/agent-toolkit', 'x')); yield c(line + ' --yes', files=CLAUDE + text('.aws/cli/agent-toolkit/state.json', '[1]'))
    yield c(line + ' --yes', files=shut('.claude')); yield c(line + ' --yes', files=folder('.cursor') + text('.cursor/mcp.json', '{}', 0o444))


def cases(): yield from toolkit(); yield from hooks(); yield from wizard()


TIMES = re.compile(rb'(?<="timestamp": ")20[^"]*Z')
NUMBERS = []  # More of what nobody can know: patterns and what to put there.
MINE = {}  # The environment that only this process has.
def clean(b):
    for find, put in NUMBERS: b = find.sub(put, b)
    return b
TEMP = re.compile(rb'(aws-cli-(?:staging|trash|backup)-)[0-9a-f]{16}|(\.aws-agent-toolkit-|\.state-)\w{8}(?=\.tmp)')


def look(home):
    """All there is, with modes, links and the text of files."""
    out = {}
    for at, dirs, names in os.walk(home):
        if at.endswith('/.aws/cli/cache'): continue
        for n in dirs + names:
            p = os.path.join(at, n); s = os.lstat(p); key = clean(TEMP.sub(rb'\1\2N', os.path.relpath(p, home).encode())).decode()
            if os.path.islink(p): out[key] = 'link to ' + os.readlink(p)
            elif os.path.isdir(p): out[key] = 'folder ' + oct(s.st_mode & 0o7777)
            elif os.path.isfile(p): out[key] = oct(s.st_mode & 0o7777), clean(TIMES.sub(b'TIME', open(p, 'rb').read()))
    # Any command of the reference makes the folder of its telemetry, which baws has none of.
    for n in ('.aws/cli/cache', '.aws/cli', '.aws'):
        if not any(k.startswith(n + '/') for k in out): out.pop(n, None)
    return out


def empty(home):
    while HELD: HELD.pop().close()
    for at, dirs, _ in os.walk(home):
        for d in dirs:
            if not os.path.islink(os.path.join(at, d)): os.chmod(os.path.join(at, d), 0o755)
    for n in os.listdir(home): p = os.path.join(home, n); (shutil.rmtree if os.path.isdir(p) and not os.path.islink(p) else os.remove)(p)


def fill(home, files):
    os.mkdir(home + '/work')
    late = []
    for name, made in files:
        path = os.path.join(home, name); os.makedirs(os.path.dirname(path), exist_ok=True)
        if callable(made): made(path)
        else: open(path, 'wb').write(made)
        if not callable(made): continue
        if os.path.isdir(path) and not os.path.islink(path) and os.stat(path).st_mode & 0o200 == 0: late.append((path, os.stat(path).st_mode)); os.chmod(path, 0o755)
    for path, mode in late: os.chmod(path, mode)


def differs(stub, words, answers, env, files):
    seen = []
    for run in (run_reference, run_ours):
        empty(HOME); fill(HOME, files)
        stub.answers = answers; stub.take()
        if hasattr(answers, 'again'): answers.again()
        stdin = HOME + '/stdin'
        code, out, err = run([w.replace('STUB', stub.url) for w in words], {**ENV, 'HOME': HOME, 'AWS_ENDPOINT_URL': stub.url, **MINE, **{k: v.replace('STUB', stub.url) for k, v in env.items()}}, HOME, HOME + '/work', stdin if os.path.exists(stdin) else '/dev/null')
        plain = lambda b: TEMP.sub(rb'\1\2N', clean(b.replace(HOME.encode(), b'HOME').replace(stub.url.encode(), b'STUB')))
        seen.append((code, plain(out), plain(err), comparable([(m, clean(p.encode()).decode(), h, clean(b)) for m, p, h, b in stub.take()]), look(HOME)))
    empty(HOME)
    a, b = seen
    wrong = [(what, x, y) for what, x, y in zip(('exit code', 'stdout', 'stderr', 'requests'), a, b) if x != y]
    if a[4] != b[4]: wrong.append(('files', *({k: v.get(k) for k in sorted({*a[4], *b[4]}) if a[4].get(k) != b[4].get(k)} for v in (a[4], b[4]))))
    return wrong


def weak():
    """Takes the rights away that a new user namespace gives, and that a program loses which is started: the reference is only forked."""
    import ctypes
    ctypes.CDLL(None).syscall(126, (ctypes.c_uint32 * 2)(0x20080522, 0), (ctypes.c_uint32 * 6)())


def one(i):
    if not hasattr(one, 'weak'): one.weak = True; os.register_at_fork(after_in_child=weak)
    words, answers, env, files = JOBS[i]
    if not hasattr(one, 'stub'): one.stub = Stub()
    for turn in range(3):
        try: wrong = differs(one.stub, words, answers, env, files)
        except Stuck: wrong = [('harness', '', 'the reference never ended')]; continue
        except Exception: wrong = [('harness', '', traceback.format_exc())]
        break
    return i, wrong


def brief(i, wrong):
    """Where each side first differs, in a line."""
    def cut(x, y):
        if isinstance(x, dict): return next(((k, x[k], y[k]) for k in x if x[k] != y[k]), '')
        if isinstance(x, bytes): x, y = x.decode('utf-8', 'replace').split('\n'), y.decode('utf-8', 'replace').split('\n')
        if isinstance(x, list): return next(((p, q) for p, q in itertools.zip_longest(x, y) if p != q), '')
        return x, y
    env = {k: v for k, v in JOBS[i][2].items() if v}
    return ' '.join(JOBS[i][0])[:300] + f' {[n for n, _ in JOBS[i][3]][:4]} {env or ""}'[:300] + ''.join(f'\n   {what}: ' + ''.join('\n      ' + str(p)[:330] for p in cut(x, y)) for what, x, y in wrong)


def main(cases=cases, begin=lambda: None):
    q = argparse.ArgumentParser(); q.add_argument('--show', type=int, default=20); q.add_argument('--jobs', type=int, default=6); q.add_argument('--brief', action='store_true'); q.add_argument('only', nargs='?')
    a = q.parse_args(); began = time.time()
    JOBS.extend(j for j in cases() if not a.only or re.search(a.only, ' '.join(j[0])))
    k, n = map(int, os.environ.get('PART', '0/1').split('/')); JOBS[:] = JOBS[k::n]  # A share of them, to run side by side.
    create_clidriver([]); gc.freeze()
    with multiprocessing.Pool(1 if diff.MAC else a.jobs, lambda: (own_home(), begin())) as pool: bad = [x for x in pool.imap(one, range(len(JOBS))) if x[1]]
    if a.brief:
        for i, wrong in bad[:a.show]: print(f'{i}: ', brief(i, wrong))
    else:
        for i, wrong in bad[:a.show]: print(f'{i}: ', told(1200, JOBS[i][0], [n for n, _ in JOBS[i][3]], wrong))
    print(f'{len(JOBS)} commands, {len(JOBS) - len(bad)} the same, {len(bad)} different in {time.time() - began:.0f} s')
    sys.exit(bool(bad))


if __name__ == '__main__': main()
