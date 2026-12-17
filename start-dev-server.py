#!/usr/bin/env python3
"""AgencyOS Compliance Dashboard - HTTP Server (Development) with SPA fallback"""

import os
import sys
from http.server import SimpleHTTPRequestHandler, HTTPServer
from pathlib import Path

class SPALoaderHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        # For root path, serve index.html
        if self.path == '/':
            self.path = '/index.html'
        
        path = self.path.split('?')[0] if '?' in self.path else self.path
        
        try:
            full_path = os.path.join(os.getcwd(), 'client', 'build', path.lstrip('/'))
            if os.path.exists(full_path):
                with open(full_path, 'rb') as f:
                    content = f.read()
                    ctype = self.guess_type(path) or 'text/html'
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.end_headers()
                    self.wfile.write(content)
            else:
                # SPA fallback - serve index.html for any unknown path
                with open(os.path.join(os.getcwd(), 'client', 'build', 'index.html'), 'rb') as f:
                    content = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(content)
        except Exception as e:
            self.send_error(500, str(e))

    def do_HEAD(self):
        path = self.path.split('?')[0] if '?' in self.path else self.path
        if self.path == '/':
            path = '/index.html'
        
        full_path = os.path.join(os.getcwd(), 'client', 'build', path.lstrip('/'))
        if os.path.exists(full_path):
            self.send_response(200)
            ctype = self.guess_type(path) or 'text/html'
            self.send_header("Content-Type", ctype)
        else:
            with open(os.path.join(os.getcwd(), 'client', 'build', 'index.html'), 'rb') as f:
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
        
        self.end_headers()

def serve():
    base_dir = os.getcwd()
    
    handler_class = SPALoaderHandler
    
    server_address = ('', 8090)
    httpd = HTTPServer(server_address, handler_class)
    
    print(f"Starting Compliance Dashboard Server")
    print(f"  Served from: {base_dir}/client/build/")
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
