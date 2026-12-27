#!/usr/bin/env python3
import http.server
import socketserver
import mimetypes
import os

PORT = 8090
BUILD_DIR = os.path.abspath('client/build')

mimetypes.init()
for ext, ctype in [('.html', 'text/html'), ('.css', 'text/css'), ('.js', 'text/javascript')]:
    mimetypes.add_type(ctype, ext)

class SPAHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args): pass

    def do_GET(self):
        path = self.path.split("?")[0] if "?" in self.path else self.path
        try:
            with open(BUILD_DIR + "/" + path.lstrip("/"), "rb") as f:
                ct = mimetypes.guess_type(path)[0] or "text/html"
                self.send_response(200)
                self.send_header("Content-Type", ct)
                self.end_headers()
                self.wfile.write(f.read())
        except FileNotFoundError:
            with open(BUILD_DIR + "/index.html", "rb") as f:
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(f.read())

with socketserver.TCPServer(("", PORT), SPAHandler) as s:
    print(f"http://localhost:{PORT}")
    s.serve_forever()
