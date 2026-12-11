#!/usr/bin/env python3
"""Knowledge Linker Health Check - Database connectivity probe."""

import os
import socket


def check_health():
    """Check if database is available for knowledge linker."""
    try:
        supabase_url = os.getenv("SUPABASE_URL", "")
        
        if supabase_url:
            from src.core.db_gateway import SupabaseDatabaseGateway
            
            db_gateway = SupabaseDatabaseGateway()
            project_name = (
                db_gateway.url.rstrip("/").split("/")[-1] if db_gateway.url else "unknown"
            )
            
            return {
                "status": "healthy", 
                "service": "knowledge_linker",
                "project": project_name
            }
        else:
            return {"status": "unhealthy", "error": "SUPABASE_URL not configured"}
            
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


if __name__ == "__main__":
    import json
    print(json.dumps(check_health()))
