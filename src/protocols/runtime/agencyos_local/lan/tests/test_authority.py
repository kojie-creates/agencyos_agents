import pytest
from src.protocols.runtime.agencyos_local.lan.authority import AuthorityConflictResolver


class TestAuthorityConflictResolver:
    def test_most_restrictive_wins(self):
        r = AuthorityConflictResolver()
        assert r.resolve(["allow", "warn", "deny"]) == "deny"

    def test_allow_when_all_allow(self):
        r = AuthorityConflictResolver()
        assert r.resolve(["allow", "allow"]) == "allow"
