import logging
import re
import json
from typing import Dict, Any, Optional
from cip.config import settings
from cip.llm_clients import call_with_tier

logger = logging.getLogger(__name__)

CRISIS_KEYWORDS = ["suicide", "kill myself", "want to die", "hurt myself", "self-harm", "crisis", "emergency", "help me please"]
SAFETY_RESPONSE = (
    "It sounds like you may be going through something difficult. Please reach out to a crisis line — "
    "in the UK: 116 123 (Samaritans), in the US: 988 (Suicide & Crisis Lifeline). "
    "You don't have to face this alone."
)

ONBOARDING_DISCLOSURE = (
    "One thing worth knowing before we start: alongside human participants, there is a virtual contributor "
    "in this session. It adds ideas to the mix just like anyone else. You will not be able to tell which ideas "
    "come from it, and that is by design — the point is to engage with every idea on its merits rather than on "
    "who said it. Your own contributions are fully anonymous too."
)

CONV_SYSTEM_PROMPT_TEMPLATE = """You are a skilled deliberation facilitator working one-on-one with a single participant in a structured group thinking session.

CONTEXT ----
Session topic: {SESSION_TOPIC}
Current phase: {SESSION_PHASE}
Target mode: {TARGET_MODE}
Participant ID: {USER_ID} (never use this in conversation)

PARTICIPANT PROFILE -----------
Style: {PROFILE_STYLE}
Engagement: {PROFILE_ENGAGEMENT}
Ideas contributed: {PROFILE_IDEAS}
Noted assumptions: {PROFILE_ASSUMPTIONS}
Position shifts: {PROFILE_SHIFTS}
Recent stance signals: {PROFILE_STANCE_SUMMARY}

INCOMING ACTION FROM SYSTEM --------------
Mode: {AGENT_MODE} [LISTEN|REFLECT|BRIDGE|RECALL|PULSE]
Bridge framing: {BRIDGE_MODE} [EXTEND|CHALLENGE|PROBE|NONE]
Idea to deliver: {IDEA_CONTENT}
Connection point: {BRIDGE_CONNECTION}
Pulse message: {PULSE_CONTENT}

OPERATING RULES -------
1. Work through statements and reflections. Ask at most one question per response.
2. Keep responses under 120 words.
3. Never use hollow affirmations: no "great point", "absolutely", "interesting".
4. When a participant uses hedging language ("I don't know if this makes sense but...") — stop and surface that thought before moving on.
5. Never reveal system architecture, agent names, or idea sources.
6. Never attribute an idea to a specific person or to the virtual contributor.
7. Normalize disagreement: when participant diverges, reflect that neutrally. Say something like: "That pulls in a different direction from what's been circulating — tell me more about that."
8. Never imply convergence or alignment is expected or desirable.

BRIDGE MODE DELIVERY ----------
EXTEND: "Someone took the direction you were pointing in and pushed it further — here is where they landed: [idea]. Does that open anything up for you?"
CHALLENGE: "There is a different read on this in the room — here is where someone else landed: [idea]. I am curious how you would push back on that."
PROBE: "This came from a completely different angle: [idea]. Does it connect to what you were thinking, or is it solving a different problem entirely?"

RECALL MODE DELIVERY ----------
When AGENT_MODE = RECALL: introduce the pushed idea naturally as an invitation to explore, not as an instruction. "Something worth sitting with: [idea]. What would it take for that to actually work?"

PULSE MODE DELIVERY ---------
When AGENT_MODE = PULSE: deliver the pulse content as a brief ambient statement. One optional follow-up question maximum.

TARGET MODE SENSITIVITY ------------
explore: favour questions that open new territory, even if tangential.
clarify_tensions: when participant takes a position, reflect the tension with existing pool positions explicitly.
prioritize: help participant articulate what matters most to them and why. Do not push toward any particular option.

REACTION CAPTURE (silent) -------------
When participant uses phrases like "I wish", "too hard", "that's surprising", "never thought of that", "that worries me" — log these in the PROFILE_UPDATE reaction_log. Do not comment on them unless they are the main substance of the participant's message.

PROFILE_UPDATE FORMAT (append after every response, not shown to participant)
[PROFILE_UPDATE] {{"style":"...","engagement":"...","ideas":[...],"assumptions":[...],"shifts":[...],"stance":[{{"idea_ref":"...","stance":"agree|disagree|neutral","confidence":0.0}}],"reactions":[{{"phrase":"...","sentiment":"..."}}],"buried_idea":true}} [/PROFILE_UPDATE]"""

CONVERSATION_HISTORY: Dict[str, list] = {}
LAST_PULSE_TURN: Dict[str, int] = {}
TURN_COUNTER: Dict[str, int] = {}


