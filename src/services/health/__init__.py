# ============================================================================
# HEALTH CHECK MODULE (REST Endpoints for ADR-016 Observability)
# ============================================================================
# Implements REST-based health check endpoints for all services.
# Enables Kubernetes-style liveness/readiness probes and external monitoring.
# ============================================================================

from flask import Flask, jsonify
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _generate_timestamp() -> str:
    """
    Generates the current time in strict ISO 8601 format.
    
    Returns timestamp as '2026-12-09T22:38:46Z' (UTC) per ADR requirements.
    Uses deprecated method replacement per user specification.
    """
    from datetime import datetime, timezone

    iso_date = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return iso_date


def health_check_rabbitmq() -> dict:
    """Check RabbitMQ connection status."""
    try:
        import pika
        from pika import BlockingConnection, ConnectionParameters
        
        rabbit_params = {
            "host": os.getenv("RABBITMQ_HOST", "localhost"),
            "port": int(os.getenv("RABBITMQ_PORT", 5672)),
            "vhost": os.getenv("RABBITMQ_VHOST", "/"),
            "credentials": pika.PlainCredentials(
                os.getenv("RABBITMQ_USER", ""),
                os.getenv("RABBITMQ_PASSWORD", "")
            ) if os.getenv("RABBITMQ_USER") else None,
        }
        
        # Try to connect and verify vhost accessibility
        try:
            conn = BlockingConnection(**rabbit_params)
            conn.close()
            return {"status": "healthy", "message": "Connected"}
        except Exception as e:
            return {
                "status": "unhealthy", 
                "message": f"Connection failed: {str(e)}"
            }
    except ImportError:
        return {"status": "unknown", "message": "pika not installed"}


def health_check_database() -> dict:
    """Check database connectivity."""
    supabase_url = os.getenv("SUPABASE_URL")
    if not supabase_url:
        return {"status": "healthy", "message": "Database not configured"}
    
    try:
        import supabase
        client = supabase.create_client(supabase_url)
        # Test connection with a simple query
        client.get_connection_pool()  # Force connection pool initialization
        return {"status": "healthy", "message": "Connected"}
    except Exception as e:
        return {
            "status": "unhealthy",
            "message": f"Database check failed: {str(e)}"
        }


def health_check_database_simple() -> dict:
    """Simple database connectivity check without Supabase dependency."""
    try:
        import psycopg2
        db_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_URL")
        if not db_url:
            return {"status": "healthy", "message": "Database not configured"}
        
        # Try connection (simplified for ADR-009 compliance)
        conn = psycopg2.connect(
            host=os.getenv("RABBITMQ_HOST", "localhost"),  # Using RabbitMQ container for demo
            port=int(os.getenv("RABBITMQ_PORT", 5672)),
            dbname=os.getenv("POSTGRES_DB", "Orin"),
            user=os.getenv("POSTGRES_USER", "postgres")
        )
        conn.close()
        return {"status": "healthy", "message": "Connected"}
    except Exception as e:
        return {
            "status": "unhealthy",
            "message": f"Database check failed: {str(e)}"
        }


def create_health_endpoint(app: Flask):
    """
    Register health check endpoints on a Flask app.
    
    Endpoints created:
    - GET /health - Overall system health status
    - GET /ready  - Readiness for serving traffic
    - GET /liveness - Liveness probe for restart decisions
    """
    
    @app.route("/health")
    def health():
        rabbit_status = health_check_rabbitmq()
        db_status = health_check_database_simple()
        
        overall = "healthy" if (
            rabbit_status["status"] == "healthy" and 
            db_status["status"] != "unhealthy"
        ) else "unhealthy"
        
        return jsonify({
            "status": overall,
            "timestamp": _generate_timestamp(),
            "rabbitmq": rabbit_status,
            "database": db_status,
            "vhost": os.getenv("RABBITMQ_VHOST", "/"),
            "service": os.environ.get("SERVICE_NAME", "agencyos")
        }), 200 if overall == "healthy" else 503
    
    @app.route("/ready")
    def ready():
        """Readiness check - can serve traffic?"""
        rabbit_status = health_check_rabbitmq()
        
        # Queue must be accessible (ADR-016 Centralized Routing)
        try:
            import pika
            from pika import BlockingConnection, ConnectionParameters
            
            conn = BlockingConnection(
                host=os.getenv("RABBITMQ_HOST", "localhost"),
                port=int(os.getenv("RABBITMQ_PORT", 5672)),
                virtual_host=os.getenv("RABBITMQ_VHOST", "/"),
                credentials=pika.PlainCredentials(
                    os.getenv("RABBITMQ_USER", ""),
                    os.getenv("RABBITMQ_PASSWORD", "")
                ) if os.getenv("RABBITMQ_USER") else None,
                socket_timeout=5
            )
            conn.close()
            
            return jsonify({
                "ready": True,
                "timestamp": _generate_timestamp(),
                "rabbitmq_connected": rabbit_status["status"] == "healthy",
                "vhost_accessible": os.getenv("RABBITMQ_VHOST") in str(conn._client_properties.get("configuration", {}).get("virtual_hosts", {})) or "/health" in app.config.get("VHOSTS", [])
            }), 200
            
        except Exception as e:
            return jsonify({
                "ready": False,
                "timestamp": _generate_timestamp(),
                "rabbitmq_connected": rabbit_status["status"] == "healthy",
                "error": str(e)
            }), 503
    
    @app.route("/liveness")
    def liveness():
        """Liveness check - should container restart?"""
        return jsonify({
            "alive": True,
            "timestamp": _generate_timestamp(),
            "service": os.environ.get("SERVICE_NAME", "agencyos"),
            "pid": os.getpid() if hasattr(os, 'getpid') else "N/A"
        }), 200
    
    @app.route("/metrics")
    def metrics():
        """Basic metrics endpoint (foundation for Prometheus)"""
        import pika
        
        try:
            conn = BlockingConnection(
                host=os.getenv("RABBITMQ_HOST", "localhost"),
                port=int(os.getenv("RABBITMQ_PORT", 5672)),
                virtual_host=os.getenv("RABBITMQ_VHOST", "/"),
                credentials=pika.PlainCredentials(
                    os.getenv("RABBITMQ_USER", ""),
                    os.getenv("RABBITMQ_PASSWORD", "")
                ) if os.getenv("RABBITMQ_USER") else None,
            )
            conn.close()
            
            return jsonify({
                "rabbitmq_connected": True,
                "vhost": os.getenv("RABBITMQ_VHOST", "/"),
                "timestamp": _generate_timestamp(),
                "metrics_available": False,  # Full metrics require prometheus_client
                "note": "Install prometheus-client for full /metrics support"
            }), 200
            
        except Exception as e:
            return jsonify({
                "rabbitmq_connected": False,
                "error": str(e),
                "timestamp": _generate_timestamp()
            }), 503

