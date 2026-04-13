import logging
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from cip.admin.auth import verify_admin
from cip.config import settings
from cip.tier_map import DEFAULT_TIER_MAP
from cip.llm_clients import get_tier_telemetry
from cip.llm_clients import reset_tier_session_usage
import cip.state as app_state
from cip.session_state import create_empty_user_profile

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])

templates_dir = "cip/templates/admin"


class InjectPromptRequest(BaseModel):
    mode: str
    payload: str


class ParameterUpdate(BaseModel):
    key: str
    value: float | int | bool


class NewUserRequest(BaseModel):
    user_id: Optional[str] = None


class TierOverrideRequest(BaseModel):
    task_id: str
    tier: str


@router.get("/control", response_class=HTMLResponse)
async def admin_control(request: Request, _=Depends(verify_admin)):
    with open(f"{templates_dir}/control.html", "r") as f:
        return f.read()


@router.get("/api/session")
async def get_session(_=Depends(verify_admin)):
    if not app_state.current_session:
        raise HTTPException(status_code=404, detail="No active session")
    return app_state.current_session


@router.get("/api/users")
async def get_users(_=Depends(verify_admin)):
    return {
        "active": app_state.connection_manager.get_active_users(),
        "profiles": app_state.current_session.get("users", {}) if app_state.current_session else {}
    }


@router.post("/api/users")
async def add_user(req: NewUserRequest, _=Depends(verify_admin)):
    if not app_state.current_session:
        raise HTTPException(status_code=404, detail="No active session")

    user_id = req.user_id.strip() if req.user_id else ""
    if not user_id:
        user_id = f"user_{uuid.uuid4().hex[:8]}"

    if user_id in app_state.current_session["users"]:
        raise HTTPException(status_code=400, detail=f"User {user_id} already exists")

    app_state.current_session["users"][user_id] = create_empty_user_profile()
    logger.info(f"Admin created new user profile: {user_id}")
    return {"status": "ok", "user_id": user_id}


@router.get("/api/params")
async def get_params(_=Depends(verify_admin)):
    params = {
        "similarity_threshold_high": settings.similarity_threshold_high,
        "similarity_threshold_low": settings.similarity_threshold_low,
        "stagnation_n_divergence": settings.stagnation_n_divergence,
        "stagnation_n_exploration": settings.stagnation_n_exploration,
        "stagnation_n_evaluation": settings.stagnation_n_evaluation,
        "decay_half_life": settings.decay_half_life,
        "pulse_frequency": settings.pulse_frequency,
        "max_response_words": settings.max_response_words,
        "max_tokens_conv": settings.max_tokens_conv,
        "max_tokens_orch": settings.max_tokens_orch,
        "max_tokens_devil": settings.max_tokens_devil,
        "max_tokens_rap": settings.max_tokens_rap,
        "temp_conv": settings.temp_conv,
        "temp_orch": settings.temp_orch,
        "temp_devil": settings.temp_devil,
        "temp_rap": settings.temp_rap,
        "minority_check_interval": settings.minority_check_interval,
        "minority_min_age_minutes": settings.minority_min_age_minutes,
        "conv_history_window": settings.conv_history_window,
    }
    return params


@router.post("/api/params")
async def update_param(param: ParameterUpdate, _=Depends(verify_admin)):
    if hasattr(settings, param.key):
        setattr(settings, param.key, param.value)
        logger.info(f"Parameter updated: {param.key} = {param.value}")
        return {"status": "ok", "key": param.key, "value": param.value}
    raise HTTPException(status_code=404, detail=f"Parameter {param.key} not found")


@router.get("/api/toggles")
async def get_toggles(_=Depends(verify_admin)):
    return {
        "toggle_devil_advocate": settings.toggle_devil_advocate,
        "toggle_minority_protection": settings.toggle_minority_protection,
        "toggle_pulse_statements": settings.toggle_pulse_statements,
        "toggle_bridging_engine": settings.toggle_bridging_engine,
        "toggle_recall_mode": settings.toggle_recall_mode,
        "toggle_reaction_capture": settings.toggle_reaction_capture,
        "toggle_idea_extraction": settings.toggle_idea_extraction,
        "toggle_rapporteur_live": settings.toggle_rapporteur_live,
    }


