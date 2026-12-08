"""
WQ-UNI-3365 — Model and Provider Drift Sentinel.

Architect design: team/handoffs/WQ-UNI-3365_architect_design.md

Detects drift across five vectors that can invalidate trust receipts or
coverage claims:
  * model_upgrade       — provider silently swapped model id / weights
  * provider_behavior   — same model id, changed response shape / behavior
  * tool_routing        — router maps logical tool to different concrete tool
  * connector           — connector version / endpoint / schema changed
  * api_contract        — upstream JSON schema added/removed/renamed/retyped

Doctrine: observable, passive, non-destructive.
  * Observable  — every detected drift is logged + queryable
  * Passive     — detectors emit signals only; they never block calls
  * Non-destructive — receipts are annotated additively; original bytes
                     and signatures are never mutated or re-signed.

This is a design-only / in-memory reference implementation. Production
scheduling, alerting, and UI surfacing are explicitly out of scope.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Optional, Protocol


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DRIFT_VECTORS: tuple[str, ...] = (
    "model_upgrade",
    "provider_behavior",
    "tool_routing",
    "connector",
    "api_contract",
)

SEVERITIES: tuple[str, ...] = ("info", "warning", "critical")


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class DriftSentinelError(Exception):
    """Base class for drift sentinel errors."""


class UnknownVector(DriftSentinelError):
    """Vector name is not one of the canonical five."""


class InvalidSignal(DriftSentinelError):
    """DriftSignal violates schema constraints."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


# ---------------------------------------------------------------------------
# DriftSignal
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DriftSignal:
    signal_id: str
    vector: str
    provider: Optional[str]
    model: Optional[str]
    component: Optional[str]
    detected_at: str
    baseline_fingerprint: str
    observed_fingerprint: str
    diff_summary: str
    severity: str
    affected_window_start: str
    affected_window_end: str
    detector_id: str

    def __post_init__(self) -> None:
        if self.vector not in DRIFT_VECTORS:
            raise InvalidSignal(
                f"vector {self.vector!r} not in canonical vectors {DRIFT_VECTORS}"
            )
        if self.severity not in SEVERITIES:
            raise InvalidSignal(
                f"severity {self.severity!r} not in {SEVERITIES}"
            )
        for required in (
            "signal_id", "detected_at", "baseline_fingerprint",
            "observed_fingerprint", "diff_summary",
            "affected_window_start", "affected_window_end", "detector_id",
        ):
            if not getattr(self, required):
                raise InvalidSignal(f"{required} must be non-empty")


@dataclass(frozen=True)
class DriftSummary:
    by_vector: dict[str, int]
    by_severity: dict[str, int]
    total: int
    latest_detected_at: Optional[str]


# ---------------------------------------------------------------------------
# DriftSentinelStore
# ---------------------------------------------------------------------------

