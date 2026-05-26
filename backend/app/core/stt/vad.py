"""
Simple energy-based Voice Activity Detection.
Lightweight fallback when silero-vad is not available.
"""
import logging

import numpy as np

log = logging.getLogger(__name__)

SPEECH_THRESHOLD = 200.0


class VADDetector:
    def __init__(self, threshold: float = SPEECH_THRESHOLD):
        self.threshold = threshold

    def is_speech(self, pcm_bytes: bytes) -> bool:
        if len(pcm_bytes) < 320:
            return False
        samples = np.frombuffer(pcm_bytes, dtype=np.int16)
        rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
        return rms > self.threshold
