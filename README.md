# SIP-WebRTC AI Voice Agent Platform

Production-grade AI Voice Agent integrating Asterisk SIP, FastAPI, **Groq** (LLM + Whisper STT), and **Edge TTS** (free).

## Free Stack ($0)

| Component | Service |
|-----------|---------|
| LLM | Groq — `llama-3.3-70b-versatile` |
| STT | Groq Whisper API — `whisper-large-v3` |
| TTS | Microsoft Edge TTS (no API key) |
| Sessions | Redis |
| Call logs | PostgreSQL |

## Quick Start

```bash
cp .env.example .env
# Set GROQ_API_KEY in .env

docker compose up -d --build
docker compose exec backend alembic upgrade head
```

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000/docs
- **Via Nginx**: http://localhost
- **Prometheus**: http://localhost:9090
- **Grafana**: http://localhost:3001 (admin / admin)
- **Asterisk SIP**: port 5060 (softphone user: `softphone1` / `secret123`)

## SIP Softphone Test

1. Register Zoiper/Linphone to `localhost:5060`
2. Dial extension **100** → AI voice agent

## Architecture

```
SIP Phone / Browser (WebRTC)
        ↓
    Asterisk (ARI Stasis)
        ↓ RTP (ulaw)
    FastAPI Backend
        ↓
  Groq Whisper → Groq LLM → Edge TTS
        ↓
  Redis (sessions) + PostgreSQL (logs)
```

## Environment

See `.env.example` for all variables. Required:

- `GROQ_API_KEY` — from [console.groq.com](https://console.groq.com)
