"""
Capability target permission strings for WQ-UNI-3212 IAM capability lookup.

Frozen tuples — one per cloud — listing canonical permission strings that
constitute "armed AI invocation capability" for the §3 design lock. Module
is import-only; no runtime state.
"""

from __future__ import annotations


AWS_TARGETS: tuple[str, ...] = (
    "bedrock:InvokeModel",
    "bedrock:InvokeModelWithResponseStream",
    "sagemaker:InvokeEndpoint",
    "sagemaker:InvokeEndpointAsync",
    "sagemaker:CreateInferenceComponent",
)

GCP_TARGETS: tuple[str, ...] = (
    "aiplatform.endpoints.predict",
    "aiplatform.endpoints.streamGenerateContent",
    "aiplatform.endpoints.computeTokens",
    "ml.models.predict",
    "ml.versions.predict",
)

AZURE_TARGETS: tuple[str, ...] = (
    "Microsoft.CognitiveServices/accounts/OpenAI/deployments/*/inference/*",
    "Microsoft.CognitiveServices/accounts/*/listKeys/action",
    "Microsoft.MachineLearningServices/workspaces/onlineEndpoints/*/score/action",
    "Microsoft.CognitiveServices/*",
)
