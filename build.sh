#!/bin/bash
# gaia — build the Alpine audit container, faithfully.
#
# Pipeline (all on the build host; developed and run on aletheia-core):
#   1. Clone every component at the pins in pins.env (SSH route),
#      cargo-vendor the locked Rust dependency trees on the host.
#      Verify the vendored Python wheels against their pinned hashes.
#   2. Build each Rust binary TWICE in the pinned rust:alpine toolchain
#      image under Podman (musl target, vendored sources, --offline
#      --locked, path-remapped, symbols stripped at link). The two builds
#      must be byte-identical. Build phcc (C, TinyCC fork) twice the same
#      way and compare its binary + staged install tree.
#   3. Probe the pinned Alpine base + python3 to fix the apk package list
#      that goes into the manifest (the manifest is an input, not a summary).
#   4. Assemble payload/ (binaries + Python tooling + phst/psi source forms
#      + script tooling + vendored wheels + verify.sh + MANIFEST.txt).
#   5. Build the image TWICE with Podman; export both rootfs trees; the
#      file inventories (path, size, SHA-256 for every file) must match.
#   6. Run verify.sh INSIDE the shipped image; it must print VERIFY: GREEN.
#   7. Artifacts -> ~/gaia-audit-artifacts/ (image tarball + SHA-256,
#      inventories, manifest, verify output, image inspect).
#
# PhextQL: when pins-phextql.env exists (written when the PhextQL finish
# lands, task 23.5.9/8.7.10/6.6.8), it is sourced and phextql joins the
# Rust double build. Without it the build proceeds for everything else
# and stage 7 withholds the final tarball (gaia does not ship without
# phextql — Will, 2026-11-28).
#
# Any failed comparison aborts the build. Nothing here deploys anything.
set -euo pipefail
cd "$(dirname "$0")"
REPO=$PWD
# shellcheck disable=SC1091
source pins.env
PHEXTQL=0
if [ -f pins-phextql.env ]; then
  # shellcheck disable=SC1091
  source pins-phextql.env
  PHEXTQL=1
fi
PHEXTQL_BIN=${PHEXTQL_BIN:-phextql}
B=${GAIA_BUILD_DIR:-$HOME/exocortex-build}
ART=${GAIA_ART_DIR:-$HOME/gaia-audit-artifacts}
mkdir -p "$B/src" "$ART"
say() { echo; echo "=== $* ==="; }

# ---------------------------------------------------------------- stage 1
say "stage 1: sources + vendoring"
clone_at() { # repo sha dir
  if [ ! -d "$B/src/$3" ]; then git clone -q "git@github.com:$1.git" "$B/src/$3"; fi
  git -C "$B/src/$3" fetch -q origin
  git -C "$B/src/$3" checkout -q "$2"
  [ "$(git -C "$B/src/$3" rev-parse HEAD)" = "$2" ] || { echo "PIN MISMATCH $3"; exit 1; }
}
clone_at "$SQ_REPO" "$SQ_SHA" sq
clone_at "$LATTICE_REPO" "$LATTICE_SHA" phext-lattice
clone_at "$ECHO_REPO" "$ECHO_SHA" echolocation
clone_at "$PHDOC_REPO" "$PHDOC_SHA" phdoc
clone_at "$PHCC_REPO" "$PHCC_SHA" phcc
clone_at "$PHST_REPO" "$PHST_SHA" phst
clone_at "$EMISE_TOOLS_REPO" "$EMISE_TOOLS_SHA" emise-tools
clone_at "$PSI_REPO" "$PSI_SHA" psi
RUST_PROJS="sq phext-lattice echolocation phdoc"
if [ "$PHEXTQL" = 1 ]; then
  clone_at "$PHEXTQL_REPO" "$PHEXTQL_SHA" phextql
  RUST_PROJS="$RUST_PROJS phextql"
fi
for p in $RUST_PROJS; do
  if [ ! -d "$B/vendor-$p" ]; then
    (cd "$B/src/$p" && cargo vendor "$B/vendor-$p" > "$B/vendor-config-$p.toml")
  fi
done
# vendored wheels: hashes are pins, not observations
[ "$(sha256sum vendor/wheels/phext-0.3.2-py3-none-any.whl | awk '{print $1}')" = "$PHEXT_WHL_SHA256" ] \
  || { echo "WHEEL HASH MISMATCH phext"; exit 1; }
[ "$(sha256sum vendor/wheels/xxhash-4.0.2-cp312-cp312-musllinux_1_2_x86_64.whl | awk '{print $1}')" = "$XXHASH_WHL_SHA256" ] \
  || { echo "WHEEL HASH MISMATCH xxhash"; exit 1; }
