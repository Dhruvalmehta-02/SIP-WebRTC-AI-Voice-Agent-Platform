"""
Central pipeline: RTP in → STT → Agent → TTS → RTP out.
Waits for full user utterances; supports barge-in during agent speech.
"""
import asyncio
import logging
import re

from app.config import settings
from app.core.agent.voice_agent import run_agent
from app.core.rtp.rtp_server import RTPServer, SAMPLES_PER_PACKET
from app.core.stt.utterance_collector import UtteranceCollector
from app.core.stt.vad import VADDetector
from app.core.stt.whisper_engine import WhisperEngine
from app.core.tts.synthesizer import synthesize
from app.services.turn_controller import TurnController

log = logging.getLogger(__name__)

BARGE_IN_SPEECH_MS = 500
BARGE_IN_VAD = VADDetector(threshold=400.0)

# Pre-generated ulaw silence/beep — sent instantly while TTS loads (~10s)
_ULAW_SILENCE = b"\xff" * 8000  # 1 second of silence to open RTP path


def _ulaw_beep_ms(ms: int = 400) -> bytes:
    """Short 440Hz beep in ulaw — confirms audio path is working."""
    import audioop
    import math

    samples = int(8000 * ms / 1000)
    pcm = b"".join(
        int(8000 * math.sin(2 * math.pi * 440 * i / 8000)).to_bytes(2, "little", signed=True)
        for i in range(samples)
    )
    return audioop.lin2ulaw(pcm, 2)


def _sanitize(text: str) -> str:
    text = re.sub(r"<function[^>]*>.*?</function>", "", text, flags=re.DOTALL)
    text = re.sub(r"<function=\w+>\{.*?\}", "", text)
    return text.strip()


