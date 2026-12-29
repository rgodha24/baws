"""Writes `aws.help`: every help page of the reference CLI, as it hands them to the pager.

Their width is fixed and nothing of the user's machine gets into them, so all can be made beforehand.
A page is made by running the reference, with its own docutils and groff. It is kept as the rows of `fill.py`, once those are seen to give back the very same bytes.

    gen/py gen/help.py WORK_DIR FILE [SERVICE...]

Then `embed.py` puts the file into `cli/data`.
"""
import collections, io, multiprocessing, os, pickle, re, struct, subprocess, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fill, ref
from embed import embed
ref.setup()

import awscli.help
from awscli.clidriver import create_clidriver, ServiceCommand

GROFF = ref.groff()
TMAC = GROFF + '/share/groff/' + GROFF.rsplit('-', 1)[1] + '/tmac'
os.environ['PATH'] += ':' + GROFF + '/bin'
ZSTD = [os.environ.get('ZSTD', 'zstd'), '-q', '-f']
SHARED = 262144  # the size of the dictionary of the texts
# How many jobs a service with long pages is cut into.
PARTS = {'quicksight': 60, 'ec2': 50, 'wafv2': 24, 'sagemaker': 24, 'mediaconvert': 16, 'fsx': 16, 'securityhub': 16, 'lexv2-models': 16,
         'iot': 12, 'ssm': 12, 'glue': 12, 'connect': 12, 'rds': 12, 'bedrock-agent': 12}
TOPICS = 'help'
driver = hyphens = None


def start():
    global driver, hyphens
    driver, hyphens = create_clidriver([]), fill.Hyphens(TMAC)


