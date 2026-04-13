import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from cip.config import settings
from cip.llm_clients import call_orchestrator

logger = logging.getLogger(__name__)

_embedder = None
_event_counter: Dict[str, int] = {}


def _get_embedder():
    global _embedder
    if _embedder is None:
        try:
            from sentence_transformers import SentenceTransformer
            _embedder = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Sentence transformer loaded for Orchestrator")
        except Exception as e:
            logger.warning(f"sentence-transformers not available: {e}")
            _embedder = None
    return _embedder


ORCH_SYSTEM_PROMPT = """You are the analytical core of a structured deliberation system. You classify ideas, detect stagnation, and route new content. You are NOT creative. You reason carefully and output structured JSON.

CURRENT SESSION STATE ----------
Topic: {SESSION_TOPIC}
Phase: {SESSION_PHASE}
Target mode: {TARGET_MODE}
Diversity score: {DIVERSITY_SCORE}
Unique dimensions so far: {UNIQUE_DIMENSIONS}
Stagnation counter: {STAGNATION_COUNTER}

CURRENT IDEA POOL --------
{IDEA_POOL_JSON}

INCOMING IDEA ------
Author ID: {AUTHOR_ID}
Raw idea: {IDEA_TEXT}

LAST 3 PROFILE UPDATE SUMMARIES ----------------
{PROFILE_SUMMARIES_LAST3}

CHAIN-OF-THOUGHT REASONING (complete all steps before outputting JSON)
---------------------------------
Step 1 - SIMILARITY CHECK: Compare the incoming idea against every existing cluster label + sample ideas. For each cluster, estimate similarity as: high (>0.85) / borderline (0.65-0.85) / low (<0.65). Identify the single best-matching cluster and its similarity band.
Step 2 - DIMENSION ASSESSMENT: List the distinct conceptual dimensions already in the pool. Ask: does this new idea introduce a dimension NOT yet in the list? Answer yes/no with one sentence of justification.
Step 3 - TENSION CHECK: Does this idea logically contradict or meaningfully challenge any existing cluster? If yes, name the cluster and describe the tension in 10 words or fewer.
Step 4 - ROUTING: Given the last 3 profile updates, which participants would most benefit from receiving this idea? Consider: whose stance this would challenge (CHALLENGE mode), whose thinking this extends (EXTEND mode), who hasn't engaged with this dimension. Name up to 4 user IDs and the recommended framing mode for each.
Step 5 - MINORITY BOOST CHECK: Are there any clusters with circulation_count < 2 that have been in the pool for more than 5 minutes? If yes, add them to additional_circulate list.

OUTPUT (strict JSON, no markdown, no commentary outside this structure)
---------------------------------
{{"cluster_label": "2-5 word noun phrase", "dimension": "which conceptual aspect this addresses", "is_new_dimension": true, "similarity_band": "high|borderline|low", "best_match_cluster": "cluster_id or null", "tension_with": [{{"cluster_id": "...", "tension": "10 words max"}}], "circulate_to": [{{"user_id": "...", "framing_mode": "EXTEND|CHALLENGE|PROBE"}}], "additional_circulate": ["cluster_id"], "routing_note": "one sentence"}}"""


def _cosine_similarity_idea(idea: str, cluster_ideas: List[str]) -> float:
    embedder = _get_embedder()
    if not embedder or not cluster_ideas:
        return 0.0
    try:
        import numpy as np
        from sklearn.metrics.pairwise import cosine_similarity
        idea_vec = embedder.encode([idea])
        cluster_vecs = embedder.encode(cluster_ideas)
        sims = cosine_similarity(idea_vec, cluster_vecs)[0]
        return float(np.max(sims))
    except Exception as e:
        logger.warning(f"Cosine similarity failed: {e}")
        return 0.0


def _get_profile_summaries(session_state: Dict[str, Any]) -> str:
    users = session_state.get("users", {})
    summaries = []
    for uid, profile in list(users.items())[:3]:
        summaries.append(f"{uid}: style={profile.get('style','?')}, engagement={profile.get('engagement','?')}, ideas={len(profile.get('ideas',[]))}")
    return "\n".join(summaries) if summaries else "No profiles yet"


