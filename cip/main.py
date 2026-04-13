import asyncio
import importlib.metadata as importlib_metadata
import logging
import platform
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Dict, Optional

import jinja2
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from cip.admin.routes import router as admin_router
from cip.agents.conversation import process_message, get_onboarding_message
from cip.agents.idea_extractor import extract_from_message
from cip.agents.orchestrator import classify_idea, check_stagnation
from cip.agents.bridging import bridge_idea
from cip.agents.devil import inject_devil_idea
from cip.agents.rapporteur import generate_live_status
from cip.config import settings
from cip.db import init_db
from cip.llm_clients import reset_tier_session_usage
from cip.session_state import create_empty_session_state, create_empty_user_profile
import cip.state as app_state

def _setup_logging() -> None:
    log_dir = Path(settings.LOG_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / settings.LOG_FILE

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, settings.LOG_LEVEL, logging.INFO))
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        filename=str(log_file),
        maxBytes=settings.LOG_MAX_BYTES,
        backupCount=settings.LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.handlers.clear()
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)


def _log_environment_details() -> None:
    packages = [
        "fastapi",
        "starlette",
        "uvicorn",
        "jinja2",
        "pydantic",
        "pydantic-settings",
        "python-dotenv",
        "spacy",
        "sentence-transformers",
        "scikit-learn",
        "numpy",
        "torch",
        "httpx",
        "websockets",
        "aiosqlite",
        "anthropic",
    ]

    versions = {}
    for pkg in packages:
        try:
            versions[pkg] = importlib_metadata.version(pkg)
        except importlib_metadata.PackageNotFoundError:
            versions[pkg] = "not installed"

    log_dir = Path(settings.LOG_DIR)
    log_file = log_dir / settings.LOG_FILE
    logger = logging.getLogger(__name__)
    logger.info("Environment: Python %s on %s", platform.python_version(), platform.platform())
    logger.info("Log file: %s", str(log_file))
    logger.info(
        "API key availability: ANTHROPIC=%s, GOOGLE=%s, GROQ=%s, OPENROUTER=%s",
        bool(settings.ANTHROPIC_API_KEY),
        bool(settings.GOOGLE_AI_API_KEY),
        bool(settings.GROQ_API_KEY),
        bool(settings.OPENROUTER_API_KEY),
    )
    logger.info("Configured settings: MAX_USERS=%s, DEV_MODE=%s, LOG_LEVEL=%s", settings.MAX_USERS, settings.DEV_MODE, settings.LOG_LEVEL)
    for pkg, version in versions.items():
        logger.info("%s version: %s", pkg, version)


_setup_logging()
logger = logging.getLogger(__name__)

RECONNECT_SLOTS: Dict[str, datetime] = {}
RECONNECT_REPLAY: Dict[str, list] = {}
RECONNECT_TIMEOUT_SECONDS = 120
RAPPORTEUR_INTERVAL_SECONDS = 30


@asynccontextmanager
async def lifespan(app: FastAPI):
    missing_conv = not settings.ANTHROPIC_API_KEY and not settings.GOOGLE_AI_API_KEY
    missing_orch = not settings.OPENROUTER_API_KEY and not settings.GROQ_API_KEY

    if missing_conv and not settings.DEV_MODE:
        logger.critical("FATAL: No Conversation Agent LLM key (ANTHROPIC_API_KEY or GOOGLE_AI_API_KEY). Exiting.")
        sys.exit(1)
    if missing_conv:
        logger.warning("No Conversation Agent LLM key configured — running in DEV_MODE without LLM calls")
    if missing_orch:
        logger.warning("No Orchestrator LLM key configured — Orchestrator will use embedding-only fallback")

    _log_environment_details()
    await init_db()
    reset_tier_session_usage()

    app_state.current_session = create_empty_session_state(str(uuid.uuid4()), "General Discussion")
    app_state.current_session["started_at"] = datetime.now(timezone.utc).isoformat()
    logger.info(f"CIP v1.4 started. Session: {app_state.current_session['session_id']}")

    rapporteur_task = asyncio.create_task(_rapporteur_background_loop())

    yield

    rapporteur_task.cancel()
    logger.info("CIP v1.4 shutting down.")


