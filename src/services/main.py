#!/usr/bin/env python3
"""
AgencyOS Service Dispatcher (Docker Entry Point).

This script detects the SERVICE_NAME environment variable and dispatches
to the appropriate service entry point. This allows a single Dockerfile
to support multiple services by changing only the environment.
"""

import os
import sys
from pathlib import Path


def get_service_name() -> str:
    """Get the service name from SERVICE_NAME environment variable."""
    return os.getenv("SERVICE_NAME", "").strip()


def main():
    """Main dispatcher logic."""
    service_name = get_service_name()
    
    if not service_name:
        # Default behavior: serve React frontend (for agent_runner_ui_python image)
        print("No SERVICE_NAME specified. Starting default frontend server.")
        start_frontend()
        return 0
    
    # Map service names to entry point files
    service_mapping = {
        "message_bus_client": "message_bus_client_entry.py",
        "runner_service": "runner_service_entry.py",
        "trace_consumer": "trace_consumer_entry.py",
        "knowledge_linker": "knowledge_linker_entry.py",
        "intake_gateway": "intake_gateway_auth.py",  # Fall back to auth module
        "state_service_rpc": "state_service_rpc_entry.py",
        "dual_model_orchestrator": "dual_model_orchestrator_entry.py",
        "dual_model_orchestrator_consumer": "dual_model_orchestrator_consumer.py",
    }
    
    entry_file = service_mapping.get(service_name)
    
    if not entry_file:
        print(f"Error: Unknown SERVICE_NAME '{service_name}'", file=sys.stderr)
        print("Valid values:", ", ".join(service_mapping.keys()), file=sys.stderr)
        return 1
    
    # Resolve paths
    services_dir = Path(__file__).parent
    entry_path = services_dir / entry_file
    
    if not entry_path.exists():
        print(f"Error: Entry point not found: {entry_path}", file=sys.stderr)
        return 1
    
    # Run the service entry point
    print(f"Starting service: {service_name}")
    sys.path.insert(0, str(services_dir))
    
    try:
        exec(open(entry_path).read())()
    except SystemExit as e:
        return e.code if e.code is not None else 0
    except Exception as e:
        print(f"Error running {service_name}: {e}", file=sys.stderr)
        return 1
    
    return 0


def start_frontend():
    """Start the React frontend server."""
    from http.server import SimpleHTTPRequestHandler, HTTPServer
    from pathlib import Path
    
    base_path = Path("client/build").resolve()
    
    if not (base_path / "index.html").exists():
        print(f"Error: Frontend build not found at {base_path}", file=sys.stderr)
        print("Run 'npm run build' in the client directory first.", file=sys.stderr)
        sys.exit(1)
    
    handler_class = SimpleHTTPRequestHandler
    
    server_address = ('', 8090)
    httpd = HTTPServer(server_address, handler_class)
    
    print("Starting AgencyOS Frontend Server")
    print(f"  Served from: {base_path}")
    print("  http://localhost:8090/")
    print("Press Ctrl+C to stop the server")
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    sys.exit(main())