async def classify_idea(idea: str, author_id: str, session_state: Dict[str, Any]) -> Dict[str, Any]:
    logger.info(f"Classifying idea from {author_id}: {idea[:60]}...")

    idea_pool = session_state.get("idea_pool", {})
    if isinstance(idea_pool, list):
        idea_pool = {c["cluster_id"]: c for c in idea_pool}
        session_state["idea_pool"] = idea_pool

    best_match_id = None
    best_sim = 0.0

    for cluster_id, cluster in idea_pool.items():
        cluster_texts = cluster.get("ideas", [])[:5]
        if cluster.get("label"):
            cluster_texts = [cluster["label"]] + cluster_texts
        sim = _cosine_similarity_idea(idea, cluster_texts)
        if sim > best_sim:
            best_sim = sim
            best_match_id = cluster_id

    if best_sim >= settings.similarity_threshold_high:
        band = "high"
    elif best_sim >= settings.similarity_threshold_low:
        band = "borderline"
        session_state.setdefault("borderline_log", []).append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "idea": idea[:100],
            "similarity": round(best_sim, 3),
            "cluster": best_match_id
        })
    else:
        band = "low"

    orch_prompt = ORCH_SYSTEM_PROMPT.format(
        SESSION_TOPIC=session_state.get("topic", "General Discussion"),
        SESSION_PHASE=session_state.get("phase", "divergence"),
        TARGET_MODE=session_state.get("target_mode", "clarify_tensions"),
        DIVERSITY_SCORE=round(session_state.get("diversity_score", 0.0), 3),
        UNIQUE_DIMENSIONS=session_state.get("unique_dimensions", []),
        STAGNATION_COUNTER=session_state.get("stagnation_counter", 0),
        IDEA_POOL_JSON=json.dumps([
            {"cluster_id": cid, "label": c.get("label"), "dimension": c.get("dimension"), "count": c.get("count", 0)}
            for cid, c in idea_pool.items()
        ], indent=2)[:2000],
        AUTHOR_ID=author_id,
        IDEA_TEXT=idea,
        PROFILE_SUMMARIES_LAST3=_get_profile_summaries(session_state)
    )

    orch_result = None
    should_call_llm = band == "borderline"
    if should_call_llm:
        try:
            raw = await call_orchestrator(
                messages=[{"role": "user", "content": orch_prompt}],
                max_tokens=settings.max_tokens_orch,
                temperature=settings.temp_orch,
                task_id="orch.tension_check",
            )
            if raw:
                json_match = __import__("re").search(r'\{.*\}', raw, __import__("re").DOTALL)
                if json_match:
                    orch_result = json.loads(json_match.group())
        except Exception as e:
            logger.error(f"Orchestrator LLM call failed: {e}")

    if not orch_result:
        orch_result = {
            "cluster_label": "New Idea",
            "dimension": "general",
            "is_new_dimension": band == "low",
            "similarity_band": band,
            "best_match_cluster": best_match_id if band != "low" else None,
            "tension_with": [],
            "circulate_to": [],
            "additional_circulate": [],
            "routing_note": "Fallback classification"
        }

    _update_idea_pool(idea, author_id, band, orch_result, session_state)
    _update_diversity_and_stagnation(orch_result, session_state)
    await _check_minority_protection(session_state)

    return orch_result


def _update_idea_pool(idea: str, author_id: str, band: str, orch_result: Dict, session_state: Dict[str, Any]):
    idea_pool = session_state.setdefault("idea_pool", {})
    best_match = orch_result.get("best_match_cluster")

    if band == "high" and best_match and best_match in idea_pool:
        cluster = idea_pool[best_match]
        cluster["ideas"].append(idea)
        cluster["count"] = cluster.get("count", 0) + 1
        if author_id not in cluster.get("author_ids", []):
            cluster["author_ids"].append(author_id)
    else:
        cluster_id = f"cluster_{len(idea_pool)}"
        dimension = orch_result.get("dimension", "general")
        idea_pool[cluster_id] = {
            "cluster_id": cluster_id,
            "label": orch_result.get("cluster_label", "New Cluster"),
            "ideas": [idea],
            "count": 1,
            "author_ids": [author_id],
            "dimension": dimension,
            "tension_with": [t.get("cluster_id") for t in orch_result.get("tension_with", [])],
            "phase_created": session_state.get("phase", "divergence"),
            "circulation_count": 0
        }
        if orch_result.get("is_new_dimension") and dimension not in session_state.get("unique_dimensions", []):
            session_state.setdefault("unique_dimensions", []).append(dimension)


def _update_diversity_and_stagnation(orch_result: Dict, session_state: Dict[str, Any]):
    idea_pool = session_state.get("idea_pool", {})
    total_clusters = len(idea_pool)
    unique_dims = len(session_state.get("unique_dimensions", []))
    new_score = round(unique_dims / max(1, total_clusters), 3)

    old_score = session_state.get("diversity_score", 0.0)
    session_state["diversity_score"] = new_score

    if orch_result.get("is_new_dimension"):
        session_state["stagnation_counter"] = 0
    else:
        session_state["stagnation_counter"] = session_state.get("stagnation_counter", 0) + 1

    logger.info(f"Diversity score: {old_score} -> {new_score}, stagnation: {session_state['stagnation_counter']}")


async def _check_minority_protection(session_state: Dict[str, Any]):
    if not settings.toggle_minority_protection:
        return

    idea_pool = session_state.get("idea_pool", {})
    now = datetime.now(timezone.utc)
    minority_clusters = []

    for cluster_id, cluster in idea_pool.items():
        if cluster.get("circulation_count", 0) < 2 and cluster.get("count", 0) >= 1:
            phase_created = cluster.get("phase_created_at")
            if phase_created:
                try:
                    created_at = datetime.fromisoformat(phase_created)
                    age_minutes = (now - created_at).total_seconds() / 60
                    if age_minutes > settings.minority_min_age_minutes:
                        minority_clusters.append(cluster_id)
                except Exception:
                    pass

    if minority_clusters:
        logger.info(f"Minority boost flagged for clusters: {minority_clusters}")
        session_state.setdefault("event_log", []).append({
            "timestamp": now.isoformat(),
            "event_type": "minority_boost",
            "payload": {"clusters": minority_clusters}
        })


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
    idea_pool = session_state.get("idea_pool", {})
    if isinstance(idea_pool, list):
        idea_pool = {c["cluster_id"]: c for c in idea_pool}
    total_clusters = len(idea_pool)
    if total_clusters == 0:
        return 0.0
    unique_dims = len(session_state.get("unique_dimensions", []))
    return round(unique_dims / total_clusters, 3)
