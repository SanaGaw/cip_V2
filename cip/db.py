import json
import logging
from datetime import datetime, timezone
from typing import Optional

import aiosqlite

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
        await db.execute("""
            CREATE TABLE IF NOT EXISTS llm_cache (
                prompt_hash TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                response TEXT NOT NULL,
                created_at TEXT NOT NULL,
                hit_count INTEGER NOT NULL DEFAULT 0
            )
        """)
        await db.commit()
    logger.info(f"Database initialized: {DB_PATH}")


async def log_event(session_id: str, event_type: str, payload: dict):
    timestamp = datetime.now(timezone.utc).isoformat()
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


async def get_cached_llm_response(prompt_hash: str, ttl_seconds: int) -> Optional[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM llm_cache WHERE prompt_hash = ?",
            (prompt_hash,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return None
            record = dict(row)
            try:
                created_at = datetime.fromisoformat(record["created_at"])
            except ValueError:
                return None

            if (datetime.now(timezone.utc) - created_at).total_seconds() > ttl_seconds:
                return None
            return record


async def save_llm_cache(prompt_hash: str, provider: str, model: str, response: str):
    created_at = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT OR REPLACE INTO llm_cache
                (prompt_hash, provider, model, response, created_at, hit_count)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (prompt_hash, provider, model, response, created_at)
        )
        await db.commit()


async def increment_llm_cache_hit(prompt_hash: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE llm_cache SET hit_count = hit_count + 1 WHERE prompt_hash = ?",
            (prompt_hash,)
        )
        await db.commit()
