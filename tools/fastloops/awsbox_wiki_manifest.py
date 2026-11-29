#!/usr/bin/env python3
"""phext-fastloop wiki manifest on awsbox. Metadata ONLY: per-book size/mtime/sha256.
Never opens a book for reading beyond hashing bytes; never emits content.
GET /wiki-manifest.json. Python stdlib only. Binds to the awsbox tailnet IP."""
import hashlib, json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DATA = '/home/wbic16/nova-fox-wiki/data'
BOOKS = {'wiki': 'wiki.phext', 'feedback': 'feedback.phext'}
BIND = ('100.78.221.38', 18777)

def manifest():
    out = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'books': {}}
    for book, fn in BOOKS.items():
        p = os.path.join(DATA, fn)
        try:
            st = os.stat(p)
            h = hashlib.sha256()
            with open(p, 'rb') as f:
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    h.update(chunk)
            out['books'][book] = {'size': st.st_size, 'mtime': int(st.st_mtime), 'sha256': h.hexdigest()}
        except FileNotFoundError:
            out['books'][book] = None
    return out

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_GET(self):
        if self.path == '/wiki-manifest.json':
            body = json.dumps(manifest()).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()

if __name__ == '__main__':
    ThreadingHTTPServer(BIND, H).serve_forever()
