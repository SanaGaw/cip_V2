import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


async def classify_idea(idea: str, author_id: str, session_state: Dict[str, Any]) -> Dict[str, Any]:
    logger.info(f"Classifying idea from {author_id}: {idea[:50]}...")

    if not session_state.get("idea_pool"):
        cluster_id = "cluster_0"
        session_state["idea_pool"].append({
            "cluster_id": cluster_id,
            "label": "Initial Ideas",
            "ideas": [idea],
            "count": 1,
            "author_ids": [author_id],
            "dimension": "general",
            "tension_with": None,
            "phase_created": session_state.get("phase", "divergence"),
            "circulation_count": 0
        })
        return {"cluster_id": cluster_id, "band": "new", "dimension": "general"}

    return {"cluster_id": "cluster_0", "band": "high", "dimension": "general"}


async def check_stagnation(session_state: Dict[str, Any]) -> bool:
    phase = session_state.get("phase", "divergence")
    stagnation = session_state.get("stagnation_counter", 0)

    thresholds = {
        "divergence": settings.stagnation_n_divergence,
        "exploration": settings.stagnation_n_exploration,
        "evaluation": settings.stagnation_n_evaluation
    }

    threshold = thresholds.get(phase, 5)
    return stagnation >= threshold


def compute_diversity_score(session_state: Dict[str, Any]) -> float:
    idea_pool = session_state.get("idea_pool", [])
    if not idea_pool:
        return 0.0

    dimensions = set()
    for cluster in idea_pool:
        if cluster.get("dimension"):
            dimensions.add(cluster["dimension"])

    unique_dims = len(dimensions)
    total_ideas = sum(c.get("count", 0) for c in idea_pool)

    if total_ideas == 0:
        return 0.0

    return min(1.0, unique_dims / max(1, total_ideas))


from cip.config import settings
