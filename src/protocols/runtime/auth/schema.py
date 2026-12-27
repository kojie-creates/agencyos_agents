from __future__ import annotations

from dataclasses import dataclass

from src.protocols.runtime.authorization.schema import AuthorizationRole


@dataclass(frozen=True)
class User:
    user_id: str
    name: str
    email: str
    org_id: str
    department: str
    hashed_credential: str
    roles: tuple[AuthorizationRole, ...]
    created_at: str
    is_active: bool = True


@dataclass(frozen=True)
class AuthToken:
    token: str
    user_id: str
    issued_at: str
    expires_at: str


@dataclass(frozen=True)
class OrgMembership:
    org_id: str
    user_id: str
    role: AuthorizationRole
    joined_at: str


class AuthenticationError(Exception):
    def __init__(self, message: str = "Authentication failed. ") -> None:
        super().__init__(message)
