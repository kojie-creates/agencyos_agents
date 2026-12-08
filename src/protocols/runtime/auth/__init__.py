"""
runtime/auth/__init__.py -- WQ-342

Public surface for the user identity and authentication layer.

Exports:
    User, AuthToken, OrgMembership, AuthenticationError  (schema)
    UserStore                                             (user_store)
    Authenticator                                         (authenticator)
    SessionResolver                                       (session_resolver)
"""

from runtime.auth.schema import (
    AuthenticationError,
    AuthToken,
    OrgMembership,
    User,
)
from runtime.auth.authenticator import Authenticator
from runtime.auth.session_resolver import SessionResolver
from runtime.auth.user_store import UserStore

__all__ = [
    "AuthenticationError",
    "AuthToken",
    "Authenticator",
    "OrgMembership",
    "SessionResolver",
    "User",
    "UserStore",
]
