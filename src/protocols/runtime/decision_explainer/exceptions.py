"""
Decision Explainer exceptions — WQ-UNI-005.
"""


class DecisionExplainerError(Exception):
    """
    Raised when explainer encounters missing, None, or otherwise
    unverifiable data that prevents a deterministic explanation.
    """

    pass
