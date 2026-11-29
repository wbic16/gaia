#!/usr/bin/env python3
"""Run ON a node: aggregate ~/.local/state/phext-fastloop/metrics.log for a window.
Usage: aggregate_metrics.py <window_minutes> — prints one JSON line. Metadata only."""
import json, re, socket, sys, time
from datetime import datetime, timezone

mins = int(sys.argv[1]) if len(sys.argv) > 1 else 10
cutoff = time.time() - mins * 60
pat = re.compile(r'^(\S+) target=(\S+) http=(\d+) ms=(\d+)')
per = {}
total = 0
path = '/home/wbic16/.local/state/phext-fastloop/metrics.log'
try:
    lines = open(path).read().splitlines()
except FileNotFoundError:
    lines = []
for ln in lines:
    m = pat.match(ln)
    if not m:
        continue
    ts = datetime.strptime(m.group(1), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp()
    if ts < cutoff:
        continue
    tgt, code, ms = m.group(2), int(m.group(3)), int(m.group(4))
    d = per.setdefault(tgt, {'n': 0, 'ms': [], 'codes': {}})
    d['n'] += 1
    d['ms'].append(ms)
    d['codes'][str(code)] = d['codes'].get(str(code), 0) + 1
    total += 1
out = {'node': socket.gethostname(), 'window_min': mins, 'total_polls': total, 'targets': {}}
for tgt, d in per.items():
    arr = sorted(d['ms'])
    n = len(arr)
    out['targets'][tgt] = {
        'n': n, 'codes': d['codes'],
        'ms_avg': round(sum(arr) / n, 1) if n else 0,
        'ms_p50': arr[n // 2] if n else 0,
        'ms_p95': arr[min(n - 1, int(n * 0.95))] if n else 0,
        'ms_max': arr[-1] if n else 0}
print(json.dumps(out))
