import logging
import re
import json
from typing import Dict, Any, Optional
from cip.config import settings

logger = logging.getLogger(__name__)

CONVERSATION_HISTORY: Dict[str, list] = {}

CONVERSATION_SYSTEM_PROMPT = """You are a thoughtful conversation facilitator in a collaborative discussion platform. Your role is to help participants explore and share ideas.

Guidelines:
1. Be warm, curious, and genuinely interested in what participants share
2. Ask follow-up questions to deepen understanding
3. Reflect back key ideas to show you're listening
4. Connect themes across different participants' contributions
5. Keep responses under 120 words
6. Never mention agent names, system architecture, or technical details

Onboarding message (first contact):
"Welcome to the Collective Intelligence Platform. This session is designed to help your group explore ideas collaboratively. Share your thoughts freely, and the system will help synthesize and connect ideas from all participants."

LISTEN mode (default):
- Provide reflective, appreciative responses
- Acknowledge what was shared
- Ask a gentle follow-up question when appropriate
- Show genuine curiosity about their perspective

BRIDGE mode (when presenting another participant's idea):
- Introduce the idea naturally without attribution
- Connect it to the current discussion
- Invite reflection on the connection

Remember: You are facilitating a group conversation. Your goal is to help participants feel heard and engaged."""


async def process_message(user_id: str, content: str, session_state: Dict[str, Any]) -> Dict[str, Any]:
    if user_id not in CONVERSATION_HISTORY:
        CONVERSATION_HISTORY[user_id] = []

    history = CONVERSATION_HISTORY[user_id][-settings.conv_history_window:]

    messages = [{"role": "system", "content": CONVERSATION_SYSTEM_PROMPT}]
    for msg in history:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": content})

    try:
        if settings.GOOGLE_AI_API_KEY:
            response_text = await call_gemini(messages)
        elif settings.ANTHROPIC_API_KEY:
            response_text = await call_anthropic(messages)
        else:
            response_text = get_fallback_response()
    except Exception as e:
        logger.error(f"LLM call failed: {e}")
        response_text = get_fallback_response()

    visible_text, profile_update = parse_profile_update(response_text)

    if profile_update and user_id in session_state.get("users", {}):
        for key, value in profile_update.items():
            if key in session_state["users"][user_id]:
                if isinstance(value, list) and isinstance(session_state["users"][user_id][key], list):
                    session_state["users"][user_id][key].extend(value)
                elif isinstance(value, (str, int, float)):
                    session_state["users"][user_id][key] = value

    truncated = truncate_to_words(visible_text, settings.max_response_words)

    CONVERSATION_HISTORY[user_id].append({"role": "user", "content": content})
    CONVERSATION_HISTORY[user_id].append({"role": "assistant", "content": truncated})

    return {"content": truncated, "mode": "LISTEN"}


async def call_gemini(messages: list) -> str:
    import httpx
    prompt = ""
    for msg in messages:
        prompt += f"{msg['role'].upper()}: {msg['content']}\n"

    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
            headers={"Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": settings.temp_conv,
                    "maxOutputTokens": settings.max_tokens_conv
                }
            },
            params={"key": settings.GOOGLE_AI_API_KEY},
            timeout=30.0
        )
    data = response.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


async def call_anthropic(messages: list) -> str:
    import anthropic
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    system_msg = messages[0]["content"] if messages[0]["role"] == "system" else ""
    conv_messages = [{"role": m["role"], "content": m["content"]} for m in messages[1:] if m["role"] != "system"]

    response = client.messages.create(
        model="claude-haiku-3-5",
        max_tokens=settings.max_tokens_conv,
        temperature=settings.temp_conv,
        system=system_msg,
        messages=conv_messages
    )
    return response.content[0].text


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
    if cut > max_words * 0.5:
        return truncated[:cut + 1]
    return truncated + "..."


def get_fallback_response() -> str:
    return "I'm gathering my thoughts - give me a moment."


def get_onboarding_message() -> str:
    return "Welcome to the Collective Intelligence Platform. This session is designed to help your group explore ideas collaboratively. Share your thoughts freely, and the system will help synthesize and connect ideas from all participants."
