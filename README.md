# CIP v1.4 - Collective Intelligence Platform

A collaborative discussion platform using multiple AI agents to facilitate group conversations.

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

### 2. Configure API Keys

Copy `.env.example` to `.env` and add your API keys:

**Option A: ZeroCost (Free)**
```env
GOOGLE_AI_API_KEY=your_google_key
GROQ_API_KEY=your_groq_key
OPENROUTER_API_KEY=your_openrouter_key
```

**Option B: Enhanced (Paid)**
```env
ANTHROPIC_API_KEY=your_anthropic_key
OPENROUTER_API_KEY=your_openrouter_key
```

### 3. Run the Server

```bash
uvicorn cip.main:app --reload
```

### 4. Access the Application

- **Participant Chat:** http://localhost:8000/chat/user1
- **Admin Dashboard:** http://localhost:8000/admin/control
  - Username: `admin`
  - Password: `cip-pilot-2024` (or set via `ADMIN_PASSWORD`)

## Project Structure

```
cip/
|-- main.py              # FastAPI app, WebSocket, routes
|-- config.py            # All parameters and toggles
|-- session_state.py     # TypedDict classes
|-- db.py                # SQLite event logging
|-- llm_clients.py       # LLM API wrappers (MISSING - needs creation)
|-- agents/
|   |-- conversation.py  # Conversation Agent
|   |-- orchestrator.py  # Idea classification
|   |-- devil.py         # Devil's Advocate
|   |-- rapporteur.py    # Live status & reports
|   |-- bridging.py      # Cross-user idea circulation
|   |-- idea_extractor.py # spaCy-based extraction
|-- websocket/
|   |-- manager.py       # ConnectionManager
|   |-- protocol.py      # Message types (MISSING)
|   |-- handlers.py      # WS routing (MISSING)
|-- admin/
|   |-- routes.py        # Admin API
|   |-- auth.py          # HTTP Basic Auth
|-- templates/
|   |-- admin/control.html
|   |-- participant/chat.html
```

## Missing Files (To Complete)

| File | Purpose |
|------|---------|
| `cip/llm_clients.py` | Centralized LLM wrappers with retry logic |
| `cip/websocket/protocol.py` | Message type definitions |
| `cip/websocket/handlers.py` | WS message routing |
| `cip/admin/templates/logs.html` | Log viewer partial |
| `cip/admin/templates/params.html` | Parameter editor partial |
| `cip/tests/` | Unit tests |

## Configuration

Key parameters in `config.py`:
- `similarity_threshold_high` (0.85)
- `similarity_threshold_low` (0.65)
- `stagnation_n_divergence` (5)
- `max_response_words` (120)
- `max_users` (6)

Agent toggles:
- `toggle_devil_advocate` - Enable Devil's Advocate
- `toggle_minority_protection` - Enable minority protection
- `toggle_bridging_engine` - Enable idea cross-circulation
- `toggle_idea_extraction` - Enable idea extraction
- `toggle_rapporteur_live` - Enable live status updates

## Deployment

### Docker
```bash
docker build -t cip .
docker run -p 8000:8000 --env-file .env cip
```

### Railway
```bash
railway init
railway deploy
```

## API Keys

Get free API keys:
- **Google AI:** https://aistudio.google.com/app/apikey
- **Groq:** https://console.groq.com/keys
- **OpenRouter:** https://openrouter.ai/keys
- **Anthropic:** https://console.anthropic.com/
