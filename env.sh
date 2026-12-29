# Source this: the pinned Blood toolchain and the clang it links with.
here=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)
export PATH="$here/.toolchain/${BLOOD_V:-0.0.25}:$PATH"
export BLOOD_CC="${BLOOD_CC:-$(nix build --no-link --print-out-paths nixpkgs#clang_19)/bin/clang}"
