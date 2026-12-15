"""
In-memory hand-rolled R2 fake for WQ-UNI-3030 tests.

Mimics the boto3 S3 client surface used by runtime/storage/uploads/:
  - put_object(Bucket, Key, Body, ContentType, ServerSideEncryption)
  - get_object(Bucket, Key) -> {"Body": <stream>}
  - delete_object(Bucket, Key)
  - list_objects_v2(Bucket, Prefix=None) -> {"Contents": [...]}
  - get_paginator("list_objects_v2") -> Paginator
  - generate_presigned_url(method, Params, ExpiresIn) -> str
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Dict, List, Optional


class _Stream:
    def __init__(self, data: bytes) -> None:
        self._buf = io.BytesIO(data)

    def read(self) -> bytes:
        return self._buf.read()


class _Paginator:
    def __init__(self, fake: "FakeS3Client", op: str) -> None:
        self._fake = fake
        self._op = op

    def paginate(self, Bucket: str, Prefix: str = ""):
        # Single-page yield for simplicity — sufficient for unit tests.
        yield self._fake.list_objects_v2(Bucket=Bucket, Prefix=Prefix)


class _ObjectRecord:
    __slots__ = ("body", "content_type", "sse", "last_modified")

    def __init__(
        self,
        body: bytes,
        content_type: str,
        sse: Optional[str],
        last_modified: datetime,
    ) -> None:
        self.body = body
        self.content_type = content_type
        self.sse = sse
        self.last_modified = last_modified


class FakeS3Client:
    """In-memory S3-compatible client. One instance per test."""

    def __init__(self) -> None:
        # bucket -> key -> record
        self._store: Dict[str, Dict[str, _ObjectRecord]] = {}
        self.region_name = "fake-region"

    # --- write ---

    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str = "",
        ServerSideEncryption: Optional[str] = None,
        LastModified: Optional[datetime] = None,
    ) -> dict:
        bucket = self._store.setdefault(Bucket, {})
        bucket[Key] = _ObjectRecord(
            body=bytes(Body),
            content_type=ContentType,
            sse=ServerSideEncryption,
            last_modified=LastModified or datetime.now(timezone.utc),
        )
        return {"ETag": '"fake"'}

    # --- read ---

    def get_object(self, *, Bucket: str, Key: str) -> dict:
        rec = self._store.get(Bucket, {}).get(Key)
        if rec is None:
            raise KeyError(f"NoSuchKey: {Key}")
        return {"Body": _Stream(rec.body), "ContentType": rec.content_type}

    # --- delete ---

    def delete_object(self, *, Bucket: str, Key: str) -> dict:
        bucket = self._store.get(Bucket)
        if bucket is not None:
            bucket.pop(Key, None)
        return {}

    # --- list ---

    def list_objects_v2(self, *, Bucket: str, Prefix: str = "") -> dict:
        bucket = self._store.get(Bucket, {})
        contents: List[dict] = []
        for key, rec in bucket.items():
            if Prefix and not key.startswith(Prefix):
                continue
            contents.append(
                {
                    "Key": key,
                    "LastModified": rec.last_modified,
                    "Size": len(rec.body),
                }
            )
        return {"Contents": contents}

    def get_paginator(self, op: str) -> _Paginator:
        return _Paginator(self, op)

    # --- signed url ---

    def generate_presigned_url(self, method: str, *, Params: dict, ExpiresIn: int) -> str:
        return (
            f"https://fake-r2/{Params['Bucket']}/{Params['Key']}"
            f"?method={method}&ttl={ExpiresIn}"
        )

    # --- helpers ---

    def _set_last_modified(self, bucket: str, key: str, lm: datetime) -> None:
        self._store[bucket][key].last_modified = lm


class FakeBoto3Module:
    """Stand-in for the boto3 module — exposes .client('s3', ...)."""

    def __init__(self, s3_client: FakeS3Client) -> None:
        self._s3 = s3_client

    def client(self, service: str, **_kwargs) -> FakeS3Client:
        if service != "s3":
            raise ValueError(f"FakeBoto3Module only knows 's3', got {service!r}")
        return self._s3
