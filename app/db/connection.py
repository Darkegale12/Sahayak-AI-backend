"""Secure MongoDB connection manager, index definitions, and in-memory test store."""

from __future__ import annotations

import copy
import logging
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import ConnectionFailure, DuplicateKeyError, ServerSelectionTimeoutError

from app.config import get_settings

logger = logging.getLogger(__name__)


def mask_mongo_uri(uri: str) -> str:
    """Mask username/password in a MongoDB URI before logging."""
    try:
        parts = urlsplit(uri)
        if parts.username or parts.password:
            host = parts.hostname or "localhost"
            port = f":{parts.port}" if parts.port else ""
            netloc = f"***:***@{host}{port}"
            return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    except Exception:
        return "mongodb://***"
    return uri


def _matches_filter(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, expected in query.items():
        actual = doc.get(key)
        if isinstance(expected, dict):
            for op, val in expected.items():
                if op == "$in" and actual not in val:
                    return False
                elif op == "$lte" and (actual is None or actual > val):
                    return False
                elif op == "$gte" and (actual is None or actual < val):
                    return False
        elif actual != expected:
            return False
    return True


class _InMemoryCursor:
    """Minimal cursor supporting sort and limit for in-memory collections."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def sort(self, key: str, direction: int = ASCENDING) -> _InMemoryCursor:
        reverse = direction == DESCENDING
        self._docs.sort(key=lambda d: str(d.get(key, "")), reverse=reverse)
        return self

    def limit(self, count: int) -> _InMemoryCursor:
        self._docs = self._docs[:count]
        return self

    def __iter__(self):
        return iter(self._docs)


class InMemoryCollection:
    """In-memory PyMongo-compatible collection with unique index enforcement."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._docs: list[dict[str, Any]] = []
        self._unique_indexes: list[tuple[str, ...]] = []

    def create_index(
        self, keys: str | list[tuple[str, int]], unique: bool = False, **kwargs: Any
    ) -> str:
        if isinstance(keys, str):
            key_tuple: tuple[str, ...] = (keys,)
        else:
            key_tuple = tuple(str(k) for k, _ in keys)
        if unique and key_tuple not in self._unique_indexes:
            self._unique_indexes.append(key_tuple)
        return "_".join(key_tuple)

    def _check_unique(self, doc: dict[str, Any], ignore_id: Any = None) -> None:
        for idx_fields in self._unique_indexes:
            values = tuple(doc.get(f) for f in idx_fields)
            if all(v is None for v in values):
                continue
            for existing in self._docs:
                if ignore_id is not None and existing.get("_id") == ignore_id:
                    continue
                if tuple(existing.get(f) for f in idx_fields) == values:
                    raise DuplicateKeyError(
                        f"E11000 duplicate key error on {self.name} index {idx_fields}"
                    )

    def insert_one(self, doc: dict[str, Any]) -> Any:
        stored = copy.deepcopy(doc)
        if "_id" not in stored:
            stored["_id"] = ObjectId()
        self._check_unique(stored)
        self._docs.append(stored)

        class _InsertResult:
            inserted_id = stored["_id"]

        return _InsertResult()

    def find_one(
        self, query: dict[str, Any] | None = None, projection: dict[str, int] | None = None
    ) -> dict[str, Any] | None:
        query = query or {}
        for doc in self._docs:
            if _matches_filter(doc, query):
                result = copy.deepcopy(doc)
                if projection and projection.get("_id") == 0:
                    result.pop("_id", None)
                return result
        return None

    def find(
        self, query: dict[str, Any] | None = None, projection: dict[str, int] | None = None
    ) -> _InMemoryCursor:
        query = query or {}
        matched = []
        for doc in self._docs:
            if _matches_filter(doc, query):
                result = copy.deepcopy(doc)
                if projection and projection.get("_id") == 0:
                    result.pop("_id", None)
                matched.append(result)
        return _InMemoryCursor(matched)

    def update_one(
        self, query: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> Any:
        matched_count = 0
        modified_count = 0
        for idx, doc in enumerate(self._docs):
            if _matches_filter(doc, query):
                matched_count = 1
                updated = copy.deepcopy(doc)
                if "$set" in update:
                    updated.update(copy.deepcopy(update["$set"]))
                self._check_unique(updated, ignore_id=doc.get("_id"))
                self._docs[idx] = updated
                modified_count = 1
                break
        if matched_count == 0 and upsert:
            new_doc = copy.deepcopy(query)
            if "$set" in update:
                new_doc.update(copy.deepcopy(update["$set"]))
            self.insert_one(new_doc)
            modified_count = 1

        class _UpdateResult:
            def __init__(self, matched: int, modified: int) -> None:
                self.matched_count = matched
                self.modified_count = modified

        return _UpdateResult(matched_count, modified_count)

    def delete_one(self, query: dict[str, Any]) -> Any:
        deleted = 0
        for idx, doc in enumerate(self._docs):
            if _matches_filter(doc, query):
                self._docs.pop(idx)
                deleted = 1
                break

        class _DeleteResult:
            deleted_count = deleted

        return _DeleteResult()

    def count_documents(self, query: dict[str, Any] | None = None) -> int:
        query = query or {}
        return sum(1 for doc in self._docs if _matches_filter(doc, query))


class InMemoryDatabase:
    """In-memory database container mimicking `pymongo.database.Database`."""

    def __init__(self) -> None:
        self._collections: dict[str, InMemoryCollection] = {}

    def __getitem__(self, name: str) -> InMemoryCollection:
        if name not in self._collections:
            self._collections[name] = InMemoryCollection(name)
        return self._collections[name]

    def list_collection_names(self) -> list[str]:
        return list(self._collections.keys())


class MongoDatabaseConnection:
    """Manages secure MongoDB connectivity, TLS, and schema index creation."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        tls: bool | None = None,
        timeout_ms: int | None = None,
        allow_in_memory_fallback: bool = True,
    ) -> None:
        settings = get_settings()
        self.uri = uri if uri is not None else settings.mongo.uri
        self.db_name = db_name if db_name is not None else settings.mongo.database_name
        self.tls = tls if tls is not None else settings.mongo.tls
        self.timeout_ms = (
            timeout_ms if timeout_ms is not None else settings.mongo.server_selection_timeout_ms
        )
        self.allow_in_memory_fallback = allow_in_memory_fallback

        if not self.uri or not self.db_name:
            raise ValueError("MONGODB_URI and MONGODB_DB_NAME must be configured")

        self.client: MongoClient | None = None
        self.db: Any = None
        self.using_mock = False
        self._connect()

    def _connect(self) -> None:
        masked = mask_mongo_uri(self.uri)
        try:
            client_kwargs: dict[str, Any] = {
                "serverSelectionTimeoutMS": self.timeout_ms,
                "connectTimeoutMS": self.timeout_ms,
            }
            if self.tls:
                client_kwargs["tls"] = True
            self.client = MongoClient(self.uri, **client_kwargs)
            self.client.admin.command("ping")
            self.db = self.client[self.db_name]
            self.using_mock = False
            logger.info("Connected to MongoDB (%s, db=%s)", masked, self.db_name)
        except (ConnectionFailure, ServerSelectionTimeoutError) as exc:
            if not self.allow_in_memory_fallback:
                raise ConnectionFailure(f"Failed to connect to MongoDB at {masked}: {exc}") from exc
            logger.warning(
                "MongoDB at %s unreachable (%s); using in-memory store.", masked, exc
            )
            self.client = None
            self.db = InMemoryDatabase()
            self.using_mock = True

        self.ensure_indexes()
        self.ensure_validators()

    def ping(self) -> bool:
        """Check live MongoDB connectivity."""
        if self.using_mock or self.client is None:
            return False
        self.client.admin.command("ping")
        return True

    def collection(self, name: str) -> Any:
        """Return a collection handle."""
        return self.db[name]

    def ensure_indexes(self) -> None:
        """Create unique constraints, lookup indexes, and TTL indexes across all 17 collections."""
        # User & Student domain
        self.db["users"].create_index("external_user_id", unique=True)
        self.db["users"].create_index("email", unique=True, sparse=True)
        self.db["student_profiles"].create_index("user_id", unique=True)
        self.db["education_records"].create_index([("student_id", ASCENDING), ("is_current", ASCENDING)])
        self.db["student_documents"].create_index(
            [("student_id", ASCENDING), ("doc_type", ASCENDING), ("file_hash_sha256", ASCENDING)],
            unique=True,
        )

        # Scholarship domain
        self.db["scholarship_sources"].create_index("source_code", unique=True)
        self.db["scholarship_schemes"].create_index("scheme_code", unique=True)
        self.db["scheme_versions"].create_index(
            [("scheme_id", ASCENDING), ("academic_year", ASCENDING)], unique=True
        )
        self.db["field_definitions"].create_index("canonical_name", unique=True)
        self.db["scheme_field_requirements"].create_index(
            [("scheme_version_id", ASCENDING), ("field_definition_id", ASCENDING)], unique=True
        )

        # Application domain (partialFilterExpression so Sahayak applications without
        # student_id/academic_year/application_code coexist cleanly in the same DB)
        for idx_spec, idx_kwargs in [
            (
                "application_code",
                {
                    "name": "application_code_partial_unique",
                    "unique": True,
                    "partialFilterExpression": {"application_code": {"$type": "string"}},
                },
            ),
            (
                [("student_id", ASCENDING), ("scheme_id", ASCENDING), ("academic_year", ASCENDING)],
                {
                    "name": "student_scheme_year_partial_unique",
                    "unique": True,
                    "partialFilterExpression": {
                        "student_id": {"$type": "string"},
                        "academic_year": {"$type": "string"},
                    },
                },
            ),
        ]:
            try:
                self.db["applications"].create_index(idx_spec, **idx_kwargs)
            except Exception as exc:
                logger.warning("Skipping conflicting applications index %s: %s", idx_kwargs.get("name"), exc)
        self.db["application_status_history"].create_index(
            [("application_id", ASCENDING), ("changed_at", DESCENDING)]
        )

        # Interaction / Whisper / NLP domain
        self.db["sessions"].create_index("session_id", unique=True)
        self.db["sessions"].create_index("user_id")
        self.db["sessions"].create_index("expires_at", expireAfterSeconds=0)
        self.db["session_messages"].create_index(
            [("session_id", ASCENDING), ("turn_index", ASCENDING)], unique=True
        )
        self.db["extraction_logs"].create_index(
            [("session_id", ASCENDING), ("canonical_field", ASCENDING)]
        )

        # Scraping domain
        self.db["scraping_runs"].create_index([("source_id", ASCENDING), ("started_at", DESCENDING)])
        self.db["source_snapshots"].create_index(
            [("source_id", ASCENDING), ("url", ASCENDING), ("retrieved_at", DESCENDING)]
        )
        self.db["fallback_events"].create_index([("source_id", ASCENDING), ("occurred_at", DESCENDING)])

    def ensure_validators(self) -> None:
        """Apply native MongoDB $jsonSchema validation rules on core collections."""
        if self.using_mock or self.client is None:
            return

        validators: dict[str, dict[str, Any]] = {
            "users": {
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": ["external_user_id", "role", "is_active"],
                    "properties": {
                        "external_user_id": {"bsonType": "string"},
                        "email": {"bsonType": ["string", "null"]},
                        "role": {"bsonType": "string"},
                        "is_active": {"bsonType": "bool"},
                    },
                }
            },
            "student_profiles": {
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": ["user_id", "full_name", "date_of_birth", "gender", "state", "district"],
                    "properties": {
                        "user_id": {"bsonType": "string"},
                        "full_name": {"bsonType": "string"},
                        "gender": {"enum": ["Male", "Female", "Other"]},
                        "state": {"bsonType": "string"},
                        "district": {"bsonType": "string"},
                        "annual_family_income": {"bsonType": ["double", "int", "null"], "minimum": 0},
                        "disability_percentage": {"bsonType": ["double", "int", "null"], "minimum": 0, "maximum": 100},
                    },
                }
            },
            "education_records": {
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": ["student_id", "level", "institution_name", "course_name", "academic_year"],
                    "properties": {
                        "student_id": {"bsonType": "string"},
                        "level": {"bsonType": "string"},
                        "institution_name": {"bsonType": "string"},
                        "course_name": {"bsonType": "string"},
                        "academic_year": {"bsonType": "string"},
                        "percentage": {"bsonType": ["double", "int", "null"], "minimum": 0, "maximum": 100},
                    },
                }
            },
            "student_documents": {
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": ["student_id", "doc_type", "storage_ref", "file_hash_sha256"],
                    "properties": {
                        "student_id": {"bsonType": "string"},
                        "doc_type": {"bsonType": "string"},
                        "storage_ref": {"bsonType": "string"},
                        "file_hash_sha256": {"bsonType": "string"},
                    },
                }
            },
            "applications": {
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": ["user_id", "scheme_id", "status"],
                    "anyOf": [
                        {
                            "required": ["application_code", "student_id", "scheme_version_id", "academic_year"],
                        },
                        {
                            "required": ["application_id", "reference_number"],
                        },
                    ],
                    "properties": {
                        "application_code": {"bsonType": "string"},
                        "application_id": {"bsonType": "string"},
                        "reference_number": {"bsonType": "string"},
                        "academic_year": {"bsonType": "string"},
                        "status": {"bsonType": "string"},
                    },
                }
            },
            "extraction_logs": {
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": ["session_id", "user_id", "canonical_field", "source_type", "confidence_score", "user_confirmed"],
                    "properties": {
                        "session_id": {"bsonType": "string"},
                        "canonical_field": {"bsonType": "string"},
                        "confidence_score": {"bsonType": ["double", "int"], "minimum": 0, "maximum": 1},
                        "user_confirmed": {"bsonType": "bool"},
                    },
                }
            },
        }

        existing = set(self.db.list_collection_names())
        for col_name, schema in validators.items():
            if col_name not in existing:
                self.db.create_collection(col_name)
            self.db.command("collMod", col_name, validator=schema, validationLevel="moderate")

    def close(self) -> None:
        if self.client is not None:
            self.client.close()
            self.client = None
