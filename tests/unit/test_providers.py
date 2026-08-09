"""Unit tests for AI provider abstractions."""

import pytest
from app.providers.mock import MockEmbeddingProvider, MockLLMProvider, MockOCRProvider


@pytest.mark.asyncio
async def test_mock_llm_provider():
    llm = MockLLMProvider()
    res = await llm.generate("Hello world")
    assert "Mock AI Response" in res.text


@pytest.mark.asyncio
async def test_mock_embedding_provider():
    embed = MockEmbeddingProvider(dimensions=768)
    res = await embed.embed(["test string"])
    assert len(res.embeddings[0]) == 768


@pytest.mark.asyncio
async def test_mock_ocr_provider():
    ocr = MockOCRProvider()
    res = await ocr.extract_text(b"fake_image_bytes")
    assert "MOCK EXTRACTED TEXT" in res["text"]
