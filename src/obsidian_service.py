"""
Obsidian REST API Client Service
Connects to Obsidian's REST API using credentials from .env file

Usage:
    python src/obsidian_service.py          # Run as standalone script
    from obsidian_service import ObsidianAPIClient
    client = ObsidianAPIClient()
    vaults = client.list_vaults()
"""

import os
import re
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


class ObsidianAPIClient:
    """Client for communicating with Obsidian's REST API"""
    
    def __init__(self, env_path=".env"):
        # Load credentials from .env file
        self.env_vars = load_env_from_file(env_path)
        
        self.api_url = self.env_vars.get("OBSIDIAN_API_URL", "http://127.0.0.1:3000/")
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
            "Accept": "application/json"
        })
    
    def health_check(self) -> dict:
        """Check if Obsidian API is responding"""
        try:
            response = self.session.get(
                f"{self.api_url}api/v1/",
                timeout=5
            )
            return {
                "status": "healthy" if response.status_code == 200 else "unhealthy",
                "response": response.json() if response.text else {}
            }
        except RequestException as e:
            return {"status": "error", "message": str(e)}
    
    def list_vaults(self) -> list:
        """List all available vaults"""
        try:
            response = self.session.get(f"{self.api_url}api/v1/vaults")
            if response.status_code == 200:
                return response.json()
            return []
        except RequestException as e:
            print(f"Error listing vaults: {e}")
            return []
    
    def get_vault(self, vault_name: str) -> dict | None:
        """Get details of a specific vault"""
        try:
            response = self.session.get(
                f"{self.api_url}api/v1/vaults/{vault_name}"
            )
            if response.status_code == 200:
                return response.json()
            return None
        except RequestException as e:
            print(f"Error getting vault {vault_name}: {e}")
            return None
    
    def list_files(self, vault_name: str) -> list:
        """List files in a vault"""
        try:
            response = self.session.get(
                f"{self.api_url}api/v1/vaults/{vault_name}/files"
            )
            if response.status_code == 200:
                return response.json()
            return []
        except RequestException as e:
            print(f"Error listing files in {vault_name}: {e}")
            return []
    
    def read_file(self, vault_name: str, file_path: str) -> dict | None:
        """Read content of a specific file"""
        try:
            response = self.session.get(
                f"{self.api_url}api/v1/vaults/{vault_name}/files/{file_path}"
            )
            if response.status_code == 200:
                data = response.json()
                return {
                    "path": file_path,
                    "content": data.get("text", ""),
                    "mtime": data.get("mtime", "")
                }
            return None
        except RequestException as e:
            print(f"Error reading file {file_path}: {e}")
            return None
    
    def create_file(self, vault_name: str, path: str, text: str) -> dict | None:
        """Create a new file with content"""
        try:
            payload = {
                "path": path,
                "text": text
            }
            response = self.session.post(
                f"{self.api_url}api/v1/vaults/{vault_name}/files",
                json=payload
            )
            if response.status_code == 201:
                return response.json()
            return None
        except RequestException as e:
            print(f"Error creating file {path}: {e}")
            return None
    
    def update_file(self, vault_name: str, path: str, text: str) -> dict | None:
        """Update an existing file's content"""
        try:
            payload = {
                "text": text
            }
            response = self.session.put(
                f"{self.api_url}api/v1/vaults/{vault_name}/files/{path}",
                json=payload
            )
            if response.status_code == 200:
                return response.json()
            return None
        except RequestException as e:
            print(f"Error updating file {path}: {e}")
            return None
    
    def delete_file(self, vault_name: str, path: str) -> bool:
        """Delete a file"""
        try:
            response = self.session.delete(
                f"{self.api_url}api/v1/vaults/{vault_name}/files/{path}"
            )
            return response.status_code == 204
        except RequestException as e:
            print(f"Error deleting file {path}: {e}")
            return False
    
    def search_files(self, vault_name: str, query: str) -> list:
        """Search for files containing a query string"""
        try:
            payload = {"query": query}
            response = self.session.post(
                f"{self.api_url}api/v1/vaults/{vault_name}/search",
                json=payload
            )
            if response.status_code == 200:
                return response.json()
            return []
        except RequestException as e:
            print(f"Error searching files in {vault_name}: {e}")
            return []


def main():
    """Test the Obsidian API client"""
    try:
        print("=== Obsidian REST API Client Test ===\n")
        
        # Initialize client with .env file path
        client = ObsidianAPIClient(".env")
        
        # Health check
        print("1. Health Check:")
        health = client.health_check()
        print(f"   Status: {health['status']}")
        if health['status'] == 'healthy':
            print(f"   Response: {health['response']}")
        else:
            print(f"   Error: {health.get('message', 'Unknown error')}")
        
        # List vaults
        print("\n2. Available Vaults:")
        vaults = client.list_vaults()
        if vaults:
            for vault in vaults:
                print(f"   - Name: {vault.get('name', 'N/A')}")
                print(f"     Path: {vault.get('path', 'N/A')}")
                print(f"     Created: {vault.get('created_at', 'N/A')}")
        else:
            print("   No vaults found or API not responding")
        
        # Example usage
        if vaults and health['status'] == 'healthy':
            vault_name = vaults[0]['name']
            print(f"\n3. Files in '{vault_name}':")
            files = client.list_files(vault_name)
            for file in files[:5]:  # Show first 5 files
                print(f"   - {file.get('path', 'N/A')}")
            
            # Read a specific file if it exists
            sample_file = vaults[0].get('files', [])
            if sample_file:
                filepath = sample_file[0]['path']
                print(f"\n4. Reading '{filepath}':")
                content = client.read_file(vault_name, filepath)
                if content:
                    print(f"   Path: {content['path']}")
                    print(f"   Mtime: {content['mtime']}")
                    preview = content['content'][:200] + "..." if len(content['content']) > 200 else content['content']
                    print(f"   Content preview:\n   {preview}")
        
    except Exception as e:
        print(f"\nError initializing Obsidian client: {e}")


if __name__ == "__main__":
    main()
