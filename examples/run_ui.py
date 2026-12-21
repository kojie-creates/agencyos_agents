"""
Run Message Bus UI Server
=========================
Starts a simple HTTP server to serve the message bus testing UI.
Integrates with RabbitMQ message bus for agent-to-agent communication testing.

Usage:
    python run_ui.py

The UI will be available at: http://localhost:5000
"""

import http.server
import socketserver
import os
import sys
from urllib.parse import urlparse

# Add project root to path
project_root = 'C:/Users/felix/Desktop/workspace/agencyos_agents_new'
if project_root not in sys.path:
    sys.path.insert(0, project_root)

class CustomHTTPServer(socketserver.TCPServer):
    allow_reuse_address = True

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(os.path.abspath(__file__)), **kwargs)
    
    def log_message(self, format, *args):
        print(f"[{self.log_date_time_string()}] {format % args}")

PORT = 5000
DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'examples')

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

with CustomHTTPServer(('', PORT), Handler) as httpd:
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n\n👋 Server stopped.")