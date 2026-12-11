"""Test FrameworkStore CRUD operations via SQLite backend."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.protocols.runtime.compliance.dynamic_frameworks.interfaces import FrameworkStore
from src.protocols.runtime.compliance.dynamic_frameworks.sqlite_store import SqliteFrameworkStore
from src.protocols.runtime.compliance.dynamic_frameworks.models import Base


@pytest.fixture
def store():
    """SqliteFrameworkStore — tests never touch real DB."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    return SqliteFrameworkStore(Session())


class TestFrameworkStoreCRUD:
    def test_create_framework(self, store):
        fw = store.create_framework("test_org", "TEST_DYN", "Dynamic Test Framework", "XX")
        assert fw.framework_id == "TEST_DYN"
        assert fw.name == "Dynamic Test Framework"

    def test_get_framework(self, store):
        store.create_framework("test_org", "GET_TEST", "Get Test", "XX")
        fw = store.get_framework("test_org", "GET_TEST")
        assert fw is not None
        assert fw.name == "Get Test"

    def test_get_framework_not_found(self, store):
        assert store.get_framework("test_org", "NONEXISTENT") is None

    def test_list_frameworks(self, store):
        store.create_framework("test_org", "LIST_A", "List A", "XX")
        store.create_framework("test_org", "LIST_B", "List B", "XX")
        frameworks = store.list_frameworks("test_org")
        ids = [f.framework_id for f in frameworks]
        assert "LIST_A" in ids
        assert "LIST_B" in ids

    def test_list_by_jurisdiction(self, store):
        store.create_framework("test_org", "JUR_A", "Jur A", "EU")
        store.create_framework("test_org", "JUR_B", "Jur B", "BR")
        frameworks = store.list_frameworks("test_org", jurisdiction="EU")
        assert len(frameworks) == 1
        assert frameworks[0].framework_id == "JUR_A"

    def test_update_framework(self, store):
        store.create_framework("test_org", "UPD_TEST", "Original", "XX")
        updated = store.update_framework("test_org", "UPD_TEST", name="Updated Name", version="2.0")
        assert updated.name == "Updated Name"
        assert updated.version == "2.0"

    def test_create_article(self, store):
        store.create_framework("test_org", "ART_DYN", "Article Test", "XX")
        art = store.create_article(
            "test_org", "ART_DYN", "Art 1(1)", "First Article",
            body="Full article text", severity="high", sort_order=10,
        )
        assert art.article_ref == "Art 1(1)"
        assert art.version == 1

    def test_get_articles(self, store):
        store.create_framework("test_org", "ART_LIST", "Art List", "XX")
        store.create_article("test_org", "ART_LIST", "A1", "Art 1", sort_order=10)
        store.create_article("test_org", "ART_LIST", "A2", "Art 2", sort_order=20)
        articles = store.get_articles("test_org", "ART_LIST")
        assert len(articles) == 2

    def test_update_article_creates_version(self, store):
        store.create_framework("test_org", "VER_DYN", "Ver Test", "XX")
        store.create_article("test_org", "VER_DYN", "V1", "Original", body="v1")
        updated = store.update_article(
            "test_org", "VER_DYN", "V1",
            title="Updated", body="v2 content",
            change_summary="Updated body text",
        )
        assert updated.title == "Updated"
        assert updated.version == 2
        versions = store.get_article_versions("test_org", "VER_DYN", "V1")
        assert len(versions) == 2
        assert versions[0].version == 1
        assert versions[1].version == 2

    def test_update_article_no_change_skips_version(self, store):
        store.create_framework("test_org", "NOCHG", "No Change", "XX")
        store.create_article("test_org", "NOCHG", "NC1", "Same", body="same")
        updated = store.update_article("test_org", "NOCHG", "NC1", title="Same", body="same")
        versions = store.get_article_versions("test_org", "NOCHG", "NC1")
        assert len(versions) == 1
        assert updated.version == 1

    def test_backend_pluggable(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)
        sqlite_store = SqliteFrameworkStore(Session())
        assert isinstance(sqlite_store, FrameworkStore)
        fw = sqlite_store.create_framework("test_org", "PLUG_TEST", "Pluggable", "XX")
        assert fw.framework_id == "PLUG_TEST"
