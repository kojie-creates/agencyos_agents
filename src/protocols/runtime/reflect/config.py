"""Default configuration constants for the Reflect package.

Asymmetric scoring defaults used by TrustCalibrator and DriftDetector.
Constants may be overridden at runtime by passing a config dict to the
relevant constructors.
"""

# -- trust calibration defaults ----------------------------------------------

# Default formula: trust *= (1 - severity)^2.
# When severity is 1.0, factor is 0.0 (full trust wiped).
# When severity is 0.0, factor is 1.0 (no change).
VIOLATION_DECAY_FACTOR: str = "(1 - severity)^2"

# Default increment: trust += severity * 0.1.
# A severity-1.0 success adds 0.1; a severity-0.0 success adds 0.0.
SUCCESS_INCREMENT_FACTOR: str = "severity * 0.1"

# Rolling trust calculation window in days.
TRUST_WINDOW_DAYS: int = 30

# -- drift dimensions --------------------------------------------------------
DRIFT_DIMENSIONS: list[str] = [
    "action",
    "target",
    "temporal",
    "outcome",
    "semantic",
]

# -- reviewer-monitor dimensions ---------------------------------------------
REVIEWER_DIMENSIONS: list[str] = [
    "overrides_increasing",
    "time_to_review",
    "consistency_score",
    "fatigue_indicator",
]

# -- drift severity threshold ------------------------------------------------
# Signals with severity above this value are flagged as actionable drift.
DRIFT_SEVERITY_THRESHOLD: float = 0.3
