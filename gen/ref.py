"""Finds the reference AWS CLI on this machine and makes its Python package importable.

Run scripts here with `gen/py SCRIPT`, which picks the interpreter the CLI itself uses."""
import os, re, shutil, sys

def wrapped():
    aws = os.path.realpath(os.environ.get('AWS_REF') or shutil.which('aws'))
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
