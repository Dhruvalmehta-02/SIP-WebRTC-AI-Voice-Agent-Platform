"""
Half-duplex turn controller with barge-in support.
User can interrupt the agent by speaking; agent waits for full utterances before replying.
"""
import asyncio
import logging
import time

log = logging.getLogger(__name__)

LISTENING = "listening"
PROCESSING = "processing"
SPEAKING = "speaking"

POST_SPEECH_GAP_S = 0.3


class TurnController:
    def __init__(self):
        self.state = LISTENING
        self._lock = asyncio.Lock()
        self._speaking_until: float = 0.0
        self._interrupt = asyncio.Event()

    @property
    def is_listening(self) -> bool:
        return self.state == LISTENING and time.monotonic() >= self._speaking_until

    @property
    def is_speaking(self) -> bool:
        return self.state == SPEAKING

    @property
    def is_busy(self) -> bool:
        return self.state in (PROCESSING, SPEAKING)

    def pcm_duration_seconds(self, pcm_bytes: bytes, sample_rate: int = 8000) -> float:
        samples = len(pcm_bytes) // 2
        return samples / sample_rate if sample_rate else 0.0

    async def acquire_turn(self) -> bool:
        async with self._lock:
            if self.state != LISTENING or time.monotonic() < self._speaking_until:
                return False
            self.state = PROCESSING
            return True

    async def begin_speaking(
        self,
        pcm_bytes: bytes,
        sample_rate: int = 8000,
        bytes_per_sample: int = 2,
    ) -> float:
        samples = len(pcm_bytes) // bytes_per_sample
        duration = samples / sample_rate if sample_rate else 0.0
        self._interrupt.clear()
        async with self._lock:
            self.state = SPEAKING
            self._speaking_until = time.monotonic() + duration + POST_SPEECH_GAP_S
        log.debug("[Turn] Speaking for %.1fs", duration)
        return duration

    async def wait_until_speaking_done(self) -> bool:
        """Wait for playback to finish. Returns False if interrupted by user."""
        wait = self._speaking_until - time.monotonic()
        if wait > 0:
            try:
                done, _ = await asyncio.wait(
                    [
                        asyncio.create_task(asyncio.sleep(wait)),
                        asyncio.create_task(self._interrupt.wait()),
                    ],
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in done:
                    task.cancel()
                if self._interrupt.is_set():
                    log.info("[Turn] Interrupted by user barge-in")
                    return False
            except asyncio.CancelledError:
                return False

        async with self._lock:
            if not self._interrupt.is_set():
                self.state = LISTENING
                self._speaking_until = 0.0
        self._interrupt.clear()
        log.debug("[Turn] Back to listening")
        return True

    async def interrupt(self):
        """User barge-in — stop agent speech and listen immediately."""
        async with self._lock:
            self._speaking_until = 0.0
            self.state = LISTENING
        self._interrupt.set()
        log.info("[Turn] Barge-in — agent interrupted")

    async def release_without_speaking(self):
        async with self._lock:
            if self.state == PROCESSING:
                self.state = LISTENING
