#!/usr/bin/env python
"""
RabbitMQ Routing Configuration Pattern (ADR-016)
Centralizes and enforces the mapping between message types
and their physical transport configuration.

Per ADR-016: Centralizes routing key determination from ad-hoc code logic
to a centralized, declarative mechanism.
"""

import os
from typing import Dict, Any


class RoutingConfigService:
    """
    Centralized routing configuration service per ADR-016.

    Determines routing configuration based on message type,
    respecting environment variables for production overrides.
    """

    # Default routing configurations per message type - UPDATED WITH ALL AGENTS
    DEFAULT_ROUTING_CONFIG = {
        # ===== CENTRAL ORCHESTRATORS =====
        "@jaavis": {  # Team Lead / Operator
            "exchange": "agents.direct",
            "queue_name": "agents.jaavis",
            "routing_key": "agents.jaavis",
            "description": "Team lead routing, operator decisions, closeout boundaries",
        },
        "@athena": {  # Central Orchestrator / Strategist
            "exchange": "agents.direct",
            "queue_name": "agents.athena",
            "routing_key": "agents.athena",
            "description": "Cross-agency routing, strategic coordination",
        },
        "@vera": {  # Compliance Auditor / Evidence Keeper
            "exchange": "agents.direct",
            "queue_name": "agents.vera",
            "routing_key": "agents.vera",
            "description": "Evidence collection, compliance validation",
        },
        # ===== COORDINATORS =====
        "@build-coordinator": {
            "exchange": "agents.direct",
            "queue_name": "agents.build_coord",
            "routing_key": "agents.build.coord",
            "description": "Build lifecycle coordination, deployment sequencing",
        },
        "@distribution-coordinator": {
            "exchange": "agents.direct",
            "queue_name": "agents.distribution.coord",
            "routing_key": "agents.distribution.coord",
            "description": "Distribution workflow orchestration",
        },
        "@operate-coordinator": {
            "exchange": "agents.direct",
            "queue_name": "agents.operate_coord",
            "routing_key": "agents.operate.coord",
            "description": "Operational readiness, runtime monitoring",
        },
        "@learning-coordinator": {
            "exchange": "agents.direct",
            "queue_name": "agents.learning.coord",
            "routing_key": "agents.learning.coord",
            "description": "Learning lifecycle management",
        },
        "@research-coordinator": {
            "exchange": "agents.direct",
            "queue_name": "agents.research.coord",
            "routing_key": "agents.research.coord",
            "description": "Research pipeline orchestration",
        },
        # ===== SPECIALISTS =====
        "@architect": {  # System Design / Architecture
            "exchange": "agents.direct",
            "queue_name": "agents.architect",
            "routing_key": "agents.architect",
            "description": "System architecture, boundaries, tradeoffs",
        },
        "@code-developer": {  # Implementation
            "exchange": "agents.direct",
            "queue_name": "agents.code_dev",
            "routing_key": "agents.code.dev",
            "description": "Code implementation, build artifacts",
        },
        "@security": {  # Threat Analysis / Security
            "exchange": "agents.direct",
            "queue_name": "agents.security",
            "routing_key": "agents.security",
            "description": "Threat surface analysis, security validation",
        },
        "@devops": {  # Infrastructure Specialist
            "exchange": "agents.direct",
            "queue_name": "agents.devops",
            "routing_key": "agents.devops",
            "description": "Infrastructure management, deployment pipelines",
        },
        "@audit": {  # Retrospective Evidence Checker
            "exchange": "agents.direct",
            "queue_name": "agents.audit",
            "routing_key": "agents.audit",
            "description": "Evidence review, post-mortem analysis",
        },
        # ===== ANALYSTS =====
        "@research-analyst": {
            "exchange": "agents.direct",
            "queue_name": "agents.research.analyst",
            "routing_key": "agents.research.analyst",
            "description": "Data analysis, insights generation",
        },
        "@market-intelligence": {
            "exchange": "agents.direct",
            "queue_name": "agents.market.intel",
            "routing_key": "agents.market.intel",
            "description": "Market research, intelligence gathering",
        },
        # ===== POLICY & GOVERNANCE =====
        "@policy": {  # Policy Definition / Enforcement
            "exchange": "agents.direct",
            "queue_name": "agents.policy",
            "routing_key": "agents.policy",
            "description": "Policy creation, enforcement rules",
        },
        "@ethics-review": {  # Ethics Compliance
            "exchange": "agents.direct",
            "queue_name": "agents.ethics.review",
            "routing_key": "agents.ethics.review",
            "description": "Ethical compliance review, bias detection",
        },
        # ===== TESTING & QUALITY =====
        "@qa-testing": {  # Quality Assurance
            "exchange": "agents.direct",
            "queue_name": "agents.qa.testing",
            "routing_key": "agents.qa.testing",
            "description": "Quality validation, test execution",
        },
        # ===== CONTENT & COMMUNICATION =====
        "@content-creation": {  # Content Generation
            "exchange": "agents.direct",
            "queue_name": "agents.content.creation",
            "routing_key": "agents.content.creation",
            "description": "Content generation, creative work",
        },
        "@community-manager": {  # Community Engagement
            "exchange": "agents.direct",
            "queue_name": "agents.community.manager",
            "routing_key": "agents.community.manager",
            "description": "Community building, stakeholder engagement",
        },
        # ===== DATA & KNOWLEDGE =====
        "@data-pipeline": {  # Data Engineering
            "exchange": "agents.direct",
            "queue_name": "agents.data.pipeline",
            "routing_key": "agents.data.pipeline",
            "description": "Data pipeline orchestration, ETL workflows",
        },
        "@knowledge-librarian": {  # Knowledge Management
            "exchange": "agents.direct",
            "queue_name": "agents.knowledge.librarian",
            "routing_key": "agents.knowledge.librarian",
            "description": "Knowledge curation, document management",
        },
        # ===== PERFORMANCE & OPTIMIZATION =====
        "@performance-optimization": {
            "exchange": "agents.direct",
            "queue_name": "agents.performance.optim",
            "routing_key": "agents.performance.optim",
            "description": "Performance tuning, efficiency improvements",
        },
        # ===== RISK & DECISION MAKING =====
        "@risk-assessment": {  # Risk Analysis
            "exchange": "agents.direct",
            "queue_name": "agents.risk.assessment",
            "routing_key": "agents.risk.assessment",
            "description": "Risk evaluation, mitigation planning",
        },
        # ===== SALES & ENABLEMENT =====
        "@sales-enablement": {  # Sales Support
            "exchange": "agents.direct",
            "queue_name": "agents.sales.enablement",
            "routing_key": "agents.sales.enablement",
            "description": "Sales materials, enablement content",
        },
        # ===== STRATEGY & PLANNING =====
        "@marketing-strategy": {  # Marketing Strategy
            "exchange": "agents.direct",
            "queue_name": "agents.marketing.strategy",
            "routing_key": "agents.marketing.strategy",
            "description": "Marketing planning, campaign strategy",
        },
        # ===== EXPLORATION & INNOVATION =====
        "@experimentation": {  # Experimental Work
            "exchange": "agents.direct",
            "queue_name": "agents.experimentation",
            "routing_key": "agents.experimentation",
            "description": "A/B testing, hypothesis validation",
        },
        "@idea-generator": {  # Ideation
            "exchange": "agents.direct",
            "queue_name": "agents.idea.generator",
            "routing_key": "agents.idea.generator",
            "description": "New idea generation, brainstorming",
        },
        # ===== ANALYTICS & INSIGHTS =====
        "@analytics": {  # Analytics Processing
            "exchange": "agents.direct",
            "queue_name": "agents.analytics",
            "routing_key": "agents.analytics",
            "description": "Analytics processing, metrics generation",
        },
        # ===== CUSTOMER INSIGHT =====
        "@customer-insight": {  # Customer Research
            "exchange": "agents.direct",
            "queue_name": "agents.customer.insight",
            "routing_key": "agents.customer.insight",
            "description": "Customer research, insight generation",
        },
        # ===== COMPLIANCE & VALIDATION (EXISTING) =====
        "compliance.audits": {
            "exchange": "agencyos_exchange",
            "queue_name": "compliance_events",
            "routing_key": "compliance.audits",
            "description": "Compliance audit events",
        },
        "agents.ping": {  # Atlas TTL Queue (existing)
            "exchange": "agents.direct",
            "queue_name": "agents.atlas_ttl_queue",
            "routing_key": "agents.direct",
            "description": "ATLAS TTL queue for ping operations",
        },
    }

    def __init__(self):
        """Initialize routing config service with environment-based defaults."""
        self._env_exchange = os.getenv("RABBITMQ_EXCHANGE", "agencyos_exchange")
        self._env_queue_prefix = os.getenv("RABBITMQ_QUEUE_PREFIX", "")
        self._env_routing_prefix = os.getenv("RABBITMQ_ROUTING_KEY_PREFIX", "")

    def determine_routing_configuration(self, message_type: str) -> Dict[str, str]:
        """
        Determine routing configuration based on message type.

        Args:
            message_type: Type of message (e.g., "@jaavis", "compliance.audits")

        Returns:
            Dictionary with exchange, queue_name, and routing_key

        Raises:
            ValueError: If message type is not recognized
        """
        # Check if environment variable overrides the message type directly
        env_queue = os.getenv("RABBITMQ_QUEUE")

        # Try exact match in default configurations first
        config = self.DEFAULT_ROUTING_CONFIG.get(message_type)

        if config:
            return config

        # If no direct match, try to create a new entry based on message type
        if not env_queue:
            raise ValueError(
                f"Unknown message type: {message_type}. "
                f"Use one of the known types or set RABBITMQ_QUEUE env var."
            )

        # Use environment variable override for dynamic queue creation
        return {
            "exchange": self._env_exchange,
            "queue_name": env_queue,
            "routing_key": env_queue,
            "description": f"Dynamic queue from env: {env_queue}",
        }

    def get_agent_queue(self, agent_name: str) -> Dict[str, str]:
        """
        Get routing configuration for a specific agent.

        Args:
            agent_name: Agent identifier (e.g., "@jaavis", "@athena")

        Returns:
            Routing configuration dictionary

        Raises:
            ValueError: If agent not found
        """
        return self.determine_routing_configuration(agent_name)

    def get_all_agent_queues(self) -> Dict[str, Dict[str, str]]:
        """
        Get all registered agent queue configurations.

        Returns:
            Dictionary mapping agent names to their routing configs
        """
        return {
            name: config
            for name, config in self.DEFAULT_ROUTING_CONFIG.items()
            if name.startswith("@")  # Filter only agents (not system queues)
        }


# Singleton instance for easy import
routing_config = RoutingConfigService()


if __name__ == "__main__":
    # Demo: Print all agent queues
    print("=== AGENCYOS AGENT QUEUE CONFIGURATION ===\n")

    for agent_name, config in routing_config.get_all_agent_queues().items():
        print(f"{agent_name}:")
        print(f"  Exchange: {config['exchange']}")
        print(f"  Queue: {config['queue_name']}")
        print(f"  Routing Key: {config['routing_key']}")
        print(f"  Description: {config.get('description', 'N/A')}")
        print("-" * 60)
