#!/bin/sh
# gaia — in-container verify pass.
# Run INSIDE the audit container:  /opt/exocortex/verify.sh
# Prints VERIFY: GREEN only if every check passes.
set -u
FAIL=0
note() { echo "[verify] $*"; }
bad() { echo "[verify] FAIL: $*"; FAIL=1; }
W=/tmp/gaia-verify
rm -rf "$W"; mkdir -p "$W"; cd "$W" || exit 1
export HOME="$W"

note "python: $(python3 --version 2>&1)"
note "os: $(cat /etc/alpine-release 2>/dev/null)"

# --- version-class checks -------------------------------------------------
V=$(sq version 2>&1 | head -1)
[ "$V" = "0.6.3" ] && note "sq version: $V" || bad "sq version: got '$V'"

phext-edit --help > pe.help 2>&1
grep -q 'phext-edit' pe.help && note "phext-edit --help ok" || bad "phext-edit --help"

timeout 5 echolocate > ec.usage 2>&1
grep -q 'usage: echolocate' ec.usage && note "echolocate usage ok" || bad "echolocate usage"

phdoc --help > phdoc.help 2>&1
grep -qi 'phdoc' phdoc.help && note "phdoc --help ok" || bad "phdoc --help"

# --- phcc: compile and run a C program -------------------------------------
printf '#include <stdio.h>\nint main(void){printf("phcc-ok\\n");return 0;}\n' > hello.c
if phcc -o hello hello.c > phcc.log 2>&1 && [ "$(./hello)" = "phcc-ok" ]; then
  note "phcc compiles and runs hello.c"
else
  bad "phcc hello.c: $(cat phcc.log)"
fi

# --- echolocate demo round trip (probe -> answer over a scratch medium) ---
mkdir demo && cd demo || bad "demo cd"
# probe and answer are polling processes by design (answer keeps listening
# after echoing); both run under timeout and are judged by their output.
timeout 20 echolocate probe > probe.log 2>&1
grep -q 'emitted probe' probe.log && note "echolocate probe ok" || bad "echolocate probe: $(cat probe.log)"
timeout 20 echolocate answer > answer.log 2>&1
grep -q 'echoed probe' answer.log && note "echolocate answer echoed the probe" || bad "echolocate answer: $(cat answer.log)"
cd ..

# --- SQ REST round trip on a scratch phext --------------------------------
touch audit.phext
sq host 18999 > sq.log 2>&1 &
SQPID=$!
python3 - <<'PYEOF'
import socket, sys, time
for _ in range(50):
    try:
        s = socket.create_connection(('127.0.0.1', 18999), 0.2)
        s.close()
        sys.exit(0)
    except OSError:
        time.sleep(0.2)
sys.exit(1)
PYEOF
[ $? -eq 0 ] || bad "sq host did not open port 18999"
python3 - <<'PYEOF'
import urllib.request
coord = '1.1.1/1.1.1/1.1.1'
msg = b'audit round-trip scroll'
req = urllib.request.Request(
    'http://127.0.0.1:18999/api/v2/update?c=%s&p=audit' % coord,
    data=msg, method='POST')
r = urllib.request.urlopen(req, timeout=5).read().decode()
assert 'Updated' in r, r
got = urllib.request.urlopen(
    'http://127.0.0.1:18999/api/v2/select?c=%s&p=audit' % coord,
    timeout=5).read()
assert got == msg, got
print('[verify] sq REST round-trip ok: %s -> select returned the scroll verbatim' % r.strip())
PYEOF
[ $? -eq 0 ] || bad "sq REST round-trip"
kill $SQPID 2>/dev/null

# --- python tooling ---------------------------------------------------------
python3 /opt/exocortex/phext_mailbox.py --help > /dev/null 2>&1 \
  && note "phext_mailbox.py --help ok (phext + xxhash wheels import)" \
  || bad "phext_mailbox.py --help"
python3 -c 'import phext.phext, phext.coordinate, xxhash' \
  && note "phext + xxhash packages import ok" || bad "phext/xxhash import"

printf 'hello scroll\n' > cli.phext
python3 /opt/exocortex/phext_cli.py toc cli.phext > cli.toc 2>&1
grep -q '1.1.1/1.1.1/1.1.1' cli.toc && note "phext_cli.py toc ok" \
  || bad "phext_cli.py toc: $(cat cli.toc)"
GOT=$(python3 /opt/exocortex/phext_cli.py get cli.phext 1.1.1/1.1.1/1.1.1 2>&1)
[ "$GOT" = "hello scroll" ] && note "phext_cli.py get ok" || bad "phext_cli.py get: '$GOT'"

python3 -m py_compile \
  /opt/exocortex/fastloops/phext_fastloop.py \
  /opt/exocortex/fastloops/hub_manifest_server.py \
  /opt/exocortex/fastloops/awsbox_wiki_manifest.py \
  /opt/exocortex/fastloops/aggregate_metrics.py \
  && note "fastloops tools compile ok" || bad "fastloops py_compile"

# --- phst (source form) ------------------------------------------------------
python3 -m py_compile /opt/exocortex/phst/tools/*.py \
  && note "phst tools compile ok" || bad "phst py_compile"
[ -f /opt/exocortex/phst/phst.phext.xz ] \
  && note "phst seal present: $(stat -c%s /opt/exocortex/phst/phst.phext.xz) bytes" \
  || bad "phst seal missing"

# --- psi (source form) -------------------------------------------------------
grep -q 'MIT License' /opt/exocortex/psi/LICENSE 2>/dev/null \
  && note "psi source form present (LICENSE at pin)" || bad "psi source form missing"

# --- phextql (only when the finished binary is in the image) -----------------
if [ -x /usr/local/bin/phextql ]; then
  if [ -f /opt/exocortex/phextql-smoke.sh ]; then
    sh /opt/exocortex/phextql-smoke.sh && note "phextql smoke ok" || bad "phextql smoke"
  else
    phextql --help > pql.help 2>&1
    grep -qi 'phextql\|usage' pql.help && note "phextql --help ok" || bad "phextql --help"
  fi
else
  note "phextql not in this image (finish pending) — image is not a shippable gaia"
fi

if [ $FAIL -eq 0 ]; then echo "VERIFY: GREEN"; else echo "VERIFY: FAIL"; fi
exit $FAIL
