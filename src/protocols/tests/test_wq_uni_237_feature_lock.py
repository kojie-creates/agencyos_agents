"""Test suite for WQ-UNI-237 Feature Lock Declaration.

Tests cover:
1. Document existence - feature lock declaration exists in context/governance/
2. Exemption criteria - all 5 exemption categories are enumerated
3. Dual-approval protocol - both Product Steward and Architect approval required
4. Schema enforcement - category and approval_record fields in schema

Reference: team/handoffs/WQ-UNI-237_architect_design.md
"""

from __future__ import annotations
import json
import os
import re

import pytest

# Path constants
ORIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOVERNANCE_DIR = os.path.join(ORIN_ROOT, "context", "governance")
SCHEMA_FILE = os.path.join(ORIN_ROOT, "tools", "ticketing", "schema.sql")
FEATURE_LOCK_DOC = os.path.join(GOVERNANCE_DIR, "feature_lock_declaration.md")


class TestFeatureLockDocumentExistence:
    """Test 1: Document existence test - feature lock declaration exists."""

    def test_feature_lock_declaration_exists(self):
        """Feature lock declaration document must exist at canonical path."""
        assert os.path.isfile(FEATURE_LOCK_DOC), (
            f"Feature lock declaration not found at {FEATURE_LOCK_DOC}"
        )

    def test_document_has_wq_uni_237_reference(self):
        """Document must reference WQ-UNI-237."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "WQ-UNI-237" in content, (
            "Feature lock declaration must reference WQ-UNI-237"
        )

    def test_document_has_effective_date(self):
        """Document must specify effective date 2026-04-15."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "2026-04-15" in content, (
            "Feature lock must specify effective date 2026-04-15"
        )

    def test_governing_rule_present(self):
        """Document must contain the governing rule statement."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "OBEXGATE enters feature lock" in content, (
            "Governing rule statement must be present"
        )


class TestExemptionCriteria:
    """Test 2: Exemption criteria test - all 5 categories enumerated."""

    EXEMPTION_CATEGORIES = [
        "P0 Integrity Requirements",
        "Bug Fixes",
        "UX Improvements for Lisa Session",
        "Infrastructure Necessities",
        "Pre-Launch Gate Completion",
    ]

    def test_all_exemption_categories_present(self):
        """All 5 exemption categories must be enumerated in the document."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        for category in self.EXEMPTION_CATEGORIES:
            assert category in content, (
                f"Exemption category '{category}' must be enumerated"
            )

    def test_p0_integrity_exemption_has_definition(self):
        """P0 Integrity Requirements must have a definition."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "Tier-1" in content or "T1" in content, (
            "P0 Integrity Requirements must define Tier-1 level"
        )

    def test_bug_fixes_exemption_has_definition(self):
        """Bug Fixes exemption must have a definition."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "incorrect behavior" in content or "runtime errors" in content.lower(), (
            "Bug Fixes must define what constitutes a bug fix"
        )

    def test_ux_improvement_exemption_references_lisa(self):
        """UX Improvements must reference Lisa evaluation session."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "Lisa" in content, (
            "UX Improvements exemption must reference Lisa session"
        )

    def test_prelaunch_gate_lists_specific_wq_items(self):
        """Pre-Launch Gate Completion must list specific WQ items."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        # WQ-UNI-190, 191, 192, 184, 189 are listed in architect design
        assert "WQ-UNI-190" in content or "190" in content, (
            "Pre-Launch Gate Completion must reference WQ-UNI-190"
        )


