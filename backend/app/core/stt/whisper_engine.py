"""
Groq Whisper API transcription — free cloud STT, no local model needed.
"""
import io
import logging
import wave

from groq import Groq

from app.config import settings

log = logging.getLogger(__name__)


class WhisperEngine:
    def __init__(self):
        self.client = Groq(api_key=settings.GROQ_API_KEY)
        self._audio_buffer: bytes = b""
        self._sample_rate = 16000
        log.info("WhisperEngine using Groq API model=%s", settings.WHISPER_MODEL)

    def feed(self, pcm_bytes: bytes):
        self._audio_buffer += pcm_bytes

    def transcribe_buffer(self) -> str:
        if len(self._audio_buffer) < self._sample_rate * 2:
            return ""

        wav_buf = io.BytesIO()
        with wave.open(wav_buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self._sample_rate)
            wf.writeframes(self._audio_buffer)
        self._audio_buffer = b""
        wav_buf.seek(0)

        try:
            result = self.client.audio.transcriptions.create(
                file=("audio.wav", wav_buf.read()),
                model=settings.WHISPER_MODEL,
                language="en",
            )
            text = (result.text or "").strip()
            if text:
                log.info("[STT] Transcribed: %s", text)
            return text
        except Exception as exc:
            log.error("[STT] Groq transcription failed: %s", exc)
            return ""

    def reset(self):
        self._audio_buffer = b""

    def transcribe_pcm(self, pcm_bytes: bytes) -> str:
        """Transcribe a complete utterance (not the rolling buffer)."""
        if len(pcm_bytes) < self._sample_rate:
            return ""

        wav_buf = io.BytesIO()
        with wave.open(wav_buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self._sample_rate)
            wf.writeframes(pcm_bytes)
        wav_buf.seek(0)

        try:
            result = self.client.audio.transcriptions.create(
                file=("audio.wav", wav_buf.read()),
                model=settings.WHISPER_MODEL,
                language="en",
            )
            text = (result.text or "").strip()
            if text:
                log.info("[STT] Transcribed: %s", text)
            return text
        except Exception as exc:
            log.error("[STT] Groq transcription failed: %s", exc)
            return ""
