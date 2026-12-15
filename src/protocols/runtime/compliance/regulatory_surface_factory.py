"""
WQ-UNI-448 — Regulatory Surface Factory.

Provides build_regulatory_surface() which instantiates all compliance engines
that are registered in compliance_violation_mapper.py but previously lacked a
non-test call site. Each engine receives a shared ControlViolationWriter backed
by the caller-supplied ImmutableEventLog, satisfying the wiring rule:
"Implemented" = wired to a control-violation emitter.

Group A engines (WQ-UNI-448, initial):
  EU AI Act Art 52  — Art52TransparencyEngine       (WQ-UNI-440)
  EU AI Act GPAI    — GPAIGovernanceEngine           (WQ-UNI-441)
  eIDAS Digital ID  — DigitalIdentityEngine          (WQ-UNI-442)
  eIDAS Qual. Sigs  — QualifiedSignatureEngine       (WQ-UNI-443)
  FTC Section 5     — FTCSection5Gate                (WQ-UNI-444)
  FTC Health Breach — HealthBreachNotificationEngine (WQ-UNI-445)
  FDA Info Blocking — InformationBlockingEngine      (WQ-UNI-446)
  FDA SaMD          — SaMDValidationEngine           (WQ-UNI-447)

Group B engines (WQ-UNI-448, expansion):
  LGPD Art 20       — Article20ExplanationEngine
  LGPD Art 33       — CrossBorderTransferEngine
  EU AI Act Art 9   — ART9RiskManagementEngine
  EU AI Act Art 14  — ART14HumanOversightEngine
  EU AI Act Art 16–29 — Art1629ConformityPackGenerator
  EU AI Act Art 72  — ART72PostMarketMonitoringEngine
  SOC 2 Privacy CC  — PrivacyCCEngine
  SOC 2 Availability — AvailabilityEngine
  HIPAA Security Rule — SecurityRuleAssessmentEngine
  HIPAA Disclosure  — HIPAADisclosureAccountingEngine
  DORA Third-Party  — ThirdPartyRiskEngine
  NIS2 Supply Chain — NIS2SupplyChainEngine

Usage::

    from src.protocols.runtime.compliance.regulatory_surface_factory import build_regulatory_surface

    surface = build_regulatory_surface(
        event_log,
        system_id="my-ai-system",
        provider_name="Acme Corp",
    )
    result = surface.art52.evaluate("deep_fake", disclosure_provided=False)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

try:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter
    _WRITER_AVAILABLE = True
except ImportError:
    _WRITER_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore

# ---------------------------------------------------------------------------
# Group A imports
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.eu_ai_act.art52_transparency import Art52TransparencyEngine
    from src.protocols.runtime.compliance.eu_ai_act.gpai_governance import GPAIGovernanceEngine
    from src.protocols.runtime.compliance.eidas.digital_identity import DigitalIdentityEngine
    from src.protocols.runtime.compliance.eidas.qualified_signatures import QualifiedSignatureEngine
    from src.protocols.runtime.compliance.ftc.section5_gate import FTCSection5Gate
    from src.protocols.runtime.compliance.ftc.health_breach_notification import HealthBreachNotificationEngine
    from src.protocols.runtime.compliance.fda.information_blocking import InformationBlockingEngine
    from src.protocols.runtime.compliance.fda.samd_validation import SaMDValidationEngine
    _GROUP_A_AVAILABLE = True
except ImportError as _e:
    _GROUP_A_AVAILABLE = False
    _GROUP_A_ERROR = _e

# ---------------------------------------------------------------------------
# Group B imports
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.lgpd.article_20_workflow import Article20ExplanationEngine
    from src.protocols.runtime.compliance.lgpd.article_33_cross_border import CrossBorderTransferEngine
    from src.protocols.runtime.compliance.eu_ai_act.art9_risk_management import ART9RiskManagementEngine
    from src.protocols.runtime.compliance.eu_ai_act.art14_human_oversight import ART14HumanOversightEngine
    from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack_generator import Art1629ConformityPackGenerator
    from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring import ART72PostMarketMonitoringEngine
    from src.protocols.runtime.compliance.eu_ai_act.art55_71_penalties import ART5571PenaltiesEngine
    from src.protocols.runtime.compliance.eu_ai_act.art42_49_conformity import ART4249ConformityEngine
    from src.protocols.runtime.compliance.soc2.privacy_cc import PrivacyCCEngine
    from src.protocols.runtime.compliance.soc2.security_cc import SOC2SecurityCCEngine
    from src.protocols.runtime.compliance.availability.engine import AvailabilityEngine
    from src.protocols.runtime.compliance.hipaa_security_rule import SecurityRuleAssessmentEngine, SecurityRuleStore
    from src.protocols.runtime.compliance.hipaa_disclosure_accounting import HIPAADisclosureAccountingEngine
    from src.protocols.runtime.compliance.dora._374_third_party import ThirdPartyRiskEngine
    from src.protocols.runtime.compliance.nis2.supply_chain.engine import NIS2SupplyChainEngine
    _GROUP_B_AVAILABLE = True
except ImportError as _e:
    _GROUP_B_AVAILABLE = False
    _GROUP_B_ERROR = _e

# ---------------------------------------------------------------------------
# Group C imports
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.brazil.pl_2338_2023 import PL2338EnforcementEngine
    from src.protocols.runtime.compliance.hipaa_npp import NPPEngine, NPPStore
    from src.protocols.runtime.compliance.lgpd.breach_notification import LGPDArt48BreachEngine
    from src.protocols.runtime.compliance.lgpd.dpo_contact import LGPDDPOEngine
    from src.protocols.runtime.compliance.lgpd.article_18_workflow import LGPDArt18Engine
    _GROUP_C_AVAILABLE = True
except ImportError as _e:
    _GROUP_C_AVAILABLE = False
    _GROUP_C_ERROR = _e

# ---------------------------------------------------------------------------
# Group D imports — EU Roadmap (GDPR Art5/13/14/17/20/22/35, AI Act Art12, DORA ×3)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.gdpr.art25.engine import GDPRArt25Engine
    from src.protocols.runtime.compliance.gdpr.art5.engine import Art5PrinciplesEngine
    from src.protocols.runtime.compliance.gdpr.art13.engine import GDPRArt13Engine
    from src.protocols.runtime.compliance.gdpr.art14.engine import GDPRArt14Engine
    from src.protocols.runtime.compliance.gdpr.art17.engine import Art17Engine
    from src.protocols.runtime.compliance.gdpr.art20.engine import Art20Engine
    from src.protocols.runtime.compliance.gdpr.art22.engine import Art22Engine
    from src.protocols.runtime.compliance.gdpr.art35.engine import DPIAWorkflowEngine
    from src.protocols.runtime.compliance.eu_ai_act.art12_transparency_engine import Art12TransparencyEngine
    from src.protocols.runtime.compliance.dora._371_ict_risk import ICTRiskEngine
    from src.protocols.runtime.compliance.dora._372_incident import DORAIncidentEngine
    from src.protocols.runtime.compliance.dora._373_resilience import ResilienceTestingEngine
    _GROUP_D_AVAILABLE = True
except ImportError as _e:
    _GROUP_D_AVAILABLE = False
    _GROUP_D_ERROR = _e

# ---------------------------------------------------------------------------
# Group E imports — US NIST AI RMF (Govern / Map / Measure / Manage)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.nist.ai_rmf_govern import AIRMFSGovernEngine
    from src.protocols.runtime.compliance.nist.ai_rmf_map import AIRMFSMapEngine
    from src.protocols.runtime.compliance.nist.ai_rmf_measure import AIRMFSMeasureEngine
    from src.protocols.runtime.compliance.nist.ai_rmf_manage import AIRMFSManageEngine
    _GROUP_E_AVAILABLE = True
except ImportError as _e:
    _GROUP_E_AVAILABLE = False
    _GROUP_E_ERROR = _e

# ---------------------------------------------------------------------------
# Group F imports — Canada (PIPEDA, AIDA)
# ---------------------------------------------------------------------------
# AIDA (Bill C-27) is dead legislation — died on the order paper 2025-01-06.
# Set _AIDA_ACTIVE = True only if a successor bill receives Royal Assent.
_AIDA_ACTIVE: bool = False

try:
    from src.protocols.runtime.compliance.canada.pipeda.consent_framework import PIPEDAConsentFramework
    if _AIDA_ACTIVE:
        from src.protocols.runtime.compliance.canada.aida.accuracy_obligation import AIDAAccuracyObligationEngine
        from src.protocols.runtime.compliance.canada.aida.transparency_obligations import AIDATransparencyObligationsEngine
    _GROUP_F_AVAILABLE = True
except ImportError as _e:
    _GROUP_F_AVAILABLE = False
    _GROUP_F_ERROR = _e

# ---------------------------------------------------------------------------
# Group G imports — ONC HTI-1 DSI Transparency + ONC Information Blocking
# (WQ-UNI-452)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.onc_hti1_dsi_transparency import ONCHTI1TransparencyEngine
    from src.protocols.runtime.compliance.onc.information_blocking import ONCInformationBlockingEngine
    _GROUP_G_AVAILABLE = True
except ImportError as _e:
    _GROUP_G_AVAILABLE = False
    _GROUP_G_ERROR = _e

# ---------------------------------------------------------------------------
# Group H imports — GDPR Art 32 Security of Processing (WQ-UNI-449)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.gdpr.art32.engine import Art32SecurityOfProcessingEngine
    _GROUP_H_AVAILABLE = True
except ImportError as _e:
    _GROUP_H_AVAILABLE = False
    _GROUP_H_ERROR = _e

# ---------------------------------------------------------------------------
# Group I imports — SOC 2 Confidentiality CC (C1 + C2) (WQ-UNI-451)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.soc2.confidentiality_c1 import ConfidentialityC1Engine
    from src.protocols.runtime.compliance.soc2.confidentiality_cc import ConfidentialityCC
    _GROUP_I_AVAILABLE = True
except ImportError as _e:
    _GROUP_I_AVAILABLE = False
    _GROUP_I_ERROR = _e

# ---------------------------------------------------------------------------
# Group J imports — SOC 2 Processing Integrity PI1 (WQ-UNI-2969)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.soc2.processing_integrity_pi1 import SOC2ProcessingIntegrityEngine
    _GROUP_J_AVAILABLE = True
except ImportError as _e:
    _GROUP_J_AVAILABLE = False
    _GROUP_J_ERROR = _e

# ---------------------------------------------------------------------------
# Group K imports — SOC 3 Public Report Surface (WQ-UNI-2970)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.frameworks.soc3.soc3_report_generator import SOC3ReportGenerator
    _GROUP_K_AVAILABLE = True
except ImportError as _e:
    _GROUP_K_AVAILABLE = False
    _GROUP_K_ERROR = _e


# ---------------------------------------------------------------------------
# Group L imports — Brazil orphans
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.brazil.engine import BrazilRiskClassificationEngine
    from src.protocols.runtime.compliance.brazil.aia_engine import AIAEngine
    from src.protocols.runtime.compliance.brazil.anpd_package_generator import ANPDPackageGenerator
    _GROUP_L_AVAILABLE = True
except ImportError as _e:
    _GROUP_L_AVAILABLE = False
    _GROUP_L_ERROR = _e

# ---------------------------------------------------------------------------
# Group M imports — EU AI Act orphans (Art6-8/10/11/13/15, Annex III)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_rules import HighRiskClassifierEngine
    from src.protocols.runtime.compliance.eu_ai_act.art10_data_governance import ART10DataGovernanceEngine
    from src.protocols.runtime.compliance.eu_ai_act.art11_technical_documentation import ART11TechnicalDocEngine
    from src.protocols.runtime.compliance.eu_ai_act.art13_transparency import ART13TransparencyEngine
    from src.protocols.runtime.compliance.eu_ai_act.art15_accuracy_robustness import ART15Engine
    from src.protocols.runtime.compliance.eu_ai_act.annex_iii import AnnexIIIClassificationEngine
    _GROUP_M_AVAILABLE = True
except ImportError as _e:
    _GROUP_M_AVAILABLE = False
    _GROUP_M_ERROR = _e

# ---------------------------------------------------------------------------
# Group N imports — NIS2 board liability + 42 CFR Part 2
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.incident_reporting.engine import NIS2IncidentReportingEngine
    from src.protocols.runtime.compliance.nis2.board_liability._410_umbrella import BoardLiabilityCoordinator
    from src.protocols.runtime.compliance.cfr_part2_redisclosure import CFRPart2NoticeGenerator
    _GROUP_N_AVAILABLE = True
except ImportError as _e:
    _GROUP_N_AVAILABLE = False
    _GROUP_N_ERROR = _e

# ---------------------------------------------------------------------------
# Group O imports — Ontario Bill 194 (all 6 wirable modules)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.canada.ontario.bill_194.pia_fippa import FIPPAPrivacyImpactAssessment
    from src.protocols.runtime.compliance.canada.ontario.bill_194.cybersecurity_program import OntarioCybersecurityProgram
    from src.protocols.runtime.compliance.canada.ontario.bill_194.breach_notification_ipc import IPCBreachNotification
    from src.protocols.runtime.compliance.canada.ontario.bill_194.ai_accountability_disclosure import OntarioAIAccountabilityDisclosure
    from src.protocols.runtime.compliance.canada.ontario.bill_194.commissioner_oversight import IPCOversightSurface
    from src.protocols.runtime.compliance.canada.ontario.bill_194.childrens_data_governance import ChildrensDataGovernanceEngine
    _GROUP_O_AVAILABLE = True
except ImportError as _e:
    _GROUP_O_AVAILABLE = False
    _GROUP_O_ERROR = _e

# ---------------------------------------------------------------------------
# Group P imports — NIS2 Art 21 Risk Management
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.nis2.risk_management.engine import NIS2RiskManagementEngine
    _GROUP_P_AVAILABLE = True
except ImportError as _e:
    _GROUP_P_AVAILABLE = False
    _GROUP_P_ERROR = _e


# ---------------------------------------------------------------------------
# Group Q imports — UK DUAA Section 80 ADM (WQ-UNI-454)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.uk.duaa.engine import DUAAEngine
    from src.protocols.runtime.compliance.uk.duaa.dpa2018_part3 import DPA2018Part3Engine
    from src.protocols.runtime.compliance.uk.duaa.dpa2018_part4 import DPA2018Part4Engine
    _GROUP_Q_AVAILABLE = True
except ImportError as _e:
    _GROUP_Q_AVAILABLE = False
    _GROUP_Q_ERROR = _e

# ---------------------------------------------------------------------------
# Group R imports — Singapore (PDPA, MAS AI Governance, AI Verify) (WQ-UNI-3068)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.singapore import (
        configure_pdpa_control_writer,
        configure_mas_control_writer,
        configure_ai_verify_control_writer,
        query_singapore_regulatory_surface,
        get_applicable_singapore_frameworks,
    )
    _SINGAPORE_SURFACE_AVAILABLE = True
except ImportError as _e:
    _SINGAPORE_SURFACE_AVAILABLE = False
    _SINGAPORE_SURFACE_ERROR = _e

# ---------------------------------------------------------------------------
# Group S imports — Australia (Privacy Act 1988: APP + NDB) (WQ-UNI-3066)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.australia import (
        configure_app_control_writer,
        configure_ndb_control_writer,
        query_australia_regulatory_surface,
        get_applicable_australian_frameworks,
    )
    _AUSTRALIA_SURFACE_AVAILABLE = True
except ImportError as _e:
    _AUSTRALIA_SURFACE_AVAILABLE = False
    _AUSTRALIA_SURFACE_ERROR = _e

# ---------------------------------------------------------------------------
# Group V imports — New Zealand (Privacy Act 2020: IPPs 1-13) (WQ-UNI-3079)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.new_zealand import (
        configure_ipps_control_writer,
        query_new_zealand_regulatory_surface,
        get_applicable_nz_frameworks,
    )
    _NZ_SURFACE_AVAILABLE = True
except ImportError as _e:
    _NZ_SURFACE_AVAILABLE = False
    _NZ_SURFACE_ERROR = _e

# ---------------------------------------------------------------------------
# Group T imports — ISO 27001 cross-reference mapper (WQ-UNI-3081)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.iso_27001 import ISO27001Mapper
    _ISO27001_MAPPER_AVAILABLE = True
except ImportError as _e:
    _ISO27001_MAPPER_AVAILABLE = False
    _ISO27001_MAPPER_ERROR = _e

# ---------------------------------------------------------------------------
# Group AA imports — ISO 42001 scoped AI management system engine
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.iso_42001 import ISO42001Engine
    _ISO42001_AVAILABLE = True
except ImportError as _e:
    _ISO42001_AVAILABLE = False
    _ISO42001_ERROR = _e

# ---------------------------------------------------------------------------
# Group U imports — PCI DSS v4.0 Cross-Reference Framework (WQ-UNI-3082)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.pci_dss import PCIDSSEngine
    _GROUP_U_AVAILABLE = True
except ImportError as _e:
    _GROUP_U_AVAILABLE = False
    _GROUP_U_ERROR = _e

# ---------------------------------------------------------------------------
# Group W imports — EU AI Act unwired engines (Art5, Art9 Data Gov, Art9 Registration, Art10 Data Quality)
# (WQ-UNI-468)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.eu_ai_act.art5_prohibited_practices import Art5ProhibitedPracticesEngine
    from src.protocols.runtime.compliance.eu_ai_act.art10_data_quality import ART10DataQualityEngine
    from src.protocols.runtime.compliance.eu_ai_act.art9_data_governance import ART9DataGovernanceEngine
    from src.protocols.runtime.compliance.eu_ai_act.art9_registration_engine import Art9RegistrationEngine
    _GROUP_W_AVAILABLE = True
except ImportError as _e:
    _GROUP_W_AVAILABLE = False
    _GROUP_W_ERROR = _e

# ---------------------------------------------------------------------------
# Group Y imports — CCPA (WQ-UNI-3084)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.ccpa import (
        configure_ccpa_control_writer,
        query_ccpa_regulatory_surface,
        get_applicable_ccpa_frameworks,
    )
    _CCPA_SURFACE_AVAILABLE = True
except ImportError as _e:
    _CCPA_SURFACE_AVAILABLE = False
    _CCPA_SURFACE_ERROR = _e

# ---------------------------------------------------------------------------
# Group Z imports — UK framework bundle (WQ-UNI-470)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.uk.uk_regulatory_surface import (
        query_uk_regulatory_surface,
        get_applicable_frameworks as get_applicable_uk_frameworks,
    )
    from src.protocols.runtime.compliance.uk.aisi_module import configure_aisi_control_writer
    from src.protocols.runtime.compliance.uk.fca_module import configure_fca_control_writer
    from src.protocols.runtime.compliance.uk.pra_module import configure_pra_control_writer
    from src.protocols.runtime.compliance.uk.uk_gdpr_module import configure_uk_gdpr_control_writer
    _UK_SURFACE_AVAILABLE = True
except ImportError as _e:
    _UK_SURFACE_AVAILABLE = False
    _UK_SURFACE_ERROR = _e


# ---------------------------------------------------------------------------
# Group X imports -- FedRAMP cross-reference module (WQ-UNI-3083)
# ---------------------------------------------------------------------------
try:
    from src.protocols.runtime.compliance.fedramp.engine import FedRAMPAssessmentEngine
    _FEDRAMP_AVAILABLE = True
except ImportError as _e:
    _FEDRAMP_AVAILABLE = False
    _FEDRAMP_ERROR = _e


@dataclass
class RegulatorySurface:
    """
    Container for all wired regulatory compliance engines.

    Each engine is instantiated with a shared ControlViolationWriter so that
    violation events flow to the ImmutableEventLog and are routable via the
    compliance_violation_mapper enforcement chain.

    Group A (EU AI Act Art52/GPAI, eIDAS, FTC, FDA):
        art52       — EU AI Act Art 52 transparency labeling
        gpai        — EU AI Act Arts 50–54 GPAI governance
        eidas_id    — eIDAS 2.0 digital wallet identity
        eidas_sig   — eIDAS 2.0 qualified electronic signatures
        ftc_s5      — FTC Section 5 unfair/deceptive practices gate
        ftc_hbn     — FTC Health Breach Notification Rule engine
        fda_ib      — FDA 21 CFR 171 information blocking engine
        fda_samd    — FDA SaMD lifecycle validation engine

    Group B (LGPD, EU AI Act Art9/14/16-29/55-71/72, SOC2, HIPAA, DORA, NIS2):
        lgpd_art20  — LGPD Art 20 right to explanation
        lgpd_art33  — LGPD Art 33 cross-border transfer
        art9        — EU AI Act Art 9 risk management
        art14       — EU AI Act Art 14 human oversight
        art16_29    — EU AI Act Art 16–29 conformity pack generator
        art55_71    — EU AI Act Art 55–71 penalties, enforcement, governance
        art72       — EU AI Act Art 72 post-market monitoring
        soc2_pcc    — SOC 2 Privacy CC (P1–P8)
        soc2_sec    — SOC 2 Security CC (CC1–CC9)
        soc2_avail  — SOC 2 Availability (A1.1/A1.3)
        hipaa_sec   — HIPAA Security Rule assessment
        hipaa_disc  — HIPAA disclosure accounting
        dora_tp     — DORA Art 28-30 third-party risk
        nis2_sc     — NIS2 supply chain security

    Group C (Brazil PL-2338, LGPD Art18/Art48/DPO, HIPAA Privacy):
        pl2338      — Brazil PL-2338/2023 AI risk enforcement
        hipaa_npp   — HIPAA Notice of Privacy Practices engine
        lgpd_art48  — LGPD Art 48 breach notification deadline gate
        lgpd_dpo    — LGPD DPO/Encarregado registration engine

    Group D (GDPR Art5/13/14/17/20/22/25/35, AI Act Art12, DORA ICT/Incident/Resilience):
        gdpr_art25  — GDPR Art 25 Privacy by Design and by Default
        gdpr_art5   — GDPR Art 5 data processing principles
        gdpr_art13  — GDPR Art 13 transparency notices (direct collection)
        gdpr_art14  — GDPR Art 14 transparency notices (indirect collection)
        gdpr_art17  — GDPR Art 17 right to erasure
        gdpr_art20  — GDPR Art 20 data portability
        gdpr_art22  — GDPR Art 22 automated decisions
        gdpr_art35  — GDPR Art 35 DPIA workflow
        ai_act_art12 — EU AI Act Art 12 record keeping / logging
        dora_ict    — DORA ICT risk management framework
        dora_incident — DORA incident classification
        dora_resilience — DORA resilience testing

    Group E (US NIST AI RMF):
        nist_govern — NIST AI RMF Govern function
        nist_map    — NIST AI RMF Map function
        nist_measure — NIST AI RMF Measure function
        nist_manage — NIST AI RMF Manage function

    Group F (Canada PIPEDA / AIDA):
        pipeda      — PIPEDA consent framework
        aida_accuracy / aida_transparency — gated behind _AIDA_ACTIVE=False (dead legislation)

    Group G (ONC HTI-1 / ONC Information Blocking — WQ-UNI-452):
        onc_hti1    — ONC HTI-1 DSI transparency (all 31 attributes + FAVES)
        onc_ib      — ONC Information Blocking (45 CFR Part 171)

    Group H (GDPR Art 32 — WQ-UNI-449):
        gdpr_art32  — GDPR Art 32 Security of Processing unified orchestrator

    Group I (SOC 2 Confidentiality CC — WQ-UNI-451):
        soc2_conf_c1  — SOC 2 Confidentiality C1 identification engine
        soc2_conf_cc  — SOC 2 Confidentiality CC wrapper (C1 + C2)

    Group K (SOC 3 Public Report Surface — WQ-UNI-2970):
        soc3_report   — SOC 3 public report generator (unqualified/qualified/adverse)

    Group M (EU AI Act Art 6-8/10/11/13/15, Annex III — WQ-UNI-3076):
        art6_8       — EU AI Act Art 6-8 high-risk classification engine
        eu_art10     — EU AI Act Art 10 data governance engine
        eu_art11     — EU AI Act Art 11 technical documentation engine
        eu_art13     — EU AI Act Art 13 transparency engine
        eu_art15     — EU AI Act Art 15 accuracy, robustness & cybersecurity engine
        annex_iii    — EU AI Act Annex III classification engine

    Group W (EU AI Act Art5/Art9/Art10 — WQ-UNI-468):
        art5_prohibited       — EU AI Act Art 5 prohibited practices enforcement engine
        eu_art10_data_quality — EU AI Act Art 10 data quality engine
        eu_art9_governance    — EU AI Act Art 9 data governance engine
        eu_art9_registration  — EU AI Act Art 9 registration lifecycle engine

    Group Z (UK Framework Bundle — WQ-UNI-470):
        uk                   — UK regulatory surface (AISI, FCA, PRA, UK GDPR, SMCR, DUAA)
    """
    # Group A
    art52: "Art52TransparencyEngine"
    gpai: "GPAIGovernanceEngine"
    eidas_id: "DigitalIdentityEngine"
    eidas_sig: "QualifiedSignatureEngine"
    ftc_s5: "FTCSection5Gate"
    ftc_hbn: "HealthBreachNotificationEngine"
    fda_ib: "InformationBlockingEngine"
    fda_samd: "SaMDValidationEngine"
    # Group F
    pipeda: "PIPEDAConsentFramework"
    # aida_accuracy and aida_transparency are gated behind _AIDA_ACTIVE (dead legislation).
    # Group E
    nist_govern: "AIRMFSGovernEngine"
    nist_map: "AIRMFSMapEngine"
    nist_measure: "AIRMFSMeasureEngine"
    nist_manage: "AIRMFSManageEngine"
    # Group D
    gdpr_art25: "GDPRArt25Engine"
    gdpr_art5: "Art5PrinciplesEngine"
    gdpr_art13: "GDPRArt13Engine"
    gdpr_art14: "GDPRArt14Engine"
    gdpr_art17: "Art17Engine"
    gdpr_art20: "Art20Engine"
    gdpr_art22: "Art22Engine"
    gdpr_art35: "DPIAWorkflowEngine"
    ai_act_art12: "Art12TransparencyEngine"
    dora_ict: "ICTRiskEngine"
    dora_incident: "DORAIncidentEngine"
    dora_resilience: "ResilienceTestingEngine"
    # Group C
    pl2338: "PL2338EnforcementEngine"
    hipaa_npp: "NPPEngine"
    lgpd_art48: "LGPDArt48BreachEngine"
    lgpd_dpo: "LGPDDPOEngine"
    lgpd_art18: "LGPDArt18Engine"
    # Group B
    lgpd_art20: "Article20ExplanationEngine"
    lgpd_art33: "CrossBorderTransferEngine"
    art9: "ART9RiskManagementEngine"
    art14: "ART14HumanOversightEngine"
    art16_29: "Art1629ConformityPackGenerator"
    art72: "ART72PostMarketMonitoringEngine"
    art42_49: "ART4249ConformityEngine"
    art55_71: "ART5571PenaltiesEngine"
    soc2_pcc: "PrivacyCCEngine"
    soc2_sec: "SOC2SecurityCCEngine"
    soc2_avail: "AvailabilityEngine"
    hipaa_sec: "SecurityRuleAssessmentEngine"
    hipaa_disc: "HIPAADisclosureAccountingEngine"
    dora_tp: "ThirdPartyRiskEngine"
    nis2_sc: "NIS2SupplyChainEngine"
    # Group G — ONC (WQ-UNI-452)
    onc_hti1: "ONCHTI1TransparencyEngine"
    onc_ib: "ONCInformationBlockingEngine"
    # Group H — GDPR Art 32 (WQ-UNI-449)
    gdpr_art32: "Art32SecurityOfProcessingEngine"
    # Group I — SOC 2 Confidentiality CC (WQ-UNI-451)
    soc2_conf_c1: "ConfidentialityC1Engine"
    soc2_conf_cc: "ConfidentialityCC"
    # Group J — SOC 2 Processing Integrity PI1 (WQ-UNI-2969)
    soc2_pi1: "SOC2ProcessingIntegrityEngine"
    # Group K — SOC 3 Public Report Surface (WQ-UNI-2970)
    soc3_report: "SOC3ReportGenerator"
    # Group L — Brazil orphans
    brazil_risk: "BrazilRiskClassificationEngine"
    brazil_aia: "AIAEngine"
    brazil_anpd: "ANPDPackageGenerator"
    # Group M — EU AI Act orphans (Art6-8/10/11/13/15, Annex III)
    art6_8: "HighRiskClassifierEngine"
    eu_art10: "ART10DataGovernanceEngine"
    eu_art11: "ART11TechnicalDocEngine"
    eu_art13: "ART13TransparencyEngine"
    eu_art15: "ART15Engine"
    annex_iii: "AnnexIIIClassificationEngine"
    # Group N — NIS2 board liability + 42 CFR Part 2
    nis2_incident: "NIS2IncidentReportingEngine"
    nis2_board: "BoardLiabilityCoordinator"
    cfr_part2: "CFRPart2NoticeGenerator"
    # Group O — Ontario Bill 194
    ont_pia: "FIPPAPrivacyImpactAssessment"
    ont_cyber: "OntarioCybersecurityProgram"
    ont_breach: "IPCBreachNotification"
    ont_ai_disclose: "OntarioAIAccountabilityDisclosure"
    ont_ipc: "IPCOversightSurface"
    ont_child_data: "ChildrensDataGovernanceEngine"
    # Group P — NIS2 Art 21 Risk Management
    nis2_risk: "NIS2RiskManagementEngine"
    # Group F (AIDA — dead legislation, gated behind _AIDA_ACTIVE = False)
    aida_accuracy: "Optional[AIDAAccuracyObligationEngine]" = None
    aida_transparency: "Optional[AIDATransparencyObligationsEngine]" = None
    # Group Q — UK DUAA Section 80 ADM (WQ-UNI-454 / WQ-UNI-3473 / WQ-UNI-3472)
    uk_duaa: "Optional[DUAAEngine]" = None
    dpa2018_part3: "Optional[DPA2018Part3Engine]" = None
    dpa2018_part4: "Optional[DPA2018Part4Engine]" = None
    # Group R — Singapore (PDPA, MAS AI Governance, AI Verify) (WQ-UNI-3068)
    singapore: "Optional[object]" = None
    # Group S — Australia (Privacy Act 1988: APP + NDB) (WQ-UNI-3066)
    australia: "Optional[object]" = None
    # Group V — New Zealand (Privacy Act 2020: IPPs 1-13) (WQ-UNI-3079)
    new_zealand: "Optional[object]" = None
    # Group T — ISO 27001 cross-reference mapper (WQ-UNI-3081)
    iso_27001_mapper: "Optional[ISO27001Mapper]" = None
    # Group AA — ISO 42001 scoped AI management system engine
    iso_42001: "Optional[ISO42001Engine]" = None
    # Group U — PCI DSS v4.0 cross-reference engine (WQ-UNI-3082)
    pci_dss: "Optional[PCIDSSEngine]" = None
    # Group W — EU AI Act unwired engines (Art5, Art9 Data Gov, Art9 Registration, Art10 Data Quality)
    # (WQ-UNI-468)
    art5_prohibited: "Optional[Art5ProhibitedPracticesEngine]" = None
    eu_art10_data_quality: "Optional[ART10DataQualityEngine]" = None
    eu_art9_governance: "Optional[ART9DataGovernanceEngine]" = None
    eu_art9_registration: "Optional[Art9RegistrationEngine]" = None
    # Group Z — UK regulatory surface (WQ-UNI-470)
    uk: "Optional[_UKSurface]" = None
    # Group X — US FedRAMP cross-reference module (WQ-UNI-3083)
    fedramp: "Optional[FedRAMPAssessmentEngine]" = None
    # Group Y — CCPA regulatory surface (WQ-UNI-3084)
    ccpa: "Optional[_CCPASurface]" = None


class _SingaporeSurface:
    """Wire Singapore regulatory surface functions into factory surface."""
    query = staticmethod(query_singapore_regulatory_surface)
    get_applicable_frameworks = staticmethod(get_applicable_singapore_frameworks)


class _AustraliaSurface:
    """Wire Australia regulatory surface functions into factory surface."""
    query = staticmethod(query_australia_regulatory_surface)
    get_applicable_frameworks = staticmethod(get_applicable_australian_frameworks)


class _NZSurface:
    """Wire New Zealand regulatory surface functions into factory surface."""
    query = staticmethod(query_new_zealand_regulatory_surface)
    get_applicable_frameworks = staticmethod(get_applicable_nz_frameworks)


class _UKSurface:
    """Wire UK regulatory surface functions into factory surface (WQ-UNI-470)."""
    query = staticmethod(query_uk_regulatory_surface)
    get_applicable_frameworks = staticmethod(get_applicable_uk_frameworks)


class _CCPASurface:
    """Wire CCPA regulatory surface functions into factory surface (WQ-UNI-3084)."""
    query = staticmethod(query_ccpa_regulatory_surface)
    get_applicable_frameworks = staticmethod(get_applicable_ccpa_frameworks)


def build_regulatory_surface(
    event_log: "ImmutableEventLog",
    *,
    system_id: str = "regulatory-surface",
    provider_name: str = "InnerLight",
) -> RegulatorySurface:
    """
    Instantiate all Group A and Group B regulatory engines with a shared
    ControlViolationWriter.

    Args:
        event_log:     A live ImmutableEventLog instance. All violation events
                       from any engine in the returned surface flow into this log.
        system_id:     AI system identifier passed to engines that require one
                       (Art9, Art72). Default: "regulatory-surface".
        provider_name: Provider name passed to engines that require one
                       (Art9, Art72). Default: "InnerLight".

    Returns:
        RegulatorySurface with all 20 engines wired and ready.

    Raises:
        RuntimeError if required modules are not importable.
    """
    if not _WRITER_AVAILABLE:
        raise RuntimeError(
            "ControlViolationWriter is not importable. "
            "Ensure runtime.compliance.control_violation_writer is on the path."
        )
    if not _GROUP_A_AVAILABLE:
        raise RuntimeError(
            f"One or more Group A engines failed to import: {_GROUP_A_ERROR}."
        )
    if not _GROUP_B_AVAILABLE:
        raise RuntimeError(
            f"One or more Group B engines failed to import: {_GROUP_B_ERROR}."
        )
    if not _GROUP_C_AVAILABLE:
        raise RuntimeError(
            f"One or more Group C engines failed to import: {_GROUP_C_ERROR}."
        )
    if not _GROUP_D_AVAILABLE:
        raise RuntimeError(
            f"One or more Group D engines failed to import: {_GROUP_D_ERROR}."
        )
    if not _GROUP_E_AVAILABLE:
        raise RuntimeError(
            f"One or more Group E engines failed to import: {_GROUP_E_ERROR}."
        )
    if not _GROUP_F_AVAILABLE:
        raise RuntimeError(
            f"One or more Group F engines failed to import: {_GROUP_F_ERROR}."
        )
    if not _GROUP_G_AVAILABLE:
        raise RuntimeError(
            f"One or more Group G engines failed to import: {_GROUP_G_ERROR}."
        )
    if not _GROUP_H_AVAILABLE:
        raise RuntimeError(
            f"One or more Group H engines failed to import: {_GROUP_H_ERROR}."
        )
    if not _GROUP_I_AVAILABLE:
        raise RuntimeError(
            f"One or more Group I engines failed to import: {_GROUP_I_ERROR}."
        )
    if not _GROUP_J_AVAILABLE:
        raise RuntimeError(
            f"One or more Group J engines failed to import: {_GROUP_J_ERROR}."
        )
    if not _GROUP_K_AVAILABLE:
        raise RuntimeError(
            f"One or more Group K engines failed to import: {_GROUP_K_ERROR}."
        )
    if not _GROUP_L_AVAILABLE:
        raise RuntimeError(
            f"One or more Group L engines failed to import: {_GROUP_L_ERROR}."
        )
    if not _GROUP_M_AVAILABLE:
        raise RuntimeError(
            f"One or more Group M engines failed to import: {_GROUP_M_ERROR}."
        )
    if not _GROUP_N_AVAILABLE:
        raise RuntimeError(
            f"One or more Group N engines failed to import: {_GROUP_N_ERROR}."
        )
    if not _GROUP_O_AVAILABLE:
        raise RuntimeError(
            f"One or more Group O engines failed to import: {_GROUP_O_ERROR}."
        )
    if not _GROUP_P_AVAILABLE:
        raise RuntimeError(
            f"One or more Group P engines failed to import: {_GROUP_P_ERROR}."
        )
    if not _GROUP_Q_AVAILABLE:
        raise RuntimeError(
            f"One or more Group Q engines failed to import: {_GROUP_Q_ERROR}."
        )
    if not _SINGAPORE_SURFACE_AVAILABLE:
        raise RuntimeError(
            f"One or more Singapore modules failed to import: {_SINGAPORE_SURFACE_ERROR}."
        )
    if not _NZ_SURFACE_AVAILABLE:
        raise RuntimeError(
            f"One or more New Zealand modules failed to import: {_NZ_SURFACE_ERROR}."
        )
    if not _GROUP_U_AVAILABLE:
        raise RuntimeError(
            f"One or more Group U engines failed to import: {_GROUP_U_ERROR}."
        )
    if not _GROUP_W_AVAILABLE:
        raise RuntimeError(
            f"One or more Group W engines failed to import: {_GROUP_W_ERROR}."
        )
    if not _UK_SURFACE_AVAILABLE:
        raise RuntimeError(
            f"One or more UK surface modules failed to import: {_UK_SURFACE_ERROR}."
        )
    if not _CCPA_SURFACE_AVAILABLE:
        raise RuntimeError(
            f"One or more CCPA modules failed to import: {_CCPA_SURFACE_ERROR}."
        )
    if not _ISO42001_AVAILABLE:
        raise RuntimeError(
            f"ISO 42001 engine failed to import: {_ISO42001_ERROR}."
        )

    writer = ControlViolationWriter(event_log)

    # Configure Singapore module-level control writers (WQ-UNI-3068)
    if _SINGAPORE_SURFACE_AVAILABLE:
        configure_pdpa_control_writer(writer)
        configure_mas_control_writer(writer)
        configure_ai_verify_control_writer(writer)

    # Configure Australia module-level control writers (WQ-UNI-3066)
    if _AUSTRALIA_SURFACE_AVAILABLE:
        configure_app_control_writer(writer)
        configure_ndb_control_writer(writer)

    # Configure New Zealand module-level control writers (WQ-UNI-3079)
    if _NZ_SURFACE_AVAILABLE:
        configure_ipps_control_writer(writer)

    # Configure UK module-level control writers (WQ-UNI-470)
    if _UK_SURFACE_AVAILABLE:
        configure_aisi_control_writer(writer)
        configure_fca_control_writer(writer)
        configure_pra_control_writer(writer)
        configure_uk_gdpr_control_writer(writer)

    # Configure CCPA module-level control writers (WQ-UNI-3084)
    if _CCPA_SURFACE_AVAILABLE:
        configure_ccpa_control_writer(writer)

    return RegulatorySurface(
        # Group F
        pipeda=PIPEDAConsentFramework(control_writer=writer),
        # aida_accuracy / aida_transparency omitted — _AIDA_ACTIVE=False (dead legislation)
        # Group E
        nist_govern=AIRMFSGovernEngine(control_writer=writer),
        nist_map=AIRMFSMapEngine(control_writer=writer),
        nist_measure=AIRMFSMeasureEngine(control_writer=writer),
        nist_manage=AIRMFSManageEngine(control_writer=writer),
        # Group D
        gdpr_art25=GDPRArt25Engine(control_writer=writer),
        gdpr_art5=Art5PrinciplesEngine(control_writer=writer),
        gdpr_art13=GDPRArt13Engine(control_writer=writer),
        gdpr_art14=GDPRArt14Engine(control_writer=writer),
        gdpr_art17=Art17Engine(control_writer=writer),
        gdpr_art20=Art20Engine(control_writer=writer),
        gdpr_art22=Art22Engine(control_writer=writer),
        gdpr_art35=DPIAWorkflowEngine(control_writer=writer),
        ai_act_art12=Art12TransparencyEngine(event_log=event_log, control_writer=writer),
        dora_ict=ICTRiskEngine(entity_id=system_id, control_writer=writer),
        dora_incident=DORAIncidentEngine(entity_id=system_id, control_writer=writer),
        dora_resilience=ResilienceTestingEngine(entity_id=system_id, control_writer=writer),
        # Group C
        pl2338=PL2338EnforcementEngine(control_writer=writer),
        hipaa_npp=NPPEngine(store=NPPStore(), control_writer=writer),
        lgpd_art48=LGPDArt48BreachEngine(control_writer=writer),
        lgpd_dpo=LGPDDPOEngine(control_writer=writer),
        lgpd_art18=LGPDArt18Engine(control_writer=writer),
        # Group A
        art52=Art52TransparencyEngine(control_writer=writer),
        gpai=GPAIGovernanceEngine(control_writer=writer),
        eidas_id=DigitalIdentityEngine(control_writer=writer),
        eidas_sig=QualifiedSignatureEngine(control_writer=writer),
        ftc_s5=FTCSection5Gate(control_writer=writer),
        ftc_hbn=HealthBreachNotificationEngine(control_writer=writer),
        fda_ib=InformationBlockingEngine(control_writer=writer),
        fda_samd=SaMDValidationEngine(control_writer=writer),
        # Group B
        lgpd_art20=Article20ExplanationEngine(control_writer=writer),
        lgpd_art33=CrossBorderTransferEngine(control_writer=writer),
        art9=ART9RiskManagementEngine(
            event_log=event_log,
            provider_name=provider_name,
            system_id=system_id,
            control_writer=writer,
        ),
        art14=ART14HumanOversightEngine(control_writer=writer),
        art16_29=Art1629ConformityPackGenerator(
            event_log=event_log,
            control_writer=writer,
        ),
        art72=ART72PostMarketMonitoringEngine(
            event_log=event_log,
            provider_name=provider_name,
            system_id=system_id,
            control_writer=writer,
        ),
        art55_71=ART5571PenaltiesEngine(
            event_log=event_log,
            provider_name=provider_name,
            system_id=system_id,
            region="EU",
            jurisdiction="EU",
            control_writer=writer,
        ),
        art42_49=ART4249ConformityEngine(
            event_log=event_log,
            provider_name=provider_name,
            system_id=system_id,
            region="EU",
            jurisdiction="EU",
            control_writer=writer,
        ),
        soc2_pcc=PrivacyCCEngine(control_writer=writer),
        soc2_sec=SOC2SecurityCCEngine(control_writer=writer),
        soc2_avail=AvailabilityEngine(control_writer=writer),
        hipaa_sec=SecurityRuleAssessmentEngine(
            store=SecurityRuleStore(),
            control_writer=writer,
        ),
        hipaa_disc=HIPAADisclosureAccountingEngine(control_writer=writer),
        dora_tp=ThirdPartyRiskEngine(
            entity_id=system_id,
            control_writer=writer,
        ),
        nis2_sc=NIS2SupplyChainEngine(control_writer=writer),
        # Group G — ONC HTI-1 / ONC Information Blocking (WQ-UNI-452)
        onc_hti1=ONCHTI1TransparencyEngine(control_writer=writer),
        onc_ib=ONCInformationBlockingEngine(control_writer=writer),
        # Group H — GDPR Art 32 Security of Processing (WQ-UNI-449)
        gdpr_art32=Art32SecurityOfProcessingEngine(control_writer=writer),
        # Group I — SOC 2 Confidentiality CC (WQ-UNI-451)
        soc2_conf_c1=ConfidentialityC1Engine(control_writer=writer),
        soc2_conf_cc=ConfidentialityCC(
            c1_engine=ConfidentialityC1Engine(control_writer=writer),
            control_writer=writer,
        ),
        # Group J — SOC 2 Processing Integrity PI1 (WQ-UNI-2969)
        soc2_pi1=SOC2ProcessingIntegrityEngine(control_writer=writer),
        # Group K — SOC 3 Public Report Surface (WQ-UNI-2970)
        soc3_report=SOC3ReportGenerator(control_writer=writer),
        # Group L — Brazil orphans
        brazil_risk=BrazilRiskClassificationEngine(control_writer=writer),
        brazil_aia=AIAEngine(control_writer=writer),
        brazil_anpd=ANPDPackageGenerator(control_writer=writer),
        # Group M — EU AI Act orphans (Art6-8/10/11/13/15, Annex III)
        art6_8=HighRiskClassifierEngine(event_log=event_log),
        eu_art10=ART10DataGovernanceEngine(control_writer=writer),
        eu_art11=ART11TechnicalDocEngine(control_writer=writer),
        eu_art13=ART13TransparencyEngine(control_writer=writer),
        eu_art15=ART15Engine(control_writer=writer),
        annex_iii=AnnexIIIClassificationEngine(control_writer=writer),
        # Group N — NIS2 board liability + 42 CFR Part 2
        nis2_incident=NIS2IncidentReportingEngine(control_writer=writer),
        nis2_board=BoardLiabilityCoordinator(
            entity_id=system_id,
            control_writer=writer,
        ),
        cfr_part2=CFRPart2NoticeGenerator(control_writer=writer),
        # Group O — Ontario Bill 194
        ont_pia=FIPPAPrivacyImpactAssessment(control_writer=writer),
        ont_cyber=OntarioCybersecurityProgram(control_writer=writer),
        ont_breach=IPCBreachNotification(control_writer=writer),
        ont_ai_disclose=OntarioAIAccountabilityDisclosure(control_writer=writer),
        ont_ipc=IPCOversightSurface(control_writer=writer),
        ont_child_data=ChildrensDataGovernanceEngine(control_writer=writer),
        # Group P — NIS2 Art 21 Risk Management
        nis2_risk=NIS2RiskManagementEngine(control_writer=writer),
        # Group Q — UK DUAA Section 80 ADM (WQ-UNI-454 / WQ-UNI-3473 / WQ-UNI-3472)
        uk_duaa=DUAAEngine(control_writer=writer),
        dpa2018_part3=DPA2018Part3Engine(control_writer=writer),
        dpa2018_part4=DPA2018Part4Engine(control_writer=writer),
        # Group R — Singapore regulatory surface (WQ-UNI-3068)
        singapore=_SingaporeSurface(),
        # Group S — Australia regulatory surface (WQ-UNI-3066)
        australia=_AustraliaSurface(),
        # Group V — New Zealand regulatory surface (WQ-UNI-3079)
        new_zealand=_NZSurface(),
        # Group T — ISO 27001 cross-reference mapper (WQ-UNI-3081)
        iso_27001_mapper=ISO27001Mapper(
            control_writer=writer,
        ) if _ISO27001_MAPPER_AVAILABLE else None,
        # Group AA — ISO 42001 scoped AI management system engine
        iso_42001=ISO42001Engine(control_writer=writer),
        # Group U — PCI DSS v4.0 cross-reference engine (WQ-UNI-3082)
        pci_dss=PCIDSSEngine(
            system_id=system_id,
            provider_name=provider_name,
            control_writer=writer,
        ),
        # Group W — EU AI Act unwired engines (Art5, Art9 Data Gov, Art9 Registration, Art10 Data Quality)
        # (WQ-UNI-468)
        art5_prohibited=Art5ProhibitedPracticesEngine(event_log=event_log),
        eu_art10_data_quality=ART10DataQualityEngine(control_writer=writer),
        eu_art9_governance=ART9DataGovernanceEngine(control_writer=writer),
        eu_art9_registration=Art9RegistrationEngine(
            event_log=event_log,
            region="EU",
            jurisdiction="EU",
        ),
        # Group Z — UK regulatory surface (WQ-UNI-470)
        uk=_UKSurface(),
        # Group X — US FedRAMP cross-reference module (WQ-UNI-3083)
        fedramp=FedRAMPAssessmentEngine(
            control_writer=writer,
        ) if _FEDRAMP_AVAILABLE else None,
        # Group Y — CCPA regulatory surface (WQ-UNI-3084)
        ccpa=_CCPASurface(),
    )
