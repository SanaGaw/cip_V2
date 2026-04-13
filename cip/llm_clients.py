import asyncio
import hashlib
import logging
import time
from typing import Optional, Dict, Any, List

import anthropic
import httpx

from cip.config import settings
from cip.db import get_cached_llm_response, increment_llm_cache_hit, save_llm_cache
from cip.tier_router import TierRouter

logger = logging.getLogger(__name__)
_tier_router: Optional[TierRouter] = None


class LLMProviderError(Exception):
    pass


class LLMRateLimitError(LLMProviderError):
    pass


class LLMClientError(LLMProviderError):
    pass


class LLMServerError(LLMProviderError):
    pass


class LLMNetworkError(LLMProviderError):
    pass


async def call_anthropic(
    messages: List[Dict[str, str]],
    system: str = "",
    max_tokens: int = 400,
    temperature: float = 0.7,
    model: str = "claude-haiku-3-5"
) -> str:
    if not settings.ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY not configured")

    try:
        client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        response = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=messages
        )
        return response.content[0].text
    except Exception as e:
        msg = str(e).lower()
        if "429" in msg or "rate limit" in msg:
            raise LLMRateLimitError("Anthropic rate limited") from e
        if "400" in msg or "bad request" in msg or "invalid" in msg:
            raise LLMClientError("Anthropic client error") from e
        if "500" in msg or "internal" in msg or "server" in msg:
            raise LLMServerError("Anthropic server error") from e
        raise LLMNetworkError("Anthropic request failed") from e


async def call_gemini(
    messages: List[Dict[str, str]],
    max_tokens: int = 400,
    temperature: float = 0.7
) -> str:
    if not settings.GOOGLE_AI_API_KEY:
        raise ValueError("GOOGLE_AI_API_KEY not configured")

    prompt = ""
    for msg in messages:
        prompt += f"{msg['role'].upper()}: {msg['content']}\n"

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
                headers={"Content-Type": "application/json"},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": temperature,
                        "maxOutputTokens": max_tokens
                    }
                },
                params={"key": settings.GOOGLE_AI_API_KEY},
                timeout=30.0
            )
        if response.status_code == 429:
            raise LLMRateLimitError("Gemini rate limited")
        if 400 <= response.status_code < 500:
            raise LLMClientError(f"Gemini client error {response.status_code}")
        if response.status_code >= 500:
            raise LLMServerError(f"Gemini server error {response.status_code}")

        data = response.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except httpx.RequestError as e:
        raise LLMNetworkError("Gemini request failed") from e
    except LLMProviderError:
        raise
    except Exception as e:
        raise LLMProviderError("Gemini failed") from e


async def call_groq(
    messages: List[Dict[str, str]],
    max_tokens: int = 700,
    temperature: float = 0.2,
    model: str = "llama-3.3-70b-versatile"
) -> Optional[str]:
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY not configured")

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature
                },
                timeout=30.0
            )
        if response.status_code == 429:
            raise LLMRateLimitError("Groq rate limited")
        if 400 <= response.status_code < 500:
            raise LLMClientError(f"Groq client error {response.status_code}")
        if response.status_code >= 500:
            raise LLMServerError(f"Groq server error {response.status_code}")

        data = response.json()
        return data["choices"][0]["message"]["content"]
    except httpx.RequestError as e:
        raise LLMNetworkError("Groq request failed") from e
    except LLMProviderError:
        raise
    except Exception as e:
        raise LLMProviderError("Groq failed") from e


async def call_openrouter(
    messages: List[Dict[str, str]],
    model: str = "deepseek/deepseek-chat",
    max_tokens: int = 700,
    temperature: float = 0.2
) -> Optional[str]:
    if not settings.OPENROUTER_API_KEY:
        raise ValueError("OPENROUTER_API_KEY not configured")

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature
                },
                timeout=30.0
            )
        if response.status_code == 429:
            raise LLMRateLimitError("OpenRouter rate limited")
        if 400 <= response.status_code < 500:
            raise LLMClientError(f"OpenRouter client error {response.status_code}")
        if response.status_code >= 500:
            raise LLMServerError(f"OpenRouter server error {response.status_code}")

        data = response.json()
        return data["choices"][0]["message"]["content"]
    except httpx.RequestError as e:
        raise LLMNetworkError("OpenRouter request failed") from e
    except LLMProviderError:
        raise
    except Exception as e:
        raise LLMProviderError("OpenRouter failed") from e


