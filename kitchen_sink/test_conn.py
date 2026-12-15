import pika
print("Testing connection as test_scoped_user...")
try:
    conn = pika.BlockingConnection(
        pika.ConnectionParameters(
            host='rabbitmq',
            port=5672,
            virtual_host='/',
            username='test_scoped_user',
            password='0sWQm0675jQ0VuX1XD5mgaQsZQZ+vMj89AAxaWvt3uU=',
        )
    )
    channel = conn.channel()
    print("Connected successfully!")
    channel.queue_declare(queue='test_queue', durable=True)
    print("Queue declared!")
    channel.basic_publish(exchange='', routing_key='test_queue', body=b'Hello from test_scoped_user!', properties=pika.BasicProperties(delivery_mode=2))
    conn.close()
    print("Message published and connection closed!")
except Exception as e:
    print(f"Error: {e}")
