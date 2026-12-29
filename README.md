# baws

The AWS CLI v2, rewritten as one native binary, written in [Blood](https://blood-lang.org). It aims to print the same bytes, send
the same requests and end with the same exit codes as `aws` 2.27.2, and is tested against it.

|                                          | baws    | aws 2.27.2 |
| ---------------------------------------- | ------- | ---------- |
| `aws --version`                          | 0.18 ms | 197 ms     |
| `aws s3 cp x y` (a usage error)          | 0.57 ms | 241 ms     |
| `aws ec2 describe-instances` (no region) | 3.1 ms  | 272 ms     |
| `aws ec2 describe-instances help`        | 10 ms   | 339 ms     |
| `aws sts get-caller-identity`, real AWS  | 167 ms  | 421 ms     |
| `aws --version` on a Mac (M3)            | 1.8 ms  | 342 ms     |
| Size, help pages included                | 13.0 MB, one static file | 142 MB, and Python |

Times are medians, on Linux and without the network where nothing else is said. The Linux `aws` is that of nixpkgs, the Mac one is
Amazon's package. `ec2` is the slowest service to load, since its model is the largest.

Scripts gain that on every call. These were written by coding agents for everyday work, only read, and gave the same answers from
the real AWS (medians of three runs, two for the last):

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

## Build

```sh
. ./env.sh
gen/all.sh                                      # writes cli/data from the installed reference, in seconds
gen/py gen/help.py out/help out/help/aws.help   # the same for the help pages, in minutes on all cores
blood build cli --release --opt z -o out/baws
```

`release/linux.sh` and `release/mac.sh` build what is released, and `release/pack.sh` packs it.

`env.sh` expects the Blood 0.0.25 toolchain in `.toolchain/0.0.25` and gets clang from nixpkgs.

## How it works

- **Generated:** `gen/` loads the reference CLI and writes down its whole command table: every service, operation,
  argument, shape, paginator, waiter, endpoint rule and customized argument list. Each of the 404 services becomes a table of
  32-bit records. The tables are stored by column and compressed with a dictionary they share: 31 MB become 3.3 MB.
- **By hand:** `cli/` is an engine that reads those tables: argument parsing, shorthand, validation, the five protocols,
  SigV4, endpoint rules, credentials, HTTP, paging, waiting, JMESPath, and the five output formats. It has about 13,000 lines.
  The commands the reference has by hand (`s3`, `configure`, ...) are by hand here too.
- **Help:** the reference makes its 17,539 pages from the models and has groff lay them out. Here `gen/help.py` has it make them
  all beforehand, and keeps their paragraphs. `cli/help.blood` fills those the way groff does, hyphens included: 452 MB of
  pages become 6.8 MB in the binary, and groff is not needed.
- **Startup:** only the table of the service asked for is unpacked.
- `core/` comes from the Blood SDKs of [alchemy-run/distilled#4025](https://github.com/alchemy-run/distilled/pull/4025).
  It signs SigV4A.

## Tests

`test/all.sh` runs both programs against a local server and compares output, exit codes, requests, signatures, and the files left
behind, their modes included. It takes about five minutes.

| Suite                | What                                                                     | Same as the reference |
| -------------------- | ------------------------------------------------------------------------ | --------------------- |
| `test/diff.py`       | 16,656 of the 16,689 operations, random arguments and answers, three seeds | 49,968 of 49,968    |
| `test/help.py`       | every help page by checksum, then some pages, odd command lines and pagers against the reference | 17,539 of 17,539 pages, 98 of 98 command lines |
| `test/by_hand.py`    | parsing, configuration, errors, paging, waiters, aliases                 | 445 of 445            |
| `test/commands.py`   | `configure`, tokens, sessions, `logs tail`, `eks update-kubeconfig`      | 782 of 782            |
| `test/s3.py`         | `aws s3` against a store that remembers                                  | 464 of 464            |
| `test/sso.py`        | `sso login` with a browser that is a script, and tokens that run out     | 216 of 216            |
| `test/prompts.py`    | `configure sso` and `sso-session` on an emulated terminal: text, colours and cursor after every key | 70 of 70, 559 screens |
| `test/tls.py`        | certificates, proxies, trailing checksums, endpoint discovery, how connections end and are used again | 55 of 55 |
| `test/stall.py`      | a network that loses a connection's packets, against what is expected of baws alone | 5 of 5 |

What the comparison leaves out: `User-Agent`, dates, random ids, and in `aws s3` the transfer speed, how often progress is shown
for large files, and the order in which parallel transfers end.

`test/real.py` runs both against the real AWS at the same moment. It refuses what isn't certain to only read. 745 commands
from everyday use, over about 230 operations, and 393 of them again without retries gave the same answers, but for two that did
not end in time and those whose answer is in random order (`get-spot-placement-scores`, a page of `describe-instance-types`).

How the released binaries were tested:

- **Linux x86-64:** all suites in the table. The run against the real AWS used an earlier, dynamically linked build.
- **Linux ARM:** all suites but `prompts.py` and `stall.py`, with one of the three seeds, under emulation and not on real hardware. What differs is
  the machine's name in `--version`, and a time stamp of a test's own file.
- **macOS:** `by_hand.py`, `commands.py`, `s3.py`, `sso.py`, `prompts.py` and the help pages, on an M3. Not `diff.py`, `tls.py` or `stall.py`. What
  differs comes from the Python the reference ran on there, but for the end of one aborted upload. The tests need the reference
  from `pip` in a virtual environment.

On another machine: `test/box.sh` makes a fresh Ubuntu able to build and test, and `test/on_box.sh SUITE...` does it there.

## What is missing

These fail with a message that says so:

- **Commands** (57 of the 88 that are not plain operations or waiters): `cloudformation deploy` and
  `package`, `logs start-live-tail`, `ec2-instance-connect ssh`, most of `emr`, `deploy push`, `history`, `ddb`, the wizards, and
  others: `gen/py test/coverage.py` lists most of them, and `codeartifact login`, `opsworks register`, `servicecatalog generate`
  and `emr add-*` and `install-applications` come on top.
- **Options:** `--no-verify-ssl`, `--generate-cli-skeleton yaml-input`, auto-prompt, and output that is an event stream.

These differ:

- `User-Agent` says `baws/0.1.2`, since that is what it is. `baws --version` says what `aws` does, for the scripts that read it.
- `eks update-kubeconfig` writes down the name of the program it was run as, so that `kubectl` finds it.
- TLS 1.2 and HTTPS proxies are missing. Of 508 public endpoints that
  answered in us-east-1, eu-west-1 and the global region, 504 take TLS 1.3; the other 4 are the data endpoints of AWS IoT. Old
  proxies that open TLS, and other stores that speak S3, may have 1.2 only.
- A connection that AWS hasn't answered after a second gets a second one beside it, and the first to get through is used. The
  reference waits for its connect timeout, 60 seconds, before it tries again.
- An answer that is cut short is an error. The reference goes on with the half that came.
- The login page of `sso login` comes back to 127.0.0.1 only. The reference listens on every address of the machine.
- The prompts of `configure sso` have no selection, numeric arguments, or search (`Ctrl-Space`, `Esc 3`, `Ctrl-R`), and into a pipe they write
  only the prompts and what is typed.
- Request and response bodies are held in memory. `aws s3` holds a part per worker, so its memory use stays bounded, but
  `s3api get-object` holds the whole object.
- `aws s3` lists everything before the first transfer begins. The reference does both at once.
- YAML input (`--cli-input-yaml`, kubeconfig files) is read only as far as it is plain: anchors, tags and text blocks are refused, and
  a kubeconfig that has them is left as it was.
- Times that only Python's `dateutil` understands, such as `5m30s`, are refused.
- `[command ...]` sections of the alias file work for services, not for commands further down.
- `--debug` prints nothing, the CLI history is not kept, and a transfer that outlives its keys fails, since it doesn't get new ones.

## License

Apache License 2.0, as the AWS CLI, whose models and help texts it carries. [NOTICE](NOTICE) says what else is in it.
