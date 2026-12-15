"""Impact assessment — find evaluators referencing an article."""
from __future__ import annotations
from dataclasses import dataclass, field
import re


@dataclass
class ArticleImpact:
    article_ref: str
    evaluator_name: str
    evaluator_path: str
    change_type: str = "content"


class ImpactAssessor:
    """Scan registered evaluators for article references.

    Uses a curated registry of known evaluator-to-article mappings.
    This avoids expensive runtime introspection.
    """

    _EVALUATOR_REGISTRY: dict[str, list[str]] = {
        "runtime.compliance.gdpr.art35.triggers.DPIARequiredEvaluator": [
            "Art 35(1)", "Art 35(3)", "Art 35(7)",
        ],
        "runtime.compliance.gdpr.art17.grounds.RefusalGroundEvaluator": [
            "Art 17(1)", "Art 17(3)",
        ],
        "runtime.compliance.gdpr.art22.exceptions.BaseExceptionEvaluator": [
            "Art 22(1)", "Art 22(2)", "Art 22(4)",
        ],
        "runtime.compliance.gdpr.art25.DataProtectionByDesignEvaluator": [
            "Art 25(1)", "Art 25(2)",
        ],
        "runtime.compliance.eu_ai_act.art10_data_governance.ART10DataGovernanceEngine": [
            "Art 10(1)", "Art 10(2)", "Art 10(3)",
        ],
        "runtime.compliance.eu_ai_act.art11_technical_documentation.ART11TechnicalDocEngine": [
            "Art 11(1)", "Art 11(2)",
        ],
    }

    def assess(self, framework_id: str, article_ref: str) -> list[ArticleImpact]:
        """Return impacts if changing article_ref content."""
        impacts: list[ArticleImpact] = []
        core = re.sub(r"\([^)]*\)", "", article_ref).strip()
        for path, refs in self._EVALUATOR_REGISTRY.items():
            if not self._matches_framework(framework_id, path):
                continue
            for ref in refs:
                if core in ref:
                    impacts.append(
                        ArticleImpact(
                            article_ref=ref,
                            evaluator_name=path.split(".")[-1],
                            evaluator_path=path,
                            change_type="content",
                        )
                    )
        return impacts

    def summarize(self, impacts: list[ArticleImpact]) -> str:
        """Human-readable summary."""
        if not impacts:
            return "No evaluators reference this article. Change is safe."
        lines = ["Impact assessment:", f"  {len(impacts)} evaluator(s) reference this article:"]
        for i in impacts:
            lines.append(f"  - {i.evaluator_name} ({i.evaluator_path.split('.')[-2]}) handles {i.article_ref}")
        lines.append("  Review affected evaluator logic after article update.")
        return "\n".join(lines)

    @staticmethod
    def _matches_framework(framework_id: str, evaluator_path: str) -> bool:
        """Check if framework id appears in evaluator path components."""
        parts = framework_id.lower().replace("-", "_").split("_")
        path_lower = evaluator_path.lower()
        return any(p in path_lower for p in parts if len(p) > 2)
