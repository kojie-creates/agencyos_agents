"""Tests for the DMA (Reg 2022/1925) reference cross-map (WQ-ARCH-11).

DMA is competition law, Commission-enforced — out of OBEXGATE's runtime
category. This module is a REFERENCE cross-map only. The honesty invariant
(every entry enforced=False) is asserted first and fails loud.
"""

import runtime.compliance.framework_library.dma_crossmap as dma_mod
from src.protocols.runtime.compliance.framework_library.dma_crossmap import (
    DMA_CROSSMAP_TABLE,
    DMAObligationEntry,
    get_dma_obligation,
    list_dma_crossmap,
)


def test_honesty_invariant_every_entry_not_enforced():
    # Probe-fail-loud: ANY True flips this red. DMA is never runtime-enforced.
    assert all(e.enforced is False for e in DMA_CROSSMAP_TABLE)


def test_table_non_empty():
    assert len(DMA_CROSSMAP_TABLE) >= 8


def test_get_dma_obligation_known_returns_entry():
    entry = get_dma_obligation("Art_5(2)")
    assert entry is not None
    assert isinstance(entry, DMAObligationEntry)
    assert entry.dma_article == "Art_5(2)"


def test_get_dma_obligation_unknown_returns_none():
    assert get_dma_obligation("Art_999") is None


def test_list_dma_crossmap_returns_full_table():
    assert list_dma_crossmap() == DMA_CROSSMAP_TABLE


def test_cited_control_ids_are_nonempty_strings():
    # Every non-empty mapped_obexgate_controls must cite real control ids.
    # Verified to exist in runtime/compliance/invariant/ucl_criticality_registry.py:
    #   UCL-007 "Consent Audit Trail" (:265-266) — the only honest overlap.
    # An empty tuple () is the correct honest answer where no control overlaps.
    for entry in DMA_CROSSMAP_TABLE:
        for control_id in entry.mapped_obexgate_controls:
            assert isinstance(control_id, str)
            assert control_id != ""


def test_art_5_2_maps_to_real_consent_control():
    # UCL-007 "Consent Audit Trail" verified in ucl_criticality_registry.py:265.
    entry = get_dma_obligation("Art_5(2)")
    assert entry is not None
    assert entry.mapped_obexgate_controls == ("UCL-007",)
    assert entry.enforced is False


def test_structural_obligations_are_empty_tuples():
    # Commission-enforced structural/org obligations: honest answer is ().
    for article in (
        "Art_6(5)",
        "Art_6(9)",
        "Art_7",
        "Art_5(9)",
        "Art_28",
    ):
        entry = get_dma_obligation(article)
        assert entry is not None
        assert entry.mapped_obexgate_controls == ()
        assert entry.enforced is False


def test_dark_pattern_and_profiling_are_empty_no_invented_control():
    # No dark-pattern / profiling-detection control exists in the registry,
    # so the honest mapping is () — not an invented control id.
    for article in ("Art_13", "Art_15"):
        entry = get_dma_obligation(article)
        assert entry is not None
        assert entry.mapped_obexgate_controls == ()


def test_no_runtime_gate_import():
    # Reference-only: the module must not import a runtime enforcement gate.
    import inspect

    source = inspect.getsource(dma_mod)
    assert "enforcement_gate" not in source
    assert "EnforcementGate" not in source
