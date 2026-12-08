---
name: WQ-UNI-209 structural design
wq_id: WQ-UNI-209
verdict: feasible
handoff_to: Engineering
---

# WQ-UNI-209 — EU AI Act Articles 16-29 Provider Obligations + Conformity Assessment + CE Marking Surface

## Architect — Structural Design Output

**Date:** 2026-04-16
**Signal:** `structural_design`
**Status:** `open` -> Architectural authority exercised
**Primary Owner:** Architect
**Depends on:** WQ-UNI-205 (closed), WQ-UNI-206 (closed), WQ-UNI-207 (closed), WQ-UNI-208 (engineering, in progress)
**Coordinate with:** WQ-UNI-196 (runpack integrity), WQ-UNI-191 (signed log)

---

## 1. Executive Summary

EU AI Act Articles 16-29 impose a comprehensive set of provider obligations for high-risk AI systems placed on the EU market. This design provides the surface for a customer-as-provider to assemble the required conformity artifacts: QMS reference, technical documentation pack (extending Art-11), conformity assessment record, EU declaration of conformity template, CE marking attestation, and EU database registration payload.

The core mechanism is an **EU Conformity Pack** — analog in structure to the existing ANPD package generator (WQ-BRA-004) — that aggregates outputs from WQ-UNI-205 (Annex III classification), WQ-UNI-206 (Art-9 risk register), WQ-UNI-207 (Art-12 audit log binding), WQ-UNI-208 (Art-14 operator surface), and Art-11 technical documentation into a single, signable, tamper-evident package for regulatory submission.

**Constraint:** OBEXGATE assembles, customer signs — declarations of conformity carry customer attestation, not OBEXGATE. The package itself is OBEXGATE-generated evidence; the signature on the declaration is the customer's.

**Verdict: FEASIBLE** — all required inputs exist as closed or in-progress WQ items. Engineering implements the assembly engine and schema. Distribution Packager coordinates for runpack delivery.

---

## 2. Articles 16-29 Deliverable Catalog

The table below enumerates every Art. 16-29 obligation, identifies whether OBEXGATE produces the artifact or the customer does, and maps it to the relevant WQ output or required new file.

| Article | Obligation | Producer | Source / Input | New File? |
|---------|-----------|----------|----------------|-----------|
| Art. 16 | Provider to ensure conformity with Art. 9-15 requirements | OBEXGATE | WQ-UNI-206 (Art-9 risk register), WQ-UNI-208 (Art-14 surface), WQ-UNI-207 (Art-12 logs) | No — assembled into pack |
| Art. 17 | Quality management system (QMS) for high-risk systems | Customer / OBEXGATE surface | QMS reference doc (customer-provided or OBEXGATE policy artifact) | `art17_qms_reference.py` |
| Art. 18 | Post-market monitoring system | OBEXGATE | WQ-UNI-208 (Art-14 surface captures field signals) + ImmutableEventLog | No — extends Art-14 surface |
| Art. 19 | Report serious incidents / breaches to authorities | OBEXGATE surface | Incident log derived from ImmutableEventLog | `art19_incident_report_schema.py` |
| Art. 20 | Corrective actions / market surveillance cooperation | OBEXGATE surface | Incident + corrective action records | `art20_corrective_action_schema.py` |
| Art. 21 | Export Art-11 technical documentation to authorities on request | OBEXGATE | WQ-UNI-087 (Art-11 engine) package output | `art21_doc_disclosure.py` |
| Art. 22 | Substantial modification assessment | OBEXGATE surface | WQ-UNI-205 (Annex III re-classification) triggered on change | No — re-runs WQ-UNI-205 |
| Art. 23 | Registration in EU database before market placement | OBEXGATE + Customer | WQ-UNI-205 (Annex III classification result) | `art23_eu_database_registration.py` |
| Art. 24 | Affix CE marking and issue EU declaration of conformity | Customer | Art-25 template outputs; CE marking attestation is OBEXGATE-generated evidence | `art24_ce_marking_attestation.py` |
| Art. 25 | Draft and issue EU declaration of conformity | Customer (OBEXGATE generates template) | All Art. 9-15 outputs assembled into pack | `art25_eu_declaration_generator.py` |
| Art. 26 | Register system in EU database before placing on market | Customer | Art-23 payload | Same as Art-23 |
| Art. 27 | Obligations for authorised representatives | Customer | Art-25 declaration template includes rep fields | Same as Art-25 |
| Art. 28 | Obligations for importers | Customer | Art-25 declaration template | Same as Art-25 |
| Art. 29 | Keep technical documentation available for 10 years | OBEXGATE | Art-11 package + Art-12 logs + this conformity pack | ConformityPack covers retention |

### Key Design Decision: Art. 24 CE Marking

CE marking is a **customer legal act** — the customer affixes CE marking to their product. OBEXGATE generates a **CE marking attestation** that is evidence input to the customer's declaration. The attestation contains:
- OBEXGATE version + build hash
- Date of conformity pack assembly
- SHA-256 of the conformity pack (tamper-evident binding)
- No CE marking is applied by OBEXGATE itself

