"""
Obsidian MCP Client Service
Connects to Obsidian's MCP (Model Context Protocol) server

Usage:
    python src/obsidian_mcp_client.py          # Run as standalone script
    from obsidian_mcp_client import ObsidianMCPClient
    client = ObsidianMCPClient()
    tools = client.list_tools()
"""

import os
import re
import json
from requests import Session, RequestException


def load_env_from_file(env_path):
    """Load environment variables from a .env file (UTF-8 encoding)"""
    env_vars = {}
    if not os.path.exists(env_path):
        return env_vars

    try:
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                # Skip comments and empty lines
                if not line or line.startswith('#'):
                    continue

                # Parse KEY=VALUE pairs
                match = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$', line)
                if match:
                    key, value = match.groups()
                    # Remove surrounding quotes if present
                    value = value.strip().strip('"\'')
                    env_vars[key] = value
    except UnicodeDecodeError:
        # Try latin-1 as fallback for Windows files
        with open(env_path, 'r', encoding='latin-1') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                match = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$', line)
                if match:
                    key, value = match.groups()
                    value = value.strip().strip('"\'')
                    env_vars[key] = value

    return env_vars


class ObsidianMCPClient:
    """Client for communicating with Obsidian's MCP server"""

    def __init__(self, env_path=".env"):
        # Load credentials from .env file
        self.env_vars = load_env_from_file(env_path)

        self.mcp_url = self.env_vars.get("OBSIDIAN_API_URL", "http://127.0.0.1:27123/")
        self.api_key = self.env_vars.get("OBSIDIAN_API_KEY", "")

        if not self.api_key:
            raise ValueError(
                "OBSIDIAN_API_KEY not found in .env file.\n"
                "Add this line to your .env file:\n"
                'OBSIDIAN_API_KEY=your_api_key_here'
            )

        self.session = Session()
        self.session.headers.update({
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream"
        })

        # Initialize the MCP server
        self._initialize()

    def _initialize(self):
        """Initialize the MCP server with proper protocol"""
        try:
            payload = {
                "jsonrpc": "2.0",
                "method": "initialize",
                "params": {
                    "protocolVersion": "2.0",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "agencyos-client",
                        "version": "1.0"
                    }
                },
                "id": 1
            }

            response = self.session.post(
                f"{self.mcp_url}mcp/",
                json=payload,
                timeout=10
            )

            if response.status_code == 200:
                # Parse event-stream format
                text = response.text
                # Extract the data portion from event-stream
                if "data:" in text:
                    data_line = text.split("data: ")[1]
                    json_data = json.loads(data_line.strip())
                    return json_data.get("result", {})
                return None
            return None
        except RequestException as e:
            print(f"MCP initialization failed: {e}")
            return None
        except json.JSONDecodeError as e:
            print(f"MCP response parsing failed: {e}")
            return None

    def list_tools(self) -> list:
        """List all available MCP tools"""
        try:
            payload = {
                "jsonrpc": "2.0",
                "method": "tools/list",
                "id": 2
            }

            response = self.session.post(
                f"{self.mcp_url}mcp/",
                json=payload,
                timeout=10
            )

            if response.status_code == 200:
                # Parse event-stream format
                text = response.text
                # Extract the data portion from event-stream
                if "data:" in text:
                    data_line = text.split("data: ")[1]
                    json_data = json.loads(data_line.strip())
                    return json_data.get("result", {}).get("tools", [])
                return []
            return []
        except RequestException as e:
            print(f"MCP tools/list failed: {e}")
            return []
        except json.JSONDecodeError as e:
            print(f"MCP response parsing failed: {e}")
            return []

    def list_resources(self) -> list:
        """List all available MCP resources"""
        try:
            payload = {
                "jsonrpc": "2.0",
                "method": "resources/list",
                "id": 3
            }

            response = self.session.post(
                f"{self.mcp_url}mcp/",
                json=payload,
                timeout=10
            )

            if response.status_code == 200:
                # Parse event-stream format
                text = response.text
                # Extract the data portion from event-stream
                if "data:" in text:
                    data_line = text.split("data: ")[1]
                    json_data = json.loads(data_line.strip())
                    return json_data.get("result", {}).get("resources", [])
                return []
            return []
        except RequestException as e:
            print(f"MCP resources/list failed: {e}")
            return []
        except json.JSONDecodeError as e:
            print(f"MCP response parsing failed: {e}")
            return []

    def call_tool(self, tool_name: str, arguments: dict) -> dict | None:
        """Call a specific MCP tool"""
        try:
            payload = {
                "jsonrpc": "2.0",
                "method": "tools/call",
                "params": {
                    "name": tool_name,
                    "arguments": arguments
                },
                "id": 4
            }

            response = self.session.post(
                f"{self.mcp_url}mcp/",
                json=payload,
                timeout=10
            )

            if response.status_code == 200:
                # Parse event-stream format
                text = response.text
                # Extract the data portion from event-stream
                if "data:" in text:
                    data_line = text.split("data: ")[1]
                    json_data = json.loads(data_line.strip())
                    return json_data.get("result", {})
                return None
            return None
        except RequestException as e:
            print(f"MCP tool call failed: {e}")
            return None
        except json.JSONDecodeError as e:
            print(f"MCP response parsing failed: {e}")
            return None

    def read_resource(self, resource_uri: str) -> dict | None:
        """Read a specific MCP resource"""
        try:
            payload = {
                "jsonrpc": "2.0",
                "method": "resources/read",
                "params": {
                    "uri": resource_uri
                },
                "id": 5
            }

            response = self.session.post(
                f"{self.mcp_url}mcp/",
                json=payload,
                timeout=10
            )

            if response.status_code == 200:
                # Parse event-stream format
                text = response.text
                # Extract the data portion from event-stream
                if "data:" in text:
                    data_line = text.split("data: ")[1]
                    json_data = json.loads(data_line.strip())
                    return json_data.get("result", {})
                return None
            return None
        except RequestException as e:
            print(f"MCP resource read failed: {e}")
            return None
        except json.JSONDecodeError as e:
            print(f"MCP response parsing failed: {e}")
            return None


