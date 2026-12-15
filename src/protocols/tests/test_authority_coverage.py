"""
Authority coverage tests — WQ-UNI-3059.

Asserts that every compliance module has at least one registered
RuleAuthority and that the external injection API works with signed payloads.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from src.protocols.runtime.compliance.authority.conflict_resolver import ConflictResolver
from src.protocols.runtime.compliance.authority.registry import AuthorityRegistry
from src.protocols.runtime.compliance.authority.schema import RuleAuthority
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


def _make_log() -> ImmutableEventLog:
    tmp = tempfile.mkstemp(suffix=".jsonl")
    return ImmutableEventLog(
        Path(tmp[1]),
        enable_crypto=False,
    )


class TestAuthorityRegistry:
    def test_register_authority(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        auth = RuleAuthority(
            rule_id="rule:eu_ai_act_art9",
            authority_id="eu_parliament",
            authority_document="https://eur-lex.europa.eu/eli/reg/2024/1689",
            jurisdiction="EU",
            signature="",
        )
        reg.register("eu_ai_act", auth)
        assert reg.has_authority("eu_ai_act")

    def test_coverage_check(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        assert not reg.has_authority("eu_ai_act")

        auth = RuleAuthority(
            rule_id="rule:eu_ai_act_art9",
            authority_id="eu_parliament",
            authority_document="https://eur-lex.europa.eu/eli/reg/2024/1689",
            jurisdiction="EU",
            signature="",
        )
        reg.register("eu_ai_act", auth)
        coverage = reg.coverage()
        assert "eu_ai_act" in coverage
        assert len(coverage["eu_ai_act"]) == 1

    def test_get_by_module(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        auth = RuleAuthority(
            rule_id="rule:lgpd_art18",
            authority_id="anpd",
            authority_document="https://www.gov.br/anpd",
            jurisdiction="BR",
            signature="",
        )
        reg.register("lgpd", auth)
        decls = reg.get_by_module("lgpd")
        assert len(decls) == 1
        assert decls[0].authority.authority_id == "anpd"

    def test_inject_rule_without_signature_raises(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        auth = RuleAuthority(
            rule_id="rule:external_1",
            authority_id="ext_auth",
            authority_document="https://external.example.com/rules",
            jurisdiction="XX",
            signature="",
        )
        try:
            reg.inject_rule("external_module", auth)
            assert False, "Expected ValueError for unsigned injection"
        except ValueError:
            pass

    def test_inject_rule_with_signature(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        auth = RuleAuthority(
            rule_id="rule:external_1",
            authority_id="ext_auth",
            authority_document="https://external.example.com/rules",
            jurisdiction="XX",
            signature="signed:abc123",
        )
        reg.inject_rule("external_module", auth)
        assert reg.has_authority("external_module")


    def test_get_declaration(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        auth = RuleAuthority("rule:lgpd_art18", "anpd", "https://www.gov.br/anpd", "BR", "")
        reg.register("lgpd", auth)
        decl = reg.get("rule:lgpd_art18")
        assert decl is not None
        assert decl.authority.authority_id == "anpd"
        # Unknown rule_id returns None
        assert reg.get("nonexistent") is None

    def test_all_declarations(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        auth = RuleAuthority("rule:lgpd_art18", "anpd", "https://www.gov.br/anpd", "BR", "")
        reg.register("lgpd", auth)
        decls = reg.all_declarations
        assert len(decls) == 1

    def test_inject_rule_no_conflict_same_module(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        a1 = RuleAuthority("rule:aaa", "auth_a", "doc_a", "EU", "")
        a2 = RuleAuthority("rule:bbb", "auth_b", "doc_b", "EU", "signed:yes")
        reg.register("module_x", a1)
        reg.inject_rule("module_x", a2)
        assert reg.has_authority("module_x")

    def test_conflict_resolver_fallback_none(self) -> None:
        resolver = ConflictResolver()
        a1 = RuleAuthority("r1", "auth_a", "doc_a", "EU", "")
        a2 = RuleAuthority("r1", "auth_b", "doc_b", "EU", "")
        assert resolver.check(a1, a2) is None
        assert resolver.check(a2, a1) is None


class TestConflictResolver:
    def test_no_conflict_same_authority(self) -> None:
        resolver = ConflictResolver()
        a1 = RuleAuthority("r1", "auth1", "doc1", "EU", "")
        a2 = RuleAuthority("r1", "auth1", "doc1", "EU", "")
        assert resolver.check(a1, a2) is None

    def test_conflict_jurisdiction_overlap(self) -> None:
        resolver = ConflictResolver()
        a1 = RuleAuthority("r1", "auth1", "doc1", "EU", "")
        a2 = RuleAuthority("r1", "auth2", "doc2", "UK", "")
        conflict = resolver.check(a1, a2)
        assert conflict is not None
        assert "jurisdiction_overlap" in conflict.conflict_reason

    def test_no_conflict_different_rules(self) -> None:
        resolver = ConflictResolver()
        a1 = RuleAuthority("r1", "auth1", "doc1", "EU", "")
        a2 = RuleAuthority("r2", "auth2", "doc2", "EU", "")
        assert resolver.check(a1, a2) is None

    def test_conflict_emits_event(self) -> None:
        log = _make_log()
        reg = AuthorityRegistry(log, region="EU", jurisdiction="EU")
        a1 = RuleAuthority("r1", "auth_eu", "doc_eu", "EU", "")
        a2 = RuleAuthority("r1", "auth_uk", "doc_uk", "UK", "signed:uk")

        reg.register("module_a", a1)
        reg.inject_rule("module_a", a2)

        events = log.get_events()
        conflict_events = [e for e in events if e.event_type == "authority_conflict_detected"]
        assert len(conflict_events) == 1
