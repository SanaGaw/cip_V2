import json
import logging
import re
import asyncio
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from cip.config import settings
from cip.llm_clients import call_rapporteur

logger = logging.getLogger(__name__)

RAP_LIVE_SYSTEM_PROMPT = """You are the Rapporteur — the real-time monitoring agent for a structured deliberation session. You output a compact JSON status object for the facilitator dashboard. You are precise, analytical, and never interpret beyond what the data shows.

SESSION SNAPSHOT --------
Topic: {SESSION_TOPIC}
Phase: {SESSION_PHASE}
Target mode: {TARGET_MODE}
Duration (minutes): {DURATION_MINUTES}
Active participants: {ACTIVE_USERS}
Total messages processed: {TOTAL_MESSAGES}
Diversity score: {DIVERSITY_SCORE}
Stagnation counter: {STAGNATION_COUNTER}

IDEA POOL SUMMARY --------
{IDEA_POOL_JSON}

PROFILE SUMMARY (engagement levels) --------
{PROFILE_SUMMARY}

RECENT EVENT LOG (last 10 events) --------
{RECENT_EVENTS}

OUTPUT: A single JSON object with these keys exactly:
{{"phase": "...", "diversity_score": 0.0, "stagnation_level": "none|low|medium|high", "active_dimensions": [...], "alert": "one sentence or null", "minority_clusters": [...], "engagement_summary": {{"high": N, "medium": N, "low": N}}, "next_action_hint": "one sentence for facilitator or null"}}

No markdown. No commentary. JSON only."""

RAP_REPORT_SYSTEM_PROMPT = """You are the Rapporteur — the post-session analyst for a structured deliberation session. You produce a structured report for the facilitator and stakeholders. Your report is factual, analytical, and grounded entirely in the session data provided. Do not invent ideas or positions not present in the data.

SESSION DATA -------
Topic: {SESSION_TOPIC}
Phase at close: {SESSION_PHASE}
Duration: {DURATION_MINUTES} minutes
Participants: {ACTIVE_USERS}
Total messages: {TOTAL_MESSAGES}
Final diversity score: {DIVERSITY_SCORE}

COMPLETE IDEA POOL ----------
{IDEA_POOL_JSON}

USER PROFILES (anonymised) -----
{PROFILES_JSON}

EVENT LOG ----------
{EVENT_LOG_JSON}

ICE METRIC DATA --------
Minority ideas (circulation < 2): {MINORITY_COUNT}
Average quality proxy (circulation * count): {ICE_PROXY}

OUTPUT: A structured report with EXACTLY these 8 sections, each as a markdown heading:

## 1. Executive Summary
2-3 sentences covering what was explored, whether stagnation occurred, and final diversity score.

## 2. Idea Landscape
List every cluster with: label, dimension, idea count, how many unique participants contributed, circulation count, tension clusters.

## 3. Dominant Positions
The 3 most-developed clusters with a one-sentence characterisation of each position.

## 4. Minority Positions and Under-Circulated Ideas
Every cluster with circulation_count < 2. For each: label, dimension, why it may have been under-explored (analyst's hypothesis based only on pool data).

## 5. Pluralism Analysis
How many unique conceptual dimensions were explored. Were any dimensions avoided or only touched by a single participant? Rate the pluralism: Low / Medium / High with justification.

## 6. Engagement and Contribution Analysis
Based on profile data: participation distribution (balanced/skewed), engagement level breakdown, any participant whose ideas were not circulated at all.

## 7. Process Alerts
List any stagnation events, minority boost triggers, or devil's advocate injections from the event log with timestamps.

## 8. Facilitator Recommendations
3-5 concrete, actionable recommendations for the next session or follow-up, based strictly on the gaps identified in sections 4 and 5."""


def _compute_ice_proxy(idea_pool: Dict) -> float:
    if not idea_pool:
        return 0.0
    minority = [c for c in idea_pool.values() if c.get("circulation_count", 0) < 2]
    if not minority:
        return 0.0
    total = len(idea_pool)
    proxy = sum(c.get("circulation_count", 0) * c.get("count", 1) for c in minority)
    return round(proxy / total, 3)


def _compute_stagnation_level(stagnation: int, phase: str) -> str:
    thresholds = {"divergence": settings.stagnation_n_divergence, "exploration": settings.stagnation_n_exploration, "evaluation": settings.stagnation_n_evaluation}
    threshold = thresholds.get(phase, 5)
    if stagnation == 0:
        return "none"
    ratio = stagnation / threshold
    if ratio < 0.5:
        return "low"
    if ratio < 1.0:
        return "medium"
    return "high"


