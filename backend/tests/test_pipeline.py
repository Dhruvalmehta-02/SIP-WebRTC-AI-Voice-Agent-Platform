"""Integration tests for the voice agent pipeline."""
import io
import struct
import wave
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
def pcm_sample() -> bytes:
    """Generate 2 seconds of silent PCM at 16kHz."""
    return b"\x00\x00" * 16000 * 2


@pytest.fixture
def wav_bytes(pcm_sample: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm_sample)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_metrics_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/metrics")
    assert resp.status_code == 200
    assert "voice_agent_calls_started_total" in resp.text


@pytest.mark.asyncio
@patch("app.api.routes.calls.SessionService.allocate_rtp_port", new_callable=AsyncMock)
@patch("app.api.routes.calls.crud.create_call", new_callable=AsyncMock)
@patch("app.api.routes.calls.CallService")
async def test_start_web_session(mock_call_svc, mock_create, mock_port):
    mock_port.return_value = 20001
    mock_create.return_value = MagicMock()
    mock_svc = MagicMock()
    mock_svc.start = AsyncMock()
    mock_call_svc.return_value = mock_svc

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/calls/web-session")
    assert resp.status_code == 200
    assert "session_id" in resp.json()


@pytest.mark.asyncio
@patch("app.core.stt.whisper_engine.Groq")
def test_whisper_engine_transcribe(mock_groq_cls, pcm_sample, wav_bytes):
    from app.core.stt.whisper_engine import WhisperEngine

    mock_client = MagicMock()
    mock_result = MagicMock()
    mock_result.text = "hello world"
    mock_client.audio.transcriptions.create.return_value = mock_result
    mock_groq_cls.return_value = mock_client

    engine = WhisperEngine()
    engine.feed(pcm_sample)
    text = engine.transcribe_buffer()
    assert text == "hello world"
    mock_client.audio.transcriptions.create.assert_called_once()


@pytest.mark.asyncio
@patch("app.core.tts.synthesizer.edge_tts.Communicate")
@patch("app.core.tts.synthesizer.AudioSegment")
async def test_synthesize_edge_tts(mock_audio_seg, mock_communicate):
    from app.core.tts.synthesizer import synthesize

    async def fake_stream():
        yield {"type": "audio", "data": b"fake-mp3"}

    mock_instance = MagicMock()
    mock_instance.stream = fake_stream
    mock_communicate.return_value = mock_instance

    mock_seg = MagicMock()
    mock_seg.set_frame_rate.return_value = mock_seg
    mock_seg.set_channels.return_value = mock_seg
    mock_seg.set_sample_width.return_value = mock_seg
    mock_seg.raw_data = b"\x00\x01" * 160
    mock_audio_seg.from_mp3.return_value = mock_seg

    with patch("app.core.tts.synthesizer.pcm16_to_ulaw", return_value=b"\xff" * 160):
        result = await synthesize("Hello there")
    assert len(result) == 160


def test_rtp_server_parses_ulaw_packet():
    from app.core.rtp.rtp_server import RTPServer, RTP_HEADER_SIZE

    received = []

    def on_audio(pcm):
        received.append(pcm)

    server = RTPServer("127.0.0.1", 0, on_audio)
    ulaw_payload = b"\xff" * 160
    header = struct.pack("!BBHII", 0x80, 0x00, 1, 0, 0x12345678)
    server._Protocol(server).datagram_received(header + ulaw_payload, ("127.0.0.1", 5004))
    assert len(received) == 1
    assert len(received[0]) > 0


@pytest.mark.asyncio
@patch("app.core.agent.voice_agent._build_agent_graph")
async def test_run_agent(mock_build):
    from langchain_core.messages import AIMessage

    mock_agent = MagicMock()
    mock_agent.ainvoke = AsyncMock(
        return_value={"messages": [AIMessage(content="Hi, how can I help?")]}
    )
    mock_build.return_value = mock_agent

    from app.core.agent.voice_agent import run_agent

    response = await run_agent("test-session", "Hello")
    assert "help" in response.lower()
