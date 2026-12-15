"""
WQ-UNI-192 Credential Resolver Shim — WQ-UNI-201
=================================================
Governed artifact — do not modify without architectural review.

Authority:
  context/governance/alert_delivery_transport_contract.md §4
  context/governance/governance_authorization_contract.md (WQ-UNI-192)

Responsibility:
  This module is a **contract-boundary shim**, not a credential store.
  It exposes the `resolve_credential_reference()` entry point that adapters
  will use to obtain real credential material at construction time.

  Per alert_delivery_transport_contract.md §4.3 / §10 non-blocking 1:

    > If WQ-UNI-192 is not yet wired when this contract lands, the
    > dispatcher MUST fail-closed at module import with a typed error
    > stating the resolver is unavailable. No fallback to env-vars, no
    > inline credentials, no "degraded mode."

  Therefore every call into this module currently raises
  `CredentialResolverUnavailable`. Once WQ-UNI-192 ships, its resolver is
  wired through here; until then, the shim guarantees fail-closed behaviour.

Hard lines (contract §4):
  * Does NOT read environment variables.
  * Does NOT accept inline credential strings.
  * Does NOT provide a "development" or "test" backdoor.
  * Does NOT accept credential_ref without the "wq_uni_192://" scheme prefix.
  * Raises a distinct typed failure for non-wq_uni_192 schemes so the
    registry loader can surface "unsupported scheme" as a load-time error
    distinct from "resolver unavailable".
"""

from __future__ import annotations

from typing import Any, Dict

#: The single supported credential-reference scheme (contract §4.1).
CREDENTIAL_SCHEME: str = "wq_uni_192://"


class CredentialResolverError(RuntimeError):
    """
    Base class for credential-resolver failures.

    Concrete subclasses:
      - CredentialResolverUnavailable   — WQ-UNI-192 has not yet shipped.
      - UnsupportedCredentialScheme     — credential_ref uses a non-wq_uni_192 scheme.
      - MalformedCredentialReference    — credential_ref is None/empty/non-string.
    """


class CredentialResolverUnavailable(CredentialResolverError):
    """
    Raised when WQ-UNI-192's credential resolver is not yet wired.

    Per contract §4.3, OBEXGATE does NOT fall back to environment variables
    or inline credentials. This exception fails-closed at adapter
    construction time so that no transport can be registered with
    unresolved credentials.
    """


class UnsupportedCredentialScheme(CredentialResolverError):
    """
    Raised when a credential_ref uses a scheme other than "wq_uni_192://".

    This is distinct from CredentialResolverUnavailable: it indicates the
    reference itself is not permissible under the contract, regardless of
    whether WQ-UNI-192 is wired.
    """


class MalformedCredentialReference(CredentialResolverError):
    """Raised when credential_ref is None, empty, or not a string."""


def resolve_credential_reference(credential_ref: str) -> Dict[str, Any]:
    """
    Resolve an opaque `wq_uni_192://` credential reference to concrete
    credential material.

    Current behaviour (WQ-UNI-192 not yet wired) — ALL calls fail-closed:

      * credential_ref is None / empty / non-string
            -> MalformedCredentialReference
      * credential_ref does not begin with "wq_uni_192://"
            -> UnsupportedCredentialScheme
      * credential_ref begins with "wq_uni_192://"
            -> CredentialResolverUnavailable

    Adapter factories SHOULD let the exception propagate; the registry
    loader surfaces any resolver failure as a TransportRegistryError at
    load time so the process fails closed at module import rather than at
    first dispatch.
    """
    if not isinstance(credential_ref, str) or not credential_ref.strip():
        raise MalformedCredentialReference(
            f"credential_ref must be a non-empty string; got {credential_ref!r}"
        )

    if not credential_ref.startswith(CREDENTIAL_SCHEME):
        raise UnsupportedCredentialScheme(
            f"credential_ref {credential_ref!r} does not use the "
            f"required scheme {CREDENTIAL_SCHEME!r} "
            f"(alert_delivery_transport_contract §4.1)."
        )

    raise CredentialResolverUnavailable(
        f"WQ-UNI-192 credential resolver is not wired; cannot resolve "
        f"{credential_ref!r}. Per alert_delivery_transport_contract §4.3, "
        f"OBEXGATE fails-closed when the resolver is unavailable. No "
        f"environment-variable fallback, no inline credentials, no "
        f"degraded mode."
    )


__all__ = [
    "CREDENTIAL_SCHEME",
    "CredentialResolverError",
    "CredentialResolverUnavailable",
    "UnsupportedCredentialScheme",
    "MalformedCredentialReference",
    "resolve_credential_reference",
]
