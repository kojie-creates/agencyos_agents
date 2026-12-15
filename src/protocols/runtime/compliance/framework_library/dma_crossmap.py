"""DMA (EU Digital Markets Act, Reg 2022/1925) reference cross-map.

REFERENCE ONLY — NOT a runtime gate. The DMA is competition law,
enforced by the European Commission, outside OBEXGATE's runtime-enforcement
category. Every entry here carries ``enforced=False`` (honesty invariant):
no DMA obligation is checked or blocked at runtime by OBEXGATE.

This mirrors the shape of ``nist_ai_rmf_crosswalk`` (frozen dataclass +
module-level tuple + plain lookups) but adds an explicit ``enforced`` flag
that the NIST entry does not have.

Cited OBEXGATE control ids are verified to exist in
``runtime/compliance/invariant/ucl_criticality_registry.py``:
  - ``UCL-007`` "Consent Audit Trail" (:265-266) — the only honest overlap.
Where no real OBEXGATE control overlaps an obligation, the mapping is the
empty tuple ``()``. An empty tuple is the correct honest answer — a control
id is NEVER invented to fill a mapping.

WQ-ARCH-11.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class DMAObligationEntry:
    dma_article: str
    dma_obligation_summary: str
    mapped_obexgate_controls: tuple[str, ...]  # possibly empty ()
    enforced: bool  # ALWAYS False for DMA (honesty invariant)
    notes: str


DMA_CROSSMAP_TABLE: tuple[DMAObligationEntry, ...] = (
    DMAObligationEntry(
        dma_article="Art_5(2)",
        dma_obligation_summary=(
            "Gatekeeper may not combine personal data across core platform "
            "services without specific consent."
        ),
        mapped_obexgate_controls=("UCL-007",),
        enforced=False,
        notes=(
            "Overlaps GDPR Art 6/7 consent; UCL-007 'Consent Audit Trail' is a "
            "compliance-layer consent record, not a DMA-runtime-enforced gate. "
            "Not DMA-runtime-enforced."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_13",
        dma_obligation_summary=(
            "Anti-circumvention: no behavioural/structural techniques or "
            "dark-pattern interface design to subvert DMA obligations."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "No dark-pattern / UI-neutrality control exists in OBEXGATE; honest "
            "mapping is empty. Commission-enforced; not runtime-checkable."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_15",
        dma_obligation_summary=(
            "Independently audited description of consumer-profiling techniques "
            "applied across core platform services."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "No profiling-detection control exists in OBEXGATE; honest mapping "
            "is empty. Commission-enforced audit obligation; not runtime-checkable."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_6(5)",
        dma_obligation_summary=(
            "No self-preferencing: gatekeeper's own products/services may not "
            "be ranked more favourably than third parties'."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "Structural/reporting/org obligation; Commission-enforced; not "
            "runtime-checkable."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_6(9)",
        dma_obligation_summary=(
            "Data portability: provide end users effective, continuous, "
            "real-time access to data they provide or generate."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "Structural/reporting/org obligation; Commission-enforced; not "
            "runtime-checkable."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_6(10)",
        dma_obligation_summary=(
            "Business-user data access: free, real-time access to data "
            "generated through business users' use of the platform."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "Structural/reporting/org obligation; Commission-enforced; not "
            "runtime-checkable."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_7",
        dma_obligation_summary=(
            "Interoperability of number-independent interpersonal "
            "communication (messaging) services."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "Structural/reporting/org obligation; Commission-enforced; not "
            "runtime-checkable."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_5(9)",
        dma_obligation_summary=(
            "Advertising price transparency to advertisers: per-advertisement "
            "price and fee information on request."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "Structural/reporting/org obligation; Commission-enforced; not "
            "runtime-checkable."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_5(10)",
        dma_obligation_summary=(
            "Advertising price transparency to publishers: remuneration and "
            "fee information on request."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "Structural/reporting/org obligation; Commission-enforced; not "
            "runtime-checkable."
        ),
    ),
    DMAObligationEntry(
        dma_article="Art_28",
        dma_obligation_summary=(
            "Compliance function: independent compliance function with "
            "adequate authority, resources and access to management."
        ),
        mapped_obexgate_controls=(),
        enforced=False,
        notes=(
            "Structural/reporting/org obligation; Commission-enforced; not "
            "runtime-checkable."
        ),
    ),
)


def get_dma_obligation(dma_article: str) -> DMAObligationEntry | None:
    """Forward lookup by DMA article id (case-sensitive exact match).

    Returns None if not present. Does not raise.
    """
    for entry in DMA_CROSSMAP_TABLE:
        if entry.dma_article == dma_article:
            return entry
    return None


def list_dma_crossmap() -> tuple[DMAObligationEntry, ...]:
    """Returns the full immutable DMA cross-map table in declaration order."""
    return DMA_CROSSMAP_TABLE