class DriftSentinelStore:
    """Append-only store for drift signals + versioned baseline fingerprints.

    Append-only on the signal log. Baselines are versioned: setting a new
    baseline appends a new row; historical baselines remain queryable so
    past drift evaluations are reproducible.
    """

    def __init__(self) -> None:
        self._signals: list[DriftSignal] = []
        self._baselines: dict[tuple[str, str], list[tuple[str, str]]] = {}
        self._lock = threading.RLock()

    def record(self, signal: DriftSignal) -> None:
        with self._lock:
            self._signals.append(signal)

    def query(
        self,
        vector: Optional[str] = None,
        provider: Optional[str] = None,
        component: Optional[str] = None,
        time_from: Optional[str] = None,
        time_to: Optional[str] = None,
        severity: Optional[str] = None,
    ) -> list[DriftSignal]:
        if vector is not None and vector not in DRIFT_VECTORS:
            raise UnknownVector(vector)
        if severity is not None and severity not in SEVERITIES:
            raise InvalidSignal(f"unknown severity {severity!r}")
        with self._lock:
            results: list[DriftSignal] = []
            for sig in self._signals:
                if vector is not None and sig.vector != vector:
                    continue
                if provider is not None and sig.provider != provider:
                    continue
                if component is not None and sig.component != component:
                    continue
                if severity is not None and sig.severity != severity:
                    continue
                if time_from is not None and sig.detected_at < time_from:
                    continue
                if time_to is not None and sig.detected_at > time_to:
                    continue
                results.append(sig)
            return results

    def latest_baseline(self, vector: str, component: str) -> Optional[str]:
        if vector not in DRIFT_VECTORS:
            raise UnknownVector(vector)
        with self._lock:
            history = self._baselines.get((vector, component))
            if not history:
                return None
            return history[-1][1]

    def baseline_history(
        self, vector: str, component: str
    ) -> list[tuple[str, str]]:
        if vector not in DRIFT_VECTORS:
            raise UnknownVector(vector)
        with self._lock:
            return list(self._baselines.get((vector, component), ()))

    def set_baseline(self, vector: str, component: str, fingerprint: str) -> None:
        if vector not in DRIFT_VECTORS:
            raise UnknownVector(vector)
        if not component or not fingerprint:
            raise InvalidSignal("component and fingerprint must be non-empty")
        with self._lock:
            self._baselines.setdefault((vector, component), []).append(
                (_now_iso(), fingerprint)
            )

    def summary(self) -> DriftSummary:
        with self._lock:
            by_vector: dict[str, int] = {v: 0 for v in DRIFT_VECTORS}
            by_severity: dict[str, int] = {s: 0 for s in SEVERITIES}
            latest: Optional[str] = None
            for sig in self._signals:
                by_vector[sig.vector] += 1
                by_severity[sig.severity] += 1
                if latest is None or sig.detected_at > latest:
                    latest = sig.detected_at
            return DriftSummary(
                by_vector=by_vector,
                by_severity=by_severity,
                total=len(self._signals),
                latest_detected_at=latest,
            )

    def reset(self, vector: Optional[str] = None) -> None:
        """Testing-only reset. Optionally scoped to a single vector."""
        with self._lock:
            if vector is None:
                self._signals = []
                self._baselines = {}
            else:
                if vector not in DRIFT_VECTORS:
                    raise UnknownVector(vector)
                self._signals = [s for s in self._signals if s.vector != vector]
                self._baselines = {
                    k: v for k, v in self._baselines.items() if k[0] != vector
                }


# ---------------------------------------------------------------------------
# Detector protocol
# ---------------------------------------------------------------------------

class DriftDetector(Protocol):
    """One implementation per vector."""

    vector: str
    detector_id: str

    def detect(self, *args: Any, **kwargs: Any) -> Optional[DriftSignal]: ...


# ---------------------------------------------------------------------------
# Vector 1: model_upgrade
# ---------------------------------------------------------------------------

class ModelUpgradeDetector:
    """Detects silent model swaps behind a pinned alias.

    Caller provides:
      provider, alias, current_model_id, optional weights_hash
      pinned_model_id (the expected baseline)
    """

    vector = "model_upgrade"
    detector_id = "model_upgrade.v1"

    def __init__(self, store: DriftSentinelStore) -> None:
        self._store = store

    @staticmethod
    def fingerprint(model_id: str, weights_hash: Optional[str] = None) -> str:
        return _hash({"model_id": model_id, "weights_hash": weights_hash})

    def detect(
        self,
        *,
        provider: str,
        alias: str,
        current_model_id: str,
        pinned_model_id: str,
        current_weights_hash: Optional[str] = None,
        pinned_weights_hash: Optional[str] = None,
        affected_window_start: str,
    ) -> Optional[DriftSignal]:
        baseline = self.fingerprint(pinned_model_id, pinned_weights_hash)
        observed = self.fingerprint(current_model_id, current_weights_hash)
        if baseline == observed:
            return None
        signal = DriftSignal(
            signal_id=_hash(("model_upgrade", provider, alias, observed, _now_iso())),
            vector=self.vector,
            provider=provider,
            model=alias,
            component=current_model_id,
            detected_at=_now_iso(),
            baseline_fingerprint=baseline,
            observed_fingerprint=observed,
            diff_summary=(
                f"alias {alias!r} resolved to {current_model_id!r}; "
                f"expected {pinned_model_id!r}"
            ),
            severity="critical",
            affected_window_start=affected_window_start,
            affected_window_end=_now_iso(),
            detector_id=self.detector_id,
        )
        self._store.record(signal)
        return signal


