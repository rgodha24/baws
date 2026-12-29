#!/usr/bin/env bash
# Every comparison with the reference: about five minutes. The binary is copied, so it can be rebuilt meanwhile.
cd "$(dirname "$0")/.."
. ./env.sh
# `eks update-kubeconfig` writes down the name of the program.
mkdir -p out/tested; cp out/baws out/tested/aws; export OURS=$PWD/out/tested/aws
export OPENSSL=${OPENSSL:-$(command -v openssl || echo "$(nix build --no-link --print-out-paths nixpkgs#openssl.bin)/bin/openssl")}
run() { local name=$1; shift; gen/py test/"$@" > "out/$name.txt" 2>&1; echo "$name: $(grep -E ' the same' "out/$name.txt" | paste -sd ';')"; }
for t in by_hand newer broken_xml colour commands cfn ecs emr live agents agents_tty registry lambda_web s3 tls sso login login_tls prompts fallback; do run $t $t.py & done
[ ! -e out/help/_sums ] || run help help.py out/help &
! command -v nft > /dev/null || run stall stall.py &
wait
for s in ${SEEDS:-1 2 3}; do run "full$s" diff.py --seed "$s" --jobs "${JOBS:-26}"; done
