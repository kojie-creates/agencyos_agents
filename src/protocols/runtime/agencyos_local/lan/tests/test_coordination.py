import pytest
from src.protocols.runtime.agencyos_local.lan.coordination import Coordination, LANWarning


class TestCoordination:
    def test_propagate_warning(self):
        c = Coordination()
        c.propagate_warning(LANWarning("PII detected"))
        assert len(c.get_warnings()) == 1

    def test_resolve_shared_rule_all_pass(self):
        c = Coordination()
        assert c.resolve_shared_rule("r1", [True, True, True])

    def test_resolve_shared_rule_one_fail(self):
        c = Coordination()
        assert not c.resolve_shared_rule("r1", [True, False, True])