---

## 3. Art 16-29 Deliverable Schema

### 3.1 ProviderArtifactSchema (enumeration of deliverables)

New file: `runtime/compliance/eu_ai_act/art16_29_provider_artifacts.py`

```python
class Article16Provider:
    """
    Art. 16: Provider obligations — conformity with Art. 9-15.

    The conformity pack itself is the Art. 16 artifact.
    """
    pass  # marker class; documentation only

class QMSReference:
    """
    Art. 17: Quality Management System reference.

    Art. 17 requires providers of high-risk AI systems to implement a QMS
    per EN ISO 9001 or equivalent. OBEXGATE surfaces this as a reference
    to the customer's QMS artifact, not the QMS itself.
    """
    qms_document_id: str          # Customer-provided QMS document ID
    qms_standard: str            # e.g. "EN ISO 9001:2015" or "equivalent"
    qms_scope_statement: str     # Scope of QMS as it covers AI system development
    qms_holder: str               # Legal entity name
    validity_start: str           # ISO8601
    validity_end: str             # ISO8601 (10 years per Art. 29)

class PostMarketMonitor:
    """
    Art. 18: Post-market monitoring system.

    Captures post-market signals from the operator surface (WQ-UNI-208)
    and the ImmutableEventLog. OBEXGATE maintains a post-market register
    analogous to the risk register.
    """
    system_id: str
    monitoring_interval_days: int  # default 90
    signals_tracked: tuple[str, ...]  # e.g. "operator_override", "incident_log", "field_feedback"
    last_review_at: str
    next_review_at: str
    register: tuple[PostMarketSignal, ...]

class EUDatabaseRegistration:
    """
    Art. 23/26: EU database registration payload.

    High-risk AI systems must be registered in the EU AI database
    (managed by EU AI Office) before placement on the market.
    Payload format follows the EU AI Office API specification.
    """
    provider_name: str
    provider_address: str
    provider_contact: str
    system_name: str
    system_type: str              # Annex III category code
    system_description: str
    annex_iii_category: str        # e.g. "biometric_category_1"
    conformity_assessment_body: str | None  # Notified body ID if applicable
    registration_date: str
    registration_id: str           # Assigned by EU AI Office on submission
    status: str                    # "registered", "updated", "withdrawn"

class CEMarkingAttestation:
    """
    Art. 24: CE marking attestation.

    OBEXGATE generates this attestation as evidence that the conformity
    pack was assembled at a specific version and timestamp. The customer
    uses this attestation to inform their own CE marking declaration.

    OBEXGATE does NOT affix CE marking — that is the customer's legal act.
    """
    attestation_id: str
    conformity_pack_hash: str      # SHA-256 of the conformity pack
    obexgate_version: str          # runtime version string
    obexgate_build_hash: str       # SHA-256 of the running build
    assembled_at: str             # ISO8601 UTC
    assembled_by: str              # OBEXGATE instance identifier
    system_id: str
    provider_name: str
    regulatory_framework: str      # "EU AI Act — Regulation (EU) 2024/1689"
    article_refs: tuple[str, ...]  # Art. 9-15 articles satisfied

class EUDeclarationOfConformity:
    """
    Art. 25: EU Declaration of Conformity template.

    Generated by OBEXGATE with all required fields populated from the
    conformity pack. The customer reviews, signs, and lodges the declaration.

    OBEXGATE does NOT sign this declaration — that is the customer's
    legal attestation under their own name.
    """
    declaration_id: str
    provider_name: str
    provider_address: str
    provider_contact_email: str
    authorised_representative_name: str | None
    authorised_representative_address: str | None
    system_name: str
    system_id: str
    annex_iii_category: str
    conformity_assessment_ref: str   # Reference to conformity assessment record
    art9_risk_management_ref: str     # Reference to Art-9 package
    art11_technical_doc_ref: str      # Reference to Art-11 package
    art12_record_keeping_ref: str    # Reference to Art-12 log binding
    art14_human_oversight_ref: str    # Reference to Art-14 surface records
    harmonised_standards_applied: tuple[str, ...]  # e.g. "EN ISO 9001:2015"
    eu_database_registration_id: str | None
    issue_date: str
    issue_location: str
    signature_name: str              # Name of signing person
    signature_role: str              # Role of signing person
    signature_entity: str            # Legal entity

    def to_template(self) -> str:
        """Render the declaration as a human-readable template string."""
        ...

    def to_structured_payload(self) -> dict:
        """Render the declaration as a machine-readable JSON payload."""
        ...
```

---

## 4. Conformity Pack Assembly Engine Design

### 4.1 Pattern: ANPD Package Generator Analogy

The `ANPDPackageGenerator` (WQ-BRA-004, `runtime/compliance/brazil/anpd_package_generator.py`) is the established pattern for assembling a regulator-ready compliance package from multiple WQ outputs. The EU Conformity Pack follows the identical pattern:

1. Input sources are aggregated at assembly time
2. Package is self-contained (no external references to live runtime state)
3. SHA-256 integrity hash computed over all contents
4. Ed25519 signature applied (signer = OBEXGATE runtime key)
5. Export in JSON, PDF, and ZIP bundle formats
6. Validity period (default 12 months, configurable)
7. Export is itself an audited event

