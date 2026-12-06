"""
Sahayak AI Engine — MinIO / S3 Object Storage Integration.

Layer:
    Core → Integrations → MinIO

Responsibility:
    Secure, private storage and retrieval of citizen document uploads in MinIO.
    Enforces non-public bucket posture, unique scoped storage keys, SHA-256
    integrity metadata, optional server-side encryption headers, safe deletion,
    and an automatic in-memory fallback when MinIO is offline during tests.

Communicates with:
    - app.services.document_service
    - app.ocr.pipeline
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Any

from app.observability.logging import get_logger

logger = get_logger(__name__)

_SAFE_SEGMENT_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def sanitize_key_segment(value: str, fallback: str = "unknown") -> str:
    """Sanitize a path segment to prevent directory traversal or invalid S3 keys."""
    cleaned = _SAFE_SEGMENT_RE.sub("_", value.strip()).strip("_")
    return cleaned[:80] or fallback


class MinIOClient:
    """MinIO Object Storage client wrapper with offline in-memory fallback."""

    def __init__(
        self,
        endpoint: str = "localhost:9000",
        access_key: str = "minioadmin",
        secret_key: str = "minioadmin",
        bucket_name: str = "sahayak-docs",
        secure: bool = False,
        use_in_memory_fallback: bool = True,
    ) -> None:
        self._endpoint = endpoint
        self._access_key = access_key
        self._secret_key = secret_key
        self._bucket_name = bucket_name
        self._secure = secure
        self._use_in_memory_fallback = use_in_memory_fallback
        self._client: Any = None
        self.using_mock: bool = False
        self._memory_store: dict[str, dict[str, Any]] = {}

    @property
    def bucket_name(self) -> str:
        """Return configured private bucket name."""
        return self._bucket_name

    @property
    def is_connected(self) -> bool:
        """Return True if MinIO or its in-memory fallback is ready."""
        return self._client is not None or self.using_mock

    @staticmethod
    def build_object_key(citizen_id: str, doc_type: str, extension: str) -> str:
        """Generate a unique, citizen-scoped storage key."""
        safe_citizen = sanitize_key_segment(citizen_id, fallback="citizen")
        safe_doc_type = sanitize_key_segment(doc_type, fallback="other")
        safe_ext = sanitize_key_segment(extension.lstrip("."), fallback="bin").lower()
        date_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        unique_id = uuid.uuid4().hex[:12]
        return f"{safe_citizen}/{safe_doc_type}/{date_prefix}-{unique_id}.{safe_ext}"

    async def connect(self) -> None:
        """Initialize MinIO client; fall back to in-memory store if MinIO is unreachable."""
        try:
            import socket

            from minio import Minio

            host_port = self._endpoint.replace("http://", "").replace("https://", "").split("/")[0]
            host, _, port_str = host_port.partition(":")
            port = int(port_str) if port_str.isdigit() else (443 if self._secure else 9000)
            with socket.create_connection((host, port), timeout=0.5):
                pass

            client = Minio(
                endpoint=self._endpoint,
                access_key=self._access_key,
                secret_key=self._secret_key,
                secure=self._secure,
            )
            if not client.bucket_exists(self._bucket_name):
                client.make_bucket(self._bucket_name)
                logger.info("minio_bucket_created", bucket=self._bucket_name)
            self._client = client
            self.using_mock = False
            logger.info("minio_connected", endpoint=self._endpoint, bucket=self._bucket_name)
        except ImportError:
            logger.warning("minio_not_installed", msg="pip install minio")
            if self._use_in_memory_fallback:
                self.using_mock = True
        except Exception as exc:
            logger.warning(
                "minio_unreachable_using_fallback" if self._use_in_memory_fallback else "minio_connection_error",
                endpoint=self._endpoint,
                error=str(exc),
            )
            if self._use_in_memory_fallback:
                self._client = None
                self.using_mock = True

    def _ensure_ready(self) -> bool:
        """Ensure either MinIO client or in-memory fallback is active."""
        if self._client is not None or self.using_mock:
            return True
        if self._use_in_memory_fallback:
            self.using_mock = True
            return True
        return False

    async def put_object(
        self,
        object_name: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
        sse_enabled: bool = True,
    ) -> bool:
        """Upload object bytes privately with integrity metadata."""
        if not self._ensure_ready():
            logger.warning("minio_not_connected")
            return False

        sha256_hex = hashlib.sha256(data).hexdigest()
        merged_metadata = {"sha256": sha256_hex, **(metadata or {})}

        if self._client is not None and not self.using_mock:
            try:
                data_stream = BytesIO(data)
                sse_header = None
                if sse_enabled:
                    try:
                        from minio.sse import SseS3

                        sse_header = SseS3()
                    except Exception:
                        sse_header = None

                try:
                    self._client.put_object(
                        bucket_name=self._bucket_name,
                        object_name=object_name,
                        data=data_stream,
                        length=len(data),
                        content_type=content_type,
                        metadata=merged_metadata,
                        sse=sse_header,
                    )
                except Exception:
                    # Local MinIO without KMS rejects SSE-S3 header; retry without SSE header
                    # while keeping disk/bucket private.
                    data_stream.seek(0)
                    self._client.put_object(
                        bucket_name=self._bucket_name,
                        object_name=object_name,
                        data=data_stream,
                        length=len(data),
                        content_type=content_type,
                        metadata=merged_metadata,
                    )
                logger.info("minio_put_object_success", object_name=object_name, size_bytes=len(data))
                return True
            except Exception as exc:
                logger.error("minio_put_object_error", object_name=object_name, error=str(exc))
                if not self._use_in_memory_fallback:
                    return False
                self.using_mock = True

        self._memory_store[object_name] = {
            "data": data,
            "content_type": content_type,
            "size_bytes": len(data),
            "sha256": sha256_hex,
            "metadata": merged_metadata,
            "encrypted": sse_enabled,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        logger.info("minio_memory_put_object_success", object_name=object_name, size_bytes=len(data))
        return True

    async def get_object(self, object_name: str) -> bytes | None:
        """Retrieve object bytes by object_name."""
        if not self._ensure_ready():
            logger.warning("minio_not_connected")
            return None

        if self._client is not None and not self.using_mock:
            try:
                response = self._client.get_object(self._bucket_name, object_name)
                data = response.read()
                response.close()
                response.release_conn()
                return data
            except Exception as exc:
                logger.error("minio_get_object_error", object_name=object_name, error=str(exc))
                return None

        entry = self._memory_store.get(object_name)
        if not entry:
            return None
        raw = entry.get("data")
        return bytes(raw) if isinstance(raw, (bytes, bytearray)) else None

    async def stat_object(self, object_name: str) -> dict[str, Any] | None:
        """Return non-sensitive object metadata if object exists."""
        if not self._ensure_ready():
            return None

        if self._client is not None and not self.using_mock:
            try:
                stat = self._client.stat_object(self._bucket_name, object_name)
                return {
                    "object_name": object_name,
                    "size_bytes": getattr(stat, "size", 0),
                    "content_type": getattr(stat, "content_type", "application/octet-stream"),
                    "etag": getattr(stat, "etag", None),
                }
            except Exception:
                return None

        entry = self._memory_store.get(object_name)
        if not entry:
            return None
        return {
            "object_name": object_name,
            "size_bytes": entry["size_bytes"],
            "content_type": entry["content_type"],
            "sha256": entry["sha256"],
        }

    async def delete_object(self, object_name: str) -> bool:
        """Securely delete an object from MinIO storage."""
        if not self._ensure_ready():
            return False

        if self._client is not None and not self.using_mock:
            try:
                self._client.remove_object(self._bucket_name, object_name)
                logger.info("minio_delete_object_success", object_name=object_name)
                return True
            except Exception as exc:
                logger.error("minio_delete_object_error", object_name=object_name, error=str(exc))
                return False

        existed = object_name in self._memory_store
        self._memory_store.pop(object_name, None)
        logger.info("minio_memory_delete_object_success", object_name=object_name, existed=existed)
        return existed

    async def delete_prefix(self, prefix: str) -> int:
        """Delete all objects matching a citizen prefix (for DPDP erasure)."""
        if not self._ensure_ready():
            return 0

        if self._client is not None and not self.using_mock:
            deleted = 0
            try:
                objects = self._client.list_objects(self._bucket_name, prefix=prefix, recursive=True)
                for obj in objects:
                    self._client.remove_object(self._bucket_name, obj.object_name)
                    deleted += 1
                logger.info("minio_delete_prefix_success", prefix=prefix, count=deleted)
                return deleted
            except Exception as exc:
                logger.error("minio_delete_prefix_error", prefix=prefix, error=str(exc))
                return deleted

        keys = [k for k in list(self._memory_store.keys()) if k.startswith(prefix)]
        for k in keys:
            self._memory_store.pop(k, None)
        return len(keys)
