#!/usr/bin/env python3
"""phext-fastloop hub manifest service. Metadata ONLY.
GET  /manifest.json -> seat inbox file metadata (name/size/mtime) for /chat seats.
POST /dispatch      -> writes a metadata-only dispatch note into Emise's /chat inbox.
Binds to the hub tailnet IP only. Python stdlib only."""
import json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CHAT = '/chat'
SEATS = ['argon', 'claude', 'emi', 'emise', 'grok', 'penelope', 'theia']
DISPATCH_DIR = '/chat/emise/inbox'
BIND = ('100.88.154.1', 18777)

def manifest():
    out = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'inboxes': {}}
    for s in SEATS:
        d = os.path.join(CHAT, s, 'inbox')
        items = []
        try:
            for n in sorted(os.listdir(d)):
                p = os.path.join(d, n)
                if os.path.isfile(p):
                    st = os.stat(p)
                    items.append({'name': n, 'size': st.st_size, 'mtime': int(st.st_mtime)})
        except FileNotFoundError:
            pass
        out['inboxes'][s] = items
    return out

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_GET(self):
        if self.path == '/manifest.json':
            body = json.dumps(manifest()).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()
    def do_POST(self):
        if self.path != '/dispatch':
            self.send_response(404); self.end_headers(); return
        try:
            n = int(self.headers.get('Content-Length', '0'))
            rec = json.loads(self.rfile.read(min(n, 65536)) or b'{}')
        except Exception:
            self.send_response(400); self.end_headers(); return
        # Whitelist metadata fields only; anything else is dropped.
        keep = {k: rec.get(k) for k in ('from_node', 'kind', 'seat', 'name', 'book', 'sha256', 'size', 'ts') if rec.get(k) is not None}
        ts = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
        node = str(keep.get('from_node', 'unknown')).replace('/', '_')
        kind = str(keep.get('kind', 'event')).replace('/', '_')
        fname = '%s-fastloop@%s-%s.md' % (ts, node, kind)
        lines = ['from: fastloop@%s' % node, 're: fastloop dispatch — %s' % kind, '']
        for k in sorted(keep):
            lines.append('%s: %s' % (k, keep[k]))
        lines.append('note: metadata only; detected by the phext-fastloop poller; content not read.')
        tmp = os.path.join(DISPATCH_DIR, '.tmp-' + fname)
        with open(tmp, 'w') as f:
            f.write('\n'.join(lines) + '\n')
        os.rename(tmp, os.path.join(DISPATCH_DIR, fname))
        body = b'{"ok":true}'
        self.send_response(202)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == '__main__':
    ThreadingHTTPServer(BIND, H).serve_forever()
