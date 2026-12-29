"""Writes every table the CLI runs on, from the reference CLI's own command table.

It builds the reference's commands as the reference does, with every customization hook fired, and
packs what comes out: one pack for the top level and one for each service. Nothing about a service
is written by hand here or in the CLI.

    gen/py gen/gen.py OUT_DIR [SERVICE...]
"""
import argparse, json, multiprocessing, os, platform, sys
import ref
ref.setup()

from awscli.argparser import CLIArgParser, USAGE
from awscli.clidriver import create_clidriver, ServiceCommand, ServiceOperation
from awscli.customizations.commands import BasicCommand
from awscli.lazy import LazyCommand
from awscli.customizations.waiters import WaitCommand
from botocore import xform_name
from botocore.client import ClientEndpointBridge
from botocore.config import Config
from botocore.exceptions import NoRegionError, UnknownServiceError
from botocore.args import PRIORITY_ORDERED_SUPPORTED_PROTOCOLS
from pack import Pack

NARGS = {None: 0, '?': 1, '*': 2, '+': 3, argparse.REMAINDER: 5, argparse.PARSER: 6}
ACTIONS = {'_StoreAction': 0, '_StoreTrueAction': 1, '_StoreFalseAction': 2, '_AppendAction': 3,
           '_StoreConstAction': 4, '_VersionAction': 5, 'CommandAction': 6}
CLASSES = {'CLIArgument': 0, 'ListArgument': 1, 'BooleanArgument': 2, 'CustomArgument': 3}
# What an argument object says about itself that is no fact of its behaviour.
SKIP = {'_name', '_documentation', '_help', 'argument_model', '_operation_model', '_event_emitter', '_session', 'session',
        '_synopsis', '_required', '_serialized_name', '_action', '_nargs', '_choices', '_default', '_dest',
        '_destination', '_mutex_group', '_group_name', '_cli_type_name', '_const', '_shape', '_help_text'}


def plain(v):
    if v is None or isinstance(v, (bool, int, str)): return True
    if isinstance(v, (list, tuple)): return all(plain(x) for x in v)
    if isinstance(v, dict): return all(isinstance(k, str) and plain(x) for k, x in v.items())
    return False


def arg_list(p, table, positional_table=()):
    """The place and number of the records of an argument table."""
    parser = CLIArgParser(add_help=False, conflict_handler='resolve', usage=USAGE)
    rows = []
    for key, arg in table.items():
        before = len(parser._actions)
        arg.add_to_parser(parser)
        action = parser._actions[-1] if len(parser._actions) > before else None
        rows.append(arg_row(p, key, arg, action))
    return p_rows(p, rows)


def p_rows(p, rows):
    rows = tuple(rows)
    if rows not in p.arg_lists:
        p.arg_lists[rows] = p.counts['args']
        for r in rows: p.add('args', r)
    return p.arg_lists[rows], len(rows)


def arg_row(p, key, arg, action):
    name = type(arg).__name__
    kind = CLASSES.get(name)
    kind = p.s(name) + 16 if kind is None else kind
    model = getattr(arg, 'argument_model', None)
    extra = {k.lstrip('_'): v for k, v in vars(arg).items() if k not in SKIP and v is not None and plain(v)} if arg is not None and kind > 2 else {}
    if getattr(arg, '_UNDOCUMENTED', False): extra['undocumented'] = True
    if getattr(arg, 'no_paramfile', False): extra['no_paramfile'] = True
    else: extra.pop('no_paramfile', None)
    if action is None:
        # Never on a command line of its own, but present in the table.
        return (p.s(key), kind, p.ref(model) + 1 if model is not None else 0, 0, 0, 0, 99, 0, 0, 0, 0, p.s(arg.py_name), 0, 0)
    acts = type(action).__name__
    if action.nargs == 0: nargs = 4
    elif isinstance(action.nargs, int): nargs = 16 + action.nargs
    else: nargs = NARGS[action.nargs]
    default = action.default
    if default is argparse.SUPPRESS or default is None: default = 0
    else: default = p.value(default)
    kinds = {None: 0, str: 0, int: 1, float: 2, bool: 3}
    if action.const is not None and (acts == '_StoreConstAction' or nargs == NARGS['?']): extra['const'] = action.const
    option = action.option_strings[0] if action.option_strings else ''
    choices = [str(c) for c in action.choices] if action.choices and acts != 'CommandAction' else []
    return (p.s(key), kind, p.ref(model) + 1 if model is not None else 0,
            p.s(getattr(arg, '_serialized_name', None)), p.s(action.dest), nargs,
            ACTIONS.get(acts) if acts in ACTIONS else p.s(acts) + 16, kinds[action.type], int(bool(action.required)), default,
            p.sids(choices), p.s(arg.py_name), p.value(extra) if extra else 0, p.s(option))


