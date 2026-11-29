#!/usr/bin/env python3
"""phext-fastloop node poller. Deterministic; metadata ONLY; no LLM anywhere.
Every 15 s: fetch hub inbox manifest + awsbox wiki manifest, time a HEAD to the
Nova Wiki public face (fox.phext.io), diff against the persisted seen-set, and
for each NEW inbox reply or CHANGED wiki book: log metadata and POST a
metadata-only dispatch note to the hub (lands in Emise's /chat inbox).
Back-off: 3 consecutive failures on any target doubles the interval (cap 240 s)
until a clean cycle restores 15 s. State persists across restarts."""
import json, os, socket, sys, time, urllib.request, urllib.error

HUB = 'http://100.88.154.1:18777'
AWS = 'http://100.78.221.38:18777'
PHEXT_URL = 'https://fox.phext.io/'
STATE_DIR = os.path.expanduser('~/.local/state/phext-fastloop')
STATE = os.path.join(STATE_DIR, 'seen.json')
METRICS = os.path.join(STATE_DIR, 'metrics.log')
EVENTS = os.path.join(STATE_DIR, 'events.log')
NODE = socket.gethostname()
BASE_INTERVAL = 15

def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

def log(path, line):
    with open(path, 'a') as f:
        f.write(line + '\n')

def fetch(url, method='GET', data=None, timeout=10):
    t0 = time.time()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, (time.time() - t0) * 1000.0, body
    except urllib.error.HTTPError as e:
        return e.code, (time.time() - t0) * 1000.0, b''
    except Exception:
        return 0, (time.time() - t0) * 1000.0, b''

def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return None

def save_state(st):
    tmp = STATE + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(st, f)
    os.rename(tmp, STATE)

def dispatch(kind, **kw):
    rec = {'from_node': NODE, 'kind': kind, 'ts': now()}
    rec.update(kw)
    fetch(HUB + '/dispatch', method='POST',
          data=json.dumps(rec).encode(), timeout=10)

def cycle(st, first_run=False):
    """Returns count of failed targets this cycle. On first_run, the seen-set
    is baselined silently (no dispatches) and fastloop dispatch notes are
    always ignored as detection targets (they are outputs, not replies)."""
    fails = 0
    # 1. Hub inbox manifest
    code, ms, body = fetch(HUB + '/manifest.json')
    log(METRICS, '%s target=hub_manifest http=%d ms=%.0f' % (now(), code, ms))
    if code == 200 and body:
        try:
            man = json.loads(body)
            for seat, items in man.get('inboxes', {}).items():
                seen = st['inbox'].get(seat, [])
                seen_set = set(seen)
                names = [i['name'] for i in items]
                for i in items:
                    if '-fastloop@' in i['name']:
                        continue
                    if first_run:
                        continue
                    if i['name'] not in seen_set:
                        log(EVENTS, '%s event=new_reply seat=%s name=%s size=%d' % (now(), seat, i['name'], i['size']))
                        dispatch('new_reply', seat=seat, name=i['name'], size=i['size'])
                st['inbox'][seat] = names
        except Exception:
            fails += 1
    else:
        fails += 1
    # 2. awsbox wiki manifest
    code, ms, body = fetch(AWS + '/wiki-manifest.json')
    log(METRICS, '%s target=wiki_manifest http=%d ms=%.0f' % (now(), code, ms))
    if code == 200 and body:
        try:
            man = json.loads(body)
            for book, meta in man.get('books', {}).items():
                if meta is None:
                    continue
                prev = st['wiki'].get(book)
                if not first_run and prev is not None and prev != meta['sha256']:
                    log(EVENTS, '%s event=wiki_change book=%s size=%d sha256=%s' % (now(), book, meta['size'], meta['sha256'][:16]))
                    # Privacy: feedback book dispatches carry counts/timestamps only (no hash).
                    if book == 'feedback':
                        dispatch('wiki_change', book=book, size=meta['size'])
                    else:
                        dispatch('wiki_change', book=book, size=meta['size'], sha256=meta['sha256'][:16])
                st['wiki'][book] = meta['sha256']
        except Exception:
            fails += 1
    else:
        fails += 1
    # 3. phext.tech public face timing (the load Will asked to measure)
    code, ms, _ = fetch(PHEXT_URL, method='HEAD', timeout=10)
    log(METRICS, '%s target=phext_tech http=%d ms=%.0f' % (now(), code, ms))
    if code == 0 or code >= 500:
        fails += 1
    save_state(st)
    return fails

def main():
    os.makedirs(STATE_DIR, exist_ok=True)
    st = load_state()
    first_run = st is None
    if first_run:
        st = {'inbox': {}, 'wiki': {}}
    interval = BASE_INTERVAL
    consec_fail_cycles = 0
    log(EVENTS, '%s event=loop_start node=%s interval=%d' % (now(), NODE, interval))
    while True:
        t0 = time.time()
        try:
            fails = cycle(st, first_run)
            if first_run:
                log(EVENTS, '%s event=baseline node=%s (seen-set baselined silently)' % (now(), NODE))
                first_run = False
        except Exception as e:
            fails = 1
            log(EVENTS, '%s event=cycle_error err=%s' % (now(), type(e).__name__))
        if fails:
            consec_fail_cycles += 1
            if consec_fail_cycles >= 3:
                interval = min(interval * 2, 240)
                log(EVENTS, '%s event=backoff interval=%d' % (now(), interval))
                consec_fail_cycles = 0
        else:
            consec_fail_cycles = 0
            if interval != BASE_INTERVAL:
                interval = BASE_INTERVAL
                log(EVENTS, '%s event=backoff_clear interval=%d' % (now(), interval))
        elapsed = time.time() - t0
        time.sleep(max(1.0, interval - elapsed))

if __name__ == '__main__':
    main()
