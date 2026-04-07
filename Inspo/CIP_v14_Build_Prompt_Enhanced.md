# CIP v1.4 — Complete Build Prompt (Enhanced Edition)

> **Context for the AI agent:** This prompt defines the full implementation of a Collective Intelligence Platform.
> The attached PDF (CIP_v14_Agent_Specification.pdf) is the authoritative ICD — every TypedDict field,
> every system prompt template string, every behavioural rule, and every data contract in that document
> is mandatory. This prompt adds what the ICD deliberately left unspecified: project structure, WebSocket
> protocol, participant UI, developer control layer, deployment config, and error handling.

---

## 1. PROJECT OBJECTIVE

Build the Collective Intelligence Platform (CIP) v1.4 as a single FastAPI application with:
- **Participant layer:** Pure WebSocket chat (the ONLY thing participants see)
- **Admin layer:** Rapporteur live status + Admin prompt injection (as defined in ICD §4.4)
- **Developer control layer:** Full runtime parameter editor, agent toggle panel, log viewer, session controls (NEW — not in ICD)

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
| LLM (Conv Agent) | Anthropic API direct — `claude-haiku-3-5` | Via `anthropic` Python SDK |
| LLM (Rapporteur) | Anthropic API direct — `claude-haiku-3-5` | Same SDK |
| LLM (Orchestrator) | OpenRouter — `deepseek/deepseek-chat` | Via `httpx` to OpenRouter API |
| LLM (Devil) | OpenRouter — `x-ai/grok-2` | Via `httpx` to OpenRouter API |
| Admin UI | Jinja2 templates + HTMX + vanilla JS | Served by FastAPI, NO React/Vue/etc |
| Participant UI | Single HTML page with vanilla JS WebSocket | Minimal chat interface |
| Deployment | Railway (or any Docker host) | Procfile + Dockerfile provided |

---

## 3. ENVIRONMENT VARIABLES

```env
# Required
ANTHROPIC_API_KEY=sk-ant-...          # For Conversation Agent + Rapporteur
OPENROUTER_API_KEY=sk-or-...          # For Orchestrator + Devil's Advocate

# Optional (defaults shown)
MAX_USERS=6                            # 2-6, configurable at runtime via dashboard
DEV_MODE=true                          # Enables /admin/control routes
ADMIN_PASSWORD=cip-pilot-2024          # Protects /admin/* routes (HTTP Basic Auth)
PORT=8000                              # Railway sets this automatically
LOG_LEVEL=INFO
```

**Startup checks:** If `ANTHROPIC_API_KEY` or `OPENROUTER_API_KEY` is missing, log a clear error and exit. Do NOT start with placeholder keys.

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
├── llm_clients.py             # Anthropic + OpenRouter HTTP wrappers with retry
├── requirements.txt
├── Procfile                   # web: uvicorn cip.main:app --host 0.0.0.0 --port $PORT
├── Dockerfile
├── railway.toml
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

### 8.4 Full Log Viewer

- Real-time display (HTMX polling every 2s or SSE)
- Tabs/filters: `event_log`, `reaction_log`, `stance_history`, `borderline_log`, `orchestrator_decisions`, `devil_injections`, `profile_updates`
- Filter by: event_type, user_id, phase, time range
- Each log entry shows timestamp, type, and full payload
- "Export as JSON" button per log type and for full session

### 8.5 Session Controls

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

### Anthropic (Conversation Agent + Rapporteur)
```python
# Use official anthropic SDK
import anthropic
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env

# Retry: 1 retry with 2s backoff. On second failure, return fallback:
# Conv Agent fallback: "I'm gathering my thoughts — give me a moment."
# Rapporteur fallback: {"status": "error", "alert": "Rapporteur unavailable"}
```

### OpenRouter (Orchestrator + Devil's Advocate)
```python
# Use httpx directly
import httpx

async def call_openrouter(model: str, messages: list, max_tokens: int, temperature: float) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
            timeout=30.0,
        )
    # Parse response.json()["choices"][0]["message"]["content"]
    
# Orchestrator fallback on failure: skip classification, log error, continue
# Devil fallback on failure: skip disruption this cycle, log error
```

---

## 10. SYSTEM PROMPTS

Copy the system prompts from the ICD **verbatim** as template strings:
- **Conversation Agent:** ICD §3.4 (full text, all `{{PLACEHOLDER}}` variables)
- **Orchestrator:** ICD §4.5 (full CoT prompt with all 5 steps)
- **Devil's Advocate:** ICD §6.3 (full text with framework guidance)
- **Rapporteur Live:** ICD §7.1
- **Rapporteur Report:** ICD §7.2