# Endpoint rules as an expression pool: see `cli/rules.blood`.
def expr(p, v):
    if isinstance(v, str): return template(p, v)
    if isinstance(v, dict):
        if 'ref' in v: return p.node([4, p.s(v['ref'])])
        if 'fn' in v:
            args = [expr(p, a) for a in v['argv']]
            return p.node([5, p.s(v['fn']), p.s(v.get('assign', '')), len(args)] + args)
        out = [7, len(v)]
        for k, x in v.items(): out += [p.s(k), expr(p, x)]
        return p.node(out)
    if isinstance(v, list): return p.node([6, len(v)] + [expr(p, x) for x in v])
    return p.value(v)


def template(p, text):
    if '{' not in text: return p.value(text)
    parts, at = [], 0
    while at < len(text):
        i = text.find('{', at)
        if i < 0: parts.append(p.value(text[at:])); break
        if text[i:i + 2] == '{{' or text.startswith('{', i) and '}' not in text[i:]:
            raise ValueError(text)
        if i > at: parts.append(p.value(text[at:i]))
        j = text.index('}', i)
        name, _, path = text[i + 1:j].partition('#')
        node = p.node([4, p.s(name)])
        parts.append(p.node([5, p.s('getAttr'), 0, 2, node, p.value(path)]) if path else node)
        at = j + 1
    return parts[0] if len(parts) == 1 else p.node([1, len(parts)] + parts)


def rule(p, r):
    conds = [expr(p, c) for c in r.get('conditions', [])]
    head = [len(conds)] + conds
    if r['type'] == 'endpoint':
        e = r['endpoint']
        return p.node([20] + head + [expr(p, e['url']), literal(p, e.get('properties', {})), literal(p, e.get('headers', {}))])
    if r['type'] == 'error': return p.node([21] + head + [expr(p, r['error'])])
    rules = [rule(p, x) for x in r['rules']]
    return p.node([22] + head + [len(rules)] + rules)


def literal(p, v):
    """A value whose strings are templates but whose objects are only objects."""
    if isinstance(v, str): return template(p, v)
    if isinstance(v, list): return p.node([6, len(v)] + [literal(p, x) for x in v])
    if isinstance(v, dict) and 'ref' not in v and 'fn' not in v:
        out = [7, len(v)]
        for k, x in v.items(): out += [p.s(k), literal(p, x)]
        return p.node(out)
    if isinstance(v, dict): return expr(p, v)
    return p.value(v)


def ruleset(p, session, service):
    try: rules = session.get_component('data_loader').load_service_model(service, 'endpoint-rule-set-1')
    except Exception: return 0, 0
    params = [len(rules['parameters'])]
    for name, q in rules['parameters'].items():
        kind = {'string': 0, 'boolean': 1, 'stringarray': 2}[q['type'].lower()]
        params += [p.s(name), kind, p.s(q.get('builtIn', '')), p.value(q['default']) if 'default' in q else 0, int(q.get('required', False))]
    tops = [rule(p, r) for r in rules['rules']]
    return p.node(params), p.node([len(tops)] + tops)


def regions(session):
    data = session.get_component('data_loader').load_data('endpoints')
    return sorted({r for part in data['partitions'] for r in part['regions']} |
                  {r for part in data['partitions'] for s in part['services'].values() for r in s.get('endpoints', {})})


