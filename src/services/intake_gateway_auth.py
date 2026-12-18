#!/usr/bin/env python3
"""Auth endpoint for Supabase user registration and session management."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.auth.token_engine import SingleUseTokenEngine, TokenRequest
from supabase import create_client

def main():
    print("Auth endpoint ready")
    
    # Read credentials from environment
    anon_key = Path(".env").read_text()
    
    for line in anon_key.splitlines():
        if line.startswith("SUPABASE_"):
            key_line = line.strip()
            if "KEY" in key_line:
                anon_key_value = key_line.split("=")[1].strip()
                
                supabase_url = "https://upqbjkgdiohyfoqzamkh.supabase.co"
                client = create_client(supabase_url, anon_key_value)
                
                # Test connection
                try:
                    auth_response = client.auth.get_session()
                    print(f"Auth endpoint connected: {auth_response}")
                except Exception as e:
                    print(f"Auth endpoint error: {e}")
                
                return
    
    print("No Supabase credentials found")

if __name__ == "__main__":
    main()
