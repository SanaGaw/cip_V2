import logging
import math
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


def detect_stance(text: str) -> str:
    text_lower = text.lower()

    positive_words = ["agree", "yes", "good", "great", "like", "love", "support", "interesting"]
    negative_words = ["disagree", "no", "bad", "wrong", "hate", "but", "however", "challenge"]

    pos_count = sum(1 for w in positive_words if w in text_lower)
    neg_count = sum(1 for w in negative_words if w in text_lower)

    if neg_count > pos_count:
        return "opposing"
    elif pos_count > neg_count:
        return "supporting"
    return "neutral"


def compute_stance_decay(stance_history: List[Dict[str, Any]], half_life: int = 10) -> float:
    if not stance_history:
        return 0.0

    current_time = len(stance_history)
    total_weight = 0.0

    for i, stance in enumerate(stance_history):
        age = current_time - i
        weight = math.pow(0.5, age / half_life)
        direction = 1 if stance.get("stance") == "supporting" else -1 if stance.get("stance") == "opposing" else 0
        total_weight += direction * weight

    return total_weight


def determine_framing_mode(
    source_stance: str,
    target_stance: str,
    orchestrator_hint: Optional[str] = None
) -> str:
    if orchestrator_hint == "EXTEND":
        return "EXTEND"
    elif orchestrator_hint == "CHALLENGE":
        return "CHALLENGE"
    elif orchestrator_hint == "PROBE":
        return "PROBE"

    if source_stance == target_stance:
        return "EXTEND"
    elif source_stance == "opposing" or target_stance == "opposing":
        return "CHALLENGE"
    return "PROBE"


def format_bridged_message(idea: str, mode: str, source_user: str) -> str:
    if mode == "EXTEND":
        return f"Building on that idea: {idea}"
    elif mode == "CHALLENGE":
        return f"An alternative perspective: {idea}"
    elif mode == "PROBE":
        return f"Here's an interesting angle: {idea}"
    return idea


async def bridge_idea(
    idea: str,
    source_user: str,
    target_user: str,
    session_state: Dict[str, Any]
) -> Dict[str, Any]:
    if not settings.toggle_bridging_engine:
        return {"content": idea, "mode": "DIRECT"}

    source_profile = session_state.get("users", {}).get(source_user, {})
    target_profile = session_state.get("users", {}).get(target_user, {})

    source_stance_history = source_profile.get("stance_history", [])
    target_stance_history = target_profile.get("stance_history", [])

    source_stance = detect_stance(idea)
    target_stance = compute_stance_decay(target_stance_history)

    mode = determine_framing_mode(source_stance, "neutral")

    formatted = format_bridged_message(idea, mode, source_user)

    logger.info(f"Bridged idea from {source_user} to {target_user} in {mode} mode")

    return {"content": formatted, "mode": mode}


from cip.config import settings
