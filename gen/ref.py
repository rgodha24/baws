"""Finds the reference AWS CLI on this machine and makes its Python package importable.

Run scripts here with `gen/py SCRIPT`, which picks the interpreter the CLI itself uses."""
import glob, os, re, subprocess, sys

def find():
    """AWS_REF, or else what `reference.sh` makes. An `aws` on PATH may be another version, or baws under that name."""
    if os.environ.get('AWS_REF'): return os.environ['AWS_REF']
    here = os.path.dirname(os.path.abspath(__file__))
    made = glob.glob(os.path.join(here, '..', 'out', 'ref-*', 'bin', 'aws'))
    if len(made) == 1: return made[0]
    return subprocess.run([os.path.join(here, 'reference.sh')], check=True, stdout=subprocess.PIPE, text=True).stdout.strip()

def wrapped():
    aws = os.path.realpath(find())
    inner = os.path.join(os.path.dirname(aws), '.aws-wrapped')
    return inner if os.path.exists(inner) else aws

def groff():
    """The groff that lays out the pages: what most systems have is this version, which flake.nix pins."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.environ.get('GROFF') or subprocess.run(['nix', 'build', '--no-link', '--print-out-paths', root + '#groff'], check=True, stdout=subprocess.PIPE, text=True).stdout.split()[0]

def setup():
    import importlib.util, site, functools
    # Where it is installed with pip, there is nothing to look for.
    if not importlib.util.find_spec('awscli'):
        text = open(wrapped()).read()
        paths = re.findall(r"'(/nix/store/[^']+site-packages)'", text)
        functools.reduce(lambda k, p: site.addsitedir(p, k), paths, site._init_pathinfo())
    # The CLI's own botocore, not the separate one its wrapper also lists.
    os.environ.setdefault('AWS_CONFIG_FILE', '/dev/null')
    os.environ.setdefault('AWS_SHARED_CREDENTIALS_FILE', '/dev/null')
    os.environ.setdefault('AWS_EC2_METADATA_DISABLED', 'true')

if __name__ == '__main__':
    print(open(wrapped()).readline()[2:].strip())
