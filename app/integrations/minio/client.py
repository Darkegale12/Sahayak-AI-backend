"""
Citizen AI Engine — MinIO / Object Storage Integration.

Layer:
    Core → Integrations → MinIO

Responsibility:
    Temporary storage and retrieval of citizen document uploads for OCR
    processing and document validation. Documents are held temporarily and
    cleared after processing per strict security/privacy guidelines.

Communicates with:
    - app.ocr.pipeline (fetches document bytes)
    - app.services.document_service
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from app.observability.logging import get_logger

logger = get_logger(__name__)


class MinIOClient:
    """MinIO Object Storage client wrapper."""

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket_name: str = "citizen-documents",
        secure: bool = False,
    ) -> None:
        self._endpoint = endpoint
        self._access_key = access_key
        self._secret_key = secret_key
        self._bucket_name = bucket_name
        self._secure = secure
        self._client: Any = None

    async def connect(self) -> None:
        """Initialize MinIO client."""
        try:
            from minio import Minio

            self._client = Minio(
                endpoint=self._endpoint,
                access_key=self._access_key,
                secret_key=self._secret_key,
                secure=self._secure,
            )
            # Ensure bucket exists
            if not self._client.bucket_exists(self._bucket_name):
                self._client.make_bucket(self._bucket_name)
                logger.info("minio_bucket_created", bucket=self._bucket_name)
            logger.info("minio_connected", endpoint=self._endpoint)
        except ImportError:
            logger.warning("minio_not_installed", msg="pip install minio")
        except Exception as e:
            logger.error("minio_connection_error", error=str(e))

    async def get_object(self, object_name: str) -> bytes | None:
        """Retrieve object bytes by object_name."""
        if not self._client:
            logger.warning("minio_not_connected")
            return None
        try:
            response = self._client.get_object(self._bucket_name, object_name)
            data = response.read()
            response.close()
            response.release_conn()
            return data
        except Exception as e:
            logger.error("minio_get_object_error", object_name=object_name, error=str(e))
            return None

    async def put_object(self, object_name: str, data: bytes, content_type: str = "application/octet-stream") -> bool:
        """Upload object bytes."""
        if not self._client:
            logger.warning("minio_not_connected")
            return False
        try:
            data_stream = BytesIO(data)
            self._client.put_object(
                bucket_name=self._bucket_name,
                object_name=object_name,
                data=data_stream,
                length=len(data),
                content_type=content_type,
            )
            logger.info("minio_put_object_success", object_name=object_name)
            return True
        except Exception as e:
            logger.error("minio_put_object_error", object_name=object_name, error=str(e))
            return False

    async def delete_object(self, object_name: str) -> bool:
        """Securely delete an object from temporary storage."""
        if not self._client:
            return False
        try:
            self._client.remove_object(self._bucket_name, object_name)
            logger.info("minio_delete_object_success", object_name=object_name)
            return True
        except Exception as e:
            logger.error("minio_delete_object_error", object_name=object_name, error=str(e))
            return False
