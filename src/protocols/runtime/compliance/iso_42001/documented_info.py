"""ISO 42001 Clause 7.5 -- Documented Information.

WQ-UNI-3528: Documented information creation, updating, control, versioning,
retention, and evidence custody per ISO 42001 7.5.
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


class DocumentType(str, enum.Enum):
    policy = "policy"
    procedure = "procedure"
    record = "record"
    evidence = "evidence"
    register = "register"
    form = "form"


class DocumentStatus(str, enum.Enum):
    draft = "draft"
    review = "review"
    approved = "approved"
    archived = "archived"
    superseded = "superseded"


@dataclass(frozen=True)
class DocumentedInfo:
    doc_id: str
    title: str
    doc_type: DocumentType
    iso_clause_ref: str
    format: str
    file_path: str
    version: str
    status: DocumentStatus
    created_by: str
    approved_by: Optional[str]
    created_at: str
    reviewed_at: Optional[str]
    retained_until: Optional[str]
    retention_period_days: int

    def to_dict(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "doc_type": self.doc_type.value,
            "iso_clause_ref": self.iso_clause_ref,
            "format": self.format,
            "file_path": self.file_path,
            "version": self.version,
            "status": self.status.value,
            "created_by": self.created_by,
            "approved_by": self.approved_by,
            "created_at": self.created_at,
            "reviewed_at": self.reviewed_at,
            "retained_until": self.retained_until,
            "retention_period_days": self.retention_period_days,
        }


class DocumentInfoStore:
    """In-memory, thread-safe store for documented information."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._documents: dict[str, DocumentedInfo] = {}

    def add_document(self, doc: DocumentedInfo) -> None:
        with self._lock:
            self._documents[doc.doc_id] = doc

    def get_document(self, doc_id: str) -> Optional[DocumentedInfo]:
        with self._lock:
            return self._documents.get(doc_id)

    def list_all(self) -> List[DocumentedInfo]:
        with self._lock:
            return list(self._documents.values())

    def list_by_clause(self, clause_ref: str) -> List[DocumentedInfo]:
        with self._lock:
            return [d for d in self._documents.values() if d.iso_clause_ref == clause_ref]

    def list_by_status(self, status: DocumentStatus) -> List[DocumentedInfo]:
        with self._lock:
            return [d for d in self._documents.values() if d.status == status]


class DocumentInfoEngine:
    """Orchestrates documented information control per ISO 42001 Clause 7.5."""

    def __init__(self, store: Optional[DocumentInfoStore] = None) -> None:
        self._store = store or DocumentInfoStore()

    def create_document(
        self,
        title: str,
        doc_type: DocumentType,
        iso_clause_ref: str,
        format: str,
        file_path: str,
        version: str,
        created_by: str,
        retention_period_days: int = 1095,
        doc_id: Optional[str] = None,
    ) -> DocumentedInfo:
        doc_id = doc_id or f"DOC-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        from datetime import timedelta
        retained_until = (datetime.now(timezone.utc) + timedelta(days=retention_period_days)).isoformat()
        doc = DocumentedInfo(
            doc_id=doc_id,
            title=title,
            doc_type=doc_type,
            iso_clause_ref=iso_clause_ref,
            format=format,
            file_path=file_path,
            version=version,
            status=DocumentStatus.draft,
            created_by=created_by,
            approved_by=None,
            created_at=now,
            reviewed_at=None,
            retained_until=retained_until,
            retention_period_days=retention_period_days,
        )
        self._store.add_document(doc)
        return doc

    def approve_document(self, doc_id: str, approved_by: str) -> Optional[DocumentedInfo]:
        doc = self._store.get_document(doc_id)
        if doc is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        updated = DocumentedInfo(
            doc_id=doc.doc_id,
            title=doc.title,
            doc_type=doc.doc_type,
            iso_clause_ref=doc.iso_clause_ref,
            format=doc.format,
            file_path=doc.file_path,
            version=doc.version,
            status=DocumentStatus.approved,
            created_by=doc.created_by,
            approved_by=approved_by,
            created_at=doc.created_at,
            reviewed_at=now,
            retained_until=doc.retained_until,
            retention_period_days=doc.retention_period_days,
        )
        self._store.add_document(updated)
        return updated

    def archive_document(self, doc_id: str) -> Optional[DocumentedInfo]:
        doc = self._store.get_document(doc_id)
        if doc is None:
            return None
        updated = DocumentedInfo(
            doc_id=doc.doc_id,
            title=doc.title,
            doc_type=doc.doc_type,
            iso_clause_ref=doc.iso_clause_ref,
            format=doc.format,
            file_path=doc.file_path,
            version=doc.version,
            status=DocumentStatus.archived,
            created_by=doc.created_by,
            approved_by=doc.approved_by,
            created_at=doc.created_at,
            reviewed_at=doc.reviewed_at,
            retained_until=doc.retained_until,
            retention_period_days=doc.retention_period_days,
        )
        self._store.add_document(updated)
        return updated

    def list_due_for_review(self) -> List[DocumentedInfo]:
        today = datetime.now(timezone.utc).isoformat()
        due = []
        for doc in self._store.list_all():
            if doc.reviewed_at is None:
                continue
            from datetime import timedelta
            review_deadline = (
                datetime.fromisoformat(doc.reviewed_at) + timedelta(days=doc.retention_period_days)
            ).isoformat()
            if today >= review_deadline:
                due.append(doc)
        return due

    def list_by_clause(self, clause_ref: str) -> List[DocumentedInfo]:
        return self._store.list_by_clause(clause_ref)

    def list_by_status(self, status: DocumentStatus) -> List[DocumentedInfo]:
        return self._store.list_by_status(status)

    def list_all(self) -> List[DocumentedInfo]:
        return self._store.list_all()

    def get_document(self, doc_id: str) -> Optional[DocumentedInfo]:
        return self._store.get_document(doc_id)