# ---------------------------------------------------------------------------
# Vector 2: provider_behavior
# ---------------------------------------------------------------------------

class ProviderBehaviorDetector:
    """Detects response-shape, latency, or refusal-rate drift via canaries.

    Caller invokes detect() with normalized response shape + optional behavior
    metadata. Detector hashes the shape and compares to baseline.
    """

    vector = "provider_behavior"
    detector_id = "provider_behavior.v1"

    def __init__(self, store: DriftSentinelStore) -> None:
        self._store = store

    @staticmethod
    def fingerprint(
        response_shape: dict[str, Any],
        refusal_rate: Optional[float] = None,
        mean_latency_ms: Optional[float] = None,
    ) -> str:
        return _hash({
            "shape": response_shape,
            "refusal_rate": refusal_rate,
            "mean_latency_ms": mean_latency_ms,
        })

    def detect(
        self,
        *,
        provider: str,
        model: str,
        response_shape: dict[str, Any],
        baseline_fingerprint: str,
        refusal_rate: Optional[float] = None,
        mean_latency_ms: Optional[float] = None,
        affected_window_start: str,
    ) -> Optional[DriftSignal]:
        observed = self.fingerprint(response_shape, refusal_rate, mean_latency_ms)
        if observed == baseline_fingerprint:
            return None
        signal = DriftSignal(
            signal_id=_hash(("provider_behavior", provider, model, observed, _now_iso())),
            vector=self.vector,
            provider=provider,
            model=model,
            component=f"{provider}/{model}",
            detected_at=_now_iso(),
            baseline_fingerprint=baseline_fingerprint,
            observed_fingerprint=observed,
            diff_summary=(
                f"canary response shape diverged for {provider}/{model}; "
                f"refusal_rate={refusal_rate}, mean_latency_ms={mean_latency_ms}"
            ),
            severity="warning",
            affected_window_start=affected_window_start,
            affected_window_end=_now_iso(),
            detector_id=self.detector_id,
        )
        self._store.record(signal)
        return signal


# ---------------------------------------------------------------------------
# Vector 3: tool_routing
# ---------------------------------------------------------------------------

class ToolRoutingDetector:
    """Detects route fingerprint changes per logical tool id."""

    vector = "tool_routing"
    detector_id = "tool_routing.v1"

    def __init__(self, store: DriftSentinelStore) -> None:
        self._store = store

    @staticmethod
    def fingerprint(
        logical_tool_id: str,
        concrete_tool_id: str,
        tool_version: str,
        router_rule_id: str,
    ) -> str:
        return _hash({
            "logical_tool_id": logical_tool_id,
            "concrete_tool_id": concrete_tool_id,
            "tool_version": tool_version,
            "router_rule_id": router_rule_id,
        })

    def detect(
        self,
        *,
        logical_tool_id: str,
        concrete_tool_id: str,
        tool_version: str,
        router_rule_id: str,
        baseline_fingerprint: str,
        affected_window_start: str,
    ) -> Optional[DriftSignal]:
        observed = self.fingerprint(
            logical_tool_id, concrete_tool_id, tool_version, router_rule_id,
        )
        if observed == baseline_fingerprint:
            return None
        signal = DriftSignal(
            signal_id=_hash(("tool_routing", logical_tool_id, observed, _now_iso())),
            vector=self.vector,
            provider=None,
            model=None,
            component=logical_tool_id,
            detected_at=_now_iso(),
            baseline_fingerprint=baseline_fingerprint,
            observed_fingerprint=observed,
            diff_summary=(
                f"route for {logical_tool_id!r} now resolves to "
                f"{concrete_tool_id}@{tool_version} via rule {router_rule_id}"
            ),
            severity="warning",
            affected_window_start=affected_window_start,
            affected_window_end=_now_iso(),
            detector_id=self.detector_id,
        )
        self._store.record(signal)
        return signal


# ---------------------------------------------------------------------------
# Vector 4: connector
# ---------------------------------------------------------------------------

