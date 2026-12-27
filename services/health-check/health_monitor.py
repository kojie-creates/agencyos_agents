#!/usr/bin/env python3
"""
Service Health Check Monitor
Polls each service's /health endpoint and records metrics in Supabase.
Can run as a standalone periodic job or be integrated into an existing scheduler.
"""

import os
import time
import json
import signal
import logging
import argparse
from datetime import datetime, timezone
from typing import Dict, Optional, List, Any
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
import threading
import requests

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAS_PSYCOPG2 = True
except ImportError:
    HAS_PSYCOPG2 = False

try:
    import psycopg2_pool
    HAS_PSYCOPG2_POOL = True
except ImportError:
    HAS_PSYCOPG2_POOL = False

try:
    import supabase
    HAS_SUPABASE = True
except ImportError:
    HAS_SUPABASE = False

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)


@dataclass
class ServiceConfig:
    """Configuration for a single service health check."""
    name: str
    endpoint: str
    port: int
    method: str = "GET"
    timeout: int = 10
    healthy_threshold: int = 2
    unhealthy_threshold: int = 2
    expected_status_code: int = 200
    headers: Optional[Dict[str, str]] = None
    body: Optional[str] = None


@dataclass
class HealthCheckResult:
    """Result of a single health check."""
    service_name: str
    status: Optional[str] = None  # 'healthy', 'unhealthy', 'timeout', 'error'
    status_code: Optional[int] = None
    response_time_ms: Optional[float] = None
    response_size_bytes: Optional[int] = None
    error_message: Optional[str] = None
    check_time: datetime = None  # type: ignore


@dataclass
class ServiceMetrics:
    """Metrics for a service."""
    service_name: str
    port: Optional[int] = None
    pid: Optional[int] = None
    memory_bytes: Optional[int] = None
    memory_percent: Optional[float] = None
    cpu_percent: Optional[float] = None
    hostname: Optional[str] = None
    container_name: Optional[str] = None
    collected_at: datetime = None  # type: ignore


