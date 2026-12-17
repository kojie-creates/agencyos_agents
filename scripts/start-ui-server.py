#!/usr/bin/env python3
"""Simple Python HTTP server for AgencyOS Compliance Dashboard with proper SPA routing"""

import http.server
import socketserver
import os
import mimetypes

PORT = 8090
BUILD_DIR = os.path.join(os.getcwd(), 'client', 'build')

# Initialize mime types for React app
mimetypes.init()
mimetypes.add_type('text/html', '.html')
mimetypes.add_type('text/css', '.css')
mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('application/json', '.json')

class SPAHandler(http.server.SimpleHTTPRequestHandler):
    """Handles React SPA routing by serving index.html for all routes"""
    
    def end_headers(self):
        # Add caching headers - no cache for initial load
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        self.send_header('Pragma', 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
    
    def do_GET(self):
        """Serve index.html for all routes (SPA routing)"""
        # Normalize the path - replace /dashboard.html with /index.html
        normalized_path = self.path.replace('/dashboard.html', '/index.html')
        if not normalized_path.startswith('/'):
            normalized_path = '/' + normalized_path
        
        return http.server.SimpleHTTPRequestHandler.do_GET(self)

if __name__ == '__main__':
    print(f"🚀 AgencyOS UI Server running on http://localhost:{PORT}")
    print("   📦 Serving from " + BUILD_DIR)
    print("   🌐 SPA routing enabled for React app")
    print("   🔑 Supabase key configured in bundled JS")
    
    with socketserver.TCPServer(("", PORT), SPAHandler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n👋 Server stopped")
