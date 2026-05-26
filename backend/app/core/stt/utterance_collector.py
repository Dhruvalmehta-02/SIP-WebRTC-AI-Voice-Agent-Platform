"""
Accumulates user speech and detects end-of-utterance via silence.
Waits for the user to finish speaking before triggering transcription.
"""
import logging

from app.core.stt.vad import VADDetector

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000


class UtteranceCollector:
    """
    Buffers PCM audio until the user pauses (silence) long enough,
    then returns the complete utterance for transcription.
    """

    def __init__(
        self,
        vad: VADDetector | None = None,
        silence_ms: int = 1500,
        min_speech_ms: int = 400,
        max_utterance_ms: int = 45000,
    ):
        self.vad = vad or VADDetector()
        self.silence_ms = silence_ms
        self.min_speech_ms = min_speech_ms
        self.max_utterance_ms = max_utterance_ms
        self._buffer = b""
        self._in_speech = False
        self._silence_ms = 0.0
        self._speech_ms = 0.0

    @staticmethod
    def _chunk_duration_ms(pcm_bytes: bytes) -> float:
        samples = len(pcm_bytes) // 2
        return (samples / SAMPLE_RATE) * 1000.0

    def feed(self, pcm_bytes: bytes) -> bytes | None:
        """Feed audio chunk. Returns complete utterance bytes when user finished speaking."""
        if not pcm_bytes:
            return None

        duration_ms = self._chunk_duration_ms(pcm_bytes)
        is_speech = self.vad.is_speech(pcm_bytes)

        self._buffer += pcm_bytes

        if is_speech:
            self._in_speech = True
            self._silence_ms = 0.0
            self._speech_ms += duration_ms
        elif self._in_speech:
            self._silence_ms += duration_ms

        # Force flush if user talks very long (single continuous utterance)
        if self._in_speech and self._speech_ms >= self.max_utterance_ms:
            log.info("[Utterance] Max duration reached (%.0fms)", self._speech_ms)
            return self._flush()

        if (
            self._in_speech
            and self._speech_ms >= self.min_speech_ms
            and self._silence_ms >= self.silence_ms
        ):
            log.info(
                "[Utterance] End detected — speech=%.0fms silence=%.0fms",
                self._speech_ms,
                self._silence_ms,
            )
            return self._flush()

        return None

    def _flush(self) -> bytes:
        data = self._buffer
        speech_ms = self._speech_ms
        self.reset()
        if len(data) < SAMPLE_RATE:  # < 0.5s of audio
            return b""
        log.debug("[Utterance] Flushed %.1fs of audio", len(data) / 2 / SAMPLE_RATE)
        return data

    def reset(self):
        self._buffer = b""
        self._in_speech = False
        self._silence_ms = 0.0
        self._speech_ms = 0.0

    @property
    def is_collecting(self) -> bool:
        return self._in_speech
