"""
WQ-UNI-295.0 — Role signing-key provisioning
==============================================
Persistent per-role Ed25519 keypairs for architect and product_steward.

Required by WQ-UNI-295.2 (genesis-chain countersignature) per Witness tetrad
rule (author is not verifier).

Design authority: team/handoffs/WQ-UNI-295.0_architect_design.md

Key policies:
  - Private keys live under ``runtime_state/role_keys/`` (gitignored volatile).
  - Public keys live under ``context/governance/dispatch_ledger_keys/`` and
    follow the format declared in that directory's README (64 lowercase hex
    plus optional single trailing newline).
  - Filename pattern: ``<role>-<key_id>.{key,pub}``.
  - Key ID scheme: first 8 hex chars of the Ed25519 public key, lowercase
    (PS ratification note #2692, 2026-04-20).
  - Private-key permissions: POSIX ``0o600``. Windows: no chmod call; a
    non-fatal ``warnings.warn()`` is emitted (PS ratification note #2692).
  - No module-level singleton: ``RoleSigner`` is constructed per call from
    on-disk material. ``RoleSigner`` is a distinct type from
    ``runtime.state.crypto_signer.CryptoSigner``.

Bootstrap CLI:
    python -m runtime.state.role_keys bootstrap [--role ROLE] [--force]
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Literal, Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

Role = Literal["architect", "product_steward"]

_VALID_ROLES: tuple[Role, ...] = ("architect", "product_steward")

# Repo-relative anchor paths. Tests monkeypatch these constants to redirect
# writes into tmp_path. Resolved relative to this file so the module works
# regardless of the caller's cwd.
_REPO_ROOT = Path(__file__).resolve().parents[2]
PRIVATE_KEY_DIR: Path = _REPO_ROOT / "runtime_state" / "role_keys"
PUBLIC_KEY_DIR: Path = _REPO_ROOT / "context" / "governance" / "dispatch_ledger_keys"


class RoleKeyNotProvisioned(Exception):
    """Raised by get_role_signer when on-disk key material is absent."""

    def __init__(self, role: str, expected_dir: Path) -> None:
        super().__init__(
            f"Role key not provisioned for {role!r}; expected material "
            f"under {expected_dir}"
        )
        self.role = role
        self.expected_dir = expected_dir


class RoleKeyAlreadyProvisioned(Exception):
    """Raised by generate_role_keypair / bootstrap when a target path exists."""

    def __init__(self, role: str, existing_path: Path) -> None:
        super().__init__(
            f"Role key already provisioned for {role!r}: {existing_path} "
            f"exists; refusing to overwrite"
        )
        self.role = role
        self.existing_path = existing_path


@dataclass(frozen=True)
class RoleKeypairMaterial:
    role: Role
    key_id: str
    public_key_hex: str
    private_key_path: Path
    public_key_path: Path


def _validate_role(role: str) -> Role:
    if role not in _VALID_ROLES:
        raise ValueError(
            f"Unknown role {role!r}; valid roles: {sorted(_VALID_ROLES)}"
        )
    return role  # type: ignore[return-value]


def _atomic_write(target: Path, data: bytes, *, private: bool) -> None:
    """Write ``data`` atomically to ``target``.

    Uses a tempfile in the same directory + ``os.replace``. For private
    files, POSIX sets ``0o600``; on Windows a warning is emitted.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=target.name + ".", suffix=".tmp", dir=str(target.parent)
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if private:
            if os.name == "posix":
                os.chmod(tmp_name, 0o600)
            else:
                warnings.warn(
                    f"Private key file {target} written without POSIX 0o600 "
                    "permissions (non-POSIX platform); protect via filesystem "
                    "ACLs.",
                    stacklevel=2,
                )
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _compute_key_id(public_key_hex: str) -> str:
    return public_key_hex[:8].lower()


def generate_role_keypair(
    role: Role,
    *,
    seed: Optional[bytes] = None,
    key_id: Optional[str] = None,
) -> RoleKeypairMaterial:
    """Generate and persist a role-bound Ed25519 keypair.

    ``seed=None`` uses the OS RNG. A 32-byte ``seed`` produces a deterministic
    key via ``Ed25519PrivateKey.from_private_bytes`` (test-fixture only).
    Any other seed length is rejected.

    The resulting ``<role>-<key_id>.key`` and ``<role>-<key_id>.pub`` files
    are written atomically under :data:`PRIVATE_KEY_DIR` and
    :data:`PUBLIC_KEY_DIR` respectively. If either target exists, the
    function refuses with :class:`RoleKeyAlreadyProvisioned`.
    """
    role = _validate_role(role)

    if seed is None:
        private_key = Ed25519PrivateKey.generate()
    else:
        if not isinstance(seed, (bytes, bytearray)) or len(seed) != 32:
            raise ValueError(
                f"seed must be exactly 32 bytes; got "
                f"{len(seed) if hasattr(seed, '__len__') else type(seed).__name__}"
            )
        private_key = Ed25519PrivateKey.from_private_bytes(bytes(seed))

    public_key: Ed25519PublicKey = private_key.public_key()
    public_key_hex = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    ).hex()
    private_key_hex = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    ).hex()

    resolved_key_id = (key_id or _compute_key_id(public_key_hex)).lower()

    private_path = PRIVATE_KEY_DIR / f"{role}-{resolved_key_id}.key"
    public_path = PUBLIC_KEY_DIR / f"{role}-{resolved_key_id}.pub"

    for path in (private_path, public_path):
        if path.exists():
            raise RoleKeyAlreadyProvisioned(role, path)

    _atomic_write(
        private_path, (private_key_hex + "\n").encode("ascii"), private=True
    )
    _atomic_write(
        public_path, (public_key_hex + "\n").encode("ascii"), private=False
    )

    return RoleKeypairMaterial(
        role=role,
        key_id=resolved_key_id,
        public_key_hex=public_key_hex,
        private_key_path=private_path,
        public_key_path=public_path,
    )


