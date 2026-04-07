# CIP v1.4 — Complete Build Prompt (Zero-Cost Edition)

> **Context for the AI agent:** This prompt defines the full implementation of a Collective Intelligence Platform.
> The attached PDF (CIP_v14_Agent_Specification.pdf) is the authoritative ICD — every TypedDict field,
> every system prompt template string, every behavioural rule, and every data contract in that document
> is mandatory. This prompt adds what the ICD deliberately left unspecified: project structure, WebSocket
> protocol, participant UI, developer control layer, deployment config, and error handling.
>
> **Cost target: $0.00/month.** This build uses only free-tier LLM APIs and free-tier hosting.
> The ICD specifies Claude Haiku, DeepSeek, and Grok-2. This prompt substitutes them with
> free-tier equivalents of comparable quality (see §2A for mapping). All system prompts,
> behavioural rules, data contracts, and session state schemas remain identical — only the
> LLM provider wrappers change. When budget allows, upgrading to the ICD's original models
> requires changing only `llm_clients.py` and env vars — zero architecture changes.

---

## 1. PROJECT OBJECTIVE

Build the Collective Intelligence Platform (CIP) v1.4 as a single FastAPI application with:
- **Participant layer:** Pure WebSocket chat (the ONLY thing participants see)
- **Admin layer:** Rapporteur live status + Admin prompt injection (as defined in ICD §4.4)
- **Developer control layer:** Full runtime parameter editor, agent toggle panel, log viewer, session controls (NEW — not in ICD)
- **Total monthly cost:** $0.00

---

## 2. TECH STACK (exact versions)

| Component | Technology | Notes |
|-----------|-----------|-------|
| Runtime | Python 3.11+ | Type hints everywhere |
| Framework | FastAPI 0.110+ | ASGI via uvicorn |
| WebSocket | FastAPI WebSocket | Built-in, no Socket.IO |
| Database | SQLite via aiosqlite | Single file: `cip_session.db` |
| NLP | spaCy `en_core_web_sm` | Download at startup if missing |
| Embeddings | sentence-transformers `all-MiniLM-L6-v2` | Load once at startup, CPU only |
| LLM (Conv Agent) | **Google Gemini 2.0 Flash** | Free: 15 RPM, 1M tokens/day |
| LLM (Rapporteur) | **Google Gemini 2.0 Flash** | Same key, same free quota |
| LLM (Orchestrator) | **Groq — Llama 3.3 70B** | Free: 30 RPM, 6K tokens/min |
| LLM (Devil) | **OpenRouter — free models** | `meta-llama/llama-3.1-8b-instruct:free` |
| Admin UI | Jinja2 templates + HTMX + vanilla JS | Served by FastAPI, NO React/Vue/etc |
| Participant UI | Single HTML page with vanilla JS WebSocket | Minimal chat interface |
| Hosting | **Oracle Cloud Free Tier** | ARM VM: 4 OCPU, 24GB RAM, always free |
| SSL/Domain | **Cloudflare Free** (optional) | Free reverse proxy + SSL + domain |

### 2A. ICD → Free-Tier Model Mapping

This table shows exactly what the ICD specifies vs. what we use, and why it works.

| Agent | ICD Model | Free Substitute | Why it works | Upgrade path |
|-------|-----------|-----------------|--------------|--------------|
| Conversation Agent | `claude-haiku-3-5` | `gemini-2.0-flash` | Similar speed, follows structured prompts well, handles conversational facilitation and `[PROFILE_UPDATE]` JSON extraction. Free: 15 RPM, 1M tokens/day | Switch to `claude-haiku-3-5` via Anthropic API (~$0.27/session) |
| Rapporteur | `claude-haiku-3-5` | `gemini-2.0-flash` | Same model, shared quota. Session report generation (900 words) works well. Free: same limits as above | Same as above |
| Orchestrator | `deepseek/deepseek-chat` | `llama-3.3-70b-versatile` via Groq | Structured JSON + CoT output. Groq inference is <500ms. Free: 30 RPM, 6K tokens/min. **Alternative:** DeepSeek V3 via OpenRouter free tier | Switch to `deepseek/deepseek-chat` via OpenRouter (~$0.04/session) |
| Devil's Advocate | `x-ai/grok-2` | `meta-llama/llama-3.1-8b-instruct:free` via OpenRouter | Only fires 5-8 times per session. Creative provocation at temp 0.95 works well even with smaller models. Zero cost. **Alternative:** `google/gemma-2-9b-it:free` | Switch to `x-ai/grok-2` via OpenRouter (~$0.00 on free tier anyway) |
| Bridging Engine | None (pure Python) | None (pure Python) | No change — zero cost | N/A |
| Idea Extractor | None (spaCy) | None (spaCy) | No change — zero cost | N/A |
| Similarity | sentence-transformers (local) | sentence-transformers (local) | No change — zero cost | N/A |

**Total API cost per 2-hour session: $0.00**

### 2B. Free Tier Limits — Will They Be Enough?

| Provider | Limit | Session needs | Headroom |
|----------|-------|---------------|----------|
| Google AI Studio (Gemini Flash) | 15 RPM, 1M tokens/day | ~300 calls over 2h = 2.5 RPM avg | 6× headroom on RPM |
| Groq (Llama 3.3 70B) | 30 RPM, 6K tokens/min | ~120 calls over 2h = 1 RPM avg | 30× headroom on RPM |
| OpenRouter free models | Rate-limited but generous | ~8 calls total per session | Effectively unlimited |

