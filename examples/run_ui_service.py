"""
Message Bus UI Service (Docker Container)
==========================================
Provides web-based interface for testing agent-to-agent communication through RabbitMQ.

Usage:
    python run_ui_service.py

The UI will be available at: http://localhost:5000

This service runs in a Docker container and integrates with your existing
AgencyOS RabbitMQ infrastructure.
"""

import os
import sys
from http.server import HTTPServer, SimpleHTTPRequestHandler

# Add project root to path
project_root = '/app'  # Will be set in Dockerfile
sys.path.insert(0, project_root)

class MessageBusUIHandler(SimpleHTTPRequestHandler):
    """HTTP handler for Message Bus UI."""
    
    def __init__(self, *args, **kwargs):
        # Serve files from current directory (ui.html)
        super().__init__(*args, directory=os.path.dirname(os.path.abspath(__file__)), **kwargs)
    
    def log_message(self, format, *args):
        """Log HTTP requests."""
        print(f"[{self.log_date_time_string()}] {format % args}")


def main():
    """Main entry point."""
    port = int(os.environ.get('UI_PORT', 5000))
    host = os.environ.get('UI_HOST', '0.0.0.0')
    
    # Find the UI file
    ui_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui.html')
    
    if not os.path.exists(ui_file):
        print(f"Error: UI file not found at {ui_file}")
        sys.exit(1)
    
    server_address = (host, port)
    httpd = HTTPServer(server_address, MessageBusUIHandler)
    
    print("=" * 60)
    print("🐰 AgencyOS Message Bus UI Service")
    print("=" * 60)
    print(f"\nServing at: http://{host}:{port}")
    print(f"UI File: {ui_file}\n")
    print("Features:")
    print("  • Authenticate with scoped user credentials")
    print("  • Send test messages to RabbitMQ")
    print("  • View incoming messages in real-time")
    print("  • Monitor queue statistics\n")
    print("Press Ctrl+C to stop the server\n")
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n\n👋 Server stopped.")


if __name__ == "__main__":
    main()