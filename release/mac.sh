#!/usr/bin/env bash
# Builds the Mac binary, on a Mac with Apple silicon that has Blood 0.0.25 on its PATH and Xcode's command line tools.
set -e
cd "$(dirname "$0")/.."
mkdir -p out/release
blood pkg fetch
blood build cli --release --opt z -o out/release/baws-macos-arm64
file out/release/baws-macos-arm64
