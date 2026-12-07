"""
Sahayak AI Engine — Compact Google GenAI (`google-genai`) Intent & Orchestration Agent.

Branch:
    feature/discovery-query-intent

Responsibility:
    Uses Google's official `google-genai` SDK (`GEMINI_API_KEY` from `.env`) with strict
    structured JSON schema output (`LLMIntentDecision`) and low temperature (`0.1`) to:
      1. Classify nuanced citizen queries across English, Hinglish, Hindi, and Marathi.
      2. Ground answers strictly on the citizen's MongoDB profile, verified documents,
         pending applications, and the MongoDB `schemes` catalog (zero hallucinated schemes).
      3. Generate max 1–2 concise follow-up questions when intent or target scheme is ambiguous.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from app.config import get_settings
from app.intent.constants import IntentType
from app.intent.schemas import CitizenReadinessSnapshot, SchemeCandidateMatch

logger = logging.getLogger(__name__)

# Ensure `.env` is loaded even when invoked from standalone scripts/tests
load_dotenv()


class LLMIntentDecision(BaseModel):
    """Structured schema enforced on the Google GenAI response."""

    intent: str = Field(
        ...,
        description=(
            "One of: PENDING_SCHEMES_STATUS, CHECK_ELIGIBILITY, SCHEME_QNA, "
            "START_APPLICATION, DOCUMENT_VAULT_QUERY, CLARIFICATION_NEEDED"
        ),
    )
    confidence: float = Field(..., ge=0.0, le=1.0)
    matched_scheme_id: Optional[str] = Field(
        default=None,
        description="Exact scheme_id from provided catalog if applicable, else null.",
    )
    assistant_message: str = Field(
        ...,
        description="Concise 1-3 sentence helpful citizen response grounded ONLY on provided MongoDB data.",
    )
    follow_up_questions: List[str] = Field(
        default_factory=list,
        description="Up to 2 short clarifying questions if information or target scheme is missing.",
    )


INTENT_AGENT_SYSTEM_PROMPT = """You are the Sahayak Citizen Intent & Orchestration Agent for Indian Public Welfare Schemes.
STRICT GUARDRAILS:
1. Classify the user's query into EXACTLY ONE intent:
   - PENDING_SCHEMES_STATUS: Asking about pending applications, submitted form status, tracking, or ARN.
   - CHECK_ELIGIBILITY: Asking which government schemes/benefits they qualify for or recommend for them.
   - SCHEME_QNA: Asking questions about a scheme's benefits, eligibility rules, or required documents.
   - START_APPLICATION: Asking to apply, fill a form, register, or start creating an ID/scheme (e.g., "I don't have Voter ID, start with my Voter ID").
   - DOCUMENT_VAULT_QUERY: Asking which documents are already saved/uploaded/verified in their own vault.
   - CLARIFICATION_NEEDED: Ambiguous request (e.g., "apply now" without naming any scheme and no prior session scheme).
2. NEVER invent scheme_ids, benefits, or statuses. `matched_scheme_id` MUST be chosen ONLY from `available_schemes` or `null`.
3. Ground `assistant_message` strictly on `citizen_readiness` (verified documents, pending applications, missing documents) and `available_schemes`.
4. Reply in the same language tone as the citizen (English, simple Hindi, Marathi, or polite Hinglish) in 1 to 3 crisp sentences.
"""


class SahayakIntentAgent:
    """Lightweight Google GenAI SDK agent for grounded intent classification & orchestration."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        enabled: bool = True,
    ) -> None:
        settings = get_settings()
        env_key = os.getenv("GEMINI_API_KEY") or (
            settings.gemini.effective_api_key.get_secret_value()
            if settings.gemini.effective_api_key
            else None
        )
        self._api_key = api_key if api_key is not None else env_key
        self._model_name = model_name or os.getenv("DEFAULT_MODEL") or settings.ai.default_model
        self._enabled = enabled
        self._client: Any = None

    @property
    def is_configured(self) -> bool:
        return bool(
            self._enabled
            and self._api_key
            and "your_" not in self._api_key.lower()
            and len(self._api_key.strip()) > 15
        )

    def _get_client(self) -> Any:
        if self._client is None:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(timeout=8_000),
            )
        return self._client

    def analyze(
        self,
        redacted_query: str,
        lexical_hint: IntentType,
        lexical_confidence: float,
        candidate_schemes: List[SchemeCandidateMatch],
        all_schemes: List[Dict[str, Any]],
        citizen_readiness: CitizenReadinessSnapshot,
        session_context: Dict[str, Any],
        preferred_language: str = "en",
    ) -> Optional[LLMIntentDecision]:
        """
        Invoke Google GenAI (`google-genai`) with structured JSON output.
        Returns `None` on network/quota/parse failure so caller falls back deterministically.
        """
        if not self.is_configured:
            return None

        compact_catalog = [
            {
                "scheme_id": s.get("scheme_id"),
                "name": s.get("name"),
                "short_name": s.get("short_name", ""),
                "category": s.get("category", ""),
                "benefits": (s.get("benefits") or [])[:2],
                "required_documents": [
                    d.get("doc_type") if isinstance(d, dict) else str(d)
                    for d in (s.get("required_documents") or [])
                ],
            }
            for s in all_schemes[:12]
        ]

        prompt_payload = {
            "citizen_query": redacted_query,
            "preferred_language": preferred_language,
            "lexical_signal_hint": {
                "intent": lexical_hint.value,
                "confidence": lexical_confidence,
            },
            "top_semantic_matches": [m.model_dump() for m in candidate_schemes],
            "session_memory": {
                "last_intent": session_context.get("last_intent"),
                "last_scheme_id": session_context.get("last_scheme_id"),
            },
            "citizen_readiness": citizen_readiness.model_dump(),
            "available_schemes": compact_catalog,
        }

        candidate_models = [self._model_name]
        for fallback_m in ("gemini-3.5-flash-lite", "gemini-3.5-flash"):
            if fallback_m not in candidate_models:
                candidate_models.append(fallback_m)

        try:
            from google.genai import types

            client = self._get_client()
            last_exc: Optional[Exception] = None
            for model_id in candidate_models:
                try:
                    response = client.models.generate_content(
                        model=model_id,
                        contents=json.dumps(prompt_payload, ensure_ascii=False),
                        config=types.GenerateContentConfig(
                            system_instruction=INTENT_AGENT_SYSTEM_PROMPT,
                            temperature=0.1,
                            max_output_tokens=600,
                            response_mime_type="application/json",
                            response_schema=LLMIntentDecision,
                        ),
                    )
                    if response and response.text:
                        data = json.loads(response.text)
                        self._model_name = model_id
                        return LLMIntentDecision.model_validate(data)
                except Exception as m_exc:
                    last_exc = m_exc
                    if "404" in str(m_exc) or "NOT_FOUND" in str(m_exc):
                        continue
                    break
            if last_exc:
                logger.warning("SahayakIntentAgent fallback triggered (%s): %s", type(last_exc).__name__, last_exc)
            return None
        except Exception as exc:
            logger.warning("SahayakIntentAgent fallback triggered (%s): %s", type(exc).__name__, exc)
            return None
