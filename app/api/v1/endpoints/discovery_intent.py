"""
Sahayak AI Engine — Discovery & Query Intent REST Endpoints.

Branch:
    feature/discovery-query-intent

Endpoints:
    - POST /api/v1/intent/resolve       : Main TypeScript search-bar / omnibox intent & guardrail endpoint
    - GET  /api/v1/intent/history/{uid} : Fetches PII-scrubbed intent query history from MongoDB
    - GET  /api/v1/intent/catalog-meta  : Returns supported intents, sample Indian queries & active engine info
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Query

from app.intent.constants import INTENT_TO_MODULE, IntentType
from app.intent.schemas import IntentResolveRequest, IntentResolveResponse
from app.intent.service import DiscoveryIntentService

router = APIRouter(prefix="/intent", tags=["Discovery & Query Intent"])


@lru_cache(maxsize=1)
def get_discovery_intent_service() -> DiscoveryIntentService:
    """Singleton accessor for `DiscoveryIntentService`."""
    return DiscoveryIntentService()


@router.post(
    "/resolve",
    response_model=IntentResolveResponse,
    summary="Resolve Citizen Search/Chat Query Intent with Guardrails & Mongo Context",
)
def resolve_citizen_intent(
    request: IntentResolveRequest,
    service: DiscoveryIntentService = Depends(get_discovery_intent_service),
) -> IntentResolveResponse:
    """
    Primary endpoint for the Frontend TypeScript search/omnibox:
      1. Runs 5-layer safety, compliance, PII-scrubbing, and domain guardrails.
      2. Matches schemes across English, Hinglish, Hindi, and Marathi (alias + semantic embeddings).
      3. Inspects citizen's MongoDB profile, verified documents, and pending applications.
      4. Uses Google GenAI (`google-genai`) + deterministic fallback to return a grounded response
         and exact downstream teammate handoff contract.
    """
    return service.resolve(request)


@router.get(
    "/history/{user_id}",
    summary="List Citizen's Recent PII-Redacted Intent Queries",
)
def get_citizen_intent_history(
    user_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    service: DiscoveryIntentService = Depends(get_discovery_intent_service),
) -> Dict[str, Any]:
    """Fetch recent query intent records for `user_id` from isolated `intent_query_logs` collection."""
    items: List[Dict[str, Any]] = service._store.get_user_intent_history(user_id=user_id, limit=limit)
    return {
        "user_id": user_id,
        "count": len(items),
        "history": items,
    }


@router.get(
    "/catalog-meta",
    summary="Get Supported Intents, Sample Indian Prompts & Engine Status",
)
def get_intent_catalog_metadata(
    service: DiscoveryIntentService = Depends(get_discovery_intent_service),
) -> Dict[str, Any]:
    """Metadata endpoint for Frontend TypeScript omnibox autocomplete & status badges."""
    return {
        "supported_intents": [
            {"intent": intent.value, "target_module": INTENT_TO_MODULE[intent].value}
            for intent in IntentType
        ],
        "embedding_backend": service.embedding_backend,
        "gemini_agent_configured": service.llm_configured,
        "sample_prompts": [
            "I don't have voter ID. Start with my voter ID",
            "Where is my pending scholarship application status?",
            "What schemes am I eligible for?",
            "What documents are required for NSP scholarship?",
            "Mere kaunse kagaz vault mein save hain?",
            "मला शेतकरी योजनेचा फॉर्म भरायचा आहे",
        ],
    }
