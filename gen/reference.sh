#!/usr/bin/env bash
# Installs the reference, Amazon's own source archive, into out/ref-VERSION, and prints the path of its `aws`. Needs uv.
set -eu
cd "$(dirname "$0")/.."
version=2.44.10 sum=ce74598c9fe02cf62b729f3de5d74e493fedf15a5385b1ae2b1a12d69d381b4c
# What `aws --version` of Amazon's installer says.
python=3.14.11
dir=$PWD/out/ref-$version
if [ ! -x "$dir/bin/aws" ]; then
    work=$(mktemp -d); trap 'rm -rf -- "$work"' EXIT
    {
        curl -fsSL -o "$work/src.tar.gz" "https://awscli.amazonaws.com/awscli-$version.tar.gz"
        echo "$sum  $work/src.tar.gz" | sha256sum -c - 2> /dev/null || [ "$(shasum -a 256 "$work/src.tar.gz" | cut -d' ' -f1)" = $sum ]
        tar xzf "$work/src.tar.gz" -C "$work"
        uv venv -q --python 3.14 "$dir"
        uv pip install -q --python "$dir/bin/python" "$work/awscli-$version" pyte==0.8.2
    } >&2
fi
site=$(echo "$dir"/lib/python3.*/site-packages)
# It calls itself what the installed program does.
echo '{"distribution_source": "exe"}' > "$site/awscli/data/metadata.json"
echo "import platform; platform.python_version = lambda: '$python'" > "$site/sitecustomize.py"
echo "$dir/bin/aws"