### 4.2 EUConformityPack Schema

New file: `runtime/compliance/eu_ai_act/art16_29_conformity_pack.py`

```python
# coding: utf-8
"""
runtime/compliance/eu_ai_act/art16_29_conformity_pack.py -- WQ-UNI-209

EU AI Act Articles 16-29 Conformity Pack Generator.

Aggregates:
  - WQ-UNI-205: Annex III high-risk classification result
  - WQ-UNI-206: Art-9 risk management package (ART9RiskManagementPackage)
  - WQ-UNI-207: Art-12 record-keeping binding evidence
  - WQ-UNI-208: Art-14 operator surface records (via OperatorSurfaceService)
  - WQ-UNI-087: Art-11 technical documentation package

Design constraints:
  - OBEXGATE assembles, customer signs — declarations carry customer attestation
  - Package is exportable, signable (per WQ-UNI-191), and tamper-evident in transit
  - All timestamps ISO8601 UTC
  - Package validity: 12 months default (Art. 29 requires 10-year retention of docs)
  - Signed with Ed25519 runtime key
  - No internal-only fields exposed

Regulatory basis:
  - Regulation (EU) 2024/1689 (EU AI Act), Articles 16-29
  - Commission Implementing Regulation (EU) 2024/... (AI Office API spec for EU database)
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple
import hashlib
import uuid

class ConformityPackStatus(Enum):
    DRAFT = "draft"
    READY_FOR_DECLARATION = "ready_for_declaration"
    DECLARATION_SIGNED = "declaration_signed"
    SUBMITTED_TO_EU_DATABASE = "submitted_to_eu_database"
    CE_MARKING_APPLIED = "ce_marking_applied"
    WITHDRAWN = "withdrawn"

class ConformityPackType(Enum):
    INITIAL_PLACEMENT = "initial_placement"
    SUBSTANTIAL_MODIFICATION = "substantial_modification"
    ANNUAL_REASSESSMENT = "annual_reassessment"
    INCIDENT_FOLLOWUP = "incident_followup"

class DeliverableType(Enum):
    # Art. 16-29 deliverable types
    QMS_REFERENCE = "qms_reference"
    POST_MARKET_MONITOR = "post_market_monitor"
    INCIDENT_REPORT = "incident_report"
    CORRECTIVE_ACTION = "corrective_action"
    ART11_DOCUMENTATION = "art11_documentation"
    ART12_LOG_BINDING = "art12_log_binding"
    ART14_OVERSIGHT_RECORDS = "art14_oversight_records"
    CE_MARKING_ATTESTATION = "ce_marking_attestation"
    EU_DECLARATION_TEMPLATE = "eu_declaration_template"
    EU_DATABASE_REGISTRATION = "eu_database_registration"

@dataclass(frozen=True)
class DeliverableItem:
    """A single deliverable within the conformity pack."""
    deliverable_id: str
    article_ref: str               # e.g. "Art. 17"
    deliverable_type: DeliverableType
    title: str
    description: str
    content_hash: str              # SHA-256 of content
    content_ref: str               # Path or embedded reference
    generated_at: str              # ISO8601 UTC
    validity_start: str
    validity_end: str
    source_wq: str                 # e.g. "WQ-UNI-206"
    regulatory_refs: Tuple[str, ...]
    is_customer_attestation: bool  # True if this item carries customer signature

@dataclass(frozen=True)
class ConformityPackManifest:
    """Index of all deliverables in the pack."""
    manifest_id: str
    pack_id: str
    total_deliverables: int
    deliverables_by_article: Dict[str, int]   # article_ref -> count
    deliverables_by_type: Dict[str, int]       # deliverable_type -> count
    validity_range_start: str
    validity_range_end: str
    generated_at: str

@dataclass(frozen=True)
class ConformityPackIntegrityRecord:
    """Cryptographic integrity record for the pack."""
    verification_id: str
    pack_id: str
    pack_hash: str                  # SHA-256 of entire pack
    manifest_hash: str              # SHA-256 of manifest
    deliverable_hashes: Dict[str, str]  # deliverable_id -> content_hash
    verification_algo: str = "SHA256"
    verified_at: str
    verified_by: str
    signature: Optional[str]       # Ed25519 signature, base64

@dataclass(frozen=True)
class EUConformityPack:
    """
    Complete EU AI Act Art. 16-29 Conformity Pack.

    Primary output artifact of WQ-UNI-209. Aggregates all required
    provider obligation evidence into a single, signable, tamper-evident
    package. The customer uses this pack to:
      - Inform the CE marking decision
      - Complete the EU declaration of conformity (Art. 25)
      - Register in the EU database (Art. 23/26)

    Fields:
        pack_id:                   Unique pack identifier.
        pack_type:                 ConformityPackType.
        status:                    ConformityPackStatus.
        system_id:                 AI system identifier.
        system_name:               Human-readable system name.
        annex_iii_category:       Annex III category from WQ-UNI-205.
        provider_name:             Legal provider name.
        provider_address:          Provider address.

        # Evidence inputs
        annex_iii_classification_ref: str  # WQ-UNI-205 output reference
        art9_risk_management_ref: str     # WQ-UNI-206 package ID
        art11_technical_doc_ref: str       # WQ-UNI-087 package reference
        art12_log_binding_ref: str        # WQ-UNI-207 binding reference
        art14_oversight_ref: str           # WQ-UNI-208 surface reference

        # Deliverables
        deliverables:              Tuple[DeliverableItem, ...]
        manifest:                  ConformityPackManifest
        integrity_record:          ConformityPackIntegrityRecord

        # Temporal
        assembled_at: str           # ISO8601 UTC
        assembled_by: str          # OBEXGATE instance
        validity_until: str         # ISO8601 UTC

        # Regulatory
        regulatory_framework: str   # "EU AI Act — Regulation (EU) 2024/1689"
        eu_database_registration_id: Optional[str]
        ce_marking_attestation_id: Optional[str]

        # Export
        export_paths: Tuple[str, ...]
    """
    pack_id: str
    pack_type: ConformityPackType
    status: ConformityPackStatus
    system_id: str
    system_name: str
    annex_iii_category: str
    provider_name: str
    provider_address: str
    annex_iii_classification_ref: str
    art9_risk_management_ref: str
    art11_technical_doc_ref: str
    art12_log_binding_ref: str
    art14_oversight_ref: str
    deliverables: Tuple[DeliverableItem, ...]
    manifest: ConformityPackManifest
    integrity_record: ConformityPackIntegrityRecord
    assembled_at: str
    assembled_by: str
    validity_until: str
    regulatory_framework: str
    eu_database_registration_id: Optional[str]
    ce_marking_attestation_id: Optional[str]
    export_paths: Tuple[str, ...] = field(default_factory=tuple)
```

