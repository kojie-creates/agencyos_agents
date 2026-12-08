"""Abstract interfaces for dynamic framework storage.

Pluggable backend pattern: FrameworkStore is an ABC.
Concrete implementations connect to different storage backends:
- PostgresFrameworkStore (production, Supabase or sovereign Postgres)
- SqliteFrameworkStore (tests, light deployments)

Connection driven by DATABASE_URL env var. No cloud dependency.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

__all__ = [
    "FrameworkStore",
    "DynamicFramework",
    "DynamicArticle",
    "ArticleVersion",
]


@dataclass
class DynamicFramework:
    """Regulatory framework identity and metadata."""
    framework_id: str       # e.g. 'CANADA_AIDA'
    name: str
    jurisdiction: str       # e.g. 'NZ', 'EU', 'CA'
    version: str = "1.0"
    description: str | None = None
    category: str = "regulation"
    effective_date: date | None = None
    status: str = "active"
    requires_evaluator: str | None = None
    id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class DynamicArticle:
    """Individual article/section within a framework."""
    framework_id: str
    article_ref: str       # e.g. 'Art 32(1)(a)', 'Section 5.2'
    title: str
    body: str | None = None
    severity: str = "medium"
    status: str = "active"
    version: int = 1
    sort_order: int = 0
    # WQ-ARCH-08: authority marker. TRUE only when a "high"-severity (T1) write
    # passed the elevated-scope check at write-time. The tier_resolver caps a
    # high article to T2 unless this is True (resolve-time defense in depth).
    t1_approved: bool = False
    id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class ArticleVersion:
    """Immutable version snapshot of an article at a point in time."""
    article_id: str
    article_ref: str
    title: str
    version: int
    body: str | None = None
    severity: str | None = None
    change_summary: str | None = None
    changed_by: str | None = None
    id: UUID | None = None
    created_at: datetime | None = None


class FrameworkStore(ABC):
    """Abstract data access layer for regulatory frameworks.

    All methods accept org_id as first parameter — each organization
    may route to a different database backend (NZ-sovereign PG,
    Supabase Cloud, AWS RDS, etc.).

    All storage backends (Postgres, SQLite, etc.) implement this interface.
    Tests use SQLite in-memory. Production uses PostgreSQL (Supabase or sovereign).
    """

    @abstractmethod
    def create_framework(
        self,
        org_id: str,
        framework_id: str,
        name: str,
        jurisdiction: str,
        *,
        version: str = "1.0",
        description: str | None = None,
        category: str = "regulation",
        effective_date: date | None = None,
    ) -> DynamicFramework:
        ...

    @abstractmethod
    def get_framework(self, org_id: str, framework_id: str) -> DynamicFramework | None:
        ...

    @abstractmethod
    def list_frameworks(self, org_id: str, *, jurisdiction: str | None = None) -> list[DynamicFramework]:
        ...

    @abstractmethod
    def update_framework(self, org_id: str, framework_id: str, **kw) -> DynamicFramework | None:
        ...

    @abstractmethod
    def create_article(
        self,
        org_id: str,
        framework_id: str,
        article_ref: str,
        title: str,
        *,
        body: str | None = None,
        severity: str = "medium",
        sort_order: int = 0,
        t1_approved: bool = False,
    ) -> DynamicArticle:
        ...

    @abstractmethod
    def get_articles(self, org_id: str, framework_id: str) -> list[DynamicArticle]:
        ...

    @abstractmethod
    def update_article(
        self,
        org_id: str,
        framework_id: str,
        article_ref: str,
        *,
        title: str | None = None,
        body: str | None = None,
        severity: str | None = None,
        change_summary: str = "Updated",
        t1_approved: bool | None = None,
    ) -> DynamicArticle | None:
        ...

    @abstractmethod
    def get_article_versions(self, org_id: str, framework_id: str, article_ref: str) -> list[ArticleVersion]:
        ...
