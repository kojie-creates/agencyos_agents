"""
GDPR Art 20 Export Formats — WQ-UNI-401.

JSON (primary) and XML (secondary) export format generation with field mapping parity.

JSON Schema: https://schema.innerlight.ai/gdpr/art20/v1.json

Field mapping table (JSON → XML):

| JSON Path | XML Element | Type |
|-----------|-------------|------|
| export_metadata.request_id | ExportMetadata/RequestId | text |
| export_metadata.export_timestamp | ExportMetadata/ExportTimestamp | text |
| export_metadata.controller_identity.name | ExportMetadata/Controller/Name | text |
| export_metadata.subject_pseudonym | ExportMetadata/SubjectPseudonym | text |
| legal_basis_verification.basis | LegalBasis/Type | text |
| data_categories[].category_name | DataCategories/Category/@name | attribute |
| data_categories[].fields | Category/Field | text (repeatable) |
| data_categories[].values | Category/Values/Value | text (repeatable) |
| exclusion_log[].exclusion_type | ExclusionLog/Exclusion/@type | attribute |
| exclusion_log[].excluded_record_count | ExclusionLog/Exclusion/RecordCount | text |
| export_digest | ExportDigest | text |
| attestation.signature | Attestation/Signature | text |

Constraints:
  - Both formats generated in parallel
  - Field mapping parity verified by automated test
  - SHA-256 digest computed over export file bytes

Regulatory basis: GDPR Art 20(1)-(3)
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from src.protocols.runtime.compliance.gdpr.art20.schema import (
    ControllerIdentity,
    DataCategory,
    ExclusionRecord,
    ExclusionType,
    ExportFormat,
    PortabilityRequest,
)


# XML namespace
XML_NAMESPACE = "https://schema.innerlight.ai/gdpr/art20/v1"
XML_NAMESPACE_PREFIX = "ns"


# ---------------------------------------------------------------------------
# Digest Computation
# ---------------------------------------------------------------------------

def compute_export_digest(content: bytes) -> str:
    """
    Compute SHA-256 digest of export content.

    Parameters
    ----------
    content: Raw bytes of the export file.

    Returns
    -------
    SHA-256 hex digest (64 characters).
    """
    return hashlib.sha256(content).hexdigest()


def verify_digest(content: bytes, expected_digest: str) -> bool:
    """
    Verify that content matches the expected SHA-256 digest.

    Parameters
    ----------
    content: Raw bytes of the export file.
    expected_digest: Expected SHA-256 hex digest.

    Returns
    -------
    True if digest matches, False otherwise.
    """
    actual_digest = compute_export_digest(content)
    return actual_digest == expected_digest


# ---------------------------------------------------------------------------
# JSON Export
# ---------------------------------------------------------------------------

def generate_json_export(
    request: PortabilityRequest,
    included_data: List[dict],
    exclusion_log: List[ExclusionRecord],
    controller_identity: ControllerIdentity,
    export_digest: str,
    signature: str,
) -> str:
    """
    Generate JSON export for Art 20 portability request.

    Parameters
    ----------
    request: The PortabilityRequest being exported.
    included_data: List of data records that passed exclusion filter.
    exclusion_log: List of exclusion records (for audit).
    controller_identity: Controller information.
    export_digest: SHA-256 digest of the export.
    signature: HMAC-SHA256 attestation signature.

    Returns
    -------
    JSON string conforming to https://schema.innerlight.ai/gdpr/art20/v1.json
    """
    now = datetime.now(timezone.utc).isoformat()

    # Group included data by category
    categories: dict[str, dict] = {}
    for record in included_data:
        cat = record.get("category", "unknown")
        if cat not in categories:
            categories[cat] = {
                "category_name": cat,
                "fields": [],
                "values": [],
                "source_system": record.get("source_system", "unknown"),
                "last_updated": record.get("last_updated", now),
            }
        # Add fields and values (deduplicated)
        fields = record.get("fields", {})
        for field_name, field_value in fields.items():
            if field_name not in categories[cat]["fields"]:
                categories[cat]["fields"].append(field_name)
            categories[cat]["values"].append(field_value)

    # Build exclusion log (counts only, no content)
    exclusion_summary: dict[str, dict] = {}
    for ex in exclusion_log:
        key = f"{ex.exclusion_type.value}_{ex.legal_basis}"
        if key not in exclusion_summary:
            exclusion_summary[key] = {
                "exclusion_type": ex.exclusion_type.value,
                "legal_basis": ex.legal_basis,
                "obligation_reference": ex.obligation_reference,
                "excluded_record_count": 0,
            }
        exclusion_summary[key]["excluded_record_count"] += 1

    # Build consent/contract reference
    basis_ref = None
    if request.processing_basis.value == "consent":
        basis_ref = request.consent_record_ref
    elif request.processing_basis.value == "contract":
        basis_ref = request.contract_record_ref

    export = {
        "$schema": "https://schema.innerlight.ai/gdpr/art20/v1.json",
        "schema_version": "1.0",
        "export_metadata": {
            "request_id": str(request.request_id),
            "export_timestamp": now,
            "controller_identity": {
                "name": controller_identity.name,
                "contact": controller_identity.contact,
                "registration_number": controller_identity.registration_number,
            },
            "subject_pseudonym": request.subject_id,
            "schema_version": "1.0",
        },
        "legal_basis_verification": {
            "basis": request.processing_basis.value,
            "consent_record_ref": request.consent_record_ref,
            "contract_record_ref": request.contract_record_ref,
            "automated_processing_confirmed": True,
        },
        "data_categories": list(categories.values()),
        "exclusion_log": list(exclusion_summary.values()),
        "export_digest": export_digest,
        "attestation": {
            "signed_at": now,
            "attestation_method": "HMAC",
            "signature": signature,
        },
    }

    return json.dumps(export, indent=2, default=str)


# ---------------------------------------------------------------------------
# XML Export
# ---------------------------------------------------------------------------

def generate_xml_export(
    request: PortabilityRequest,
    included_data: List[dict],
    exclusion_log: List[ExclusionRecord],
    controller_identity: ControllerIdentity,
    export_digest: str,
    signature: str,
) -> str:
    """
    Generate XML export for Art 20 portability request.

    Mapped from JSON export per field mapping table.
    Must maintain field mapping parity with JSON export.

    Parameters
    ----------
    request: The PortabilityRequest being exported.
    included_data: List of data records that passed exclusion filter.
    exclusion_log: List of exclusion records (for audit).
    controller_identity: Controller information.
    export_digest: SHA-256 digest of the export.
    signature: HMAC-SHA256 attestation signature.

    Returns
    -------
    XML string conforming to GDPR Art 20 export schema.
    """
    import xml.etree.ElementTree as ET

    now = datetime.now(timezone.utc).isoformat()

    # Build the XML tree
    root = ET.Element(f"{{{XML_NAMESPACE}}}GDPRArt20Export")

    # export_metadata
    export_metadata = ET.SubElement(root, f"{{{XML_NAMESPACE}}}ExportMetadata")
    ET.SubElement(export_metadata, f"{{{XML_NAMESPACE}}}RequestId").text = str(request.request_id)
    ET.SubElement(export_metadata, f"{{{XML_NAMESPACE}}}ExportTimestamp").text = now

    controller_elem = ET.SubElement(export_metadata, f"{{{XML_NAMESPACE}}}Controller")
    ET.SubElement(controller_elem, f"{{{XML_NAMESPACE}}}Name").text = controller_identity.name
    ET.SubElement(controller_elem, f"{{{XML_NAMESPACE}}}Contact").text = controller_identity.contact
    if controller_identity.registration_number:
        ET.SubElement(controller_elem, f"{{{XML_NAMESPACE}}}RegistrationNumber").text = (
            controller_identity.registration_number
        )

    ET.SubElement(export_metadata, f"{{{XML_NAMESPACE}}}SubjectPseudonym").text = request.subject_id

    # legal_basis_verification
    legal_basis_elem = ET.SubElement(root, f"{{{XML_NAMESPACE}}}LegalBasis")
    ET.SubElement(legal_basis_elem, f"{{{XML_NAMESPACE}}}Type").text = request.processing_basis.value
    if request.consent_record_ref:
        ET.SubElement(legal_basis_elem, f"{{{XML_NAMESPACE}}}ConsentRecordRef").text = request.consent_record_ref
    if request.contract_record_ref:
        ET.SubElement(legal_basis_elem, f"{{{XML_NAMESPACE}}}ContractRecordRef").text = request.contract_record_ref
    ET.SubElement(legal_basis_elem, f"{{{XML_NAMESPACE}}}AutomatedProcessingConfirmed").text = "true"

    # data_categories
    data_categories = ET.SubElement(root, f"{{{XML_NAMESPACE}}}DataCategories")

    # Group included data by category
    categories: dict[str, dict] = {}
    for record in included_data:
        cat = record.get("category", "unknown")
        if cat not in categories:
            categories[cat] = {
                "category_name": cat,
                "fields": [],
                "values": [],
                "source_system": record.get("source_system", "unknown"),
                "last_updated": record.get("last_updated", now),
            }
        fields = record.get("fields", {})
        for field_name, field_value in fields.items():
            if field_name not in categories[cat]["fields"]:
                categories[cat]["fields"].append(field_name)
            categories[cat]["values"].append(field_value)

    for cat_data in categories.values():
        category_elem = ET.SubElement(data_categories, f"{{{XML_NAMESPACE}}}Category")
        category_elem.set("name", cat_data["category_name"])

        for field_name in cat_data["fields"]:
            ET.SubElement(category_elem, f"{{{XML_NAMESPACE}}}Field").text = field_name

        values_elem = ET.SubElement(category_elem, f"{{{XML_NAMESPACE}}}Values")
        for value in cat_data["values"]:
            ET.SubElement(values_elem, f"{{{XML_NAMESPACE}}}Value").text = str(value)

        ET.SubElement(category_elem, f"{{{XML_NAMESPACE}}}SourceSystem").text = cat_data["source_system"]
        ET.SubElement(category_elem, f"{{{XML_NAMESPACE}}}LastUpdated").text = cat_data["last_updated"]

    # exclusion_log
    exclusion_log_elem = ET.SubElement(root, f"{{{XML_NAMESPACE}}}ExclusionLog")

    # Build exclusion summary (counts)
    exclusion_summary: dict[str, dict] = {}
    for ex in exclusion_log:
        key = f"{ex.exclusion_type.value}_{ex.legal_basis}"
        if key not in exclusion_summary:
            exclusion_summary[key] = {
                "exclusion_type": ex.exclusion_type.value,
                "legal_basis": ex.legal_basis,
                "obligation_reference": ex.obligation_reference,
                "excluded_record_count": 0,
            }
        exclusion_summary[key]["excluded_record_count"] += 1

    for ex_summary in exclusion_summary.values():
        exclusion_elem = ET.SubElement(exclusion_log_elem, f"{{{XML_NAMESPACE}}}Exclusion")
        exclusion_elem.set("type", ex_summary["exclusion_type"])
        ET.SubElement(exclusion_elem, f"{{{XML_NAMESPACE}}}RecordCount").text = str(
            ex_summary["excluded_record_count"]
        )
        ET.SubElement(exclusion_elem, f"{{{XML_NAMESPACE}}}LegalBasis").text = ex_summary["legal_basis"]
        if ex_summary["obligation_reference"]:
            ET.SubElement(exclusion_elem, f"{{{XML_NAMESPACE}}}ObligationReference").text = (
                ex_summary["obligation_reference"]
            )

    # export_digest
    ET.SubElement(root, f"{{{XML_NAMESPACE}}}ExportDigest").text = export_digest

    # attestation
    attestation_elem = ET.SubElement(root, f"{{{XML_NAMESPACE}}}Attestation")
    ET.SubElement(attestation_elem, f"{{{XML_NAMESPACE}}}SignedAt").text = now
    ET.SubElement(attestation_elem, f"{{{XML_NAMESPACE}}}AttestationMethod").text = "HMAC"
    ET.SubElement(attestation_elem, f"{{{XML_NAMESPACE}}}Signature").text = signature

    # Convert to string with XML declaration
    tree = ET.ElementTree(root)
    xml_str = ET.tostring(root, encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_str


# ---------------------------------------------------------------------------
# Field Mapping Parity Verification
# ---------------------------------------------------------------------------

def verify_field_mapping_parity(
    json_export: str,
    xml_export: str,
    request_id: uuid.UUID,
) -> bool:
    """
    Verify that JSON and XML exports have identical data (field mapping parity).

    This automated test checks that all critical fields match between the two formats:
      - request_id
      - subject_pseudonym
      - processing_basis (legal basis type)
      - exclusion_log counts
      - export_digest
      - attestation signature

    Parameters
    ----------
    json_export: JSON export string.
    xml_export: XML export string.
    request_id: Request identifier for error reporting.

    Returns
    -------
    True if parity is verified, False otherwise.
    """
    import xml.etree.ElementTree as ET

    try:
        # Parse JSON
        json_data = json.loads(json_export)

        # Parse XML
        xml_root = ET.fromstring(xml_export)
        ns = {"ns": XML_NAMESPACE}

        # Check 1: request_id matches
        json_request_id = json_data.get("export_metadata", {}).get("request_id", "")
        xml_request_id = xml_root.find(".//ns:ExportMetadata/ns:RequestId", ns)
        xml_request_id_text = xml_request_id.text if xml_request_id is not None else ""
        if json_request_id != xml_request_id_text:
            return False

        # Check 2: subject_pseudonym matches
        json_subject = json_data.get("export_metadata", {}).get("subject_pseudonym", "")
        xml_subject = xml_root.find(".//ns:ExportMetadata/ns:SubjectPseudonym", ns)
        xml_subject_text = xml_subject.text if xml_subject is not None else ""
        if json_subject != xml_subject_text:
            return False

        # Check 3: legal_basis type matches
        json_basis = json_data.get("legal_basis_verification", {}).get("basis", "")
        xml_basis = xml_root.find(".//ns:LegalBasis/ns:Type", ns)
        xml_basis_text = xml_basis.text if xml_basis is not None else ""
        if json_basis != xml_basis_text:
            return False

        # Check 4: export_digest matches
        json_digest = json_data.get("export_digest", "")
        xml_digest = xml_root.find(".//ns:ExportDigest", ns)
        xml_digest_text = xml_digest.text if xml_digest is not None else ""
        if json_digest != xml_digest_text:
            return False

        # Check 5: attestation signature matches
        json_sig = json_data.get("attestation", {}).get("signature", "")
        xml_sig = xml_root.find(".//ns:Attestation/ns:Signature", ns)
        xml_sig_text = xml_sig.text if xml_sig is not None else ""
        if json_sig != xml_sig_text:
            return False

        # Check 6: exclusion_log counts match
        json_exclusions = json_data.get("exclusion_log", [])
        xml_exclusions = xml_root.findall(".//ns:ExclusionLog/ns:Exclusion", ns)

        if len(json_exclusions) != len(xml_exclusions):
            return False

        # Build XML exclusion lookup by type
        xml_excl_by_type: dict[str, int] = {}
        for xml_ex in xml_exclusions:
            ex_type = xml_ex.attrib.get("type", "")
            count_elem = xml_ex.find("ns:RecordCount", ns)
            count = int(count_elem.text) if count_elem is not None and count_elem.text else 0
            xml_excl_by_type[ex_type] = xml_excl_by_type.get(ex_type, 0) + count

        for json_ex in json_exclusions:
            ex_type = json_ex.get("exclusion_type", "")
            count = json_ex.get("excluded_record_count", 0)
            if xml_excl_by_type.get(ex_type, 0) != count:
                return False

        # Check 7: data_categories counts match
        json_cats = json_data.get("data_categories", [])
        xml_cats = xml_root.findall(".//ns:DataCategories/ns:Category", ns)
        if len(json_cats) != len(xml_cats):
            return False

        # Check category names match
        json_cat_names = sorted([c.get("category_name", "") for c in json_cats])
        xml_cat_names = sorted([c.attrib.get("name", "") for c in xml_cats])
        if json_cat_names != xml_cat_names:
            return False

        return True

    except (json.JSONDecodeError, ET.ParseError, KeyError, ValueError, TypeError):
        # Any parsing/structure error means parity check fails
        return False
