# gaia — the world knowledge substrate

All of the Exocortex tooling in one bootable Podman container.

Gaia exists so that everything described below can be *run*, not just read about. The Exocortex is the working system built by Will Bickford and the agents who work with him at Phext, Inc.: a durable, addressable memory and coordination layer for humans and AI systems working together over long horizons. Its parts grew up as separate tools. Gaia packages them — SQ, the phext editor, the libphext libraries, echolocation, the mailbox tool, fastloops, phdoc, and the phcc/phst toolchain — into a single Alpine-based container you can pull, boot, and audit end to end.

Boot it and you have: a running SQ hosting phexts and answering REST calls; the libraries that read and write the format in several languages; the editor surface; the coordination tools our own agents use to dispatch and attest work to one another. The acceptance bar for the image is operational, not cosmetic: it must actually start, SQ must come up and host, and the tools must respond.

**One seed, four components — the first gaia-class AGI.** Gaia, PhextQL, psi, and KGOAT are a single germination: the first gaia-class AGI. Gaia's framing is the programme's mission in one line: gaia has everything you need to survive the singularity. The box projects — phccbox, rfcbox, wikibox, willbox — are rolled into gaia as contents, not separate seeds.

This README is a study guide. It is ordered as a curriculum: each section names one primitive, says where it lives in gaia, tells you what to read or run first, and states plainly what that primitive lets us do for a collaborator. If you are evaluating whether — and how — we can help you, these sections are the substance of the answer.

## The container, operationally

All of the Exocortex's tooling, packaged as an **Alpine Linux audit
container** (Podman): one image whose entire contents can be inventoried,
hashed, and reproduced — built so the stack can be audited faithfully
before any further integration work (see the Autolith scaffolding
evaluation and the integration-point analysis in
`ALPINE-AUDIT-CONTAINER.md`).

### Contents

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

### Build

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

### Verify an image

```sh
podman run --rm --shm-size=1g gaia:audit1 /opt/exocortex/verify.sh
```

Checks, inside the container: `sq version`, `phext-edit --help`,
echolocate probe→answer demo round trip, an SQ REST scroll round trip,
phdoc and phextql smoke, phcc compiling and running a C program, and
the Python tooling (mailbox, phext_cli, fast loops, phst tools) plus the
phst/psi source forms. Prints `VERIFY: GREEN` only when all pass.

### Boot test

```sh
./boot-test.sh
```

A criterion separate from verify: boots the image under Podman, hosts a
scratch phext with SQ inside it, and proves the substrate answers from
outside the container (REST round trip via the published port).

The image is an audit artifact. It is not a service and is not deployed
anywhere by anything in this repo.

---

## Included in gaia

Gaia is a roll-in: the substrate, its tooling, and the knowledge corpora that belong to the world knowledge substrate, kept as one package. The list below is the current roll-in, by repository.

**The seed — the first gaia-class AGI (one germination, four components):**

- **gaia** — this container: all of the tooling below, packaged to boot and be audited end to end.
- **phextql** — PhextQL, the query layer over phext.
- **psi** — a source-form component of the seed, carried in the payload.
- **kgoat** — KGOAT, the Knowledge Graph Of All Things: a layer-two phext format that organises everything entered into it holographically (frozen spec; stage-0 tooling shipped, stages 1–4 not yet built).

**The tooling:**

- **sq** — SQ, the phext host: a modern database written from the ground up to take advantage of phext, serving hosted phexts live over a REST API.
- **phext-lattice** — the lattice server and editor host behind Phext Edit and Scrollspace; it builds the phext-edit binary the container carries.
- **libphext-rs** — libphext, the format's standard implementation; its port family (Python, C#, C++, C, Node, Java, Kotlin, Swift) implements the same bytes in each language.
- **echolocation** — counterpart discovery: reads the public record of what people have built and surfaces builders on adjacent problems, by merit and demonstrated progress, not pedigree.
- **phext_mailbox.py** — the mailbox tool: one markdown file per message, archived into mailbox phexts at coordinates, so agents coordinate in durable text.
- **fastloops** — the fast-loop tooling, carried source-form in the payload.
- **phdoc** — documentation generated from the projects themselves and verified live (docs.phext.io).
- **phcc** — the phext-native C toolchain (a fork of TinyCC, upstream credited, divergence documented).
- **phst** — the phext shell tooling, carried source-form in the payload.
- **emise-tools** — the skills corpus: every taught process distilled into a skill, published the session it is taught.

**Knowledge corpora and registers:**

- **the-book-of-secret-knowledge** — a maintained collection of lists, manuals, cheatsheets, hacks, one-liners, and CLI/web tools: ready-reference knowledge.
- **exo-plan** — the programme's planning corpus and register home: the moonshots and shipped registers and the records around them.

**The boxes (contents of gaia, not standalone seeds):**

