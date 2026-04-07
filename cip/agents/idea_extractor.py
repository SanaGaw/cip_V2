import logging
import re
from datetime import datetime
from typing import Dict, Any, List, Optional
from cip.config import settings

logger = logging.getLogger(__name__)

OPINION_MARKERS = [
    "i think", "we should", "the problem is", "what if",
    "maybe we", "i believe", "the issue is", "we need to"
]

CAUSAL_MARKERS = [
    "because", "therefore", "instead of", "rather than",
    "which means", "so that"
]

REACTION_MARKERS = [
    "i wish", "too hard", "that's surprising", "never thought",
    "that worries me", "that's interesting", "i hadn't considered",
    "that changes", "game changer"
]

HEDGE_PHRASES = [
    "i don't know if this makes sense but",
    "this might be silly but",
    "just a thought,",
]

_nlp = None


def _get_nlp():
    global _nlp
    if _nlp is None:
        try:
            import spacy
            _nlp = spacy.load("en_core_web_sm")
        except Exception as e:
            logger.warning(f"spaCy model not available: {e}")
            _nlp = None
    return _nlp


def clean(text: str) -> str:
    t = text.lower()
    for h in HEDGE_PHRASES:
        t = t.replace(h, "")
    t = re.sub(r'\s+', ' ', t).strip()
    return t.capitalize()


def extract(message: str, profile_flags: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    msg_l = message.lower().strip()
    wc = len(message.split())

    reactions = [m for m in REACTION_MARKERS if m in msg_l]

    if profile_flags.get("buried_idea"):
        return {"idea": clean(message), "source": "buried", "reactions": reactions}

    if any(m in msg_l for m in CAUSAL_MARKERS):
        return {"idea": clean(message), "source": "causal", "reactions": reactions}

    if wc >= 15 and any(m in msg_l for m in OPINION_MARKERS):
        return {"idea": clean(message), "source": "opinion", "reactions": reactions}

    nlp = _get_nlp()
    if nlp is not None:
        doc = nlp(message)
        has_subj = any(t.dep_ in ("nsubj", "nsubjpass") for t in doc)
        has_verb = any(t.pos_ == "VERB" and t.dep_ != "aux" for t in doc)
        if has_subj and has_verb and wc >= 10:
            return {"idea": clean(message), "source": "syntactic", "reactions": reactions}

    if reactions:
        return {"idea": None, "source": "reaction_only", "reactions": reactions}

    return None


async def extract_from_message(
    user_id: str,
    message: str,
    session_state: Dict[str, Any],
    profile_flags: Optional[Dict[str, Any]] = None
) -> Optional[Dict[str, Any]]:
    if not settings.toggle_idea_extraction:
        return None

    flags = profile_flags or {}
    result = extract(message, flags)

    if result:
        result["author_id"] = user_id
        result["extracted_at"] = datetime.utcnow().isoformat()
        logger.info(f"Extracted idea from {user_id}: source={result['source']}, reactions={result['reactions']}")

    return result
