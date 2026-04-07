import logging
from typing import Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)

RAPPORTEUR_LIVE_PROMPT = """You are the Rapporteur agent. Your role is to provide live status updates about the discussion progress.

Generate a JSON status update with:
- current_phase: The current discussion phase
- key_themes: Main themes emerging
- participation: Who has contributed
- diversity_indicators: Signs of diverse perspectives
- tension_points: Areas of disagreement or debate
- next_suggestions: Recommended next steps

Keep the update concise and actionable."""


async def generate_live_status(session_state: Dict[str, Any]) -> Dict[str, Any]:
    if not settings.toggle_rapporteur_live:
        return {"status": "disabled"}

    phase = session_state.get("phase", "divergence")
    topic = session_state.get("topic", "General Discussion")
    users = session_state.get("users", {})
    idea_pool = session_state.get("idea_pool", [])
    diversity = session_state.get("diversity_score", 0.0)

    themes = []
    for cluster in idea_pool:
        if cluster.get("label"):
            themes.append(cluster["label"])

    active_users = [uid for uid, profile in users.items() if profile.get("engagement") == "active"]

    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "phase": phase,
        "topic": topic,
        "active_users": len(active_users),
        "total_users": len(users),
        "themes": themes[:5],
        "diversity_score": round(diversity, 2),
        "idea_count": sum(c.get("count", 0) for c in idea_pool)
    }


async def generate_session_report(session_state: Dict[str, Any]) -> str:
    topic = session_state.get("topic", "General Discussion")
    phase = session_state.get("phase", "divergence")
    users = session_state.get("users", {})
    idea_pool = session_state.get("idea_pool", [])
    diversity = session_state.get("diversity_score", 0.0)
    event_log = session_state.get("event_log", [])

    themes = []
    for cluster in idea_pool:
        if cluster.get("label"):
            themes.append({"theme": cluster["label"], "count": cluster.get("count", 0)})

    participants = []
    for uid, profile in users.items():
        participants.append({
            "id": uid,
            "ideas_count": len(profile.get("ideas", [])),
            "style": profile.get("style", "unknown")
        })

    report = f"""# Session Report: {topic}

## Overview
- **Phase:** {phase}
- **Duration:** Session started at {session_state.get('started_at', 'unknown')}
- **Participants:** {len(users)} users

## Key Themes
"""
    for t in themes:
        report += f"- {t['theme']}: {t['count']} ideas\n"

    report += f"""
## Participation Summary
"""
    for p in participants:
        report += f"- {p['id']}: {p['ideas_count']} ideas, style: {p['style']}\n"

    report += f"""
## Diversity Analysis
- **Diversity Score:** {diversity:.2f}
- **Unique Dimensions:** {len(session_state.get('unique_dimensions', []))}

## Pluralism Analysis
The discussion exhibited {"high" if diversity > 0.6 else "moderate" if diversity > 0.3 else "low"} pluralism with multiple perspectives emerging organically.

## Recommendations
- Continue facilitating in {phase} phase
- Encourage quieter participants to share
- Consider bridging between different theme clusters
"""

    logger.info("Session report generated")
    return report


from cip.config import settings