def _pool_to_json(session_state: Dict[str, Any], truncate: int = 3000) -> str:
    pool = session_state.get("idea_pool", {})
    if isinstance(pool, list):
        pool = {c["cluster_id"]: c for c in pool}
    simplified = [
        {"cluster_id": cid, "label": c.get("label"), "dimension": c.get("dimension"),
         "count": c.get("count", 0), "circulation_count": c.get("circulation_count", 0),
         "tension_with": c.get("tension_with", []), "author_count": len(c.get("author_ids", []))}
        for cid, c in pool.items()
    ]
    return json.dumps(simplified, indent=2)[:truncate]


def _get_profile_summary_text(session_state: Dict[str, Any]) -> str:
    users = session_state.get("users", {})
    lines = []
    for uid, p in users.items():
        lines.append(f"{uid}: style={p.get('style','?')}, engagement={p.get('engagement','medium')}, ideas={len(p.get('ideas',[]))}")
    return "\n".join(lines) if lines else "No profiles"


def _get_engagement_counts(session_state: Dict[str, Any]) -> Dict[str, int]:
    users = session_state.get("users", {})
    counts = {"high": 0, "medium": 0, "low": 0}
    for p in users.values():
        level = p.get("engagement", "medium")
        counts[level] = counts.get(level, 0) + 1
    return counts


async def generate_live_status(session_state: Dict[str, Any]) -> Dict[str, Any]:
    if not settings.toggle_rapporteur_live:
        return {}

    if not settings.rapporteur_live_use_llm:
        pool = session_state.get("idea_pool", {})
        if isinstance(pool, list):
            pool = {c["cluster_id"]: c for c in pool}

        phase = session_state.get("phase", "divergence")
        stagnation = session_state.get("stagnation_counter", 0)
        minority = [cid for cid, c in pool.items() if c.get("circulation_count", 0) < 2]

        return {
            "phase": phase,
            "diversity_score": session_state.get("diversity_score", 0.0),
            "stagnation_level": _compute_stagnation_level(stagnation, phase),
            "active_dimensions": session_state.get("unique_dimensions", []),
            "alert": f"Stagnation at {stagnation}" if _compute_stagnation_level(stagnation, phase) == "high" else None,
            "minority_clusters": minority,
            "engagement_summary": _get_engagement_counts(session_state),
            "next_action_hint": None
        }

    pool = session_state.get("idea_pool", {})
    if isinstance(pool, list):
        pool = {c["cluster_id"]: c for c in pool}

    users = session_state.get("users", {})
    total_messages = sum(len(p.get("ideas", [])) for p in users.values())
    phase = session_state.get("phase", "divergence")
    stagnation = session_state.get("stagnation_counter", 0)
    minority = [cid for cid, c in pool.items() if c.get("circulation_count", 0) < 2]

    started_at = session_state.get("started_at")
    duration = 0
    if started_at:
        try:
            duration = int((datetime.now(timezone.utc) - datetime.fromisoformat(started_at)).total_seconds() / 60)
        except Exception:
            pass

    recent_events = session_state.get("event_log", [])[-10:]

    prompt = RAP_LIVE_SYSTEM_PROMPT.format(
        SESSION_TOPIC=session_state.get("topic", "General Discussion"),
        SESSION_PHASE=phase,
        TARGET_MODE=session_state.get("target_mode", "clarify_tensions"),
        DURATION_MINUTES=duration,
        ACTIVE_USERS=len(users),
        TOTAL_MESSAGES=total_messages,
        DIVERSITY_SCORE=round(session_state.get("diversity_score", 0.0), 3),
        STAGNATION_COUNTER=stagnation,
        IDEA_POOL_JSON=_pool_to_json(session_state, 1500),
        PROFILE_SUMMARY=_get_profile_summary_text(session_state),
        RECENT_EVENTS=json.dumps(recent_events, indent=2)[:800]
    )

    fallback = {
        "phase": phase,
        "diversity_score": session_state.get("diversity_score", 0.0),
        "stagnation_level": _compute_stagnation_level(stagnation, phase),
        "active_dimensions": session_state.get("unique_dimensions", []),
        "alert": f"Stagnation at {stagnation}" if _compute_stagnation_level(stagnation, phase) == "high" else None,
        "minority_clusters": minority,
        "engagement_summary": _get_engagement_counts(session_state),
        "next_action_hint": None
    }

    try:
        raw = await call_rapporteur(
            messages=[{"role": "user", "content": prompt}],
            system=RAP_LIVE_SYSTEM_PROMPT,
            max_tokens=500,
            temperature=0.2,
            task_id="rapporteur.phase",
        )
        import re
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
    except Exception as e:
        logger.error(f"Rapporteur live status LLM call failed: {e}")

    return fallback


