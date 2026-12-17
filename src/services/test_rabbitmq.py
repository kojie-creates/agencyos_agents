import sys
sys.path.insert(0, '/agencyos_agents/src')

from pika import ConnectionParameters, PlainCredentials

username = "agencyos"
password = "AgencyOS@123"
vhost = "/agencyos"

credentials = PlainCredentials(username, password)
params = ConnectionParameters(
    host="rabbitmq",  # Docker network hostname
    port=5672,
    virtual_host=vhost,
    credentials=credentials,
    heartbeat=300,
)

print(f"Connecting to rabbitmq:{port} as {username}@{password}")
try:
    import pika
    conn = pika.BlockingConnection(params)
    print("SUCCESS: Connected to RabbitMQ")
    conn.close()
except Exception as e:
    print(f"FAILED: {type(e).__name__}: {str(e)}")
    if hasattr(e, 'args'):
        print(f"Args: {e.args}")