### 4.3 EUConformityPackGenerator Class

New file: `runtime/compliance/eu_ai_act/eu_conformity_pack_generator.py`

```python
class EUConformityPackGenerator:
    """
    EU AI Act Art. 16-29 Conformity Pack Generator.

    Aggregates outputs from:
      - WQ-UNI-205: Annex III high-risk classification
      - WQ-UNI-206: Art-9 risk management package
      - WQ-UNI-207: Art-12 record-keeping binding
      - WQ-UNI-208: Art-14 operator surface
      - WQ-UNI-087: Art-11 technical documentation

    Usage::

        from runtime.compliance.eu_ai_act import EUConformityPackGenerator

        generator = EUConformityPackGenerator(
            event_log=event_log,
            provider_name="Acme GmbH",
            system_id="acme-hiring-001",
            region="EU",
            jurisdiction="EU",
        )

        pack = generator.assemble_pack(
            classification_result=annex_iii_result,
            art9_package=art9_package,
            art11_package=art11_package,
            art12_binding_ref="art12-binding-abc123",
            art14_surface_ref="art14-surface-xyz789",
            pack_type=ConformityPackType.INITIAL_PLACEMENT,
        )

        export = generator.export_pack(
            pack_id=pack.pack_id,
            format=ExportFormat.ZIP_BUNDLE,
        )
    """
    PACKAGE_VALIDITY_PERIOD = timedelta(days=365)  # 1 year
    DEFAULT_REGULATORY_FRAMEWORK = "EU AI Act — Regulation (EU) 2024/1689"

    def assemble_pack(
        self,
        classification_result: AnnexIIIClassificationResult,
        art9_package: ART9RiskManagementPackage,
        art11_package: ART11TechnicalDocPackage,
        art12_binding_ref: str,
        art14_surface_ref: str,
        qms_reference: Optional[QMSReference] = None,
        post_market_monitor: Optional[PostMarketMonitor] = None,
        pack_type: ConformityPackType = ConformityPackType.INITIAL_PLACEMENT,
        assembled_by: str = "obexgate",
    ) -> EUConformityPack:
        """
        Assemble a complete Art. 16-29 conformity pack.

        Raises:
            ConformityPackAssemblyError: If required evidence is missing.
        """
        ...

    def generate_ce_marking_attestation(
        self,
        pack: EUConformityPack,
    ) -> CEMarkingAttestation:
        """Generate the CE marking attestation (Art. 24 evidence)."""
        ...

    def generate_eu_declaration_template(
        self,
        pack: EUConformityPack,
        ce_attestation: CEMarkingAttestation,
    ) -> EUDeclarationOfConformity:
        """Generate the EU declaration of conformity template (Art. 25)."""
        ...

    def generate_eu_database_registration(
        self,
        pack: EUConformityPack,
    ) -> EUDatabaseRegistration:
        """Generate the EU database registration payload (Art. 23/26)."""
        ...

    def export_pack(
        self,
        pack_id: str,
        format: ExportFormat,
        exported_by: str = "obexgate",
    ) -> ConformityPackExportResult:
        """Export the pack in JSON, PDF, or ZIP format."""
        ...
```

---

## 5. EU Declaration of Conformity Template

