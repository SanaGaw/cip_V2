from typing import TypedDict, Optional, Any
from enum import Enum


class MessageType(str, Enum):
    CHAT = "chat"
    SYSTEM = "system"
    PING = "ping"
    PONG = "pong"


class ParticipantMessage(TypedDict, total=False):
    type: str
    content: Optional[str]


class ServerMessage(TypedDict, total=False):
    type: str
    content: str
    agent_mode: Optional[str]


class ChatParticipantMessage(TypedDict):
    type: str
    content: str


class PingMessage(TypedDict):
    type: str


class ChatServerMessage(TypedDict):
    type: str
    content: str
    agent_mode: Optional[str]


class SystemServerMessage(TypedDict):
    type: str
    content: str


class PongMessage(TypedDict):
    type: str


def is_valid_participant_message(data: dict) -> bool:
    if not isinstance(data, dict):
        return False
    msg_type = data.get("type")
    if msg_type == "ping":
        return True
    if msg_type == "chat":
        return "content" in data and isinstance(data["content"], str)
    return False


def create_chat_message(content: str, agent_mode: str = "LISTEN") -> ChatServerMessage:
    return {
        "type": "chat",
        "content": content,
        "agent_mode": agent_mode
    }


def create_system_message(content: str) -> SystemServerMessage:
    return {
        "type": "system",
        "content": content
    }


def create_pong() -> PongMessage:
    return {"type": "pong"}