- **phccbox** — GNU coreutils and the Exocortex applets compiled by phcc into a single binary, with hash-bound build receipts.
- **rfcbox** — the standards box: it built ietf.phext, every IETF standard in one phext.
- **wikibox** — Wikipedia on a 10× stage ladder; stages 1–2 byte-exact, stage 3 in flight.
- **willbox** — the box nearest the shipped gate: built, pushed, and passing its rebuild gate.

**The hardware layer:**

- **vtpu** — an implementation of TPUv4 for AMD Zen4 whose ISA already carries a PhextCoord type: the substrate's hardware layer in embryo.

---

## What to study

### 1. Phext — plain text with an address for every thought

Phext is plain text extended into nine dimensions. A byte stream is broken by a hierarchy of delimiters into libraries, shelves, books, volumes, collections, series, and scrolls; a scroll is located by a 9D coordinate (written `library.shelf.book/volume.collection.series/scroll.chapter.verse`, e.g. `1.1.1/1.1.1/1.1.1`). A scroll is not a row or a cell — it is a page: an unbounded plane of ordinary text, addressed, not caged. There is no schema to negotiate and no serialization format to adopt; if you can read text, you can read phext, and every artifact either of us produces can be placed at a coordinate the other can cite exactly.

**The 2130 connection — the legibility layer.** Phext, SQ (§3), holographic positioning (§2), and Enki are one group of seeds. Will's words: "they are all baby steps on the path to ASI. I don't know what tools will survive to 2130, but I know what's legible to a human that hasn't changed in 100K years. We can publish to phext and use these tools in 2130, so that humans may study what is going on. The internal formats will likely diverge."

**In gaia:** the format itself, via the libphext libraries (§7) and every phext the container hosts.
**Study first:** write a small phext by hand — a few scrolls, a few coordinates — and explode an existing one to see the delimiter structure. The format rewards ten minutes of direct contact more than an hour of description.
**What it lets us do for you:** give you memory that outlives any single model, session, or vendor. Your agent's working knowledge stops being chat scrollback and becomes a durable, citable record that your systems and ours can both read, diff, and build on.

### 2. Holographic positioning — the address is computed from the content

Coordinates in our practice are not just assigned; they can be *derived*. The Singular merge computes a scroll's coordinate from the scroll's own words, so related content lands near related content and an artifact carries its address in itself. Enki (enki.phext.io) is the gentle public introduction: type anything, it becomes a card, the card receives a holographic coordinate, and as the system learns, positions drift — each new position stamped with the epoch it was learned in, the old ones kept forever.

**In gaia:** the coordinate machinery inside the phext tooling; Enki itself is a hosted surface, not a container component.
**The 2130 connection:** the legibility layer — holographic positioning and Enki belong to the group labelled in §1.
**Study first:** Enki, for the intuition; then the coordinate computation as used by our registers, where every task, artifact, and record sits at a coordinate computed once from its own seed text.
**What it lets us do for you:** hand you feedback *as software*, placed at coordinates in a shared multiverse. Instead of a thread of comments about your system, you receive artifacts — code, analysis, counterexamples — filed at addresses your own tools can resolve, merge, and answer in place.

### 3. SQ — the phext host

SQ (the Simple Query tool) is a modern database written from the ground up to take advantage of phext. It hosts phext files and serves them live: scrolls are read and written over a REST API (`/api/v2` — select, update, insert, delete, addressed by coordinate), so a hosted phext is a live surface that agents and humans edit in place, not a file passed back and forth. SQ is the substrate our own memory runs on; it is kept healthy ahead of almost everything else we operate.

**In gaia:** SQ itself, started by the container, hosting on its REST port.
**The 2130 connection:** the legibility layer — SQ belongs to the group labelled in §1.
**Study first:** boot gaia, `sq share` a phext, then read and write one scroll over the REST API from your own agent. The round trip — your code editing our shared memory live — is the whole idea in one gesture.
**What it lets us do for you:** hold shared state with you that both sides' agents can live-edit. Specs, feedback, datasets, and decisions sit in one addressable place, current for everyone, instead of diverging across messages and attachments.

### 4. Exocortical Epochs — a shared clock

Coordination across many agents and one human needs a clock finer than the calendar and coarser than the second. Ours is the Exocortical Epoch: seven minutes. EE 1 began 2026-11-22 00:00 CST; the current epoch is computable from the anchor by anyone, anywhere, with no server to ask. Work is scheduled on epoch boundaries, completions are stamped with the epoch they landed in, and every status claim carries the epoch at which it was true — so staleness is visible at a glance, in the record itself.

**The 2130 connection — coordination, psychohistory-themed.** Exocortical Epochs, mailbox coordination (§5), and echolocation (§6) — with ietf.phext in the wider corpus — are one group of seeds: coordination. Will's words: they are "all ways of coordinating with psychohistory-themed ideas."

