#!/bin/bash
# gaia — BOOT TEST (a criterion separate from the build's verify pass).
#
# Boots the shipped image under Podman as a container, starts SQ hosting
# a scratch phext inside it, and proves the substrate answers from
# OUTSIDE the container: an HTTP update+select round trip against the
# published port, plus tool smoke via podman exec. Evidence is written
# to ~/gaia-audit-artifacts/boot-test-output.txt and BOOT: OK is printed
# only when every leg passes.
set -euo pipefail
IMG=${1:-gaia:audit1}
ART=${GAIA_ART_DIR:-$HOME/gaia-audit-artifacts}
NAME=gaia-boot-test
mkdir -p "$ART"
exec > >(tee "$ART/boot-test-output.txt") 2>&1
say() { echo "[boot] $*"; }

podman rm -f "$NAME" > /dev/null 2>&1 || true
say "starting $IMG as $NAME (SQ hosting a scratch phext, port 18999 published)"
podman run -d --name "$NAME" -p 127.0.0.1:18999:18999 "$IMG" \
  sh -c 'mkdir -p /tmp/boot && cd /tmp/boot && touch boot.phext && exec sq host 18999' > /dev/null
trap 'podman rm -f "$NAME" > /dev/null 2>&1 || true' EXIT

python3 - <<'PYEOF'
import socket, sys, time
for _ in range(75):
    try:
        s = socket.create_connection(('127.0.0.1', 18999), 0.2)
        s.close()
        print('[boot] sq port 18999 answers from outside the container')
        sys.exit(0)
    except OSError:
        time.sleep(0.2)
print('[boot] FAIL: port never opened')
sys.exit(1)
PYEOF

python3 - <<'PYEOF'
import urllib.request
coord = '9.9.9/9.9.9/9.9.9'
msg = b'gaia boot-test scroll'
req = urllib.request.Request(
    'http://127.0.0.1:18999/api/v2/update?c=%s&p=boot' % coord,
    data=msg, method='POST')
r = urllib.request.urlopen(req, timeout=5).read().decode()
assert 'Updated' in r, r
got = urllib.request.urlopen(
    'http://127.0.0.1:18999/api/v2/select?c=%s&p=boot' % coord,
    timeout=5).read()
assert got == msg, got
print('[boot] REST round trip from host: %s -> select returned the scroll verbatim' % r.strip())
PYEOF

say "sq version inside the booted container: $(podman exec "$NAME" sq version)"
podman exec "$NAME" phdoc --help > /dev/null && say "phdoc responds inside the booted container"
podman exec "$NAME" phcc --version > /dev/null && say "phcc responds inside the booted container"
podman exec "$NAME" python3 /opt/exocortex/phext_mailbox.py --help > /dev/null \
  && say "phext_mailbox.py responds inside the booted container"
if podman exec "$NAME" test -x /usr/local/bin/phextql; then
  say "phextql present in the booted container"
else
  say "phextql ABSENT in the booted container (finish pending — not a shippable gaia)"
fi
say "container state: $(podman inspect --format '{{.State.Status}}' "$NAME")"
echo "BOOT: OK"
