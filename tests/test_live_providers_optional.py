"""
Optional live integration tests for configured AI providers.
These tests only execute when real API keys are provided in environment variables.
They NEVER run paid models and NEVER mark a provider working from mocked responses.
"""
import os
import pytest

from app.providers.cloudflare_provider import CloudflareProvider
from app.providers.gemini_provider import GeminiProvider
from app.providers.groq_provider import GroqProvider
from app.providers.huggingface_provider import HuggingFaceProvider
from app.providers.nvidia_provider import NvidiaProvider
from app.providers.openrouter_provider import OpenRouterProvider


@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")
async def test_live_gemini_connection():
    res = await GeminiProvider().test_connection(os.environ["GEMINI_API_KEY"])
    assert res.connected, res.message


@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("GROQ_API_KEY"), reason="GROQ_API_KEY not set")
async def test_live_groq_connection():
    res = await GroqProvider().test_connection(os.environ["GROQ_API_KEY"])
    assert res.connected, res.message


@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("OPENROUTER_API_KEY"), reason="OPENROUTER_API_KEY not set")
async def test_live_openrouter_connection():
    res = await OpenRouterProvider().test_connection(os.environ["OPENROUTER_API_KEY"])
    assert res.connected, res.message


@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("HF_API_TOKEN"), reason="HF_API_TOKEN not set")
async def test_live_huggingface_connection():
    res = await HuggingFaceProvider().test_connection(os.environ["HF_API_TOKEN"])
    assert res.connected, res.message


@pytest.mark.asyncio
@pytest.mark.skipif(
    not (os.getenv("CLOUDFLARE_API_TOKEN") and os.getenv("CLOUDFLARE_ACCOUNT_ID")),
    reason="CLOUDFLARE_API_TOKEN or CLOUDFLARE_ACCOUNT_ID not set",
)
async def test_live_cloudflare_connection():
    res = await CloudflareProvider().test_connection(
        os.environ["CLOUDFLARE_API_TOKEN"], account_id=os.environ["CLOUDFLARE_ACCOUNT_ID"]
    )
    assert res.connected, res.message


@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("NVIDIA_API_KEY"), reason="NVIDIA_API_KEY not set")
async def test_live_nvidia_connection():
    res = await NvidiaProvider().test_connection(os.environ["NVIDIA_API_KEY"])
    assert res.connected, res.message
