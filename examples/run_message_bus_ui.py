"""
Run Message Bus UI Server
=========================
Starts a simple HTTP server to serve the message bus testing UI.

Usage:
    python run_message_bus_ui.py

The UI will be available at: http://localhost:5000
"""

import http.server
import socketserver
import os
import sys
from urllib.parse import urlparse
from pathlib import Path

# Add project root to path (resolved relative to this script: examples/ -> repo root)
project_root = str(Path(__file__).resolve().parents[1])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

class MessageBusUIHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        # Serve files from the examples directory (where this script and HTML file are)
        script_dir = os.path.dirname(os.path.abspath(__file__))
        super().__init__(*args, directory=script_dir, **kwargs)
    
    def do_GET(self):
        # If accessing root or without extension, serve the HTML file
        if self.path in ['/', '/index.html', '']:
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            
            # Read and send the HTML file
            html_file = os.path.join(self.directory, 'message_bus_ui.html')
            if os.path.exists(html_file):
                with open(html_file, 'rb') as f:
                    content = f.read()
                self.wfile.write(content)
            else:
                self.send_error(404, 'File not found')
        else:
            # For other paths, use default SimpleHTTPServer behavior
            return super().do_GET()
    
    def log_message(self, format, *args):
        print(f"[{self.log_date_time_string()}] {format % args}")

PORT = 5000
DIRECTORY = os.path.dirname(os.path.abspath(__file__))

print("="*60)
print("🐰 AgencyOS Message Bus UI Server")
print("="*60)
print(f"\nServing at: http://localhost:{PORT}")
print(f"Directory: {DIRECTORY}\n")
print("Features:")
print("  • Authenticate with scoped user credentials")
print("  • Send test messages to RabbitMQ")
print("  • View incoming messages in real-time")
print("  • Monitor queue statistics\n")
print("Open your browser and navigate to:")
print(f"  http://localhost:{PORT}\n")
print("Press Ctrl+C to stop the server\n")

with socketserver.TCPServer(('', PORT), MessageBusUIHandler) as httpd:
    httpd.allow_reuse_address = True
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n\n👋 Server stopped.")