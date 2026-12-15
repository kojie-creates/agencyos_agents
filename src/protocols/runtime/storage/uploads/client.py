"""
R2 client wiring (env-driven) — WQ-UNI-3030.

Reads R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET,
R2_REGION from env. Single bucket. AES-256 SSE enforced at put-object
boundary (see primitives.put_object).

Cloudflare R2 is S3-compatible; we use boto3 with a custom endpoint URL.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Optional

import boto3
from botocore.config import Config


class R2ConfigError(RuntimeError):
    """Raised when required R2 env vars are missing or empty."""


_REQUIRED_ENV = (
    "R2_ACCOUNT_ID",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
    "R2_BUCKET",
    "R2_REGION",
)


@dataclass(frozen=True)
class R2Client:
    """Thin wrapper bundling the boto3 S3 client with the bucket name + region."""

    bucket: str
    region: str
    s3: Any  # boto3 S3 client

    def jurisdiction(self) -> str:
        """Return UPLOAD_JURISDICTION env, falling back to region."""
        return os.environ.get("UPLOAD_JURISDICTION") or self.region


def _read_env() -> dict:
    missing = [name for name in _REQUIRED_ENV if not os.environ.get(name)]
    if missing:
        raise R2ConfigError(
            f"Missing required R2 env vars: {', '.join(missing)}. "
            f"See .env.example for the full list."
        )
    return {name: os.environ[name] for name in _REQUIRED_ENV}


def r2_client(*, _boto_module: Optional[Any] = None) -> R2Client:
    """
    Build and return an R2Client.

    Reads env on every call (no module-level cache); callers may memoise.
    Missing env vars raise R2ConfigError with a clear message.

    Parameters
    ----------
    _boto_module:
        Test seam — when provided, used in place of the real boto3 module
        so tests can substitute an in-memory fake.
    """
    env = _read_env()
    account_id = env["R2_ACCOUNT_ID"]
    bucket = env["R2_BUCKET"]
    region = env["R2_REGION"]

    boto_mod = _boto_module if _boto_module is not None else boto3
    endpoint = f"https://{account_id}.r2.cloudflarestorage.com"

    s3 = boto_mod.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=env["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=env["R2_SECRET_ACCESS_KEY"],
        region_name=region,
        config=Config(signature_version="s3v4"),
    )
    return R2Client(bucket=bucket, region=region, s3=s3)
