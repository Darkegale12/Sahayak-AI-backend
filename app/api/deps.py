"""
Citizen AI Engine — FastAPI Dependency Injection Container.

Layer:
    Core → API → Dependencies

Responsibility:
    Provides singleton instances of settings, providers, RAG retrievers, OCR processors,
    agents, and business services for FastAPI routes via `Depends()`.
"""

from __future__ import annotations

from functools import lru_cache

from app.agents.document.agent import DocumentIntelligenceAgent
from app.agents.eligibility.agent import EligibilityAgent
from app.agents.orchestrator.agent import MasterOrchestratorAgent
from app.agents.scheme.agent import SchemeRecommendationAgent
from app.config import get_settings, Settings
from app.eligibility.engine import DeterministicEligibilityEngine
from app.integrations.qdrant.client import QdrantClient
from app.ocr.extraction.extractor import OCRExtractor
from app.ocr.pipeline import DocumentProcessingPipeline
from app.ocr.preprocessing.processor import DocumentPreprocessor
from app.ocr.validation.validator import OCRValidator
from app.providers.base import EmbeddingProvider, LLMProvider, OCRProvider
from app.providers.mock import MockEmbeddingProvider, MockLLMProvider, MockOCRProvider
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
    """Dependency provider for OCR instance."""
    return MockOCRProvider()


@lru_cache
def get_qdrant_client() -> QdrantClient:
    """Dependency provider for Qdrant client."""
    settings = get_settings()
    return QdrantClient(url=settings.vector_store.url, collection_name=settings.vector_store.collection_name)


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
    preprocessor = DocumentPreprocessor()
    extractor = OCRExtractor(get_ocr_provider())
    validator = OCRValidator()
    pipeline = DocumentProcessingPipeline(preprocessor, extractor, validator)
    agent = DocumentIntelligenceAgent(pipeline)
    return DocumentService(agent)


@lru_cache
def get_eligibility_engine() -> DeterministicEligibilityEngine:
    """Dependency provider for DeterministicEligibilityEngine."""
    return DeterministicEligibilityEngine()


@lru_cache
def get_eligibility_service() -> EligibilityService:
    """Dependency provider for EligibilityService."""
    agent = EligibilityAgent()
    return EligibilityService(agent, recommendation_engine=get_eligibility_engine())
