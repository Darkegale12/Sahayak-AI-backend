"""
Citizen AI Engine — AI Providers Package.

Layer:
    Core → Providers

Responsibility:
    Abstract interfaces and concrete implementations for AI model
    interactions. Decouples agents from specific LLM/embedding vendors
    so that Gemini can be replaced with local models or mocks.
"""

from app.providers.base import LLMProvider, EmbeddingProvider, OCRProvider

__all__ = ["LLMProvider", "EmbeddingProvider", "OCRProvider"]
