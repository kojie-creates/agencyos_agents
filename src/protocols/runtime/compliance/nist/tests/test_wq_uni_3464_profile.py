"""
WQ-UNI-3464 — Tests for NIST AI RMF Per-Tenant Profile module.

Architect design: team/handoffs/WQ-UNI-3464_architect_design.md
"""

from __future__ import annotations

import dataclasses
import unittest
from datetime import datetime, timedelta, timezone

from src.protocols.runtime.compliance.nist.ai_rmf_profile import (
    Gap,
    GapReport,
    InMemoryProfileStore,
    MaturityLevel,
    NistAiRmfProfile,
    ProfileType,
    SubcategoryState,
    check_audit_gap,
    compute_gap,
    new_profile_id,
)


def _ts(year: int = 2026, month: int = 1, day: int = 1) -> datetime:
    return datetime(year, month, day, tzinfo=timezone.utc)


def _state(
    subcategory_id: str,
    maturity: MaturityLevel,
    owner: str = "ops",
) -> SubcategoryState:
    return SubcategoryState(
        subcategory_id=subcategory_id,
        maturity=maturity,
        evidence_refs=("doc://evidence/1",),
        owner=owner,
        last_assessed=_ts(),
    )


def _profile(
    tenant_id: str,
    profile_type: ProfileType,
    states: tuple[SubcategoryState, ...],
    created_at: datetime | None = None,
) -> NistAiRmfProfile:
    created = created_at or _ts()
    return NistAiRmfProfile(
        profile_id=new_profile_id(),
        tenant_id=tenant_id,
        profile_type=profile_type,
        states=states,
        author="alice",
        created_at=created,
        updated_at=created,
    )


class MaturityLevelTests(unittest.TestCase):
    # REQ-3464-001
    def test_maturity_level_delta_arithmetic(self) -> None:
        delta = MaturityLevel.OPTIMIZED.value - MaturityLevel.PARTIAL.value
        self.assertEqual(delta, 3)
        self.assertEqual(int(MaturityLevel.NOT_IMPLEMENTED), 0)
        self.assertEqual(int(MaturityLevel.OPTIMIZED), 4)


class SubcategoryStateTests(unittest.TestCase):
    # REQ-3464-002
    def test_subcategory_state_frozen(self) -> None:
        s = _state("G1.1", MaturityLevel.MANAGED)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            s.owner = "mallory"  # type: ignore[misc]


class ProfileRoundtripTests(unittest.TestCase):
    # REQ-3464-003
    def test_profile_to_dict_roundtrip(self) -> None:
        p = _profile(
            "tenant-a",
            ProfileType.CURRENT,
            (
                _state("G1.1", MaturityLevel.MANAGED),
                _state("M2.3", MaturityLevel.PARTIAL),
            ),
        )
        d = p.to_dict()
        p2 = NistAiRmfProfile.from_dict(d)
        self.assertEqual(p, p2)
        self.assertEqual(p.get_state("G1.1"), p2.get_state("G1.1"))
        self.assertIsNone(p.get_state("nonexistent"))


class ComputeGapTests(unittest.TestCase):
    # REQ-3464-005
    def test_compute_gap_basic(self) -> None:
        current = _profile(
            "t1",
            ProfileType.CURRENT,
            (
                _state("G1.1", MaturityLevel.PARTIAL),
                _state("M2.3", MaturityLevel.MANAGED),
                _state("M3.1", MaturityLevel.OPTIMIZED),  # equal to target → no gap
            ),
        )
        target = _profile(
            "t1",
            ProfileType.TARGET,
            (
                _state("M2.3", MaturityLevel.MEASURED),
                _state("G1.1", MaturityLevel.OPTIMIZED),
                _state("M3.1", MaturityLevel.OPTIMIZED),
            ),
        )
        report = compute_gap(current, target)
        self.assertIsInstance(report, GapReport)
        self.assertEqual(report.tenant_id, "t1")
        self.assertEqual([g.subcategory_id for g in report.gaps], ["G1.1", "M2.3"])
        g11 = report.gaps[0]
        m23 = report.gaps[1]
        self.assertEqual(g11.delta, 3)
        self.assertEqual(m23.delta, 1)
        self.assertEqual(g11.current_maturity, MaturityLevel.PARTIAL)
        self.assertEqual(g11.target_maturity, MaturityLevel.OPTIMIZED)

    # REQ-3464-005 edge
    def test_compute_gap_missing_in_current_treated_as_not_implemented(self) -> None:
        current = _profile("t1", ProfileType.CURRENT, ())
        target = _profile(
            "t1",
            ProfileType.TARGET,
            (_state("G1.1", MaturityLevel.MANAGED),),
        )
        report = compute_gap(current, target)
        self.assertEqual(len(report.gaps), 1)
        gap = report.gaps[0]
        self.assertEqual(gap.current_maturity, MaturityLevel.NOT_IMPLEMENTED)
        self.assertEqual(gap.target_maturity, MaturityLevel.MANAGED)
        self.assertEqual(gap.delta, 2)

    # REQ-3464-005 validation
    def test_compute_gap_rejects_mismatched_tenant(self) -> None:
        current = _profile("t1", ProfileType.CURRENT, ())
        target = _profile("t2", ProfileType.TARGET, ())
        with self.assertRaises(ValueError):
            compute_gap(current, target)
        # also reject swapped profile_type
        swapped_current = _profile("t1", ProfileType.TARGET, ())
        swapped_target = _profile("t1", ProfileType.TARGET, ())
        with self.assertRaises(ValueError):
            compute_gap(swapped_current, swapped_target)
        good_current = _profile("t1", ProfileType.CURRENT, ())
        bad_target = _profile("t1", ProfileType.CURRENT, ())
        with self.assertRaises(ValueError):
            compute_gap(good_current, bad_target)


