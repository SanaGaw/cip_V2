from typing import Optional, Dict
from cip.websocket.manager import ConnectionManager

connection_manager = ConnectionManager()
current_session: Optional[dict] = None
