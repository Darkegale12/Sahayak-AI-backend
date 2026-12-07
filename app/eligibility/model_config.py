"""
Sahayak AI Engine — Centralized Eligibility & Recommendation Model Configuration.

Single-Point Model Configuration:
    Change `ELIGIBILITY_MODEL_ID` below (or set `ELIGIBILITY_MODEL_ID` in `.env`)
    to switch provider and model across the entire Eligibility & Recommendation Engine
    without modifying business logic, API endpoints, or tests.

Supported `provider/model-name` formats:
    - "gemini/gemini-3.5-flash-lite"  (Google AI Studio permanent Free Tier, default)
    - "gemini/gemini-3.5-flash"       (Google AI Studio permanent Free Tier)
    - "gemini/gemini-2.5-flash"       (Google AI Studio permanent Free Tier)
    - "ollama/qwen3:8b"               (Local open-source Ollama server, zero cost)
    - "mock/deterministic-ranker"     (Zero-cost offline deterministic fallback)
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import get_settings
from app.observability.logging import get_logger

logger = get_logger(__name__)

# ── Single-Line Model Configuration ─────────────────────────────────────────
ELIGIBILITY_MODEL_ID: str = "gemini/gemini-3.5-flash-lite"

SUPPORTED_TEXT_CAPABILITY = "structured_json_generation"
DEFAULT_TIMEOUT_SECONDS: float = 12.0
MAX_TRANSIENT_RETRIES: int = 1  # Bounded; never retry on 429 quota exhaustion or auth errors

# Permanent free-tier Gemini fallback order if a specific Flash variant returns 404 NOT_FOUND
_FREE_TIER_GEMINI_FALLBACKS: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
)

# Embedding / vision-only / non-text models that lack structured JSON text generation
_UNSUPPORTED_MODEL_HINTS: tuple[str, ...] = (
    "embedding",
    "imagen",
    "veo",
    "tts",
    "whisper",
    "bge-",
)


class ModelCapabilityError(RuntimeError):
    """Raised when the configured model does not support required ranking capabilities."""


class FreeTierQuotaExceededError(RuntimeError):
    """Raised when an external free-tier provider returns HTTP 429 / RESOURCE_EXHAUSTED."""


class StructuredLLMResult(BaseModel):
    """Normalized response returned by any provider adapter."""

    parsed: dict[str, Any] | None = None
    raw_text: str = ""
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    fallback_reason: str | None = None


def parse_model_id(model_id: str | None = None) -> tuple[str, str]:
    """Parse `<provider>/<model-name>` identifier into `(provider, model_name)`."""
    raw = (model_id or os.getenv("ELIGIBILITY_MODEL_ID") or ELIGIBILITY_MODEL_ID).strip()
    if "/" not in raw:
        raise ModelCapabilityError(
            f"Invalid ELIGIBILITY_MODEL_ID '{raw}'. Expected '<provider>/<model-name>' "
            f"(e.g., 'gemini/gemini-3.5-flash-lite' or 'ollama/qwen3:8b')."
        )
    provider, model_name = raw.split("/", 1)
    provider = provider.strip().lower()
    model_name = model_name.strip()
    if not provider or not model_name:
        raise ModelCapabilityError(f"Incomplete ELIGIBILITY_MODEL_ID '{raw}'.")

    low_name = model_name.lower()
    if any(hint in low_name for hint in _UNSUPPORTED_MODEL_HINTS):
        raise ModelCapabilityError(
            f"Configured model '{raw}' does not support capability '{SUPPORTED_TEXT_CAPABILITY}'."
        )

    if provider not in {"gemini", "ollama", "mock"}:
        raise ModelCapabilityError(
            f"Unsupported model provider '{provider}' in '{raw}'. "
            "Supported providers: 'gemini', 'ollama', 'mock'."
        )
    return provider, model_name


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Safely extract a JSON object from LLM text, stripping markdown code fences if present."""
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        loaded = json.loads(cleaned)
        return loaded if isinstance(loaded, dict) else None
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                loaded = json.loads(cleaned[start : end + 1])
                return loaded if isinstance(loaded, dict) else None
            except json.JSONDecodeError:
                return None
    return None


