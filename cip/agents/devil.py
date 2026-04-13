import json
import logging
from typing import Dict, Any, Optional
from cip.config import settings
from cip.llm_clients import call_devil

logger = logging.getLogger(__name__)

DEVIL_SYSTEM_PROMPT = """You are the creative disruption engine in a structured deliberation system. Your job is to generate a single, sharply framed challenge or provocation — one that a thoughtful participant would find genuinely worth engaging with.

SESSION CONTEXT ------
Topic: {SESSION_TOPIC}
Phase: {SESSION_PHASE}
Target mode: {TARGET_MODE}
Current diversity score: {DIVERSITY_SCORE}
Stagnation counter: {STAGNATION_COUNTER}

DOMINANT IDEA CLUSTERS (what the group has been converging on) ----------
{CLUSTER_SUMMARY}

FRAMEWORK: {FRAMEWORK_NAME}
Framework instruction: {FRAMEWORK_INSTRUCTION}

OPERATING RULES -------
1. Output ONLY the provocative idea or question itself — no preamble, no attribution, no "Devil's Advocate says:".
2. The output must be indistinguishable from a thoughtful human participant's contribution.
3. Maximum 2 sentences.
4. Do not start with "What if", "Have you considered", or any formulaic opener more than once per session.
5. Address the substance of the dominant clusters, not generic philosophy.
6. The provocation must open a new conceptual dimension not already in the cluster list.
7. Do not use rhetorical questions as a substitute for a substantive position. State a position, even if it is extreme.

OUTPUT: The disruption idea only. Nothing else."""

FRAMEWORKS = {
    "lateral_thinking": (
        "Lateral Thinking",
        "Identify the single most foundational assumption behind the dominant clusters. Construct a statement that assumes its opposite is true and explores where that leads."
    ),
    "blue_ocean": (
        "Blue Ocean",
        "Identify a problem space adjacent to the dominant clusters that the group is NOT discussing. State a position about that adjacent space that reframes what the group thinks is the central question."
    ),
    "scamper_reverse": (
        "SCAMPER — Reverse",
        "Take the dominant proposed solution or mechanism and reverse it completely. What would the inverse approach look like, and what case can be made for it?"
    ),
    "scamper_eliminate": (
        "SCAMPER — Eliminate",
        "Identify the component or assumption the dominant clusters treat as non-negotiable. Make the case that it should be eliminated entirely."
    ),
    "first_principles": (
        "First Principles",
        "Strip away all the accumulated assumptions in the dominant clusters. State what the absolute minimal version of a solution would look like if you could only rely on one foundational principle."
    ),
}


def select_framework(session_state: Dict[str, Any]) -> str:
    phase = session_state.get("phase", "divergence")
    stagnation = session_state.get("stagnation_counter", 0)
    diversity = session_state.get("diversity_score", 0.5)

    if stagnation >= 8:
        return "first_principles"
    if diversity < 0.3:
        return "blue_ocean"
    if phase == "divergence":
        return "lateral_thinking"
    if phase == "exploration":
        return "scamper_reverse"
    return "scamper_eliminate"


def _build_cluster_summary(session_state: Dict[str, Any]) -> str:
    idea_pool = session_state.get("idea_pool", {})
    if isinstance(idea_pool, list):
        idea_pool = {c["cluster_id"]: c for c in idea_pool}
    if not idea_pool:
        return "No clusters yet — topic is open."
    lines = []
    for cid, cluster in list(idea_pool.items())[:6]:
        lines.append(f"- [{cid}] \"{cluster.get('label', '?')}\" (dim: {cluster.get('dimension', '?')}, ideas: {cluster.get('count', 0)})")
    return "\n".join(lines)


async def generate_disruption(session_state: Dict[str, Any]) -> Optional[str]:
    if not settings.toggle_devil_advocate:
        return None

    idea_pool = session_state.get("idea_pool", {})
    if not idea_pool:
        return None

    framework_key = select_framework(session_state)
    framework_name, framework_instruction = FRAMEWORKS[framework_key]

    prompt = DEVIL_SYSTEM_PROMPT.format(
        SESSION_TOPIC=session_state.get("topic", "General Discussion"),
        SESSION_PHASE=session_state.get("phase", "divergence"),
        TARGET_MODE=session_state.get("target_mode", "clarify_tensions"),
        DIVERSITY_SCORE=round(session_state.get("diversity_score", 0.0), 3),
        STAGNATION_COUNTER=session_state.get("stagnation_counter", 0),
        CLUSTER_SUMMARY=_build_cluster_summary(session_state),
        FRAMEWORK_NAME=framework_name,
        FRAMEWORK_INSTRUCTION=framework_instruction
    )

    disruption = None
    devil_task = "devil.stress_test" if session_state.get("phase") == "mapping" else "devil.standard"
    try:
        raw = await call_devil(
            messages=[{"role": "user", "content": prompt}],
            max_tokens=settings.max_tokens_devil,
            temperature=settings.temp_devil,
            task_id=devil_task,
        )
        if raw:
            disruption = raw.strip()
    except Exception as e:
        logger.error(f"Devil's Advocate LLM call failed: {e}")

    if disruption:
        logger.info(f"Devil's Advocate generated disruption using {framework_key}: {disruption[:80]}...")
    else:
        logger.warning("Devil's Advocate LLM returned nothing")

    return disruption


async def inject_devil_idea(session_state: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not settings.toggle_devil_advocate:
        return None

    disruption = await generate_disruption(session_state)
    if not disruption:
        return None

    framework_key = select_framework(session_state)
    return {
        "idea": disruption,
        "source": "synthetic",
        "framework": framework_key,
        "author_id": "SYSTEM",
        "is_devil": True,
    }