For a 6-user, 2-hour pilot demo running once per day: all limits are comfortably within range. Even 3 sessions per day works fine.

### 2C. Provider Fallback Chain

If one provider is temporarily down or rate-limited, the system should try alternatives:

| Agent | Primary | Fallback 1 | Fallback 2 | Hard fallback |
|-------|---------|-----------|-----------|---------------|
| Conv Agent | Gemini Flash | Groq Llama 3.3 70B | OpenRouter `mistralai/mistral-7b-instruct:free` | Canned response: "I'm gathering my thoughts — give me a moment." |
| Rapporteur | Gemini Flash | Groq Llama 3.3 70B | — | `{"status": "error", "alert": "Rapporteur unavailable"}` |
| Orchestrator | Groq Llama 3.3 70B | Gemini Flash | — | Skip classification this cycle, log error |
| Devil | OpenRouter Llama 3.1 8B:free | OpenRouter Gemma 2 9B:free | Gemini Flash | Skip disruption this cycle, log error |

---

## 3. ENVIRONMENT VARIABLES

```env
# Required — at least one LLM provider must be configured
GOOGLE_AI_API_KEY=AIza...            # For Conversation Agent + Rapporteur (get at ai.google.dev)
GROQ_API_KEY=gsk_...                 # For Orchestrator (get at console.groq.com)
OPENROUTER_API_KEY=sk-or-...         # For Devil's Advocate (get at openrouter.ai/keys)

# Optional (defaults shown)
MAX_USERS=6                           # 2-6, configurable at runtime via dashboard
DEV_MODE=true                         # Enables /admin/control routes
ADMIN_PASSWORD=cip-pilot-2024         # Protects /admin/* routes (HTTP Basic Auth)
PORT=8000                             # Set by hosting platform or manual
LOG_LEVEL=INFO

# Optional — for upgrade path to ICD-spec models
# ANTHROPIC_API_KEY=sk-ant-...        # Uncomment to use Claude Haiku (costs ~$0.34/session)
# LLM_PROVIDER_CONV=anthropic         # Override: "gemini" (default) | "anthropic" | "groq"
# LLM_PROVIDER_ORCH=groq              # Override: "groq" (default) | "gemini" | "openrouter"
# LLM_PROVIDER_DEVIL=openrouter       # Override: "openrouter" (default) | "gemini" | "groq"
```

**Startup checks:**
1. If ALL three API keys are missing, log a clear error and exit.
2. If only some keys are missing, log a warning and disable the agents that need them.
3. The dashboard should show which providers are active/inactive.

---

## 4. PROJECT STRUCTURE

```
cip/
├── main.py                    # FastAPI app, startup events, route registration
├── config.py                  # Pydantic Settings model, all tuneable parameters
├── session_state.py           # TypedDict classes from ICD §2.3 (copy EXACTLY)
├── agents/
│   ├── __init__.py
│   ├── conversation.py        # CONV-AGENT: system prompt, API call, profile parsing
│   ├── orchestrator.py        # ORCH: classification, stagnation, minority protection
│   ├── devil.py               # DEVIL: phase-aware disruption, escalation
│   ├── rapporteur.py          # RAP: live update, phase summary, session report
│   ├── bridging.py            # BRIDGE: pure Python, stance detection, decay
│   └── idea_extractor.py      # IE: spaCy + rule-based, reaction capture
├── llm/
│   ├── __init__.py
│   ├── base.py                # Abstract LLMClient interface
│   ├── gemini.py              # Google Gemini Flash client
│   ├── groq.py                # Groq client (Llama 3.3 70B)
│   ├── openrouter.py          # OpenRouter client (free models)
│   ├── anthropic.py           # Anthropic client (for upgrade path, optional)
│   └── router.py              # Provider selection + fallback chain logic
├── websocket/
│   ├── __init__.py
│   ├── manager.py             # ConnectionManager: track user WebSocket connections
│   ├── protocol.py            # Message types (see §6 below)
│   └── handlers.py            # Route incoming WS messages to correct agent/mode
├── admin/
│   ├── __init__.py
│   ├── routes.py              # /admin/control endpoints (FastAPI router)
│   ├── auth.py                # HTTP Basic Auth middleware
│   └── templates/
│       ├── control.html       # Main developer dashboard (HTMX)
│       ├── logs.html          # Log viewer partial
│       └── params.html        # Parameter editor partial
├── participant/
│   └── templates/
│       └── chat.html          # Participant chat UI (single page)
├── db.py                      # SQLite setup, event_log persistence
├── requirements.txt
├── setup_oracle.sh            # Oracle Cloud VM setup script
└── tests/
    ├── test_idea_extractor.py  # 30+ test messages (ICD §11.2 step 3)
    ├── test_orchestrator.py
    ├── test_bridging.py
    └── test_session_sim.py     # Simulated full session for "Run full test" button
```

---

## 5. SESSION STATE SCHEMA

Copy the TypedDict classes from ICD §2.3 **exactly**. All fields are mandatory. Here is the canonical list of fields that MUST exist:

**UserProfile:** `style`, `engagement`, `ideas`, `assumptions`, `shifts`, `stance_history`, `reaction_log`, `surprise_scores`

**IdeaCluster:** `cluster_id`, `label`, `ideas`, `count`, `author_ids`, `dimension`, `tension_with`, `phase_created`, `circulation_count`

