"""WQ-ARCH-08 — gate T1-minting authority (write-reject + resolve-cap).

Belt-and-suspenders: an authenticated-but-UNSCOPED tenant must NOT be able to
mint a T1 non-exceptionable hard-block via a dynamic control.

Layer 1 (write-time scope reject): a framework write whose severity resolves to
T1 ("high") requires the caller's key to hold ``frameworks:write_t1``. Without
it -> 403 ERR_FRAMEWORKS_T1_FORBIDDEN and the T1 article does NOT persist.

Layer 2 (resolve-time cap): a "high" article WITHOUT the persisted ``t1_approved``
marker resolves to T2 (capped); WITH it -> T1.

Probe-fail-loud: no hasattr/except escapes. Every assertion is a positive check
on the returned tier enum, the HTTP status, or store contents.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.compliance.dynamic_frameworks import factory
from src.protocols.runtime.compliance.dynamic_frameworks.tier_resolver import (
    derive_control_id,
    install_dynamic_resolver,
    severity_to_tier,
    severity_to_tier_capped,
)
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    get_tier,
    register_dynamic_resolver,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.evf.rest_api import get_default_app


FRAMEWORK_ID = "fw-arch08"


# ---------------------------------------------------------------------------
# Layer-2 fixture: fresh sqlite store via real factory path
# ---------------------------------------------------------------------------

@pytest.fixture
def store(monkeypatch, tmp_path):
    db_path = tmp_path / f"arch08_{uuid.uuid4().hex}.db"
    url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", url)
    factory._ENGINE_CACHE.clear()
    factory._SESSIONMAKER_CACHE.clear()
    factory._ORG_DB_URLS.clear()

    s = factory.get_framework_store(None)
    s.create_framework(None, FRAMEWORK_ID, "ARCH08 FW", "EU")
    yield s

    register_dynamic_resolver(None)
    factory._ENGINE_CACHE.clear()
    factory._SESSIONMAKER_CACHE.clear()


# ===========================================================================
# LAYER 2 — resolve-time cap (REQ-ARCH08-004/005)
# ===========================================================================

class TestSeverityToTierCapped:
    def test_high_without_approval_caps_to_t2(self):
        assert severity_to_tier_capped("high", t1_approved=False) is CriticalityTier.T2

    def test_high_with_approval_is_t1(self):
        assert severity_to_tier_capped("high", t1_approved=True) is CriticalityTier.T1

    def test_medium_unaffected_by_approval_flag(self):
        assert severity_to_tier_capped("medium", t1_approved=False) is CriticalityTier.T2
        assert severity_to_tier_capped("medium", t1_approved=True) is CriticalityTier.T2

    def test_low_unaffected_by_approval_flag(self):
        assert severity_to_tier_capped("low", t1_approved=False) is CriticalityTier.T3
        assert severity_to_tier_capped("low", t1_approved=True) is CriticalityTier.T3

    def test_uncapped_helper_unchanged_high_is_t1(self):
        # The original severity_to_tier (no approval arg) is preserved for
        # callers that already passed approval gating; high->T1.
        assert severity_to_tier("high") is CriticalityTier.T1


class TestResolveTimeCapThroughSeam:
    def test_high_article_without_approval_resolves_t2(self, store):
        # Seed via store.create_article WITHOUT approval (default False).
        store.create_article(None, FRAMEWORK_ID, "Art cap-1", "Unapproved high",
                             severity="high")
        cid = derive_control_id(FRAMEWORK_ID, "Art cap-1")
        install_dynamic_resolver(None)
        assert get_tier(cid) is CriticalityTier.T2

    def test_high_article_with_approval_resolves_t1(self, store):
        store.create_article(None, FRAMEWORK_ID, "Art cap-2", "Approved high",
                             severity="high", t1_approved=True)
        cid = derive_control_id(FRAMEWORK_ID, "Art cap-2")
        install_dynamic_resolver(None)
        assert get_tier(cid) is CriticalityTier.T1

    def test_unapproved_high_cannot_block_hard_end_to_end(self, store):
        # END-TO-END: an unapproved high control cannot reach BLOCKED_HARD.
        store.create_article(None, FRAMEWORK_ID, "Art cap-3", "Unapproved high",
                             severity="high")
        cid = derive_control_id(FRAMEWORK_ID, "Art cap-3")
        install_dynamic_resolver(None)
        gate = EnforcementGate()
        decision = gate.evaluate(
            violation_id="v-unapproved",
            control_id=cid,
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.tier is ViolationTier.T2
        assert decision.enforcement_state is not EnforcementState.BLOCKED_HARD
        assert decision.exception_eligible is True

    def test_approved_high_blocks_hard_end_to_end(self, store):
        store.create_article(None, FRAMEWORK_ID, "Art cap-4", "Approved high",
                             severity="high", t1_approved=True)
        cid = derive_control_id(FRAMEWORK_ID, "Art cap-4")
        install_dynamic_resolver(None)
        gate = EnforcementGate()
        decision = gate.evaluate(
            violation_id="v-approved",
            control_id=cid,
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD
        assert decision.tier is ViolationTier.T1
        assert decision.exception_eligible is False


# ===========================================================================
# LAYER 1 — write-time scope reject (REQ-ARCH08-001/002/003)
# ===========================================================================

@pytest.fixture
def real_client():
    return TestClient(get_default_app())


@pytest.fixture
def stable_framework_db(monkeypatch):
    import runtime.compliance.dynamic_frameworks.factory as factory_mod

    d = tempfile.mkdtemp()
    db_url = f"sqlite:///{os.path.join(d, 'frameworks.db')}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    factory_mod._ENGINE_CACHE.clear()
    factory_mod._SESSIONMAKER_CACHE.clear()
    try:
        yield db_url
    finally:
        for eng in factory_mod._ENGINE_CACHE.values():
            eng.dispose()
        factory_mod._ENGINE_CACHE.clear()
        factory_mod._SESSIONMAKER_CACHE.clear()
        shutil.rmtree(d, ignore_errors=True)


def _mint_org_with_scopes(org_label, extra_scopes):
    """Create a tmp-orgs.json tenant and append a key with extra scopes.

    Returns (raw_key, restore_fn). Caller restores _ORGS_PATH.
    """
    import monitor.org as org_mod

    d = tempfile.mkdtemp()
    orig = org_mod._ORGS_PATH
    org_mod._ORGS_PATH = os.path.join(d, "orgs.json")
    with open(org_mod._ORGS_PATH, "w", encoding="utf-8") as f:
        json.dump({}, f)
    org, raw_key = org_mod.create_org(org_label)
    if extra_scopes:
        rec, scoped_raw = org_mod.mint_api_key(org.org_id, "t1-writer",
                                               ["evaluate", "submit", *extra_scopes])
        raw_key = scoped_raw

    def _restore():
        org_mod._ORGS_PATH = orig
        shutil.rmtree(d, ignore_errors=True)

    return raw_key, _restore


@pytest.fixture
def unscoped_key():
    raw, restore = _mint_org_with_scopes("arch08-unscoped", [])
    try:
        yield raw
    finally:
        restore()


@pytest.fixture
def t1_scoped_key():
    raw, restore = _mint_org_with_scopes("arch08-scoped", ["frameworks:write_t1"])
    try:
        yield raw
    finally:
        restore()


def _seed_framework_and_article(client, key, fw_id, art_ref, severity="medium"):
    client.post("/api/v1/frameworks",
                json={"framework_id": fw_id, "name": "F", "jurisdiction": "EU"},
                headers={"X-API-Key": key})
    # Create the article via the store directly (no POST-article REST endpoint);
    # then exercise the PUT update path which carries severity.
    store = factory.get_framework_store("default")
    store.create_article("default", fw_id, art_ref, "seed", severity=severity)


class TestRouterFailClosedNoAuthorizer:
    """create_router() with NO authorizer must DENY T1 writes (fail-closed).

    Exercises the _authorize_t1 default branch (t1_authorizer is None -> False)
    without the evf mount, so a router mounted without an injected authorizer
    cannot be used to mint a T1.
    """

    def test_no_authorizer_t1_write_403(self, monkeypatch, tmp_path):
        from fastapi import FastAPI
        from src.protocols.runtime.compliance.dynamic_frameworks.router import create_router
        import runtime.compliance.dynamic_frameworks.factory as factory_mod

        url = f"sqlite:///{tmp_path / 'noauth.db'}"
        monkeypatch.setenv("DATABASE_URL", url)
        factory_mod._ENGINE_CACHE.clear()
        factory_mod._SESSIONMAKER_CACHE.clear()

        store = factory_mod.get_framework_store("default")
        store.create_framework("default", "fw-noauth", "F", "EU")
        store.create_article("default", "fw-noauth", "Art N", "seed", severity="medium")

        app = FastAPI()
        app.include_router(create_router())  # no authorizer
        client = TestClient(app)
        resp = client.put(
            "/api/v1/frameworks/fw-noauth/articles/Art N",
            json={"severity": "high", "title": "x", "body": "y"},
        )
        assert resp.status_code == 403
        assert resp.json()["code"] == "ERR_FRAMEWORKS_T1_FORBIDDEN"
        # Not persisted as high.
        match = [a for a in store.get_articles("default", "fw-noauth")
                 if a.article_ref == "Art N"]
        assert match[0].severity == "medium"
        factory_mod._ENGINE_CACHE.clear()
        factory_mod._SESSIONMAKER_CACHE.clear()


class TestWriteTimeScopeReject:
    def test_unscoped_high_update_returns_403_and_does_not_persist_high(
        self, real_client, unscoped_key, stable_framework_db
    ):
        fw_id = f"arch08-{uuid.uuid4().hex[:8]}"
        _seed_framework_and_article(real_client, unscoped_key, fw_id, "Art X",
                                    severity="medium")
        resp = real_client.put(
            f"/api/v1/frameworks/{fw_id}/articles/Art X",
            json={"severity": "high", "title": "Escalate", "body": "x"},
            headers={"X-API-Key": unscoped_key},
        )
        assert resp.status_code == 403, (
            f"unscoped T1 write returned {resp.status_code}, not 403 -- T1-mint OPEN. "
            f"body={resp.text}"
        )
        assert resp.json()["code"] == "ERR_FRAMEWORKS_T1_FORBIDDEN"
        # The article must NOT have been escalated to high.
        store = factory.get_framework_store("default")
        arts = store.get_articles("default", fw_id)
        match = [a for a in arts if a.article_ref == "Art X"]
        assert match, "seed article vanished"
        assert match[0].severity == "medium", (
            f"rejected T1 write persisted severity={match[0].severity!r}"
        )

    def test_scoped_high_update_succeeds_and_persists_t1_approved(
        self, real_client, t1_scoped_key, stable_framework_db
    ):
        fw_id = f"arch08-{uuid.uuid4().hex[:8]}"
        _seed_framework_and_article(real_client, t1_scoped_key, fw_id, "Art Y",
                                    severity="medium")
        resp = real_client.put(
            f"/api/v1/frameworks/{fw_id}/articles/Art Y",
            json={"severity": "high", "title": "Escalate", "body": "x"},
            headers={"X-API-Key": t1_scoped_key},
        )
        assert resp.status_code == 200, (
            f"scoped T1 write rejected: {resp.status_code} {resp.text}"
        )
        store = factory.get_framework_store("default")
        arts = store.get_articles("default", fw_id)
        match = [a for a in arts if a.article_ref == "Art Y"]
        assert match[0].severity == "high"
        assert match[0].t1_approved is True, "approved T1 write did not stamp t1_approved"

    def test_unscoped_medium_update_succeeds_unaffected(
        self, real_client, unscoped_key, stable_framework_db
    ):
        fw_id = f"arch08-{uuid.uuid4().hex[:8]}"
        _seed_framework_and_article(real_client, unscoped_key, fw_id, "Art Z",
                                    severity="low")
        resp = real_client.put(
            f"/api/v1/frameworks/{fw_id}/articles/Art Z",
            json={"severity": "medium", "title": "Bump", "body": "x"},
            headers={"X-API-Key": unscoped_key},
        )
        assert resp.status_code == 200, (
            f"unscoped medium write should succeed, got {resp.status_code}: {resp.text}"
        )
        store = factory.get_framework_store("default")
        arts = store.get_articles("default", fw_id)
        match = [a for a in arts if a.article_ref == "Art Z"]
        assert match[0].severity == "medium"

    def test_non_severity_update_not_treated_as_t1(
        self, real_client, unscoped_key, stable_framework_db
    ):
        # A title/body-only update (severity=None) must NOT trip the T1 gate.
        # Covers _resolves_to_t1(None) -> False (the severity-absent branch).
        fw_id = f"arch08-{uuid.uuid4().hex[:8]}"
        _seed_framework_and_article(real_client, unscoped_key, fw_id, "Art W",
                                    severity="low")
        resp = real_client.put(
            f"/api/v1/frameworks/{fw_id}/articles/Art W",
            json={"title": "Retitled only"},
            headers={"X-API-Key": unscoped_key},
        )
        assert resp.status_code == 200, (
            f"title-only update should not hit T1 gate: {resp.status_code} {resp.text}"
        )
        store = factory.get_framework_store("default")
        match = [a for a in store.get_articles("default", fw_id)
                 if a.article_ref == "Art W"]
        assert match[0].severity == "low"

    def test_unauth_still_401_not_403(self, real_client, stable_framework_db):
        # ARCH-09 base auth must still fire FIRST (401) for a missing key,
        # not our T1 403. No-regression on ARCH-09.
        resp = real_client.put(
            "/api/v1/frameworks/some-fw/articles/art-1",
            json={"severity": "high", "title": "x", "body": "y"},
        )
        assert resp.status_code == 401, (
            f"ARCH-09 auth regressed: {resp.status_code} {resp.text}"
        )
