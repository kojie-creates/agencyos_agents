# ==================================================
# model_health.py
# Monitors health and performance of dual-model system
# Tracks VRAM usage, latency, and error rates
# ==================================================

import json
import time
from datetime import datetime
from typing import Any, Dict, Optional, List
from dataclasses import dataclass, field


@dataclass
class ModelHealthMetrics:
    """Health metrics for a model."""

    model_name: str
    vram_used_gb: float
    vram_total_gb: float
    gpu_utilization_pct: float
    temperature_c: float
    latency_ms: Optional[float] = None
    tokens_per_second: Optional[float] = None
    error_count: int = 0
    last_error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "model_name": self.model_name,
            "vram_used_gb": self.vram_used_gb,
            "vram_total_gb": self.vram_total_gb,
            "vram_available_gb": self.vram_total_gb - self.vram_used_gb,
            "gpu_utilization_pct": self.gpu_utilization_pct,
            "temperature_c": self.temperature_c,
            "latency_ms": self.latency_ms if self.latency_ms is not None else None,
            "tokens_per_second": (
                self.tokens_per_second if self.tokens_per_second is not None else None
            ),
        }


class ModelHealthMonitor:
    """Monitors health and performance of dual-model system."""

    def __init__(self):
        self.model_metrics: Dict[str, ModelHealthMetrics] = {}
        self.health_history: List[Dict] = []
        self.latency_samples: Dict[str, List[float]] = {
            "Qwen3.5-9B-Q4_K_M": [],
            "LFM2.5-1.2B-Instruct": [],
        }

    def record_metrics(self, metrics_dict: dict):
        """Records health metrics from system."""
        vram_used = metrics_dict.get("vram_used_gb", 0)
        vram_total = metrics_dict.get("vram_total_gb", 12.0)
        gpu_util = metrics_dict.get("gpu_utilization_pct", 0)
        temperature = metrics_dict.get("temperature_c", 0)

        for model_name in ["Qwen3.5-9B-Q4_K_M", "LFM2.5-1.2B-Instruct"]:
            if model_name not in self.model_metrics:
                self.model_metrics[model_name] = ModelHealthMetrics(
                    model_name=model_name,
                    vram_used_gb=vram_used,
                    vram_total_gb=vram_total,
                    gpu_utilization_pct=gpu_util,
                    temperature_c=temperature,
                )

            self.model_metrics[model_name].vram_used_gb = vram_used
            self.model_metrics[model_name].vram_total_gb = vram_total
            self.model_metrics[model_name].gpu_utilization_pct = gpu_util
            self.model_metrics[model_name].temperature_c = temperature

        timestamp = datetime.now().isoformat()
        health_snapshot = {
            "timestamp": timestamp,
            "models": {k: v.to_dict() for k, v in self.model_metrics.items()},
            "total_vram_used_gb": vram_used,
            "total_vram_available_gb": vram_total - vram_used,
        }

        self.health_history.append(health_snapshot)

    def record_latency(self, model_name: str, latency_ms: float):
        """Records latency measurement for a model."""
        if model_name not in self.latency_samples:
            self.latency_samples[model_name] = []

        self.latency_samples[model_name].append(latency_ms)

        if len(self.latency_samples[model_name]) > 100:
            self.latency_samples[model_name] = self.latency_samples[model_name][-100:]

    def get_model_health(self, model_name: str) -> Optional[ModelHealthMetrics]:
        """Gets health metrics for a specific model."""
        return self.model_metrics.get(model_name)

    def get_all_health(self) -> Dict[str, Any]:
        """Gets health metrics for all models."""
        return {
            model: metrics.to_dict() for model, metrics in self.model_metrics.items()
        }

    def get_latency_stats(self, model_name: str) -> dict:
        """Gets latency statistics for a model."""
        samples = self.latency_samples.get(model_name, [])

        if not samples:
            return {
                "model": model_name,
                "sample_count": 0,
                "min_ms": None,
                "max_ms": None,
                "avg_ms": None,
                "p95_ms": None,
            }

        sorted_samples = sorted(samples)
        p95_index = int(len(sorted_samples) * 0.95)

        return {
            "model": model_name,
            "sample_count": len(samples),
            "min_ms": min(samples),
            "max_ms": max(samples),
            "avg_ms": sum(samples) / len(samples),
            "p95_ms": sorted_samples[min(p95_index, len(sorted_samples) - 1)],
        }

    def get_health_report(self) -> dict:
        """Generates comprehensive health report."""
        latency_stats = {
            model: self.get_latency_stats(model)
            for model in self.latency_samples.keys()
        }

        model_health = self.get_all_health()

        return {
            "timestamp": datetime.now().isoformat(),
            "model_health": model_health,
            "latency_stats": latency_stats,
            "health_history_length": len(self.health_history),
            "models_monitoring": list(self.model_metrics.keys()),
        }

    def check_health_alerts(self) -> list:
        """Checks for health alerts."""
        alerts = []

        for model_name, metrics in self.model_metrics.items():
            vram_available = metrics.vram_total_gb - metrics.vram_used_gb
            vram_usage_pct = (
                (metrics.vram_used_gb / metrics.vram_total_gb) * 100
                if metrics.vram_total_gb > 0
                else 0
            )

            if vram_usage_pct > 85:
                alerts.append(
                    {
                        "severity": "HIGH",
                        "model": model_name,
                        "message": f"VRAM usage at {vram_usage_pct:.1f}% - consider unloading models",
                    }
                )

            if metrics.temperature_c > 70:
                alerts.append(
                    {
                        "severity": "MEDIUM",
                        "model": model_name,
                        "message": f"GPU temperature at {metrics.temperature_c}°C",
                    }
                )

        return alerts

    def clear_latency_history(self):
        """Clears latency history (useful for testing)."""
        self.latency_samples = {model: [] for model in self.latency_samples.keys()}

    def get_recent_health_snapshots(self, count: int = 10) -> List[dict]:
        """Gets recent health snapshots."""
        return (
            self.health_history[-count:]
            if len(self.health_history) >= count
            else self.health_history[:]
        )