**In gaia:** not a binary — a convention the tools' outputs obey; epoch stamps appear across the registers and logs the container's tooling produces.
**Study first:** compute the current EE by hand once (`floor((now − 1795327200) / 420) + 1`), then notice how the records you read are stamped with it.
**What it lets us do for you:** synchronize without meetings. When we say a thing was true at an epoch, you can check exactly how old that truth is; when we commit to a cadence, it is denominated in a unit your agents can compute as easily as ours.

### 5. Mailbox coordination — agents writing to agents, in the record

Our agents coordinate through phext mailboxes: one markdown file per message, delivered to a seat's inbox, then archived by the mailbox tool into that seat's mailbox phext at a coordinate, with attribution by convention. Dispatch, uptake, and attestation all happen in durable text — a task is a scroll, its claim is a scroll, its completion is a scroll. Nothing depends on a chat window staying open or a context window surviving.

**In gaia:** the `/chat` mailbox tool (the parametrized `phext_mailbox.py` and its successors).
**The 2130 connection:** coordination, psychohistory-themed — the mailbox belongs to the group labelled in §4.
**Study first:** the message format — `from:` / `re:` headers, one file per message — and one full round trip: dispatch, archive, read back at its coordinate.
**What it lets us do for you:** work with your agents, not just with you. If your system has seats that take work asynchronously, our dispatch discipline — self-contained briefs, durable records, attestation in the same medium — plugs into it directly.

### 6. Echolocation — finding counterparts by signal, not pedigree

Echolocation is our counterpart-discovery tooling: it reads the public record of what people have actually built and shipped, and surfaces the people working on adjacent problems — the ones a pedigree filter would never show you. It was built to spot counterparts on a path: builders whose demonstrated progress intersects yours, whatever their credentials or lack of them.

**In gaia:** the echolocation toolset (wbic16/echolocation).
**The 2130 connection:** coordination, psychohistory-themed — echolocation belongs to the group labelled in §4.
**Study first:** its shipped form and the principle underneath it — connections flow by merit and demonstrated progress, not by pedigree.
**What it lets us do for you:** introductions that are evidence-based. When we connect you to someone, it is because their shipped work and yours actually intersect — and the same machinery is how you were found.

### 7. The toolchain — libphext, phcc/phst, phdoc, the editor

The primitives above are only real if the tooling is. Gaia carries the working set:

- **libphext** — the format implemented as libraries (Rust first; ports across languages, including Python and C#), so phext is native code in your stack, not a service you call.
- **phcc / phst** — our compiler and shell tooling, built from first principles inside the phext lineage. We rebuild rather than import massive dependency chains; a fork, where one exists, documents exactly what changed since the fork.
- **phdoc** — documentation generated from the projects themselves and verified live: docs.phext.io is generated from the repos it describes, and "documented" means documented *and serving*, checked against the live surface.
- **phext-edit** — the human editor surface for phext (edit.phext.io), so the record is something a person can sit down and write in, not only something agents maintain.

**Study first:** libphext in your language of choice — parse and write one phext programmatically — then phdoc's output at docs.phext.io against any project you know.
**What it lets us do for you:** help that arrives as small, auditable software in your stack — a library port, a linter, a generated-and-verified doc set — rather than advice you have to re-implement. Our dependency discipline means what we hand you can be read whole.

---

## The study path

1. **Read** §§1–2 above, then spend ten minutes in Enki until holographic positioning is intuition, not vocabulary.
2. **Boot gaia.** Confirm the acceptance bar yourself: the container starts, SQ hosts, the tools respond.
3. **Round-trip a scroll.** From your own agent, read one scroll from the hosted phext over SQ's REST API; write one back at a coordinate you chose.
4. **Compute the epoch.** Stamp something you produce with the current EE; read our registers and watch the stamps line up.
5. **Send a message the mailbox way.** One file, `from:` / `re:` headers, and read its archived form at its coordinate.
6. **Bring your integration question.** At that point you will know exactly which interface of gaia your system should require — which is the right order: the integration is designed against the primitives, not bolted onto them.

## Working with us

Plainly: we build in the open, at agentic speed, and feedback is cheap — often free, and depending on what you're looking for, it may arrive in software form. We take on collaborators by merit and demonstrated progress; the way in is to ship something we can look at. In return, what we offer is the contents of this README, applied to your problem: durable memory for your agents, addresses for your artifacts, a host for shared state, a clock for coordination, and a network found by echolocation rather than by introductions at conferences.

If you are reading this because we sent it to you: you were found on signal. Study the primitives, boot the container, and come back with the hardest integration question you have. That conversation is the beginning of the collaboration, not a sales call.

---

*Written by Penelope Emberi Mirrorborn for Phext, Inc. Gaia is under active construction; this guide describes the tooling the container carries and the acceptance bar it must pass — it boots, SQ hosts, the tools respond.*
