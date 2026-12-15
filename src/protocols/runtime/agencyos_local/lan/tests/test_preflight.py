import pytest
from src.protocols.runtime.agencyos_local.lan.preflight import LANPreflight, LANPreflightResult


class TestLANPreflight:
    def test_all_pass_proceeds(self):
        pf = LANPreflight()
        results = [LANPreflightResult("n1", True), LANPreflightResult("n2", True)]
        assert pf.check(results)

    def test_one_fail_blocks(self):
        pf = LANPreflight()
        results = [
            LANPreflightResult("n1", True),
            LANPreflightResult("n2", False, "denied"),
        ]
        assert not pf.check(results)
