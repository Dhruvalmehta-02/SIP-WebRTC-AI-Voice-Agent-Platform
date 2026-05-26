"""WebSocket endpoint for React WebRTC browser clients."""
import asyncio
import json
import logging
import re

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.agent.voice_agent import run_agent
from app.core.stt.utterance_collector import UtteranceCollector
from app.core.stt.whisper_engine import WhisperEngine
from app.core.tts.synthesizer import synthesize
from app.db import crud
from app.db.database import AsyncSessionLocal
from app.services.turn_controller import TurnController

router = APIRouter()
log = logging.getLogger(__name__)

try:
    import audioop
except ImportError:
    import audioop_lts as audioop  # type: ignore

# Speaker echo previously triggered false barge-in and killed TTS playback.

def _sanitize_agent_text(text: str) -> str:
    text = re.sub(r"<function[^>]*>.*?</function>", "", text, flags=re.DOTALL)
    text = re.sub(r"<function=\w+>\{.*?\}", "", text)
    return text.strip()


@router.websocket("/audio/{session_id}")
async def audio_ws(websocket: WebSocket, session_id: str):
    await websocket.accept()
    log.info("[WS] Client connected: %s", session_id)

    whisper = WhisperEngine()
    turn = TurnController()
    collector = UtteranceCollector(silence_ms=1200, min_speech_ms=300)
    last_user_text = ""
    handle_lock = asyncio.Lock()
    chunks_received = 0

    async def save_transcript(speaker: str, text: str):
        async with AsyncSessionLocal() as db:
            await crud.add_transcript(db, session_id, speaker, text)
            await db.commit()

    async def send_agent_greeting():
        """Play greeting so user knows audio path works before they speak."""
        greeting = "Hello! How can I help you?"
        try:
            await websocket.send_json({"type": "agent_response", "text": greeting})
            await save_transcript("agent", greeting)
            ulaw = await synthesize(greeting)
            pcm = audioop.ulaw2lin(ulaw, 2)
            duration = await turn.begin_speaking(pcm, sample_rate=8000)
            await websocket.send_json(
                {"type": "agent_speaking", "duration_ms": int(duration * 1000)}
            )
            await websocket.send_bytes(pcm)
            await turn.wait_until_speaking_done()
            await websocket.send_json({"type": "agent_done"})
            collector.reset()
            log.info("[WS] Greeting sent to %s", session_id)
        except Exception as exc:
            log.warning("[WS] Greeting failed for %s: %s", session_id, exc)
            await turn.release_without_speaking()
            collector.reset()

    async def handle_turn(user_text: str):
        nonlocal last_user_text

        normalized = user_text.strip().lower()
        if normalized == last_user_text.strip().lower():
            collector.reset()
            return

        if not await turn.acquire_turn():
            collector.reset()
            return

        last_user_text = user_text

        try:
            await websocket.send_json({"type": "transcript", "text": user_text})
            await save_transcript("user", user_text)

            ai_text = _sanitize_agent_text(await run_agent(session_id, user_text))
            if not ai_text:
                ai_text = "I'm sorry, could you say that again?"

            await websocket.send_json({"type": "agent_response", "text": ai_text})
            await save_transcript("agent", ai_text)

            ulaw = await synthesize(ai_text)
            pcm = audioop.ulaw2lin(ulaw, 2)
            duration = await turn.begin_speaking(pcm, sample_rate=8000)

            await websocket.send_json(
                {"type": "agent_speaking", "duration_ms": int(duration * 1000)}
            )
            await websocket.send_bytes(pcm)

            # Wait for client playback (frontend sends no mic during this window)
            await turn.wait_until_speaking_done()
            await websocket.send_json({"type": "agent_done"})
            collector.reset()
        except Exception as exc:
            log.error("[WS] Pipeline error: %s", exc)
            await turn.release_without_speaking()
            collector.reset()

    async def on_utterance_complete(pcm_utterance: bytes):
        async with handle_lock:
            if turn.is_busy and not turn.is_speaking:
                return
            text = whisper.transcribe_pcm(pcm_utterance)
            if text:
                await handle_turn(text)

    async def process_audio(pcm_bytes: bytes):
        nonlocal chunks_received
        if turn.is_busy:
            return

        if not turn.is_listening:
            return

        chunks_received += 1
        if chunks_received == 1:
            log.info("[WS] First audio chunk from %s (%d bytes)", session_id, len(pcm_bytes))
        elif chunks_received % 50 == 0:
            log.debug("[WS] %s: %d audio chunks received", session_id, chunks_received)

        utterance = collector.feed(pcm_bytes)
        if utterance:
            await on_utterance_complete(utterance)

    # Greet user immediately so they can verify speaker output works
    await send_agent_greeting()

    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            if "bytes" in msg:
                await process_audio(msg["bytes"])
            elif "text" in msg:
                data = json.loads(msg["text"])
                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        log.info("[WS] Client disconnected: %s (chunks=%d)", session_id, chunks_received)
    except RuntimeError:
        log.info("[WS] Connection closed: %s (chunks=%d)", session_id, chunks_received)