def groff(man, *options):
    return subprocess.run([GROFF + '/bin/groff', '-m', 'man', '-T', 'ascii', *options], input=man, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode('latin1')


def walk(path, cmd):
    yield path
    subs = cmd._get_command_table() if isinstance(cmd, ServiceCommand) else cmd.subcommand_table
    for n, c in subs.items():
        if n != 'help': yield from walk(path + [n], c)


def paths(service):
    """What is typed before `help` for each page of a service; of the top level, the topic."""
    if service == TOPICS: return [[]] + [[n] for n in driver.create_help_command().subcommand_table]
    return list(walk([], driver.subcommand_table[service]))


def ask(words):
    """The man page the reference writes for a command line, the page it hands to the pager, and what it warns of."""
    seen, errors = {}, io.StringIO()
    make = awscli.help.publish_string
    def publish(*a, **k): seen['man'] = make(*a, **k); return seen['man']
    awscli.help.publish_string = publish
    awscli.help.PosixHelpRenderer._send_output_to_pager = lambda self, text: seen.update(page=text.decode('latin1'))
    sys.stderr = errors
    driver.main(words)
    return seen['man'], seen['page'], errors.getvalue()


def alone(f, *args):
    """What `f` returns in a process of its own: a page changes what the reference knows for the next."""
    r, w = os.pipe()
    child = os.fork()
    if child == 0:
        try:
            with open(w, 'wb') as out: pickle.dump(f(*args), out)
        finally: os._exit(0)
    os.close(w)
    with open(r, 'rb') as f: got = pickle.load(f)
    os.waitpid(child, 0)
    return got


def job(work):
    service, part, of, mine = work
    pages = []
    if service != TOPICS and hasattr(driver.subcommand_table[service], 'service_model'): driver.subcommand_table[service].service_model  # Read once, not in every fork.
    for path in mine:
        man, text, warned = alone(ask, ['help'] + path if service == TOPICS else [service] + path + ['help'])
        real = text.split('\n')
        wide = fill.with_hyphens(groff(man, '-rLL=100000n'), groff(man.replace(b'\\-', b'~'), '-rLL=100000n')).split('\n')
        title = re.sub(r'\x1b\[\d+m', '', real[-2]).strip()[:-2]
        rows = fill.rows(wide[1:-2], real[1:-2], hyphens)
        assert fill.page(title, rows, hyphens) == text, (service, path)
        pages.append((' '.join(path), title, rows, zlib.crc32(text.encode('latin1')), len(text), warned))
    return service, part, pages


def number(n):
    out = bytearray()
    while n > 127: out.append(n & 127 | 128); n >>= 7
    out.append(n)
    return bytes(out)


def pack(work):
    """A service's texts, and its pages: flags, steps of the indent and texts of all rows.

    A text is given by 0 for one not seen before, 1 for the one that came after the last text the last
    time, or else its number and 2. The texts many services share have the first numbers."""
    path, common = work
    pages = pickle.load(open(path + '.rows', 'rb'))
    ids, after = dict(common), {}
    texts, flags, steps, refs = [], bytearray(), bytearray(), bytearray()
    for _, _, rows, *_ in pages:
        last, indent = -1, 0
        for flag, k, text in rows:
            flags.append(flag); steps.append(k - indent & 255); indent = k
            i = ids.get(text)
            if i is None: i = ids[text] = len(ids); texts.append(text); refs.append(0)
            else: refs += number(1 if after.get(last) == i else i + 2)
            after[last] = i; last = i
        flags.append(255)
    names = []
    for name, title, _, _, _, warned in pages:
        usual = title == (name.split(' ')[-1] or os.path.basename(path)).upper()
        names.append('\t'.join([name] + ([] if usual and not warned else ['' if usual else title, warned.replace('\n', '\x06')])))
    open(path + '.texts', 'wb').write('\n'.join([str(len(pages))] + names + texts).encode('latin1'))
    open(path + '.pages', 'wb').write(struct.pack('<II', len(flags), len(steps)) + flags + steps + refs)


def squeeze(work):
    path, shared = work
    subprocess.run(ZSTD + ['--ultra', '-22', '--single-thread', '--no-check', *(['-D', shared] if shared else []), path, '-o', path + '.z'], check=True)
    return open(path + '.z', 'rb').read(), os.path.getsize(path)


def patterns():
    """The hyphenation patterns, and the words that have none."""
    lines = [''.join((str(d) if d else '') + c for d, c in zip(p, w + ' ')).strip() for w, p in hyphens.patterns.items()]
    words = ['='.join(w[a:b] for a, b in zip([0] + sorted(at), sorted(at) + [None])) for w, at in hyphens.words.items()]
    return '\n'.join([' '.join(lines), ' '.join(words)])


def main():
    work_dir, out, only = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(work_dir, exist_ok=True)
    start()
    names = only or [TOPICS] + sorted(driver.subcommand_table)
    sums, count, size, texts, work = {}, 0, 0, collections.Counter(), []

    def tally(service, whole):
        nonlocal count, size
        texts.update({r[2] for p in whole for r in p[2]})
        sums[service] = [(p[0], p[3], p[5]) for p in whole]
        count += len(whole); size += sum(p[4] for p in whole)

    got, whole = {}, {}
    for n in names:
        # KEEP=1 goes on from the services that an earlier run finished, here or on another machine.
        if os.environ.get('KEEP') and os.path.exists(f'{work_dir}/{n}.rows'):
            tally(n, pickle.load(open(f'{work_dir}/{n}.rows', 'rb')))
            continue
        mine = paths(n)
        k = max(1, min(60, len(mine) // 12), PARTS.get(n, 1))
        work += [(n, i, k, mine[i::k]) for i in range(k)]
        got[n] = [None] * k
    work.sort(key=lambda w: -PARTS.get(w[0], 0) - len(w[3]) / 100)
    with multiprocessing.get_context('spawn').Pool(int(os.environ.get('JOBS') or min(30, os.cpu_count())), start) as pool:
        for service, part, pages in pool.imap_unordered(job, work):
            got[service][part] = pages
            if None in got[service]: continue
            whole = got.pop(service)
            whole = [whole[i % len(whole)][i // len(whole)] for i in range(sum(map(len, whole)))]
            pickle.dump(whole, open(f'{work_dir}/{service}.rows', 'wb'))
            tally(service, whole)
    if os.environ.get('ROWS'): return print(f'{count} help pages of {size} bytes')
    common = sorted(t for t, n in texts.items() if n > 2)
    files, dictionary = [f'{work_dir}/{n}' for n in names], f'{work_dir}/_dictionary'
    with multiprocessing.Pool(8) as pool:
        ids = {t: i for i, t in enumerate(common)}
        pool.map(pack, [(p, ids) for p in files], chunksize=4)
        subprocess.run(ZSTD + ['--train', f'--maxdict={SHARED}', '-T8', *[p + '.texts' for p in files], '-o', dictionary], check=True, stderr=subprocess.DEVNULL)
        body, index = bytearray(), []
        for i, (z, n) in enumerate(pool.imap(squeeze, [(p + end, s) for p in files for end, s in (('.texts', dictionary), ('.pages', None))], chunksize=1)):
            if i % 2 == 0: index += [names[i // 2], len(body)]
            index += [len(z), n]
            body += z
        index = [' '.join(map(str, index[i:i + 6])) for i in range(0, len(index), 6)]
        open(f'{work_dir}/_index', 'w').write('\n'.join(index))
        open(f'{work_dir}/_common', 'wb').write('\n'.join([patterns()] + common).encode('latin1'))
        head = pool.map(squeeze, [(f'{work_dir}/{n}', None) for n in ('_index', '_common', '_dictionary')])
    with open(out, 'wb') as f:
        f.write(b'aws.help' + struct.pack('<6I', *[x for z, n in head for x in (len(z), n)]) + b''.join(z for z, _ in head) + body)
    pickle.dump(sums, open(f'{work_dir}/_sums', 'wb'))
    embed(out, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cli', 'data'))
    print(f'{count} help pages of {size} bytes in {os.path.getsize(out)}: {sum(len(z) for z, _ in head)} shared, {len(body)} of services')


if __name__ == '__main__': main()