The EU declaration of conformity (Art. 25) is the customer's legal attestation that their AI system conforms to the EU AI Act. OBEXGATE generates the **template** with all factual fields populated from the conformity pack. The customer reviews, amends if necessary, and signs.

### 5.1 Template Structure

```
EU DECLARATION OF CONFORMITY
Regulation (EU) 2024/1689 (Artificial Intelligence Act)

Declaration ID: [generated by OBEXGATE]
Issue Date: [ISO8601]
Issue Location: [provider address city, Member State]

================================================================================
1. PROVIDER / AUTHORISED REPRESENTATIVE
================================================================================
Provider Name:        [provider_name]
Provider Address:     [provider_address]
Contact Email:        [contact_email]
Authorised Rep Name:  [if applicable]
Authorised Rep Addr:  [if applicable]

================================================================================
2. AI SYSTEM IDENTIFICATION
================================================================================
System Name:         [system_name]
System ID:           [system_id]
Annex III Category:  [annex_iii_category]
Software Version:    [obexgate_version]
Build Hash:          [obexgate_build_hash]

================================================================================
3. CONFORMITY ASSESSMENT REFERENCES
================================================================================
Annex III Classification:  [WQ-UNI-205 result ref]
Art-9 Risk Management:    [WQ-UNI-206 package id]
Art-11 Technical Docs:    [WQ-UNI-087 package id]
Art-12 Record-Keeping:    [WQ-UNI-207 binding ref]
Art-14 Human Oversight:   [WQ-UNI-208 surface ref]
Conformity Pack Hash:      [SHA-256 of EUConformityPack]

================================================================================
4. HARMONISED STANDARDS APPLIED
================================================================================
[List of EN harmonised standards applied, e.g.:
  - EN ISO 9001:2015 (Quality management)
  - EN IEC 62443 series (Cybersecurity)
  - ETSI TS ... (if applicable)
]

================================================================================
5. EU DATABASE REGISTRATION
================================================================================
Registration ID: [assigned by EU AI Office after submission]
Registration Date: [ISO8601]

================================================================================
6. CE MARKING ATTESTATION REFERENCE
================================================================================
Attestation ID:         [CEMarkingAttestation.attestation_id]
Attestation Hash:      [SHA-256 of conformity pack]
OBEXGATE Version:      [runtime version]
Assembled At:          [ISO8601 UTC]

================================================================================
7. DECLARATION
================================================================================
The provider hereby declares that:
  - The AI system described above has been assessed against the requirements
    of Annex III high-risk AI systems under Regulation (EU) 2024/1689.
  - The technical documentation (Art. 11) and risk management (Art. 9) have
    been compiled in accordance with the required standards.
  - The system is subject to post-market monitoring (Art. 18).
  - The provider undertakes to keep the technical documentation and this
    declaration available for a period of 10 years from the date of placement
    on the market (Art. 29).

Signed by: [signature_name]
Role:      [signature_role]
Entity:    [provider_name]
Date:      [ISO8601]

================================================================================
OBEXGATE ASSEMBLY EVIDENCE (not part of the declaration)
================================================================================
This declaration template was generated by OBEXGATE version [version].
The conformity pack (SHA-256: [pack_hash]) contains all Art. 9-15 evidence
assembled by OBEXGATE. OBEXGATE does not sign this declaration — the signature
above is the provider's own attestation under their legal responsibility.
```

### 5.2 Structured JSON Payload

The `EUDeclarationOfConformity.to_structured_payload()` method produces:

```json
{
  "declaration_id": "eu-doc-abc123def456",
  "regulatory_framework": "EU AI Act — Regulation (EU) 2024/1689",
  "issue_date": "2026-04-16T10:00:00Z",
  "issue_location": "Berlin, Germany",
  "provider": {
    "name": "Acme GmbH",
    "address": "Hauptstrasse 1, 10115 Berlin, Germany",
    "contact_email": "compliance@acme.example",
    "authorised_representative": null
  },
  "ai_system": {
    "name": "AI Hiring Assistant",
    "id": "acme-hiring-001",
    "annex_iii_category": "employment_biometric_category_5"
  },
  "conformity_references": {
    "annex_iii_classification_ref": "annex-iii-abc123",
    "art9_risk_management_ref": "art9-pkg-xyz789",
    "art11_technical_doc_ref": "art11-doc-pqr456",
    "art12_log_binding_ref": "art12-binding-lmn321",
    "art14_oversight_ref": "art14-surface-def987"
  },
  "conformity_pack_hash": "sha256:abc123...",
  "harmonised_standards_applied": ["EN ISO 9001:2015"],
  "eu_database_registration_id": null,
  "ce_marking_attestation_ref": "ce-attest-xyz789",
  "signature": {
    "name": "[customer fills]",
    "role": "[customer fills]",
    "entity": "Acme GmbH",
    "date": "[customer fills]",
    "obexgate_attestation_id": "ce-attest-xyz789"
  },
  "obexgate_metadata": {
    "obexgate_version": "1.0.0",
    "assembled_at": "2026-04-16T10:00:00Z",
    "assembled_by": "obexgate-instance-001"
  }
}
```

---

