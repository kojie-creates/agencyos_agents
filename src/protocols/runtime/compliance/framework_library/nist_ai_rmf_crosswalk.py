"""NIST AI RMF crosswalk to EU AI Act / ISO 42001 / SOC 2 / GDPR.

Source of truth for cross-framework mappings. Downstream modules MUST
import from here rather than inline their own mappings.

WQ-UNI-3465.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CrosswalkEntry:
    nist_subcategory: str
    eu_ai_act_articles: tuple[str, ...]
    iso_42001_controls: tuple[str, ...]
    soc2_tsc_criteria: tuple[str, ...]
    gdpr_articles: tuple[str, ...]
    notes: str


CROSSWALK_TABLE: tuple[CrosswalkEntry, ...] = (
    CrosswalkEntry(
        nist_subcategory="Gv1.1",
        eu_ai_act_articles=("Art_1", "Art_3"),
        iso_42001_controls=("A.4.1", "A.4.2"),
        soc2_tsc_criteria=("CC1.1",),
        gdpr_articles=("Art_5",),
        notes="AI governance policy + lawful basis",
    ),
    CrosswalkEntry(
        nist_subcategory="Gv1.4",
        eu_ai_act_articles=("Art_17",),
        iso_42001_controls=("A.5.2",),
        soc2_tsc_criteria=("CC1.4", "CC1.5"),
        gdpr_articles=("Art_24",),
        notes="Roles, responsibilities, accountability",
    ),
    CrosswalkEntry(
        nist_subcategory="Gv4.1",
        eu_ai_act_articles=("Art_9",),
        iso_42001_controls=("A.6.1.2",),
        soc2_tsc_criteria=("CC3.1", "CC3.2"),
        gdpr_articles=("Art_35",),
        notes="Org risk culture + risk assessment process",
    ),
    CrosswalkEntry(
        nist_subcategory="Gv5.1",
        eu_ai_act_articles=("Art_26", "Art_50"),
        iso_42001_controls=("A.7.2",),
        soc2_tsc_criteria=("CC2.2", "CC2.3"),
        gdpr_articles=("Art_13", "Art_14"),
        notes="External stakeholder communication / transparency",
    ),
    CrosswalkEntry(
        nist_subcategory="Gv6.1",
        eu_ai_act_articles=("Art_25", "Art_25(4)"),
        iso_42001_controls=("A.5",),
        soc2_tsc_criteria=("CC9.2",),
        gdpr_articles=("Art_28",),
        notes="Supply-chain / provider-deployer responsibilities (canonical example)",
    ),
    CrosswalkEntry(
        nist_subcategory="Mp1.1",
        eu_ai_act_articles=("Art_6", "Art_7"),
        iso_42001_controls=("A.6.1.1",),
        soc2_tsc_criteria=("CC3.1",),
        gdpr_articles=("Art_35",),
        notes="Intended-use context categorization",
    ),
    CrosswalkEntry(
        nist_subcategory="Mp2.3",
        eu_ai_act_articles=("Art_13",),
        iso_42001_controls=("A.7.3",),
        soc2_tsc_criteria=("CC2.1",),
        gdpr_articles=("Art_13",),
        notes="System purpose documentation for users",
    ),
    CrosswalkEntry(
        nist_subcategory="Mp4.1",
        eu_ai_act_articles=("Art_9", "Art_15"),
        iso_42001_controls=("A.6.2.2",),
        soc2_tsc_criteria=("CC7.1",),
        gdpr_articles=("Art_32",),
        notes="Approach to mapping AI risks (accuracy/robustness)",
    ),
    CrosswalkEntry(
        nist_subcategory="Mp5.1",
        eu_ai_act_articles=("Art_9",),
        iso_42001_controls=("A.6.1.3",),
        soc2_tsc_criteria=("CC3.3", "CC3.4"),
        gdpr_articles=("Art_35",),
        notes="Impact assessment to individuals/groups/society",
    ),
    CrosswalkEntry(
        nist_subcategory="Me2.7",
        eu_ai_act_articles=("Art_15",),
        iso_42001_controls=("A.6.2.5",),
        soc2_tsc_criteria=("CC7.2", "PI1.4"),
        gdpr_articles=("Art_32",),
        notes="Security & resilience evaluation",
    ),
    CrosswalkEntry(
        nist_subcategory="Me2.8",
        eu_ai_act_articles=("Art_13", "Art_50"),
        iso_42001_controls=("A.7.3",),
        soc2_tsc_criteria=("CC2.1",),
        gdpr_articles=("Art_13", "Art_14"),
        notes="Transparency & accountability examined",
    ),
    CrosswalkEntry(
        nist_subcategory="Me2.10",
        eu_ai_act_articles=("Art_10",),
        iso_42001_controls=("A.7.4",),
        soc2_tsc_criteria=(
            "P1.1",
            "P2.1",
            "P3.1",
            "P4.1",
            "P5.1",
            "P6.1",
            "P7.1",
            "P8.1",
        ),
        gdpr_articles=("Art_35",),
        notes="Privacy risk examined (data governance, canonical example)",
    ),
    CrosswalkEntry(
        nist_subcategory="Me2.11",
        eu_ai_act_articles=("Art_10(2)(g)",),
        iso_42001_controls=("A.6.2.4",),
        soc2_tsc_criteria=("PI1.1",),
        gdpr_articles=("Art_22",),
        notes="Fairness & bias evaluation (canonical example)",
    ),
    CrosswalkEntry(
        nist_subcategory="Me2.12",
        eu_ai_act_articles=("Art_13(3)(b)(v)",),
        iso_42001_controls=("A.6.2.7",),
        soc2_tsc_criteria=("CC7.2",),
        gdpr_articles=("Art_5(1)(d)",),
        notes="Environmental impact / model degradation",
    ),
    CrosswalkEntry(
        nist_subcategory="Me3.2",
        eu_ai_act_articles=("Art_14",),
        iso_42001_controls=("A.6.2.6",),
        soc2_tsc_criteria=("CC5.2",),
        gdpr_articles=("Art_22(3)",),
        notes="Human oversight feedback mechanisms",
    ),
    CrosswalkEntry(
        nist_subcategory="Mn1.2",
        eu_ai_act_articles=("Art_72", "Art_20"),
        iso_42001_controls=("A.8.2",),
        soc2_tsc_criteria=("CC7.3",),
        gdpr_articles=("Art_33",),
        notes="Continuous monitoring of deployed system",
    ),
    CrosswalkEntry(
        nist_subcategory="Mn2.2",
        eu_ai_act_articles=("Art_20",),
        iso_42001_controls=("A.8.3",),
        soc2_tsc_criteria=("CC8.1",),
        gdpr_articles=("Art_5(2)",),
        notes="Mechanisms to sustain value of system",
    ),
    CrosswalkEntry(
        nist_subcategory="Mn3.1",
        eu_ai_act_articles=("Art_16", "Art_17"),
        iso_42001_controls=("A.9.2",),
        soc2_tsc_criteria=("CC7.5",),
        gdpr_articles=("Art_24",),
        notes="AI risks/benefits from third-party resources",
    ),
    CrosswalkEntry(
        nist_subcategory="Mn4.1",
        eu_ai_act_articles=("Art_72",),
        iso_42001_controls=("A.8.2",),
        soc2_tsc_criteria=("CC7.3", "CC7.4"),
        gdpr_articles=("Art_33",),
        notes="Post-deployment monitoring outputs tracked",
    ),
    CrosswalkEntry(
        nist_subcategory="Mn4.3",
        eu_ai_act_articles=("Art_73",),
        iso_42001_controls=("A.9",),
        soc2_tsc_criteria=("CC7.4",),
        gdpr_articles=("Art_33", "Art_34"),
        notes="Incident response & disclosure (canonical example)",
    ),
)


_FRAMEWORK_FIELDS = {
    "eu_ai_act": "eu_ai_act_articles",
    "iso_42001": "iso_42001_controls",
    "soc2": "soc2_tsc_criteria",
    "gdpr": "gdpr_articles",
}


def get_crosswalk_for_nist(subcategory: str) -> CrosswalkEntry | None:
    """Forward lookup by NIST subcategory ID (case-sensitive exact match).

    Returns None if not present. Does not raise.
    """
    for entry in CROSSWALK_TABLE:
        if entry.nist_subcategory == subcategory:
            return entry
    return None


def get_nist_subcategories_for_framework(
    framework_id: str, control_id: str
) -> tuple[str, ...]:
    """Reverse lookup. framework_id ∈ {'eu_ai_act','iso_42001','soc2','gdpr'}.

    Returns a tuple of NIST subcategory IDs whose entry contains control_id
    in the corresponding field. Empty tuple if none. Raises ValueError on
    unknown framework_id.
    """
    field_name = _FRAMEWORK_FIELDS.get(framework_id)
    if field_name is None:
        raise ValueError(f"unknown framework_id: {framework_id!r}")
    matches: list[str] = []
    for entry in CROSSWALK_TABLE:
        if control_id in getattr(entry, field_name):
            matches.append(entry.nist_subcategory)
    return tuple(matches)


def list_all_crosswalks() -> tuple[CrosswalkEntry, ...]:
    """Returns the full immutable crosswalk table in declaration order."""
    return CROSSWALK_TABLE
