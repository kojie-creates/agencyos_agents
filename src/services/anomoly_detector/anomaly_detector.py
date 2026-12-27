# anomaly_detector.py
"""
Implements Anomaly Detection (ADR-038) for abuse and Denial-of-Service (DoS) detection.
This service monitors system behavior metrics (e.g., request rates, error counts, latency)
and flags activity that deviates significantly from established baselines.
"""

from collections import deque
from typing import List

# Configuration constants (can be loaded from config/settings)
RATE_LIMIT_THRESHOLD = 100  # Max requests per second
SLIDING_WINDOW_SIZE = 60    # Seconds for rate limiting window
ERROR_RATE_THRESHOLD = 0.2  # 20% error rate considered suspicious
LATENCY_DEVIATION_FACTOR = 2.5 # Detect latency 2.5x above moving average

class AnomalyDetector:
    """
    Core service for detecting anomalies in system metrics.
    """
    def __init__(self):
        # Deques to maintain sliding windows for different metrics
        self.request_timestamps: deque[float] = deque(maxlen=RATE_LIMIT_THRESHOLD)
        self.error_counts: deque[float] = deque(maxlen=SLIDING_WINDOW_SIZE)
        self.latency_history: deque[float] = deque(maxlen=SLIDING_WINDOW_SIZE)
        
    def check_rate_limit(self, current_timestamp: float, request_count: int) -> bool:
        """Checks if the current request rate exceeds the predefined threshold."""
        
        # 1. Cleanup old timestamps outside the window
        while self.request_timestamps and self.request_timestamps[0] < current_timestamp - SLIDING_WINDOW_SIZE:
            self.request_timestamps.popleft()
            
        # 2. Check if adding the current request violates the rate limit
        if len(self.request_timestamps) >= RATE_LIMIT_THRESHOLD:
            # If the window is full and the current time is too close to the oldest entry,
            # we might be exceeding the rate. A simpler heuristic:
            time_elapsed = current_timestamp - self.request_timestamps[0]
            if time_elapsed < 1.0 / (RATE_LIMIT_THRESHOLD / SLIDING_WINDOW_SIZE): # Rough check
                 return True # Exceeding rate
        
        self.request_timestamps.append(current_timestamp)
        # A more precise check would count timestamps in the window:
        # return len([t for t in self.request_timestamps if t > current_timestamp - 5]) > RATE_LIMIT_THRESHOLD
        return False # Placeholder for rate check logic refinement

    def record_metric(self, success: bool, latency_ms: float, current_timestamp: float):
        """Records a new metric point (success/fail, latency) and updates internal state."""
        
        # Record latency
        self.latency_history.append(latency_ms)
        
        # Record error rate (1.0 for error, 0.0 for success)
        self.error_counts.append(1.0 if not success else 0.0)
        
        # Note: Rate limit recording is handled separately by the caller for better context.

    def check_error_rate(self) -> bool:
        """Checks if the average error rate in the sliding window is too high."""
        if not self.error_counts:
            return False
        
        avg_error_rate = sum(self.error_counts) / len(self.error_counts)
        return avg_error_rate > ERROR_RATE_THRESHOLD

    def check_latency_anomaly(self) -> bool:
        """Detects if current latency is significantly higher than the historical average."""
        if len(self.latency_history) < 5: # Need enough data points to establish a baseline
            return False
        
        # Simple mean calculation
        mean_latency = sum(self.latency_history) / len(self.latency_history)
        
        # Calculate standard deviation (for a better check)
        variance = sum([(l - mean_latency) ** 2 for l in self.latency_history]) / len(self.latency_history)
        std_dev = variance**0.5
        
        # Check against mean + (Factor * std_dev)
        anomaly_threshold = mean_latency + (LATENCY_DEVIATION_FACTOR * std_dev)
        
        # Since the check_latency_anomaly is called after the metric is recorded,
        # we use the last recorded latency (which is the current one).
        current_latency = self.latency_history[-1]
        
        return current_latency > anomaly_threshold

    def run_checks(self, current_timestamp: float, current_request_count: int) -> List[str]:
        """Runs all checks and returns a list of detected anomalies."""
        anomalies = []

        # 1. Abuse/Rate Limit Check (Simplified: assumes check_rate_limit is called first)
        if self.check_rate_limit(current_timestamp, current_request_count):
            anomalies.append("RATE_LIMIT_EXCEEDED: Request rate is suspiciously high.")

        # 2. Error Rate Check
        if self.check_error_rate():
            anomalies.append("HIGH_ERROR_RATE: Error rate exceeds threshold, indicating abuse or failure.")

        # 3. Latency Check (This check relies on the data being updated *before* calling run_checks)
        if self.check_latency_anomaly():
            anomalies.append("LATENCY_SPIKE: Response latency is significantly higher than normal.")
            
        return anomalies

def initialize_detector() -> AnomalyDetector:
    """Factory function to initialize a fresh detector instance."""
    return AnomalyDetector()
