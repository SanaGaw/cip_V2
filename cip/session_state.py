from typing import TypedDict, List, Dict, Any, Optional
from datetime import datetime, timezone


class UserProfile(TypedDict):
    style: str
    engagement: str
    ideas: List[str]
    assumptions: List[str]
    shifts: List[Dict[str, Any]]
    stance_history: List[Dict[str, Any]]
    reaction_log: List[Dict[str, Any]]
    surprise_scores: List[float]


class IdeaCluster(TypedDict):
    cluster_id: str
    label: str
    ideas: List[str]
    count: int
    author_ids: List[str]
    dimension: str
    tension_with: Optional[str]
    phase_created: str
    circulation_count: int


class SessionEvent(TypedDict):
    timestamp: str
    event_type: str
    payload: Dict[str, Any]


class SessionState(TypedDict):
    session_id: str
    topic: str
    phase: str
    target_mode: str
    started_at: str
    stagnation_counter: int
    diversity_score: float
    disruption_level: int
    idea_pool: Dict[str, IdeaCluster]
    unique_dimensions: List[str]
    borderline_log: List[Dict[str, Any]]
    event_log: List[SessionEvent]
    users: Dict[str, UserProfile]


def create_empty_user_profile() -> UserProfile:
    return UserProfile(
        style="neutral",
        engagement="active",
        ideas=[],
        assumptions=[],
        shifts=[],
        stance_history=[],
        reaction_log=[],
        surprise_scores=[]
    )


def create_empty_session_state(session_id: str, topic: str) -> SessionState:
    return SessionState(
        session_id=session_id,
        topic=topic,
        phase="divergence",
        target_mode="explore",
        started_at=datetime.now(timezone.utc).isoformat(),
        stagnation_counter=0,
        diversity_score=0.0,
        disruption_level=1,
        idea_pool={},
        unique_dimensions=[],
        borderline_log=[],
        event_log=[],
        users={}
    )
