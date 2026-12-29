#!/usr/bin/env bash
# Builds the static Linux binaries on an Ubuntu box: `tesser exec -- bash release/linux.sh`, then
# `tesser pull` out/release. They need no libc and no particular CPU beyond x86-64 or ARMv8.
set -e
cd "$(dirname "$0")/.."
[ -e .toolchain ] || ln -s ~/.toolchain .toolchain
tools="musl-dev clang lld gcc-aarch64-linux-gnu"
dpkg -s $tools > /dev/null 2>&1 || sudo DEBIAN_FRONTEND=noninteractive apt-get install -yqq $tools > /dev/null 2>&1
# The usual linker knows this machine only; lld knows both.
mkdir -p ~/cc; printf '#!/bin/sh\nexec /usr/bin/clang -fuse-ld=lld "$@"\n' > ~/cc/clang; chmod +x ~/cc/clang
export BLOOD_CC=$HOME/cc/clang
. ./env.sh
[ -e ~/.blood-fetched ] || { blood pkg fetch && touch ~/.blood-fetched; }
if [ ! -e ~/musl-arm64 ]; then
    v=$(dpkg-query -W -f '${Version}' musl-dev); t=$(mktemp -d)
    curl -fsSL "http://ports.ubuntu.com/pool/universe/m/musl/musl-dev_${v}_arm64.deb" -o "$t/musl.deb"
    # ports.ubuntu.com has no HTTPS; the package index that apt checks the signature of has the sum.
    curl -fsSL "http://ports.ubuntu.com/dists/$(. /etc/os-release; echo "$VERSION_CODENAME")/InRelease" -o "$t/InRelease"
    gpgv --keyring /usr/share/keyrings/ubuntu-archive-keyring.gpg "$t/InRelease" 2> "$t/gpg" || { cat "$t/gpg"; exit 1; }
    curl -fsSL "http://ports.ubuntu.com/dists/$(. /etc/os-release; echo "$VERSION_CODENAME")/universe/binary-arm64/Packages.gz" -o "$t/Packages.gz"
    grep -q "$(sha256sum < "$t/Packages.gz" | cut -d' ' -f1) .* universe/binary-arm64/Packages.gz" "$t/InRelease"
    gzip -dc "$t/Packages.gz" | grep -q "^SHA256: $(sha256sum < "$t/musl.deb" | cut -d' ' -f1)$"
    dpkg -x "$t/musl.deb" "$t/root"; mv "$t/root" ~/musl-arm64
fi
mkdir -p out/release
export BLOOD_CPU=generic
blood build cli --release --opt z --target x86_64-unknown-linux-musl -o out/release/baws-linux-x64
BLOOD_MUSL_SYSROOT=~/musl-arm64 blood build cli --release --opt z --target aarch64-unknown-linux-musl -o out/release/baws-linux-arm64
file out/release/*
