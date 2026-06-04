# SIP-WebRTC AI Voice Agent Platform

Production-oriented **real-time AI voice agent** that answers phone calls over **SIP (Asterisk)** and **browser WebSocket audio**. Speech is transcribed with **Groq Whisper**, reasoning uses **Groq LLM** via **LangChain/LangGraph**, and replies are spoken with **Microsoft Edge TTS** (free, no API key).

Use this document to onboard developers or AI assistants (e.g. Claude) to what exists in the repo today, how components connect, and what is still a stub.

---

## Table of Contents

1. [Project Summary](#project-summary)
2. [What Is Implemented (Feature Checklist)](#what-is-implemented-feature-checklist)
3. [What Is Not Implemented Yet](#what-is-not-implemented-yet)
4. [Architecture](#architecture)
5. [Voice Pipeline (End-to-End)](#voice-pipeline-end-to-end)
6. [Repository Structure](#repository-structure)
7. [Tech Stack](#tech-stack)
8. [Services & Ports](#services--ports)
9. [API Reference](#api-reference)
10. [WebSocket Protocol (Browser)](#websocket-protocol-browser)
11. [SIP / Asterisk Setup](#sip--asterisk-setup)
12. [AI Agent & Tools](#ai-agent--tools)
13. [Database Schema](#database-schema)
14. [Observability](#observability)
15. [Infrastructure (Docker, K8s)](#infrastructure-docker-k8s)
16. [Configuration](#configuration)
17. [Quick Start](#quick-start)
18. [Testing](#testing)
19. [Troubleshooting](#troubleshooting)
20. [Free Stack ($0 for AI APIs)](#free-stack-0-for-ai-apis)

---

## Project Summary

| Goal | Status |
|------|--------|
| Inbound SIP call → live AI conversation | **Done** (extension 100, ARI Stasis) |
| Browser “Start Call” without softphone | **Done** (mic → WebSocket → same agent) |
| Full-duplex turn-taking with barge-in (SIP path) | **Done** |
| Half-duplex browser path (no echo during TTS) | **Done** |
| Call history + transcripts in UI | **Done** |
| Persist calls/transcripts in PostgreSQL | **Done** |
| Session/RTP port allocation in Redis | **Done** |
| Prometheus + Grafana dashboards | **Done** |
| In-browser SIP.js softphone | **Not done** (placeholder file) |
| Production `docker-compose.prod.yml` | **Stub only** |

---

## What Is Implemented (Feature Checklist)

### Telephony (Asterisk + ARI)

- [x] **Dockerized Asterisk** with PJSIP, RTP, ARI, dialplan
- [x] **Stasis application** (`asterisk/scripts/stasis_app.py`) — ARI WebSocket client
- [x] On inbound call: reserve backend RTP port, create mixing bridge, answer channel
- [x] **Snoop channel** on caller (fixes inbound mic RTP to backend on Docker setups)
- [x] **External media channel** (ulaw RTP) bridged to FastAPI `RTPServer`
- [x] Report Asterisk RTP return address to backend via `POST /calls/{id}/media-target`
- [x] Cleanup on hangup: delete external/snoop/bridge, notify backend `call_ended`
- [x] Dialplan extension **100** → AI agent; extension **200** → Milliwatt audio test tone
- [x] Softphone account **softphone1** / **secret123** (PJSIP)
- [x] Configurable `ASTERISK_EXTERNAL_IP` for NAT/local audio

### Backend (FastAPI)

- [x] **CallService** — SIP pipeline: RTP in → VAD/utterance → STT → LLM → TTS → RTP out
- [x] **WebSocket audio handler** — same STT/LLM/TTS pipeline for browser clients
- [x] **Groq Whisper** STT (`whisper-large-v3`) on complete utterances (16 kHz PCM WAV)
- [x] **Groq LLM** agent (`llama-3.3-70b-versatile`) via LangChain `create_agent` + LangGraph `MemorySaver` (per `session_id` thread)
- [x] **Edge TTS** → MP3 → 8 kHz mono PCM → ulaw for RTP; PCM for WebSocket clients
- [x] **UtteranceCollector** — end-of-speech detection (silence ~1200 ms, min speech ~300 ms)
- [x] **VAD** (energy-based) for speech/silence segmentation
- [x] **TurnController** — listening / processing / speaking states; barge-in on SIP path
- [x] **RTP server** — receives ulaw, converts to PCM for STT; sends TTS ulaw back
- [x] Greeting on connect: short beep + “Hello! How can I help you?” (SIP); same phrase over WS (browser)
- [x] RTP keepalive / symmetric RTP helpers for Asterisk
- [x] Duplicate utterance suppression (same text twice in a row)
- [x] Agent response sanitization (strip leaked `<function>` XML from model)
- [x] **REST**: start SIP call, web session, media target, call events, list/get calls
- [x] **PostgreSQL** models: `calls`, `transcripts`, `events`; Alembic migration `001_initial_schema`
- [x] **Redis** session storage + monotonic RTP port allocation (base port 20000)
- [x] **Prometheus** metrics: calls started/ended (by source), latency histograms (defined; wiring partial)
- [x] **structlog** logging
- [x] CORS-enabled FastAPI app with lifespan DB init
- [x] Health `/api/v1/health` and metrics `/api/v1/metrics`

### LangChain agent tools (demo / CRM-style)

- [x] `get_current_time`
- [x] `lookup_account(phone_number)` — mock customer lookup
- [x] `create_support_ticket(issue)` — mock ticket ID

### Frontend (React + Vite + TypeScript)

- [x] **CallPanel** — Start Call / End Call
- [x] **useWebRTC** — `getUserMedia` + `ScriptProcessor` capture, 16 kHz PCM chunks, mic level meter, echo-safe silent sink (no speaker loopback)
- [x] **useWebSocket** — `/ws/audio/{session_id}`, transcript feed, agent PCM playback via WAV blob + `HTMLAudioElement`, autoplay unlock (`initAgentAudio`)
- [x] **AgentStatus** — thinking / speaking / connected / WS / mic level
- [x] **TranscriptFeed** — live user/agent text
- [x] **CallHistory** — fetches past calls from API
- [x] Zustand `callStore` (available for state; panel uses local hooks primarily)

### DevOps & ops

- [x] **docker-compose.yml** — asterisk, backend, frontend, postgres, redis, coturn, nginx, prometheus, grafana
- [x] **Kubernetes manifests** under `infra/k8s/` (namespace, deployments, statefulsets, ingress, configmap)
- [x] **Grafana** dashboard provisioning + `voice-agent.json`
- [x] **Prometheus** scrape config
- [x] **coturn** TURN/STUN for WebRTC NAT (configured; browser path currently uses direct WS audio, not full WebRTC peer)
- [x] **nginx** reverse proxy on port 80
- [x] Scripts: `scripts/setup.sh`, `scripts/seed_db.py`, `scripts/load_test.py`, `scripts/fix-windows-rtp.ps1` (Windows firewall for SIP/RTP)

### Tests

- [x] `backend/tests/test_pipeline.py` — health, metrics, web session, Whisper/TTS mocks, RTP parse, agent mock

---

## What Is Not Implemented Yet

| Item | Location / notes |
|------|------------------|
| Browser SIP.js client | `frontend/src/services/sipClient.ts` — placeholder only |
| Redis-backed LangChain memory in agent | `memory.py` exists but **not wired**; agent uses in-process `MemorySaver` |
| Full WebRTC peer connection to Asterisk | Hook is named `useWebRTC` but implements **Web Audio capture + WebSocket**, not RTCPeerConnection |
| Production compose overrides | `docker-compose.prod.yml` — TODO stub |
| Prometheus `@timed` decorators on pipeline stages | Metrics defined; not all stages instrumented |
| TLS / cert-manager in local compose | K8s ingress templates exist; local dev is HTTP |
| GPU/local Whisper | Cloud Groq only |
| Authentication / multi-tenant | Open API in dev |

---

## Architecture

```
┌─────────────────┐     SIP/RTP (ulaw)      ┌──────────────────┐
│ Zoiper/Linphone │ ───────────────────────►│    Asterisk      │
│  localhost:5060 │                         │  ARI + Stasis    │
└─────────────────┘                         └────────┬─────────┘
                                                     │ HTTP/WS ARI
                                                     ▼
┌─────────────────┐     PCM over WebSocket    ┌──────────────────┐
│  React Browser  │ ───────────────────────►│  FastAPI Backend │
│  (port 3000)    │                         │  CallService / WS│
└─────────────────┘                         └────────┬─────────┘
                                                     │
                     ┌───────────────────────────────┼───────────────────────────────┐
                     ▼                               ▼                               ▼
              Groq Whisper STT                 Groq LLM Agent                  Edge TTS
              (whisper-large-v3)          (llama-3.3-70b-versatile)         (en-US-AriaNeural)
                     │                               │                               │
                     └───────────────────────────────┴───────────────────────────────┘
                                                     │
                     ┌───────────────────────────────┴───────────────────────────────┐
                     ▼                                                               ▼
              Redis (sessions, RTP ports)                              PostgreSQL (calls, transcripts)
```

### SIP call flow (simplified)

1. Caller dials **100** → dialplan `Answer()` → `Stasis(ai_voice_agent)`.
2. `stasis_app.py` receives `StasisStart` → `POST /api/v1/calls/start` → gets `session_id` + `rtp_port`.
3. Creates bridge, snoop channel, external media to `backend_ip:rtp_port`.
4. Backend sets RTP send target from Asterisk `UNICASTRTP_LOCAL_*` vars.
5. `CallService` plays greeting, listens for utterances, runs pipeline, sends ulaw RTP back.
6. On hangup → `POST /api/v1/calls/event` with `call_ended` → stops service, ends DB row, clears Redis.

### Browser call flow

1. User clicks **Start Call** → `initAgentAudio()` → mic starts → `POST /api/v1/calls/web-session`.
2. WebSocket connects to `ws://.../ws/audio/{session_id}`.
3. PCM chunks streamed as binary; JSON events for transcripts and agent audio.
4. Transcripts saved to PostgreSQL on each turn.

---

## Voice Pipeline (End-to-End)

| Stage | SIP (`CallService`) | Browser (`websocket.py`) |
|-------|---------------------|---------------------------|
| Input | RTP ulaw → PCM | 16 kHz PCM binary frames |
| Segmentation | `UtteranceCollector` + VAD | Same |
| STT | `WhisperEngine.transcribe_pcm` | Same |
| LLM | `run_agent(session_id, text)` | Same |
| TTS | `synthesize` → ulaw → RTP | `synthesize` → ulaw → PCM → WS bytes |
| Turn control | `TurnController` + **barge-in** while speaking | Busy gate; no mic during agent playback (frontend `agentBusyRef`) |
| Greeting | Beep + TTS after media target | TTS + JSON `agent_response` |

**Barge-in (SIP only):** If user speaks ≥500 ms while agent is speaking, `TurnController.interrupt()` stops TTS playback state and listening resumes.

---

## Repository Structure

```
sip-ai-voice-agent/
├── asterisk/                 # Asterisk Docker image + configs + Stasis ARI app
│   ├── Dockerfile
│   ├── etc/asterisk/         # pjsip.conf, extensions.conf, ari.conf, rtp.conf, ...
│   └── scripts/
│       ├── stasis_app.py     # ARI WebSocket bridge orchestration
│       └── entrypoint.sh
├── backend/
│   └── app/
│       ├── main.py           # FastAPI app entry
│       ├── config.py         # Pydantic settings from .env
│       ├── api/routes/       # health, calls, websocket
│       ├── core/
│       │   ├── agent/        # voice_agent, tools, prompts, memory (unused)
│       │   ├── stt/          # whisper_engine, vad, utterance_collector
│       │   ├── tts/          # synthesizer (edge-tts), audio_utils
│       │   └── rtp/          # rtp_server, rtp_sender
│       ├── services/         # call_service, session_service, turn_controller, event_bus
│       ├── db/               # models, crud, migrations
│       └── utils/            # logger, metrics
├── frontend/
│   └── src/
│       ├── components/       # CallPanel, CallHistory, TranscriptFeed, AgentStatus
│       ├── hooks/            # useWebRTC, useWebSocket, useCallSession
│       └── services/         # apiClient, sipClient (stub)
├── infra/
│   ├── k8s/                  # Kubernetes manifests
│   ├── grafana/              # Dashboards + provisioning
│   └── prometheus/           # prometheus.yml
├── nginx/                    # Reverse proxy + coturn config
├── scripts/                  # setup, seed, load_test, Windows RTP firewall
├── docker-compose.yml
├── docker-compose.prod.yml   # stub
├── .env.example
└── README.md                 # this file
```

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| Telephony | Asterisk 20+, PJSIP, ARI Stasis, externalMedia RTP |
| API | FastAPI, Uvicorn, WebSockets |
| AI — LLM | Groq API, LangChain 0.3+, LangGraph checkpointer |
| AI — STT | Groq Whisper API |
| AI — TTS | edge-tts + pydub |
| Data | PostgreSQL 16 (async SQLAlchemy), Redis 7 |
| Frontend | React 18, TypeScript, Vite 5, Axios, Zustand |
| Observability | Prometheus, Grafana, structlog |
| Containers | Docker Compose; K8s YAML for production-style deploy |

---

## Services & Ports

| Service | Port(s) | Purpose |
|---------|---------|---------|
| Frontend | 3000 | React UI |
| Backend | 8000 (HTTP), 20000–20100/udp (RTP) | API + SIP media |
| Asterisk | 5060 (SIP), 8088 (ARI), 10000–10100/udp (RTP) | Telephony |
| PostgreSQL | 5432 (internal) | Persistence |
| Redis | 6379 (internal) | Sessions |
| coturn | 3478, 5349 | STUN/TURN |
| nginx | 80 | Unified entry |
| Prometheus | 9090 | Metrics |
| Grafana | 3001 | Dashboards (admin/admin) |

---

## API Reference

Base URL: `http://localhost:8000` (or via nginx `http://localhost`)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/health` | Liveness |
| GET | `/api/v1/metrics` | Prometheus text exposition |
| POST | `/api/v1/calls/start` | Start SIP call session (body: `channel_id`, `caller_id`, `bridge_id`) → `{ session_id, rtp_port }` |
| POST | `/api/v1/calls/{session_id}/media-target` | Set Asterisk RTP host/port for outbound audio |
| POST | `/api/v1/calls/web-session` | Create browser session → `{ session_id }` |
| POST | `/api/v1/calls/event` | Lifecycle events (`call_ended`, etc.) |
| GET | `/api/v1/calls/` | List calls |
| GET | `/api/v1/calls/{session_id}` | Get one call |
| WS | `/ws/audio/{session_id}` | Binary PCM in; JSON + binary PCM out |

OpenAPI docs: `http://localhost:8000/docs`

---

## WebSocket Protocol (Browser)

**Connect:** `ws://localhost:8000/ws/audio/{session_id}`

**Client → server**

- Binary: PCM16 mono **16 kHz** little-endian chunks
- JSON: `{ "type": "ping" }` → `{ "type": "pong" }`

**Server → client**

| type | Payload |
|------|---------|
| `transcript` | `{ "text": "user speech" }` |
| `agent_response` | `{ "text": "agent reply" }` |
| `agent_speaking` | `{ "duration_ms": N }` |
| `agent_done` | (playback window ended) |
| (binary) | PCM16 8 kHz agent audio after TTS |

Mic upload is suppressed on the client while `agentBusyRef` is true to avoid speaker echo canceling agent audio.

---

## SIP / Asterisk Setup

### Softphone registration

| Field | Value |
|-------|-------|
| Server | `localhost` (or LAN IP) |
| Port | 5060 |
| User | `softphone1` |
| Password | `secret123` |
| Dial AI | **100** |
| Audio test tone | **200** |

### Important env vars

- `ASTERISK_EXTERNAL_IP` — IP the phone uses to reach Asterisk (use LAN IP if audio is one-way on Windows Docker).
- `STASIS_APP_NAME=ai_voice_agent` — must match dialplan `Stasis(...)`.

### Windows RTP

If Zoiper has no audio, run **as Administrator**:

```powershell
cd scripts
.\fix-windows-rtp.ps1
```

---

## AI Agent & Tools

- **System prompt:** Concise phone-style assistant (`backend/app/core/agent/prompts.py`).
- **Runtime:** `create_agent` + Groq chat model; conversation keyed by `session_id` in LangGraph `MemorySaver` (in-process, survives for process lifetime).
- **Tools:** time lookup, mock account lookup, mock support ticket — see `backend/app/core/agent/tools.py`.

To extend: add `@tool` functions and register in `get_agent_tools()`.

---

## Database Schema

**calls**

- `id` (UUID string), `channel_id`, `caller_id`, `status` (active/completed/failed), `started_at`, `ended_at`, `duration_s`

**transcripts**

- `call_id`, `speaker` (`user` | `agent`), `text`, `timestamp`

**events**

- Optional audit rows: `call_id`, `event_type`, `payload`

Migrations: `backend/app/db/migrations/versions/001_initial_schema.py` — run `alembic upgrade head` inside backend container.

---

## Observability

- **Logs:** structlog JSON-friendly logging (`app/utils/logger.py`).
- **Metrics:** `voice_agent_calls_started_total{source="sip|web"}`, `voice_agent_calls_ended_total`, STT/Agent/TTS latency histograms, pipeline error counter.
- **Grafana:** pre-provisioned datasource + `infra/grafana/dashboards/voice-agent.json`.

---

## Infrastructure (Docker, K8s)

### Docker Compose (dev)

```bash
cp .env.example .env
# Set GROQ_API_KEY

docker compose up -d --build
docker compose exec backend alembic upgrade head
```

### Kubernetes (`infra/k8s/`)

Manifests for namespace, backend/frontend/asterisk deployments, Postgres/Redis statefulsets, configmap, ingress — intended for cluster deploy; align env/secrets with `.env.example`.

### Nginx

Routes frontend and proxies API; coturn config mounted for TURN credentials in `.env`.

---

## Configuration

Copy `.env.example` → `.env`. **Required for AI:**

```env
GROQ_API_KEY=gsk_...
```

| Variable | Default | Role |
|----------|---------|------|
| `LLM_MODEL` | `llama-3.3-70b-versatile` | Groq chat |
| `WHISPER_MODEL` | `whisper-large-v3` | Groq STT |
| `TTS_PROVIDER` | `edge` | TTS backend |
| `EDGE_TTS_VOICE` | `en-US-AriaNeural` | Voice |
| `DATABASE_URL` | postgres async URL | SQLAlchemy |
| `REDIS_URL` | `redis://redis:6379/0` | Sessions |
| `VITE_API_URL` / `VITE_WS_URL` | localhost:8000 | Frontend |

See `.env.example` for Asterisk ARI, TURN, and RTP ranges.

---

## Quick Start

```bash
cp .env.example .env
# Edit GROQ_API_KEY and optionally ASTERISK_EXTERNAL_IP

docker compose up -d --build
docker compose exec backend alembic upgrade head
```

| URL | Description |
|-----|-------------|
| http://localhost:3000 | Web UI — **Start Call** |
| http://localhost:8000/docs | Swagger |
| http://localhost | Nginx (frontend + API) |
| http://localhost:9090 | Prometheus |
| http://localhost:3001 | Grafana (`admin` / `admin`) |

**SIP test:** Register softphone → dial **100**.

---

## Testing

```bash
cd backend
pytest tests/test_pipeline.py -v
```

Covers health, metrics, web session creation, mocked STT/TTS/agent, RTP packet parsing.

---

## Troubleshooting

| Symptom | Likely cause | Action |
|---------|--------------|--------|
| No audio on SIP | NAT / Docker RTP | Set `ASTERISK_EXTERNAL_IP` to host LAN IP; run `fix-windows-rtp.ps1` on Windows |
| One-way audio | Symmetric RTP not established | Check backend logs for inbound RTP packet count |
| Browser no agent voice | Autoplay policy | Click **Start Call** (triggers `initAgentAudio`) |
| Agent cuts off mid-sentence (browser) | Mic echo | Ensure mic is muted client-side during playback (`agentBusyRef`) |
| `GROQ_API_KEY` errors | Missing key | Set in `.env` and restart backend |

---

## Free Stack ($0 for AI APIs)

| Component | Service |
|-----------|---------|
| LLM | Groq — `llama-3.3-70b-versatile` |
| STT | Groq Whisper — `whisper-large-v3` |
| TTS | Microsoft Edge TTS (no API key) |
| Sessions | Redis |
| Call logs | PostgreSQL |

Groq free tier limits apply; Edge TTS is unofficial Microsoft endpoint — fine for dev, evaluate compliance for production.

---

## For AI Assistants (Claude / Cursor)

When modifying this project:

1. **Two media paths** share logic but different transports: `CallService` (RTP/ulaw) vs `websocket.py` (PCM/WS). Keep behavior in sync when changing turn-taking or greeting.
2. **Stasis app** owns Asterisk bridging; backend must not assume RTP target until `media-target` is posted.
3. **Do not** route browser mic to speakers — echo breaks TTS (documented in `useWebRTC.ts`).
4. **Agent memory** is per `session_id` via LangGraph checkpointer, not `memory.py` Redis helper (yet).
5. **Tests** mock Groq/TTS; integration tests need API keys or VCR-style mocks.

Primary entrypoints:

- SIP pipeline: `backend/app/services/call_service.py`
- Browser pipeline: `backend/app/api/routes/websocket.py`
- Asterisk: `asterisk/scripts/stasis_app.py`
- UI: `frontend/src/components/CallPanel.tsx`

---

## License

Add your license here if open-sourcing.
