#!/bin/bash
# install_on_node.sh [hub|awsbox|node] — run ON the target node.
# Expects the fastloops files already copied into ~/phext-fastloop-src/.
# Uses system systemd when passwordless sudo exists; falls back to a
# systemd USER service when it does not (e.g. awsbox).
set -e
VARIANT=${1:-node}
SRC=$HOME/phext-fastloop-src
DST=$HOME/phext-fastloop
mkdir -p "$DST" "$HOME/.local/state/phext-fastloop"
cp "$SRC/phext_fastloop.py" "$DST/"
case "$VARIANT" in
  hub)   cp "$SRC/hub_manifest_server.py" "$DST/MANIFEST_SERVER.py" ;;
  awsbox) cp "$SRC/awsbox_wiki_manifest.py" "$DST/MANIFEST_SERVER.py" ;;
esac
if sudo -n true 2>/dev/null; then
  MODE=system
  sed "s|/home/wbic16|$HOME|g" "$SRC/phext-fastloop.service" > /tmp/phext-fastloop.service
  sudo cp /tmp/phext-fastloop.service /etc/systemd/system/phext-fastloop.service
  if [ "$VARIANT" != "node" ]; then
    sed "s|/home/wbic16|$HOME|g" "$SRC/phext-fastloop-manifest.service" > /tmp/phext-fastloop-manifest.service
    sudo cp /tmp/phext-fastloop-manifest.service /etc/systemd/system/phext-fastloop-manifest.service
  fi
  sudo systemctl daemon-reload
  [ "$VARIANT" != "node" ] && sudo systemctl enable --now phext-fastloop-manifest.service
  sudo systemctl enable --now phext-fastloop.service
else
  MODE=user
  mkdir -p "$HOME/.config/systemd/user"
  sed -e "s|/home/wbic16|$HOME|g" -e 's|WantedBy=multi-user.target|WantedBy=default.target|' -e '/^User=/d' "$SRC/phext-fastloop.service" > "$HOME/.config/systemd/user/phext-fastloop.service"
  if [ "$VARIANT" != "node" ]; then
    sed -e "s|/home/wbic16|$HOME|g" -e 's|WantedBy=multi-user.target|WantedBy=default.target|' -e '/^User=/d' "$SRC/phext-fastloop-manifest.service" > "$HOME/.config/systemd/user/phext-fastloop-manifest.service"
  fi
  systemctl --user daemon-reload
  [ "$VARIANT" != "node" ] && systemctl --user enable --now phext-fastloop-manifest.service
  systemctl --user enable --now phext-fastloop.service
  loginctl show-user "$USER" -p Linger 2>/dev/null || true
fi
sleep 2
echo "== mode: $MODE =="
if [ "$MODE" = system ]; then
  systemctl is-active phext-fastloop.service || true
  [ "$VARIANT" != "node" ] && systemctl is-active phext-fastloop-manifest.service || true
else
  systemctl --user is-active phext-fastloop.service || true
  [ "$VARIANT" != "node" ] && systemctl --user is-active phext-fastloop-manifest.service || true
fi
hostname