def _make_prompt_hash(
    provider: str,
    model: str,
    prompt: str,
    temperature: float,
    system: str = ""
) -> str:
    seed = "\n".join([provider, model, str(temperature), system, prompt])
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _messages_to_prompt_text(
    messages: List[Dict[str, str]],
    include_system: bool = False,
    system: str = ""
) -> str:
    prompt_parts = []
    if include_system and system:
        prompt_parts.append(f"SYSTEM: {system}")
    for msg in messages:
        prompt_parts.append(f"{msg['role'].upper()}: {msg['content']}")
    return "\n".join(prompt_parts)


async def _call_provider(
    provider: str,
    model: str,
    prompt: str,
    temperature: float,
    max_tokens: Optional[int] = None,
    system: str = ""
) -> Optional[str]:
    messages = [{"role": "user", "content": prompt}]

    if provider == "gemini":
        return await call_gemini(messages, max_tokens or 400, temperature)
    if provider == "anthropic":
        return await call_anthropic(messages, system, max_tokens or 400, temperature, model)
    if provider == "groq":
        return await call_groq(messages, max_tokens or 700, temperature, model)
    if provider == "openrouter":
        return await call_openrouter(messages, model, max_tokens or 700, temperature)
    raise ValueError(f"Unsupported provider: {provider}")


async def cached_llm_call(
    provider: str,
    model: str,
    prompt: str,
    temperature: float,
    ttl_seconds: int = 3600,
    cacheable: bool = True,
    max_tokens: Optional[int] = None,
    system: str = ""
) -> Optional[str]:
    if not cacheable or not settings.LLM_CACHE_ENABLED:
        return await _call_provider(provider, model, prompt, temperature, max_tokens, system)

    prompt_hash = _make_prompt_hash(provider, model, prompt, temperature, system)
    cached = await get_cached_llm_response(prompt_hash, ttl_seconds)
    if cached:
        await increment_llm_cache_hit(prompt_hash)
        logger.info("LLM cache hit: provider=%s model=%s prompt_hash=%s", provider, model, prompt_hash)
        return cached["response"]

    logger.info("LLM cache miss: provider=%s model=%s prompt_hash=%s", provider, model, prompt_hash)
    response = await _call_provider(provider, model, prompt, temperature, max_tokens, system)
    if response is not None:
        await save_llm_cache(prompt_hash, provider, model, response)
    return response


def get_tier_router() -> TierRouter:
    global _tier_router
    if _tier_router is None:
        _tier_router = TierRouter(_invoke_provider_with_cache)
    return _tier_router


async def _invoke_provider_with_cache(
    provider: str,
    model: str,
    prompt: str,
    temperature: float,
    max_tokens: int,
    cacheable: bool,
) -> Optional[str]:
    return await cached_llm_call(
        provider=provider,
        model=model,
        prompt=prompt,
        temperature=temperature,
        ttl_seconds=settings.LLM_CACHE_TTL_SECONDS,
        cacheable=cacheable,
        max_tokens=max_tokens,
    )


def reset_tier_session_usage() -> None:
    get_tier_router().reset_session_usage()


def get_tier_telemetry() -> Dict[str, Dict[str, Any]]:
    return get_tier_router().get_telemetry()


async def call_with_tier(
    task_id: str,
    prompt: str,
    temperature: float,
    max_tokens: int,
    cacheable: bool = True,
) -> Optional[str]:
    return await get_tier_router().complete(
        task_id=task_id,
        prompt=prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        cacheable=cacheable,
    )


