"""Shared AMQP topology for agent-to-agent messaging (WQ-AGENT-PING-001-IMPL).

Both the responder and the ping client call declare_topology() on connect.
The arguments are identical in both places. A mismatch raises a broker
precondition error, which is the intended failure.

Environment (same names as docker-compose.yml):
  RABBITMQ_HOST, RABBITMQ_PORT, RABBITMQ_USER, RABBITMQ_PASSWORD, RABBITMQ_VHOST
"""

import os
import pika

EXCHANGE_DIRECT = "agents.direct"
EXCHANGE_UNROUTABLE = "agents.unroutable"
EXCHANGE_AUDIT = "agents.audit"

# ===== ATLAS QUEUE (EXISTING) =====
Q_ATLAS = "agents.atlas"
Q_ATLAS_DLQ = "agents.atlas.dlq"
Q_UNROUTABLE = "agents.unroutable.q"
Q_AUDIT = "agents.audit.q"
ROUTING_ATLAS = "agents.atlas"

# --- Reply Message Constants (Added) ---
REPLY_PREFIX = "reply"
REPLY_TTL_S = 300  # 5 minutes TTL for reply messages
SENDER_TIMEOUT_S = 60 # Timeout for sending pings

# --- Specific DLQ constants (Explicitly defined for clarity/completeness) ---
Q_JAVIS_DLQ = "agents.jaavis.dlq"
Q_ATHENA_DLQ = "agents.athena.dlq"
Q_VERA_DLQ = "agents.vera.dlq"
Q_JAVIS = "agents.jaavis"
Q_ATHENA = "agents.athena"
Q_VERA = "agents.vera"
ROUTING_JAVIS = "agents.jaavis"
ROUTING_ATHENA = "agents.athena"
ROUTING_VERA = "agents.vera"

# ===== COORDINATORS (NEW) =====
Q_BUILD_COORD = "agents.build.coord"
Q_DISTRIBUTION_COORD = "agents.distribution.coord"
Q_OPERATE_COORD = "agents.operate.coord"
Q_LEARNING_COORD = "agents.learning.coord"
Q_RESEARCH_COORD = "agents.research.coord"

# ===== SPECIALISTS (NEW) =====
Q_ARCHITECT = "agents.architect"
Q_CODE_DEV = "agents.code.dev"
Q_SECURITY = "agents.security"
Q_DEVOPS = "agents.devops"
Q_AUDIT_SPECIALIST = "agents.audit"

# ===== ANALYSTS & OTHERS (NEW) =====
Q_RESEARCH_ANALYST = "agents.research.analyst"
Q_MARKET_INTEL = "agents.market.intel"
Q_POLICY = "agents.policy"
Q_ETHICS_REVIEW = "agents.ethics.review"
Q_QA_TESTING = "agents.qa.testing"
Q_CONTENT_CREATION = "agents.content.creation"
Q_COMMUNITY_MANAGER = "agents.community.manager"
Q_DATA_PIPELINE = "agents.data.pipeline"
Q_KNOWLEDGE_LIBRARIAN = "agents.knowledge.librarian"
Q_PERFORMANCE_OPTIMIZATION = "agents.performance.optim"
Q_RISK_ASSESSMENT = "agents.risk.assessment"
Q_SALES_ENABLEMENT = "agents.sales.enablement"
Q_MARKETING_STRATEGY = "agents.marketing.strategy"
Q_EXPERIMENTATION = "agents.experimentation"
Q_IDEA_GENERATOR = "agents.idea.generator"
Q_ANALYTICS = "agents.analytics"
Q_CUSTOMER_INSIGHT = "agents.customer.insight"

# ===== ATLAS TTL QUEUE (EXISTING) =====
Q_ATLAS_TTL = "agents.atlas_ttl_queue"  # This is the TTL queue used by atlas ping

# ===== DUAL-MODEL ORCHESTRATOR =====
Q_DUAL_MODEL_ORCHESTRATOR = "agents.dual_model_orchestrator"
Q_DUAL_MODEL_ORCHESTRATOR_QUERIES = "agents.dual_model_orchestrator.queries"