@router.post("/api/toggles/{toggle_name}")
async def toggle_agent(toggle_name: str, _=Depends(verify_admin)):
    if hasattr(settings, toggle_name):
        current = getattr(settings, toggle_name)
        setattr(settings, toggle_name, not current)
        logger.info(f"Toggle {toggle_name}: {not current}")
        return {"status": "ok", "toggle": toggle_name, "value": not current}
    raise HTTPException(status_code=404, detail=f"Toggle {toggle_name} not found")


@router.post("/api/inject")
async def inject_prompt(req: InjectPromptRequest, _=Depends(verify_admin)):
    if req.mode not in ["DEEPEN", "PHASE_SHIFT", "REFRAME"]:
        raise HTTPException(status_code=400, detail="Invalid mode")

    from cip.agents.conversation import process_message
    cs = app_state.current_session
    cm = app_state.connection_manager
    if not cs:
        raise HTTPException(status_code=404, detail="No active session")

    logger.info(f"Admin prompt injection: {req.mode} - {req.payload}")
    cs.setdefault("event_log", []).append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": "admin_inject",
        "payload": {"mode": req.mode, "content": req.payload[:200]}
    })

    for uid, ws in list(cm.active_connections.items()):
        try:
            response = await process_message(
                user_id=uid,
                content=f"[ADMIN_INJECT:{req.mode}] {req.payload}",
                session_state=cs,
                agent_mode="PULSE",
                bridge_payload={"pulse": req.payload, "mode": "NONE", "idea": "", "connection": ""}
            )
            await ws.send_json({"type": "chat", "content": response["content"], "agent_mode": "PULSE"})
        except Exception as e:
            logger.error(f"Inject delivery to {uid} failed: {e}")

    return {"status": "ok", "mode": req.mode, "delivered_to": list(cm.active_connections.keys())}


@router.post("/api/session/start")
async def start_session(topic: str, _=Depends(verify_admin)):
    from cip.session_state import create_empty_session_state
    app_state.current_session = create_empty_session_state(str(uuid.uuid4()), topic)
    app_state.current_session["started_at"] = datetime.now(timezone.utc).isoformat()
    reset_tier_session_usage()
    logger.info(f"Session started: {topic}")
    return {"status": "ok", "session_id": app_state.current_session["session_id"], "topic": topic}


@router.post("/api/session/pause")
async def pause_session(_=Depends(verify_admin)):
    if app_state.current_session:
        app_state.current_session["phase"] = "paused"
        logger.info("Session paused")
        return {"status": "ok"}
    raise HTTPException(status_code=404, detail="No active session")


@router.post("/api/session/resume")
async def resume_session(_=Depends(verify_admin)):
    if app_state.current_session:
        app_state.current_session["phase"] = "divergence"
        logger.info("Session resumed")
        return {"status": "ok"}
    raise HTTPException(status_code=404, detail="No active session")


@router.post("/api/session/reset")
async def reset_session(_=Depends(verify_admin)):
    from cip.session_state import create_empty_session_state
    app_state.current_session = create_empty_session_state(str(uuid.uuid4()), "General Discussion")
    app_state.current_session["started_at"] = datetime.now(timezone.utc).isoformat()
    app_state.connection_manager.active_connections.clear()
    reset_tier_session_usage()
    logger.info("Session reset")
    return {"status": "ok"}


@router.post("/api/session/phase")
async def set_phase(phase: str, _=Depends(verify_admin)):
    if app_state.current_session and phase in ["divergence", "exploration", "evaluation", "mapping"]:
        app_state.current_session["phase"] = phase
        logger.info(f"Phase set to: {phase}")
        return {"status": "ok", "phase": phase}
    raise HTTPException(status_code=400, detail="Invalid phase")


@router.post("/api/session/target_mode")
async def set_target_mode(mode: str, _=Depends(verify_admin)):
    if app_state.current_session and mode in ["explore", "clarify_tensions", "prioritize"]:
        app_state.current_session["target_mode"] = mode
        logger.info(f"Target mode set to: {mode}")
        return {"status": "ok", "target_mode": mode}
    raise HTTPException(status_code=400, detail="Invalid target_mode")


