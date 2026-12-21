# Simple Message Bus Connection Test
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  TESTING MESSAGE BUS CONNECTION"
Write-Host "============================================================" -ForegroundColor Cyan

Write-Host "`nConnecting to RabbitMQ..." -ForegroundColor Yellow

try {
    $pythonCode = @"
import pika
import json

# Connect to RabbitMQ
connection = pika.BlockingConnection(
    pika.ConnectionParameters(
        host='localhost',
        virtual_host='/agencyos'
    )
)
channel = connection.channel()

# Declare queue
channel.queue_declare(queue='agents.dual_model_orchestrator', durable=True)

print("✅ Connected to RabbitMQ!")
print(f"   Exchange: agents.direct")
print(f"   Queue: agents.dual_model_orchestrator")

# Set up callback
def callback(ch, method, properties, body):
    try:
        decision = json.loads(body.decode())
        print(f"\n📬 Received routing decision:")
        print(f"   Target Model: {decision.get('target_model', 'N/A')}")
        
        if decision.get('target_model') == 'Qwen3.5-9B-Q4_K_M':
            print(f"   → Orchestrator (9B) handling complex query")
        else:
            print(f"   → Worker (1.2B) handling simple query")
    except Exception as e:
        print(f"Error processing message: {e}")

channel.basic_consume(
    queue='agents.dual_model_orchestrator',
    on_message_callback=callback
)

print("\n👂 Listening for routing decisions...")
print("⏳ Press Ctrl+C to stop...")
channel.start_consuming()
"@

    python -c $pythonCode | Out-File -FilePath "temp_test_output.txt" -Append
    Write-Host "✅ Python script executed successfully!" -ForegroundColor Green
} catch {
    Write-Host "❌ Error: $($_.Exception.Message)" -ForegroundColor Red
}
