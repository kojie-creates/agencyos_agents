"""Framework cross-mapping library.

Authoritative crosswalks between NIST AI RMF subcategories and
EU AI Act / ISO 42001 / SOC 2 / GDPR. See nist_ai_rmf_crosswalk.

Also exposes a DMA (Reg 2022/1925) reference cross-map — REFERENCE ONLY,
NOT a runtime gate (every entry enforced=False). See dma_crossmap.
"""

from src.protocols.runtime.compliance.framework_library.dma_crossmap import (
    DMA_CROSSMAP_TABLE,
    DMAObligationEntry,
    get_dma_obligation,
    list_dma_crossmap,
)
from src.protocols.runtime.compliance.framework_library.nist_ai_rmf_crosswalk import (
    CROSSWALK_TABLE,
    CrosswalkEntry,
    get_crosswalk_for_nist,
    get_nist_subcategories_for_framework,
    list_all_crosswalks,
)

__all__ = [
    "CROSSWALK_TABLE",
    "CrosswalkEntry",
    "get_crosswalk_for_nist",
    "get_nist_subcategories_for_framework",
    "list_all_crosswalks",
    "DMA_CROSSMAP_TABLE",
    "DMAObligationEntry",
    "get_dma_obligation",
    "list_dma_crossmap",
]