def legacy(p, session, model):
    """Where the old endpoint data changes a region: its name, and what it signs with."""
    resolver = session.get_component('endpoint_resolver')
    bridge = ClientEndpointBridge(resolver, {}, Config(), service_signing_name=model.metadata.get('signingName'),
                                  config_store=session.get_component('config_store'),
                                  service_signature_version=model.metadata.get('signatureVersion'))
    prefix = model.endpoint_prefix
    given = bridge.resolve(prefix, 'us-east-1', 'https://x.example')
    usual = given['signing_name']
    out, version = [], given['signature_version']
    for region in [None] + regions(session):
        try: e = bridge.resolve(prefix, region)
        except NoRegionError: continue
        row = [region or '', e['region_name'] or '', e['signing_region'] or '', e['signing_name'], e['signature_version']]
        if region is None or row != [region, region, region, usual, version]: out.append(row)
    # The client signs importexport with v4, whatever its model says (`_default_signer_to_sigv4`).
    if prefix == 'importexport':
        version = 'v4'
        out = [r for r in (r[:4] + ['v4'] for r in out) if not r[0] or r != [r[0]] * 3 + [usual, 'v4']]
    return out, version, usual


def exclusive(session, op):
    """The groups of `validate_mutually_exclusive_handler` for a command."""
    emitter = session.get_component('event_emitter')
    while hasattr(emitter, '_emitter'): emitter = emitter._emitter
    found = emitter._handlers.prefix_search(f'operation-args-parsed.{op._parent_name}.{op.name}')
    return [[list(g) for g in f.__closure__[0].cell_contents] for f in found
            if getattr(f, '__qualname__', '') == 'validate_mutually_exclusive_handler.<locals>._handler']


def operation(p, op, session):
    m = op._operation_model
    checksum = m.http_checksum or {}
    flags = (int(m.deprecated) | int(m.has_streaming_input) << 1 | int(m.has_streaming_output) << 2 |
             int(m.has_event_stream_output) << 3 | int(bool(m.unsigned_payload)) << 4 |
             int(bool(m.http_checksum_required)) << 5 | int(m.has_event_stream_input) << 6)
    paginator = 0
    try:
        config = session.get_paginator_model(m.service_model.service_name).get_paginator(m.name)
        paginator = p.value({k: v for k, v in config.items() if plain(v)})
    except (ValueError, UnknownServiceError): pass
    except Exception as e:
        if type(e).__name__ not in ('DataNotFoundError', 'UnknownServiceError'): raise
    ctx = {q.name: q.value for q in m.static_context_parameters}
    paths = {k: v['path'] for k, v in dict(m.operation_context_parameters).items()}
    for a in op.arg_table.values():
        if type(a).__name__ == 'PageArgument':
            for name in m.input_shape.members:
                if xform_name(name, '-') == a._name: a._shadows = name
        if type(a).__name__ == 'FlattenedArgument':
            a._into, a._listed, a._hydrates = a._container.argument_model.name, a._container.cli_type_name == 'list', a._hydrate is not None
    start, count = arg_list(p, op.arg_table)
    more = {}
    again = [s.metadata.get('error', {}).get('code') or s.name for s in m.error_shapes if s.metadata.get('retryable') is not None]
    if again: more['retry'] = again
    codes = [s.error_code for s in m.error_shapes]
    if codes: more['errors'] = codes
    slowed = [s.error_code for s in m.error_shapes if (s.metadata.get('retryable') or {}).get('throttling')]
    if slowed: more['throttled'] = slowed
    if m.endpoint_discovery is not None: more['discovery'] = bool(m.endpoint_discovery.get('required', False))
    if m.is_endpoint_discovery_operation: more['discovers'] = True
    if checksum: more['checksum'] = checksum
    groups = exclusive(session, op)
    if groups: more['exclusive'] = groups
    if m.request_compression: more['compression'] = m.request_compression
    endpoint = m.endpoint or {}
    return p.add('ops', (p.s(op.name), p.s(m.name), p.s(m.http.get('method', 'POST')), p.s(m.http.get('requestUri', '/')),
                         p.ref(m.input_shape) + 1 if m.input_shape is not None else 0,
                         p.ref(m.output_shape) + 1 if m.output_shape is not None else 0,
                         flags, p.s(m.resolved_auth_type), p.s(endpoint.get('hostPrefix', '')),
                         p.value(ctx) if ctx else 0, p.value(paths) if paths else 0,
                         p.value(more) if more else 0, paginator, start, count, 0))


