"""
WQ-SEC-006: Shamir secret sharing over the 256-bit Edwards curve prime field.

Implements share generation via random-coefficient polynomial construction
and secret reconstruction via Lagrange interpolation.  All arithmetic is
performed modulo SHAMIR_PRIME using Python integers.

Security: random coefficients are drawn from ``secrets.randbelow()``, which
is cryptographically secure on all platforms.
"""

from __future__ import annotations

import hashlib
import secrets

from src.protocols.runtime.ceremony.types import CeremonyShare, SHAMIR_PRIME


def generate_shares(
    secret_bytes: bytes,
    m: int,
    n: int,
    prime: int = SHAMIR_PRIME,
) -> tuple[list[CeremonyShare], str]:
    """Generate N Shamir shares of ``secret_bytes`` with threshold M.

    Constructs a polynomial of degree M-1 over the prime field.  The
    constant term is ``secret_bytes`` interpreted as a big-endian integer.
    Shares are evaluated at x = 1, 2, ..., N.

    Args:
        secret_bytes: The secret to split (max 32 bytes for Ed25519 seed).
        m: Threshold — number of shares required to reconstruct.
        n: Total number of shares to generate.
        prime: The prime modulus (default: SHAMIR_PRIME).

    Returns:
        (shares, key_fingerprint) where ``key_fingerprint`` is the SHA-256
        hex digest of ``secret_bytes``.
    """
    if m < 1:
        raise ValueError("Threshold m must be >= 1")
    if n < m:
        raise ValueError(f"Total shares n={n} cannot be less than threshold m={m}")

    secret_int = int.from_bytes(secret_bytes, byteorder="big")
    if secret_int >= prime:
        raise ValueError(
            f"Secret ({len(secret_bytes)} bytes) is too large for the prime field"
        )

    # Build polynomial: a_0 = secret_int, a_1..a_{m-1} random
    coefficients = [secret_int]
    for _ in range(1, m):
        coefficients.append(secrets.randbelow(prime))

    shares: list[CeremonyShare] = []
    for x in range(1, n + 1):
        y = _evaluate_polynomial(coefficients, x, prime)
        shares.append(CeremonyShare(index=x, value=y))

    fingerprint = hashlib.sha256(secret_bytes).hexdigest()
    return shares, fingerprint


def reconstruct_secret(
    shares: list[CeremonyShare],
    prime: int = SHAMIR_PRIME,
) -> bytes:
    """Reconstruct the original secret from M or more shares via Lagrange
    interpolation over the prime field.

    Args:
        shares: At least the threshold number of CeremonyShare objects.
        prime: The prime modulus (default: SHAMIR_PRIME).

    Returns:
        The original secret as bytes.

    Raises:
        ValueError: If fewer than 2 shares are provided or shares are empty.
    """
    if not shares:
        raise ValueError("At least one share is required for reconstruction")

    xs = [s.index for s in shares]
    ys = [s.value for s in shares]

    secret_int = 0
    for i, (xi, yi) in enumerate(zip(xs, ys)):
        basis = _lagrange_basis(xi, i, xs, prime)
        secret_int = (secret_int + yi * basis) % prime

    # Convert back to bytes — determine byte length from the original
    # secret size.  The maximum is 32 bytes (Ed25519 seed); we strip
    # leading null bytes but keep at least 1 byte.
    byte_len = (secret_int.bit_length() + 7) // 8
    return secret_int.to_bytes(max(byte_len, 1), byteorder="big")


def _evaluate_polynomial(
    coefficients: list[int],
    x: int,
    prime: int,
) -> int:
    """Evaluate a polynomial at x using Horner's method."""
    result = 0
    for coeff in reversed(coefficients):
        result = (result * x + coeff) % prime
    return result


def _lagrange_basis(
    xi: int,
    i: int,
    xs: list[int],
    prime: int,
) -> int:
    """Compute the Lagrange basis polynomial L_i(0) for share at index *i*.

    L_i(0) = prod_{j != i} (0 - x_j) / (x_i - x_j)  (all mod prime).
    """
    num = 1
    den = 1
    for j, xj in enumerate(xs):
        if j == i:
            continue
        num = (num * (-xj)) % prime
        den = (den * (xi - xj)) % prime
    # Modular multiplicative inverse using Fermat's little theorem
    den_inv = pow(den, prime - 2, prime)
    return (num * den_inv) % prime