class ConnectorDetector:
    """Detects connector capability changes via the capability tuple hash."""

    vector = "connector"
    detector_id = "connector.v1"

    def __init__(self, store: DriftSentinelStore) -> None:
        self._store = store

    @staticmethod
    def fingerprint(
        version: str,
        endpoint: str,
        auth_scheme: str,
        returned_schema_hash: str,
    ) -> str:
        return _hash({
            "version": version,
            "endpoint": endpoint,
            "auth_scheme": auth_scheme,
            "returned_schema_hash": returned_schema_hash,
        })

    def detect(
        self,
        *,
        connector_id: str,
        version: str,
        endpoint: str,
        auth_scheme: str,
        returned_schema_hash: str,
        baseline_fingerprint: str,
        affected_window_start: str,
    ) -> Optional[DriftSignal]:
        observed = self.fingerprint(
            version, endpoint, auth_scheme, returned_schema_hash,
        )
        if observed == baseline_fingerprint:
            return None
        signal = DriftSignal(
            signal_id=_hash(("connector", connector_id, observed, _now_iso())),
            vector=self.vector,
            provider=None,
            model=None,
            component=connector_id,
            detected_at=_now_iso(),
            baseline_fingerprint=baseline_fingerprint,
            observed_fingerprint=observed,
            diff_summary=(
                f"connector {connector_id!r} capabilities changed: "
                f"version={version}, endpoint={endpoint}, auth_scheme={auth_scheme}"
            ),
            severity="critical",
            affected_window_start=affected_window_start,
            affected_window_end=_now_iso(),
            detector_id=self.detector_id,
        )
        self._store.record(signal)
        return signal


# ---------------------------------------------------------------------------
# Vector 5: api_contract
# ---------------------------------------------------------------------------

def diff_schemas(
    baseline: dict[str, Any], observed: dict[str, Any]
) -> dict[str, list[str]]:
    """Structural JSON Schema diff producing field-level change buckets.

    Returns a dict with keys:
      added       — fields present in observed but not in baseline
      removed     — fields present in baseline but not in observed
      type_changed — fields whose declared "type" differs
      renamed     — heuristic: a removed+added pair sharing identical "type"
                    and not present in the other bucket post-fold (best-effort)
    """
    baseline_props = (baseline or {}).get("properties", {})
    observed_props = (observed or {}).get("properties", {})

    baseline_keys = set(baseline_props.keys())
    observed_keys = set(observed_props.keys())

    added = sorted(observed_keys - baseline_keys)
    removed = sorted(baseline_keys - observed_keys)
    type_changed: list[str] = []
    for key in sorted(baseline_keys & observed_keys):
        if baseline_props[key].get("type") != observed_props[key].get("type"):
            type_changed.append(key)

    renamed: list[str] = []
    used_added: set[str] = set()
    used_removed: set[str] = set()
    for r in list(removed):
        r_type = baseline_props[r].get("type")
        for a in added:
            if a in used_added:
                continue
            if observed_props[a].get("type") == r_type:
                renamed.append(f"{r}->{a}")
                used_added.add(a)
                used_removed.add(r)
                break
    added = [a for a in added if a not in used_added]
    removed = [r for r in removed if r not in used_removed]

    return {
        "added": added,
        "removed": removed,
        "type_changed": type_changed,
        "renamed": renamed,
    }


class ApiContractDetector:
    """Detects API contract drift by structural diff of JSON Schemas."""

    vector = "api_contract"
    detector_id = "api_contract.v1"

    def __init__(self, store: DriftSentinelStore) -> None:
        self._store = store

    @staticmethod
    def fingerprint(schema: dict[str, Any]) -> str:
        return _hash(schema)

    def detect(
        self,
        *,
        endpoint: str,
        baseline_schema: dict[str, Any],
        observed_schema: dict[str, Any],
        affected_window_start: str,
    ) -> Optional[DriftSignal]:
        baseline_fp = self.fingerprint(baseline_schema)
        observed_fp = self.fingerprint(observed_schema)
        if baseline_fp == observed_fp:
            return None
        diff = diff_schemas(baseline_schema, observed_schema)
        summary_parts: list[str] = []
        for key in ("added", "removed", "type_changed", "renamed"):
            if diff[key]:
                summary_parts.append(f"{key}={diff[key]}")
        diff_summary = "; ".join(summary_parts) or "schema fingerprint changed"
        signal = DriftSignal(
            signal_id=_hash(("api_contract", endpoint, observed_fp, _now_iso())),
            vector=self.vector,
            provider=None,
            model=None,
            component=endpoint,
            detected_at=_now_iso(),
            baseline_fingerprint=baseline_fp,
            observed_fingerprint=observed_fp,
            diff_summary=diff_summary,
            severity="critical",
            affected_window_start=affected_window_start,
            affected_window_end=_now_iso(),
            detector_id=self.detector_id,
        )
        self._store.record(signal)
        return signal