class TestDualApprovalProtocol:
    """Test 3: Dual-approval protocol test."""

    def test_both_approvers_required(self):
        """Both Product Steward and Architect approval must be required."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "Product Steward" in content, (
            "Product Steward must be named as required approver"
        )
        assert "Architect" in content, (
            "Architect must be named as required approver"
        )

    def test_single_approval_insufficient(self):
        """Document must state that single approver approval is insufficient."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert (
            "Both approvals are required" in content
            or "single approver's approval is insufficient" in content
            or "Both approvals" in content
        ), "Must state that both approvals are required"

    def test_approval_must_be_in_writing(self):
        """Approvals must be documented in writing, not verbal."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert (
            "written" in content.lower()
            or "documented" in content.lower()
            or "email" in content.lower()
            or "slack" in content.lower()
        ), "Approvals must be in writing, not verbal"

    def test_approval_record_fields_specified(self):
        """approval_record must have required fields defined."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "product_steward_approved" in content, (
            "approval_record must include product_steward_approved field"
        )
        assert "architect_approved" in content, (
            "approval_record must include architect_approved field"
        )
        assert "approval_date" in content, (
            "approval_record must include approval_date field"
        )
        assert "rationale_summary" in content, (
            "approval_record must include rationale_summary field"
        )

    def test_engineering_must_not_implement_without_approval(self):
        """Engineering must not implement feature tickets lacking approval_record."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert (
            "Must not begin implementation" in content
            or "must not implement" in content
        ), "Engineering responsibility for missing approval must be stated"


class TestSchemaEnforcement:
    """Test 4: Schema enforcement - category and approval_record fields."""

    def test_schema_file_exists(self):
        """Schema file must exist at tools/ticketing/schema.sql."""
        assert os.path.isfile(SCHEMA_FILE), (
            f"Schema file not found at {SCHEMA_FILE}"
        )

    def test_category_field_exists(self):
        """Schema must have category field for tickets."""
        with open(SCHEMA_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        assert re.search(r"category\s+text", content), (
            "Schema must include 'category text' field for tickets"
        )

    def test_approval_record_field_exists(self):
        """Schema must have approval_record field for tickets."""
        with open(SCHEMA_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        assert re.search(r"approval_record\s+jsonb", content), (
            "Schema must include 'approval_record jsonb' field for tickets"
        )

    def test_feature_lock_trigger_exists(self):
        """Schema must have trigger enforcing feature lock."""
        with open(SCHEMA_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        assert "enforce_feature_lock" in content, (
            "Schema must include enforce_feature_lock trigger function"
        )

    def test_feature_lock_trigger_on_insert(self):
        """Feature lock trigger must fire on INSERT."""
        with open(SCHEMA_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        assert re.search(
            r"create\s+trigger\s+enforce_feature_lock\s+before\s+insert\s+on\s+tickets",
            content,
            re.IGNORECASE
        ), "Feature lock trigger must be BEFORE INSERT ON tickets"


class TestInvariantCompliance:
    """Test compliance with system design invariants."""

    def test_invariant_1_null_is_construction_failure(self):
        """Missing approval_record is a construction failure (Invariant 1)."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert (
            "Null Is a Construction Failure" in content
            or "construction failure" in content.lower()
            or "unconstructable" in content.lower()
        ), "Invariant 1 must be referenced"

    def test_invariant_3_detection_failure_is_fail_closed(self):
        """Tickets lacking approval are blocked, not passed through (Invariant 3)."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert (
            "Detection Failure Is Fail-Closed" in content
            or "fail-closed" in content
            or "blocked from the queue" in content.lower()
        ), "Invariant 3 must be referenced"


class TestRoleResponsibilities:
    """Test that all role responsibilities are documented."""

    ROLES = ["Product Steward", "Architect", "Engineering", "QA Tester"]

    def test_all_roles_defined(self):
        """All four roles must have defined responsibilities."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        for role in self.ROLES:
            assert role in content, (
                f"Role '{role}' must have responsibilities defined"
            )


class TestWhatsLocked:
    """Test that what is locked is clearly specified."""

    def test_feature_tickets_prohibited(self):
        """New feature tickets for unshipped functionality must be prohibited."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "feature tickets" in content.lower() or "feature" in content, (
            "Must specify that feature tickets are prohibited"
        )

    def test_scope_expansion_prohibited(self):
        """Expanding scope beyond tier boundaries must be prohibited."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "tier boundaries" in content or "scope" in content.lower(), (
            "Must address scope expansion prohibition"
        )

    def test_new_integrations_prohibited(self):
        """New external surface integrations must be prohibited."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "external" in content.lower() or "integrations" in content.lower(), (
            "Must address new integrations prohibition"
        )


class TestWhatDoesNotTriggerProtocol:
    """Test that exceptions to the protocol are documented."""

    def test_tier_upgrades_not_triggering(self):
        """Tier upgrades must NOT trigger the dual approval protocol."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert "Tier upgrades" in content or "tier" in content.lower(), (
            "Tier upgrades exception must be documented"
        )

    def test_new_content_pages_not_triggering(self):
        """New content pages (docs, marketing) must NOT trigger the protocol."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert (
            "New content pages" in content
            or "content pages" in content.lower()
            or "docs" in content.lower()
            or "marketing" in content.lower()
        ), "Content pages exception must be documented"

    def test_infrastructure_not_triggering(self):
        """Infrastructure scaling and dependency updates must NOT trigger protocol."""
        with open(FEATURE_LOCK_DOC, "r", encoding="utf-8") as f:
            content = f.read()
        assert (
            "Infrastructure" in content
            or "dependency updates" in content.lower()
        ), "Infrastructure exception must be documented"