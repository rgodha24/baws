#!/usr/bin/env bash
# Packs the binaries in out/release, each with the licenses that have to go with it, and writes their sums.
set -e
cd "$(dirname "$0")/../out/release"
rm -f ./*.tar.gz SHA256SUMS
for b in baws-linux-x64 baws-linux-arm64 baws-macos-arm64; do
    d=$(mktemp -d); cp "$b" "$d/baws"; chmod 755 "$d/baws"; cp -r ../../LICENSE ../../NOTICE ../../licenses "$d/"
    tar --owner=0 --group=0 --sort=name -czf "$b.tar.gz" -C "$d" baws LICENSE NOTICE licenses; rm -r "$d"
done
sha256sum ./*.tar.gz | sed 's|\./||' | tee SHA256SUMS
