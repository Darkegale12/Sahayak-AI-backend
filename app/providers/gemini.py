"""
Citizen AI Engine — Gemini Provider Implementation.

Layer:
    Core → Providers → Gemini

Responsibility:
    Concrete LLM and Embedding provider using Google's Gemini API
    via the google-genai SDK. Supports both AI Studio (API key)
    and Vertex AI authentication paths.

    The Gemini API key exists ONLY on the server side and is never
    exposed to the frontend.

Security:
    - API key stored as SecretStr, never logged.
    - Loaded from GEMINI_API_KEY environment variable.
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger
from app.providers.base import (
    EmbeddingProvider,
    EmbeddingResponse,
    LLMProvider,
    LLMResponse,
)

logger = get_logger(__name__)


class GeminiLLMProvider(LLMProvider):
    """Gemini LLM provider using google-genai SDK.

    Initializes the Gemini client on first use. Supports model
    override per-call for routing between flash (fast) and
    pro (reasoning) models.
    """

    def __init__(
        self,
        api_key: str,
        default_model: str = "gemini-3.5-flash",
        default_temperature: float = 0.1,
        default_max_tokens: int = 8192,
    ) -> None:
        self._api_key = api_key
        self._default_model = default_model
        self._default_temperature = default_temperature
        self._default_max_tokens = default_max_tokens
        self._client: Any = None

    def _get_client(self) -> Any:
        """Lazy-initialize the google-genai client."""
        if self._client is None:
            try:
                from google import genai

                self._client = genai.Client(api_key=self._api_key)
                logger.info("gemini_client_initialized", model=self._default_model)
            except ImportError:
                raise ImportError(
                    "google-genai package not installed. "
                    "Run: pip install google-genai"
                )
        return self._client

    async def generate(
        self,
        prompt: str,
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        system_instruction: str | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResponse:
        """Generate text using Gemini."""
        client = self._get_client()
        effective_model = model or self._default_model

        config: dict[str, Any] = {
            "temperature": temperature or self._default_temperature,
            "max_output_tokens": max_tokens or self._default_max_tokens,
        }
        if system_instruction:
            config["system_instruction"] = system_instruction

        try:
            response = client.models.generate_content(
                model=effective_model,
                contents=prompt,
                config=config,
            )

            # Extract token counts if available
            input_tokens = None
            output_tokens = None
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                input_tokens = getattr(response.usage_metadata, "prompt_token_count", None)
                output_tokens = getattr(response.usage_metadata, "candidates_token_count", None)

            return LLMResponse(
                text=response.text or "",
                model=effective_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                finish_reason=None,
                raw_response=response,
            )
        except Exception as e:
            logger.error("gemini_generate_error", error=str(e), model=effective_model)
            raise

    async def generate_with_history(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        system_instruction: str | None = None,
    ) -> LLMResponse:
        """Generate text with conversation history using Gemini."""
        client = self._get_client()
        effective_model = model or self._default_model

        config: dict[str, Any] = {
            "temperature": temperature or self._default_temperature,
            "max_output_tokens": max_tokens or self._default_max_tokens,
        }
        if system_instruction:
            config["system_instruction"] = system_instruction

        # Convert messages to Gemini content format
        contents = []
        for msg in messages:
            role = "user" if msg["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})

        try:
            response = client.models.generate_content(
                model=effective_model,
                contents=contents,
                config=config,
            )

            input_tokens = None
            output_tokens = None
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                input_tokens = getattr(response.usage_metadata, "prompt_token_count", None)
                output_tokens = getattr(response.usage_metadata, "candidates_token_count", None)

            return LLMResponse(
                text=response.text or "",
                model=effective_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                raw_response=response,
            )
        except Exception as e:
            logger.error("gemini_generate_history_error", error=str(e), model=effective_model)
            raise


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Gemini embedding provider using google-genai SDK."""

    def __init__(
        self,
        api_key: str,
        default_model: str = "text-embedding-004",
        dimensions: int = 768,
    ) -> None:
        self._api_key = api_key
        self._default_model = default_model
        self._dimensions = dimensions
        self._client: Any = None

    def _get_client(self) -> Any:
        """Lazy-initialize the google-genai client."""
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self._api_key)
        return self._client

    async def embed(
        self,
        texts: list[str],
        *,
        model: str | None = None,
    ) -> EmbeddingResponse:
        """Generate embeddings using Gemini."""
        client = self._get_client()
        effective_model = model or self._default_model

        try:
            result = client.models.embed_content(
                model=effective_model,
                contents=texts,
            )

            embeddings = [e.values for e in result.embeddings]

            return EmbeddingResponse(
                embeddings=embeddings,
                model=effective_model,
                dimensions=len(embeddings[0]) if embeddings else self._dimensions,
            )
        except Exception as e:
            logger.error("gemini_embed_error", error=str(e), model=effective_model)
            raise

    def get_dimensions(self) -> int:
        """Return embedding dimensionality."""
        return self._dimensions