def command(p, name, cmd, session):
    """The record of one command, whose own subcommands are records of a block after it."""
    if isinstance(cmd, LazyCommand): cmd = cmd._resolve()
    kind, op, start, count, rows = p.s(type(cmd).__name__), 0, 0, 0, []
    if isinstance(cmd, ServiceOperation):
        op = operation(p, cmd, session) + 1
        kind = 0 if type(cmd) is ServiceOperation else kind
        start, count = p.words['ops'][-3], p.words['ops'][-2]
        subs = cmd.subcommand_table
    elif isinstance(cmd, BasicCommand):
        subs = cmd.subcommand_table  # First: building it is when `sync` gets the last of its arguments.
        start, count = arg_list(p, cmd.arg_table)
        extra = {k.lstrip('_'): v for k, v in vars(cmd).items() if plain(v) and k.lower() in ('_waiter_name',)}
    elif isinstance(cmd, ServiceCommand): subs = {}
    else: raise TypeError(type(cmd))
    rows = [command(p, n, c, session) for n, c in subs.items() if n != 'help']
    at = p.counts['cmds']
    for r in rows: p.add('cmds', r)
    return (p.s(name), kind, op, start, count, at, len(rows))


def mime():
    """What `mimetypes.guess_type` knows, a rule a line: `S` for an ending that is short for another,
    `E` for one that is an encoding, and types with their endings."""
    import mimetypes
    mimetypes.init()
    ends = {}
    for ext, kind in mimetypes.types_map.items(): ends.setdefault(kind, []).append(ext)
    return '\n'.join(['S %s %s' % x for x in mimetypes.suffix_map.items()] + ['E %s' % x for x in mimetypes.encodings_map] +
                     [' '.join([k] + v) for k, v in ends.items()])


def shown(table):
    """The names of the operations that commands run."""
    for c in table.values():
        if isinstance(c, ServiceOperation): yield c._operation_model.name
        elif isinstance(getattr(c, 'subcommand_table', None), dict): yield from shown(c.subcommand_table)


def service(job):
    name = job
    driver = create_clidriver([])
    session = driver.session
    cmd = driver.subcommand_table[name]
    model = cmd.service_model
    p = Pack()
    p.main = model._shape_resolver
    rows = [command(p, n, c, session) for n, c in cmd.subcommand_table.items() if n != 'help']
    at = p.counts['cmds']
    for r in rows: p.add('cmds', r)
    # Those that no command shows are there for the commands made by hand.
    for n in sorted(set(model.operation_names) - set(shown(cmd.subcommand_table))): operation(p, ServiceOperation(xform_name(n, '-'), name, None, model.operation_model(n), session), session)
    waiters = {}
    try:
        try: w = session.get_waiter_model(model.service_name)
        except UnknownServiceError: raise LookupError
        for n in w.waiter_names:
            c = w.get_waiter(n)
            waiters[n] = {'operation': c.operation, 'delay': c.delay, 'maxAttempts': c.max_attempts,
                          'acceptors': [{'state': a.state, 'matcher': a.matcher, 'expected': a.expected,
                                         **({'argument': a.argument} if a.matcher.startswith('path') else {})} for a in c.acceptors]}
    except LookupError: pass
    md = model.metadata
    protocol = model.protocol
    if md.get('protocols'): protocol = next(q for q in PRIORITY_ORDERED_SUPPORTED_PROTOCOLS if q in model.protocols)
    params, rules = ruleset(p, session, model.service_name)
    odd, version, given = legacy(p, session, model)
    meta = {'name': name, 'service': model.service_name, 'prefix': model.endpoint_prefix, 'signingName': given,
            'id': model.service_id.hyphenize(), 'version': model.api_version, 'protocol': protocol,
            'jsonVersion': md.get('jsonVersion', ''), 'target': md.get('targetPrefix', ''),
            'auth': [a.split('#')[-1] for a in md.get('auth') or []], 'signature': version, 'compatible': 'awsQueryCompatible' in md, 'global': md.get('globalEndpoint', ''),
            'regions': odd, 'waiters': waiters, 'namespace': md.get('xmlNamespace', ''),
            'context': [q.name for q in model.client_context_parameters],
            'errors': {s.error_code: p.ref(s) + 1 for s in model.error_shapes if s.members}}
    if model.service_name == 's3': meta['mime'] = mime()
    p.words['meta'] = [p.value(meta), params, rules, at, len(rows)]
    return name, p.bytes()


