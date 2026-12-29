"""The packs by column, which compress better: `cli/columns.blood` puts them back.

A mask for each section goes after the header, whose bit C says that the column C is of differences.
A column is its lowest bytes, then those above them.
"""
import array, sys, zlib
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from pack import SECTIONS

WIDTHS = {'shapes': 12, 'refs': 10, 'members': 3, 'ops': 16, 'args': 14, 'waiters': 1, 'cmds': 7, 'meta': 1, 'pool': 1}
HEAD = 4 + 2 * len(SECTIONS)
MASK = 0xffffffff


def planes(column):
    b = column.tobytes()
    return b''.join(b[i::4] for i in range(4))


def steps(column):
    """The difference of each from the one before, with its sign as the lowest bit."""
    out, last = array.array('I'), 0
    for x in column:
        d = (x - last) & MASK; last = x
        out.append((d << 1 ^ (MASK if d >> 31 else 0)) & MASK)
    return out


def by_column(pack):
    assert sys.byteorder == 'little'
    head = array.array('I', pack[:HEAD * 4])
    ends, text = head[2], head[3]
    words = array.array('I', pack[:text])
    masks, body = array.array('I'), bytearray()
    limits = [head[5 + 2 * i] for i in range(len(SECTIONS))] + [ends]
    for i, name in enumerate(SECTIONS):
        own, width, mask = words[limits[i]:limits[i + 1]], WIDTHS[name], 0
        assert len(own) % width == 0, name
        for c in range(width):
            plain, moved = planes(own[c::width]), planes(steps(own[c::width]))
            if len(zlib.compress(moved, 6)) < len(zlib.compress(plain, 6)): mask |= 1 << c; plain = moved
            body += plain
        masks.append(mask)
    return head.tobytes() + masks.tobytes() + bytes(body) + planes(steps(words[ends:text // 4])) + pack[text:]


if __name__ == '__main__':
    import multiprocessing, os
    def job(x): open(x[1], 'wb').write(by_column(open(x[0], 'rb').read()))
    jobs = [(f'{sys.argv[1]}/{n}', f'{sys.argv[2]}/{n}') for n in os.listdir(sys.argv[1]) if n.endswith('.pack') and n[0] != '_']
    with multiprocessing.Pool(14) as p: p.map(job, sorted(jobs, key=lambda j: -os.path.getsize(j[0])), chunksize=1)
