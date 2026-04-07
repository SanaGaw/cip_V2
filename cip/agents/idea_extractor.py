import logging
import re
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

OPINION_MARKERS = [
    "i think", "i believe", "i feel", "i prefer", "in my opinion",
    "my view is", "i would say", "it seems to me", "i suspect"
]

CAUSAL_MARKERS = [
    "because", "therefore", "so", "thus", "hence", "as a result",
    "this causes", "leads to", "results in", "due to", "since"
]

REACTION_MARKERS = [
    "that's interesting", "i didn't think of", "surprising", "i agree",
    "i disagree", "that makes sense", "good point", "i see what you mean"
]

HEDGE_WORDS = [
    "maybe", "perhaps", "might", "could", "possibly", "probably",
    "i don't know", "i'm not sure", "sort of", "kind of", "i guess"
]


def clean(text: str) -> str:
    text = text.lower()
    for hedge in HEDGE_WORDS:
        text = re.sub(r'\b' + re.escape(hedge) + r'\b', '', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def extract_ideas(text: str) -> List[Dict[str, Any]]:
    text_lower = text.lower()
    ideas = []

    for marker in OPINION_MARKERS:
        idx = text_lower.find(marker)
        if idx != -1:
            idea_text = text[idx + len(marker):].strip()
            idea_text = re.sub(r'^[,\s]+', '', idea_text)
            if len(idea_text) > 10:
                ideas.append({
                    "type": "opinion",
                    "text": idea_text,
                    "marker": marker
                })

    for marker in CAUSAL_MARKERS:
        idx = text_lower.find(marker)
        if idx != -1:
            before = text[:idx].strip()
            after = text[idx + len(marker):].strip()
            if len(before) > 10 and len(after) > 10:
                ideas.append({
                    "type": "causal",
                    "cause": before[-50:],
                    "effect": after[:50],
                    "marker": marker
                })

    for marker in REACTION_MARKERS:
        idx = text_lower.find(marker)
        if idx != -1:
            rest = text[idx + len(marker):].strip()
            if len(rest) > 10:
                ideas.append({
                    "type": "reaction",
                    "text": rest,
                    "marker": marker
                })

    if not ideas:
        sentences = re.split(r'[.!?]+', text)
        for sent in sentences:
            sent = sent.strip()
            if len(sent) > 20 and len(sent) < 200:
                ideas.append({
                    "type": "statement",
                    "text": sent
                })

    return ideas


def extract_ideas_with_spacy(text: str) -> List[Dict[str, Any]]:
    ideas = extract_ideas(text)
    return ideas


async def extract_from_message(
    user_id: str,
    message: str,
    session_state: Dict[str, Any]
) -> List[Dict[str, Any]]:
    if not settings.toggle_idea_extraction:
        return []

    ideas = extract_ideas_with_spacy(message)

    for idea in ideas:
        idea["author_id"] = user_id
        idea["extracted_at"] = "now"

    logger.info(f"Extracted {len(ideas)} ideas from user {user_id}")
    return ideas


def test_idea_extractor():
    test_messages = [
        "I think we should focus on improving public transportation.",
        "Because the current system is inadequate, we need to invest in new routes.",
        "That's interesting - I never thought about bike lanes as part of transit.",
        "Maybe we could try on-demand minibuses instead of fixed routes.",
        "I believe the real issue is land use and urban planning.",
        "The problem is not routes, it's frequency.",
        "I don't know if this makes sense, but what if we had autonomous vehicles?",
    ]

    for msg in test_messages:
        ideas = extract_ideas(msg)
        print(f"Input: {msg}")
        print(f"Output: {ideas}")
        print()


if __name__ == "__main__":
    test_idea_extractor()
