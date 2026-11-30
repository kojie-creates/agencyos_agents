# Standalone: dev utility. Serves project root over HTTP on port 8000.
# Not wired into production runtime. Intentional standalone.
from http.server import SimpleHTTPRequestHandler, HTTPServer
from pathlib import Path
import os

PORT = 8000

# Serve from project root (innerlight_v_next/)
ROOT = Path(__file__).resolve().parents[2]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)


def run():
    print(f"Serving artifacts at http://localhost:{PORT}")
    print(f"Root: {ROOT}")
    server = HTTPServer(("localhost", PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    run()