class CallService:
    def __init__(
        self,
        session_id: str,
        channel_id: str,
        rtp_port: int,
        asterisk_host: str | None = None,
    ):
        self.session_id = session_id
        self.channel_id = channel_id
        self.whisper = WhisperEngine()
        self.collector = UtteranceCollector(silence_ms=1200, min_speech_ms=300)
        self.turn = TurnController()
        self.rtp_server = RTPServer("0.0.0.0", rtp_port, self._on_audio)
        self._asterisk_host = asterisk_host or settings.ASTERISK_HOST
        self._running = True
        self._last_user_text = ""
        self._barge_in_ms = 0.0
        self._handle_lock = asyncio.Lock()
        self._audio_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._audio_worker_task: asyncio.Task | None = None
        self._keepalive_task: asyncio.Task | None = None

    async def _wait_for_inbound_rtp(self, timeout_s: float = 5.0) -> bool:
        """Wait until Asterisk sends at least one RTP packet (caller audio path)."""
        steps = int(timeout_s * 20)
        for _ in range(steps):
            if self.rtp_server._rx_packets > 0:
                return True
            await asyncio.sleep(0.05)
        return False

    async def _rtp_keepalive(self):
        """Send silence until inbound RTP arrives — opens symmetric RTP with Asterisk."""
        silence = b"\xff" * SAMPLES_PER_PACKET
        try:
            while self._running and self.rtp_server._rx_packets == 0:
                target = self.rtp_server.send_addr
                if target:
                    await self.rtp_server.send(silence, remote_addr=target)
                await asyncio.sleep(0.02)
        except asyncio.CancelledError:
            pass

    async def start(self):
        await self.rtp_server.start()
        self._audio_worker_task = asyncio.create_task(self._audio_worker())
        log.info(
            "[CallService] Started session %s on RTP %s",
            self.session_id,
            self.rtp_server.port,
        )

    async def set_media_target(self, host: str, port: int):
        self.rtp_server.set_send_addr(host, port)
        asyncio.create_task(self._send_greeting())

    async def _send_greeting(self):
        """Play welcome message once Asterisk RTP target is known."""
        target = self.rtp_server.send_addr
        for _ in range(40):
            if target:
                break
            await asyncio.sleep(0.05)
            target = self.rtp_server.send_addr

        if not target:
            log.warning(
                "[CallService] No RTP target on port %s — skipping greeting",
                self.rtp_server.port,
            )
            return

        try:
            self._keepalive_task = asyncio.create_task(self._rtp_keepalive())

            log.info("[CallService] Sending instant beep to %s", target)
            await self.rtp_server.send(_ulaw_beep_ms(400), remote_addr=target)

            if not await self._wait_for_inbound_rtp(4.0):
                log.warning(
                    "[CallService] No inbound RTP yet — sending silence burst to open path"
                )
                await self.rtp_server.send(_ULAW_SILENCE, remote_addr=target)
                await self._wait_for_inbound_rtp(3.0)

            if self.rtp_server._rx_packets == 0:
                log.error(
                    "[CallService] Still no inbound RTP on port %s — mic audio will not work",
                    self.rtp_server.port,
                )
            else:
                log.info(
                    "[CallService] Inbound RTP active (rx=%d)",
                    self.rtp_server._rx_packets,
                )

            if self._keepalive_task and not self._keepalive_task.done():
                self._keepalive_task.cancel()

            greeting = "Hello! How can I help you?"
            log.info("[CallService] Synthesizing greeting...")
            ulaw = await synthesize(greeting)
            log.info("[CallService] Sending greeting (%d bytes) to %s", len(ulaw), target)
            await self.turn.begin_speaking(ulaw, sample_rate=8000, bytes_per_sample=1)
            await self.rtp_server.send(ulaw, remote_addr=target)
            await self.turn.wait_until_speaking_done()
            log.info(
                "[CallService] Greeting sent to %s for session %s — now listening (rx=%d tx=%d)",
                target,
                self.session_id,
                self.rtp_server._rx_packets,
                self.rtp_server._tx_packets,
            )
        except Exception as exc:
            log.error("[CallService] Greeting failed: %s", exc)
            await self.turn.release_without_speaking()

    @property
    def rtp_port(self) -> int:
        return self.rtp_server.port

    def _on_audio(self, pcm_bytes: bytes):
        try:
            self._audio_queue.put_nowait(pcm_bytes)
        except asyncio.QueueFull:
            pass

    async def _audio_worker(self):
        try:
            while self._running:
                pcm_bytes = await self._audio_queue.get()
                await self._process_audio(pcm_bytes)
        except asyncio.CancelledError:
            pass

    async def _process_audio(self, pcm_bytes: bytes):
        chunk_ms = UtteranceCollector._chunk_duration_ms(pcm_bytes)

        if self.turn.is_speaking:
            if BARGE_IN_VAD.is_speech(pcm_bytes):
                self._barge_in_ms += chunk_ms
                if self._barge_in_ms >= BARGE_IN_SPEECH_MS:
                    await self.turn.interrupt()
                    self._barge_in_ms = 0.0
                    self.collector.reset()
                    self.collector.feed(pcm_bytes)
            else:
                self._barge_in_ms = max(0.0, self._barge_in_ms - chunk_ms)
            return

        if not self.turn.is_listening:
            return

        utterance = self.collector.feed(pcm_bytes)
        if utterance:
            await self._on_utterance(utterance)

    async def _on_utterance(self, pcm_utterance: bytes):
        async with self._handle_lock:
            text = self.whisper.transcribe_pcm(pcm_utterance)
            if text:
                await self._respond(text)

    async def _respond(self, user_text: str):
        normalized = user_text.strip().lower()
        if normalized == self._last_user_text.strip().lower():
            self.collector.reset()
            return

        if not await self.turn.acquire_turn():
            self.collector.reset()
            return

        self._last_user_text = user_text
        self._barge_in_ms = 0.0

        try:
            log.info("[Pipeline] User said: %s", user_text)
            ai_text = _sanitize(await run_agent(self.session_id, user_text))
            if not ai_text:
                ai_text = "I'm sorry, could you say that again?"
            log.info("[Pipeline] AI responds: %s", ai_text)

            ulaw = await synthesize(ai_text)
            await self.turn.begin_speaking(ulaw, sample_rate=8000, bytes_per_sample=1)

            if self.rtp_server.send_addr:
                await self.rtp_server.send(ulaw)
            else:
                log.warning("[Pipeline] No RTP target — cannot send TTS")

            await self.turn.wait_until_speaking_done()
            self.collector.reset()
        except Exception as exc:
            log.error("[Pipeline] Error: %s", exc)
            await self.turn.release_without_speaking()
            self.collector.reset()

    def stop(self):
        self._running = False
        if self._keepalive_task and not self._keepalive_task.done():
            self._keepalive_task.cancel()
        if self._audio_worker_task and not self._audio_worker_task.done():
            self._audio_worker_task.cancel()
        self.rtp_server.stop()
        self.whisper.reset()
