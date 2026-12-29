"""Finds the reference AWS CLI on this machine and makes its Python package importable.

Run scripts here with `gen/py SCRIPT`, which picks the interpreter the CLI itself uses."""
import os, re, shutil, subprocess, sys

def find():
    """AWS_REF, or `aws` where that is the Python program and not baws under its name, or else the one flake.nix pins."""
    aws = os.environ.get('AWS_REF') or shutil.which('aws')
    if aws and open(aws, 'rb').read(2) == b'#!': return aws
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    link = root + '/out/reference'
    if not os.path.exists(link): subprocess.run(['nix', 'build', root + '#reference', '--out-link', link], check=True)
    return link + '/bin/aws'

def wrapped():
    aws = os.path.realpath(find())
    inner = os.path.join(os.path.dirname(aws), '.aws-wrapped')
    return inner if os.path.exists(inner) else aws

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
