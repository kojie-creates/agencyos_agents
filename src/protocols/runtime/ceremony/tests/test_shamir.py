"""
WQ-SEC-006: Unit tests for Shamir secret sharing (shamir.py).

Uses fixed test vectors — no random secrets.
"""

from __future__ import annotations

import hashlib

import pytest

from src.protocols.runtime.ceremony.shamir import generate_shares, reconstruct_secret
from src.protocols.runtime.ceremony.types import CeremonyShare, SHAMIR_PRIME


# Fixed 32-byte test secret (deterministic — not a real key).
# Must fit within SHAMIR_PRIME (~252 bits), so most-significant byte is 0x01.
TEST_SECRET = bytes([1]) + b"\xab" * 31
TEST_FINGERPRINT = hashlib.sha256(TEST_SECRET).hexdigest()


class TestGenerateShares:
    """Share generation tests."""

    def test_generate_2of3(self):
        """Generate 3 shares with threshold 2."""
        shares, fp = generate_shares(TEST_SECRET, m=2, n=3)
        assert len(shares) == 3
        assert all(isinstance(s, CeremonyShare) for s in shares)
        assert [s.index for s in shares] == [1, 2, 3]
        assert fp == TEST_FINGERPRINT

    def test_generate_3of5(self):
        """Generate 5 shares with threshold 3."""
        shares, fp = generate_shares(TEST_SECRET, m=3, n=5)
        assert len(shares) == 5
        assert [s.index for s in shares] == [1, 2, 3, 4, 5]
        assert fp == TEST_FINGERPRINT

    def test_generate_1of1(self):
        """Degenerate case: M=N=1."""
        shares, fp = generate_shares(TEST_SECRET, m=1, n=1)
        assert len(shares) == 1
        assert shares[0].index == 1

    def test_generate_m_greater_than_n_raises(self):
        """M > N should raise ValueError."""
        with pytest.raises(ValueError):
            generate_shares(TEST_SECRET, m=5, n=3)

    def test_generate_m_zero_raises(self):
        """M < 1 should raise ValueError."""
        with pytest.raises(ValueError):
            generate_shares(TEST_SECRET, m=0, n=3)

    def test_generate_secret_too_large_raises(self):
        """Secret larger than prime should raise ValueError."""
        too_large = b"\xff" * 32  # 256-bit max, exceeds ~252-bit prime
        with pytest.raises(ValueError):
            generate_shares(too_large, m=2, n=3)

    def test_different_secrets_different_shares(self):
        """Two distinct secrets produce different share values."""
        secret_a = TEST_SECRET
        secret_b = bytes([2]) + b"\xcd" * 31
        shares_a, _ = generate_shares(secret_a, m=2, n=3)
        shares_b, _ = generate_shares(secret_b, m=2, n=3)
        assert shares_a != shares_b


class TestReconstructSecret:
    """Secret reconstruction tests."""

    def test_reconstruct_2of3_any_two(self):
        """Reconstruct from any 2 of 3 shares."""
        shares, _ = generate_shares(TEST_SECRET, m=2, n=3)
        # Use shares 1 and 2
        secret = reconstruct_secret([shares[0], shares[1]])
        assert secret == TEST_SECRET
        # Use shares 1 and 3
        secret = reconstruct_secret([shares[0], shares[2]])
        assert secret == TEST_SECRET
        # Use shares 2 and 3
        secret = reconstruct_secret([shares[1], shares[2]])
        assert secret == TEST_SECRET

    def test_reconstruct_3of5_any_three(self):
        """Reconstruct from any 3 of 5 shares."""
        shares, _ = generate_shares(TEST_SECRET, m=3, n=5)
        secret = reconstruct_secret([shares[0], shares[1], shares[2]])
        assert secret == TEST_SECRET

    def test_reconstruct_1of1(self):
        """Degenerate case: M=N=1."""
        shares, _ = generate_shares(TEST_SECRET, m=1, n=1)
        secret = reconstruct_secret([shares[0]])
        assert secret == TEST_SECRET

    def test_reconstruct_all_shares(self):
        """Reconstruct using all N shares (N > M)."""
        shares, _ = generate_shares(TEST_SECRET, m=2, n=5)
        secret = reconstruct_secret(shares)
        assert secret == TEST_SECRET

    def test_reconstruct_m_equals_n(self):
        """Reconstruct when M=N (all shares required)."""
        shares, _ = generate_shares(TEST_SECRET, m=3, n=3)
        secret = reconstruct_secret(shares)
        assert secret == TEST_SECRET

    def test_reconstruct_insufficient_shares(self):
        """Reconstruction with fewer than M shares fails gracefully."""
        shares, _ = generate_shares(TEST_SECRET, m=2, n=3)
        # Only one share — reconstruction succeeds mathematically but
        # produces the wrong secret (polynomial under-defined).
        # The fingerprint check catches this — the test verifies the
        # secret does NOT match.
        secret = reconstruct_secret([shares[0]])
        assert secret != TEST_SECRET

    def test_reconstruct_empty_shares_raises(self):
        """Empty share list raises ValueError."""
        with pytest.raises(ValueError):
            reconstruct_secret([])

    def test_fingerprint_match_after_reconstruct(self):
        """SHA-256 of reconstructed secret matches original fingerprint."""
        shares, fp_orig = generate_shares(TEST_SECRET, m=2, n=3)
        secret = reconstruct_secret([shares[0], shares[1]])
        assert hashlib.sha256(secret).hexdigest() == fp_orig