def main():
    """Test the Obsidian MCP client"""
    try:
        print("=== Obsidian MCP Client Test ===\n")

        # Initialize client with .env file path
        client = ObsidianMCPClient(".env")

        # List tools
        print("1. Available MCP Tools:")
        tools = client.list_tools()
        if tools:
            for tool in tools:
                print(f"   - {tool.get('name', 'N/A')}")
                print(f"     Description: {tool.get('description', 'N/A')}")
        else:
            print("   No tools found or MCP server not responding")

        # List resources
        print("\n2. Available MCP Resources:")
        resources = client.list_resources()
        if resources:
            for resource in resources:
                print(f"   - {resource.get('uri', 'N/A')}")
                print(f"     Description: {resource.get('description', 'N/A')}")
        else:
            print("   No resources found or MCP server not responding")

        # Example tool call if tools exist
        if tools:
            tool_name = tools[0].get('name')
            print(f"\n3. Calling tool '{tool_name}':")
            result = client.call_tool(tool_name, {})
            if result:
                print(f"   Result: {json.dumps(result, indent=2)}")
            else:
                print("   Tool call failed or returned no result")

        # Example resource read if resources exist
        if resources:
            resource_uri = resources[0].get('uri')
            print(f"\n4. Reading resource '{resource_uri}':")
            content = client.read_resource(resource_uri)
            if content:
                print(f"   Content: {json.dumps(content, indent=2)}")
            else:
                print("   Resource read failed or returned no content")

    except Exception as e:
        print(f"\nError initializing MCP client: {e}")


if __name__ == "__main__":
    main()