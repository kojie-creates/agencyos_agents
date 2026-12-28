"""
AgencyOS Health Check Service (Phase 3 Hardening)
Provides real liveness and readiness probes instead of fake "health OK" prints.
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import Dict, Any


class HealthCheckService:
    """
    Provides real health checks for service dependencies.
    Replaces fake 'print("health OK")' with actual dependency verification.
    """

    def __init__(self):
        self.rabbitmq_host = "localhost"
        self.rabbitmq_port = 5672
        self.rabbitmq_vhost = "agencyos"
        self.rabbitmq_default_user = "kojie"
        self.rabbitmq_password = "somepassword"
        self.supabase_url = "https://example.supabase.co"

    async def check_rabbitmq_connection(self) -> Dict[str, Any]:
        """Check RabbitMQ connection and return status with details."""
        try:
            # Attempt to connect to RabbitMQ management or AMQP endpoint
            import aiohttp

            # Try management API health check first (HTTP)
            async with aiohttp.ClientSession() as session:
                url = f"http://localhost:{self.rabbitmq_port}/api/health"
                try:
                    async with session.get(
                        url, timeout=aiohttp.ClientTimeout(total=5)
                    ) as response:
                        if response.status == 200:
                            health_data = await response.json()
                            return {
                                "status": "healthy",
                                "service": "rabbitmq",
                                "details": {
                                    "connection": "successful",
                                    "protocol": "AMQP",
                                    "vhost": self.rabbitmq_vhost,
                                },
                                "data": health_data,
                            }
                        elif response.status == 503:
                            return {
                                "status": "degraded",
                                "service": "rabbitmq",
                                "details": {
                                    "connection": "timeout",
                                    "message": f"RabbitMQ vhost '{self.rabbitmq_vhost}' not found or service unhealthy",
                                },
                            }
                        else:
                            response_text = await response.text()
                            return {
                                "status": "unhealthy",
                                "service": "rabbitmq",
                                "details": {
                                    "error": f"HTTP {response.status}",
                                    "message": response_text[:200],
                                },
                            }
                except asyncio.TimeoutError:
                    return {
                        "status": "unhealthy",
                        "service": "rabbitmq",
                        "details": {"connection": "timeout"},
                    }
                except aiohttp.ClientConnectionError as e:
                    return {
                        "status": "unhealthy",
                        "service": "rabbitmq",
                        "details": {"connection": "failed", "error": str(e)[:100]},
                    }
        except Exception as e:
            return {
                "status": "unhealthy",
                "service": "rabbitmq",
                "details": {"connection": "exception", "error": str(e)[:100]},
            }

    async def check_database_connection(self) -> Dict[str, Any]:
        """Check Supabase connection and return status with details."""
        try:
            import aiohttp

            url = f"{self.supabase_url}/rest/v1/health"

            async with aiohttp.ClientSession() as session:
                async with session.get(
                    url, timeout=aiohttp.ClientTimeout(total=5)
                ) as response:
                    if response.status in [200, 401]:  # 401 is expected (unauthorized)
                        return {
                            "status": "healthy",
                            "service": "supabase",
                            "details": {
                                "connection": "successful",
                                "database": "reachable",
                            },
                        }
                    elif response.status in [403, 503]:
                        return {
                            "status": "degraded",
                            "service": "supabase",
                            "details": {"connection": "timeout_or_forbidden"},
                        }
                    else:
                        return {
                            "status": "unhealthy",
                            "service": "supabase",
                            "details": {"error": f"HTTP {response.status}"},
                        }
        except asyncio.TimeoutError:
            return {
                "status": "unhealthy",
                "service": "supabase",
                "details": {"connection": "timeout"},
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "service": "supabase",
                "details": {"connection": "exception", "error": str(e)[:100]},
            }

    async def check_rabbitmq_queue_depth(self, queue_name: str) -> Dict[str, Any]:
        """Check RabbitMQ queue depth for a specific queue."""
        try:
            from importlib import import_module

            aio_pika = import_module("aio_pika")

            # Connect to RabbitMQ
            connection = await asyncio.wait_for(
                aio_pika.connect_robust(
                    f"amqp://{self.rabbitmq_default_user}:{self.rabbitmq_password}@{self.rabbitmq_host}:{self.rabbitmq_port}/{self.rabbitmq_vhost}",
                    heartbeat=5,
                ),
                timeout=10.0,
            )

            channel = await connection.channel()
            queue = await channel.get_queue(queue_name)

            return {
                "status": "healthy",
                "service": "rabbitmq",
                "queue": queue_name,
                "details": {
                    "message_count": queue.message_count,
                    "consumer_count": queue.consumer_count,
                },
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "service": "rabbitmq",
                "queue": queue_name,
                "details": {"error": str(e)[:100]},
            }

    async def full_health_check(self) -> Dict[str, Any]:
        """Run all health checks and return comprehensive status."""
        results = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service": "health_check_service",
            "checks": {},
        }

        # Run async health checks
        rabbitmq_health = await self.check_rabbitmq_connection()
        supabase_health = await self.check_supabase_connection()

        results["checks"]["rabbitmq"] = rabbitmq_health
        results["checks"]["supabase"] = supabase_health

        # Determine overall status
        if (
            rabbitmq_health["status"] == "healthy"
            and supabase_health["status"] == "healthy"
        ):
            results["overall_status"] = "healthy"
        elif (
            rabbitmq_health["status"] == "unhealthy"
            or supabase_health["status"] == "unhealthy"
        ):
            results["overall_status"] = "unhealthy"
        else:
            results["overall_status"] = "degraded"

        return results

    async def readiness_check(self) -> Dict[str, Any]:
        """Check if service is ready to accept traffic."""
        health = await self.full_health_check()

        # Service is ready only if all dependencies are healthy
        if health["overall_status"] == "healthy":
            return {"status": "ready", "message": "Service is ready to accept traffic"}
        else:
            return {
                "status": "not_ready",
                "message": f"Cannot accept traffic: {health['overall_status']}",
                "checks": health["checks"],
            }


# Singleton instance for use in runner service
_health_service_instance = None


async def get_health_service():
    """Get or create HealthCheckService singleton."""
    global _health_service_instance
    if _health_service_instance is None:
        _health_service_instance = HealthCheckService()
    return _health_service_instance


if __name__ == "__main__":
    # Test health checks manually
    async def main():
        service = HealthCheckService()

        print("=== RabbitMQ Connection Check ===")
        rabbitmq_health = await service.check_rabbitmq_connection()
        print(json.dumps(rabbitmq_health, indent=2))

        print("\n=== Supabase Connection Check ===")
        supabase_health = await service.check_supabase_connection()
        print(json.dumps(supabase_health, indent=2))

        print("\n=== Full Health Check ===")
        full_health = await service.full_health_check()
        print(json.dumps(full_health, indent=2))

        print("\n=== Readiness Check ===")
        readiness = await service.readiness_check()
        print(json.dumps(readiness, indent=2))

    asyncio.run(main())
