import aiosqlite
import logging
from typing import Optional

logger = logging.getLogger(__name__)

DB_PATH = "cip_session.db"


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                payload TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_session ON events(session_id)
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_timestamp ON events(timestamp)
        """)
        await db.commit()
    logger.info(f"Database initialized: {DB_PATH}")


async def log_event(session_id: str, event_type: str, payload: dict):
    from datetime import datetime
    timestamp = datetime.utcnow().isoformat()
    import json
    payload_json = json.dumps(payload)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO events (session_id, timestamp, event_type, payload) VALUES (?, ?, ?, ?)",
            (session_id, timestamp, event_type, payload_json)
        )
        await db.commit()


async def get_events(session_id: str, limit: int = 100) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM events WHERE session_id = ? ORDER BY timestamp DESC LIMIT ?",
            (session_id, limit)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
