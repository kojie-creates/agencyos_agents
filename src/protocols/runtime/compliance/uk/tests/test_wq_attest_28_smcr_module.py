# coding: utf-8
"""
WQ-ATTEST-28 — Behavioral tests for UK SMCR module.

smcr_module had no dedicated suite (25% incidental). Exercises the full SMF
designation lifecycle (register/amend/cease), queries, prescribed-responsibility
mappings, and the Witness event-emission bodies (via patched _get_event_log).
"""

from __future__ import annotations

import unittest
from unittest.mock import patch, MagicMock

from src.protocols.runtime.compliance.uk import smcr_module as smcr
from src.protocols.runtime.compliance.uk.smcr_module import (
    register_smf_designation,
    amend_smf_designation,
    cease_smf_designation,
    get_smf_designation,
    get_active_designations,
    get_designations_for_system,
    query_smcr_surface,
    add_prescribed_responsibility_mapping,
    get_prescribed_responsibilities,
    get_valid_smf_codes,
    SMCRDesignationInvalid,
    _clear_store,
)


def _log():
    lg = MagicMock()
    lg.append_event.return_value = "evt-1"
    return lg


class _SMCRBase(unittest.TestCase):
    def setUp(self):
        _clear_store()
        self._patch = patch("runtime.compliance.uk.smcr_module._get_event_log", return_value=_log())
        self.mock_log = self._patch.start()

    def tearDown(self):
        self._patch.stop()
        _clear_store()

    def _register(self, system_id="sys-1", code="SMF1"):
        return register_smf_designation(
            system_id=system_id, smf_holder_name="Jane Doe", fca_frn="FRN123",
            smf_function_code=code, prescribed_responsibility="PR1 — overall AI governance",
            effective_from="2026-01-01T00:00:00+00:00", designated_by_org_id="org-1",
            trace_id="t-1",
        )


class TestSMCRLifecycle(_SMCRBase):
    def test_get_valid_smf_codes(self):
        codes = get_valid_smf_codes()
        assert "SMF1" in codes

    def test_register_valid(self):
        rec = self._register()
        assert rec.designation_status == "active"
        assert rec.smf_function_code == "SMF1"
        assert get_smf_designation(rec.designation_id) is not None

    def test_register_invalid_code_raises(self):
        with self.assertRaises(SMCRDesignationInvalid):
            self._register(code="SMF999")

    def test_amend_designation(self):
        rec = self._register()
        amd = amend_smf_designation(
            designation_id=rec.designation_id, previous_value="Jane Doe",
            new_value="Jane Smith", amended_by_org_id="org-1", trace_id="t-1",
        )
        assert amd.designation_id == rec.designation_id
        assert amd.new_value == "Jane Smith"
        assert amd.witness_event_id == "evt-1"

    def test_cease_designation_found(self):
        rec = self._register()
        ok = cease_smf_designation(
            designation_id=rec.designation_id, effective_to="2026-12-31T00:00:00+00:00",
            ceased_by_org_id="org-1", trace_id="t-1",
        )
        assert ok is True
        # after cease, no longer active
        active = get_active_designations("sys-1")
        assert all(d.designation_id != rec.designation_id for d in active)

    def test_cease_designation_not_found(self):
        assert cease_smf_designation(
            designation_id="nope", effective_to="2026-12-31T00:00:00+00:00",
        ) is False


class TestSMCRQueries(_SMCRBase):
    def test_active_and_for_system(self):
        rec = self._register(system_id="sys-q")
        active = get_active_designations("sys-q")
        assert len(active) == 1
        alld = get_designations_for_system("sys-q")
        assert len(alld) == 1
        assert get_active_designations("none") == ()
        assert get_designations_for_system("none") == ()

    def test_get_smf_designation_missing(self):
        assert get_smf_designation("missing") is None

    def test_query_smcr_surface(self):
        self._register(system_id="sys-surf")
        result = query_smcr_surface(system_id="sys-surf")
        assert result is not None


class TestSMCRPrescribedResponsibilities(_SMCRBase):
    def test_add_and_get_mapping(self):
        m = add_prescribed_responsibility_mapping(
            pr_code="PR1", description="Overall AI governance",
            governed_system_ref="sys-pr", smf_function_code="SMF1",
        )
        assert m.pr_code == "PR1"
        got = get_prescribed_responsibilities("sys-pr")
        assert len(got) == 1 and got[0].pr_code == "PR1"
        assert get_prescribed_responsibilities("none") == ()


class TestSMCREmitNoEventLog(unittest.TestCase):
    """When _get_event_log returns None, emit funcs return '' (no-op branch)."""

    def setUp(self):
        _clear_store()
        self._patch = patch("runtime.compliance.uk.smcr_module._get_event_log", return_value=None)
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        _clear_store()

    def test_register_amend_cease_with_no_event_log(self):
        rec = register_smf_designation(
            system_id="sys-none", smf_holder_name="J", fca_frn="F", smf_function_code="SMF1",
            prescribed_responsibility="PR1", effective_from="2026-01-01T00:00:00+00:00",
            trace_id="t",
        )
        assert rec.designation_status == "active"
        amd = amend_smf_designation(designation_id=rec.designation_id,
                                    previous_value="a", new_value="b", trace_id="t")
        # emit returned "" -> witness_event_id None
        assert amd.witness_event_id is None
        assert cease_smf_designation(designation_id=rec.designation_id,
                                     effective_to="2026-12-31T00:00:00+00:00") is True


class TestSMCRGetEventLogReal(unittest.TestCase):
    """Exercise the real _get_event_log loader body (not patched)."""

    def test_get_event_log_returns_or_none(self):
        _clear_store()
        # call the real loader; must not raise (returns a log or None)
        result = smcr._get_event_log()
        assert result is None or hasattr(result, "append_event")


if __name__ == "__main__":
    unittest.main()