**Do NOT paraphrase, shorten, or "improve" these prompts.** They are the ICD contract.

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

### Step 1: FastAPI Skeleton
- `main.py` with FastAPI app, uvicorn startup
- `config.py` with Pydantic Settings (all parameters from §8.1)
- `session_state.py` with all TypedDict classes
- WebSocket endpoint at `/ws/{user_id}`
- Participant chat page at `/chat/{user_id}`
- Admin dashboard skeleton at `/admin/control` (with auth)
- Health check at `/health`
- **Verify:** Server starts, chat page loads, admin page loads with auth

### Step 2: Single Conversation Agent (LISTEN mode)
- Implement `agents/conversation.py` with full system prompt from ICD §3.4
- LISTEN mode only: reflective statements, appreciative inquiry
- Parse `[PROFILE_UPDATE]` blocks
- Store conversation history (30-turn sliding window)
- Onboarding disclosure message (ICD §3.3) on first connect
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
- LLM call to DeepSeek for cluster label + dimension assessment
- Full CoT prompt from ICD §4.5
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
- Devil idea injected into idea pool as anonymous contribution
- Minority protection check in Orchestrator (ICD §4.3)
- **Verify:** Trigger stagnation, Devil fires, idea circulates

### Step 10: Rapporteur
- Implement `agents/rapporteur.py`
- Live update mode: JSON status every 60s (ICD §7.1)
- Session report mode: full prose with all 8 mandatory sections (ICD §7.2)
- Pluralism Analysis section is REQUIRED
- Admin polling endpoint or SSE for live status
- **Verify:** Dashboard shows live status, generate report on test data

### Step 11: Full Developer Control Layer
- Complete the admin dashboard with all sections from §8
- Parameter editor with live hot-reload
- Log viewer with filtering and JSON export
- Session controls (start/pause/reset/phase shift/etc.)
- Admin prompt injection: DEEPEN / PHASE_SHIFT / REFRAME (ICD §4.4)
- **Verify:** Every control works. Change a parameter, see effect on next event.

### Step 12: Final Validation
- Run the simulated test session (§12 above)
- Verify all 6 agents/components work together
- Verify Rapporteur session report has all 8 sections
- Verify cost stays reasonable (~$0.38 per 2hr session)
- Verify Railway deployment works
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
12. **spaCy model:** Run `python -m spacy download en_core_web_sm` during Docker build or startup.
13. **sentence-transformers model:** `all-MiniLM-L6-v2` downloads ~80MB on first load. Cache it in the Docker image.

---

## 15. DEPLOYMENT

### Procfile
```
web: uvicorn cip.main:app --host 0.0.0.0 --port ${PORT:-8000}
```

### Dockerfile
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -m spacy download en_core_web_sm
# Pre-download sentence-transformers model
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
COPY . .
CMD ["uvicorn", "cip.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### requirements.txt
```
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
websockets>=12.0
anthropic>=0.25.0
httpx>=0.27.0
spacy>=3.7.0
sentence-transformers>=2.5.0
scikit-learn>=1.4.0
numpy>=1.26.0
aiosqlite>=0.20.0
jinja2>=3.1.0
python-multipart>=0.0.9
pydantic-settings>=2.2.0
```

### railway.toml
```toml
[build]
builder = "dockerfile"

[deploy]
startCommand = "uvicorn cip.main:app --host 0.0.0.0 --port $PORT"
healthcheckPath = "/health"
restartPolicyType = "on_failure"
```

---

## 16. SUCCESS CRITERIA

- [ ] All 6 ICD agents/components implemented with exact data contracts
- [ ] Participant sees only pure chat — no system architecture visible
- [ ] Developer dashboard at `/admin/control` provides full runtime control
- [ ] All parameters from §8.1 are editable live
- [ ] All toggles from §8.3 work
- [ ] Log viewer shows all event types with filtering
- [ ] Session can be started, paused, reset, phase-shifted from dashboard
- [ ] Devil can be triggered manually from dashboard
- [ ] Simulated test session runs end-to-end
- [ ] Rapporteur report contains all 8 mandatory sections including Pluralism
- [ ] Cost per 2-hour demo session ≈ $0.38
- [ ] Deploys to Railway with one push
- [ ] Code is typed, clean, and has no hardcoded API keys

---

**This prompt + the attached ICD PDF together form the complete specification. Build exactly this. Start at Step 1.**
