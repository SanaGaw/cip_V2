from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional, Dict, List


class Settings(BaseSettings):
    ANTHROPIC_API_KEY: Optional[str] = None
    OPENROUTER_API_KEY: Optional[str] = None
    GOOGLE_AI_API_KEY: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None

    MAX_USERS: int = 6
    DEV_MODE: bool = True
    ADMIN_PASSWORD: str = "cip-pilot-2024"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "logs"
    LOG_FILE: str = "cip.log"
    LOG_MAX_BYTES: int = 50000000
    LOG_BACKUP_COUNT: int = 5

    similarity_threshold_high: float = 0.85
    similarity_threshold_low: float = 0.65
    stagnation_n_divergence: int = 5
    stagnation_n_exploration: int = 3
    stagnation_n_evaluation: int = 8
    decay_half_life: int = 10
    pulse_frequency: int = 5
    max_response_words: int = 120
    max_tokens_conv: int = 400
    max_tokens_orch: int = 700
    max_tokens_devil: int = 300
    max_tokens_rap: int = 1800
    temp_conv: float = 0.7
    temp_orch: float = 0.2
    temp_devil: float = 0.95
    temp_rap: float = 0.3
    minority_check_interval: int = 10
    minority_min_age_minutes: int = 5
    conv_history_window: int = 30

    toggle_devil_advocate: bool = True
    toggle_minority_protection: bool = True
    toggle_pulse_statements: bool = True
    toggle_bridging_engine: bool = True
    toggle_recall_mode: bool = True
    toggle_reaction_capture: bool = True
    toggle_idea_extraction: bool = True
    toggle_rapporteur_live: bool = True
    rapporteur_live_use_llm: bool = False
    LLM_CACHE_ENABLED: bool = True
    LLM_CACHE_TTL_SECONDS: int = 3600
    PROVIDER_CHAINS: Dict[str, List[str]] = {
        "conversation": ["groq", "openrouter", "gemini"],
        "extraction": ["groq", "gemini", "openrouter"],
        "summary": ["gemini", "groq", "openrouter"],
        "report": ["openrouter", "gemini", "groq"],
    }
    PROVIDER_MODELS: Dict[str, str] = {
        "groq": "llama-3.3-70b-versatile",
        "gemini": "gemini-2.0-flash",
        "openrouter": "deepseek/deepseek-chat",
    }
    TIER_OVERRIDES: Dict[str, str] = Field(default_factory=dict)
    PROTO_MODE: bool = True
    MAX_T3_CALLS_PER_SESSION: int = 3
    OPENROUTER_HAS_PREMIUM: bool = False

    class Config:
        env_file = ".env"
        extra = "allow"


settings = Settings()