def role_key_provisioned(role: Role) -> bool:
    """Return True iff both private and public material exist for ``role``."""
    role = _validate_role(role)
    private_candidates = sorted(PRIVATE_KEY_DIR.glob(f"{role}-*.key"))
    public_candidates = sorted(PUBLIC_KEY_DIR.glob(f"{role}-*.pub"))
    return bool(private_candidates) and bool(public_candidates)


def _locate_role_files(role: Role) -> tuple[Path, Path]:
    """Locate the single on-disk keypair for ``role``.

    Returns ``(private_path, public_path)``. Raises
    :class:`RoleKeyNotProvisioned` if neither half is present.
    """
    private_candidates = sorted(PRIVATE_KEY_DIR.glob(f"{role}-*.key"))
    public_candidates = sorted(PUBLIC_KEY_DIR.glob(f"{role}-*.pub"))
    if not private_candidates or not public_candidates:
        raise RoleKeyNotProvisioned(role, PRIVATE_KEY_DIR)
    return private_candidates[0], public_candidates[0]


class RoleSigner:
    """Role-bound Ed25519 signer.

    Distinct type from :class:`runtime.state.crypto_signer.CryptoSigner` — no
    subclass relationship, no shared base. Constructed by
    :func:`get_role_signer`; do not cache at module scope.
    """

    def __init__(
        self,
        role: Role,
        key_id: str,
        public_key_hex: str,
        private_key: Ed25519PrivateKey,
    ) -> None:
        self.role: Role = role
        self.key_id: str = key_id
        self.public_key_hex: str = public_key_hex
        self._private_key = private_key

    def sign(self, canonical_bytes: bytes) -> str:
        """Return 128-hex-char Ed25519 signature over ``canonical_bytes``."""
        return self._private_key.sign(canonical_bytes).hex()


def get_role_signer(role: Role) -> RoleSigner:
    """Construct a fresh :class:`RoleSigner` from on-disk key material.

    Raises :class:`RoleKeyNotProvisioned` if material is absent. No
    auto-generation: provisioning is a governed act (see §3 of the
    architect design).
    """
    role = _validate_role(role)
    private_path, public_path = _locate_role_files(role)

    private_hex = private_path.read_text(encoding="ascii").strip()
    public_hex = public_path.read_text(encoding="ascii").strip()

    private_key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex))

    # Recover key_id from filename: <role>-<key_id>.pub
    key_id = public_path.stem[len(role) + 1 :]

    return RoleSigner(
        role=role,
        key_id=key_id,
        public_key_hex=public_hex,
        private_key=private_key,
    )


def bootstrap_role_keys(
    roles: Iterable[Role] = ("architect", "product_steward"),
    *,
    force: bool = False,
) -> list[RoleKeypairMaterial]:
    """Generate persistent keypairs for the given roles.

    Default: refuse if any expected file exists for any requested role.
    ``force=True`` also refuses on *partial* existence (either the private
    or the public half present); ``force`` is reserved for loss-recovery
    and does not bypass existence checks.
    """
    roles_list = [_validate_role(r) for r in roles]

    # Existence audit before any write.
    for role in roles_list:
        private_any = any(PRIVATE_KEY_DIR.glob(f"{role}-*.key"))
        public_any = any(PUBLIC_KEY_DIR.glob(f"{role}-*.pub"))
        if force:
            if private_any or public_any:
                existing = (
                    next(PRIVATE_KEY_DIR.glob(f"{role}-*.key"), None)
                    or next(PUBLIC_KEY_DIR.glob(f"{role}-*.pub"), None)
                )
                raise RoleKeyAlreadyProvisioned(role, Path(str(existing)))
        else:
            if private_any or public_any:
                existing = (
                    next(PRIVATE_KEY_DIR.glob(f"{role}-*.key"), None)
                    or next(PUBLIC_KEY_DIR.glob(f"{role}-*.pub"), None)
                )
                raise RoleKeyAlreadyProvisioned(role, Path(str(existing)))

    return [generate_role_keypair(role) for role in roles_list]


def _main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m runtime.state.role_keys")
    sub = parser.add_subparsers(dest="command", required=True)
    boot = sub.add_parser("bootstrap", help="provision role keypairs")
    boot.add_argument(
        "--role",
        choices=list(_VALID_ROLES),
        help="bootstrap a single role (default: both)",
    )
    boot.add_argument(
        "--force",
        action="store_true",
        help="reserved for loss-recovery; still refuses on partial existence",
    )
    args = parser.parse_args(argv)

    if args.command == "bootstrap":
        roles: tuple[Role, ...] = (
            (args.role,) if args.role else _VALID_ROLES
        )
        materials = bootstrap_role_keys(roles, force=args.force)
        for mat in materials:
            print(
                f"provisioned role={mat.role} key_id={mat.key_id} "
                f"public={mat.public_key_path}"
            )
        return 0
    return 2  # pragma: no cover  -- unreachable; argparse requires subcommand


if __name__ == "__main__":  # pragma: no cover
    sys.exit(_main())