**SessionEvent:** `timestamp`, `event_type`, `payload`

**SessionState:** `session_id`, `topic`, `phase`, `target_mode`, `started_at`, `stagnation_counter`, `diversity_score`, `disruption_level`, `idea_pool`, `unique_dimensions`, `borderline_log`, `event_log`, `users`

The in-memory session state is the single source of truth. SQLite is append-only backup for event_log.

---

## 6. WEBSOCKET PROTOCOL (not in ICD — you must implement this)

### Participant → Server
```json
{"type": "chat", "content": "I think we should focus on..."}
{"type": "ping"}
```

### Server → Participant
```json
{"type": "chat", "content": "That pulls in a different direction...", "agent_mode": "BRIDGE"}
{"type": "system", "content": "Session is starting. The topic is: ..."}
{"type": "pong"}
```

### Admin → Server (via /admin/control API, NOT WebSocket)
```json
POST /admin/api/inject
{"mode": "DEEPEN|PHASE_SHIFT|REFRAME", "payload": "..."}
```

### Server → Admin (polling every 5s or SSE)
The Rapporteur live status JSON object (ICD §7.1).

### Reconnection behaviour
- Server keeps user slot alive for 120 seconds after disconnect
- On reconnect, replay last 5 messages
- After 120s timeout, mark user as `disengaged` in profile

---

## 7. PARTICIPANT CHAT UI

A single HTML page at `/chat/{user_id}` (or `/chat?token=...`). Requirements:
- Clean, minimal chat interface (think WhatsApp-simple)
- Messages appear as bubbles: user on right, agent on left
- No headers, no sidebars, no settings — pure chat
- Auto-scroll to latest message
- "Typing..." indicator when waiting for agent response
- Mobile-responsive
- Connection status indicator (green dot = connected, red = disconnected)
- The onboarding disclosure message (ICD §3.3) is the first message shown automatically

**The participant MUST NOT see:** any admin controls, any agent names, any system architecture details, any idea source attribution.

---

## 8. DEVELOPER CONTROL LAYER

Served at `/admin/control`. Protected by HTTP Basic Auth (username: `admin`, password: from `ADMIN_PASSWORD` env var).

### 8.1 Parameter Editor (live, hot-reload)

All values stored in `config.py` as a Pydantic model with defaults. The dashboard reads/writes to a runtime config object. Changes take effect on the NEXT event cycle (no restart needed).

| Parameter | Default | ICD Reference |
|-----------|---------|---------------|
| `similarity_threshold_high` | 0.85 | §4.1 step 2 |
| `similarity_threshold_low` | 0.65 | §4.1 step 3-4 |
| `stagnation_n_divergence` | 5 | §4.2 |
| `stagnation_n_exploration` | 3 | §4.2 |
| `stagnation_n_evaluation` | 8 | §4.2 |
| `decay_half_life` | 10 | §5.1 |
| `pulse_frequency` | 5 | §3.2 rule 10 |
| `max_response_words` | 120 | §3.2 rule 4 |
| `max_tokens_conv` | 400 | §3 |
| `max_tokens_orch` | 700 | §4 |
| `max_tokens_devil` | 300 | §6 |
| `max_tokens_rap` | 1800 | §7 |
| `temp_conv` | 0.7 | §3 |
| `temp_orch` | 0.2 | §4 |
| `temp_devil` | 0.95 | §6 |
| `temp_rap` | 0.3 | §7 |
| `max_users` | 6 | from env |
| `minority_check_interval` | 10 | §4.3 |
| `minority_min_age_minutes` | 5 | §4.3 |
| `conv_history_window` | 30 | §3 |

### 8.2 Agent Instance Manager

- List all active user connections: user_id, connection status, current profile summary
- Add user slot (generates join link `/chat/{new_user_id}`)
- Remove user slot (gracefully disconnects)
- View any user's full profile JSON

### 8.3 Agent Toggle Panel

Each toggle is a boolean in the runtime config. When OFF, the corresponding code path is skipped (not the agent process — just the trigger/call).

| Toggle | Default | Effect when OFF |
|--------|---------|-----------------|
| Devil's Advocate | ON | Stagnation signal is ignored, no Devil calls |
| Minority Protection | ON | Orchestrator skips §4.3 check |
| Pulse Statements | ON | PULSE mode never triggers |
| Bridging Engine | ON | Ideas are not cross-circulated (LISTEN mode only) |
| RECALL Mode | ON | Admin push-idea is ignored |
| Reaction Capture | ON | Idea Extractor skips REACTION_MARKERS |
| Idea Extraction | ON | Raw messages not parsed (debug mode) |
| Rapporteur Live | ON | 60s polling stops |

### 8.4 Provider Status Panel (NEW — specific to zero-cost build)

Shows real-time status of each LLM provider:
- Current provider for each agent (Gemini / Groq / OpenRouter)
- API key status (configured / missing)
- Remaining quota estimate (based on calls made today)
- Last call latency
- Error count in current session
- Manual provider override dropdown (switch Conv Agent from Gemini to Groq, etc.)

### 8.5 Full Log Viewer

- Real-time display (HTMX polling every 2s or SSE)
- Tabs/filters: `event_log`, `reaction_log`, `stance_history`, `borderline_log`, `orchestrator_decisions`, `devil_injections`, `profile_updates`
- Filter by: event_type, user_id, phase, time range
- Each log entry shows timestamp, type, and full payload
- "Export as JSON" button per log type and for full session