class InMemoryStoreTests(unittest.TestCase):
    # REQ-3464-006
    def test_in_memory_store_save_get_list(self) -> None:
        store = InMemoryProfileStore()
        p_a_current = _profile("tenant-a", ProfileType.CURRENT, ())
        p_a_target = _profile("tenant-a", ProfileType.TARGET, ())
        p_b_current = _profile("tenant-b", ProfileType.CURRENT, ())

        store.save_profile(p_a_current)
        store.save_profile(p_a_target)
        store.save_profile(p_b_current)

        self.assertEqual(
            store.get_profile("tenant-a", ProfileType.CURRENT), p_a_current
        )
        self.assertEqual(
            store.get_profile("tenant-a", ProfileType.TARGET), p_a_target
        )
        self.assertIsNone(store.get_profile("tenant-b", ProfileType.TARGET))

        a_list = store.list_profiles("tenant-a")
        self.assertEqual(len(a_list), 2)
        self.assertEqual({p.profile_type for p in a_list}, {ProfileType.CURRENT, ProfileType.TARGET})
        b_list = store.list_profiles("tenant-b")
        self.assertEqual(len(b_list), 1)
        self.assertEqual(store.list_profiles("tenant-c"), [])

        # UPSERT semantics: re-save replaces
        replacement = _profile("tenant-a", ProfileType.CURRENT, (_state("G1.1", MaturityLevel.OPTIMIZED),))
        store.save_profile(replacement)
        self.assertEqual(
            store.get_profile("tenant-a", ProfileType.CURRENT), replacement
        )


class AuditGapTests(unittest.TestCase):
    # REQ-3464-007
    def test_check_audit_gap_emits_violation_after_30_days(self) -> None:
        store = InMemoryProfileStore()
        created = _ts(2026, 1, 1)
        target = _profile("tenant-x", ProfileType.TARGET, (), created_at=created)
        store.save_profile(target)

        # Before 30 days → no violation
        none_yet = check_audit_gap(store, "tenant-x", created + timedelta(days=29))
        self.assertIsNone(none_yet)

        # After 30 days, only TARGET present → violation returned
        record = check_audit_gap(store, "tenant-x", created + timedelta(days=31))
        self.assertIsNotNone(record)
        self.assertEqual(record.control_id, "UCL-045")
        self.assertEqual(record.rule_id, "nist-rmf-profile-audit-gap")
        self.assertEqual(record.actor_id, "tenant-x")
        self.assertEqual(record.violation_type, "nist_rmf_profile_audit_gap")
        self.assertFalse(record.blocked)
        self.assertEqual(record.consequence_owner, "Engineering")
        self.assertEqual(record.accountable_role, "Architect")

        # Once CURRENT exists, no violation
        current = _profile(
            "tenant-x",
            ProfileType.CURRENT,
            (_state("G1.1", MaturityLevel.PARTIAL),),
            created_at=created + timedelta(days=10),
        )
        store.save_profile(current)
        self.assertIsNone(
            check_audit_gap(store, "tenant-x", created + timedelta(days=60))
        )

        # Tenant with no profiles at all → no violation
        self.assertIsNone(
            check_audit_gap(store, "unknown-tenant", created + timedelta(days=365))
        )


if __name__ == "__main__":
    unittest.main()