async def _rapporteur_background_loop():
    while True:
        try:
            await asyncio.sleep(RAPPORTEUR_INTERVAL_SECONDS)
            if app_state.current_session and app_state.current_session.get("users"):
                status = await generate_live_status(app_state.current_session)
                if status:
                    await app_state.connection_manager.broadcast_admin({
                        "type": "rapporteur_status",
                        "payload": status
                    })
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Rapporteur background loop error: {e}")


app = FastAPI(title="CIP v1.4", lifespan=lifespan)
app.include_router(admin_router)

template_env = jinja2.Environment(
    loader=jinja2.FileSystemLoader("cip/templates"),
    autoescape=jinja2.select_autoescape(),
    cache_size=0,
)
templates = Jinja2Templates(env=template_env)


@app.get("/health")
async def health_check():
    s = app_state.current_session
    return {
        "status": "healthy",
        "session_id": s["session_id"] if s else None,
        "active_users": len(s.get("users", {})) if s else 0,
        "diversity_score": s.get("diversity_score", 0.0) if s else 0.0
    }


@app.get("/")
async def root():
    return {"message": "CIP v1.4 — Collective Intelligence Platform", "version": "1.4"}


@app.get("/chat/{user_id}")
async def chat_page(user_id: str, request: Request):
    if user_id not in app_state.current_session["users"]:
        app_state.current_session["users"][user_id] = create_empty_user_profile()
        logger.info(f"User {user_id} joined session")
    return templates.TemplateResponse(request, "participant/chat.html", {"user_id": user_id})


@app.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    await websocket.accept()

    is_reconnect = (
        user_id in RECONNECT_SLOTS and
        (datetime.now(timezone.utc) - RECONNECT_SLOTS[user_id]).total_seconds() < RECONNECT_TIMEOUT_SECONDS
    )

    if user_id not in app_state.current_session["users"]:
        app_state.current_session["users"][user_id] = create_empty_user_profile()

    app_state.connection_manager.connect(user_id, websocket)
    logger.info(f"WebSocket {'reconnected' if is_reconnect else 'connected'}: {user_id}")

    try:
        if is_reconnect:
            await websocket.send_json({"type": "system", "content": "Reconnected to session."})
            replay_msgs = RECONNECT_REPLAY.get(user_id, [])
            for msg in replay_msgs[-5:]:
                await websocket.send_json({"type": "replay", **msg})
            RECONNECT_SLOTS.pop(user_id, None)
            RECONNECT_REPLAY.pop(user_id, None)
        else:
            await websocket.send_json({"type": "system", "content": get_onboarding_message()})

        while True:
            data = await websocket.receive_json()
            await _handle_message(user_id, data, websocket)

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {user_id} — slot reserved for {RECONNECT_TIMEOUT_SECONDS}s")
        app_state.connection_manager.disconnect(user_id)
        RECONNECT_SLOTS[user_id] = datetime.now(timezone.utc)
    except Exception as e:
        logger.error(f"WebSocket error for {user_id}: {e}")
        app_state.connection_manager.disconnect(user_id)
        RECONNECT_SLOTS[user_id] = datetime.now(timezone.utc)


