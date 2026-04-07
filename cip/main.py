import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from cip.config import settings
from cip.session_state import SessionState, create_empty_session_state, create_empty_user_profile
from cip.websocket.manager import ConnectionManager

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

connection_manager = ConnectionManager()
current_session: Optional[SessionState] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global current_session
    logger.info("Starting CIP v1.4...")
    logger.info(f"Max users: {settings.MAX_USERS}, Dev mode: {settings.DEV_MODE}")

    if not settings.ANTHROPIC_API_KEY and not settings.GOOGLE_AI_API_KEY:
        logger.error("No LLM API key configured. Set ANTHROPIC_API_KEY or GOOGLE_AI_API_KEY")
    if not settings.OPENROUTER_API_KEY and not settings.GROQ_API_KEY:
        logger.error("No Orchestrator API key configured. Set OPENROUTER_API_KEY or GROQ_API_KEY")

    current_session = create_empty_session_state(str(uuid.uuid4()), "General Discussion")
    logger.info(f"Session initialized: {current_session['session_id']}")

    yield

    logger.info("Shutting down CIP v1.4...")


app = FastAPI(title="CIP v1.4", lifespan=lifespan)

templates = Jinja2Templates(directory="cip/templates")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "session_id": current_session["session_id"] if current_session else None}


@app.get("/")
async def root():
    return {"message": "CIP v1.4 - Collective Intelligence Platform", "version": "1.4"}


@app.get("/chat/{user_id}")
async def chat_page(user_id: str, request: Request):
    if user_id not in current_session["users"]:
        current_session["users"][user_id] = create_empty_user_profile()
        connection_manager.add_user(user_id)
        logger.info(f"User {user_id} joined session")

    return templates.TemplateResponse("participant/chat.html", {
        "request": request,
        "user_id": user_id
    })


@app.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    await websocket.accept()
    connection_manager.connect(user_id, websocket)
    logger.info(f"WebSocket connected: {user_id}")

    try:
        if user_id not in current_session["users"]:
            current_session["users"][user_id] = create_empty_user_profile()

        onboarding_msg = {
            "type": "system",
            "content": "Welcome to the Collective Intelligence Platform. This session is designed to help your group explore ideas collaboratively. Share your thoughts freely, and the system will help synthesize and connect ideas from all participants."
        }
        await websocket.send_json(onboarding_msg)

        while True:
            data = await websocket.receive_json()
            await handle_websocket_message(user_id, data, websocket)
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {user_id}")
        connection_manager.disconnect(user_id)
    except Exception as e:
        logger.error(f"WebSocket error for {user_id}: {e}")
        connection_manager.disconnect(user_id)


async def handle_websocket_message(user_id: str, data: dict, websocket: WebSocket):
    msg_type = data.get("type")

    if msg_type == "ping":
        await websocket.send_json({"type": "pong"})
        return

    if msg_type == "chat":
        content = data.get("content", "")
        logger.info(f"Message from {user_id}: {content[:50]}...")

        from cip.agents.conversation import process_message
        response = await process_message(user_id, content, current_session)

        await websocket.send_json({
            "type": "chat",
            "content": response["content"],
            "agent_mode": response.get("mode", "LISTEN")
        })


from cip.admin.routes import router as admin_router

app.include_router(admin_router)

app.mount("/static", StaticFiles(directory="cip/static"), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=settings.PORT)
