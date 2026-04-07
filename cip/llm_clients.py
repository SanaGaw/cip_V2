import logging
import time
from typing import Optional, Dict, Any, List

import anthropic
import httpx

from cip.config import settings

logger = logging.getLogger(__name__)


async def call_anthropic(
    messages: List[Dict[str, str]],
    system: str = "",
    max_tokens: int = 400,
    temperature: float = 0.7,
    model: str = "claude-haiku-3-5"
) -> str:
    if not settings.ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY not configured")

    for attempt in range(2):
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
            logger.warning(f"Anthropic attempt {attempt + 1} failed: {e}")
            if attempt == 0:
                time.sleep(2)
            else:
                raise

    return "I'm gathering my thoughts - give me a moment."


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

    for attempt in range(2):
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
            data = response.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            logger.warning(f"Gemini attempt {attempt + 1} failed: {e}")
            if attempt == 0:
                time.sleep(2)
            else:
                raise

    return "I'm gathering my thoughts - give me a moment."


async def call_groq(
    messages: List[Dict[str, str]],
    max_tokens: int = 700,
    temperature: float = 0.2,
    model: str = "llama-3.3-70b-versatile"
) -> Optional[str]:
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY not configured")

    for attempt in range(2):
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
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            logger.warning(f"Groq attempt {attempt + 1} failed: {e}")
            if attempt == 0:
                time.sleep(2)
            else:
                return None

    return None


async def call_openrouter(
    messages: List[Dict[str, str]],
    model: str = "deepseek/deepseek-chat",
    max_tokens: int = 700,
    temperature: float = 0.2
) -> Optional[str]:
    if not settings.OPENROUTER_API_KEY:
        raise ValueError("OPENROUTER_API_KEY not configured")

    for attempt in range(2):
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
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            logger.warning(f"OpenRouter attempt {attempt + 1} failed: {e}")
            if attempt == 0:
                time.sleep(2)
            else:
                return None

    return None


async def call_conv_agent(
    messages: List[Dict[str, str]],
    system: str,
    max_tokens: int = 400,
    temperature: float = 0.7
) -> str:
    if settings.GOOGLE_AI_API_KEY:
        return await call_gemini(messages, max_tokens, temperature)
    elif settings.ANTHROPIC_API_KEY:
        return await call_anthropic(messages, system, max_tokens, temperature)
    else:
        raise ValueError("No LLM API key configured")


async def call_orchestrator(
    messages: List[Dict[str, str]],
    max_tokens: int = 700,
    temperature: float = 0.2
) -> Optional[str]:
    if settings.GROQ_API_KEY:
        result = await call_groq(messages, max_tokens, temperature)
        if result:
            return result

    if settings.OPENROUTER_API_KEY:
        return await call_openrouter(messages, "deepseek/deepseek-chat", max_tokens, temperature)

    return None


async def call_devil(
    messages: List[Dict[str, str]],
    max_tokens: int = 300,
    temperature: float = 0.95
) -> Optional[str]:
    if settings.OPENROUTER_API_KEY:
        return await call_openrouter(
            messages,
            "meta-llama/llama-3.1-8b-instruct:free",
            max_tokens,
            temperature
        )

    return None


async def call_rapporteur(
    messages: List[Dict[str, str]],
    system: str,
    max_tokens: int = 1800,
    temperature: float = 0.3
) -> str:
    if settings.GOOGLE_AI_API_KEY:
        return await call_gemini(messages, max_tokens, temperature)
    elif settings.ANTHROPIC_API_KEY:
        return await call_anthropic(messages, system, max_tokens, temperature)
    else:
        return '{"status": "error", "alert": "Rapporteur unavailable"}'
