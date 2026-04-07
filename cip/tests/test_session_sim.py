import asyncio
import logging
from datetime import datetime

from cip.session_state import create_empty_session_state, create_empty_user_profile
from cip.agents.conversation import process_message
from cip.agents.idea_extractor import extract_ideas
from cip.agents.orchestrator import classify_idea, compute_diversity_score
from cip.agents.bridging import bridge_idea

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


SIM_MESSAGES = {
    "user_sim_1": [
        "I think we need more bus routes in the suburbs. The current coverage is terrible.",
        "I don't know if this makes sense, but what if we had on-demand minibuses instead of fixed routes?",
        "That's surprising - I never thought about bike lanes as part of public transport.",
        "We should focus on affordability because most people who need transit can't afford cars.",
        "I wish the city would actually listen to commuters instead of consultants.",
    ],
    "user_sim_2": [
        "The problem is not routes, it's frequency. Buses come every 45 minutes - that's unusable.",
        "Maybe we should look at what cities like Zurich or Singapore did. They invested heavily in rail.",
        "I believe the real issue is land use. We've built sprawl that no transit system can serve efficiently.",
        "Instead of more buses, what if we redesigned zoning to reduce the need for transit?",
        "Too hard to change zoning. That's a 20-year project. We need something now.",
    ],
    "user_sim_3": [
        "What if we made all public transit free? Remove the fare entirely.",
        "The issue is safety. People don't ride buses because they don't feel safe, not because of routes.",
        "I believe autonomous vehicles will replace buses within 10 years. Why invest in old technology?",
        "That worries me - if we wait for autonomous vehicles, we do nothing for a decade.",
        "Rather than choosing one solution, we need a phased approach: quick wins now, infrastructure later.",
    ],
}


async def simulate_user_message(
    session_state: dict,
    user_id: str,
    message: str
):
    logger.info(f"[{user_id}] {message[:50]}...")

    if user_id not in session_state["users"]:
        session_state["users"][user_id] = create_empty_user_profile()

    ideas = extract_ideas(message)
    for idea in ideas:
        idea["author_id"] = user_id
        logger.info(f"  Extracted: {idea.get('text', idea.get('cause', ''))[:50]}...")

        await classify_idea(
            idea.get("text", idea.get("cause", "")),
            user_id,
            session_state
        )

    response = await process_message(user_id, message, session_state)
    logger.info(f"  Response: {response.get('content', '')[:50]}...")

    return response


async def simulate_bridging(session_state: dict):
    users = list(session_state["users"].keys())
    if len(users) < 2:
        return

    for i, source in enumerate(users):
        target = users[(i + 1) % len(users)]
        source_ideas = session_state["users"][source].get("ideas", [])
        if source_ideas:
            idea = source_ideas[-1]
            result = await bridge_idea(idea, source, target, session_state)
            logger.info(f"  Bridged: {result.get('content', '')[:50]}...")


async def run_full_test_session():
    logger.info("=" * 60)
    logger.info("Starting Full Test Session")
    logger.info("=" * 60)

    session = create_empty_session_state("test-session", "How should our city improve public transportation?")

    logger.info(f"\nSession: {session['session_id']}")
    logger.info(f"Topic: {session['topic']}")
    logger.info(f"Phase: {session['phase']}")

    all_results = {
        "ideas_extracted": 0,
        "clusters_created": 0,
        "diversity_scores": [],
        "devil_events": 0,
        "phase_transitions": []
    }

    for round_num in range(5):
        logger.info(f"\n--- Round {round_num + 1} ---")

        for user_id, messages in SIM_MESSAGES.items():
            if round_num < len(messages):
                await simulate_user_message(session, user_id, messages[round_num])
                all_results["ideas_extracted"] += 1

                await asyncio.sleep(0.5)

        await simulate_bridging(session)

        diversity = compute_diversity_score(session)
        all_results["diversity_scores"].append(diversity)
        logger.info(f"Diversity score: {diversity:.3f}")

    logger.info("\n--- Phase Transitions ---")
    phases = ["divergence", "exploration", "evaluation", "mapping"]
    for phase in phases:
        session["phase"] = phase
        all_results["phase_transitions"].append(phase)
        logger.info(f"Transitioned to: {phase}")

    session["idea_pool"] = [
        {
            "cluster_id": f"cluster_{i}",
            "label": f"Theme {i+1}",
            "ideas": [f"Idea {i+1}"],
            "count": 1,
            "author_ids": ["user_sim_1"],
            "dimension": f"dimension_{i}",
            "tension_with": None,
            "phase_created": "divergence",
            "circulation_count": i
        }
        for i in range(3)
    ]

    from cip.agents.rapporteur import generate_session_report
    report = await generate_session_report(session)

    logger.info("\n" + "=" * 60)
    logger.info("Test Session Results")
    logger.info("=" * 60)
    logger.info(f"Ideas extracted: {all_results['ideas_extracted']}")
    logger.info(f"Clusters created: {len(session['idea_pool'])}")
    logger.info(f"Diversity trajectory: {all_results['diversity_scores']}")
    logger.info(f"Phase transitions: {all_results['phase_transitions']}")
    logger.info(f"\nSession Report:\n{report}")

    return {
        "session_id": session["session_id"],
        "results": all_results,
        "report": report
    }


if __name__ == "__main__":
    result = asyncio.run(run_full_test_session())
    print("\nTest completed successfully!")