async def _handle_message(user_id: str, data: dict, websocket: WebSocket):
    msg_type = data.get("type")

    if msg_type == "ping":
        await websocket.send_json({"type": "pong"})
        return

    if msg_type != "chat":
        return

    content = data.get("content", "").strip()
    if not content:
        return

    logger.info(f"Message from {user_id}: {content[:60]}")

    profile_flags = app_state.current_session.get("users", {}).get(user_id, {})

    extracted = await extract_from_message(user_id, content, app_state.current_session, profile_flags)

    orch_result = None
    bridge_payload = None
    agent_mode = "LISTEN"

    cs = app_state.current_session
    cm = app_state.connection_manager

    if extracted and extracted.get("idea"):
        idea_text = extracted["idea"]
        try:
            orch_result = await classify_idea(idea_text, user_id, cs)
        except Exception as e:
            logger.error(f"Classify idea failed: {e}")

        if orch_result:
            circulate_to = orch_result.get("circulate_to", [])
            for target in circulate_to:
                target_id = target.get("user_id")
                framing_mode = target.get("framing_mode", "PROBE")
                if target_id and target_id != user_id and target_id in cm.active_connections:
                    try:
                        bridge = await bridge_idea(
                            idea=idea_text,
                            source_user=user_id,
                            target_user=target_id,
                            session_state=cs,
                            orchestrator_hint=framing_mode,
                            current_turn=len(cs.get("event_log", []))
                        )
                        bridge_response = await process_message(
                            user_id=target_id,
                            content=f"[BRIDGE_DELIVERY] {idea_text}",
                            session_state=cs,
                            agent_mode="BRIDGE",
                            bridge_payload={
                                "mode": bridge["mode"],
                                "idea": bridge["idea"],
                                "connection": bridge["connection"],
                                "pulse": ""
                            }
                        )
                        target_ws = cm.active_connections.get(target_id)
                        if target_ws:
                            await target_ws.send_json({
                                "type": "chat",
                                "content": bridge_response["content"],
                                "agent_mode": "BRIDGE"
                            })
                    except Exception as e:
                        logger.error(f"Bridge delivery to {target_id} failed: {e}")

            if await check_stagnation(cs):
                logger.info("Stagnation detected — triggering Devil's Advocate")
                try:
                    devil_result = await inject_devil_idea(cs)
                    if devil_result:
                        cs.setdefault("event_log", []).append({
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "event_type": "devil_injection",
                            "payload": {"idea": devil_result["idea"][:100], "framework": devil_result.get("framework")}
                        })
                        devil_orch = await classify_idea(devil_result["idea"], "SYSTEM", cs)
                        devil_circulate = devil_orch.get("circulate_to", [])
                        for target in devil_circulate[:2]:
                            target_id = target.get("user_id")
                            if target_id and target_id in cm.active_connections:
                                try:
                                    devil_bridge = await bridge_idea(
                                        idea=devil_result["idea"],
                                        source_user="SYSTEM",
                                        target_user=target_id,
                                        session_state=cs,
                                        orchestrator_hint=target.get("framing_mode", "PROBE"),
                                        current_turn=len(cs.get("event_log", []))
                                    )
                                    devil_response = await process_message(
                                        user_id=target_id,
                                        content=f"[BRIDGE_DELIVERY] {devil_result['idea']}",
                                        session_state=cs,
                                        agent_mode="BRIDGE",
                                        bridge_payload={
                                            "mode": devil_bridge["mode"],
                                            "idea": devil_result["idea"],
                                            "connection": devil_bridge["connection"],
                                            "pulse": ""
                                        }
                                    )
                                    target_ws = cm.active_connections.get(target_id)
                                    if target_ws:
                                        await target_ws.send_json({
                                            "type": "chat",
                                            "content": devil_response["content"],
                                            "agent_mode": "BRIDGE"
                                        })
                                except Exception as e:
                                    logger.error(f"Devil bridge delivery to {target_id} failed: {e}")
                except Exception as e:
                    logger.error(f"Devil injection failed: {e}")

    response = await process_message(
        user_id=user_id,
        content=content,
        session_state=cs,
        agent_mode=agent_mode,
        bridge_payload=bridge_payload
    )

    out_msg = {
        "type": "chat",
        "content": response["content"],
        "agent_mode": response.get("mode", "LISTEN")
    }
    await websocket.send_json(out_msg)

    RECONNECT_REPLAY.setdefault(user_id, []).append(out_msg)
    if len(RECONNECT_REPLAY[user_id]) > 10:
        RECONNECT_REPLAY[user_id] = RECONNECT_REPLAY[user_id][-10:]

    cs.setdefault("event_log", []).append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": "message",
        "user_id": user_id,
        "payload": {"content": content[:100], "mode": response.get("mode")}
    })


app.mount("/static", StaticFiles(directory="cip/static"), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=settings.PORT)
