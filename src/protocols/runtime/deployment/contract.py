"""
DeploymentContract - WQ-305.

Declares the minimum guarantees that must hold for a deployment to be
considered securely isolated. Infrastructure-agnostic: the contract
describes *what* must be guaranteed, not *how* infrastructure enforces it.

Constraints:
    - No cloud-provider SDK imports
    - No infrastructure-specific logic
    - Contract is read-only at runtime; callers validate against it
"""

from __future__ import annotations

import enum
from dataclasses import dataclass


class DeploymentMode(str, enum.Enum):
    """
    Deployment isolation mode.

    single_org  - Only one organisation's data is ever present in this
                  deployment. Cross-org isolation is trivially guaranteed
                  by the deployment boundary itself.
    multi_org   - Multiple organisations share compute. Runtime isolation
                  checks (org_id tagging, scoped memory queries) are
                  REQUIRED and enforced by the validator.
    """

    single_org = "single-org"
    multi_org = "multi-org"


class SovereigntyMode(str, enum.Enum):
    """
    Deployment sovereignty classification per WQ-UNI-462 / EVF-8.

    indigenous_sovereign - Indigenous authority controls infrastructure or
                           governance. Requires topology Tier 1 or Tier 2.
                           cross_region_movement_allowed must be False;
                           permitted_regions must be constrained to the
                           authority's jurisdiction.
    general_purpose      - Standard cloud deployment permitted. No sovereignty
                           constraints beyond standard regulatory compliance.
    mixed                - Mixed context: some data elements carry indigenous
                           sovereignty requirements within a predominantly
                           non-indigenous deployment. EVF-8 evaluates at the
                           stricter (indigenous_sovereign) threshold.
    """

    indigenous_sovereign = "indigenous_sovereign"
    general_purpose = "general_purpose"
    mixed = "mixed"


@dataclass(frozen=True)
class DeploymentContract:
    """
    Minimum deployment guarantee declarations.

    Fields:
        deployment_mode:              How many organisations share this deployment.
        org_isolation:                True when memory and state access is scoped to a
                                      single org_id per request. Must be True for
                                      multi_org deployments.
        data_separation:              True when persistent data (memory store,
                                      snapshots, audit log) is partitioned by org_id.
                                      Must be True for multi_org deployments.
        environment_scoped:           True when environment_id is uniquely assigned
                                      per deployment instance, preventing environment
                                      bleed between staging/production.
        cross_org_access_allowed:     Must always be False. Present so validators
                                      can assert the contract forbids cross-org reads.
        permitted_regions:            Tuple of region codes permitted for this
                                      deployment. Execution in a region not in this
                                      tuple is out-of-scope. Empty means all regions
                                      are permitted (default allowlist).
        cross_region_movement_allowed: True when data may be processed in a
                                      different region than its origin. Must be False
                                      for sovereign deployments.
        sovereignty_mode:             Sovereignty classification per SovereigntyMode.
                                      GENERAL_PURPOSE by default.
        indigenous_authority_id:      Identifier for the Indigenous authority when
                                      sovereignty_mode is INDIGENOUS_SOVEREIGN or MIXED.
                                      None for GENERAL_PURPOSE. Used to resolve permitted
                                      jurisdiction from authority registry.
        data_classification_level:    Highest data classification level present in the
                                      deployment. Used by EVF-8 to determine storage
                                      topology constraints. None if unclassified.
    """

    deployment_mode: DeploymentMode
    org_isolation: bool
    data_separation: bool
    environment_scoped: bool
    cross_org_access_allowed: bool = False
    permitted_regions: tuple[str, ...] = ()       # WQ-UNI-289: region allowlist
    cross_region_movement_allowed: bool = False   # WQ-UNI-289: cross-region data
    sovereignty_mode: SovereigntyMode = SovereigntyMode.general_purpose     # WQ-UNI-483
    indigenous_authority_id: str | None = None     # WQ-UNI-483
    data_classification_level: str | None = None   # WQ-UNI-483

    def is_valid_for_mode(self) -> bool:
        """
        Return True when the contract fields are consistent with
        deployment_mode and sovereignty_mode.

        For multi_org:  org_isolation and data_separation must both be
                        True; cross_org_access_allowed must be False.
        For single_org: cross_org_access_allowed must be False.

        For indigenous_sovereign: cross_region_movement_allowed must be
                        False and permitted_regions must be non-empty
                        (constrained to authority jurisdiction).
        """
        if self.cross_org_access_allowed:
            return False
        if self.deployment_mode == DeploymentMode.multi_org:
            if not (self.org_isolation and self.data_separation):
                return False
        if self.sovereignty_mode == SovereigntyMode.indigenous_sovereign:
            if self.cross_region_movement_allowed:
                return False
            if not self.permitted_regions:
                return False
        if self.sovereignty_mode in (
            SovereigntyMode.indigenous_sovereign,
            SovereigntyMode.mixed,
        ):
            if not self.indigenous_authority_id:
                return False
        return True

    def to_dict(self) -> dict:
        return {
            "deployment_mode": self.deployment_mode.value,
            "org_isolation": self.org_isolation,
            "data_separation": self.data_separation,
            "environment_scoped": self.environment_scoped,
            "cross_org_access_allowed": self.cross_org_access_allowed,
            "permitted_regions": self.permitted_regions,
            "cross_region_movement_allowed": self.cross_region_movement_allowed,
            "sovereignty_mode": self.sovereignty_mode.value,
            "indigenous_authority_id": self.indigenous_authority_id,
            "data_classification_level": self.data_classification_level,
        }