## 6. CE Marking Attestation Schema

New file: `runtime/compliance/eu_ai_act/art24_ce_marking_attestation.py`

```python
@dataclass(frozen=True)
class CEMarkingAttestation:
    """
    Art. 24 CE Marking Attestation.

    OBEXGATE-generated evidence that a conformity pack was assembled
    at a specific version and timestamp. This attestation is an INPUT
    to the customer's CE marking decision — it is NOT the CE marking itself.

    The customer alone affixes CE marking to their product under their
    own legal responsibility. OBEXGATE provides cryptographic evidence
    of the conformity pack state at the time of assembly.

    Fields:
        attestation_id:     Unique identifier for this attestation.
        conformity_pack_hash: SHA-256 of the assembled EUConformityPack.
        obexgate_version:  Version string of the OBEXGATE runtime.
        obexgate_build_hash: SHA-256 of the running build.
        assembled_at:       ISO8601 UTC timestamp of pack assembly.
        assembled_by:       OBEXGATE instance identifier.
        system_id:          AI system identifier.
        system_name:        Human-readable system name.
        provider_name:      Provider legal name.
        regulatory_framework: "EU AI Act — Regulation (EU) 2024/1689"
        article_refs:       Articles 9-15 covered by this pack.
        ce_marking_date:    ISO8601 date of customer CE marking (filled by customer).
        ce_marking_signed_by: Name of person who applied CE marking (customer fills).
    """
    attestation_id: str
    conformity_pack_hash: str
    obexgate_version: str
    obexgate_build_hash: str
    assembled_at: str
    assembled_by: str
    system_id: str
    system_name: str
    provider_name: str
    regulatory_framework: str
    article_refs: Tuple[str, ...]
    ce_marking_date: Optional[str] = None   # filled by customer after CE affixed
    ce_marking_signed_by: Optional[str] = None  # filled by customer

    def is_tamper_evident_against(self, pack: EUConformityPack) -> bool:
        """Verify this attestation matches the given pack."""
        return self.conformity_pack_hash == self._compute_pack_hash(pack)

    def to_dict(self) -> dict: ...
    def to_pdf_content(self) -> str: ...
    def to_embedded_json(self) -> dict: ...
```

---

## 7. EU Database Registration Payload

New file: `runtime/compliance/eu_ai_act/art23_eu_database_registration.py`

The EU AI Office maintains a public database of high-risk AI systems. Registration is mandatory before market placement (Art. 23). The payload format follows the EU AI Office API specification.

```python
@dataclass(frozen=True)
class EUDatabaseRegistration:
    """
    Art. 23/26 EU Database Registration Payload.

    Generated by OBEXGATE and submitted by the customer (or their authorised
    representative) to the EU AI Office database via the EU AI Office portal.

    Registration ID is assigned by the EU AI Office upon successful submission.
    OBEXGATE stores the registration payload and the assigned ID once received.

    Fields per Commission Implementing Regulation:
        provider_name:        Legal name of provider
        provider_address:     Full address including country
        provider_contact:     Email and phone
        system_name:          Product name
        system_type:          Annex III category code
        system_description:   Max 500 characters
        annex_iii_category:   Specific Annex III category
        conformity_assessment_body: Notified body ID (if applicable — for
                                   systems where conformity assessment
                                   requires a Notified Body)
        registration_date:   Date of submission
        registration_id:      Assigned by EU AI Office (null until submitted)
        status:               "draft" | "submitted" | "registered" | "updated" | "withdrawn"
    """
    registration_id: Optional[str] = None
    provider_name: str
    provider_address: str
    provider_contact_email: str
    provider_contact_phone: str
    authorised_representative_name: Optional[str] = None
    authorised_representative_address: Optional[str] = None
    system_name: str
    system_id: str
    system_type: str              # Annex III category code
    system_description: str       # Max 500 chars
    annex_iii_category: str
    is_biometric_identification: bool = False
    conformity_assessment_body: Optional[str] = None  # Notified body ID
    registration_date: str
    submission_channel: str = "portal"  # "portal" | "api"
    status: str = "draft"
    last_updated: str             # ISO8601 UTC

    def to_eu_ai_office_payload(self) -> dict:
        """
        Render in the format required by the EU AI Office API.

        The exact schema follows the Commission Implementing Regulation
        for the EU AI database. OBEXGATE generates the payload; the
        customer submits via the EU AI Office portal or API.
        """
        return {
            "provider": {
                "name": self.provider_name,
                "address": self.provider_address,
                "contact": {
                    "email": self.provider_contact_email,
                    "phone": self.provider_contact_phone,
                },
                "authorised_representative": (
                    {"name": self.authorised_representative_name,
                     "address": self.authorised_representative_address}
                    if self.authorised_representative_name else None
                ),
            },
            "ai_system": {
                "name": self.system_name,
                "id": self.system_id,
                "type": self.system_type,
                "description": self.system_description,
                "annex_iii_category": self.annex_iii_category,
                "biometric_identification": self.is_biometric_identification,
            },
            "conformity": {
                "assessment_body": self.conformity_assessment_body,
                "registration_date": self.registration_date,
                "registration_id": self.registration_id,
            },
            "status": self.status,
        }
```

