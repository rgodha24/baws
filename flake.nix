{
  description = "The AWS CLI v2 as one native binary, written in Blood";

  # Has groff 1.23, as most systems do.
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-25.05";

  outputs = {
    self,
    nixpkgs,
  }: let
    # Written by release/pack.sh: the version, and the sum of the archive for each system.
    release = builtins.fromJSON (builtins.readFile ./release/latest.json);
    archives = {
      x86_64-linux = "baws-linux-x64.tar.gz";
      aarch64-linux = "baws-linux-arm64.tar.gz";
      aarch64-darwin = "baws-macos-arm64.tar.gz";
    };
    each = f: nixpkgs.lib.mapAttrs (system: archive: f nixpkgs.legacyPackages.${system} archive) archives;
  in {
    packages = each (pkgs: archive: let
      # `eks update-kubeconfig` writes down the name of the file, so that is the name asked for and not a link.
      package = name:
        pkgs.stdenvNoCC.mkDerivation {
          pname = "baws";
          inherit (release) version;
          src = pkgs.fetchurl {
            url = "https://github.com/rgodha24/baws/releases/download/v${release.version}/${archive}";
            sha256 = release.sha256.${archive};
          };
          sourceRoot = ".";
          installPhase = ''
            runHook preInstall
            install -Dm755 baws $out/bin/${name}
            mkdir -p $out/share/doc/baws
            cp -r LICENSE NOTICE licenses $out/share/doc/baws/
            ${pkgs.lib.optionalString (name != "baws") "ln -s ${name} $out/bin/baws"}
            runHook postInstall
          '';
          # The files are static, and stripping would break the signature of the Mac one.
          dontFixup = true;
          doInstallCheck = pkgs.stdenv.buildPlatform.canExecute pkgs.stdenv.hostPlatform;
          installCheckPhase = "HOME=$TMPDIR $out/bin/baws --version";
          meta = {
            description = "The AWS CLI v2 as one native binary";
            homepage = "https://github.com/rgodha24/baws";
            license = pkgs.lib.licenses.asl20;
            mainProgram = "baws";
            platforms = builtins.attrNames archives;
            sourceProvenance = [pkgs.lib.sourceTypes.binaryNativeCode];
          };
        };
    in rec {
      default = baws;
      baws = package "baws";
      # Also has it as `aws`, in place of the real one.
      aws = package "aws";
      # What lays out the help pages that are in the program.
      groff = pkgs.groff;
    });
  };
}
