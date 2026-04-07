from typing import Dict, Optional
from fastapi import WebSocket
import logging

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.admin_connections: list = []
        self.disconnected_timestamps: Dict[str, float] = {}

    def connect(self, user_id: str, websocket: WebSocket):
        self.active_connections[user_id] = websocket
        if user_id in self.disconnected_timestamps:
            del self.disconnected_timestamps[user_id]
        logger.info(f"User {user_id} connected. Active: {len(self.active_connections)}")

    def disconnect(self, user_id: str):
        if user_id in self.active_connections:
            del self.active_connections[user_id]
        logger.info(f"User {user_id} disconnected. Active: {len(self.active_connections)}")

    def add_user(self, user_id: str):
        if user_id not in self.active_connections:
            logger.info(f"User slot added: {user_id}")

    def remove_user(self, user_id: str):
        self.disconnect(user_id)
        logger.info(f"User slot removed: {user_id}")

    def get_connection(self, user_id: str) -> Optional[WebSocket]:
        return self.active_connections.get(user_id)

    def get_active_users(self) -> list[str]:
        return list(self.active_connections.keys())

    async def send_personal_message(self, message: dict, user_id: str):
        websocket = self.get_connection(user_id)
        if websocket:
            await websocket.send_json(message)

    async def broadcast(self, message: dict, exclude: list[str] = None):
        exclude = exclude or []
        for user_id, websocket in self.active_connections.items():
            if user_id not in exclude:
                await websocket.send_json(message)

    def connect_admin(self, websocket: WebSocket):
        self.admin_connections.append(websocket)

    def disconnect_admin(self, websocket: WebSocket):
        if websocket in self.admin_connections:
            self.admin_connections.remove(websocket)

    async def broadcast_admin(self, message: dict):
        dead = []
        for ws in self.admin_connections:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_admin(ws)


connection_manager = ConnectionManager()