async def call_llm_with_fallback(
    prompt: str,
    task_type: str = "conversation",
    temperature: float = 0.7,
    cacheable: bool = True
) -> str:
    providers = settings.PROVIDER_CHAINS.get(task_type, [])
    if not providers:
        raise ValueError(f"No provider chain configured for task_type={task_type}")

    max_tokens_map = {
        "conversation": settings.max_tokens_conv,
        "extraction": settings.max_tokens_orch,
        "summary": settings.max_tokens_rap,
        "report": settings.max_tokens_rap,
    }
    max_tokens = max_tokens_map.get(task_type, settings.max_tokens_conv)
    last_error = None

    for provider in providers:
        model = settings.PROVIDER_MODELS.get(provider)
        if not model:
            logger.error("Unknown provider in chain: %s", provider)
            continue

        for attempt in range(2):
            start = time.perf_counter()
            try:
                result = await cached_llm_call(
                    provider,
                    model,
                    prompt,
                    temperature,
                    ttl_seconds=settings.LLM_CACHE_TTL_SECONDS,
                    cacheable=cacheable,
                    max_tokens=max_tokens
                )
                if not result:
                    raise LLMProviderError("Provider returned no content")

                latency_ms = int((time.perf_counter() - start) * 1000)
                logger.info(
                    "LLM call success: provider=%s model=%s task=%s latency=%dms",
                    provider,
                    model,
                    task_type,
                    latency_ms
                )
                return result
            except LLMRateLimitError as e:
                logger.warning(
                    "LLM rate limit, switching provider: provider=%s model=%s task=%s error=%s",
                    provider,
                    model,
                    task_type,
                    e
                )
                last_error = e
                break
            except (LLMServerError, LLMNetworkError) as e:
                if attempt == 0:
                    logger.warning(
                        "LLM transient failure, retrying once: provider=%s model=%s task=%s error=%s",
                        provider,
                        model,
                        task_type,
                        e
                    )
                    await asyncio.sleep(2)
                    continue
                logger.warning(
                    "LLM provider failed after retry: provider=%s model=%s task=%s error=%s",
                    provider,
                    model,
                    task_type,
                    e
                )
                last_error = e
                break
            except LLMClientError as e:
                logger.error(
                    "LLM client error, switching provider: provider=%s model=%s task=%s error=%s",
                    provider,
                    model,
                    task_type,
                    e
                )
                last_error = e
                break
            except ValueError as e:
                logger.warning(
                    "LLM provider unavailable, switching provider: provider=%s model=%s task=%s error=%s",
                    provider,
                    model,
                    task_type,
                    e
                )
                last_error = e
                break
            except Exception as e:
                logger.error(
                    "LLM provider unexpected failure: provider=%s model=%s task=%s error=%s",
                    provider,
                    model,
                    task_type,
                    e
                )
                last_error = e
                break

    raise LLMProviderError(
        f"All providers failed for task_type={task_type}"
    ) from last_error


async def call_conv_agent(
    messages: List[Dict[str, str]],
    system: str,
    max_tokens: int = 400,
    temperature: float = 0.7
) -> str:
    prompt = _messages_to_prompt_text(messages, include_system=True, system=system)
    result = await call_with_tier(
        task_id="conv.LISTEN",
        prompt=prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        cacheable=True,
    )
    if not result:
        raise LLMProviderError("Conversation tier router returned no content")
    return result


async def call_orchestrator(
    messages: List[Dict[str, str]],
    max_tokens: int = 700,
    temperature: float = 0.2,
    task_id: str = "orch.tension_check",
) -> Optional[str]:
    prompt = _messages_to_prompt_text(messages, include_system=False)
    try:
        return await call_with_tier(
            task_id=task_id,
            prompt=prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            cacheable=True,
        )
    except LLMProviderError as e:
        logger.error(f"Orchestrator LLM fallback failed: {e}")
        return None


async def call_devil(
    messages: List[Dict[str, str]],
    max_tokens: int = 300,
    temperature: float = 0.95,
    task_id: str = "devil.standard",
) -> Optional[str]:
    prompt = _messages_to_prompt_text(messages, include_system=False)
    try:
        return await call_with_tier(
            task_id=task_id,
            prompt=prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            cacheable=False,
        )
    except LLMProviderError as e:
        logger.error(f"Devil LLM fallback failed: {e}")
        return None


async def call_rapporteur(
    messages: List[Dict[str, str]],
    system: str,
    max_tokens: int = 1800,
    temperature: float = 0.3,
    task_id: str = "rapporteur.phase",
) -> str:
    prompt = f"{system}\n\n{_messages_to_prompt_text(messages, include_system=False)}"
    response = await call_with_tier(
        task_id=task_id,
        prompt=prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        cacheable=True,
    )
    return response or '{"status": "error", "alert": "Rapporteur unavailable"}'