### 8.6 Session Controls

| Control | Action |
|---------|--------|
| Start Session | Sets topic, initializes SessionState, opens for connections |
| Pause Session | Freezes all agent processing, keeps connections alive |
| Resume Session | Unfreezes |
| Reset Session | Clears all state, disconnects all users |
| Force Phase Shift | Dropdown: divergence → exploration → evaluation → mapping |
| Set Target Mode | Dropdown: explore / clarify_tensions / prioritize |
| Trigger Devil Manually | Fires Devil at current disruption_level |
| Bump Disruption Level | 1 → 2 → 3 |
| View Rapporteur Status | Shows latest live status JSON |
| Generate Session Report | Triggers Rapporteur session report mode |
| Run Full Test Session | Spawns simulated users (see §12) |

---

## 9. LLM CLIENT IMPLEMENTATION

### Architecture: Provider Abstraction Layer

All LLM calls go through an abstract interface so swapping providers requires zero changes to agent code.

```python
# llm/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass

@dataclass
class LLMResponse:
    content: str           # The text response
    model: str             # Which model actually responded
    provider: str          # "gemini" | "groq" | "openrouter" | "anthropic"
    tokens_in: int         # Input token count (for quota tracking)
    tokens_out: int        # Output token count
    latency_ms: float      # Round-trip time

class LLMClient(ABC):
    @abstractmethod
    async def complete(
        self,
        system_prompt: str,
        messages: list[dict],
        max_tokens: int = 400,
        temperature: float = 0.7,
    ) -> LLMResponse:
        ...
```

### Google Gemini Flash (Conversation Agent + Rapporteur)

```python
# llm/gemini.py
import google.generativeai as genai
import os, time

genai.configure(api_key=os.environ["GOOGLE_AI_API_KEY"])

class GeminiClient(LLMClient):
    def __init__(self, model: str = "gemini-2.0-flash"):
        self.model_name = model
        self.model = genai.GenerativeModel(
            model_name=model,
            system_instruction=None,  # Set per-call
        )

    async def complete(self, system_prompt, messages, max_tokens=400, temperature=0.7):
        # Gemini uses system_instruction at model level, so recreate per call
        model = genai.GenerativeModel(
            model_name=self.model_name,
            system_instruction=system_prompt,
            generation_config=genai.GenerationConfig(
                max_output_tokens=max_tokens,
                temperature=temperature,
            ),
        )

        # Convert messages from OpenAI format to Gemini format
        gemini_history = []
        for msg in messages[:-1]:  # All but last become history
            role = "user" if msg["role"] == "user" else "model"
            gemini_history.append({"role": role, "parts": [msg["content"]]})

        chat = model.start_chat(history=gemini_history)
        
        t0 = time.monotonic()
        response = chat.send_message(messages[-1]["content"])
        latency = (time.monotonic() - t0) * 1000

        return LLMResponse(
            content=response.text,
            model=self.model_name,
            provider="gemini",
            tokens_in=response.usage_metadata.prompt_token_count,
            tokens_out=response.usage_metadata.candidates_token_count,
            latency_ms=latency,
        )
```

**Important Gemini-specific notes:**
- Gemini uses `system_instruction` instead of a system message in the chat history
- The message format uses `"user"` / `"model"` roles (not `"assistant"`)
- The `[PROFILE_UPDATE]` block parsing works identically — Gemini Flash follows this instruction well
- For JSON-only output (Orchestrator, Rapporteur live), add `response_mime_type="application/json"` to `generation_config`

### Groq (Orchestrator)

```python
# llm/groq.py
from groq import AsyncGroq
import os, time

class GroqClient(LLMClient):
    def __init__(self, model: str = "llama-3.3-70b-versatile"):
        self.model = model
        self.client = AsyncGroq(api_key=os.environ["GROQ_API_KEY"])

    async def complete(self, system_prompt, messages, max_tokens=700, temperature=0.2):
        full_messages = [{"role": "system", "content": system_prompt}] + messages

        t0 = time.monotonic()
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=full_messages,
            max_tokens=max_tokens,
            temperature=temperature,
            response_format={"type": "json_object"},  # Force JSON for Orchestrator
        )
        latency = (time.monotonic() - t0) * 1000

        return LLMResponse(
            content=response.choices[0].message.content,
            model=self.model,
            provider="groq",
            tokens_in=response.usage.prompt_tokens,
            tokens_out=response.usage.completion_tokens,
            latency_ms=latency,
        )
```

**Important Groq-specific notes:**
- Groq supports `response_format={"type": "json_object"}` — use this for Orchestrator to guarantee valid JSON
- Groq uses standard OpenAI-compatible message format (system/user/assistant)
- Inference is typically <500ms — faster than any other free option
- If Groq is temporarily at capacity (HTTP 429), fall back to Gemini Flash

### OpenRouter Free Models (Devil's Advocate)

```python
# llm/openrouter.py
import httpx, time, os

FREE_MODELS = [
    "meta-llama/llama-3.1-8b-instruct:free",
    "google/gemma-2-9b-it:free",
]

class OpenRouterClient(LLMClient):
    def __init__(self, model: str = FREE_MODELS[0]):
        self.model = model
        self.api_key = os.environ.get("OPENROUTER_API_KEY", "")

    async def complete(self, system_prompt, messages, max_tokens=300, temperature=0.95):
        full_messages = [{"role": "system", "content": system_prompt}] + messages

        t0 = time.monotonic()
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://cip-platform.dev",  # Required by OpenRouter
                },
                json={
                    "model": self.model,
                    "messages": full_messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
                timeout=30.0,
            )
        latency = (time.monotonic() - t0) * 1000
        data = response.json()

        return LLMResponse(
            content=data["choices"][0]["message"]["content"],
            model=self.model,
            provider="openrouter",
            tokens_in=data.get("usage", {}).get("prompt_tokens", 0),
            tokens_out=data.get("usage", {}).get("completion_tokens", 0),
            latency_ms=latency,
        )
```

