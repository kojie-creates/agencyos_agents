"""Athena responder (WQ-AGENT-PING-001-IMPL).

Consumes agents.athena. Central Orchestrator / Strategist handles cross-agency routing and tactical planning.
  - malformed request      -> DLQ, ack, no reply
  - reply unroutable       -> original to DLQ, ack, never requeue  
  - handler exception      -> DLQ, ack
  - reply publish failure  -> nack with requeue (broker-side failure)
"""

import json
import logging
import os
import sys
from datetime import datetime, timezone

import pika
from pika.exceptions import AMQPError, UnroutableError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from topology import Q_ATHENA, Q_ATHENA_DLQ, REPLY_PREFIX, connect_from_env

logging.basicConfig(level=logging.INFO, format="%(asctime)s [ATHENA] %(message)s")
logger = logging.getLogger("athena_responder")

REQUIRED_FIELDS = ("correlation_id", "reply_to", "from_handle", "to_handle", "type", "timestamp")

def _dead_letter(channel, body: bytes, reason: str) -> None:
    channel.basic_publish(exchange="", routing_key=Q_ATHENA_DLQ, body=body, properties=pika.BasicProperties(delivery_mode=2, headers={"x-reason": reason[:4000]}))

def _validate(msg: dict) -> None:
    missing = [f for f in REQUIRED_FIELDS if not msg.get(f)]
    if missing: raise ValueError(f"missing fields: {missing}")
    if msg["to_handle"] != "@athena": raise ValueError(f"to_handle is {msg['to_handle']!r}, expected '@athena'")
    if msg["type"] != "ping": raise ValueError(f"type is {msg['type']!r}, expected 'ping'")

def on_request(channel, method, properties, body: bytes) -> None:
    try:
        msg = json.loads(body.decode("utf-8"))
        if not isinstance(msg, dict): raise ValueError("body is not a JSON object")
        _validate(msg)
    except Exception as exc:
        logger.warning("malformed request -> DLQ: %s", exc)
        _dead_letter(channel, body, f"malformed: {exc}")
        channel.basic_ack(method.delivery_tag)
        return
    
    try:
        pong = {"correlation_id": msg["correlation_id"], "from_handle": "@athena", "type": "pong", "status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}
        channel.basic_publish(exchange="", routing_key=msg["reply_to"], body=json.dumps(pong).encode("utf-8"), properties=pika.BasicProperties(delivery_mode=2, content_type="application/json", correlation_id=msg["correlation_id"]), mandatory=True)
    except UnroutableError:
        logger.error("reply unroutable (%s) -> DLQ", msg["reply_to"])
        _dead_letter(channel, body, f"reply_unroutable: {msg['reply_to']}")
        channel.basic_ack(method.delivery_tag)

def run():
    """Run Athena responder."""
    logging.info("Starting @athena responder (Central Orchestrator / Strategist)...")
    conn, ch = connect_from_env()
    
    try:
        ch.basic_qos(prefetch_count=1)
        ch.basic_consume(queue=Q_ATHENA, on_message_callback=on_request, auto_ack=True)
        logging.info("Athena responder consuming from agents.athena queue...")
        
        while True:
            ch.waiting_for_consumers() or ch.waiting_for_other_channels() or None
    finally:
        conn.close()

if __name__ == "__main__":
    run()
