"""SQLite implementation of FrameworkStore.

Uses SQLAlchemy ORM models. SQLAlchemy abstraction means same code
works with SQLite, PostgreSQL, or any SQLAlchemy-compatible backend.
"""
from datetime import datetime, timezone

from src.protocols.runtime.compliance.dynamic_frameworks.interfaces import (
    FrameworkStore, DynamicFramework, DynamicArticle, ArticleVersion,
)
from src.protocols.runtime.compliance.dynamic_frameworks.models import (
    RegulatoryFrameworkModel, FrameworkArticleModel, ArticleVersionModel,
)


class SqliteFrameworkStore(FrameworkStore):
    """FrameworkStore backed by SQLAlchemy ORM (works with any SQL backend).

    org_id parameter is accepted on all methods but routing is handled
    by the factory — each org gets its own store instance pointing to
    the correct database. SQLite tests use a single in-memory DB.
    """

    def __init__(self, session):
        self._session = session

    def create_framework(self, org_id, framework_id, name, jurisdiction, *,
                         version="1.0", description=None, category="regulation",
                         effective_date=None):
        row = RegulatoryFrameworkModel(
            framework_id=framework_id, name=name, jurisdiction=jurisdiction,
            version=version, description=description, category=category,
            effective_date=effective_date, status="active",
        )
        self._session.add(row)
        self._session.commit()
        return self._model_to_framework(row)

    def get_framework(self, org_id, framework_id):
        row = self._session.query(RegulatoryFrameworkModel).filter_by(framework_id=framework_id).first()
        return self._model_to_framework(row) if row else None

    def list_frameworks(self, org_id, *, jurisdiction=None):
        q = self._session.query(RegulatoryFrameworkModel)
        if jurisdiction:
            q = q.filter_by(jurisdiction=jurisdiction)
        return [self._model_to_framework(r) for r in q.order_by(RegulatoryFrameworkModel.name).all()]

    def update_framework(self, org_id, framework_id, **kw):
        kw["updated_at"] = datetime.now(timezone.utc)
        self._session.query(RegulatoryFrameworkModel).filter_by(framework_id=framework_id).update(kw)
        self._session.commit()
        return self.get_framework(org_id, framework_id)

    def create_article(self, org_id, framework_id, article_ref, title, *,
                       body=None, severity="medium", sort_order=0, t1_approved=False):
        row = FrameworkArticleModel(
            framework_id=framework_id, article_ref=article_ref, title=title,
            body=body, severity=severity, sort_order=sort_order, version=1,
            t1_approved=t1_approved,
        )
        self._session.add(row)
        self._session.commit()
        ver = ArticleVersionModel(
            article_id=row.id, article_ref=article_ref, title=title,
            body=body or "", severity=severity, version=1, change_summary="Initial version",
        )
        self._session.add(ver)
        self._session.commit()
        return self._model_to_article(row)

    def get_articles(self, org_id, framework_id):
        rows = self._session.query(FrameworkArticleModel).filter_by(framework_id=framework_id)\
            .order_by(FrameworkArticleModel.sort_order, FrameworkArticleModel.article_ref).all()
        return [self._model_to_article(r) for r in rows]

    def update_article(self, org_id, framework_id, article_ref, *, title=None, body=None,
                       severity=None, change_summary="Updated", t1_approved=None):
        row = self._session.query(FrameworkArticleModel).filter_by(
            framework_id=framework_id, article_ref=article_ref).first()
        if not row:
            return None
        new_title = title if title is not None else row.title
        new_body = body if body is not None else row.body
        new_sev = severity if severity is not None else row.severity
        new_t1 = t1_approved if t1_approved is not None else row.t1_approved
        if (new_title == row.title and new_body == row.body
                and new_sev == row.severity and new_t1 == row.t1_approved):
            return self._model_to_article(row)
        old_version = row.version
        row.title = new_title
        row.body = new_body
        row.severity = new_sev
        row.t1_approved = new_t1
        row.version = old_version + 1
        row.updated_at = datetime.now(timezone.utc)
        self._session.add(ArticleVersionModel(
            article_id=row.id, article_ref=article_ref, title=new_title,
            body=new_body or "", severity=new_sev, version=old_version + 1,
            change_summary=change_summary,
        ))
        self._session.commit()
        return self._model_to_article(row)

    def get_article_versions(self, org_id, framework_id, article_ref):
        rows = self._session.query(ArticleVersionModel)\
            .join(FrameworkArticleModel, ArticleVersionModel.article_id == FrameworkArticleModel.id)\
            .filter(FrameworkArticleModel.framework_id == framework_id,
                    FrameworkArticleModel.article_ref == article_ref)\
            .order_by(ArticleVersionModel.version).all()
        return [self._model_to_version(r) for r in rows]

    @staticmethod
    def _model_to_framework(m):
        return DynamicFramework(
            framework_id=m.framework_id, name=m.name, jurisdiction=m.jurisdiction,
            version=m.version, description=m.description, category=m.category,
            effective_date=m.effective_date, status=m.status,
            requires_evaluator=m.requires_evaluator, id=m.id,
            created_at=m.created_at, updated_at=m.updated_at,
        )

    @staticmethod
    def _model_to_article(m):
        return DynamicArticle(
            framework_id=m.framework_id, article_ref=m.article_ref, title=m.title,
            body=m.body, severity=m.severity, status=m.status, version=m.version,
            sort_order=m.sort_order, t1_approved=bool(m.t1_approved),
            id=m.id, created_at=m.created_at, updated_at=m.updated_at,
        )

    @staticmethod
    def _model_to_version(m):
        return ArticleVersion(
            article_id=m.article_id, article_ref=m.article_ref, title=m.title,
            body=m.body, severity=m.severity, version=m.version,
            change_summary=m.change_summary, changed_by=m.changed_by,
            id=m.id, created_at=m.created_at,
        )
