"""Responser Template (WQ-AGENT-PING-001-IMPL).

Template for creating responders for coordinator and specialist agents.
Replace AGENT_NAME, Q_<NAME>, and DESCRIPTION with actual agent name.

Usage: python -m <script_name> [QUEUE_NAME]

Example outputs:
  jaavis_responder.py -> @jaavis (Team Lead / Operator)
  athena_responder.py -> @athena (Central Orchestrator / Strategist)  
  vera_responder.py -> @vera (Compliance Auditor / Evidence Keeper)
  architect_responder.py -> @architect (System Design / Architecture)
  code-developer_responder.py -> @code-developer (Implementation Specialist)
  security_responder.py -> @security (Threat Analysis / Security)
  devops_responder.py -> @devops (Infrastructure Specialist)
  build-coordinator_responder.py -> @build-coordinator (Build Lifecycle Coordinator)
"""

import json
import logging
import os
import sys
from datetime import datetime, timezone

import pika
from pika.exceptions import AMQPError, UnroutableError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Import topology after changing queue names via sed/python template

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%s] %(message)s", 
                    datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger("template_responder")

REQUIRED_FIELDS = ("correlation_id", "reply_to", "from_handle", "to_handle", "type", "timestamp")
AGENT_NAME = os.getenv("RESPONDER_AGENT_NAME", "default_agent")
DESCRIPTION = os.getenv("RESPONDER_DESCRIPTION", "Default responder")
RESPONDER_QUEUE_NAME = os.getenv("RESPONDER_QUEUE_NAME", "agents.default")
Q_NAME = RESPONDER_QUEUE_NAME.replace(".", "_")
DLQ_NAME = f"{Q_NAME}DLQ"

def _dead_letter(channel, body: bytes, reason: str) -> None:
    channel.basic_publish(exchange="", routing_key=DLQ_NAME, body=body, properties=pika.BasicProperties(delivery_mode=2, headers={"x-reason": reason[:4000]}))

def _validate(msg: dict) -> None:
    missing = [f for f in REQUIRED_FIELDS if not msg.get(f)]
    if missing: raise ValueError(f"missing fields: {missing}")
    if msg["to_handle"] != AGENT_NAME: raise ValueError(f"to_handle is {msg['to_handle']!r}, expected '{AGENT_NAME}'")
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
        pong = {"correlation_id": msg["correlation_id"], "from_handle": AGENT_NAME, "type": "pong", "status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}
        channel.basic_publish(exchange="", routing_key=msg["reply_to"], body=json.dumps(pong).encode("utf-8"), properties=pika.BasicProperties(delivery_mode=2, content_type="application/json", correlation_id=msg["correlation_id"]), mandatory=True)
    except UnroutableError:
        logger.error("reply unroutable (%s) -> DLQ", msg["reply_to"])
        _dead_letter(channel, body, f"reply_unroutable: {msg['reply_to']}")
        channel.basic_ack(method.delivery_tag)

def run():
    """Run responder."""
    logging.info(f"Starting @%s responder (%s)...", AGENT_NAME, DESCRIPTION)
    
    try:
        conn, ch = connect_from_env()
        
        ch.basic_qos(prefetch_count=1)
        ch.basic_consume(queue=Q_NAME, on_message_callback=on_request, auto_ack=True)
        logging.info("Responder consuming from %s queue...", RESPONDER_QUEUE_NAME)
        
        while True:
            conn.waiting_for_connection() or conn.waiting_for_other_channels() or None
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    run()