### Provider Router (fallback chain)

```python
# llm/router.py
import logging
from .base import LLMClient, LLMResponse
from .gemini import GeminiClient
from .groq import GroqClient
from .openrouter import OpenRouterClient

logger = logging.getLogger("cip.llm")

FALLBACK_CHAINS = {
    "conversation": ["gemini", "groq", "openrouter"],
    "rapporteur":   ["gemini", "groq"],
    "orchestrator": ["groq", "gemini"],
    "devil":        ["openrouter", "gemini"],
}

HARD_FALLBACKS = {
    "conversation": "I'm gathering my thoughts — give me a moment.",
    "rapporteur":   '{"status": "error", "alert": "Rapporteur unavailable"}',
    "orchestrator": None,  # Skip classification
    "devil":        None,  # Skip disruption
}

class LLMRouter:
    def __init__(self):
        self.clients: dict[str, LLMClient] = {}
        # Initialize available clients based on env vars
        try:
            self.clients["gemini"] = GeminiClient()
        except Exception:
            logger.warning("Gemini client not available")
        try:
            self.clients["groq"] = GroqClient()
        except Exception:
            logger.warning("Groq client not available")
        try:
            self.clients["openrouter"] = OpenRouterClient()
        except Exception:
            logger.warning("OpenRouter client not available")

    async def complete(
        self, agent_role: str, system_prompt: str, messages: list[dict],
        max_tokens: int = 400, temperature: float = 0.7,
    ) -> LLMResponse | None:
        chain = FALLBACK_CHAINS.get(agent_role, ["gemini"])
        
        for provider_name in chain:
            client = self.clients.get(provider_name)
            if not client:
                continue
            try:
                return await client.complete(system_prompt, messages, max_tokens, temperature)
            except Exception as e:
                logger.warning(f"{agent_role} failed on {provider_name}: {e}")
                continue

        # All providers failed — use hard fallback
        fallback = HARD_FALLBACKS.get(agent_role)
        if fallback:
            return LLMResponse(
                content=fallback, model="fallback", provider="none",
                tokens_in=0, tokens_out=0, latency_ms=0,
            )
        return None  # Caller handles skip logic
```

### Anthropic Client (upgrade path — optional)

```python
# llm/anthropic.py — only used if ANTHROPIC_API_KEY is set
import anthropic, os, time

class AnthropicClient(LLMClient):
    def __init__(self, model: str = "claude-haiku-3-5"):
        self.model = model
        self.client = anthropic.AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    async def complete(self, system_prompt, messages, max_tokens=400, temperature=0.7):
        t0 = time.monotonic()
        response = await self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_prompt,
            messages=messages,
        )
        latency = (time.monotonic() - t0) * 1000

        return LLMResponse(
            content=response.content[0].text,
            model=self.model,
            provider="anthropic",
            tokens_in=response.usage.input_tokens,
            tokens_out=response.usage.output_tokens,
            latency_ms=latency,
        )
```

---

## 10. SYSTEM PROMPTS

Copy the system prompts from the ICD **verbatim** as template strings:
- **Conversation Agent:** ICD §3.4 (full text, all `{{PLACEHOLDER}}` variables)
- **Orchestrator:** ICD §4.5 (full CoT prompt with all 5 steps)
- **Devil's Advocate:** ICD §6.3 (full text with framework guidance)
- **Rapporteur Live:** ICD §7.1
- **Rapporteur Report:** ICD §7.2

**Do NOT paraphrase, shorten, or "improve" these prompts.** They are the ICD contract. They work with Gemini Flash, Groq, and OpenRouter models just as well as with the ICD-specified models.

### Provider-Specific Prompt Adjustments

The system prompts stay identical. But add these reinforcement suffixes AFTER the ICD prompt text, based on provider:

**For Groq (Orchestrator):** Append to the end of the system prompt:
```
CRITICAL: You MUST respond with valid JSON only. No markdown code fences. No commentary outside the JSON object. Start your response with { and end with }.
```

**For OpenRouter free models (Devil):** Append to the end of the system prompt:
```
CRITICAL: Respond ONLY with the JSON object specified above. No preamble, no explanation. Start with { and end with }.
```

**For Gemini Flash (Conv Agent):** No suffix needed — Gemini follows the `[PROFILE_UPDATE]` instruction reliably.

**For Gemini Flash (Rapporteur live):** Add `response_mime_type="application/json"` in the `generation_config` to force JSON output — more reliable than prompt-only enforcement.

### Profile Update Parsing

The Conversation Agent emits `[PROFILE_UPDATE]...[/PROFILE_UPDATE]` blocks. Parse them with:
```python
import re, json

def parse_profile_update(full_text: str) -> tuple[str, dict | None]:
    match = re.search(r'\[PROFILE_UPDATE\](.*?)\[/PROFILE_UPDATE\]', full_text, re.DOTALL)
    if match:
        visible = full_text[:match.start()].strip()
        try:
            profile = json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            profile = None
        return visible, profile
    return full_text.strip(), None
```

