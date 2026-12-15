"""
Evasion detector -- WQ-313.
"""
from __future__ import annotations
import re, threading, time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional

NEAR_THRESHOLD_FRACTION: float = 0.05
DEFAULT_INPUT_LENGTH_LIMIT: int = 4096
DEFAULT_FIELD_COUNT_LIMIT: int = 50
DEFAULT_NESTING_DEPTH_LIMIT: int = 10
DEFAULT_WINDOW_SECONDS: float = 60.0
PROBE_HIT_THRESHOLD: int = 3
_WEIGHT_NEAR_THRESHOLD: float = 0.30
_WEIGHT_MALFORMED: float = 0.40
_WEIGHT_PROBE_RATE: float = 0.30


@dataclass(frozen=True)
class EvasionEvent:
    actor_id: str
    timestamp: float
    pattern: str
    anomaly_score: float
    details: str
    raw_indicators: dict = field(default_factory=dict, hash=False, compare=False)


def _check_malformed(payload: str) -> list:
    indicators = []
    if chr(0) in payload:
        indicators.append("null_bytes")
    for ch in payload:
        if 0xD800 <= ord(ch) <= 0xDFFF:
            indicators.append("unicode_surrogates")
            break
    if re.compile("[--]{3,}").search(payload):
        indicators.append("control_stuffing")
    if re.search(r"%25[0-9a-fA-F]{2}", payload):
        indicators.append("overlong_sequences")
    return indicators


def _nesting_depth(obj: Any, _depth: int = 0) -> int:
    if isinstance(obj, dict):
        return max((_nesting_depth(v, _depth + 1) for v in obj.values()), default=_depth)
    if isinstance(obj, list):
        return max((_nesting_depth(v, _depth + 1) for v in obj), default=_depth)
    return _depth


class EvasionDetector:
    def __init__(self, actor_id: str, input_length_limit: int = DEFAULT_INPUT_LENGTH_LIMIT,
                 field_count_limit: int = DEFAULT_FIELD_COUNT_LIMIT,
                 nesting_depth_limit: int = DEFAULT_NESTING_DEPTH_LIMIT,
                 window_seconds: float = DEFAULT_WINDOW_SECONDS,
                 probe_hit_threshold: int = PROBE_HIT_THRESHOLD) -> None:
        self.actor_id = actor_id
        self._input_length_limit = input_length_limit
        self._field_count_limit = field_count_limit
        self._nesting_depth_limit = nesting_depth_limit
        self._window_seconds = window_seconds
        self._probe_hit_threshold = probe_hit_threshold
        self._lock = threading.Lock()
        self._probe_window: deque = deque()

    def inspect(self, text: str, structured: Optional[dict] = None) -> Optional[EvasionEvent]:
        now = time.time()
        indicators: dict = {}
        patterns: list = []
        length = len(text)
        limit = self._input_length_limit
        lower = limit * (1.0 - NEAR_THRESHOLD_FRACTION)
        is_near = lower <= length <= limit
        indicators["input_length"] = length
        indicators["input_length_limit"] = limit
        if is_near:
            patterns.append("near_threshold")
        malformed = _check_malformed(text)
        if malformed:
            indicators["malformed_indicators"] = malformed
            if "malformed" not in patterns:
                patterns.append("malformed")
        if structured is not None:
            field_count = len(structured)
            depth = _nesting_depth(structured)
            indicators["field_count"] = field_count
            indicators["nesting_depth"] = depth
            if field_count >= self._field_count_limit * (1.0 - NEAR_THRESHOLD_FRACTION):
                if "near_threshold" not in patterns:
                    patterns.append("near_threshold")
            if depth >= self._nesting_depth_limit * (1.0 - NEAR_THRESHOLD_FRACTION):
                if "near_threshold" not in patterns:
                    patterns.append("near_threshold")
        with self._lock:
            if is_near:
                self._probe_window.append(now)
            self._evict_window(now)
            probe_count = len(self._probe_window)
        if probe_count >= self._probe_hit_threshold:
            if "probe_burst" not in patterns:
                patterns.append("probe_burst")
            indicators["probe_count_in_window"] = probe_count
        if not patterns:
            return None
        score = self._compute_score("near_threshold" in patterns, "malformed" in patterns, probe_count)
        final_pattern = patterns[0] if len(patterns) == 1 else "|".join(patterns)
        details = self._build_details(patterns, indicators)
        return EvasionEvent(actor_id=self.actor_id, timestamp=now, pattern=final_pattern,
                            anomaly_score=round(score, 4), details=details, raw_indicators=dict(indicators))

    def reset(self) -> None:
        with self._lock:
            self._probe_window.clear()

    def _evict_window(self, now: float) -> None:
        cutoff = now - self._window_seconds
        while self._probe_window and self._probe_window[0] < cutoff:
            self._probe_window.popleft()

    def _compute_score(self, has_near: bool, has_malformed: bool, probe_count: int) -> float:
        score = 0.0
        if has_near:
            score += _WEIGHT_NEAR_THRESHOLD
        if has_malformed:
            score += _WEIGHT_MALFORMED
        probe_rate = min(probe_count / max(self._probe_hit_threshold * 2, 1), 1.0)
        score += _WEIGHT_PROBE_RATE * probe_rate
        return min(score, 1.0)

    def _build_details(self, patterns: list, indicators: dict) -> str:
        parts = []
        if "near_threshold" in patterns:
            parts.append(f"near-threshold input length {indicators.get('input_length','?')}/{indicators.get('input_length_limit','?')}")
        if "malformed" in patterns:
            flags = indicators.get("malformed_indicators", [])
            parts.append(f"malformed data: {', '.join(flags)}")
        if "probe_burst" in patterns:
            count = indicators.get("probe_count_in_window", "?")
            parts.append(f"probe burst: {count} near-threshold hits in window")
        return "; ".join(parts) if parts else "evasion signal detected"
