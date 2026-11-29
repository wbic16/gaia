#!/bin/bash
# rollout.sh — deploy phext-fastloop (node variant) to each ranch node directly.
RESULTS=$HOME/workspace/provider-mailboxes/fastloops/rollout-results.txt
: > "$RESULTS"
NODES="
ashfall-haven 100.102.119.123
best-willow 100.107.167.84
delta-wood 100.89.93.55
elven-path 100.120.211.72
free-fall 100.74.202.8
great-white 100.124.146.124
halycon-vector 100.127.194.115
jacked-kite 100.82.52.27
kaleidoscope-one 100.90.192.78
lighthouse-omen 100.112.181.52
logos-prime 100.107.204.62
moon-beam 100.115.80.55
ni-knight 100.93.140.59
orchid-flow 100.65.205.17
plain-view 100.71.109.124
quacked-hill 100.109.77.116
rock-mountain 100.69.163.95
scroll-central 100.69.30.79
uncanny-valley 100.103.106.5
west-lincoln 100.80.198.30
yeet-max 100.98.16.99
"
SSHARR=(-i "$HOME/.ssh/id_ed25519" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=12 -o StrictHostKeyChecking=accept-new -o "ProxyCommand=nc -X connect -x hatch-egress-proxy:3130 %h %p")
echo "$NODES" | while read -r name ip; do
  [ -z "$name" ] && continue
  if ! ssh "${SSHARR[@]}" wbic16@$ip true </dev/null 2>/dev/null; then
    echo "$name $ip SSH-FAIL" >> "$RESULTS"; continue
  fi
  if ! scp -q "${SSHARR[@]}" /tmp/fastloops.tgz wbic16@$ip:/tmp/fastloops.tgz 2>/dev/null </dev/null; then
    echo "$name $ip SCP-FAIL" >> "$RESULTS"; continue
  fi
  out=$(ssh "${SSHARR[@]}" wbic16@$ip 'mkdir -p ~/phext-fastloop-src && tar xzf /tmp/fastloops.tgz -C ~/phext-fastloop-src && bash ~/phext-fastloop-src/install_on_node.sh node' </dev/null 2>&1 | tail -4 | tr '\n' ' ')
  echo "$name $ip DEPLOYED :: $out" >> "$RESULTS"
done
echo "ROLLOUT-DONE" >> "$RESULTS"