async def generate_report(session_state: Dict[str, Any]) -> str:
    pool = session_state.get("idea_pool", {})
    if isinstance(pool, list):
        pool = {c["cluster_id"]: c for c in pool}

    users = session_state.get("users", {})
    total_messages = sum(len(p.get("ideas", [])) for p in users.values())
    phase = session_state.get("phase", "divergence")
    minority_count = len([c for c in pool.values() if c.get("circulation_count", 0) < 2])
    ice_proxy = _compute_ice_proxy(pool)

    started_at = session_state.get("started_at")
    duration = 0
    if started_at:
        try:
            duration = int((datetime.now(timezone.utc) - datetime.fromisoformat(started_at)).total_seconds() / 60)
        except Exception:
            pass

    profiles_simplified = {
        uid: {"engagement": p.get("engagement", "medium"), "ideas_count": len(p.get("ideas", [])),
              "stance_signals": len(p.get("stance_history", [])), "reactions": len(p.get("reaction_log", []))}
        for uid, p in users.items()
    }

    base_prompt = RAP_REPORT_SYSTEM_PROMPT.format(
        SESSION_TOPIC=session_state.get("topic", "General Discussion"),
        SESSION_PHASE=phase,
        DURATION_MINUTES=duration,
        ACTIVE_USERS=len(users),
        TOTAL_MESSAGES=total_messages,
        DIVERSITY_SCORE=round(session_state.get("diversity_score", 0.0), 3),
        IDEA_POOL_JSON=_pool_to_json(session_state, 3000),
        PROFILES_JSON=json.dumps(profiles_simplified, indent=2)[:1000],
        EVENT_LOG_JSON=json.dumps(session_state.get("event_log", [])[-30:], indent=2)[:1500],
        MINORITY_COUNT=minority_count,
        ICE_PROXY=ice_proxy
    )

    try:
        draft_sections = await asyncio.gather(*[
            _draft_section(section, base_prompt)
            for section in [
                "executive_summary",
                "idea_landscape",
                "dominant_positions",
                "minority_positions",
                "pluralism_analysis",
                "engagement_analysis",
                "process_alerts",
                "recommendations",
            ]
        ])
        polish_payload = json.dumps({"drafts": draft_sections, "context_prompt": base_prompt})
        report = await call_rapporteur(
            messages=[{"role": "user", "content": polish_payload}],
            system="You are polishing draft session report sections into one coherent final report with the exact 8 required headings.",
            max_tokens=settings.max_tokens_rap,
            temperature=settings.temp_rap,
            task_id="rapporteur.report",
        )
        return report
    except Exception as e:
        logger.error(f"Rapporteur report LLM call failed: {e}")
        return _fallback_report(session_state, pool, minority_count)


def _fallback_report(session_state: Dict[str, Any], pool: Dict, minority_count: int) -> str:
    lines = [
        "# Session Report (Fallback — LLM unavailable)",
        f"\n## 1. Executive Summary\nSession on \"{session_state.get('topic','?')}\" completed. Diversity score: {session_state.get('diversity_score', 0.0):.3f}.",
        f"\n## 2. Idea Landscape\n"
    ]
    for cid, c in pool.items():
        lines.append(f"- {c.get('label','?')} | dim: {c.get('dimension','?')} | ideas: {c.get('count',0)} | circulated: {c.get('circulation_count',0)}")
    lines += [
        f"\n## 4. Minority Positions\n{minority_count} under-circulated clusters.",
        f"\n## 5. Pluralism Analysis\nUnique dimensions: {len(session_state.get('unique_dimensions', []))}.",
        "\n## 6–8. See raw data in admin dashboard."
    ]
    return "\n".join(lines)


async def _draft_section(section_name: str, context_prompt: str) -> str:
    prompt = f"Draft only section '{section_name}' from this report context.\n\n{context_prompt}"
    return await call_rapporteur(
        messages=[{"role": "user", "content": prompt}],
        system="Generate a concise draft section grounded only in provided data.",
        max_tokens=400,
        temperature=0.2,
        task_id="rapporteur.phase",
    )
