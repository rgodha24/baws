"""The table format, written here and read by `cli/table.blood`.

A pack is little-endian u32 words: a header, fixed-width records, and a pool of variable-length
nodes, with a string pool behind them. String 0 is "" and stands for "not there" where a field is
optional. References to refs, operations and pool nodes are plus one where they are optional.
"""
import json
import struct

MAGIC = 0x53574142  # "BAWS"

TYPES = {'structure': 1, 'list': 2, 'map': 3, 'string': 4, 'integer': 5, 'long': 6, 'float': 7,
         'double': 8, 'boolean': 9, 'timestamp': 10, 'blob': 11, 'character': 4, 'bigdecimal': 8}

# Shape flags.
DOCUMENT, UNION, EXCEPTION, HAS_MIN, SENSITIVE = 1, 2, 4, 8, 16
# Ref flags.
REF_FLAGS = {'flattened': 1, 'xmlAttribute': 2, 'streaming': 4, 'jsonvalue': 8, 'hostLabel': 16,
             'idempotencyToken': 32, 'eventstream': 64, 'event': 128, 'eventpayload': 256,
             'eventheader': 512}
HAS_NAME, HAS_QUERY_NAME = 1024, 2048
LOCATIONS = {None: 0, 'uri': 1, 'querystring': 2, 'header': 3, 'headers': 4, 'statusCode': 5}
TIME_FORMATS = {None: 0, 'iso8601': 1, 'unixtimestamp': 2, 'rfc822': 3}

SECTIONS = ['shapes', 'refs', 'members', 'ops', 'args', 'waiters', 'cmds', 'meta', 'pool']


class Pack:
    def __init__(self):
        self.strings = {'': 0}
        self.words = {s: [] for s in SECTIONS}
        self.counts = {s: 0 for s in SECTIONS}
        self.words['pool'].append(0)
        self.pool_seen = {}
        self.shape_ids, self.ref_ids, self.arg_lists = {}, {}, {}
        self.main, self.kept = None, []

    def s(self, text):
        if text is None:
            return 0
        assert isinstance(text, str), text
        return self.strings.setdefault(text, len(self.strings))

    def add(self, section, record):
        i = self.counts[section]
        self.words[section].extend(record)
        self.counts[section] = i + 1
        return i

    def node(self, words):
        """A node of the pool, once for each distinct content. Its place is never 0."""
        key = tuple(words)
        at = self.pool_seen.get(key)
        if at is None:
            at = self.pool_seen[key] = len(self.words['pool'])
            self.words['pool'].extend(key)
        return at

    def sids(self, texts):
        return self.node([len(texts)] + [self.s(t) for t in texts]) if texts else 0

    # Values as JSON has them: static parameters, defaults, a waiter's expectations.
    def value(self, v):
        if v is None:
            return self.node([8])
        if isinstance(v, bool):
            return self.node([2, int(v)])
        if isinstance(v, int):
            return self.node([3, v & 0xffffffff])
        if isinstance(v, str):
            return self.node([0, self.s(v)])
        if isinstance(v, (list, tuple)):
            return self.node([6, len(v)] + [self.value(x) for x in v])
        if isinstance(v, dict):
            out = [7, len(v)]
            for k, x in v.items():
                out += [self.s(k), self.value(x)]
            return self.node(out)
        if type(v) is object: return self.node([9])  # a sentinel: neither given nor absent
        raise TypeError(repr(v))

    def is_own(self, shape):
        if self.main is None: return True
        if shape._shape_resolver is self.main: return False
        try: usual = self.main.get_shape_by_name(shape.name)
        except Exception: return True
        if usual._shape_model != shape._shape_model: return True
        return shape.type_name == 'structure' and list(usual.members) != list(shape.members)

    # Shapes, as botocore resolves them.
    def shape(self, shape):
        # A model that a customization cut or wrote itself has names that others have too.
        own = self.is_own(shape)
        key = (id(shape._shape_resolver), id(shape._shape_model), shape.name) if own else shape.name
        if own: self.kept.append(shape)
        known = self.shape_ids.get(key)
        if known is not None:
            return known
        i = self.counts['shapes']
        self.shape_ids[key] = i
        at = len(self.words['shapes'])
        self.add('shapes', [0] * 12)
        model = shape._shape_model
        flags, low, high = 0, 0, 0
        if model.get('document'): flags |= DOCUMENT
        if model.get('union'): flags |= UNION
        if model.get('exception'): flags |= EXCEPTION
        if model.get('sensitive'): flags |= SENSITIVE
        least = shape.metadata.get('min')
        if least is not None:
            flags |= HAS_MIN
            least = int(least) & 0xffffffffffffffff
            low, high = least & 0xffffffff, least >> 32
        start = count = a = b = payload = 0
        kind = shape.type_name
        if kind == 'structure':
            required = set(shape.metadata.get('required', []))
            rows = [(name, m) for name, m in shape.members.items()]
            made = [(self.s(name), self.ref(m), int(name in required)) for name, m in rows]
            start, count = self.counts['members'], len(made)
            for r in made:
                self.add('members', r)
            payload = self.s(shape.serialization.get('payload', ''))
            # The order required members are reported in is the model's, not that of the members.
            order = shape.metadata.get('required', [])
            a = self.sids(order)
        elif kind == 'list':
            a = self.ref(shape.member)
        elif kind == 'map':
            a, b = self.ref(shape.key), self.ref(shape.value)
        enum = self.sids(list(getattr(shape, 'enum', None) or []))
        self.words['shapes'][at:at + 12] = [
            self.s(shape.name), TYPES.get(kind, 0), flags, low, high, start, count, a, b, payload, enum, 0]
        return i

    def ref(self, shape):
        base = self.shape(shape)
        ser, meta = shape.serialization, shape.metadata
        flags = 0
        for name, bit in REF_FLAGS.items():
            if ser.get(name) or meta.get(name): flags |= bit
        if 'name' in ser: flags |= HAS_NAME
        if 'queryName' in ser: flags |= HAS_QUERY_NAME
        ns = ser.get('xmlNamespace') or {}
        if isinstance(ns, str): ns = {'uri': ns}
        context = shape.metadata.get('contextParam') or {}
        fmt = ser.get('timestampFormat')
        record = (base, self.s(ser.get('name', '')), LOCATIONS[ser.get('location')],
                  TIME_FORMATS[fmt.lower() if fmt else None], self.s(ser.get('queryName', '')), flags,
                  self.s(ns.get('uri', '')), self.s(ns.get('prefix', '')), self.s(ser.get('resultWrapper', '')),
                  self.s(context.get('name', '')))
        known = self.ref_ids.get(record)
        if known is None:
            known = self.ref_ids[record] = self.add('refs', record)
        return known

    def bytes(self):
        header, body = [MAGIC, len(self.strings), 0, 0], []
        at = 4 + 2 * len(SECTIONS)
        for name in SECTIONS:
            header += [self.counts[name] or len(self.words[name]), at]
            body += self.words[name]
            at += len(self.words[name])
        # Strings: each one's end, then the text.
        ends, text = [], bytearray()
        for s in self.strings:
            text += s.encode('utf-8')
            ends.append(len(text))
        header[2], header[3] = at, (at + len(ends)) * 4
        return struct.pack(f'<{len(header) + len(body) + len(ends)}I', *header, *body, *ends) + bytes(text)
