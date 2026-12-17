#!/usr/bin/env python3
"""Simple SPA-aware static file server for React app."""

import http.server
import os
import mimetypes
from pathlib import Path

BUILD_DIR = Path(__file__).parent.parent / "client" / "build"

# Enable directory listing (not needed, but ensures access)
os.makedirs(BUILD_DIR, exist_ok=True)

class SPAHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BUILD_DIR, **kwargs)
    
    def do_GET(self):
        # Always serve index.html for any path (React Router SPA pattern)
        try:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(open("index.html", "rb").read())
        except FileNotFoundError:
            # Fall back to serving the actual file if it exists
            super().do_GET()
    
    def log_message(self, format, *args):
        # Suppress default logging or customize
        pass

if __name__ == "__main__":
    port = 8090
    print(f"Starting SPA server on http://localhost:{port}")
    server = http.server.HTTPServer(("", port), SPAHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.shutdown()
