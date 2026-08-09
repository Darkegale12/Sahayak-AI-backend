"""
Citizen AI Engine — Provider Abstractions.

Layer:
    Core → Providers → Base

Responsibility:
    Abstract base classes defining the contracts that all AI provider
    implementations must satisfy. This allows the system to swap
    between Gemini, local models, and mock providers without
    changing agent or service code.

    Concrete implementations:
      - GeminiLLMProvider / GeminiEmbeddingProvider (providers/gemini.py)
      - MockLLMProvider / MockEmbeddingProvider (providers/mock.py)
      - Future: LocalModelProvider, AnthropicProvider, etc.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class LLMResponse:
    """Standardized response from any LLM provider."""

    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    finish_reason: str | None = None
    raw_response: Any = None


@dataclass
class EmbeddingResponse:
    """Standardized response from any embedding provider."""

    embeddings: list[list[float]]
    model: str
    dimensions: int
    token_count: int | None = None


class LLMProvider(ABC):
    """Abstract interface for Large Language Model providers.

    All LLM interactions in the system go through this interface,
    ensuring that no agent is tightly coupled to a specific vendor.
    """

    @abstractmethod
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
        """Generate a text completion.

        Args:
            prompt: The user prompt or instruction.
            model: Override the default model.
            temperature: Override the default temperature.
            max_tokens: Override the default max output tokens.
            system_instruction: System-level instruction for the model.
            response_format: JSON schema for structured output.

        Returns:
            Standardized LLMResponse.
        """
        ...

    @abstractmethod
    async def generate_with_history(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        system_instruction: str | None = None,
    ) -> LLMResponse:
        """Generate a completion with conversation history.

        Args:
            messages: List of {"role": "user"|"assistant", "content": "..."}.
            model: Override the default model.
            temperature: Override the default temperature.
            max_tokens: Override the default max output tokens.
            system_instruction: System-level instruction.

        Returns:
            Standardized LLMResponse.
        """
        ...


class EmbeddingProvider(ABC):
    """Abstract interface for text embedding providers."""

    @abstractmethod
    async def embed(
        self,
        texts: list[str],
        *,
        model: str | None = None,
    ) -> EmbeddingResponse:
        """Generate embeddings for a list of texts.

        Args:
            texts: Texts to embed.
            model: Override the default embedding model.

        Returns:
            Standardized EmbeddingResponse.
        """
        ...

    @abstractmethod
    def get_dimensions(self) -> int:
        """Return the embedding dimensionality for the current model."""
        ...


class OCRProvider(ABC):
    """Abstract interface for OCR providers.

    Note: OCR is often CPU-intensive. Implementations should be
    designed so that heavy processing can later be offloaded to
    background workers.
    """

    @abstractmethod
    async def extract_text(
        self,
        image_bytes: bytes,
        *,
        language: str = "en",
    ) -> dict[str, Any]:
        """Extract text from an image.

        Args:
            image_bytes: Raw image bytes (JPEG, PNG, etc.).
            language: Expected language code.

        Returns:
            Dict with keys: 'text', 'confidence', 'regions' (list of detected text regions).
        """
        ...

    @abstractmethod
    async def extract_from_pdf(
        self,
        pdf_bytes: bytes,
        *,
        language: str = "en",
        pages: list[int] | None = None,
    ) -> dict[str, Any]:
        """Extract text from a PDF document.

        Args:
            pdf_bytes: Raw PDF bytes.
            language: Expected language code.
            pages: Specific page numbers to process (1-indexed). None = all pages.

        Returns:
            Dict with keys: 'pages' (list of per-page results), 'full_text', 'confidence'.
        """
        ...
