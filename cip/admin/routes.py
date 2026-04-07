import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from cip.admin.auth import verify_admin
from cip.config import settings
from cip.main import current_session, connection_manager

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])

templates_dir = "cip/admin/templates"


class InjectPromptRequest(BaseModel):
    mode: str
    payload: str


class ParameterUpdate(BaseModel):
    key: str
    value: float | int | bool


@router.get("/control", response_class=HTMLResponse)
async def admin_control(request: Request, _=Depends(verify_admin)):
    with open(f"{templates_dir}/control.html", "r") as f:
        return f.read()


@router.get("/api/session")
async def get_session(_=Depends(verify_admin)):
    if not current_session:
        raise HTTPException(status_code=404, detail="No active session")
    return current_session


@router.get("/api/users")
async def get_users(_=Depends(verify_admin)):
    return {
        "active": connection_manager.get_active_users(),
        "profiles": current_session.get("users", {}) if current_session else {}
    }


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
    logger.info(f"Admin prompt injection: {req.mode} - {req.payload}")
    return {"status": "ok", "mode": req.mode}


@router.post("/api/session/start")
async def start_session(topic: str, _=Depends(verify_admin)):
    import uuid
    from cip.session_state import create_empty_session_state
    global current_session
    current_session = create_empty_session_state(str(uuid.uuid4()), topic)
    logger.info(f"Session started: {topic}")
    return {"status": "ok", "session_id": current_session["session_id"], "topic": topic}


@router.post("/api/session/pause")
async def pause_session(_=Depends(verify_admin)):
    if current_session:
        current_session["phase"] = "paused"
        logger.info("Session paused")
        return {"status": "ok"}
    raise HTTPException(status_code=404, detail="No active session")


@router.post("/api/session/resume")
async def resume_session(_=Depends(verify_admin)):
    if current_session:
        current_session["phase"] = "divergence"
        logger.info("Session resumed")
        return {"status": "ok"}
    raise HTTPException(status_code=404, detail="No active session")


@router.post("/api/session/reset")
async def reset_session(_=Depends(verify_admin)):
    import uuid
    from cip.session_state import create_empty_session_state
    global current_session
    current_session = create_empty_session_state(str(uuid.uuid4()), "General Discussion")
    connection_manager.active_connections.clear()
    logger.info("Session reset")
    return {"status": "ok"}


@router.post("/api/session/phase")
async def set_phase(phase: str, _=Depends(verify_admin)):
    if current_session and phase in ["divergence", "exploration", "evaluation", "mapping"]:
        current_session["phase"] = phase
        logger.info(f"Phase set to: {phase}")
        return {"status": "ok", "phase": phase}
    raise HTTPException(status_code=400, detail="Invalid phase")


@router.post("/api/session/target_mode")
async def set_target_mode(mode: str, _=Depends(verify_admin)):
    if current_session and mode in ["explore", "clarify_tensions", "prioritize"]:
        current_session["target_mode"] = mode
        logger.info(f"Target mode set to: {mode}")
        return {"status": "ok", "target_mode": mode}
    raise HTTPException(status_code=400, detail="Invalid target_mode")


@router.get("/api/logs")
async def get_logs(log_type: Optional[str] = None, _=Depends(verify_admin)):
    if not current_session:
        return {"logs": []}

    if log_type == "event_log":
        return {"logs": current_session.get("event_log", [])}
    elif log_type == "borderline_log":
        return {"logs": current_session.get("borderline_log", [])}
    elif log_type == "users":
        return {"logs": current_session.get("users", {})}

    return {"logs": current_session.get("event_log", [])}


@router.post("/api/devil/trigger")
async def trigger_devil(_=Depends(verify_admin)):
    if current_session:
        logger.info("Devil manually triggered")
        return {"status": "ok"}
    raise HTTPException(status_code=404, detail="No active session")


@router.post("/api/disruption/bump")
async def bump_disruption(_=Depends(verify_admin)):
    if current_session:
        current_session["disruption_level"] = min(3, current_session["disruption_level"] + 1)
        logger.info(f"Disruption level: {current_session['disruption_level']}")
        return {"status": "ok", "level": current_session["disruption_level"]}
    raise HTTPException(status_code=404, detail="No active session")
