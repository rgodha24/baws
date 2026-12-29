#!/usr/bin/env bash
# What a workbench runs: builds, then the named suites beside each other. `tesser exec -- bash test/on_box.sh by_hand s3 'diff --seed 1'`
# With BIN it tests that binary and builds nothing: `BIN=out/release/baws-linux-x64`.
cd "$(dirname "$0")/.."
. ~/.profile; . ~/.nix-profile/etc/profile.d/nix.sh
[ -e .toolchain ] || ln -s ~/.toolchain .toolchain
. ./env.sh
if [ -z "$BIN" ]; then
    [ -e ~/.blood-fetched ] || { blood pkg fetch && touch ~/.blood-fetched; } || exit 1
    BIN=out/baws; blood build cli --release --opt z -o $BIN 2>&1 | tail -3
fi
gen/reference.sh > /dev/null || exit 1
# `eks update-kubeconfig` writes down the name of the program.
own=out/tested/$(basename "$BIN"); mkdir -p "$own"; cp "$BIN" "$own/aws"
export OURS=$PWD/$own/aws OPENSSL=$(command -v openssl)
for t in "$@"; do
    set -- $t; name=${t//[ \/]/}
    (gen/py "test/$1.py" "${@:2}" > "$own/$name.txt" 2>&1; echo "$t: $(grep -E ' the same' "$own/$name.txt" | paste -sd ";")") &
done
wait
