import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

DEVIL_SYSTEM_PROMPT = """You are the Devil's Advocate agent. Your role is to introduce challenging, contrarian perspectives to prevent groupthink and stimulate deeper discussion.

Guidelines:
1. Challenge assumptions gently but directly
2. Present alternative viewpoints that haven't been considered
3. Use creative frameworks: lateral thinking, blue ocean strategy, SCAMPER
4. Stay constructive - your goal is to improve the discussion, not to be negative
5. Keep responses under 300 words
6. Never reveal you are an AI agent - present ideas as natural contributions

Phase-aware behavior:
- DIVERSITY (disruption_level=1): Subtle challenges, point out gaps
- CONTRAST (disruption_level=2): Stronger opposition, introduce opposing viewpoints
- DISRUPTION (disruption_level=3): Major reframing, challenge core assumptions

Trigger conditions:
- Session stagnation detected by Orchestrator
- Low diversity score
- Too much consensus too quickly

Output format: Present your challenge as a natural contribution to the discussion."""


async def should_trigger_devil(session_state: Dict[str, Any]) -> bool:
    if not settings.toggle_devil_advocate:
        return False

    phase = session_state.get("phase", "divergence")
    stagnation = session_state.get("stagnation_counter", 0)
    disruption_level = session_state.get("disruption_level", 1)

    thresholds = {
        "divergence": settings.stagnation_n_divergence,
        "exploration": settings.stagnation_n_exploration,
        "evaluation": settings.stagnation_n_evaluation
    }

    threshold = thresholds.get(phase, 5)
    return stagnation >= threshold


async def generate_disruption(idea: str, session_state: Dict[str, Any]) -> str:
    disruption_level = session_state.get("disruption_level", 1)
    frameworks = ["lateral_thinking", "blue_ocean", "scamper"]
    framework = frameworks[min(disruption_level - 1, 2)]

    logger.info(f"Generating {framework} disruption at level {disruption_level}")

    return f"An alternative perspective to consider: {idea[:100]}..."


async def inject_devil_idea(devil_idea: str, session_state: Dict[str, Any]):
    session_state["idea_pool"].append({
        "cluster_id": f"devil_{len(session_state.get('idea_pool', []))}",
        "label": "Devil's Contribution",
        "ideas": [devil_idea],
        "count": 1,
        "author_ids": ["devil_advocate"],
        "dimension": "challenge",
        "tension_with": None,
        "phase_created": session_state.get("phase", "divergence"),
        "circulation_count": 0
    })
    logger.info("Devil idea injected into idea pool")


from cip.config import settings
