"""The commands of agents and `lambda-web deploy` on a terminal: the screen after every key, what they send, and all they leave.

    [PART=0/4] gen/py test/agents_tty.py [--jobs N] [--show] [REGEX]
"""
import prompts
from prompts import UP, DOWN
import types
import agents, lambda_web, registry
from agents import *

prompts.CHANCE = prompts.CHANCE[0] + rb'|(?<=state=)[\w-]{32}(?![\w-])|(?<=code_challenge=)[\w-]{43}(?!\w)|/var/tmp/tmp\w+/[ab](?=/)', prompts.CHANCE[1]


class Room:
    """The stub of the other suites, for one command."""
    def __init__(self, given):
        self.stub = Stub(); answers = self.stub.answers = given['answers']
        if hasattr(answers, 'again'): answers.again()
        self.server_port = self.stub.server.server_address[1]
        self.tunnel = registry.tunnel(self.stub) if given.get('safe') else None
    @property
    def seen(self):
        chance = lambda v: re.sub(rb'(?<=code_verifier=)[\w-]{43}|(?<=127\.0\.0\.1%3A)\d+|\d{8}T\d{6}Z-[0-9a-f]{8}(?=\.zip)', b'*', v)
        return [(m, chance(p.encode()).decode(), h, chance(b)) for m, p, h, b, _ in lambda_web.comparable([(m, p, [(k, re.sub(r':\d+$', ':PORT', v)) for k, v in h], b) for m, p, h, b in self.stub.seen])]
    def shutdown(self):
        for s in filter(None, (self.stub.server, self.tunnel)): s.shutdown()
    def server_close(self):
        for s in filter(None, (self.stub.server, self.tunnel)): s.server_close()


def look(home):
    """What there is in the end, whatever the home is called."""
    clean = lambda v: re.sub(rb'"expiresAt": \d+', b'"expiresAt": *', v.replace(home.encode(), b'HOME'))
    left = {}
    for k, v in agents.look(home).items():
        if k not in ('browser', 'work'): left[k] = (v[0], clean(v[1])) if isinstance(v, tuple) else v.replace(home, 'HOME')
    return left


def free(home, stub):
    with socket.create_server(('127.0.0.1', 0)) as s: return str(s.getsockname()[1])