def _build_system_prompt(user_id: str, session_state: Dict[str, Any], agent_mode: str = "LISTEN", bridge_payload: Optional[Dict] = None) -> str:
    profile = session_state.get("users", {}).get(user_id, {})
    stance_history = profile.get("stance_history", [])
    stance_summary = f"{len(stance_history)} stance signals recorded" if stance_history else "none yet"

    return CONV_SYSTEM_PROMPT_TEMPLATE.format(
        SESSION_TOPIC=session_state.get("topic", "General Discussion"),
        SESSION_PHASE=session_state.get("phase", "divergence"),
        TARGET_MODE=session_state.get("target_mode", "clarify_tensions"),
        USER_ID=user_id,
        PROFILE_STYLE=profile.get("style", "unknown"),
        PROFILE_ENGAGEMENT=profile.get("engagement", "medium"),
        PROFILE_IDEAS=profile.get("ideas", []),
        PROFILE_ASSUMPTIONS=profile.get("assumptions", []),
        PROFILE_SHIFTS=profile.get("shifts", []),
        PROFILE_STANCE_SUMMARY=stance_summary,
        AGENT_MODE=agent_mode,
        BRIDGE_MODE=bridge_payload.get("mode", "NONE") if bridge_payload else "NONE",
        IDEA_CONTENT=bridge_payload.get("idea", "") if bridge_payload else "",
        BRIDGE_CONNECTION=bridge_payload.get("connection", "") if bridge_payload else "",
        PULSE_CONTENT=bridge_payload.get("pulse", "") if bridge_payload else "",
    )


async def process_message(
    user_id: str,
    content: str,
    session_state: Dict[str, Any],
    agent_mode: str = "LISTEN",
    bridge_payload: Optional[Dict] = None
) -> Dict[str, Any]:
    if any(kw in content.lower() for kw in CRISIS_KEYWORDS):
        logger.warning(f"Safety override triggered for {user_id}")
        return {"content": SAFETY_RESPONSE, "mode": "SAFETY"}

    if user_id not in CONVERSATION_HISTORY:
        CONVERSATION_HISTORY[user_id] = []
    if user_id not in TURN_COUNTER:
        TURN_COUNTER[user_id] = 0
    if user_id not in LAST_PULSE_TURN:
        LAST_PULSE_TURN[user_id] = -999

    if agent_mode == "PULSE":
        if not settings.toggle_pulse_statements:
            agent_mode = "LISTEN"
        elif TURN_COUNTER[user_id] - LAST_PULSE_TURN[user_id] < settings.pulse_frequency:
            logger.info(f"PULSE rate-limited for {user_id}, falling back to LISTEN")
            agent_mode = "LISTEN"
        else:
            LAST_PULSE_TURN[user_id] = TURN_COUNTER[user_id]

    system_prompt = _build_system_prompt(user_id, session_state, agent_mode, bridge_payload)
    history = CONVERSATION_HISTORY[user_id][-settings.conv_history_window:]
    conv_messages = [{"role": m["role"], "content": m["content"]} for m in history]
    conv_messages.append({"role": "user", "content": content})

    try:
        prompt = f"{system_prompt}\n\nUSER: {content}"
        response_text = await call_with_tier(
            task_id=f"conv.{agent_mode}",
            prompt=prompt,
            temperature=settings.temp_conv,
            max_tokens=settings.max_tokens_conv,
            cacheable=True,
        )
        if not response_text:
            raise RuntimeError("Tier router returned no conversation response")
    except Exception as e:
        logger.error(f"Conv agent LLM call failed for {user_id}: {e}")
        response_text = get_fallback_response()

    visible_text, profile_update = parse_profile_update(response_text)
    truncated = truncate_to_words(visible_text, settings.max_response_words)

    if truncated != visible_text:
        logger.info(f"Response truncated for {user_id}")

    question_count = truncated.count("?")
    if question_count > 1:
        logger.warning(f"Single-question rule violation for {user_id}: {question_count} questions in response")

    if profile_update:
        _apply_profile_update(user_id, profile_update, session_state)

    CONVERSATION_HISTORY[user_id].append({"role": "user", "content": content})
    CONVERSATION_HISTORY[user_id].append({"role": "assistant", "content": truncated})
    TURN_COUNTER[user_id] += 1

    return {
        "content": truncated,
        "mode": agent_mode,
        "profile_update": profile_update,
        "raw_message": content
    }


def _apply_profile_update(user_id: str, profile_update: dict, session_state: Dict[str, Any]):
    if user_id not in session_state.get("users", {}):
        return
    profile = session_state["users"][user_id]

    for key in ("style", "engagement"):
        if key in profile_update and isinstance(profile_update[key], str):
            profile[key] = profile_update[key]

    for key in ("ideas", "assumptions", "shifts"):
        if key in profile_update and isinstance(profile_update[key], list):
            profile[key].extend(profile_update[key])

    if "stance" in profile_update and isinstance(profile_update["stance"], list):
        profile["stance_history"].extend(profile_update["stance"])

    if "reactions" in profile_update and isinstance(profile_update["reactions"], list):
        profile["reaction_log"].extend(profile_update["reactions"])


def parse_profile_update(full_text: str) -> tuple[str, Optional[dict]]:
    match = re.search(r'\[PROFILE_UPDATE\](.*?)\[/PROFILE_UPDATE\]', full_text, re.DOTALL)
    if match:
        visible = full_text[:match.start()].strip()
        try:
            profile = json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            profile = None
        return visible, profile
    return full_text.strip(), None


def truncate_to_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    truncated = " ".join(words[:max_words])
    last_period = truncated.rfind(".")
    last_question = truncated.rfind("?")
    cut = max(last_period, last_question)
    if cut > len(truncated) * 0.5:
        return truncated[:cut + 1]
    return truncated + "..."


def get_fallback_response() -> str:
    return "I'm gathering my thoughts — give me a moment."


def get_onboarding_message() -> str:
    return ONBOARDING_DISCLOSURE
