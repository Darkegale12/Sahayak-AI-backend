"""
Sahayak AI Engine — FastAPI Dependency Injection Container.

Layer:
    Core → API → Dependencies

Responsibility:
    Provides singleton instances of settings, providers, storage clients,
    adapters, agents, and business services for FastAPI routes via `Depends()`,
    plus authenticated citizen identity resolution.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Header, HTTPException, status

from app.agents.document.agent import DocumentIntelligenceAgent
from app.agents.document.tools import DocumentVaultTools
from app.agents.eligibility.agent import EligibilityAgent
from app.agents.orchestrator.agent import MasterOrchestratorAgent
from app.agents.scheme.agent import SchemeRecommendationAgent
from app.config import get_settings, Settings
from app.eligibility.engine import DeterministicEligibilityEngine
from app.integrations.government.digilocker import DigiLockerAdapter
from app.integrations.minio.client import MinIOClient
from app.integrations.mongodb import MongoDBManager, get_mongo_manager
from app.integrations.qdrant.client import QdrantClient
from app.integrations.redis.client import RedisClient
from app.ocr.extraction.extractor import OCRExtractor
from app.ocr.pipeline import DocumentProcessingPipeline
from app.ocr.preprocessing.processor import DocumentPreprocessor
from app.ocr.validation.validator import OCRValidator
from app.providers.base import EmbeddingProvider, LLMProvider, OCRProvider
from app.providers.mock import MockEmbeddingProvider, MockLLMProvider, MockOCRProvider
from app.providers.ocr import PaddleOCRProvider
from app.rag.embeddings.provider import RAGEmbeddingService
from app.rag.retrieval.retriever import SchemeRetriever
from app.services.ai_service import AIService
from app.services.document_service import DocumentService
from app.services.eligibility_service import EligibilityService
from app.services.scheme_service import SchemeService
from app.workflows.engine import WorkflowEngine


@lru_cache
def get_llm_provider() -> LLMProvider:
    """Dependency provider for LLM instance (Mock/Gemini)."""
    settings = get_settings()
    if settings.gemini.effective_api_key:
        from app.providers.gemini import GeminiLLMProvider

        return GeminiLLMProvider(
            api_key=settings.gemini.effective_api_key.get_secret_value(),
            default_model=settings.ai.default_model,
        )
    return MockLLMProvider()


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    """Dependency provider for Embedding instance."""
    return MockEmbeddingProvider()


@lru_cache
def get_ocr_provider() -> OCRProvider:
    """Dependency provider for OCR instance (PyMuPDF + PaddleOCR, with mock fallback)."""
    settings = get_settings()
    if settings.document_vault.enable_paddleocr:
        return PaddleOCRProvider(enable_paddle=True)
    return MockOCRProvider()


@lru_cache
def get_qdrant_client() -> QdrantClient:
    """Dependency provider for Qdrant client."""
    settings = get_settings()
    return QdrantClient(
        url=settings.vector_store.url,
        collection_name=settings.vector_store.collection_name,
    )


@lru_cache
def get_minio_client() -> MinIOClient:
    """Dependency provider for MinIO object storage client."""
    settings = get_settings()
    return MinIOClient(
        endpoint=settings.storage.endpoint,
        access_key=settings.storage.access_key,
        secret_key=settings.storage.secret_key.get_secret_value(),
        bucket_name=settings.storage.bucket_name,
        secure=settings.storage.secure,
    )


@lru_cache
def get_redis_client() -> RedisClient:
    """Dependency provider for Redis client."""
    settings = get_settings()
    return RedisClient(url=settings.cache.url)


def get_mongo_db() -> MongoDBManager:
    """Dependency provider for MongoDBManager."""
    return get_mongo_manager()


@lru_cache
def get_digilocker_adapter() -> DigiLockerAdapter:
    """Dependency provider for modular DigiLockerAdapter."""
    return DigiLockerAdapter(mongo=get_mongo_manager(), redis_client=get_redis_client())


@lru_cache
def get_scheme_retriever() -> SchemeRetriever:
    """Dependency provider for SchemeRetriever."""
    qdrant = get_qdrant_client()
    embedding_service = RAGEmbeddingService(get_embedding_provider())
    return SchemeRetriever(qdrant, embedding_service)


@lru_cache
def get_workflow_engine() -> WorkflowEngine:
    """Dependency provider for WorkflowEngine."""
    return WorkflowEngine()


@lru_cache
def get_ai_service() -> AIService:
    """Dependency provider for AIService."""
    orchestrator = MasterOrchestratorAgent(get_llm_provider())
    engine = get_workflow_engine()
    return AIService(orchestrator, engine)


@lru_cache
def get_scheme_service() -> SchemeService:
    """Dependency provider for SchemeService."""
    retriever = get_scheme_retriever()
    agent = SchemeRecommendationAgent(retriever)
    return SchemeService(agent)


@lru_cache
def get_document_service() -> DocumentService:
    """Dependency provider for DocumentService."""
    settings = get_settings()
    preprocessor = DocumentPreprocessor()
    extractor = OCRExtractor(get_ocr_provider())
    validator = OCRValidator(
        min_confidence_threshold=settings.document_vault.min_confidence_threshold
    )
    pipeline = DocumentProcessingPipeline(preprocessor, extractor, validator)
    agent = DocumentIntelligenceAgent(pipeline)
    return DocumentService(
        document_agent=agent,
        minio_client=get_minio_client(),
        mongo_manager=get_mongo_manager(),
        digilocker_adapter=get_digilocker_adapter(),
    )


@lru_cache
def get_document_tools() -> DocumentVaultTools:
    """Dependency provider for MCP/ADK-compatible document tools."""
    return DocumentVaultTools(get_document_service())


@lru_cache
def get_eligibility_engine() -> DeterministicEligibilityEngine:
    """Dependency provider for DeterministicEligibilityEngine."""
    return DeterministicEligibilityEngine()


@lru_cache
def get_eligibility_service() -> EligibilityService:
    """Dependency provider for EligibilityService."""
    agent = EligibilityAgent()
    return EligibilityService(agent, recommendation_engine=get_eligibility_engine())


async def get_current_citizen_id(
    authorization: Annotated[str | None, Header()] = None,
    x_citizen_id: Annotated[str | None, Header(alias="X-Citizen-Id")] = None,
) -> str:
    """Resolve authenticated citizen_id from Supabase JWT (or dev header when unconfigured).

    Never reads citizen_id from request bodies. Rejects unauthenticated requests with 401.
    """
    settings = get_settings()

    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Authorization header format.",
            )
        jwt_secret = (
            settings.auth.supabase_jwt_secret.get_secret_value()
            if settings.auth.supabase_jwt_secret
            else None
        )
        if jwt_secret:
            try:
                is_prod = settings.app.app_env == "production"
                payload = jwt.decode(
                    token.strip(),
                    jwt_secret,
                    algorithms=["HS256"],
                    audience="authenticated" if is_prod else None,
                    options={"verify_aud": is_prod},
                )
                sub = str(payload.get("sub", "")).strip()
                if not sub:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Token missing citizen subject claim.",
                    )
                return sub
            except jwt.PyJWTError as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired authentication token.",
                ) from exc

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="JWT verification is not configured on the server.",
        )

    if (
        settings.app.app_env != "production"
        and settings.auth.allow_dev_header_auth
        and x_citizen_id
        and x_citizen_id.strip()
    ):
        return x_citizen_id.strip()

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Provide Bearer token (or X-Citizen-Id in development).",
    )
