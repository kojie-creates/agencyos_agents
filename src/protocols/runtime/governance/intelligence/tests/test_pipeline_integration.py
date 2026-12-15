"""Cluster 5a pipeline integration test (recommended, not gated)."""
from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.governance.intelligence.envelope import (
    GovernedAction, GovernedActionAssessment,
)
from src.protocols.runtime.governance.intelligence.situation_awareness import (
    classify_situation, AISystem, Scope, RegulatoryDomain,
)
from src.protocols.runtime.governance.intelligence.consequence_classifier import (
    classify_consequence, Severity, Reversibility,
)
from src.protocols.runtime.governance.intelligence.uncertainty_engine import (
    assess_uncertainty, PolicyVersion, EvidenceSource,
)
from src.protocols.runtime.governance.intelligence.policy_conflict_reasoner import (
    classify_conflict, Layer, LayerPosition,
)
from src.protocols.runtime.governance.intelligence.anomaly_detector import (
    detect_anomalies, AnomalyThresholds,
)
from src.protocols.runtime.governance.intelligence.store import AssessmentStore


def test_full_pipeline_end_to_end(tmp_path):
    action = GovernedAction(
        action_id="act1", actor_id="user_42", request_ref="ref:abc",
        submitted_at="2026-05-17T12:00:00Z", layer="Local",
        raw_intent_hint="export records", target_hint="sys1",
        data_refs=("d1",),
    )

    systems = [AISystem(system_id="sys1", system_class="llm_chatbot",
                        regulatory_domains=("gdpr",))]
    scopes = [Scope(scope_id="s1", target_system_id="sys1",
                    regulatory_domains=("eu_ai_act",))]

    sit = classify_situation(action, ai_systems=systems, scopes=scopes)
    assert sit.target_system_class == "llm_chatbot"
    assert RegulatoryDomain.GDPR in sit.regulatory_domains
    assert RegulatoryDomain.EU_AI_ACT in sit.regulatory_domains

    cons = classify_consequence(action, sit)
    assert cons.reversibility is Reversibility.IRREVERSIBLE
    assert cons.summary is Severity.SEVERE

    unc = assess_uncertainty(
        action, sit,
        policy_versions=[PolicyVersion("p1", "v1", "2026-04-01T00:00:00Z")],
        authority_chain=(),
        evidence_sources=[EvidenceSource("e1", "lawful_basis", "model_inference")],
    )
    facets = {f.facet for f in unc.findings}
    assert "missing_evidence" in facets
    assert "stale_policy" in facets
    assert "weak_authority_chain" in facets
    assert "unclear_jurisdiction" in facets
    assert "model_derived_only_proof" in facets

    conflict = classify_conflict(action, {
        Layer.LOCAL: LayerPosition(
            layer=Layer.LOCAL, decision="allow", policy_ref="p_local",
            evidence_ref_set=frozenset({"e1"}), authority_ref="A",
            jurisdiction="EU", consent_ref="c", decided_at=action.submitted_at,
        ),
        Layer.ENTERPRISE: LayerPosition(
            layer=Layer.ENTERPRISE, decision="deny", policy_ref="p_ent",
            evidence_ref_set=frozenset({"e2"}), authority_ref="B",
            jurisdiction="UK", consent_ref=None,
            decided_at="2026-05-15T00:00:00Z",
        ),
    })
    assert conflict.is_blocking is True

    anomaly = detect_anomalies(action, [], thresholds=AnomalyThresholds())
    assert anomaly.is_quiet is True

    assessment = GovernedActionAssessment(
        action_id=action.action_id,
        assessed_at="2026-05-17T12:00:05Z",
        situation=sit.to_dict(),
        consequence=cons.to_dict(),
        uncertainty=unc.to_dict(),
        conflict=conflict.to_dict(),
        anomaly=anomaly.to_dict(),
        summary_severity="severe",
    )

    store = AssessmentStore(tmp_path / "out.jsonl")
    store.append(assessment)
    rec = store.get_latest(action.action_id)
    assert rec == assessment