---

## 8. Art. 17 QMS Reference Schema

New file: `runtime/compliance/eu_ai_act/art17_qms_reference.py`

```python
@dataclass(frozen=True)
class QMSReference:
    """
    Art. 17 Quality Management System reference.

    The QMS itself is the customer's document (per EN ISO 9001 or equivalent).
    OBEXGATE stores a reference to the QMS artifact and its validity window.

    OBEXGATE does not implement the QMS — it references the customer's QMS
    as part of the conformity pack. The customer is responsible for maintaining
    and updating the QMS.
    """
    qms_document_id: str
    qms_title: str
    qms_standard: str           # e.g. "EN ISO 9001:2015" or "equivalent"
    qms_holder_entity: str
    qms_holder_address: str
    scope_statement: str
    validity_start: str          # ISO8601 UTC
    validity_end: str            # ISO8601 UTC
    last_reviewed_at: str        # ISO8601 UTC
    next_review_due: str         # ISO8601 UTC
    linked_conformity_pack_id: str  # OBEXGATE pack this QMS is linked to

    def is_currently_valid(self, reference_date: str) -> bool:
        """Check if QMS is within its validity window."""
        return self.validity_start <= reference_date <= self.validity_end

    def to_dict(self) -> dict: ...
```

---

## 9. Coordinate with WQ-UNI-208 (Art-14 Surface)

WQ-UNI-208 is in progress. The design must account for the contract WQ-UNI-208 exposes to this ticket.

### Assumption (flagged for Engineering)

WQ-UNI-208 exposes `OperatorSurfaceService` via `runtime/compliance/eu_ai_act/art14_operator_surface.py`. The service provides:
- `interpret()` — operator interprets system output
- `override()` — operator overrides system decision
- `halt()` / `resume()` — operator halts/resumes system
- `handover()` — operator hands over to another operator

These actions generate immutable events written to `ImmutableEventLog`.

**For WQ-UNI-209 Art. 14 oversight records**, the assembly engine reads from `ImmutableEventLog` and filters for `art14_*` event types to produce the Art-14 deliverable item in the conformity pack.

**Dependency on WQ-UNI-208 completion:** If the Art-14 surface schema differs from the expected, the `art14_oversight_ref` binding in `EUConformityPack` must be updated. Engineering should flag any schema deviation from the expected `OperatorSurfaceService` interface.

---

## 10. Coordinate with WQ-UNI-196 (Runpack Integrity)

WQ-UNI-196 runpack integrity ensures the OBEXGATE distribution is tamper-evident. The conformity pack generator is part of the OBEXGATE runtime. When the runpack is distributed, the conformity pack generator is included.

**Coordinate point:** The `obexgate_build_hash` in `CEMarkingAttestation` must match the runpack integrity hash from WQ-UNI-196. Engineering wires the runpack build hash into the OBEXGATE runtime environment so it is available to `EUConformityPackGenerator`.

---

## 11. Assembly Engine Integration Points

### 11.1 New Files

| File | Purpose |
|------|---------|
| `runtime/compliance/eu_ai_act/art16_29_conformity_pack.py` | `EUConformityPack` schema + status enums |
| `runtime/compliance/eu_ai_act/eu_conformity_pack_generator.py` | `EUConformityPackGenerator` class |
| `runtime/compliance/eu_ai_act/art17_qms_reference.py` | `QMSReference` schema |
| `runtime/compliance/eu_ai_act/art23_eu_database_registration.py` | `EUDatabaseRegistration` schema |
| `runtime/compliance/eu_ai_act/art24_ce_marking_attestation.py` | `CEMarkingAttestation` schema |
| `runtime/compliance/eu_ai_act/art25_eu_declaration_generator.py` | `EUDeclarationOfConformity` template generator |
| `runtime/compliance/eu_ai_act/eu_conformity_pack_test.py` | Tests for assembly + export |
| `runtime/compliance/eu_ai_act/eu_conformity_pack_exporter.py` | Export logic (JSON/PDF/ZIP) |

### 11.2 Module Modifications

| File | Change |
|------|--------|
| `runtime/compliance/eu_ai_act/__init__.py` | Export `EUConformityPack`, `EUConformityPackGenerator`, `CEMarkingAttestation`, `EUDeclarationOfConformity`, `EUDatabaseRegistration`, `QMSReference` |
| `runtime/compliance/eu_ai_act/art14_operator_surface.py` | Already exists (WQ-UNI-208); verify `art14_*` event types are stable for binding |
| `runtime/state/immutable_event_log.py` | No change; Art-12 binding already done (WQ-UNI-207) |

### 11.3 Entry Point for Conformity Pack Assembly

New endpoint / function: `runtime/compliance/eu_ai_act/eu_conformity_pack_generator.py::assemble_pack()`. This is the primary API surface for WQ-UNI-209.

---

## 12. Engineering Handoff Packet

### 12.1 signal

`implementation`

### 12.2 primary_owner

`Engineering`

### 12.3 supporting_roles

