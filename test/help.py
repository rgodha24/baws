"""Every help page of baws against those of the reference.

The generator keeps a checksum of each page the reference made, and this compares what the program
prints with it. By default it also runs the reference itself for some pages and for odd command lines.

    gen/py test/help.py WORK_DIR_OF_THE_GENERATOR [--reference N]
"""
import concurrent.futures, os, pickle, random, re, shutil, subprocess, sys, tempfile, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/../gen')
import ref

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OURS, REF = os.environ.get('OURS', ROOT + '/out/baws'), ref.find()
HOME = tempfile.mkdtemp(prefix='help-', dir='/var/tmp')
CAT, LESS = shutil.which('cat'), os.path.dirname(shutil.which('less') or '/')
ENV = {'HOME': HOME, 'BAWS_FALLBACK': 'off', 'PATH': os.path.dirname(CAT) + ':' + os.path.dirname(shutil.which('sh')), 'PAGER': 'cat', 'AWS_EC2_METADATA_DISABLED': 'true'}
ODD = '''help topics|help config-vars|help s3-faq extra|help nope|help help|help topics --region x|--region x help|--output nope help|--bad help|s3 help cp|s3 help help|s3 help nope|s3 cp help help|s3 cp help x|s3 cp x help|ec2 help describe-instances
ec2 help nope|ec2 help --bad|ec2 describe-instances help help|ec2 describe-instances help x|ec2 describe-instances --bad help|ec2 describe-instances --instance-ids help|ec2 describe-instances --dry-run help|ec2 wait help|ec2 wait help x|ec2 wait instance-running help
ec2 wait instance-running help x|ec2 nope help|nope help|configure help|configure sso help|configure list help|configure list help x|sts get-caller-identity help --profile nope|s3 ls help --profile nope|s3 help --profile nope|ec2 help --profile nope|help --profile nope
emr ssh help|deploy push help|ssm start-session help|dynamodb wizard help|dynamodb wizard new-table help|lambda create-function help --function-name x|logs tail help|s3api get-object help|s3api get-object help out|s3api get-object --bucket b help|ecs deploy help|sso login help --no-browser|sso help login
help --version|--version help|s3 --version help|ec2 describe-instances help --query [|s3 help --endpoint-url x|help --debug-not|help s3|help ec2 describe-instances|configservice help|s3 --help|--help|ec2 describe-instances --help|-h|iam help --color off|rds help --output text'''
ENVS = [{'MANPAGER': 'cat -n'}, {'MANPAGER': 'nothing-here'}, {'MANPAGER': ''}, {'MANPAGER': "sh -c 'tr a-z A-Z'"}, {'MANPAGER': "cat 'x"}, {'PAGER': '/no/such'}, {'PAGER': CAT}, {'PAGER': 'cat;echo no'}, {'PATH': '/nonexistent'},
        {'AWS_PAGER': 'nothing'}, {'AWS_PROFILE': 'nope'}, {'AWS_CLI_AUTO_PROMPT': 'on'}, {'AWS_CONFIG_FILE': '/dev/null', 'AWS_DEFAULT_OUTPUT': 'nope'}, {'PAGER': 'false'}, {'PAGER': 'cat -'}, {'LANG': 'de_DE.UTF-8', 'COLUMNS': '200'}]


def run(program, words, env=None):
    p = subprocess.run([program, *words], env={**ENV, **(env or {})}, capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    return p.returncode, p.stdout, p.stderr


def page(job):
    words, (crc, warned) = job
    code, out, err = run(OURS, words)
    return code == 0 and err == warned and zlib.crc32(out) == crc


def both(job):
    words, env = job
    # Only the reference needs groff.
    path = {'PATH': ENV['PATH'] + ':' + ref.groff() + '/bin'}
    if env and env.get('PATH'): theirs, ours = run(REF, words, {**env, **path, 'PAGER': 'nothing-here'}), run(OURS, words, env)
    else: theirs, ours = run(REF, words, {**(env or {}), **path}), run(OURS, words, env)
    return theirs, ours


def main():
    sums = pickle.load(open(sys.argv[1] + '/_sums', 'rb'))
    jobs = [((path.split() if s == 'help' else [s] + path.split()) + ['help'] if s != 'help' else ['help'] + path.split(), (crc, warned.encode())) for s, pages in sums.items() for path, crc, warned in pages]
    with concurrent.futures.ThreadPoolExecutor(24) as pool:
        bad = [' '.join(j[0]) for j, ok in zip(jobs, pool.map(page, jobs)) if not ok]
        print(f'pages: {len(jobs) - len(bad)} of {len(jobs)} the same'); print(*bad[:10], sep='\n', end='\n' if bad else '')
        some = [(j[0], None) for j in random.Random(int(os.environ.get('SEED', 1))).sample(jobs, int(sys.argv[sys.argv.index('--reference') + 1]) if '--reference' in sys.argv else 60)]
        odd = [(x.split(), None) for x in re.split(r'[|\n]', ODD)] + [(w, e) for e in ENVS for w in (['help'], ['s3', 'ls', 'help'])]
        for name, jobs in (('live', some), ('odd', odd)):
            bad = [(j, r) for j, r in zip(jobs, pool.map(both, jobs)) if r[0] != r[1]]
            print(f'{name}: {len(jobs) - len(bad)} of {len(jobs)} the same')
            for (words, env), (a, b) in bad[:30]: print(' '.join(words), env or '', *(f'\n  {n} {r[0]} {len(r[1])} {r[1][:80]!r} {r[2][-300:]!r}' for n, r in (('ref ', a), ('ours', b))))
    shutil.rmtree(HOME)


if __name__ == '__main__': main()