def declare_topology(channel) -> None:
    """Idempotent. Safe to call from any service, in any start order (blocking)."""
    
    # Declare exchanges
    channel.exchange_declare(
        exchange=EXCHANGE_UNROUTABLE, exchange_type="fanout", durable=True
    )
    channel.exchange_declare(
        exchange=EXCHANGE_DIRECT,
        exchange_type="direct",
        durable=True,
        arguments={"alternate-exchange": EXCHANGE_UNROUTABLE},
    )
    channel.exchange_declare(
        exchange=EXCHANGE_AUDIT, exchange_type="fanout", durable=True
    )

    # Declare TTL queue for ATLAS ping (existing)
    channel.queue_declare(
        queue=Q_ATLAS_TTL,  # Atlas TTL queue
        durable=True,
        arguments={
            "x-message-ttl": 10000,  # 10 seconds
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": Q_ATLAS_DLQ,
        },
    )
    
    # Declare all other queues (durable)
    for queue in [
        Q_JAVIS, Q_ATHENA, Q_VERA,
        Q_BUILD_COORD, Q_DISTRIBUTION_COORD, Q_OPERATE_COORD, Q_LEARNING_COORD, Q_RESEARCH_COORD,
        Q_ARCHITECT, Q_CODE_DEV, Q_SECURITY, Q_DEVOPS, Q_AUDIT_SPECIALIST,
        Q_RESEARCH_ANALYST, Q_MARKET_INTEL, Q_POLICY, Q_ETHICS_REVIEW,
        Q_QA_TESTING, Q_CONTENT_CREATION, Q_COMMUNITY_MANAGER, Q_DATA_PIPELINE,
        Q_KNOWLEDGE_LIBRARIAN, Q_PERFORMANCE_OPTIMIZATION, Q_RISK_ASSESSMENT,
        Q_SALES_ENABLEMENT, Q_MARKETING_STRATEGY, Q_EXPERIMENTATION, Q_IDEA_GENERATOR,
        Q_ANALYTICS, Q_CUSTOMER_INSIGHT,
        Q_ATLAS_DLQ, Q_UNROUTABLE, Q_AUDIT,
        Q_DUAL_MODEL_ORCHESTRATOR,
        Q_DUAL_MODEL_ORCHESTRATOR_QUERIES,
    ]:
        channel.queue_declare(queue=queue, durable=True)

    # Bind all queues to their respective exchanges
    queue_bindings = [
        (Q_JAVIS, EXCHANGE_DIRECT, "agents.jaavis"),
        (Q_ATHENA, EXCHANGE_DIRECT, "agents.athena"),
        (Q_VERA, EXCHANGE_DIRECT, "agents.vera"),
        (Q_BUILD_COORD, EXCHANGE_DIRECT, "agents.build.coord"),
        (Q_DISTRIBUTION_COORD, EXCHANGE_DIRECT, "agents.distribution.coord"),
        (Q_OPERATE_COORD, EXCHANGE_DIRECT, "agents.operate.coord"),
        (Q_LEARNING_COORD, EXCHANGE_DIRECT, "agents.learning.coord"),
        (Q_RESEARCH_COORD, EXCHANGE_DIRECT, "agents.research.coord"),
        (Q_ARCHITECT, EXCHANGE_DIRECT, "agents.architect"),
        (Q_CODE_DEV, EXCHANGE_DIRECT, "agents.code.dev"),
        (Q_SECURITY, EXCHANGE_DIRECT, "agents.security"),
        (Q_DEVOPS, EXCHANGE_DIRECT, "agents.devops"),
        (Q_AUDIT_SPECIALIST, EXCHANGE_DIRECT, "agents.audit"),
        (Q_RESEARCH_ANALYST, EXCHANGE_DIRECT, "agents.research.analyst"),
        (Q_MARKET_INTEL, EXCHANGE_DIRECT, "agents.market.intel"),
        (Q_POLICY, EXCHANGE_DIRECT, "agents.policy"),
        (Q_ETHICS_REVIEW, EXCHANGE_DIRECT, "agents.ethics.review"),
        (Q_QA_TESTING, EXCHANGE_DIRECT, "agents.qa.testing"),
        (Q_CONTENT_CREATION, EXCHANGE_DIRECT, "agents.content.creation"),
        (Q_COMMUNITY_MANAGER, EXCHANGE_DIRECT, "agents.community.manager"),
        (Q_DATA_PIPELINE, EXCHANGE_DIRECT, "agents.data.pipeline"),
        (Q_KNOWLEDGE_LIBRARIAN, EXCHANGE_DIRECT, "agents.knowledge.librarian"),
        (Q_PERFORMANCE_OPTIMIZATION, EXCHANGE_DIRECT, "agents.performance.optim"),
        (Q_RISK_ASSESSMENT, EXCHANGE_DIRECT, "agents.risk.assessment"),
        (Q_SALES_ENABLEMENT, EXCHANGE_DIRECT, "agents.sales.enablement"),
        (Q_MARKETING_STRATEGY, EXCHANGE_DIRECT, "agents.marketing.strategy"),
        (Q_EXPERIMENTATION, EXCHANGE_DIRECT, "agents.experimentation"),
        (Q_IDEA_GENERATOR, EXCHANGE_DIRECT, "agents.idea.generator"),
        (Q_ANALYTICS, EXCHANGE_DIRECT, "agents.analytics"),
        (Q_CUSTOMER_INSIGHT, EXCHANGE_DIRECT, "agents.customer.insight"),
        (Q_ATLAS, EXCHANGE_DIRECT, "agents.atlas"),
        (Q_DUAL_MODEL_ORCHESTRATOR, EXCHANGE_DIRECT, "agents.dual_model_orchestrator"),
        (Q_DUAL_MODEL_ORCHESTRATOR_QUERIES, EXCHANGE_DIRECT, "agents.dual_model_orchestrator.queries"),
        (Q_UNROUTABLE, EXCHANGE_UNROUTABLE, ""),
        (Q_AUDIT, EXCHANGE_AUDIT, ""),
    ]

    for queue, exchange, routing_key in queue_bindings:
        channel.queue_bind(
            exchange=exchange, queue=queue, routing_key=routing_key
        )


