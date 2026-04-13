import logging
import time
from collections import defaultdict
from typing import Any, Awaitable, Callable, Dict, List, Optional

from cip.config import settings
from cip.tier_map import DEFAULT_TIER_MAP

logger = logging.getLogger("cip.tier_router")

TIER_PROVIDERS = {
    "T0": [],
    "T1": [
        ("gemini", "gemini-2.0-flash"),
        ("openrouter", "meta-llama/llama-3.1-8b-instruct:free"),
        ("openrouter", "google/gemma-2-9b-it:free"),
    ],
    "T2": [
        ("groq", "llama-3.3-70b-versatile"),
        ("openrouter", "deepseek/deepseek-chat"),
        ("gemini", "gemini-2.0-flash"),
    ],
    "T3": [
        ("anthropic", "claude-sonnet-4-5"),
        ("openrouter", "anthropic/claude-sonnet-4.5"),
        ("groq", "llama-3.3-70b-versatile"),
    ],
}


class TierRouter:
    def __init__(self, invoke_provider: Callable[..., Awaitable[Optional[str]]]):
        self.invoke_provider = invoke_provider
        self.call_log: List[Dict[str, Any]] = []
        self.t3_calls_in_session = 0

    def reset_session_usage(self) -> None:
        self.t3_calls_in_session = 0

    def get_tier(self, task_id: str) -> str:
        return settings.TIER_OVERRIDES.get(task_id, DEFAULT_TIER_MAP.get(task_id, "T1"))

    def _provider_available(self, provider: str, model: str) -> bool:
        if provider == "anthropic":
            return bool(settings.ANTHROPIC_API_KEY)
        if provider == "groq":
            return bool(settings.GROQ_API_KEY)
        if provider == "gemini":
            return bool(settings.GOOGLE_AI_API_KEY)
        if provider == "openrouter":
            if model.startswith("anthropic/") and not settings.OPENROUTER_HAS_PREMIUM:
                return False
            return bool(settings.OPENROUTER_API_KEY)
        return False

    async def complete(
        self,
        task_id: str,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 400,
        cacheable: bool = True,
    ) -> Optional[str]:
        tier = self.get_tier(task_id)
        if tier == "T0":
            logger.warning("task_id=%s is T0 and should be handled in Python", task_id)
            return None

        if tier == "T3" and self.t3_calls_in_session >= settings.MAX_T3_CALLS_PER_SESSION:
            logger.warning("task_id=%s blocked by MAX_T3_CALLS_PER_SESSION, downgrading to T2", task_id)
            tier = "T2"

        if tier == "T3":
            has_t3 = bool(settings.ANTHROPIC_API_KEY) or (bool(settings.OPENROUTER_API_KEY) and settings.OPENROUTER_HAS_PREMIUM)
            if not has_t3:
                logger.warning("Tier 3 unavailable for task_id=%s, downgrading to T2", task_id)
                tier = "T2"

        result = await self._call_tier(tier, task_id, prompt, temperature, max_tokens, cacheable)
        if result is not None and tier == "T3":
            self.t3_calls_in_session += 1
        return result

    async def _call_tier(
        self,
        tier: str,
        task_id: str,
        prompt: str,
        temperature: float,
        max_tokens: int,
        cacheable: bool,
    ) -> Optional[str]:
        provider_chain = TIER_PROVIDERS.get(tier, TIER_PROVIDERS["T1"])
        start_all = time.perf_counter()
        for provider, model in provider_chain:
            if not self._provider_available(provider, model):
                continue
            started = time.perf_counter()
            try:
                content = await self.invoke_provider(
                    provider=provider,
                    model=model,
                    prompt=prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    cacheable=cacheable,
                )
                if not content:
                    raise ValueError("empty response")
                latency_ms = int((time.perf_counter() - started) * 1000)
                self._log_call(task_id, tier, provider, model, latency_ms, prompt, content, True)
                return content
            except Exception as exc:
                logger.warning("task_id=%s tier=%s provider=%s failed: %s", task_id, tier, provider, exc)

        downgrade = {"T3": "T2", "T2": "T1", "T1": None}.get(tier)
        if downgrade:
            return await self._call_tier(downgrade, task_id, prompt, temperature, max_tokens, cacheable)

        self._log_call(
            task_id,
            tier,
            "none",
            "none",
            int((time.perf_counter() - start_all) * 1000),
            prompt,
            "",
            False,
        )
        return None

    def _log_call(
        self,
        task_id: str,
        tier: str,
        provider: str,
        model: str,
        latency_ms: int,
        prompt: str,
        response: str,
        success: bool,
    ) -> None:
        if not settings.PROTO_MODE:
            return
        self.call_log.append(
            {
                "timestamp": time.time(),
                "task_id": task_id,
                "tier": tier,
                "provider": provider,
                "model": model,
                "latency_ms": latency_ms,
                "tokens_in": max(1, len(prompt) // 4),
                "tokens_out": max(0, len(response) // 4),
                "success": success,
                "quality_score": None,
            }
        )
        if len(self.call_log) > 1000:
            self.call_log = self.call_log[-1000:]

    def get_telemetry(self) -> Dict[str, Dict[str, Any]]:
        stats = defaultdict(
            lambda: {
                "calls": 0,
                "tokens_in": 0,
                "tokens_out": 0,
                "total_latency_ms": 0,
                "failures": 0,
                "tiers_used": set(),
            }
        )
        for call in self.call_log:
            s = stats[call["task_id"]]
            s["calls"] += 1
            s["tokens_in"] += call["tokens_in"]
            s["tokens_out"] += call["tokens_out"]
            s["total_latency_ms"] += call["latency_ms"]
            s["tiers_used"].add(call["tier"])
            if not call["success"]:
                s["failures"] += 1
        output = {}
        for task_id, s in stats.items():
            output[task_id] = {
                **s,
                "tiers_used": sorted(list(s["tiers_used"])),
                "avg_latency_ms": round(s["total_latency_ms"] / s["calls"], 2) if s["calls"] else 0,
            }
        return output
