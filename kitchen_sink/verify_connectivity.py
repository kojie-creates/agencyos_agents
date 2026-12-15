#!/usr/bin/env python
"""Connectivity verification script for AgencyOS Compliance Services"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'src'))

from datetime import datetime

def test_database_connection():
    """Test Supabase database connection"""
    try:
        from src.core.db_gateway import SupabaseDatabaseGateway
        gw = SupabaseDatabaseGateway()
        print("[OK] Database Gateway initialized")
        print(f"      URL: {gw.url}")
        return True
    except Exception as e:
        print(f"[ERROR] Database connection failed: {e}")
        return False

def test_rabbitmq_connection():
    """Test RabbitMQ connection (if host is configured)"""
    try:
        import pika
        
        env = dict(__import__('os').environ)
        
        host = env.get('RABBITMQ_HOST', 'localhost')
        port = int(env.get('RABBITMQ_PORT', 5672))
        user = env.get('RABBITMQ_USER', 'guest')
        password = env.get('RABBITMQ_PASSWORD', 'guest')
        
        conn = pika.BlockingConnection(
            pika.ConnectionParameters(
                host=host,
                port=port,
                virtual_host=env.get('RABBITMQ_VHOST', '/'),
                credentials=pika.PlainCredentials(user, password),
                connection_timeout=5
            )
        )
        channel = conn.channel()
        channel.queue_declare(queue='compliance_events', durable=True)
        print(f"[OK] RabbitMQ connected to {host}:{port}")
        conn.close()
        return True
    except Exception as e:
        print(f"[INFO] RabbitMQ not available (optional): {e}")
        return False

def main():
    print("=" * 60)
    print("AGENCYOS COMPLIANCE SERVICES - CONNECTIVITY CHECK")
    print("=" * 60)
    print(f"Timestamp: {datetime.now().isoformat()}")
    
    db_ok = test_database_connection()
    mq_ok = test_rabbitmq_connection()
    
    print("=" * 60)
    if db_ok and mq_ok:
        print("STATUS: All connections successful - Ready to start services")
    elif db_ok:
        print("STATUS: Database ready. RabbitMQ optional.")
    else:
        print("WARNING: Database connection issues detected")
    
    print("=" * 60)

if __name__ == "__main__":
    main()