echo "wheels verified: phext-0.3.2 ($PHEXT_WHL_SHA256), xxhash-4.0.2 ($XXHASH_WHL_SHA256)"
# fleet-ssh.sh: take the first hub copy whose hash matches the pin
FLEETSSH=""
for cand in "$HOME"/*/deploy/fleet-ssh.sh "$HOME"/*/*/deploy/fleet-ssh.sh; do
  [ -f "$cand" ] || continue
  if [ "$(sha256sum "$cand" | awk '{print $1}')" = "$FLEETSSH_SHA256" ]; then FLEETSSH=$cand; break; fi
done
[ -n "$FLEETSSH" ] || { echo "NO fleet-ssh.sh COPY MATCHES PINNED HASH"; exit 1; }
echo "fleet-ssh.sh source: $FLEETSSH"

# ---------------------------------------------------------------- stage 2
say "stage 2: rust double build (musl, vendored, offline, podman)"
build_one() { # project bin run extra-args
  local p=$1 bin=$2 run=$3 extra=$4
  local epoch; epoch=$(git -C "$B/src/$p" log -1 --format=%ct)
  sed "s|$B/vendor-$p|/vendor|" "$B/vendor-config-$p.toml" > "$B/config-$p.toml"
  mkdir -p "$B/target-$p-$run" "$B/out$run"
  podman run --rm \
    -v "$B/src/$p:/src:ro" -v "$B/vendor-$p:/vendor:ro" \
    -v "$B/target-$p-$run:/target" -v "$B/out$run:/out" \
    -v "$B/config-$p.toml:/config.toml:ro" \
    -e SOURCE_DATE_EPOCH="$epoch" \
    "$RUST_IMAGE" sh -c "
      cp -a /src /work && cd /work && mkdir -p .cargo && cp /config.toml .cargo/config.toml &&
      export CARGO_TARGET_DIR=/target CARGO_INCREMENTAL=0 &&
      export RUSTFLAGS='--remap-path-prefix=/work=/build --remap-path-prefix=/vendor=/vendor -C strip=symbols' &&
      export CC_${RUST_TARGET//-/_}=gcc CXX_${RUST_TARGET//-/_}=g++ AR_${RUST_TARGET//-/_}=ar &&
      cargo build --release --offline --locked --target $RUST_TARGET $extra &&
      cp /target/$RUST_TARGET/release/$bin /out/$bin"
}
BINS="sq echolocate phext-edit phdoc"
[ "$PHEXTQL" = 1 ] && BINS="$BINS $PHEXTQL_BIN"
for run in 1 2; do
  build_one sq sq $run ""
  build_one echolocation echolocate $run "--bin echolocate"
  build_one phext-lattice phext-edit $run "--bin phext-edit"
  build_one phdoc phdoc $run ""
  [ "$PHEXTQL" = 1 ] && build_one phextql "$PHEXTQL_BIN" $run ""
done
for b in $BINS; do
  h1=$(sha256sum "$B/out1/$b" | awk '{print $1}')
  h2=$(sha256sum "$B/out2/$b" | awk '{print $1}')
  [ "$h1" = "$h2" ] && echo "REPRODUCIBLE $b $h1" || { echo "NONDETERMINISTIC $b: $h1 vs $h2"; exit 1; }
done

# ---------------------------------------------------------------- stage 2b
say "stage 2b: phcc double build (C, podman)"
build_phcc() { # run
  local run=$1
  local epoch; epoch=$(git -C "$B/src/phcc" log -1 --format=%ct)
  mkdir -p "$B/phcc-out$run" "$B/phcc-stage$run"
  podman run --rm \
    -v "$B/src/phcc:/src:ro" -v "$B/phcc-out$run:/out" -v "$B/phcc-stage$run:/stage" \
    -e SOURCE_DATE_EPOCH="$epoch" \
    "$RUST_IMAGE" sh -c "
      apk add -q make &&
      cp -a /src /work && cd /work &&
      ./configure --prefix=/usr/local --config-bcheck=no --config-musl &&
      make -j4 &&
      strip phcc &&
      make install DESTDIR=/stage &&
      cp phcc /out/phcc &&
      cp -a /stage/usr/local/. /out/install-tree/"
}
for run in 1 2; do build_phcc $run; done
h1=$(sha256sum "$B/phcc-out1/phcc" | awk '{print $1}')
h2=$(sha256sum "$B/phcc-out2/phcc" | awk '{print $1}')
[ "$h1" = "$h2" ] && echo "REPRODUCIBLE phcc $h1" || { echo "NONDETERMINISTIC phcc: $h1 vs $h2"; exit 1; }
if diff -r "$B/phcc-out1/install-tree" "$B/phcc-out2/install-tree" > /dev/null; then
  echo "REPRODUCIBLE phcc install tree"
else
  echo "PHCC INSTALL TREE DIFF:"; diff -r "$B/phcc-out1/install-tree" "$B/phcc-out2/install-tree" | head; exit 1
fi

# ---------------------------------------------------------------- stage 3
say "stage 3: base package probe (manifest input)"
podman run --rm -v "$REPO/base-packages.sh:/probe.sh:ro" "$BASE_IMAGE" sh /probe.sh > "$B/base-packages.txt"
cat "$B/base-packages.txt"

# ---------------------------------------------------------------- stage 4
say "stage 4: payload + manifest"
P=$REPO/payload
rm -rf "$P"
mkdir -p "$P/usr/local/bin" "$P/usr/lib/python3.12/site-packages" \
         "$P/opt/exocortex/fastloops" "$P/opt/exocortex/phst" \
         "$P/opt/exocortex/psi" "$P/opt/exocortex/tools"
install -m755 "$B/out1/sq" "$P/usr/local/bin/sq"
install -m755 "$B/out1/phext-edit" "$P/usr/local/bin/phext-edit"
install -m755 "$B/out1/echolocate" "$P/usr/local/bin/echolocate"
install -m755 "$B/out1/phdoc" "$P/usr/local/bin/phdoc"
[ "$PHEXTQL" = 1 ] && install -m755 "$B/out1/$PHEXTQL_BIN" "$P/usr/local/bin/$PHEXTQL_BIN"
# phcc: merge its staged /usr/local install tree (bin/phcc, lib/tcc/*, ...)
cp -a "$B/phcc-out1/install-tree/." "$P/usr/local/"
# vendored python wheels -> site-packages (stdlib zipfile extraction, no pip)
python3 -m zipfile -e vendor/wheels/phext-0.3.2-py3-none-any.whl "$P/usr/lib/python3.12/site-packages/"
python3 -m zipfile -e vendor/wheels/xxhash-4.0.2-cp312-cp312-musllinux_1_2_x86_64.whl "$P/usr/lib/python3.12/site-packages/"
# python tooling
install -m644 tools/phext_mailbox.py "$P/opt/exocortex/phext_mailbox.py"
install -m644 tools/phext_cli.py "$P/opt/exocortex/phext_cli.py"
install -m644 tools/parse_phext.py "$P/opt/exocortex/parse_phext.py"
for f in tools/fastloops/*; do install -m644 "$f" "$P/opt/exocortex/fastloops/"; done
# phst — source form: the phext-carried Rust toolchain + its python tools.
# No binary exists; phst ships as source (see manifest notes).
install -m644 "$B/src/phst/phst.phext.xz" "$P/opt/exocortex/phst/phst.phext.xz"
install -m644 "$B/src/phst/README.md" "$P/opt/exocortex/phst/README.md"
install -m644 "$B/src/phst/PATCHES.md" "$P/opt/exocortex/phst/PATCHES.md"
install -m644 "$B/src/phst/RECEIPTS.md" "$P/opt/exocortex/phst/RECEIPTS.md"
install -m644 "$B/src/phst/docs/DESIGN.md" "$P/opt/exocortex/phst/DESIGN.md"
mkdir -p "$P/opt/exocortex/phst/tools"
for f in "$B/src/phst/tools"/*.py; do install -m644 "$f" "$P/opt/exocortex/phst/tools/"; done
# psi — source form at its pin (founded 2026-11-28; today the repo carries
# its MIT LICENSE and nothing else — included in exactly that form).
(cd "$B/src/psi" && find . -path ./.git -prune -o -type f -print | while read -r f; do
  mkdir -p "$P/opt/exocortex/psi/$(dirname "$f")"
  install -m644 "$f" "$P/opt/exocortex/psi/$f"
done)
# script tooling
install -m755 "$B/src/emise-tools/phext/sq-ensure.sh" "$P/opt/exocortex/tools/sq-ensure.sh"
install -m755 "$FLEETSSH" "$P/opt/exocortex/tools/fleet-ssh.sh"
install -m755 verify.sh "$P/opt/exocortex/verify.sh"
{
  echo "GAIA - AUDIT CONTAINER MANIFEST"
  echo "built: $(date -u +%FT%TZ) on $(hostname) by build.sh (wbic16/gaia)"
  echo "base image: $BASE_IMAGE"
  echo "toolchain: $RUST_IMAGE (target $RUST_TARGET, cargo --offline --locked, vendored sources; phcc via its Makefile in the same image + apk make)"
  echo
  echo "COMPONENTS (binary builds are byte-identical across two independent builds)"
  printf 'sq           %s  %s @ %s  sha256 %s  %s bytes\n' "$SQ_VER" "$SQ_REPO" "$SQ_SHA" "$(sha256sum "$P/usr/local/bin/sq" | awk '{print $1}')" "$(stat -c%s "$P/usr/local/bin/sq")"
  printf 'phext-edit   %s  %s @ %s  sha256 %s  %s bytes\n' "$LATTICE_VER" "$LATTICE_REPO" "$LATTICE_SHA" "$(sha256sum "$P/usr/local/bin/phext-edit" | awk '{print $1}')" "$(stat -c%s "$P/usr/local/bin/phext-edit")"
  printf 'echolocate   %s  %s @ %s  sha256 %s  %s bytes\n' "$ECHO_VER" "$ECHO_REPO" "$ECHO_SHA" "$(sha256sum "$P/usr/local/bin/echolocate" | awk '{print $1}')" "$(stat -c%s "$P/usr/local/bin/echolocate")"
  printf 'phdoc        %s  %s @ %s  sha256 %s  %s bytes\n' "$PHDOC_VER" "$PHDOC_REPO" "$PHDOC_SHA" "$(sha256sum "$P/usr/local/bin/phdoc" | awk '{print $1}')" "$(stat -c%s "$P/usr/local/bin/phdoc")"
  printf 'phcc         %s  %s @ %s  sha256 %s  %s bytes (binary; full staged install tree merged under /usr/local — per-file hashes in the image inventory)\n' "$PHCC_VER" "$PHCC_REPO" "$PHCC_SHA" "$(sha256sum "$P/usr/local/bin/phcc" | awk '{print $1}')" "$(stat -c%s "$P/usr/local/bin/phcc")"
  if [ "$PHEXTQL" = 1 ]; then
    printf 'phextql      %s  %s @ %s  sha256 %s  %s bytes\n' "$PHEXTQL_VER" "$PHEXTQL_REPO" "$PHEXTQL_SHA" "$(sha256sum "$P/usr/local/bin/$PHEXTQL_BIN" | awk '{print $1}')" "$(stat -c%s "$P/usr/local/bin/$PHEXTQL_BIN")"
  else
    echo "phextql      PENDING — the PhextQL finish (task 23.5.9/8.7.10/6.6.8) has not landed; this image is NOT a shippable gaia (see build.sh stage 7)"
  fi
  echo "libphext     $LIBPHEXT_VER  $LIBPHEXT_REPO @ $LIBPHEXT_SHA  (library - linked into the Rust binaries per their Cargo.lock files; no standalone artifact)"
  echo "phst         source form  $PHST_REPO @ $PHST_SHA  (/opt/exocortex/phst/: phst.phext.xz sha256 $PHST_SEAL_SHA256, tools/, docs — phst is the phext-carried Rust toolchain; it ships no binary. tools/phst_members.py additionally requires the tree_sitter package, which is NOT vendored here)"
  echo "psi          source form  $PSI_REPO @ $PSI_SHA  (/opt/exocortex/psi/: the repo at its founding pin carries its MIT LICENSE and nothing else — included in exactly that form)"
  echo "phext (py)   0.3.2 wheel  sha256 $PHEXT_WHL_SHA256  (wbic16/libphext-py @ e773fe0a2281408e8cefbd44bf07480986d34b6a's published wheel; vendored in vendor/wheels/, extracted to /usr/lib/python3.12/site-packages — phext_mailbox.py imports it; the mailbox tool is NOT stdlib-only)"
  echo "xxhash (py)  4.0.2 wheel  sha256 $XXHASH_WHL_SHA256  (runtime dependency of the phext wheel; vendored alongside it)"
  echo "phext_mailbox.py  unversioned (tools/phext_mailbox.py)  sha256 $(sha256sum "$P/opt/exocortex/phext_mailbox.py" | awk '{print $1}')"
  echo "phext_cli.py      unversioned (tools/phext_cli.py, from ~/workspace/phext — that tree is not a git repo)  sha256 $(sha256sum "$P/opt/exocortex/phext_cli.py" | awk '{print $1}')"
  echo "parse_phext.py    unversioned (tools/parse_phext.py, phext_cli.py's only dependency)  sha256 $(sha256sum "$P/opt/exocortex/parse_phext.py" | awk '{print $1}')"
  echo "fastloops tooling unversioned (tools/fastloops/) - per-file sha256 in the image inventory"
  echo "sq-ensure.sh      from $EMISE_TOOLS_REPO @ $EMISE_TOOLS_SHA (phext/sq-ensure.sh)  sha256 $(sha256sum "$P/opt/exocortex/tools/sq-ensure.sh" | awk '{print $1}')"
  echo "fleet-ssh.sh      sha256 $FLEETSSH_SHA256  (bickford-llama-ranch deploy tooling; that repo has no GitHub remote — every copy verified byte-identical under this hash)"
  echo "verify.sh    sha256 $(sha256sum "$P/opt/exocortex/verify.sh" | awk '{print $1}')"
  echo
  echo "BASE IMAGE PACKAGES (base + python3 + musl-dev, from /lib/apk/db/installed at probe time)"
  cat "$B/base-packages.txt"
} > "$P/opt/exocortex/MANIFEST.txt"
cat "$P/opt/exocortex/MANIFEST.txt"

# ---------------------------------------------------------------- stage 5
say "stage 5: image double build + inventory comparison"
inventory() { # image rootfs-dir outfile
  local cid; cid=$(podman create "$1")
  rm -rf "$2"; mkdir -p "$2"
  podman export "$cid" | tar -xf - -C "$2"
  podman rm "$cid" > /dev/null
  (cd "$2" && { find . -type f | sort | while read -r f; do
      printf '%s  %s  %s\n' "$(sha256sum "$f" | awk '{print $1}')" "$(stat -c%s "$f")" "${f#./}"
    done; } > "$3")
  (cd "$2" && find . -type l | sort | while read -r f; do
      printf 'SYMLINK  %s -> %s\n' "${f#./}" "$(readlink "$f")"
    done >> "$3")
}
podman build --no-cache -t gaia:audit1 -f Containerfile .
podman build --no-cache -t gaia:audit2 -f Containerfile .
inventory gaia:audit1 "$REPO/rootfs1" "$ART/inventory-build1.txt"
inventory gaia:audit2 "$REPO/rootfs2" "$ART/inventory-build2.txt"
if diff -q "$ART/inventory-build1.txt" "$ART/inventory-build2.txt" > /dev/null; then
  echo "IMAGE INVENTORIES IDENTICAL ($(grep -c . "$ART/inventory-build1.txt") entries)"
else
  echo "IMAGE INVENTORY DIFF:"; diff "$ART/inventory-build1.txt" "$ART/inventory-build2.txt" | head -40; exit 1
fi
awk -F: '/^P:/{p=$2} /^V:/{print p"-"$2}' "$REPO/rootfs1/lib/apk/db/installed" | sort > "$B/base-packages-actual.txt"
diff "$B/base-packages.txt" "$B/base-packages-actual.txt" \
  && echo "BASE PACKAGES MATCH MANIFEST" || { echo "BASE PACKAGE DRIFT vs manifest probe"; exit 1; }

# ---------------------------------------------------------------- stage 6
say "stage 6: verify inside the shipped image"
podman run --rm --shm-size=1g gaia:audit1 /opt/exocortex/verify.sh \
  | tee "$ART/verify-output.txt"
grep -q 'VERIFY: GREEN' "$ART/verify-output.txt" || { echo "VERIFY NOT GREEN"; exit 1; }

# ---------------------------------------------------------------- stage 7
say "stage 7: artifacts"
cp "$P/opt/exocortex/MANIFEST.txt" "$ART/MANIFEST.txt"
podman image inspect gaia:audit1 > "$ART/image-inspect.json"
python3 - "$ART/image-inspect.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))[0]
print("image id:", d["Id"])
print("size:", d["Size"], "bytes")
for l in d["RootFS"]["Layers"]:
    print("layer:", l)
PYEOF
if [ "$PHEXTQL" = 1 ]; then
  podman save gaia:audit1 -o "$ART/gaia-alpine.tar"
  sha256sum "$ART/gaia-alpine.tar" | tee "$ART/gaia-alpine.tar.sha256"
  echo "FINAL TARBALL EMITTED"
else
  echo "PHEXTQL PENDING: final tarball WITHHELD — gaia does not ship without phextql."
  echo "Everything else (double build, inventories, verify) is complete and in $ART"
fi
echo "ARTIFACTS IN $ART"
ls -la "$ART"
echo "BUILD-SH-DONE"
