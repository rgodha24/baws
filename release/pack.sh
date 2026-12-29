#!/usr/bin/env bash
# Packs the binaries in out/release, each with the licenses that have to go with it, and writes their sums.
# flake.nix reads release/latest.json: push it once the release is public.
set -e
cd "$(dirname "$0")/../out/release"
rm -f ./*.tar.gz SHA256SUMS
for b in baws-linux-x64 baws-linux-arm64 baws-macos-arm64; do
    d=$(mktemp -d); cp "$b" "$d/baws"; chmod 755 "$d/baws"; cp -r ../../LICENSE ../../NOTICE ../../licenses "$d/"
    tar --owner=0 --group=0 --sort=name -czf "$b.tar.gz" -C "$d" baws LICENSE NOTICE licenses; rm -r "$d"
done
sha256sum ./*.tar.gz | sed 's|\./||' | tee SHA256SUMS
version=$(sed -n 's/^ *version: "\(.*\)"$/\1/p' ../../cli/package.blood)
awk -v v="$version" 'BEGIN { printf "{\n  \"version\": \"%s\",\n  \"sha256\": {", v } { printf "%s\n    \"%s\": \"%s\"", s, $2, $1; s = "," } END { print "\n  }\n}" }' SHA256SUMS > ../../release/latest.json
