"""
Performance Monitoring Service - ADR-022 Implementation
Prometheus/Grafana Integration and Performance Dashboards
"""

import json
from typing import Dict, Any
from datetime import datetime


class PrometheusMetricsExporter:
    """
    Prometheus metrics exporter for performance monitoring.
    
    Implements integration with Prometheus/Grafana for observability.
    """
    
    def __init__(self, registry_name: str = "agencyos_performance"):
        self.registry_name = registry_name
        self.metrics_data: Dict[str, Any] = {}
    
    def register_metric(self, metric_name: str, value: float, labels: Dict[str, str] = None):
        """Register a new metric."""
        if metric_name not in self.metrics_data:
            self.metrics_data[metric_name] = {
                "value": 0.0,
                "count": 0,
                "labels": labels or {}
            }
        
        # Update metrics
        current = self.metrics_data[metric_name]
        current["value"] += value
        current["count"] += 1
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get all registered metrics in Prometheus format."""
        return {
            "registry": self.registry_name,
            "timestamp": datetime.utcnow().isoformat(),
            "metrics": {
                name: {
                    "value": data["value"],
                    "count": data["count"],
                    "labels": data.get("labels", {})
                }
                for name, data in self.metrics_data.items()
            }
        }
    
    def export_to_prometheus(self) -> str:
        """Export metrics in Prometheus text format."""
        lines = []
        
        for metric_name, data in self.metrics_data.items():
            label_set = ""
            if data.get("labels"):
                label_parts = [f'{k}="{v}"' for k, v in data["labels"].items()]
                label_set = "{" + ",".join(label_parts) + "}"
            
            lines.append(f"# HELP {metric_name} Performance metric")
            lines.append(f"# TYPE {metric_name} gauge")
            lines.append(f"{metric_name}{label_set} {data['value']}")
        
        return "\n".join(lines)


class GrafanaDashboardConfig:
    """
    Grafana dashboard configuration for performance monitoring.
    
    Creates dashboard panels for performance visualization.
    """
    
    def __init__(self):
        self.panels = []
    
    def add_panel(self, title: str, metric_name: str, y_axis_label: str = "milliseconds"):
        """Add a dashboard panel."""
        panel = {
            "id": len(self.panels) + 1,
            "title": title,
            "type": "graph",
            "datasource": {
                "type": "prometheus",
                "uid": "prometheus"
            },
            "targets": [{
                "expr": f"sum({metric_name}) by (operation)",
                "legendFormat": "{{operation}}"
            }],
            "yAxis": {
                "label": y_axis_label,
                "unit": "ms"
            },
            "gridPos": {
                "x": 0,
                "y": len(self.panels) * 8,
                "w": 12,
                "h": 8
            }
        }
        
        self.panels.append(panel)
        return panel
    
    def get_dashboard_config(self) -> Dict[str, Any]:
        """Get complete dashboard configuration."""
        return {
            "dashboard": {
                "title": "AgencyOS Performance Dashboard",
                "tags": ["performance", "agencyos"],
                "timezone": "browser",
                "panels": self.panels,
                "refresh": "30s",
                "time": {
                    "from": "now-1h",
                    "to": "now"
                }
            }
        }


class PerformanceBudget:
    """
    Performance budgets for enforcing SLAs.
    
    Implements performance budgets to prevent degradation.
    """
    
    def __init__(self):
        self.budgets = {
            "state_transition": {"max_ms": 100, "p95_max_ms": 200},
            "authentication": {"max_ms": 50, "p95_max_ms": 100},
            "token_validation": {"max_ms": 30, "p95_max_ms": 60}
        }
    
    def check_budget(self, operation: str, duration_ms: float) -> Dict[str, Any]:
        """Check if operation stayed within budget."""
        if operation not in self.budgets:
            return {
                "operation": operation,
                "within_budget": True,
                "reason": "No budget defined"
            }
        
        budget = self.budgets[operation]
        exceeded_max = duration_ms > budget["max_ms"]
        exceeded_p95 = duration_ms > budget["p95_max_ms"]
        
        return {
            "operation": operation,
            "duration_ms": duration_ms,
            "budget_max_ms": budget["max_ms"],
            "budget_p95_max_ms": budget["p95_max_ms"],
            "within_budget": not (exceeded_max or exceeded_p95),
            "exceeded_max": exceeded_max,
            "exceeded_p95": exceeded_p95
        }


# Factory functions
def create_prometheus_exporter(registry_name: str = "agencyos_performance") -> PrometheusMetricsExporter:
    """Create and configure Prometheus exporter instance."""
    return PrometheusMetricsExporter(registry_name=registry_name)


def create_grafana_dashboard_config() -> GrafanaDashboardConfig:
    """Create and configure Grafana dashboard configuration."""
    return GrafanaDashboardConfig()


def create_performance_budget() -> PerformanceBudget:
    """Create and configure performance budget instance."""
    return PerformanceBudget()