def connect_from_env():
    """Open a connection with publisher confirms and the shared topology declared (blocking)."""
    params = pika.ConnectionParameters(
        host=os.getenv("RABBITMQ_HOST", "localhost"),
        port=int(os.getenv("RABBITMQ_PORT", 5672)),
        virtual_host=os.getenv("RABBITMQ_VHOST", "/"),
        credentials=pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", ""),
            os.getenv("RABBITMQ_PASSWORD", "")
        ),
        heartbeat=60,
        blocked_connection_timeout=30,
    )
    
    # Use scoped user or fallback for older setups
    if not os.getenv("RABBITMQ_USER"):
        params.credentials = pika.PlainCredentials(
            "admin_1796787645",
            os.getenv("RABBITMQ_PASSWORD", "")
        )
    
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    # Confirms make a successful publish mean "the broker persisted it".
    channel.confirm_delivery()
    declare_topology(channel)
    return connection, channel


if __name__ == "__main__":
    import sys
    print("Topology module loaded. Available queues:")
    print("-" * 60)
    for queue in [
        "ATLAS", "JAVIS", "ATHENA", "VERA", "BUILD_COORD", "DISTRIBUTION_COORD",
        "OPERATE_COORD", "LEARNING_COORD", "RESEARCH_COORD", "ARCHITECT", "CODE_DEV",
        "SECURITY", "DEVOPS", "AUDIT", "RESEARCH_ANALYST", "MARKET_INTEL", "POLICY",
        "ETHICS_REVIEW", "QA_TESTING", "CONTENT_CREATION", "COMMUNITY_MANAGER",
        "DATA_PIPELINE", "KNOWLEDGE_LIBRARIAN", "PERFORMANCE_OPTIMIZATION",
        "RISK_ASSESSMENT", "SALES_ENABLEMENT", "MARKETING_STRATEGY",
        "EXPERIMENTATION", "IDEA_GENERATOR", "ANALYTICS", "CUSTOMER_INSIGHT"
    ]:
        print(f"  {queue}")