@router.get("/api/logs")
async def get_logs(log_type: Optional[str] = None, _=Depends(verify_admin)):
    cs = app_state.current_session
    if not cs:
        return {"logs": []}
    if log_type == "event_log":
        return {"logs": cs.get("event_log", [])}
    elif log_type == "borderline_log":
        return {"logs": cs.get("borderline_log", [])}
    elif log_type == "users":
        return {"logs": cs.get("users", {})}
    return {"logs": cs.get("event_log", [])}


@router.post("/api/devil/trigger")
async def trigger_devil(_=Depends(verify_admin)):
    from cip.agents.devil import inject_devil_idea
    from cip.agents.orchestrator import classify_idea
    from cip.agents.bridging import bridge_idea
    from cip.agents.conversation import process_message
    cs = app_state.current_session
    cm = app_state.connection_manager
    if not cs:
        raise HTTPException(status_code=404, detail="No active session")

    devil_result = await inject_devil_idea(cs)
    if not devil_result:
        return {"status": "skipped", "reason": "No idea generated or toggle off"}

    cs.setdefault("event_log", []).append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": "devil_injection_manual",
        "payload": {"idea": devil_result["idea"][:100], "framework": devil_result.get("framework")}
    })
    devil_orch = await classify_idea(devil_result["idea"], "SYSTEM", cs)
    delivered = []
    for target in devil_orch.get("circulate_to", [])[:2]:
        target_id = target.get("user_id")
        if target_id and target_id in cm.active_connections:
            try:
                devil_bridge = await bridge_idea(
                    idea=devil_result["idea"], source_user="SYSTEM", target_user=target_id,
                    session_state=cs, orchestrator_hint=target.get("framing_mode", "PROBE"),
                    current_turn=len(cs.get("event_log", []))
                )
                resp = await process_message(
                    user_id=target_id,
                    content=f"[BRIDGE_DELIVERY] {devil_result['idea']}",
                    session_state=cs, agent_mode="BRIDGE",
                    bridge_payload={"mode": devil_bridge["mode"], "idea": devil_result["idea"],
                                    "connection": devil_bridge["connection"], "pulse": ""}
                )
                await cm.active_connections[target_id].send_json(
                    {"type": "chat", "content": resp["content"], "agent_mode": "BRIDGE"}
                )
                delivered.append(target_id)
            except Exception as e:
                logger.error(f"Manual devil delivery to {target_id} failed: {e}")
    return {"status": "ok", "framework": devil_result.get("framework"), "delivered_to": delivered}


@router.post("/api/disruption/bump")
async def bump_disruption(_=Depends(verify_admin)):
    if app_state.current_session:
        app_state.current_session["disruption_level"] = min(3, app_state.current_session["disruption_level"] + 1)
        logger.info(f"Disruption level: {app_state.current_session['disruption_level']}")
        return {"status": "ok", "level": app_state.current_session["disruption_level"]}
    raise HTTPException(status_code=404, detail="No active session")


@router.get("/api/tier-router")
async def get_tier_router_config(_=Depends(verify_admin)):
    merged = {**DEFAULT_TIER_MAP, **settings.TIER_OVERRIDES}
    return {
        "defaults": DEFAULT_TIER_MAP,
        "overrides": settings.TIER_OVERRIDES,
        "effective": merged,
        "telemetry": get_tier_telemetry(),
        "proto_mode": settings.PROTO_MODE,
        "max_t3_calls_per_session": settings.MAX_T3_CALLS_PER_SESSION,
        "tier3_available": bool(settings.ANTHROPIC_API_KEY) or (bool(settings.OPENROUTER_API_KEY) and settings.OPENROUTER_HAS_PREMIUM),
    }


@router.post("/api/tier-router/override")
async def set_tier_override(payload: TierOverrideRequest, _=Depends(verify_admin)):
    task_id = payload.task_id
    tier = payload.tier
    if not task_id or tier not in {"T0", "T1", "T2", "T3"}:
        raise HTTPException(status_code=400, detail="Expected task_id and tier in {T0,T1,T2,T3}")
    settings.TIER_OVERRIDES[task_id] = tier
    logger.info("Tier override set: %s -> %s", task_id, tier)
    return {"status": "ok", "task_id": task_id, "tier": tier}
