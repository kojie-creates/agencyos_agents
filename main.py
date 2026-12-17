#!/usr/bin/env python3
"""AgencyOS Compliance Dashboard - HTTP Server (Development)"""

import os
import sys
from http.server import SimpleHTTPRequestHandler, HTTPServer
from pathlib import Path

def serve():
    base_path = Path("client/build").resolve()
    
    if not (base_path / "index.html").exists():
        print(f"Error: index.html not found in {base_path}", file=sys.stderr)
        sys.exit(1)
    
    handler_class = SimpleHTTPRequestHandler
    
    server_address = ('', 8090)
    httpd = HTTPServer(server_address, handler_class)
    
    print(f"Starting Compliance Dashboard Server")
    print(f"  Served from: {base_path}")
    print(f"  http://localhost:8090/")
    print()
    print("Press Ctrl+C to stop the server")
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()

if __name__ == "__main__":
    serve()
