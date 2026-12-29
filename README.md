# baws

The AWS CLI v2, rewritten as one native binary, written in [Blood](https://blood-lang.org). It aims to print the same bytes, send
the same requests and end with the same exit codes as `aws` 2.44.10, and is tested against it.

|                                          | baws    | aws 2.44.10 |
| ---------------------------------------- | ------- | ----------- |
| `aws --version`                          | 0.22 ms | 138 ms      |
| `aws s3 cp x y` (a usage error)          | 0.8 ms  | 193 ms      |
| `aws ec2 describe-instances` (no region) | 4.3 ms  | 224 ms      |
| `aws ec2 describe-instances help`        | 15 ms   | 381 ms      |
| `aws sts get-caller-identity`, real AWS  | 247 ms  | 390 ms      |
| `aws --version` on a Mac (M3)            | 1.5 ms  | 227 ms      |
| Size, help pages included                | 19.2 MB, one static file | 289 MB, with its own Python |

Times are medians, on Linux and without the network where nothing else is said. The Linux `aws` is Amazon's source in a virtual
environment, the Mac one and both sizes are of Amazon's packages. `ec2` is the slowest service to load, since its model is the largest.

Scripts gain that on every call. These were written by coding agents for everyday work, only read, and gave the same answers from
the real AWS (medians of three runs, two for the last, with baws 0.1.1):

| Script                                            | baws   | aws 2.27.2 |
| ------------------------------------------------- | ------ | ---------- |
| Roles and policies of instance profiles, 85 calls | 23.7 s | 45.8 s     |
| State of instances, 14 calls                      | 3.6 s  | 8.0 s      |
| Quotas, 11 calls                                  | 3.0 s  | 5.7 s      |
| Routes and DNS settings of networks, 7 calls      | 1.8 s  | 3.9 s      |
| An instance type in every region, long lists      | 34.4 s | 40.2 s     |

Not affiliated with AWS.

## Install

Take the archive for your machine from the releases and put `baws` on your `PATH`. It reads the same `~/.aws` as `aws`, and
nothing else has to be installed.

| Archive                   | For                                     |
| ------------------------- | --------------------------------------- |
| `baws-linux-x64.tar.gz`   | any Linux on x86-64, linked statically  |
| `baws-linux-arm64.tar.gz` | any Linux on ARMv8, linked statically   |
| `baws-macos-arm64.tar.gz` | macOS 15 or later on Apple silicon      |

A Mac refuses what a browser downloaded and Apple doesn't know: get the archive with `curl`, or run
`xattr -d com.apple.quarantine baws`.

With Nix, `nix run github:rgodha24/baws -- s3 ls`, or take `packages.<system>.baws` from the flake. `packages.<system>.aws` is the
same with the name `aws` too, to put in place of the real one.

## What it doesn't have goes to `aws`

Keep the real AWS CLI installed, and baws passes on to it what it doesn't have itself: the commands under
[What is missing](#what-is-missing), and services, commands, options and parameters that are newer than 2.44.10. The real one takes
the place of baws, with the same words, input and terminal, and before anything was changed in AWS. A misspelled command goes there
too, so its error takes as long as it does with `aws`.

It is the first `aws` on your `PATH` that isn't baws. `BAWS_FALLBACK` names another, or a command that runs one:

```sh
export BAWS_FALLBACK=/opt/aws-cli/bin/aws
export BAWS_FALLBACK="nix run nixpkgs#awscli2 --"   # fetched the first time it is needed
export BAWS_FALLBACK=off                            # never
```

## Build

```sh
. ./env.sh
gen/all.sh                                      # installs the reference and writes cli/data from it, in seconds
gen/py gen/help.py out/help out/help/aws.help   # the same for the help pages, in minutes on all cores
blood build cli --release --opt z -o out/baws
```

`release/linux.sh` and `release/mac.sh` build what is released, and `release/pack.sh` packs it.

`env.sh` expects the Blood 0.0.25 toolchain in `.toolchain/0.0.25` and gets clang from nixpkgs.

## How it works

- **Generated:** `gen/` loads the reference CLI and writes down its whole command table: every service, operation,
  argument, shape, paginator, waiter, endpoint rule and customized argument list. Each of the 458 services becomes a table of
  32-bit records. The tables are stored by column and compressed with a dictionary they share: 42 MB become 4.6 MB.
- **By hand:** `cli/` is an engine that reads those tables: argument parsing, shorthand, validation, the five protocols,
  SigV4, endpoint rules, credentials, HTTP, paging, waiting, JMESPath, and the five output formats. With the commands
  that the reference has by hand (`s3`, `configure`, `cloudformation deploy`, ...) it has about 29,000 lines.
- **Help:** the reference makes its 22,053 pages from the models and has groff lay them out. Here `gen/help.py` has it make them
  all beforehand, and keeps their paragraphs. `cli/help.blood` fills those the way groff does, hyphens included: 859 MB of
  pages become 9.6 MB in the binary, and groff is not needed.
- **Startup:** only the table of the service asked for is unpacked.
- `core/` comes from the Blood SDKs of [alchemy-run/distilled#4025](https://github.com/alchemy-run/distilled/pull/4025).
  It signs SigV4A.

## Tests

`test/all.sh` runs both programs against a local server and compares output, exit codes, requests, signatures, and the files left
behind, their modes included. `gen/reference.sh` installs the reference, from Amazon's own source archive.

| Suite                 | What                                                                    | Same as the reference |
| --------------------- | ----------------------------------------------------------------------- | --------------------- |
| `test/diff.py`        | 20,750 of the 20,789 operations, random arguments and answers, three seeds | 62,250 of 62,250   |
| `test/help.py`        | every help page by checksum, then some pages, odd command lines and pagers against the reference | 22,053 of 22,053 pages, 98 of 98 command lines |
| `test/by_hand.py`     | parsing, configuration, errors, paging, waiters, aliases                | 445 of 445            |
| `test/newer.py`       | what came between 2.27.2 and 2.44.10                                    | 980 of 980            |
| `test/broken_xml.py`  | answers that are no XML, or not quite                                   | 1,245 of 1,245        |
| `test/colour.py`      | usage errors in and out of a terminal                                   | 224 of 224            |
| `test/commands.py`    | `configure`, tokens, sessions, `logs tail`, `eks update-kubeconfig`     | 782 of 782            |
| `test/s3.py`          | `aws s3` against a store that remembers, with both of the reference's clients | 1,522 of 1,522, 1,530 of 1,532 |
| `test/cfn.py`         | `cloudformation`, `cloudfront`, `cloudtrail`, `codeartifact`, `codecommit`, `ddb` | 3,255 of 3,255 |
| `test/emr.py`         | `emr`, `emr-containers`, `datapipeline`, `dlm`                          | 1,383 of 1,383        |
| `test/ecs.py`         | `ecs`, `deploy`, `gamelift`, `servicecatalog`, `configservice`, `lightsail` | 780 of 780        |
| `test/live.py`        | tunnels to instances, event streams, `logs start-live-tail`, sessions   | 272 of 272            |
| `test/agents.py`, `agents_tty.py`, `registry.py`, `lambda_web.py` | the agent toolkit and registry, `lambda-web` | 456 of 456, 118 of 118, 954 of 954, 1,348 of 1,348 |
| `test/login.py`, `login_tls.py` | `login`, `signup`, `logout`, and credentials that run out     | 1,182 of 1,182, 70 of 70 |
| `test/sso.py`         | `sso login` with a browser that is a script, and tokens that run out    | 216 of 216            |
| `test/prompts.py`     | prompts on an emulated terminal: text, colours and cursor after every key | 172 of 172, 999 screens |
| `test/tls.py`         | certificates, proxies, trailing checksums, endpoint discovery, how connections end and are used again | 55 of 55 |
| `test/fallback.py`    | what goes to the real `aws` and what doesn't, with one that only says what it was given, and with the reference | 66 of 66 |
| `test/stall.py`       | a network that loses a connection's packets, against what is expected of baws alone | 5 of 5    |

What the comparison leaves out: `User-Agent`, dates, random ids, the compressed bytes of some zip archives (what is in them is
compared), and in `aws s3` the transfer speed, how often progress is shown for large files, and the order in which parallel
transfers end.

`test/real.py` runs both against the real AWS at the same moment. It refuses what isn't certain to only read. 745 commands
from everyday use, over about 230 operations, gave the same answers, but for two that did not end in time and five whose answer
changes from one call to the next.

How the released binaries were tested:

- **Linux x86-64:** all suites in the table, and the run against the real AWS.
- **Linux ARM:** the same suites, on an emulated processor, without `test/stall.py`.
- **macOS:** every help page, one operation in 36 of `diff`, and all other suites but `live`, `ecs`, `tls`, `login_tls` and `stall`,
  which need Linux. 41 of about 15,800 commands differ, mostly where the reference itself isn't the same on a Mac: Apple's library
  refuses RSA keys under 1,024 bits, for example. Where it can't delete a folder in place of a file, baws gives Linux's reason.

On another machine: `test/box.sh` makes a fresh Ubuntu able to build and test, and `test/on_box.sh SUITE...` does it there.

## What is missing

These go to the real `aws`, or fail with a message that says so where there is none:

- **Commands:** `amplifygen3`, `history`, `update` and the wizards. That is 141 of the 240 commands that are neither plain
  operations nor waiters, and 134 of them are `amplifygen3`. `gen/py test/coverage.py` lists them.
- **Full screens:** `logs start-live-tail --mode interactive`, the live view of `ecs` deployments, and auto-prompt.
- **Options:** `--no-verify-ssl` and `--generate-cli-skeleton yaml-input`.
- **HTTPS proxies**, where the proxy itself wants TLS.
- **YAML** (`--cli-input-yaml`, kubeconfig files, templates) with its rarer parts, such as anchors and most tags.
- **Times** that only Python's `dateutil` understands, such as `5m30s`.
- **Files** that are out of the ordinary: archives over 4 GB, zipped names that aren't UTF-8, skills packed with bzip2 or lzma.

What an argument read from a pipe, as with `file:///dev/stdin`, can't be read again. Where baws finds only then that it lacks
something, it stays with its own error.

These differ:

- `User-Agent` says `baws/0.2.0`, since that is what it is. `baws --version` says what `aws` does, for the scripts that read it.
- `eks update-kubeconfig` writes down the name of the program it was run as, so that `kubectl` finds it.
- TLS 1.2 is missing, and what needs it fails: it isn't passed on. Of 508 public endpoints that
  answered in us-east-1, eu-west-1 and the global region, 504 take TLS 1.3; the other 4 are the data endpoints of AWS IoT. Old
  proxies that open TLS, and other stores that speak S3, may have 1.2 only.
- A connection that AWS hasn't answered after a second gets a second one beside it, and the first to get through is used. The
  reference waits for its connect timeout, 60 seconds, before it tries again.
- Tunnels of `ec2-instance-connect` need TLS 1.3 too. Without it, only those over standard input and output are passed on.
- An answer that is cut short is an error. The reference goes on with the half that came.
- `aws s3` sends the requests of the reference's `classic` transfer client, not those of its newer default one. What it prints, how it
  ends and what it leaves is what the default one does, but where that depends on timing, and for devices as root.
- The login page of `sso login` comes back to 127.0.0.1 only. The reference listens on every address of the machine.
- The prompts of `configure sso` have no selection, numeric arguments, or search (`Ctrl-Space`, `Esc 3`, `Ctrl-R`), and into a pipe they write
  only the prompts and what is typed.
- Request and response bodies are held in memory. `aws s3` holds a part per worker, so its memory use stays bounded, but
  `s3api get-object` holds the whole object.
- `aws s3` lists everything before the first transfer begins. The reference does both at once.
- `[command ...]` sections of the alias file work for services, not for commands further down.
- `--debug` prints nothing, the CLI history is not kept, and a transfer that outlives its keys fails, since it doesn't get new ones.

## License

Apache License 2.0, as the AWS CLI, whose models and help texts it carries. [NOTICE](NOTICE) says what else is in it.
