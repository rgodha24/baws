#!/usr/bin/env bash
# Generates every table of the CLI from the reference: a few seconds.
set -e
cd "$(dirname "$0")/.."
. ./env.sh
export ZSTD=${ZSTD:-$(command -v zstd || echo "$(nix build --no-link --print-out-paths nixpkgs#zstd.bin)/bin/zstd")}
rm -rf out/packs; mkdir -p out/packs
gen/py gen/gen.py out/packs
gen/py gen/emit.py out/packs cli/data
