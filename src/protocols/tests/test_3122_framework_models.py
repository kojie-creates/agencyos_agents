"""Test SQLAlchemy ORM models for dynamic frameworks."""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from src.protocols.runtime.compliance.dynamic_frameworks.models import Base, RegulatoryFrameworkModel, FrameworkArticleModel, ArticleVersionModel


@pytest.fixture
def db_session():
    """SQLite in-memory — tests never touch real DB."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    engine.dispose()


class TestModels:
    def test_tables_created(self, db_session):
        """All three tables exist after create_all."""
        tables = {row[0] for row in db_session.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()}
        assert "regulatory_frameworks" in tables
        assert "framework_articles" in tables
        assert "article_versions" in tables

    def test_create_framework_row(self, db_session):
        fw = RegulatoryFrameworkModel(framework_id="TEST_FW", name="Test", jurisdiction="XX")
        db_session.add(fw)
        db_session.commit()
        loaded = db_session.query(RegulatoryFrameworkModel).filter_by(framework_id="TEST_FW").first()
        assert loaded is not None
        assert loaded.name == "Test"

    def test_create_article_with_framework(self, db_session):
        fw = RegulatoryFrameworkModel(framework_id="ART_FW", name="Art Test", jurisdiction="XX")
        db_session.add(fw)
        db_session.commit()
        art = FrameworkArticleModel(framework_id="ART_FW", article_ref="Art 1", title="First")
        db_session.add(art)
        db_session.commit()
        loaded = db_session.query(FrameworkArticleModel).filter_by(framework_id="ART_FW").all()
        assert len(loaded) == 1

    def test_article_version_relationship(self, db_session):
        fw = RegulatoryFrameworkModel(framework_id="VER_FW", name="Ver Test", jurisdiction="XX")
        db_session.add(fw)
        db_session.commit()
        art = FrameworkArticleModel(framework_id="VER_FW", article_ref="V1", title="Original", version=1)
        db_session.add(art)
        db_session.commit()
        ver = ArticleVersionModel(article_id=art.id, article_ref="V1", title="Original", version=1, change_summary="Initial")
        db_session.add(ver)
        db_session.commit()
        loaded = db_session.query(ArticleVersionModel).filter_by(article_id=art.id).all()
        assert len(loaded) == 1

    def test_cascade_delete(self, db_session):
        fw = RegulatoryFrameworkModel(framework_id="CASCADE", name="Cascade", jurisdiction="XX")
        db_session.add(fw)
        db_session.commit()
        art = FrameworkArticleModel(framework_id="CASCADE", article_ref="C1", title="Cascade Art")
        db_session.add(art)
        db_session.commit()
        db_session.delete(fw)
        db_session.commit()
        remaining = db_session.query(FrameworkArticleModel).filter_by(framework_id="CASCADE").all()
        assert len(remaining) == 0

    def test_unique_constraint_article_ref(self, db_session):
        fw = RegulatoryFrameworkModel(framework_id="UNIQ", name="Unique", jurisdiction="XX")
        db_session.add(fw)
        db_session.commit()
        art1 = FrameworkArticleModel(framework_id="UNIQ", article_ref="A1", title="First")
        db_session.add(art1)
        db_session.commit()
        art2 = FrameworkArticleModel(framework_id="UNIQ", article_ref="A1", title="Duplicate")
        db_session.add(art2)
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()
