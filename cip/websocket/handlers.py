import logging
from typing import Dict, Any
from fastapi import WebSocket

from cip.websocket.protocol import (
    is_valid_participant_message,
    create_chat_message,
    create_system_message,
    create_pong
)
from cip.agents.conversation import process_message

logger = logging.getLogger(__name__)


async def handle_incoming_message(
    user_id: str,
    data: dict,
    websocket: WebSocket,
    session_state: Dict[str, Any]
) -> bool:
    if not is_valid_participant_message(data):
        logger.warning(f"Invalid message from {user_id}: {data}")
        return False

    msg_type = data.get("type")

    if msg_type == "ping":
        await websocket.send_json(create_pong())
        return True

    if msg_type == "chat":
        content = data.get("content", "")
        if not content:
            return True

        logger.info(f"Chat message from {user_id}: {content[:50]}...")

        response = await process_message(user_id, content, session_state)

        await websocket.send_json(
            create_chat_message(
                content=response.get("content", ""),
                agent_mode=response.get("mode", "LISTEN")
            )
        )
        return True

    return False


async def handle_connection(
    user_id: str,
    websocket: WebSocket,
    session_state: Dict[str, Any]
):
    await websocket.send_json(
        create_system_message(
            "Welcome to the Collective Intelligence Platform. "
            "This session is designed to help your group explore ideas collaboratively. "
            "Share your thoughts freely, and the system will help synthesize and connect "
            "ideas from all participants."
        )
    )
    logger.info(f"Sent onboarding to {user_id}")


async def handle_disconnection(user_id: str):
    logger.info(f"User {user_id} disconnected")
