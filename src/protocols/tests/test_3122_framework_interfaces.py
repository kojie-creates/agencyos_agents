"""Test FrameworkStore interface contract."""
import pytest
from datetime import date
from abc import ABC, abstractmethod
from src.protocols.runtime.compliance.dynamic_frameworks.interfaces import (
    FrameworkStore,
    DynamicFramework,
    DynamicArticle,
    ArticleVersion,
)


class TestInterfaceContract:
    """Verify the abstract interface defines all required methods."""

    def test_interface_is_abstract(self):
        assert issubclass(FrameworkStore, ABC)
        assert FrameworkStore.create_framework.__isabstractmethod__
        assert FrameworkStore.get_framework.__isabstractmethod__
        assert FrameworkStore.list_frameworks.__isabstractmethod__
        assert FrameworkStore.update_framework.__isabstractmethod__
        assert FrameworkStore.create_article.__isabstractmethod__
        assert FrameworkStore.get_articles.__isabstractmethod__
        assert FrameworkStore.update_article.__isabstractmethod__
        assert FrameworkStore.get_article_versions.__isabstractmethod__

    def test_dataclass_fields_framework(self):
        fw = DynamicFramework(
            framework_id="TEST",
            name="Test",
            jurisdiction="XX",
            version="1.0",
        )
        assert fw.framework_id == "TEST"

    def test_dataclass_fields_article(self):
        art = DynamicArticle(
            framework_id="TEST",
            article_ref="Art 1",
            title="First Article",
            body="Content",
            severity="high",
            sort_order=10,
        )
        assert art.article_ref == "Art 1"
        assert art.version == 1

    def test_dataclass_fields_version(self):
        ver = ArticleVersion(
            article_id="uuid-here",
            article_ref="Art 1",
            title="Original",
            version=1,
        )
        assert ver.version == 1


class TestExceptions:
    """Verify exception hierarchy."""

    def test_exception_hierarchy(self):
        from src.protocols.runtime.compliance.dynamic_frameworks.exceptions import (
            DynamicFrameworkError, FrameworkNotFoundError, DuplicateFrameworkError,
            DuplicateArticleError, ArticleNotFoundError,
        )
        assert issubclass(FrameworkNotFoundError, DynamicFrameworkError)
        assert issubclass(ArticleNotFoundError, DynamicFrameworkError)
        assert issubclass(DuplicateFrameworkError, DynamicFrameworkError)
        assert issubclass(DuplicateArticleError, DynamicFrameworkError)
        exc = FrameworkNotFoundError("Framework X not found")
        assert str(exc) == "Framework X not found"


class TestConcreteStore:
    """Verify a concrete implementation satisfies the interface."""

    def test_implementation_required(self):
        """Non-abstract subclass must implement all abstract methods."""
        class Incomplete(FrameworkStore):
            pass
        with pytest.raises(TypeError):
            Incomplete()
