"""
Secret/PII redaction for discovery evidence (WQ-UNI-3560).

Pure, dependency-free redaction applied at two choke points:

  1. Capture time -- ``ScannerEngine.run_scan`` redacts every agent a
     provider returns before dedup / ScanResult assembly.
  2. Persistence gate (defence in depth) -- ``persistence.write_inventory``
     and ``persistence.write_diff`` redact agent payloads before
     serialization, protecting agents constructed outside the engine.

Pattern classes, applied in order with first match winning
(architect design WQ-UNI-3560 section 2.3):

    key-name       value under a secret-indicator key name
    secret-format  known secret shapes (sk-/AKIA/ghp_/xox/JWT/PEM/Bearer),
                   replaced in place so surrounding evidence survives
    high-entropy   long base64/hex-like strings with Shannon entropy
                   >= 4.0 bits/char, skipped for safe keys (hash/digest/
                   signature/prefix and ``*_id`` identifier keys -- design
                   section 7: the allowlist is the correct fix for
                   identifier collisions)
    email          RFC-lite email addresses; skipped for safe keys and
                   ``agent_name``, because cloud-scanner principals
                   (gcp.py vertex_invoke, aws.py bedrock_invoke) are
                   email-shaped and principal names are discovery
                   evidence, not PII (design section 2.3)

Marker format: ``[REDACTED:<pattern-class>]``. Key names are always
preserved -- evidence keeps its governance meaning ("an OpenAI key exists
here") while losing the secret. IPs, hostnames, ports, endpoints, ARNs,
and principal names are NOT redacted: they ARE the discovery evidence.

Redaction is deterministic and idempotent: markers match none of the
pattern classes, so ``redact(redact(x)) == redact(x)``.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import replace
from typing import Any

from src.protocols.runtime.discovery.schema import DiscoveredAgent


_MARKER_KEY_NAME = "[REDACTED:key-name]"
_MARKER_SECRET_FORMAT = "[REDACTED:secret-format]"
_MARKER_HIGH_ENTROPY = "[REDACTED:high-entropy]"
_MARKER_EMAIL = "[REDACTED:email]"

# Secret-indicator key names (case-insensitive substring match).
_KEY_INDICATOR_RE = re.compile(
    r"api[_-]?key|secret|token|password|passwd|credential|authorization"
    r"|bearer|private[_-]?key",
    re.IGNORECASE,
)

# Known secret value formats. PEM listed first so its multi-line body is
# consumed as one block before shorter patterns can match inside it.
_SECRET_FORMAT_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|sk-[A-Za-z0-9_-]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|ghp_[A-Za-z0-9]{36}"
    r"|xox[baprs]-[A-Za-z0-9-]{4,}"
    r"|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
    r"|Bearer\s+[A-Za-z0-9._~+/=-]{8,}"
)

# Safe-key allowlist: non-reversible identifiers required for dedup and
# identity (e.g. api_key_inventory key_hash_prefix, sha256 agent ids).
_SAFE_KEY_RE = re.compile(r"hash|digest|signature|prefix", re.IGNORECASE)

# The email class is additionally exempt for agent_name: cloud scanners
# use the invoking principal (often email-shaped) as the agent name.
_EMAIL_EXEMPT_KEYS = frozenset({"agent_name"})

# High-entropy candidates must look like a bare token: base64/hex charset
# only. This is also the false-positive guard -- ISO timestamps, ARNs and
# URLs all contain ``:`` and are structurally excluded.
_TOKEN_CHARSET_RE = re.compile(r"[A-Za-z0-9+/=_-]+\Z")

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

_ENTROPY_MIN_LENGTH = 20
_ENTROPY_THRESHOLD_BITS_PER_CHAR = 4.0


def _shannon_entropy(value: str) -> float:
    """Shannon entropy of *value* in bits per character."""
    length = len(value)
    return -sum(
        (count / length) * math.log2(count / length)
        for count in Counter(value).values()
    )


def _is_safe_key(key: str) -> bool:
    return key.endswith("_id") or bool(_SAFE_KEY_RE.search(key))


def _is_high_entropy(key: str, value: str) -> bool:
    if _is_safe_key(key):
        return False
    if len(value) < _ENTROPY_MIN_LENGTH:
        return False
    if not _TOKEN_CHARSET_RE.match(value):
        return False
    return _shannon_entropy(value) >= _ENTROPY_THRESHOLD_BITS_PER_CHAR


def redact_value(key: str, value: str) -> str:
    """Redact *value* (found under *key*) per the pattern classes.

    Returns the value unchanged when nothing matches. Empty values are
    returned as-is: redacting them would fabricate a secret's existence.
    """
    if not value:
        return value
    if _KEY_INDICATOR_RE.search(key):
        return _MARKER_KEY_NAME
    substituted = _SECRET_FORMAT_RE.sub(_MARKER_SECRET_FORMAT, value)
    if substituted != value:
        # Email substitution still applies to the remainder so a second
        # pass finds nothing new (idempotence).
        return _sub_emails(key, substituted)
    if _is_high_entropy(key, value):
        return _MARKER_HIGH_ENTROPY
    return _sub_emails(key, value)


def _sub_emails(key: str, value: str) -> str:
    if key in _EMAIL_EXEMPT_KEYS or _is_safe_key(key):
        return value
    return _EMAIL_RE.sub(_MARKER_EMAIL, value)


def redact_mapping(data: dict) -> dict:
    """Return a copy of *data* with string leaves redacted.

    Nested dicts, lists, and tuples are traversed recursively; structure
    and key names are always preserved. Non-string leaves pass through.
    """
    return {key: _redact_node(key, value) for key, value in data.items()}


def _redact_node(key: str, node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _redact_node(k, v) for k, v in node.items()}
    if isinstance(node, list):
        return [_redact_node(key, item) for item in node]
    if isinstance(node, tuple):
        return tuple(_redact_node(key, item) for item in node)
    if isinstance(node, str):
        return redact_value(key, node)
    return node


def redact_agent(agent: DiscoveredAgent) -> DiscoveredAgent:
    """Return a redacted copy of *agent*, or *agent* itself when clean.

    Touches ``metadata``, ``endpoint``, and ``agent_name``. The frozen
    input is never mutated (``dataclasses.replace`` builds the copy);
    when nothing matched the same object is returned (identity fast-path).
    """
    metadata = redact_mapping(agent.metadata) if agent.metadata else agent.metadata
    endpoint = (
        redact_value("endpoint", agent.endpoint)
        if agent.endpoint is not None
        else None
    )
    agent_name = redact_value("agent_name", agent.agent_name)
    if (
        metadata == agent.metadata
        and endpoint == agent.endpoint
        and agent_name == agent.agent_name
    ):
        return agent
    return replace(
        agent, metadata=metadata, endpoint=endpoint, agent_name=agent_name
    )
