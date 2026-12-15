from __future__ import annotations
from datetime import datetime, timezone
import pytest
from src.protocols.runtime.trust.schema import DependencyRecord, DependencyRegistry, DependencyType, TrustLevel
from src.protocols.runtime.trust.dependency_store import DependencyStore
_NOW = datetime.now(timezone.utc)

def mkr(dep_id, name, tl=None, dt=None, ack=True, ok=True, rat=None):
    tl = tl or TrustLevel.trusted
    dt = dt or DependencyType.upstream
    return DependencyRecord(dep_id=dep_id, dep_type=dt, name=name, description="d", trust_level=tl, trust_rationale=rat, enforcement_ack=ack, data_integrity_ok=ok, declared_at=_NOW, declared_by="ops")

def mkreg(org="org-001", deps=(), ver="1.0.0"):
    return DependencyRegistry(org_id=org, dependencies=deps, declared_at=_NOW, version=ver)

def test_register_and_get(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    s.register(mkreg(deps=(mkr("d1","A"),)))
    r = s.get("org-001")
    assert r and r.org_id == "org-001" and len(r.dependencies) == 1

def test_get_unknown_returns_none(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    assert s.get("x") is None

def test_later_reg_replaces(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    s.register(mkreg(deps=(mkr("d1","Old"),), ver="1.0.0"))
    s.register(mkreg(deps=(mkr("d2","New"),), ver="2.0.0"))
    r = s.get("org-001")
    assert r.version == "2.0.0" and r.dependencies[0].name == "New"

def test_orgs_independent(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    s.register(mkreg("org-A", deps=(mkr("d1","DA"),)))
    s.register(mkreg("org-B", deps=(mkr("d2","DB"),)))
    assert s.get("org-A").dependencies[0].name == "DA"
    assert s.get("org-B").dependencies[0].name == "DB"

def test_list_untrusted(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    s.register(mkreg(deps=(mkr("d1","Safe"), mkr("d2","Risky", tl=TrustLevel.untrusted, ack=False))))
    u = s.list_untrusted("org-001")
    assert len(u) == 1 and u[0].name == "Risky"

def test_list_untrusted_empty(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    s.register(mkreg(deps=(mkr("d1","A"),)))
    assert s.list_untrusted("org-001") == []

def test_list_untrusted_no_reg(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    assert s.list_untrusted("org-new") == []

def test_trust_gaps(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    d1 = mkr("d1","T")
    d2 = mkr("d2","UA", tl=TrustLevel.untrusted, ack=True)
    d3 = mkr("d3","UU", tl=TrustLevel.untrusted, ack=False)
    d4 = mkr("d4","CU", tl=TrustLevel.conditional, ack=False)
    s.register(mkreg(deps=(d1,d2,d3,d4)))
    gaps = s.list_trust_gaps("org-001")
    names = [r.name for r in gaps]
    assert "UU" in names and "CU" in names and "T" not in names and "UA" not in names

def test_trust_gaps_empty(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    s.register(mkreg(deps=(mkr("d1","A", tl=TrustLevel.untrusted, ack=True),)))
    assert s.list_trust_gaps("org-001") == []

def test_trust_gaps_no_reg(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    assert s.list_trust_gaps("org-new") == []

def test_integrity_failures(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    d1 = mkr("d1","OK",ok=True)
    d2 = mkr("d2","Fail",ok=False)
    d3 = mkr("d3","Unk",ok=None)
    s.register(mkreg(deps=(d1,d2,d3)))
    f = s.list_integrity_failures("org-001")
    names = [r.name for r in f]
    assert "Fail" in names and "OK" not in names and "Unk" not in names

def test_integrity_failures_empty(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    s.register(mkreg(deps=(mkr("d1","A"),)))
    assert s.list_integrity_failures("org-001") == []

def test_none_ok_not_failure(tmp_path):
    s = DependencyStore(tmp_path / "t.json")
    s.register(mkreg(deps=(mkr("d1","X",ok=None),)))
    assert s.list_integrity_failures("org-001") == []

def test_record_frozen():
    r = mkr("d1","D")
    raised = False
    try: r.name = "x"
    except (AttributeError, TypeError): raised = True
    assert raised

def test_registry_frozen():
    reg = mkreg(deps=(mkr("d1","D"),))
    raised = False
    try: reg.org_id = "x"
    except (AttributeError, TypeError): raised = True
    assert raised

def test_deps_are_tuple():
    reg = mkreg(deps=(mkr("d1","D"),))
    assert isinstance(reg.dependencies, tuple)

def test_all_dep_types():
    assert mkr("d1","U",dt=DependencyType.upstream).dep_type == DependencyType.upstream
    assert mkr("d2","D",dt=DependencyType.downstream).dep_type == DependencyType.downstream
    assert mkr("d3","T",dt=DependencyType.third_party).dep_type == DependencyType.third_party
