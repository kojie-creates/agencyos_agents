"""SQLAlchemy ORM models for dynamic regulatory frameworks.

Backend-agnostic: works with PostgreSQL, SQLite, or any SQLAlchemy-compatible DB.
Connection string set via DATABASE_URL env var.
"""
from datetime import datetime, date
from sqlalchemy import Boolean, String, Text, Integer, Date, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import false as sql_false
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func
import uuid


class Base(DeclarativeBase):
    pass


def _generate_uuid() -> str:
    return str(uuid.uuid4())


class RegulatoryFrameworkModel(Base):
    __tablename__ = "regulatory_frameworks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_generate_uuid)
    framework_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(20), default="1.0")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(50), default="regulation")
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    requires_evaluator: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, default=func.now(), onupdate=func.now())

    articles = relationship("FrameworkArticleModel", back_populates="framework", cascade="all, delete-orphan")


class FrameworkArticleModel(Base):
    __tablename__ = "framework_articles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_generate_uuid)
    framework_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("regulatory_frameworks.framework_id", ondelete="CASCADE"),
        nullable=False,
    )
    article_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(String(10), default="medium")
    status: Mapped[str] = mapped_column(String(20), default="active")
    version: Mapped[int] = mapped_column(Integer, default=1)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # WQ-ARCH-08: authority marker for T1 minting. server_default=false() so
    # existing rows backfill to False on an ADD COLUMN (fail-closed: an unmarked
    # high article is capped to T2 at resolve-time until re-approved).
    t1_approved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sql_false()
    )
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("framework_id", "article_ref", name="uq_framework_article"),
    )

    framework = relationship("RegulatoryFrameworkModel", back_populates="articles")
    versions = relationship("ArticleVersionModel", back_populates="article", cascade="all, delete-orphan")


class ArticleVersionModel(Base):
    __tablename__ = "article_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_generate_uuid)
    article_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("framework_articles.id", ondelete="CASCADE"),
        nullable=False,
    )
    article_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str | None] = mapped_column(String(10), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=func.now())

    __table_args__ = ()

    article = relationship("FrameworkArticleModel", back_populates="versions")