---

## 11. BEHAVIOURAL RULES IMPLEMENTATION

These are from ICD §3.2. They must be enforced at code level, not just in the prompt:

1. **Safety override** — If participant message contains crisis keywords (help, suicide, hurt, emergency), bypass all agent logic and return a hardcoded safety response with crisis resources.
2. **Brevity enforcement** — After receiving LLM response, count words. If > 120, truncate at the last complete sentence before 120 words. Log truncation.
3. **PULSE rate limiting** — Track `last_pulse_turn` per user. If `current_turn - last_pulse_turn < pulse_frequency`, skip PULSE even if Orchestrator signals it.
4. **Anonymization** — Never include `user_id` in any message sent to participants. Audit this in tests.
5. **Single question rule** — Post-process: count `?` in response. If > 1, log a warning (don't truncate — the prompt should handle it, but log violations).

---

## 12. SIMULATED TEST SESSION

The "Run Full Test Session" button in the developer dashboard should:

1. Create a session with topic "How should our city improve public transportation?"
2. Spawn 3 simulated users (user_sim_1, user_sim_2, user_sim_3)
3. Each simulated user sends 5-8 pre-written messages at 3-second intervals
4. Messages should cover: opinions, hedged ideas (buried), causal reasoning, reactions, disagreements
5. After all messages sent, trigger each phase transition: divergence → exploration → evaluation → mapping
6. Generate final Rapporteur report
7. Display test results in the dashboard: ideas extracted, clusters formed, diversity_score trajectory, Devil events, final report

### Pre-written test messages (minimum set):

```python
SIM_MESSAGES = {
    "user_sim_1": [
        "I think we need more bus routes in the suburbs. The current coverage is terrible.",
        "I don't know if this makes sense, but what if we had on-demand minibuses instead of fixed routes?",
        "That's surprising — I never thought about bike lanes as part of public transport.",
        "We should focus on affordability because most people who need transit can't afford cars.",
        "I wish the city would actually listen to commuters instead of consultants.",
    ],
    "user_sim_2": [
        "The problem is not routes, it's frequency. Buses come every 45 minutes — that's unusable.",
        "Maybe we should look at what cities like Zurich or Singapore did. They invested heavily in rail.",
        "I believe the real issue is land use. We've built sprawl that no transit system can serve efficiently.",
        "Instead of more buses, what if we redesigned zoning to reduce the need for transit?",
        "Too hard to change zoning. That's a 20-year project. We need something now.",
    ],
    "user_sim_3": [
        "What if we made all public transit free? Remove the fare entirely.",
        "The issue is safety. People don't ride buses because they don't feel safe, not because of routes.",
        "I believe autonomous vehicles will replace buses within 10 years. Why invest in old technology?",
        "That worries me — if we wait for autonomous vehicles, we do nothing for a decade.",
        "Rather than choosing one solution, we need a phased approach: quick wins now, infrastructure later.",
    ],
}
```

---

## 13. BUILD ORDER (12 steps — follow strictly)

After each step, verify it works before proceeding. Each step should be a commit-worthy unit.

### Step 1: FastAPI Skeleton + LLM Provider Layer
- `main.py` with FastAPI app, uvicorn startup
- `config.py` with Pydantic Settings (all parameters from §8.1)
- `session_state.py` with all TypedDict classes
- `llm/` directory with all 4 clients (gemini, groq, openrouter, anthropic) and router
- WebSocket endpoint at `/ws/{user_id}`
- Participant chat page at `/chat/{user_id}`
- Admin dashboard skeleton at `/admin/control` (with auth)
- Health check at `/health`
- **Verify:** Server starts, chat page loads, admin page loads with auth, each LLM client can make a test call

### Step 2: Single Conversation Agent (LISTEN mode)
- Implement `agents/conversation.py` with full system prompt from ICD §3.4
- LISTEN mode only: reflective statements, appreciative inquiry
- Parse `[PROFILE_UPDATE]` blocks
- Store conversation history (30-turn sliding window)
- Onboarding disclosure message (ICD §3.3) on first connect
- Uses Gemini Flash via LLM router
- **Verify:** User connects, sees disclosure, can chat, profile updates parse correctly

### Step 3: Idea Extractor
- Implement `agents/idea_extractor.py` exactly as ICD §8
- Download spaCy model at startup: `python -m spacy download en_core_web_sm`
- All marker lists from ICD (OPINION_MARKERS, CAUSAL_MARKERS, REACTION_MARKERS)
- `clean()` function for hedge removal
- **Verify:** Run against 30+ test messages. Log extraction results.

### Step 4: Orchestrator (core classification)
- Implement `agents/orchestrator.py`
- Load sentence-transformers model at startup
- Cosine similarity against existing clusters
- Three-band classification: high (≥0.85) / borderline (0.65-0.85) / low (<0.65)
- LLM call via Groq (Llama 3.3 70B) for cluster label + dimension assessment
- Full CoT prompt from ICD §4.5
- Use `response_format={"type": "json_object"}` on Groq for reliable JSON
- **Verify:** Feed simulated ideas, verify clustering and labels

### Step 5: Orchestrator + diversity tracking
- Add `diversity_score` computation
- Add `stagnation_counter` with phase-aware thresholds
- Add `borderline_log` for admin threshold tuner
- Fire `STAGNATION_SIGNAL` event when threshold hit
- **Verify:** Simulate idea stream, watch diversity_score, trigger stagnation

### Step 6: Bridging Engine
- Implement `agents/bridging.py` exactly as ICD §5.1
- Stance detection with exponential decay
- All three framing modes: EXTEND / CHALLENGE / PROBE
- Orchestrator hint as soft override
- **Verify:** Test all code paths with various stance_history inputs

### Step 7: Multi-user Conversation Agents
- Implement ConnectionManager for multiple WebSocket connections
- Each user gets their own conversation history and profile
- BRIDGE mode: Orchestrator routes idea → Bridging Engine frames → Conv Agent delivers
- REFLECT mode working
- End-to-end: User A says idea → extracted → classified → bridged to User B
- **Verify:** Two browser tabs, ideas circulate between them

### Step 8: Dynamic user scaling + Agent Toggle API
- Scale to MAX_USERS connections
- Add/remove user slots via admin API
- Implement all toggles from §8.3
- Toggles stored in runtime config, checked before each agent call
- **Verify:** Add users via dashboard, toggle Devil off, verify no Devil calls

### Step 9: Devil's Advocate
- Implement `agents/devil.py` with full prompt from ICD §6.3
- Phase-aware trigger logic (ICD §6.1)
- Three disruption levels (ICD §6.2)
- Framework selection: lateral_thinking / blue_ocean / scamper
- Uses OpenRouter free model (Llama 3.1 8B) via LLM router
- Devil idea injected into idea pool as anonymous contribution
- Minority protection check in Orchestrator (ICD §4.3)
- **Verify:** Trigger stagnation, Devil fires, idea circulates

### Step 10: Rapporteur
- Implement `agents/rapporteur.py`
- Live update mode: JSON status every 60s (ICD §7.1) — use `response_mime_type="application/json"` with Gemini
- Session report mode: full prose with all 8 mandatory sections (ICD §7.2)
- Pluralism Analysis section is REQUIRED
- Admin polling endpoint or SSE for live status
- **Verify:** Dashboard shows live status, generate report on test data

### Step 11: Full Developer Control Layer
- Complete the admin dashboard with all sections from §8
- Parameter editor with live hot-reload
- Provider status panel (§8.4) — show which provider each agent is using, quota, latency
- Log viewer with filtering and JSON export
- Session controls (start/pause/reset/phase shift/etc.)
- Admin prompt injection: DEEPEN / PHASE_SHIFT / REFRAME (ICD §4.4)
- **Verify:** Every control works. Change a parameter, see effect on next event.

### Step 12: Final Validation
- Run the simulated test session (§12 above)
- Verify all 6 agents/components work together
- Verify Rapporteur session report has all 8 sections
- Verify zero API costs (check provider dashboards)
- Verify fallback chain works (disable one provider, system continues)
- **Verify:** End-to-end test passes. Dashboard shows full session data.

---

## 14. CRITICAL IMPLEMENTATION NOTES

### Things that agents typically get wrong — prevent these:

1. **Do NOT invent a REST API for participant chat.** Participants use WebSocket ONLY.
2. **Do NOT use Socket.IO.** Use FastAPI's native WebSocket support.
3. **Do NOT create a React/Vue/Next.js frontend.** Participant UI is a single HTML file. Admin UI is HTMX.
4. **Do NOT skip the `[PROFILE_UPDATE]` parsing.** The Conv Agent response contains hidden JSON — you must extract it before sending the visible part to the participant.
5. **Do NOT call sentence-transformers on every incoming message.** Only after Idea Extractor produces an idea.
6. **Do NOT put API keys in code.** Read from environment variables only.
7. **Do NOT use `asyncio.sleep(60)` for Rapporteur polling.** Use a background task with proper cancellation.
8. **The Bridging Engine does NOT call any LLM.** It is pure Python. Zero cost.
9. **The Idea Extractor does NOT call any LLM.** It is spaCy + regex. Zero cost.
10. **Devil's Advocate ideas are injected into the idea pool as if from a participant.** They are NOT sent directly to any user. They go through the normal Orchestrator → Bridge → Conv Agent pipeline.
11. **The `target_mode` field has exactly 3 valid values:** `explore`, `clarify_tensions`, `prioritize`. There is NO `seek_consensus` mode. This was explicitly rejected in v1.4 (ICD §1.2).
12. **spaCy model:** Run `python -m spacy download en_core_web_sm` during setup or startup.
13. **sentence-transformers model:** `all-MiniLM-L6-v2` downloads ~80MB on first load. Pre-download during setup.
14. **Gemini Flash uses `system_instruction`, NOT a system message in chat history.** Do not put the system prompt as the first message — it goes in the model constructor.
15. **Groq supports `response_format={"type": "json_object"}`** — always use this for the Orchestrator and Rapporteur live mode to guarantee valid JSON output.
16. **OpenRouter free models may have occasional cold starts (5-10s).** The Devil only fires 5-8 times per session, so this is acceptable. Do NOT add retry loops shorter than 15s.
17. **All LLM calls MUST go through the `LLMRouter`.** Never call a provider client directly from agent code. This ensures the fallback chain works and all calls are logged/metered.

---

## 15. DEPLOYMENT — Oracle Cloud Free Tier

### Why Oracle (not Railway, not Render, not Fly)

| Platform | Free tier | Problem for CIP |
|----------|-----------|-----------------|
| Railway | $5 credit, then pay | Runs out in 1-2 weeks |
| Render | 750h/month, spins down after 15min | WebSocket drops on spin-down, cold start kills UX |
| Fly.io | 3 shared-cpu VMs | 256MB RAM — not enough for sentence-transformers |
| Vercel/Netlify | Serverless only | No WebSocket, no persistent process |
| **Oracle Cloud** | **4 OCPU ARM, 24GB RAM, always free** | **None — it works perfectly** |

### Setup Script (run once on fresh Ubuntu 22.04 ARM VM)

```bash
#!/bin/bash
# setup_oracle.sh — Run on Oracle Cloud ARM VM

# System packages
sudo apt update && sudo apt install -y python3.11 python3.11-venv python3-pip git nginx certbot

# Create project directory
mkdir -p ~/cip && cd ~/cip

# Python virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install Python dependencies
pip install --upgrade pip
pip install fastapi uvicorn[standard] websockets aiosqlite jinja2 python-multipart pydantic-settings
pip install google-generativeai groq httpx
pip install spacy sentence-transformers scikit-learn numpy

# Download ML models (one-time, cached locally)
python -m spacy download en_core_web_sm
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Set environment variables (edit with your actual keys)
cat >> ~/.bashrc << 'EOF'
export GOOGLE_AI_API_KEY="your-key-here"
export GROQ_API_KEY="your-key-here"
export OPENROUTER_API_KEY="your-key-here"
export ADMIN_PASSWORD="your-password-here"
export DEV_MODE=true
export PORT=8000
EOF
source ~/.bashrc

echo "Setup complete. Run: cd ~/cip && source venv/bin/activate && uvicorn cip.main:app --host 0.0.0.0 --port 8000"
```

### Oracle Cloud Security List

Open these ports in your VCN's security list (Oracle Console → Networking → VCN → Security Lists):
- **TCP 8000** (or 80/443 if using nginx) — ingress from 0.0.0.0/0
- **TCP 22** — SSH (already open by default)

### Optional: Free SSL via Cloudflare

1. Get a free domain from freenom.com or use a subdomain you own
2. Add it to Cloudflare (free plan)
3. Point DNS A record to your Oracle VM's public IP
4. Set SSL mode to "Flexible" (Cloudflare handles HTTPS, talks to your VM on HTTP)
5. Access at `https://your-domain.com` — free SSL, free CDN, free DDoS protection

### Running as a systemd service (optional, for auto-restart)

```ini
# /etc/systemd/system/cip.service
[Unit]
Description=CIP v1.4
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/cip
Environment="PATH=/home/ubuntu/cip/venv/bin"
EnvironmentFile=/home/ubuntu/cip/.env
ExecStart=/home/ubuntu/cip/venv/bin/uvicorn cip.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable cip
sudo systemctl start cip
```

### requirements.txt (updated for $0 stack)
```
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
websockets>=12.0
google-generativeai>=0.5.0
groq>=0.9.0
httpx>=0.27.0
spacy>=3.7.0
sentence-transformers>=2.5.0
scikit-learn>=1.4.0
numpy>=1.26.0
aiosqlite>=0.20.0
jinja2>=3.1.0
python-multipart>=0.0.9
pydantic-settings>=2.2.0
# Optional — uncomment for upgrade to ICD-spec models
# anthropic>=0.25.0
```

---

## 16. SUCCESS CRITERIA

- [ ] All 6 ICD agents/components implemented with exact data contracts
- [ ] Participant sees only pure chat — no system architecture visible
- [ ] Developer dashboard at `/admin/control` provides full runtime control
- [ ] All parameters from §8.1 are editable live
- [ ] All toggles from §8.3 work
- [ ] Provider status panel shows active providers, quota, and latency
- [ ] Log viewer shows all event types with filtering
- [ ] Session can be started, paused, reset, phase-shifted from dashboard
- [ ] Devil can be triggered manually from dashboard
- [ ] Simulated test session runs end-to-end
- [ ] Rapporteur report contains all 8 mandatory sections including Pluralism
- [ ] **Total API cost per session: $0.00** (verified on provider dashboards)
- [ ] Fallback chain works: disable one provider → system continues with next
- [ ] Runs on Oracle Cloud Free Tier ARM VM (4 OCPU, 24GB RAM)
- [ ] Code is typed, clean, and has no hardcoded API keys
- [ ] Upgrading to ICD-spec models requires ONLY changing env vars + `LLM_PROVIDER_*` flags

---

## 17. COST SUMMARY

| Component | Provider | Cost |
|-----------|----------|------|
| Hosting | Oracle Cloud Free Tier | **$0.00/month** |
| Conversation Agent (180 calls/session) | Google Gemini Flash free | **$0.00** |
| Rapporteur live (120 calls/session) | Google Gemini Flash free | **$0.00** |
| Rapporteur report (1 call/session) | Google Gemini Flash free | **$0.00** |
| Orchestrator (120 calls/session) | Groq free tier | **$0.00** |
| Devil's Advocate (8 calls/session) | OpenRouter free models | **$0.00** |
| Bridging Engine | Local Python | **$0.00** |
| Idea Extractor | Local spaCy | **$0.00** |
| Similarity search | Local sentence-transformers | **$0.00** |
| SSL/Domain (optional) | Cloudflare free | **$0.00** |
| **TOTAL** | | **$0.00/month** |

---

**This prompt + the attached ICD PDF together form the complete specification. Build exactly this. Start at Step 1.**
