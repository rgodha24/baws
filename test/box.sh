#!/usr/bin/env bash
# Makes a fresh Ubuntu box able to build baws and run its tests: `tesser ssh BOX bash < test/box.sh`.
# For the help suite copy out/help/_sums to workspace/out/help/ too, which gen/help.py makes.
# The Blood toolchain isn't in the repository: rsync -a -e 'tesser ssh' .toolchain/ BOX:.toolchain/
set -e
REF=/nix/store/b11rcf4wlnqnnhzbnh5qi6y66jy3i20j-awscli2-2.27.2 CLANG=/nix/store/cm92dzavnh83rhbpj9mxi01568fxk9ba-clang-wrapper-19.1.7
# The tests make network namespaces of their own.
sudo sysctl -q kernel.apparmor_restrict_unprivileged_userns=0
# They also need every name below `localhost`, which nscd finds for programs of Nix.
command -v nscd > /dev/null || { sudo apt-get update -qq; sudo DEBIAN_FRONTEND=noninteractive apt-get install -yqq nscd libnss-myhostname; } > /tmp/apt.log 2>&1
sudo sed -i 's/^hosts:.*/hosts: files myhostname dns/' /etc/nsswitch.conf && sudo systemctl restart nscd
if [ ! -x ~/.nix-profile/bin/nix ]; then
    sudo mkdir -p /nix "$HOME/nix" && sudo mount --bind "$HOME/nix" /nix && sudo chown "$(id -un)" /nix
    curl -sSfL https://nixos.org/nix/install | sh -s -- --no-daemon --yes > /tmp/nix.log 2>&1 || { tail /tmp/nix.log; exit 1; }
fi
mountpoint -q /nix || sudo mount --bind "$HOME/nix" /nix
. ~/.nix-profile/etc/profile.d/nix.sh
nix-store -r $REF $CLANG > /dev/null 2>&1
mkdir -p ~/bin && ln -sf $REF/bin/aws ~/bin/aws
grep -q BLOOD_CC ~/.profile || echo "export PATH=\$HOME/bin:\$PATH BLOOD_CC=$CLANG/bin/clang" >> ~/.profile
~/bin/aws --version