`Distribution Packager`

### 12.4 task_goal

Implement the Art. 16-29 conformity pack assembly engine: schema, generator, export, CE marking attestation, EU declaration template, EU database registration payload. WQ-UNI-208 dependency must be checked before finalizing Art-14 binding.

### 12.5 inputs

- `runtime/compliance/eu_ai_act/art9_risk_management.py` (WQ-UNI-206, closed)
- `runtime/compliance/eu_ai_act/art11_technical_documentation.py` (WQ-UNI-087, Art-11)
- `runtime/compliance/eu_ai_act/art14_operator_surface.py` (WQ-UNI-208, in progress — verify contract)
- `runtime/compliance/eu_ai_act/annex_iii.py` (WQ-UNI-205, closed)
- `runtime/compliance/eu_ai_act/art12_binding.py` (WQ-UNI-207, closed — already in runtime)
- `runtime/compliance/brazil/anpd_package_generator.py` (analog pattern)
- `runtime/compliance/brazil/anpd_package_schema.py` (schema pattern)

### 12.6 constraints

1. OBEXGATE assembles, customer signs — declarations carry customer attestation, not OBEXGATE
2. CE marking attestation is evidence input to customer CE marking decision; OBEXGATE does NOT affix CE marking
3. All timestamps ISO8601 UTC; all hashes SHA-256; all signatures Ed25519
4. No internal-only fields in exported pack
5. Export in JSON, PDF, and ZIP bundle formats
6. Validity period: 12 months default (configurable)
7. `obexgate_build_hash` must wire to WQ-UNI-196 runpack integrity hash
8. Art-14 binding reads `art14_*` events from `ImmutableEventLog`; verify WQ-UNI-208 event schema before finalizing

### 12.7 stop_condition

- All schema files implemented and importable
- `EUConformityPackGenerator.assemble_pack()` returns a valid `EUConformityPack`
- `CEMarkingAttestation` generated and hash-verifiable against pack
- `EUDeclarationOfConformity` template generated with all required fields
- `EUDatabaseRegistration` payload generated in EU AI Office API format
- Export formats (JSON, PDF, ZIP) produce readable output
- Tests pass for assembly and export

### 12.8 handoff_to

`Engineering`

### 12.9 Flag for WQ-UNI-208

**Engineering must verify:** The `art14_*` event types emitted by `OperatorSurfaceService` (WQ-UNI-208) match the event type names expected by the Art-14 binding in `EUConformityPackGenerator`. If WQ-UNI-208 uses different event type names or adds/removes fields, the binding must be updated. Flag any schema deviation to the Architect before closing WQ-UNI-208.

---

## 13. Distribution Packager Handoff

### 13.1 signal

`distribution_prep`

### 13.2 primary_owner

`Distribution Packager`

### 13.3 supporting_roles

none

### 13.4 task_goal

Ensure the EU conformity pack generator (WQ-UNI-209) is included in the OBEXGATE runpack distribution. Coordinate `obexgate_build_hash` with WQ-UNI-196 runpack integrity.

### 13.5 inputs

- `runtime/compliance/eu_ai_act/eu_conformity_pack_generator.py` (new, this ticket)
- `distributions/runpack_integrity/manifest.py` (WQ-UNI-196)
- `distributions/build_runpacks.py`

### 13.6 constraints

1. The runpack manifest must include `runtime/compliance/eu_ai_act/eu_conformity_pack_generator.py` and its schema dependencies
2. The runpack build hash (WQ-UNI-196) must be available to `CEMarkingAttestation.obexgate_build_hash`
3. No new runpack entry points required — the generator is called programmatically from existing OBEXGATE entry points

### 13.7 stop_condition

- Runpack manifest includes all WQ-UNI-209 new files
- Runpack build hash is wired into OBEXGATE runtime environment
- `obexgate_build_hash` in `CEMarkingAttestation` matches the runpack integrity hash

### 13.8 handoff_to

`Distribution Packager`

---

## 14. Success Criteria Checklist

- [x] 1. Art 16-29 deliverable catalog enumerated with producer mapping
- [x] 2. Conformity pack assembly engine design (analog to ANPD package)
- [x] 3. EU declaration of conformity template generated
- [x] 4. CE marking attestation captures version + date + conformity-pack hash
- [x] 5. EU database registration payload generated in required format
- [x] 6. Engineering + Distribution Packager handoff packet ready
- [x] WQ-UNI-208 dependency flagged (Art-14 contract verification required)
- [x] WQ-UNI-196 coordination point documented

---

## 15. Verdict and Handoff

**Verdict: FEASIBLE**

All required inputs (WQ-UNI-205, WQ-UNI-206, WQ-UNI-207) are closed. The ANPD package generator provides a proven, production-ready pattern. Engineering implements the assembly engine and schema. Distribution Packager coordinates for runpack inclusion.

**Handoff to:** Engineering

Engineering proceeds with implementation per the handoff packet above. WQ-UNI-208 contract verification is a prerequisite before Art-14 binding is finalized.

**Product Steward:** No further routing needed from this signal. WQ-UNI-209 closes to Engineering for implementation.