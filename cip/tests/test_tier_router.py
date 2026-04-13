import pytest

from cip.tier_router import TierRouter
from cip.config import settings


@pytest.mark.asyncio
async def test_t0_task_returns_none_without_provider_call():
    called = {"count": 0}

    async def invoke_provider(**kwargs):
        called["count"] += 1
        return "ok"

    router = TierRouter(invoke_provider)
    result = await router.complete(
        task_id="orch.classify",
        prompt="deterministic",
        temperature=0.2,
        max_tokens=100,
    )

    assert result is None
    assert called["count"] == 0


@pytest.mark.asyncio
async def test_t3_degrades_to_t2_when_premium_unavailable():
    original_anthropic = settings.ANTHROPIC_API_KEY
    original_openrouter = settings.OPENROUTER_API_KEY
    original_premium = settings.OPENROUTER_HAS_PREMIUM
    original_groq = settings.GROQ_API_KEY
    try:
        settings.ANTHROPIC_API_KEY = None
        settings.OPENROUTER_API_KEY = None
        settings.OPENROUTER_HAS_PREMIUM = False
        settings.GROQ_API_KEY = "test-key"

        async def invoke_provider(**kwargs):
            assert kwargs["provider"] == "groq"
            assert kwargs["model"] == "llama-3.3-70b-versatile"
            return "fallback-response"

        router = TierRouter(invoke_provider)
        response = await router.complete(
            task_id="rapporteur.report",
            prompt="test",
            temperature=0.3,
            max_tokens=200,
        )
        assert response == "fallback-response"
    finally:
        settings.ANTHROPIC_API_KEY = original_anthropic
        settings.OPENROUTER_API_KEY = original_openrouter
        settings.OPENROUTER_HAS_PREMIUM = original_premium
        settings.GROQ_API_KEY = original_groq