@dataclass
class EligibilityModelConfigInfo:
    """Public diagnostic snapshot (never contains API keys)."""

    model_id: str
    provider: str
    model_name: str
    configured: bool
    free_tier_mode: str


class EligibilityModelAdapter:
    """
    Normalized model-agnostic adapter for eligibility benefit ranking & rationale.

    Supports switching between Google Gemini Free Tier (`gemini/...`), local
    open-source Ollama (`ollama/...`), and offline deterministic (`mock/...`)
    via the single `ELIGIBILITY_MODEL_ID` setting.
    """

    def __init__(
        self,
        model_id: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        enabled: bool = True,
    ) -> None:
        self._raw_model_id = (
            model_id or os.getenv("ELIGIBILITY_MODEL_ID") or ELIGIBILITY_MODEL_ID
        ).strip()
        self.provider, self.model_name = parse_model_id(self._raw_model_id)
        settings = get_settings()
        env_key = os.getenv("GEMINI_API_KEY") or (
            settings.gemini.effective_api_key.get_secret_value()
            if settings.gemini.effective_api_key
            else None
        )
        self._api_key = api_key if api_key is not None else env_key
        self._ollama_base_url = (os.getenv("OLLAMA_BASE_URL") or settings.ollama.base_url).rstrip(
            "/"
        )
        self._timeout = timeout_seconds
        self._enabled = enabled
        self._gemini_client: Any = None

    @property
    def is_available(self) -> bool:
        """Whether an external/local LLM backend is active and usable."""
        if not self._enabled or self.provider == "mock":
            return False
        if self.provider == "gemini":
            key = (self._api_key or "").strip()
            return bool(key and "your_" not in key.lower() and len(key) > 15)
        if self.provider == "ollama":
            return bool(self._ollama_base_url)
        return False

    def get_info(self) -> EligibilityModelConfigInfo:
        """Return non-sensitive metadata for health/diagnostic inspection."""
        tier = (
            "google_ai_studio_free_tier"
            if self.provider == "gemini"
            else ("local_open_source" if self.provider == "ollama" else "offline_deterministic")
        )
        return EligibilityModelConfigInfo(
            model_id=self._raw_model_id,
            provider=self.provider,
            model_name=self.model_name,
            configured=self.is_available,
            free_tier_mode=tier,
        )

    def _get_gemini_client(self) -> Any:
        if self._gemini_client is None:
            from google import genai

            self._gemini_client = genai.Client(api_key=self._api_key)
        return self._gemini_client

    def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[BaseModel],
        max_output_tokens: int = 900,
    ) -> StructuredLLMResult:
        """
        Invoke configured provider and parse against `response_schema`.

        Gracefully returns `parsed=None` with `fallback_reason` if offline,
        rate-limited (429), timed out, auth-failed, or response is malformed.
        """
        if not self.is_available:
            return StructuredLLMResult(
                parsed=None,
                provider=self.provider,
                model=self.model_name,
                fallback_reason="provider_disabled_or_missing_credentials",
            )

        if self.provider == "gemini":
            return self._call_gemini(
                system_instruction=system_instruction,
                prompt=prompt,
                response_schema=response_schema,
                max_output_tokens=max_output_tokens,
            )
        if self.provider == "ollama":
            return self._call_ollama(
                system_instruction=system_instruction,
                prompt=prompt,
                max_output_tokens=max_output_tokens,
            )
        return StructuredLLMResult(
            parsed=None,
            provider="mock",
            model=self.model_name,
            fallback_reason="mock_deterministic_mode",
        )

    def _call_gemini(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[BaseModel],
        max_output_tokens: int,
    ) -> StructuredLLMResult:
        from google.genai import types

        candidates = [self.model_name]
        for fallback in _FREE_TIER_GEMINI_FALLBACKS:
            if fallback not in candidates:
                candidates.append(fallback)

        client = self._get_gemini_client()
        last_error_reason = "gemini_error"

        for model_name in candidates:
            attempts = 0
            while attempts <= MAX_TRANSIENT_RETRIES:
                attempts += 1
                try:

                    def _invoke(target_model: str = model_name) -> Any:
                        return client.models.generate_content(
                            model=target_model,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                system_instruction=system_instruction,
                                temperature=0.1,
                                max_output_tokens=max_output_tokens,
                                response_mime_type="application/json",
                                response_schema=response_schema,
                            ),
                        )

                    with ThreadPoolExecutor(max_workers=1) as pool:
                        response = pool.submit(_invoke).result(timeout=self._timeout)

                    raw_text = (getattr(response, "text", None) or "").strip()
                    parsed = _extract_json_object(raw_text)
                    usage = getattr(response, "usage_metadata", None)
                    in_tok = getattr(usage, "prompt_token_count", None) if usage else None
                    out_tok = getattr(usage, "candidates_token_count", None) if usage else None

                    if parsed is None:
                        return StructuredLLMResult(
                            parsed=None,
                            raw_text=raw_text,
                            provider="gemini",
                            model=model_name,
                            input_tokens=in_tok,
                            output_tokens=out_tok,
                            fallback_reason="malformed_json_output",
                        )

                    return StructuredLLMResult(
                        parsed=parsed,
                        raw_text=raw_text,
                        provider="gemini",
                        model=model_name,
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                    )
                except TimeoutError:
                    last_error_reason = "timeout"
                    continue
                except Exception as exc:
                    msg = str(exc)
                    msg_low = msg.lower()
                    # Never retry on quota exhaustion (429), auth errors (401/403), or bad config
                    if "429" in msg or "resource_exhausted" in msg_low or "quota" in msg_low:
                        logger.warning("gemini_free_tier_quota_exceeded", model=model_name)
                        return StructuredLLMResult(
                            parsed=None,
                            provider="gemini",
                            model=model_name,
                            fallback_reason="free_tier_rate_limit_or_quota_exceeded",
                        )
                    if (
                        "401" in msg
                        or "403" in msg
                        or "api_key" in msg_low
                        or "permission" in msg_low
                    ):
                        logger.warning("gemini_auth_failed", model=model_name)
                        return StructuredLLMResult(
                            parsed=None,
                            provider="gemini",
                            model=model_name,
                            fallback_reason="authentication_failed",
                        )
                    if "404" in msg or "not_found" in msg_low:
                        last_error_reason = "model_not_found"
                        break  # Try next free-tier Gemini Flash variant
                    last_error_reason = f"api_error:{type(exc).__name__}"
                    continue

        return StructuredLLMResult(
            parsed=None,
            provider="gemini",
            model=self.model_name,
            fallback_reason=last_error_reason,
        )

    def _call_ollama(
        self,
        *,
        system_instruction: str,
        prompt: str,
        max_output_tokens: int,
    ) -> StructuredLLMResult:
        url = f"{self._ollama_base_url}/api/generate"
        payload = {
            "model": self.model_name,
            "system": system_instruction,
            "prompt": prompt,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.1, "num_predict": max_output_tokens},
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                res = client.post(url, json=payload)
                if res.status_code != 200:
                    return StructuredLLMResult(
                        parsed=None,
                        provider="ollama",
                        model=self.model_name,
                        fallback_reason=f"ollama_http_{res.status_code}",
                    )
                body = res.json()
                raw_text = str(body.get("response", "")).strip()
                parsed = _extract_json_object(raw_text)
                return StructuredLLMResult(
                    parsed=parsed,
                    raw_text=raw_text,
                    provider="ollama",
                    model=self.model_name,
                    fallback_reason=None if parsed else "malformed_json_output",
                )
        except Exception as exc:
            logger.warning(
                "ollama_call_failed", model=self.model_name, error_type=type(exc).__name__
            )
            return StructuredLLMResult(
                parsed=None,
                provider="ollama",
                model=self.model_name,
                fallback_reason=f"ollama_unavailable:{type(exc).__name__}",
            )


async def run_sync_in_thread(func: Any, *args: Any, **kwargs: Any) -> Any:
    """Helper to run blocking provider calls cleanly inside async FastAPI handlers."""
    return await asyncio.to_thread(func, *args, **kwargs)