def cases():
    def c(line, keys, answers=None, files=(), **more):
        safe = {'HTTPS_PROXY': lambda home, stub: f'http://127.0.0.1:{stub.tunnel.server_port}', 'AWS_CA_BUNDLE': registry.CERTS + '/ca.pem', 'AWS_ENDPOINT_URL': '', 'AWS_AGENT_REGISTRY_CALLBACK_PORT': free} if more.get('safe') else {}
        keyed = {'AWS_ACCESS_KEY_ID': 'AKIAEXAMPLE', 'AWS_SECRET_ACCESS_KEY': 'secret/key+1'}
        return shlex.split(line), keys, {'size': (45, 130), 'stub': Room, 'look': look, 'answers': answers or service(), 'fill': lambda home: fill(home, files), **more, 'env': {'NO_PROXY': 'localhost,127.0.0.1', **keyed, **safe, **more.get('env', {})}}
    wizard = 'configure agent-toolkit --region us-east-1'
    some, all_ = folder('.claude', '.cursor'), folder('.claude', '.cursor', '.kiro', '.gemini', '.config/opencode')
    for keys in (['\r'], ['\r', '\r'], ['\r', 'n\r'], ['\r', 'x\r', 'NO\r'], [' ', '\r', '\r'], [' ', DOWN, ' ', '\r'], [DOWN, ' ', '\r', 'y\r'], [UP, ' ', '\r', 'YES\r'], [DOWN, DOWN, DOWN, ' ', ' ', '\r', '\r'], ['\x03'], ['\r', '\x03'], ['\x04'], ['\r', '\x04'], ['q', 'j', 'k', '\x1b', '\r', '\r'], ['a', 'i', '\r', '\r'], ['\t', '\x0e', '\x10', ' ', '\n', '\r']):
        yield c(wizard, keys, files=some); yield c(wizard, keys, files=all_)
    yield c(wizard, ['\r', '\r']); yield c(wizard, ['\r', '\r'], files=folder('.claude')); yield c(wizard, ['\r', '\r'], files=folder('.agents')); yield c(wizard + ' --no-auto-update', ['\r', '\r'], files=some); yield c(wizard + ' --yes', [], files=some); yield c(wizard, [DOWN, ' ', '\r', '\r'], files=all_, size=(12, 50)); yield c(wizard, ['\r', '\r'], files=some, above=40)
    yield c(wizard, ['\r', '\r'], service(fail={'.': 500}), some)
    for line in ('add-skill --skill-name aws-one', 'list-installed-skills', 'check-skill-updates', 'update-skill --all', 'remove-skill --skill-name aws-one', 'get-skill-file --skill-name aws-one --file-path SKILL.md'): yield c(f'agent-toolkit {line}', [], files=some + has('.claude/skills', 'aws-one'))
    # What `aws configure` ends with.
    said, claude = ['AKIAEXAMPLE\r', 'secret\r', 'us-west-2\r', 'json\r'], folder('.claude')
    for keys in (['n\r'], ['no\r'], ['never\r'], ['NEVER\r'], ['\r', 'x\r', 'n\r'], ['\x03'], ['\x04'], ['y\r', '\r', '\r', '\r', '\r'], ['yes\r', '\x03'], ['y\r', ' ', '\r'], ['y\r', '\r', 'n\r', 'n\r', 'n\r'], ['y\r', '\r', '\x04']): yield c('configure', said + keys, files=claude)
    yield c('configure --profile new', said + ['never\r'], files=some); yield c('configure', said); yield c('configure', said, files=folder('.agents')); yield c('configure', said, files=claude + has('.claude/skills', 'aws-one')); yield c('configure', ['\r', '\r', '\r', '\r'], files=claude)
    yield c('configure', said, files=claude, env={'AWS_CLI_AGENT_TOOLKIT_HINT_DISABLED': 'true'}); yield c('configure', said[:2] + ['cn-north-1\r', '\r'], files=claude); yield c('configure', said[:2] + ['us-gov-west-1\r', '\r'], files=claude); yield c('configure', said[:2] + ['\r', '\r', 'n\r'], files=claude)
    yield c('configure set region us-east-1', [], files=claude); yield c('configure list-profiles', [], files=claude)
    # Taking a skill away.
    gone, one = 'agent-registry uninstall-skill --name pdf-tool', CLAUDE + registry.copy('.claude/skills', 'pdf-tool', registry.mark(endpoint='https://e'))
    two = one + folder('.cursor') + registry.copy('.cursor/skills', 'pdf-tool', registry.mark(2, endpoint='https://e'))
    for keys in (['y\r'], ['yes\r'], [' Y \r'], ['n\r'], ['\r'], ['maybe\r'], ['\x03'], ['\x04'], ['y\x04', '\r'], ['no', '\x7f\x7f', 'y\r']):
        yield c(gone, keys, files=one); yield c(gone, keys, files=two)
    yield c(gone, ['y\r']); yield c(gone + ' --yes', [], files=two); yield c(gone, ['y\r', 'y\r'], files=two, size=(20, 40))
    # Signing in to a registry.
    line = f'agent-registry list-skills --registry-id {registry.REG} --region us-east-1 --authorizer JWT'
    for x in ('', ' --no-browser'):
        for keys in (['cli\r'], [' cli \r'], ['\r'], ['\x03'], ['\x04']): yield c(line + x, keys, registry.registry(), safe=1, agrees=not x, stays=bool(x) and keys[0].strip() == 'cli')
        yield c(line + x + ' --client-id cli', ['\x03'], registry.registry(), safe=1)
    # Making a function.
    app, there = lambda_web.NODE + [('work', lambda_web.still)], lambda_web.world(lambda_web.OLD, [lambda_web.end()])
    for keys in (['\r'], ['no\r'], ['\x03'], ['\x04'], ['x\x04', '\r']):
        yield c('lambda-web deploy --name web --code work/app --no-wait --region us-east-1', keys, lambda_web.world(**lambda_web.FULL), app); yield c('lambda-web deploy --name web --endpoint-name new --no-wait --region us-east-1', keys, there, app)
    slow = lambda_web.world(**lambda_web.FULL, endpoint=lambda_web.end(state='Creating'))
    yield c('lambda-web deploy --name web --code work/app --create --region us-east-1', ['\x03'], slow, app); yield c('lambda-web deploy --name web --region us-east-1', ['\x03'], lambda_web.world(lambda_web.OLD, revision={**lambda_web.OLD, 'state': 'Creating'}), app)
    yield c('lambda-web deploy --name web --code work/app --create --no-wait --region us-east-1 --query functionArn', [], lambda_web.world(**lambda_web.FULL), app); yield c('lambda-web deploy --name web --region us-east-1 --output table', [], there, app)


if __name__ == '__main__':
    NUMBERS[:] = [(re.compile(rb'\d{8}T\d{6}Z-[0-9a-f]{8}(?=\.zip)'), b'WHEN')]
    prompts.cases, prompts.pipes = cases, lambda: []
    agents.one.stub = types.SimpleNamespace(url='https://e')
    registry.certificates()
    try: prompts.main()
    finally: shutil.rmtree(registry.CERTS)
