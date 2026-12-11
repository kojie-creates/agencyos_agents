"""Test impact assessment — find evaluations referencing an article."""
import pytest
from src.protocols.runtime.compliance.dynamic_frameworks.impact import (
    ImpactAssessor,
    ArticleImpact,
)


class TestImpactAssessor:
    def test_impact_assessor_no_refs(self):
        """Article with no known evaluation references returns empty list."""
        assessor = ImpactAssessor()
        impacts = assessor.assess("EU_GDPR", "Art 99(1)")
        assert impacts == []

    def test_impact_assessor_finds_matching_evaluator(self):
        assessor = ImpactAssessor()
        impacts = assessor.assess("EU_GDPR", "Art 35(1)")
        assert len(impacts) > 0
        assert any(i.evaluator_name == "DPIARequiredEvaluator" for i in impacts)

    def test_impact_summary_formatted(self):
        assessor = ImpactAssessor()
        impacts = assessor.assess("EU_GDPR", "Art 32(1)(a)")
        summary = assessor.summarize(impacts)
        assert "evaluator" in summary.lower() or len(impacts) > 0

    def test_impact_framework_mismatch(self):
        """Evaluators from different frameworks don't match."""
        assessor = ImpactAssessor()
        impacts = assessor.assess("PCI_DSS", "Art 35(1)")  # GDPR article, PCI framework
        assert impacts == []

    def test_article_impact_dataclass(self):
        impact = ArticleImpact(
            article_ref="Art 35(1)",
            evaluator_name="DPIARequiredEvaluator",
            evaluator_path="runtime.compliance.gdpr.art35.triggers",
            change_type="content",
        )
        assert impact.article_ref == "Art 35(1)"
        assert impact.evaluator_name == "DPIARequiredEvaluator"
