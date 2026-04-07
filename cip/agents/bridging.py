import logging
import math
from typing import Dict, Any, List, Optional
from cip.config import settings

logger = logging.getLogger(__name__)

DECAY_HALF_LIFE = 10

_embedder = None


def _get_embedder():
    global _embedder
    if _embedder is None:
        try:
            from sentence_transformers import SentenceTransformer
            _embedder = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Sentence transformer loaded for Bridging Engine")
        except Exception as e:
            logger.warning(f"sentence-transformers not available: {e}")
            _embedder = None
    return _embedder


def compute_bridge(
    new_idea: str,
    user_profile: Dict[str, Any],
    orchestrator_hint: Optional[str] = None,
    current_turn: int = 0
) -> Dict[str, Any]:
    user_ideas = user_profile.get("ideas", [])
    stance_history = user_profile.get("stance_history", [])

    if not user_ideas:
        return {
            "mode": "PROBE",
            "idea": new_idea,
            "connection": "",
            "similarity_score": 0.0,
            "stance_signal": "none"
        }

    embedder = _get_embedder()
    if embedder is not None:
        try:
            import numpy as np
            from sklearn.metrics.pairwise import cosine_similarity
            idea_vec = embedder.encode([new_idea])
            user_vecs = embedder.encode(user_ideas)
            sims = cosine_similarity(idea_vec, user_vecs)[0]
            max_sim = float(np.max(sims))
            best_idea = user_ideas[int(np.argmax(sims))]
        except Exception as e:
            logger.warning(f"Embedding similarity failed: {e}")
            max_sim = 0.5
            best_idea = user_ideas[-1]
    else:
        max_sim = 0.5
        best_idea = user_ideas[-1]

    if max_sim >= 0.60:
        semantic_mode = "EXTEND"
    elif max_sim <= 0.25:
        semantic_mode = "PROBE"
    else:
        semantic_mode = "CHALLENGE"

    stance_signal = "neutral"
    if stance_history and semantic_mode in ("EXTEND", "CHALLENGE"):
        weighted_agree = 0.0
        total_weight = 0.0
        for record in stance_history:
            age = current_turn - record.get("turn", 0)
            w = math.exp(-0.693 * age / DECAY_HALF_LIFE)
            w *= record.get("confidence", 0.5)
            stance = record.get("stance", "neutral")
            if stance == "agree":
                weighted_agree += w
            elif stance == "disagree":
                weighted_agree -= w
            total_weight += w

        if total_weight > 0:
            net = weighted_agree / total_weight
            if net > 0.3:
                stance_signal = "agree"
                semantic_mode = "EXTEND"
            elif net < -0.3:
                stance_signal = "disagree"
                semantic_mode = "CHALLENGE"
            else:
                stance_signal = "unstable"
                semantic_mode = "PROBE"

    final_mode = orchestrator_hint or semantic_mode

    return {
        "mode": final_mode,
        "idea": new_idea,
        "connection": best_idea,
        "similarity_score": round(max_sim, 3),
        "stance_signal": stance_signal
    }


async def bridge_idea(
    idea: str,
    source_user: str,
    target_user: str,
    session_state: Dict[str, Any],
    orchestrator_hint: Optional[str] = None,
    current_turn: int = 0
) -> Dict[str, Any]:
    if not settings.toggle_bridging_engine:
        return {"mode": "LISTEN", "idea": idea, "connection": "", "similarity_score": 0.0, "stance_signal": "none"}

    target_profile = session_state.get("users", {}).get(target_user, {})
    result = compute_bridge(idea, target_profile, orchestrator_hint, current_turn)
    logger.info(f"Bridged idea from {source_user} to {target_user}: mode={result['mode']}, sim={result['similarity_score']}, stance={result['stance_signal']}")
    return result
