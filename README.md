# gaia — the world knowledge substrate

All of the Exocortex's tooling, packaged as an **Alpine Linux audit
container** (Podman): one image whose entire contents can be inventoried,
hashed, and reproduced — built so the stack can be audited faithfully
before any further integration work (see the Autolith scaffolding
evaluation and the integration-point analysis in
`ALPINE-AUDIT-CONTAINER.md`).

## Contents

| component | form | version | source | pin |
|---|---|---|---|---|
| SQ (`sq`) | binary | 0.6.3 | wbic16/sq | `e960072f842848b48d5f64085b03828c6a5568a1` (exo HEAD — no release tag exists; see pins.env) |
| phext-edit | binary | 1.3.1 | wbic16/phext-lattice | `2efb1af4787919ed4e08d2ffe62b981808e6dc2f` (exo HEAD, post-v1.3.1) |
| echolocate | binary | 0.1.0 | wbic16/echolocation | `45ad857a2c7401cca9ae76c880346602fe6f222e` (exo HEAD — no tag) |
| phdoc | binary | 0.1.0 | wbic16/phdoc | `a3bc62d4056370d64708f57e1eef2a7103252a63` |
| phcc | binary + install tree | 1.0.0 | wbic16/phcc | `0628c00360a22aafcaf4d0bf26a4991f9d29b900` |
| phextql | binary | — | wbic16/phextql | pinned in `pins-phextql.env` when the PhextQL finish lands (task 23.5.9/8.7.10/6.6.8) |
| libphext | library | 0.6.6 | wbic16/libphext-rs | `84c10399cccc8e5f34b2aadcade96907b5b1a655` (linked into the Rust binaries) |
| phst | source form | — | wbic16/phst | `828dae61ebe9e960c98f0d6ba921acaa586722b4` (the phext-carried Rust toolchain; ships no binary) |
| psi | source form | — | wbic16/psi | `f5abfc39879284408790ca2af8eb2476cc77cc7b` (founding pin: the repo carries its MIT LICENSE and nothing else yet) |
| phext (Python) | wheel | 0.3.2 | wbic16/libphext-py (PyPI `phext`) | SHA-256 in pins.env; vendored in `vendor/wheels/` |
| xxhash (Python) | wheel | 4.0.2 | PyPI | SHA-256 in pins.env; vendored alongside |
| phext_mailbox.py | script | unversioned | `tools/` | SHA-256 in the in-image manifest |
| phext_cli.py + parse_phext.py | scripts | unversioned | `tools/` | SHA-256 in the in-image manifest |
| fast-loop tooling | scripts | unversioned | `tools/fastloops/` | per-file SHA-256 in the image inventory |
| sq-ensure.sh | script | — | wbic16/emise-tools | `c5ee71b155ede842d5ea86de80814dae912617ff` |
| fleet-ssh.sh | script | — | bickford-llama-ranch | SHA-256 in pins.env (that repo has no GitHub remote; every copy verified byte-identical) |

Base: Alpine 3.22, pinned by digest. Toolchain: rust 1.94-alpine3.22,
pinned by digest. All Rust components build for
`x86_64-unknown-linux-musl` from cargo-vendored sources
(`--offline --locked`); the binaries are static-PIE and stripped. phcc
builds with its own Makefile in the same toolchain image.

## Build

```sh
./build.sh
```

Runs the full pipeline (see the header of build.sh): pinned clones,
vendoring, a **double build of every binary** (byte-identical or the
build aborts), payload + manifest assembly, a **double image build**
with full file-inventory comparison, and the in-container verify pass.
Artifacts land in `~/gaia-audit-artifacts/`.

**PhextQL gate:** gaia does not ship without phextql. Until
`pins-phextql.env` exists, build.sh completes every other stage and
withholds the final image tarball.

## Verify an image

```sh
podman run --rm --shm-size=1g gaia:audit1 /opt/exocortex/verify.sh
```

Checks, inside the container: `sq version`, `phext-edit --help`,
echolocate probe→answer demo round trip, an SQ REST scroll round trip,
phdoc and phextql smoke, phcc compiling and running a C program, and
the Python tooling (mailbox, phext_cli, fast loops, phst tools) plus the
phst/psi source forms. Prints `VERIFY: GREEN` only when all pass.

## Boot test

```sh
./boot-test.sh
```

A criterion separate from verify: boots the image under Podman, hosts a
scratch phext with SQ inside it, and proves the substrate answers from
outside the container (REST round trip via the published port).

The image is an audit artifact. It is not a service and is not deployed
anywhere by anything in this repo.