# ---------------------------------------------------------------------------
# Receipt-invalidation annotator
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DriftAnnotation:
    drift_signal_id: str
    vector: str
    severity: str
    annotated_at: str
    status: str                 # "drift_invalidated" | "drift_suspect"


@dataclass(frozen=True)
class ReceiptRef:
    """Lightweight duck-typed reference to a TrustReceipt.

    The annotator only needs identity, provenance, and timestamp fields. It
    never reads or mutates the original receipt bytes.
    """

    receipt_id: str
    provider: Optional[str]
    model: Optional[str]
    component: Optional[str]
    created_at: str
    original_hash: str


class DriftAnnotator:
    """Sidecar annotator. Never mutates receipts; never recomputes hashes.

    Annotations are stored in an external dict keyed by receipt_id. Callers
    consume annotations via ``annotations_for(receipt_id)``. This matches the
    architect-design rule: ``drift_annotations`` is an additive field with
    its own provenance and does not affect the receipt's signed signature.
    """

    def __init__(self, store: DriftSentinelStore) -> None:
        self._store = store
        self._annotations: dict[str, list[DriftAnnotation]] = {}
        self._lock = threading.RLock()

    def annotate(
        self,
        signal: DriftSignal,
        receipts: Iterable[ReceiptRef],
        *,
        status_fn: Optional[Callable[[DriftSignal, ReceiptRef], str]] = None,
    ) -> list[ReceiptRef]:
        """Annotate receipts whose (provider, model, component) intersects the
        signal AND whose created_at falls in the affected window.

        Returns the list of affected receipts (post-filter)."""
        affected: list[ReceiptRef] = []
        for receipt in receipts:
            if not self._receipt_in_window(signal, receipt):
                continue
            if not self._receipt_matches_component(signal, receipt):
                continue
            status = (
                status_fn(signal, receipt) if status_fn is not None
                else self._default_status(signal)
            )
            self._record_annotation(receipt, signal, status)
            affected.append(receipt)
        return affected

    def annotations_for(self, receipt_id: str) -> list[DriftAnnotation]:
        with self._lock:
            return list(self._annotations.get(receipt_id, ()))

    # -- internal ---------------------------------------------------------

    @staticmethod
    def _default_status(signal: DriftSignal) -> str:
        if signal.severity == "critical":
            return "drift_invalidated"
        return "drift_suspect"

    @staticmethod
    def _receipt_in_window(signal: DriftSignal, receipt: ReceiptRef) -> bool:
        return (
            signal.affected_window_start <= receipt.created_at
            <= signal.affected_window_end
        )

    @staticmethod
    def _receipt_matches_component(signal: DriftSignal, receipt: ReceiptRef) -> bool:
        # Component-level match takes precedence
        if signal.component is not None and signal.component == receipt.component:
            return True
        if signal.provider is not None and receipt.provider == signal.provider:
            if signal.model is None or receipt.model == signal.model:
                return True
        return False

    def _record_annotation(
        self, receipt: ReceiptRef, signal: DriftSignal, status: str,
    ) -> None:
        if status not in {"drift_invalidated", "drift_suspect"}:
            raise InvalidSignal(f"invalid annotation status {status!r}")
        ann = DriftAnnotation(
            drift_signal_id=signal.signal_id,
            vector=signal.vector,
            severity=signal.severity,
            annotated_at=_now_iso(),
            status=status,
        )
        with self._lock:
            self._annotations.setdefault(receipt.receipt_id, []).append(ann)
