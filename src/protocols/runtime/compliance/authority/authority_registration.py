"""
Authority Registration — WQ-UNI-3059.

Registers at least one ``RuleAuthority`` per existing compliance module.
Called at startup to ensure all modules have registered authorities.

Each authority declaration links a compliance module to its originating
regulation, jurisdiction, and authority document.

Usage:
    from src.protocols.runtime.compliance.authority.authority_registration import (
        register_all_authorities,
    )
    register_all_authorities(registry)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.protocols.runtime.compliance.authority.schema import RuleAuthority

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.authority.registry import AuthorityRegistry


# ---------------------------------------------------------------------------
# Authority declarations per compliance module
# ---------------------------------------------------------------------------
#
# Each entry maps a compliance module name to one or more RuleAuthority
# declarations. Every module MUST have at least one authority.
#
# Fields:
#   rule_id            — Unique rule identifier for this module
#   authority_id       — Short authority code
#   authority_document — URL or document reference for the regulation
#   jurisdiction       — Jurisdiction code
#   signature          — Placeholder signature for startup registration
#                        (in-production signatures come via inject_rule API)
# ---------------------------------------------------------------------------

_AUTHORITY_DECLARATIONS: dict[str, list[RuleAuthority]] = {
    # ---- Primary jurisdictional modules ----
    "eu_ai_act": [
        RuleAuthority(
            rule_id="eu-ai-act",
            authority_id="EU-AI-ACT",
            authority_document=(
                "https://eur-lex.europa.eu/eli/reg/2024/1689"
            ),
            jurisdiction="EU",
            signature="system://eu-ai-act/startup-v1",
        ),
    ],
    "gdpr": [
        RuleAuthority(
            rule_id="gdpr",
            authority_id="GDPR",
            authority_document=(
                "https://eur-lex.europa.eu/eli/reg/2016/679"
            ),
            jurisdiction="EU",
            signature="system://gdpr/startup-v1",
        ),
    ],
    "lgpd": [
        RuleAuthority(
            rule_id="lgpd",
            authority_id="LGPD",
            authority_document=(
                "https://www.planalto.gov.br/ccivil_03/_ato2015-2018/"
                "2018/lei/L13709.htm"
            ),
            jurisdiction="BR",
            signature="system://lgpd/startup-v1",
        ),
    ],
    "uk": [
        RuleAuthority(
            rule_id="uk-ai-regulatory",
            authority_id="UK-AI",
            authority_document=(
                "https://www.gov.uk/government/publications/"
                "ai-regulation-pro-innovation-approach"
            ),
            jurisdiction="UK",
            signature="system://uk/startup-v1",
        ),
    ],
    "brazil": [
        RuleAuthority(
            rule_id="brazil-ai",
            authority_id="BR-AI",
            authority_document=(
                "https://www.planalto.gov.br/ccivil_03/" "_Ato2023-2026/2024/Lei/L14963.htm"
            ),
            jurisdiction="BR",
            signature="system://brazil/startup-v1",
        ),
    ],
    "canada": [
        RuleAuthority(
            rule_id="canada-ai",
            authority_id="CA-AI",
            authority_document=(
                "https://www.parl.ca/DocumentViewer/en/44-1/bill/C-27/"
                "third-reading"
            ),
            jurisdiction="CA",
            signature="system://canada/startup-v1",
        ),
    ],
    "australia": [
        RuleAuthority(
            rule_id="australia-ai-ethics",
            authority_id="AU-AI-ETHICS",
            authority_document=(
                "https://www.industry.gov.au/publications/"
                "australias-artificial-intelligence-ethics-framework"
            ),
            jurisdiction="AU",
            signature="system://australia/startup-v1",
        ),
    ],
    "singapore": [
        RuleAuthority(
            rule_id="singapore-ai-governance",
            authority_id="SG-AI-GOV",
            authority_document=(
                "https://www.pdpc.gov.sg/help-and-resources/"
                "2020/01/model-ai-governance-framework"
            ),
            jurisdiction="SG",
            signature="system://singapore/startup-v1",
        ),
    ],

    # ---- US sectoral modules ----
    "us_financial": [
        RuleAuthority(
            rule_id="us-financial",
            authority_id="US-FINANCIAL",
            authority_document=(
                "https://www.ecfr.gov/current/title-12"
            ),
            jurisdiction="US",
            signature="system://us-financial/startup-v1",
        ),
    ],
    "sec_reg_sci": [
        RuleAuthority(
            rule_id="sec-reg-sci",
            authority_id="SEC-REG-SCI",
            authority_document=(
                "https://www.ecfr.gov/current/title-17/"
                "chapter-II/part-242"
            ),
            jurisdiction="US",
            signature="system://sec-reg-sci/startup-v1",
        ),
    ],
    "ftc": [
        RuleAuthority(
            rule_id="ftc-ai",
            authority_id="FTC-AI",
            authority_document=(
                "https://www.ftc.gov/policy/statutes/"
                "federal-trade-commission-act"
            ),
            jurisdiction="US",
            signature="system://ftc/startup-v1",
        ),
    ],
    "fda": [
        RuleAuthority(
            rule_id="fda-ai-ml",
            authority_id="FDA-AI-ML",
            authority_document=(
                "https://www.fda.gov/medical-devices/"
                "software-medical-device-samd/"
                "artificial-intelligence-and-machine-learning-aiml-enabled-medical-devices"
            ),
            jurisdiction="US",
            signature="system://fda/startup-v1",
        ),
    ],

    # ---- EU sectoral modules ----
    "eidas": [
        RuleAuthority(
            rule_id="eidas",
            authority_id="EIDAS",
            authority_document=(
                "https://eur-lex.europa.eu/eli/reg/2014/910"
            ),
            jurisdiction="EU",
            signature="system://eidas/startup-v1",
        ),
    ],
    "dora": [
        RuleAuthority(
            rule_id="dora",
            authority_id="DORA",
            authority_document=(
                "https://eur-lex.europa.eu/eli/reg/2022/2554"
            ),
            jurisdiction="EU",
            signature="system://dora/startup-v1",
        ),
    ],
    "nis2": [
        RuleAuthority(
            rule_id="nis2",
            authority_id="NIS2",
            authority_document=(
                "https://eur-lex.europa.eu/eli/dir/2022/2555"
            ),
            jurisdiction="EU",
            signature="system://nis2/startup-v1",
        ),
    ],

    # ---- International standards ----
    "iso_42001": [
        RuleAuthority(
            rule_id="iso-42001",
            authority_id="ISO-42001",
            authority_document=(
                "https://www.iso.org/standard/81230.html"
            ),
            jurisdiction="GLOBAL",
            signature="system://iso-42001/startup-v1",
        ),
    ],
    "soc2": [
        RuleAuthority(
            rule_id="soc2",
            authority_id="SOC2",
            authority_document=(
                "https://www.aicpa-cima.com/topic/"
                "audit-assurance/audit-and-assurance-guidance/"
                "soc-2-reporting-on-controls-at-a-service-organization"
            ),
            jurisdiction="GLOBAL",
            signature="system://soc2/startup-v1",
        ),
    ],
    "supply_chain": [
        RuleAuthority(
            rule_id="supply-chain",
            authority_id="SUPPLY-CHAIN",
            authority_document=(
                "https://www.govinfo.gov/content/pkg/"
                "PLAW-117publ58/pdf/PLAW-117publ58.pdf"
            ),
            jurisdiction="US",
            signature="system://supply-chain/startup-v1",
        ),
    ],

    # ---- Frameworks (internal control mappings) ----
    "frameworks/gdpr": [
        RuleAuthority(
            rule_id="framework-gdpr",
            authority_id="FRAMEWORK-GDPR",
            authority_document=(
                "https://eur-lex.europa.eu/eli/reg/2016/679"
            ),
            jurisdiction="EU",
            signature="system://framework-gdpr/startup-v1",
        ),
    ],
    "frameworks/ccpa": [
        RuleAuthority(
            rule_id="framework-ccpa",
            authority_id="FRAMEWORK-CCPA",
            authority_document=(
                "https://leginfo.legislature.ca.gov/faces/"
                "billTextClient.xhtml?bill_id=201720180AB375"
            ),
            jurisdiction="US-CA",
            signature="system://framework-ccpa/startup-v1",
        ),
    ],
    "frameworks/hipaa": [
        RuleAuthority(
            rule_id="framework-hipaa",
            authority_id="FRAMEWORK-HIPAA",
            authority_document=(
                "https://www.govinfo.gov/content/pkg/"
                "PLAW-104publ191/pdf/PLAW-104publ191.pdf"
            ),
            jurisdiction="US",
            signature="system://framework-hipaa/startup-v1",
        ),
    ],
    "frameworks/iso_27001": [
        RuleAuthority(
            rule_id="framework-iso27001",
            authority_id="FRAMEWORK-ISO27001",
            authority_document=(
                "https://www.iso.org/standard/27001"
            ),
            jurisdiction="GLOBAL",
            signature="system://framework-iso27001/startup-v1",
        ),
    ],
    "frameworks/nist_csf": [
        RuleAuthority(
            rule_id="framework-nist-csf",
            authority_id="FRAMEWORK-NIST-CSF",
            authority_document=(
                "https://www.nist.gov/cyberframework"
            ),
            jurisdiction="US",
            signature="system://framework-nist-csf/startup-v1",
        ),
    ],
    "frameworks/pci_dss": [
        RuleAuthority(
            rule_id="framework-pci-dss",
            authority_id="FRAMEWORK-PCI-DSS",
            authority_document=(
                "https://www.pcisecuritystandards.org/"
                "document_library/"
            ),
            jurisdiction="GLOBAL",
            signature="system://framework-pci-dss/startup-v1",
        ),
    ],
    "frameworks/cmmc": [
        RuleAuthority(
            rule_id="framework-cmmc",
            authority_id="FRAMEWORK-CMMC",
            authority_document=(
                "https://www.acq.osd.mil/cmmc/"
            ),
            jurisdiction="US",
            signature="system://framework-cmmc/startup-v1",
        ),
    ],
    "frameworks/nydfs": [
        RuleAuthority(
            rule_id="framework-nydfs",
            authority_id="FRAMEWORK-NYDFS",
            authority_document=(
                "https://www.dfs.ny.gov/industry_guidance/"
                "cybersecurity_regulations"
            ),
            jurisdiction="US-NY",
            signature="system://framework-nydfs/startup-v1",
        ),
    ],
    "frameworks/fedramp": [
        RuleAuthority(
            rule_id="framework-fedramp",
            authority_id="FRAMEWORK-FEDRAMP",
            authority_document=(
                "https://www.fedramp.gov/"
            ),
            jurisdiction="US",
            signature="system://framework-fedramp/startup-v1",
        ),
    ],
    "frameworks/nerc_cip": [
        RuleAuthority(
            rule_id="framework-nerc-cip",
            authority_id="FRAMEWORK-NERC-CIP",
            authority_document=(
                "https://www.nerc.com/pa/Stand/"
                "Pages/CIPStandards.aspx"
            ),
            jurisdiction="US",
            signature="system://framework-nerc-cip/startup-v1",
        ),
    ],
    "frameworks/csa_star": [
        RuleAuthority(
            rule_id="framework-csa-star",
            authority_id="FRAMEWORK-CSA-STAR",
            authority_document=(
                "https://cloudsecurityalliance.org/star/"
            ),
            jurisdiction="GLOBAL",
            signature="system://framework-csa-star/startup-v1",
        ),
    ],

    # ---- Internal governance modules ----
    "iso_27001": [
        RuleAuthority(
            rule_id="sr-11-7",
            authority_id="SR-11-7",
            authority_document=(
                "https://www.federalreserve.gov/supervisionreg/"
                "srletters/sr1107.htm"
            ),
            jurisdiction="US",
            signature="system://sr-11-7/startup-v1",
        ),
    ],
    "sr_11_7": [
        RuleAuthority(
            rule_id="sr-11-7-model-risk",
            authority_id="SR-11-7",
            authority_document=(
                "https://www.federalreserve.gov/supervisionreg/"
                "srletters/sr1107.htm"
            ),
            jurisdiction="US",
            signature="system://sr-11-7/startup-v1",
        ),
    ],
    "risk_mgmt": [
        RuleAuthority(
            rule_id="risk-management",
            authority_id="RISK-MGMT",
            authority_document=(
                "https://www.iso.org/standard/65694.html"
            ),
            jurisdiction="GLOBAL",
            signature="system://risk-mgmt/startup-v1",
        ),
    ],
    "privacy_governance": [
        RuleAuthority(
            rule_id="privacy-governance",
            authority_id="PRIVACY-GOV",
            authority_document=(
                "https://www.iso.org/standard/76128.html"
            ),
            jurisdiction="GLOBAL",
            signature="system://privacy-governance/startup-v1",
        ),
    ],
    "security_training": [
        RuleAuthority(
            rule_id="security-training",
            authority_id="SEC-TRAINING",
            authority_document=(
                "https://csrc.nist.gov/publications/detail/sp/800-50/"
                "rev-1/final"
            ),
            jurisdiction="GLOBAL",
            signature="system://security-training/startup-v1",
        ),
    ],
    "incident_response": [
        RuleAuthority(
            rule_id="incident-response",
            authority_id="INCIDENT-RESP",
            authority_document=(
                "https://csrc.nist.gov/publications/detail/sp/800-61/"
                "rev-2/final"
            ),
            jurisdiction="GLOBAL",
            signature="system://incident-response/startup-v1",
        ),
    ],
    "vendor_risk": [
        RuleAuthority(
            rule_id="vendor-risk",
            authority_id="VENDOR-RISK",
            authority_document=(
                "https://csrc.nist.gov/publications/detail/sp/800-53/"
                "rev-5/final"
            ),
            jurisdiction="GLOBAL",
            signature="system://vendor-risk/startup-v1",
        ),
    ],
    "secure_disposal": [
        RuleAuthority(
            rule_id="secure-disposal",
            authority_id="SECURE-DISPOSAL",
            authority_document=(
                "https://csrc.nist.gov/publications/detail/sp/800-88/"
                "rev-1/final"
            ),
            jurisdiction="GLOBAL",
            signature="system://secure-disposal/startup-v1",
        ),
    ],
    "availability": [
        RuleAuthority(
            rule_id="availability",
            authority_id="AVAILABILITY",
            authority_document=(
                "https://csrc.nist.gov/publications/detail/sp/800-34/"
                "rev-1/final"
            ),
            jurisdiction="GLOBAL",
            signature="system://availability/startup-v1",
        ),
    ],
    "log_retention": [
        RuleAuthority(
            rule_id="log-retention",
            authority_id="LOG-RETENTION",
            authority_document=(
                "https://csrc.nist.gov/publications/detail/sp/800-92/final"
            ),
            jurisdiction="GLOBAL",
            signature="system://log-retention/startup-v1",
        ),
    ],
    "global_standards": [
        RuleAuthority(
            rule_id="global-standards",
            authority_id="GLOBAL-STANDARDS",
            authority_document=(
                "https://www.iso.org/standard/79688.html"
            ),
            jurisdiction="GLOBAL",
            signature="system://global-standards/startup-v1",
        ),
    ],
    "financial": [
        RuleAuthority(
            rule_id="financial-compliance",
            authority_id="FINANCIAL-COMP",
            authority_document=(
                "https://www.federalreserve.gov/supervisionreg/"
                "basel/basel.htm"
            ),
            jurisdiction="GLOBAL",
            signature="system://financial/startup-v1",
        ),
    ],
    "training_gating": [
        RuleAuthority(
            rule_id="training-gating",
            authority_id="TRAINING-GATE",
            authority_document=(
                "https://csrc.nist.gov/publications/detail/sp/800-50/"
                "rev-1/final"
            ),
            jurisdiction="GLOBAL",
            signature="system://training-gating/startup-v1",
        ),
    ],
    "onc": [
        RuleAuthority(
            rule_id="onc-hti-1",
            authority_id="ONC-HTI-1",
            authority_document=(
                "https://www.healthit.gov/topic/"
                "information-blocking"
            ),
            jurisdiction="US",
            signature="system://onc/startup-v1",
        ),
    ],
    "nist": [
        RuleAuthority(
            rule_id="nist-ai-rmf",
            authority_id="NIST-AI-RMF",
            authority_document=(
                "https://www.nist.gov/artificial-intelligence/"
                "executive-order-safe-secure-and-trustworthy-artificial-intelligence"
            ),
            jurisdiction="US",
            signature="system://nist/startup-v1",
        ),
    ],
}

# ---------------------------------------------------------------------------
# Registration function — call at startup
# ---------------------------------------------------------------------------


def register_all_authorities(registry: "AuthorityRegistry") -> int:
    """Register all compliance module authority declarations.

    Parameters
    ----------
    registry:
        The AuthorityRegistry instance to register against.

    Returns
    -------
    int:
        Number of authorities registered.
    """
    count = 0
    for module_name, authorities in _AUTHORITY_DECLARATIONS.items():
        for authority in authorities:
            registry.register(module_name, authority)
            count += 1
    return count