class HealthCheckMonitor:
    """Main health check monitor class."""
    
    def __init__(
        self,
        db_url: str,
        config_path: Optional[str] = None,
        service_configs: Optional[List[ServiceConfig]] = None,
        check_interval: int = 30,
        max_workers: int = 5,
        log_file: Optional[str] = None,
    ):
        """Initialize the health check monitor."""
        self.db_url = db_url
        self.config_path = config_path
        self.service_configs = service_configs or []
        self.check_interval = check_interval
        self.max_workers = max_workers
        self.log_file = log_file
        self._running = False
        self._stopping = False
        self._config_lock = threading.Lock()
        self._metrics = {}  # service_name -> ServiceMetrics
        self._metrics_lock = threading.Lock()
        
        # Store signal handler for later installation
        def _signal_handler_func(signum, frame):
            """Signal handler for graceful shutdown."""
            logger.info(f"Received signal {signum}, shutting down...")
            self._stopping = True
        
        self._signal_handler = _signal_handler_func
        
        # Set up signal handlers
        signal.signal(signal.SIGTERM, self._signal_handler)
        signal.signal(signal.SIGINT, self._signal_handler)
        
        # Connection pool
        self._db_pool: Optional[Any] = None
        
        # Auto-discover config file in mounted directory
        import glob
        self.config_path = os.path.join(os.getcwd(), 'config', 'services.json')
        if not os.path.exists(self.config_path):
            found_config = glob.glob(os.path.join(os.getcwd(), '**', 'services.json'), recursive=True)
            if found_config:
                self.config_path = found_config[0]
                logger.info(f"Auto-discovered config: {self.config_path}")
        
        # Load configurations
        self._load_config()
        
        # Setup logging to file if specified
        if log_file:
            os.makedirs(os.path.dirname(log_file), exist_ok=True)
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(logging.INFO)
            file_handler.setFormatter(logging.Formatter(
                "%(asctime)s [%(levelname)s] %(message)s"
            ))
            logger.addHandler(file_handler)

    def _load_config(self) -> None:
        """Load configuration from file if specified."""
        if self.config_path and os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r') as f:
                    config = json.load(f)
                
                services_data = []
                if isinstance(config, list):
                    services_data = config
                elif isinstance(config, dict):
                    services_data = config.get('services', [])
                
                for svc in services_data:
                    if svc and svc.get('name'):
                        self.service_configs.append(
                            ServiceConfig(
                                name=svc.get('name'),
                                endpoint=svc.get('endpoint', '/health'),
                                port=svc.get('port'),
                                method=svc.get('method', 'GET'),
                                timeout=svc.get('timeout', 10),
                                healthy_threshold=svc.get('healthy_threshold', 2),
                                unhealthy_threshold=svc.get('unhealthy_threshold', 2),
                                expected_status_code=svc.get('expected_status_code', 200),
                                headers=svc.get('headers'),
                                body=svc.get('body'),
                            )
                        )
                logger.info(f"Loaded {len(self.service_configs)} services from config: {self.config_path}")
            except Exception as e:
                logger.error(f"Failed to load config from {self.config_path}: {e}")

    def _connect_db(self) -> Any:
        """Create database connection."""
        if not HAS_PSYCOPG2:
            raise ImportError("psycopg2 is required for database operations. Install with: pip install psycopg2-binary")
        
        parsed_db = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', '5432')),
            'database': os.getenv('DB_NAME', 'postgres'),
            'user': os.getenv('DB_USER', 'postgres'),
            'password': os.getenv('DB_PASSWORD', ''),
            'connect_timeout': 10,
        }
        
        conn = psycopg2.connect(**parsed_db)
        return conn

    def _get_pool(self) -> Any:
        """Get or create connection pool."""
        if self._db_pool is None:
            parsed_db = {
                'host': os.getenv('DB_HOST', 'localhost'),
                'port': int(os.getenv('DB_PORT', '5432')),
                'database': os.getenv('DB_NAME', 'postgres'),
                'user': os.getenv('DB_USER', 'postgres'),
                'password': os.getenv('DB_PASSWORD', ''),
                'pool_name': 'health_check_monitor',
            }
            
            self._db_pool = psycopg2_pool.ConnectionPool(min_size=2, max_size=10, retry_timeout=10, **parsed_db)
        return self._db_pool

    def _signal_handler_func(self, signum, frame):
        """Signal handler for graceful shutdown."""
        logger.info(f"Received signal {signum}, shutting down...")
        self._stopping = True

    def _get_service_url(self, service_config: ServiceConfig) -> str:
        """Build the health check URL for a service."""
        base_url = os.getenv('SERVICE_BASE_URL', 'http://localhost')
        return f"{base_url}:{service_config.port}{service_config.endpoint}"

    def check_single_service(self, service_config: ServiceConfig) -> HealthCheckResult:
        """Perform health check on a single service."""
        result = HealthCheckResult(service_name=service_config.name)
        
        try:
            url = self._get_service_url(service_config)
            
            start_time = time.time()
            response = requests.request(
                method=service_config.method,
                url=url,
                timeout=service_config.timeout,
                headers=service_config.headers,
                data=service_config.body if service_config.body else None
            )
            elapsed_ms = (time.time() - start_time) * 1000
            
            result.status_code = response.status_code
            result.response_time_ms = elapsed_ms
            result.response_size_bytes = len(response.content) if hasattr(response, 'content') else None
            
            if response.status_code == service_config.expected_status_code:
                result.status = 'healthy'
            else:
                result.status = 'unhealthy'
                
        except requests.exceptions.Timeout:
            result.status = 'timeout'
            result.error_message = f"Request timed out after {service_config.timeout}s"
        except requests.exceptions.ConnectionError as e:
            result.status = 'unhealthy'
            result.error_message = f"Connection error: {str(e)}"
        except Exception as e:
            result.status = 'unhealthy'
            result.error_message = f"Error checking health endpoint: {str(e)}"
        
        if HAS_PSUTIL:
            try:
                service_metrics = self._collect_process_metrics(service_config.name)
                
                with self._metrics_lock:
                    existing_metrics = self._metrics.get(service_config.name)
                    if existing_metrics:
                        for key in service_metrics.__dict__:
                            setattr(existing_metrics, key, getattr(service_metrics, key))
                    else:
                        self._metrics[service_config.name] = service_metrics
            except Exception as e:
                logger.warning(f"Could not collect metrics for {service_config.name}: {e}")
        
        return result

    def _collect_process_metrics(self, service_name: str) -> ServiceMetrics:
        """Collect process metrics using psutil."""
        metrics = ServiceMetrics(service_name=service_name)
        
        if HAS_PSUTIL:
            try:
                processes = psutil.process_iter(['pid', 'cpu_percent', 'memory_percent', 'cmdline'])
                
                for proc in processes:
                    try:
                        cmdline = proc.info.get('cmdline', [])
                        if cmdline and service_name.lower() in [c.lower() for c in cmdline]:
                            metrics.pid = proc.info['pid']
                            metrics.cpu_percent = proc.info.get('cpu_percent', 0.0)
                            metrics.memory_bytes = int(proc.info.get('memory_info', ()).rss)
                            cmd_str = ' '.join(cmdline)
                            for svc in self.service_configs:
                                if f"/agencyos_{svc.name}" in cmd_str or f"service={svc.name}" in cmd_str:
                                    metrics.container_name = f"agencyos-{svc.name}"
                                    break
                            break
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
            except Exception as e:
                logger.debug(f"Could not collect process list: {e}")
        
        return metrics

    def _record_metrics(self, result: HealthCheckResult, service_config: ServiceConfig) -> None:
        """Record health check result and metrics to database."""
        if not self._db_pool:
            return
        
        conn = None
        try:
            conn = self._db_pool.acquire()
            
            self._insert_health_check_log(conn, result, service_config)
            self._update_health_check_summary(conn, result, service_config)
            
            if HAS_PSUTIL:
                self._insert_metrics(conn, service_config, result.response_time_ms)
            
        except Exception as e:
            logger.error(f"Failed to record health check for {service_config.name}: {e}")
        finally:
            if conn and hasattr(conn, 'close'):
                conn.close()

    def _insert_health_check_log(self, conn, result: HealthCheckResult, service_config: ServiceConfig) -> None:
        """Insert health check log entry."""
        
        record = {
            'service_name': result.service_name,
            'status': result.status,
            'status_code': result.status_code,
            'response_time_ms': result.response_time_ms,
            'error_message': result.error_message,
            'checked_at': datetime.now(timezone.utc).isoformat(),
        }
        
        conn.cursor().execute("""
            INSERT INTO health_check_logs (service_name, status, status_code, response_time_ms, error_message, checked_at)
            VALUES (%(service_name)s, %(status)s, %(status_code)s, %(response_time_ms)s, %(error_message)s, %(checked_at)s)
        """, record)

    def _update_health_check_summary(self, conn, result: HealthCheckResult, service_config: ServiceConfig) -> None:
        """Update or insert health check summary."""
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT current_count, last_healthy_at
            FROM health_check_summary WHERE service_name = %s
        """, (result.service_name,))
        
        row = cursor.fetchone()
        current_count = row[0] if row else 0
        last_healthy_at = row[1] if row else None
        
        if result.status == 'unhealthy':
            current_count += 1
        else:
            current_count = 1
            last_healthy_at = datetime.now(timezone.utc).isoformat()
        
        cursor.execute("""
            INSERT INTO health_check_summary (service_name, current_consecutive_status, last_healthy_at)
            VALUES (%(service_name)s, %(current_count)s, %(last_healthy_at)s)
            ON CONFLICT (service_name) DO UPDATE SET
                current_consecutive_status = EXCLUDED.current_consecutive_status,
                last_healthy_at = EXCLUDED.last_healthy_at
        """, {'service_name': result.service_name, 'current_count': current_count, 'last_healthy_at': last_healthy_at})

    def _insert_metrics(self, conn, service_config: ServiceConfig, response_time_ms: float) -> None:
        """Insert service metrics."""
        
        if not HAS_PSUTIL or response_time_ms is None:
            return
        
        record = {
            'service_name': service_config.name,
            'response_time_ms': response_time_ms,
            'collected_at': datetime.now(timezone.utc).isoformat(),
        }
        
        conn.cursor().execute("""
            INSERT INTO service_metrics (service_name, response_time_ms, collected_at)
            VALUES (%(service_name)s, %(response_time_ms)s, %(collected_at)s)
        """, record)

    def run(self) -> None:
        """Run the health check monitor loop."""
        # Establish database connection pool
        if not self._db_pool:
            try:
                self._connect_db()
            except Exception as e:
                logger.error(f"Failed to connect to database: {e}")
                return

        if self._stopping:
            logger.info("Shutdown requested before startup, exiting")
            return
        
        self._running = True
        logger.info("Starting health check monitor")
        
        if not self.service_configs:
            logger.warning("No service configurations loaded")
            return
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {}
            
            while self._running:
                for service_config in self.service_configs:
                    future = executor.submit(self.check_single_service, service_config)
                    futures[future] = service_config
                
                done_futures = [f for f in futures if f.done()]
                remaining = len(futures) - len(done_futures)
                for future in done_futures:
                    result = future.result()
                    service_config = futures.pop(future)
                    
                    self._record_metrics(result, service_config)
                
                if self._running and remaining > 0:
                    time.sleep(self.check_interval)
                time.sleep(self.check_interval)

    def stop(self) -> None:
        """Stop the monitor gracefully."""
        self._stopping = True
        self._running = False
        logger.info("Stopping health check monitor...")


def _construct_db_url() -> str:
    """Construct database URL from environment variables if DB_URL not set."""
    db_url = os.getenv('DB_URL')
    if db_url:
        return db_url
    
    return f"postgresql://{os.getenv('DB_USER', 'postgres')}:{os.getenv('DB_PASSWORD', '')}@{os.getenv('DB_HOST', 'localhost')}:{os.getenv('DB_PORT', '5432')}/{os.getenv('DB_NAME', 'postgres')}"


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description='Service Health Check Monitor')
    parser.add_argument('--db-url', help='Database connection URL (defaults to DB_URL env var)')
    parser.add_argument('--config', '-c', help='Path to JSON config file')
    parser.add_argument('--interval', '-i', type=int, default=30, help='Check interval in seconds (default: 30)')
    parser.add_argument('--workers', '-w', type=int, default=5, help='Number of parallel workers (default: 5)')
    
    args = parser.parse_args()
    
    db_url_arg = args.db_url if args.db_url else os.getenv('DB_URL')
    
    if not db_url_arg:
        db_url_arg = f"postgresql://{os.getenv('DB_USER', 'postgres')}:{os.getenv('DB_PASSWORD', '')}@{os.getenv('DB_HOST', 'localhost')}:{os.getenv('DB_PORT', '5432')}/{os.getenv('DB_NAME', 'postgres')}"
    
    service_configs = []
    if args.config and os.path.exists(args.config):
        with open(args.config, 'r') as f:
            services = json.load(f)
        
        services_data = []
        if isinstance(services, dict):
            services_data = services.get('services', [])
        else:
            services_data = services
        
        for svc in services_data:
            if svc and svc.get('name'):
                service_configs.append(
                    ServiceConfig(
                        name=svc.get('name'),
                        endpoint=svc.get('endpoint', '/health'),
                        port=svc.get('port'),
                        method=svc.get('method', 'GET'),
                        timeout=svc.get('timeout', 10),
                        healthy_threshold=svc.get('healthy_threshold', 2),
                        unhealthy_threshold=svc.get('unhealthy_threshold', 2),
                        expected_status_code=svc.get('expected_status_code', 200),
                        headers=svc.get('headers'),
                        body=svc.get('body'),
                    )
                )
    
    monitor = HealthCheckMonitor(
        db_url=db_url_arg,
        config_path=args.config,
        service_configs=service_configs,
        check_interval=args.interval,
        max_workers=args.workers,
    )
    
    try:
        logger.info("Starting health check monitor")
        monitor.run()
    except KeyboardInterrupt:
        logger.info("Health check monitor interrupted by user")


if __name__ == '__main__':
    main()
