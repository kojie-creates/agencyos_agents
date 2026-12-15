# WQ-UNI-013
"""
WQ-UNI-013 — US Financial Compliance Mapper.

Implements USFinancialComplianceMapper with a built-in catalogue of control
mappings for CFPB, FINRA, SEC Reg SCI, and SR 11-7.

Admissibility rules enforced:
  1. All catalogue entries are statically defined — no runtime inference.
  2. map_control() raises KeyError for unknown (control_id, framework) pairs.
  3. generate_report() is deterministic for the same framework list.
  4. overall_status is computed strictly from mapping statuses:
       - "compliant"     if all mappings are compliant
       - "non_compliant" if any mapping is non_compliant
       - "partial"       otherwise
  5. generated_at is always ISO8601 UTC.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Tuple

from .schema import (
    ControlStatus,
    FinancialComplianceReport,
    FinancialControlMapping,
    USFinancialFramework,
)


# ---------------------------------------------------------------------------
# Built-in catalogue
# ---------------------------------------------------------------------------

# Key: (control_id, USFinancialFramework)
_CATALOGUE: Dict[Tuple[str, USFinancialFramework], FinancialControlMapping] = {
    # ------------------------------------------------------------------
    # CFPB — Consumer Financial Protection Bureau
    # ------------------------------------------------------------------
    ("fair_lending_disclosure", USFinancialFramework.CFPB): FinancialControlMapping(
        control_id="fair_lending_disclosure",
        framework=USFinancialFramework.CFPB,
        requirement_ref="12 CFR Part 1002 (Regulation B)",
        description=(
            "Equal Credit Opportunity Act — lenders must provide applicants with "
            "notice of action taken, including adverse action notices."
        ),
        status=ControlStatus.compliant,
    ),
    ("model_risk_management", USFinancialFramework.CFPB): FinancialControlMapping(
        control_id="model_risk_management",
        framework=USFinancialFramework.CFPB,
        requirement_ref="CFPB Supervisory Highlights — Model Risk",
        description=(
            "Consumer-facing models (credit scoring, pricing) must be validated "
            "for bias and disparate impact under CFPB model risk guidance."
        ),
        status=ControlStatus.partial,
    ),
    ("adverse_action_notice", USFinancialFramework.CFPB): FinancialControlMapping(
        control_id="adverse_action_notice",
        framework=USFinancialFramework.CFPB,
        requirement_ref="15 U.S.C. § 1681m (FCRA § 615)",
        description=(
            "Adverse action notices must be issued when consumer report information "
            "negatively affects a credit or employment decision."
        ),
        status=ControlStatus.compliant,
    ),
    ("unfair_deceptive_abusive", USFinancialFramework.CFPB): FinancialControlMapping(
        control_id="unfair_deceptive_abusive",
        framework=USFinancialFramework.CFPB,
        requirement_ref="12 U.S.C. § 5531 (UDAAP)",
        description=(
            "Practices must not be unfair, deceptive, or abusive to consumers "
            "as defined under CFPB UDAAP authority."
        ),
        status=ControlStatus.compliant,
    ),

    # ------------------------------------------------------------------
    # FINRA — Financial Industry Regulatory Authority
    # ------------------------------------------------------------------
    ("books_records_retention", USFinancialFramework.FINRA): FinancialControlMapping(
        control_id="books_records_retention",
        framework=USFinancialFramework.FINRA,
        requirement_ref="FINRA Rule 4511",
        description=(
            "Member firms must make and preserve books and records as required "
            "by FINRA rules and applicable securities laws."
        ),
        status=ControlStatus.compliant,
    ),
    ("supervisory_procedures", USFinancialFramework.FINRA): FinancialControlMapping(
        control_id="supervisory_procedures",
        framework=USFinancialFramework.FINRA,
        requirement_ref="FINRA Rule 3110",
        description=(
            "Firms must establish, maintain, and enforce a supervisory system "
            "reasonably designed to achieve compliance with applicable rules."
        ),
        status=ControlStatus.compliant,
    ),
    ("communications_review", USFinancialFramework.FINRA): FinancialControlMapping(
        control_id="communications_review",
        framework=USFinancialFramework.FINRA,
        requirement_ref="FINRA Rule 2210",
        description=(
            "All communications with the public must be fair, balanced, and not "
            "misleading; subject to pre-use or post-use review requirements."
        ),
        status=ControlStatus.partial,
    ),
    ("customer_due_diligence", USFinancialFramework.FINRA): FinancialControlMapping(
        control_id="customer_due_diligence",
        framework=USFinancialFramework.FINRA,
        requirement_ref="FINRA Rule 2090 (Know Your Customer)",
        description=(
            "Members must use due diligence to know and retain essential facts "
            "about each customer and each order or account."
        ),
        status=ControlStatus.compliant,
    ),

    # ------------------------------------------------------------------
    # SEC Reg SCI — Regulation Systems Compliance and Integrity
    # ------------------------------------------------------------------
    ("capacity_testing", USFinancialFramework.SEC_REG_SCI): FinancialControlMapping(
        control_id="capacity_testing",
        framework=USFinancialFramework.SEC_REG_SCI,
        requirement_ref="17 CFR § 242.1001(a)(1) (Reg SCI § 1001(a)(1))",
        description=(
            "SCI entities must establish policies and procedures reasonably "
            "designed to ensure adequate current and future capacity of SCI systems."
        ),
        status=ControlStatus.compliant,
    ),
    ("systems_notification", USFinancialFramework.SEC_REG_SCI): FinancialControlMapping(
        control_id="systems_notification",
        framework=USFinancialFramework.SEC_REG_SCI,
        requirement_ref="17 CFR § 242.1002 (Reg SCI § 1002)",
        description=(
            "SCI entities must immediately notify the SEC of SCI events and "
            "provide updates until the event is resolved."
        ),
        status=ControlStatus.compliant,
    ),
    ("business_continuity", USFinancialFramework.SEC_REG_SCI): FinancialControlMapping(
        control_id="business_continuity",
        framework=USFinancialFramework.SEC_REG_SCI,
        requirement_ref="17 CFR § 242.1001(a)(2)(ii) (Reg SCI § 1001(a)(2)(ii))",
        description=(
            "SCI entities must maintain business continuity and disaster recovery "
            "plans, including backup and recovery capabilities."
        ),
        status=ControlStatus.partial,
    ),
    ("annual_review", USFinancialFramework.SEC_REG_SCI): FinancialControlMapping(
        control_id="annual_review",
        framework=USFinancialFramework.SEC_REG_SCI,
        requirement_ref="17 CFR § 242.1003(b) (Reg SCI § 1003(b))",
        description=(
            "SCI entities must conduct an annual review of their SCI systems "
            "and submit a report to the SEC."
        ),
        status=ControlStatus.compliant,
    ),

    # ------------------------------------------------------------------
    # SR 11-7 — Federal Reserve Model Risk Management
    # ------------------------------------------------------------------
    ("model_validation", USFinancialFramework.SR_11_7): FinancialControlMapping(
        control_id="model_validation",
        framework=USFinancialFramework.SR_11_7,
        requirement_ref="SR 11-7 § III — Model Validation",
        description=(
            "Models must be subject to rigorous validation including evaluation of "
            "conceptual soundness, ongoing monitoring, and outcomes analysis."
        ),
        status=ControlStatus.compliant,
    ),
    ("model_risk_tiering", USFinancialFramework.SR_11_7): FinancialControlMapping(
        control_id="model_risk_tiering",
        framework=USFinancialFramework.SR_11_7,
        requirement_ref="SR 11-7 § II — Model Inventory and Tiering",
        description=(
            "Institutions must maintain a model inventory and assign risk tiers "
            "to prioritize validation efforts based on materiality."
        ),
        status=ControlStatus.compliant,
    ),
    ("challenger_model", USFinancialFramework.SR_11_7): FinancialControlMapping(
        control_id="challenger_model",
        framework=USFinancialFramework.SR_11_7,
        requirement_ref="SR 11-7 § III — Benchmarking and Challenger Models",
        description=(
            "Validation should include use of challenger models or benchmarking "
            "approaches to assess whether the model's structure is appropriate."
        ),
        status=ControlStatus.partial,
    ),
    ("model_governance_policy", USFinancialFramework.SR_11_7): FinancialControlMapping(
        control_id="model_governance_policy",
        framework=USFinancialFramework.SR_11_7,
        requirement_ref="SR 11-7 § IV — Governance, Policies, and Controls",
        description=(
            "Senior management must establish and maintain a robust model risk "
            "management framework with clear ownership and escalation paths."
        ),
        status=ControlStatus.compliant,
    ),
}

# Index by framework for efficient lookup
_BY_FRAMEWORK: Dict[USFinancialFramework, List[FinancialControlMapping]] = {}
for (_cid, _fw), _mapping in _CATALOGUE.items():
    _BY_FRAMEWORK.setdefault(_fw, []).append(_mapping)


# ---------------------------------------------------------------------------
# Mapper
# ---------------------------------------------------------------------------

class USFinancialComplianceMapper:
    """
    Maps internal controls to US financial regulatory requirements.

    Provides:
      - map_control()     — retrieve a single FinancialControlMapping.
      - generate_report() — produce a FinancialComplianceReport for a list
                            of frameworks.

    The mapper is stateless — all catalogue data is module-level.
    """

    def map_control(
        self,
        control_id: str,
        framework: USFinancialFramework,
    ) -> FinancialControlMapping:
        """
        Return the FinancialControlMapping for the given control_id and framework.

        Args:
            control_id: Internal control identifier.
            framework:  The USFinancialFramework to look up.

        Returns:
            The matching FinancialControlMapping.

        Raises:
            KeyError: If no catalogue entry exists for (control_id, framework).
        """
        key = (control_id, framework)
        if key not in _CATALOGUE:
            raise KeyError(
                f"No mapping found for control_id={control_id!r} "
                f"in framework={framework.value!r}"
            )
        return _CATALOGUE[key]

    def list_controls(
        self, framework: USFinancialFramework
    ) -> list[FinancialControlMapping]:
        """
        Return all catalogue entries for the given framework.

        Args:
            framework: The USFinancialFramework to list.

        Returns:
            List of FinancialControlMapping for that framework (may be empty).
        """
        return list(_BY_FRAMEWORK.get(framework, []))

    def generate_report(
        self, frameworks: list[USFinancialFramework]
    ) -> FinancialComplianceReport:
        """
        Generate a FinancialComplianceReport covering all controls for the
        specified frameworks.

        overall_status is derived strictly from the included mappings:
          - "compliant"     if every mapping has status compliant
          - "non_compliant" if any mapping has status non_compliant
          - "partial"       otherwise (mix of compliant and partial)

        Args:
            frameworks: List of USFinancialFramework values to include.

        Returns:
            A frozen FinancialComplianceReport.
        """
        all_mappings: list[FinancialControlMapping] = []
        for fw in frameworks:
            all_mappings.extend(_BY_FRAMEWORK.get(fw, []))

        overall = _derive_overall_status(all_mappings)
        generated_at = datetime.now(timezone.utc).isoformat()

        return FinancialComplianceReport(
            mappings=tuple(all_mappings),
            generated_at=generated_at,
            overall_status=overall,
        )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _derive_overall_status(
    mappings: list[FinancialControlMapping],
) -> str:
    """
    Compute overall_status from a list of mappings.

    Returns "compliant", "non_compliant", or "partial".
    Returns "compliant" for an empty list (vacuously true).
    """
    if not mappings:
        return ControlStatus.compliant.value

    statuses = {m.status for m in mappings}

    if ControlStatus.non_compliant in statuses:
        return ControlStatus.non_compliant.value
    if statuses == {ControlStatus.compliant}:
        return ControlStatus.compliant.value
    return ControlStatus.partial.value
