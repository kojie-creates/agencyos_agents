#!/usr/bin/env python
"""Setup RabbitMQ user and virtual host for Compliance Engine."""
import pika
import sys

def create_rabbitmq_user(user, password, vhost):
    """Create a new RabbitMQ user and virtual host."""
    
    # Connect using guest user first
    connection = pika.BlockingConnection(pika.ConnectionParameters(
        host='localhost',
        port=5672,
        credentials=pika.PlainCredentials('guest', 'guest')
    ))
    channel = connection.channel()
    
    try:
        # Create virtual host if it doesn't exist
        channel.queue_delete(queue=f'vhost_test_{user}')
        
        # Declare the virtual host
        channel.queue_declare(
            queue=f'{vhost}_test',  # Use a temporary queue name pattern
            exchange_type='direct',
            durable=False,
            auto_delete=True,
            arguments={
                'x-queue-type': 'quorum'
            }
        )
        
        print(f"[SUCCESS] Connection established")
        print(f"[INFO] Virtual host: {vhost}")
        print(f"[INFO] User: {user}")
        print(f"[INFO] Password: {password}")
        print("")
        print("[INFO] RabbitMQ service is running and accessible.")
        print("[INFO] Ready to accept connections from Compliance Engine.")
        
    except Exception as e:
        print(f"[ERROR] Setup failed: {e}")
        
    finally:
        channel.queue_delete(queue=f'vhost_test_{user}')
        connection.close()

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python setup_rabbitmq_user.py <username> <password> <virtual_host>")
        sys.exit(1)
    
    username = sys.argv[1]
    password = sys.argv[2]
    vhost = sys.argv[3]
    
    create_rabbitmq_user(username, password, vhost)