def root():
    driver = create_clidriver([])
    session = driver.session
    p = Pack()
    parser = CLIArgParser(add_help=False, conflict_handler='resolve', usage=USAGE)
    services = [n for n, c in driver.subcommand_table.items() if type(c) is ServiceCommand]
    rows = []
    for n, c in driver.subcommand_table.items():
        rows.append((p.s(n), 0, services.index(n) + 1, 0, 0, 0, 0) if type(c) is ServiceCommand else command(p, n, c, session))
    at = p.counts['cmds']
    for r in rows: p.add('cmds', r)
    start, count = arg_list(p, driver.arg_table)
    version = argparse.Action(['--version'], 'version', nargs=0)
    rows = [p.words['args'][i * 14:i * 14 + 14] for i in range(start, start + count)]
    rows.append([p.s('version'), 3, 0, 0, p.s('version'), 4, 5, 0, 0, 0, 0, p.s('version'), 0, p.s('--version')])
    start, count = p_rows(p, [tuple(r) for r in rows])
    data = session.get_component('data_loader').load_data('partitions')
    parts = []
    for q in data['partitions']:
        # `^(us|eu)\-\w+\-\d+$` as the starts it allows; the rest is the same everywhere.
        rx = q['regionRegex']
        assert rx.startswith('^') and rx.endswith('\\-\\w+\\-\\d+$'), rx
        head = rx[1:-len('\\-\\w+\\-\\d+$')].replace('\\-', '-')
        before, _, group = head.partition('(')
        assert not group or group.endswith(')')
        starts = [before + g for g in group[:-1].split('|')] if group else [head]
        assert all(s.replace('-', '').isalnum() for s in starts), starts
        o = q['outputs']
        parts.append({'id': q['id'], 'starts': [s + '-' for s in starts], 'outputs': o,
                      'regions': [[r, {**o, **v}] if set(v) - {'description'} else [r] for r, v in q['regions'].items()]})
    import awscli, botocore.useragent
    options = list(session.get_data('cli')['options'])
    meta = {'options': options, 'version': awscli.__version__, 'partitions': parts, 'python': platform.python_version(), 'services': services,
            'topics': list(driver.create_help_command().subcommand_table), 'sso_regions': driver.session.get_available_regions('sso-oidc')}
    p.words['meta'] = [p.value(meta), 0, 0, at, len(driver.subcommand_table), start, count]
    return services, p.bytes()


def main():
    out, only = sys.argv[1], sys.argv[2:]
    os.makedirs(out, exist_ok=True)
    services, top = root()
    open(f'{out}/_root.pack', 'wb').write(top)
    from awscli.customizations.sso import utils
    open(f'{out}/_login.html', 'wb').write(open(os.path.join(os.path.dirname(utils.__file__), 'index.html'), 'rb').read())
    todo = only or services
    with multiprocessing.Pool(min(24, len(todo))) as pool:
        total = 0
        for name, data in pool.imap_unordered(service, todo, chunksize=1):
            open(f'{out}/{name}.pack', 'wb').write(data)
            total += len(data)
    json.dump(services, open(f'{out}/_services.json', 'w'))
    print(len(todo), 'services', total, 'bytes; top level', len(top))


if __name__ == '__main__': main()
