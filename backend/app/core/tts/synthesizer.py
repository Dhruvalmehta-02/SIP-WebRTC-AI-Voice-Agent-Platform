"""
Multi-provider TTS synthesis.
Default: Edge TTS (free, no API key).
Returns ulaw-encoded bytes for RTP.
"""
import io
import logging

import edge_tts
from pydub import AudioSegment

from app.config import settings
from app.core.tts.audio_utils import pcm16_to_ulaw

log = logging.getLogger(__name__)


async def synthesize(text: str) -> bytes:
    if settings.TTS_PROVIDER == "edge":
        return await _edge_tts(text)
    raise ValueError(f"Unknown TTS provider: {settings.TTS_PROVIDER}")


async def _edge_tts(text: str) -> bytes:
    communicate = edge_tts.Communicate(text, voice=settings.EDGE_TTS_VOICE)
    mp3_buf = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            mp3_buf.write(chunk["data"])
    mp3_buf.seek(0)

    audio = (
        AudioSegment.from_mp3(mp3_buf)
        .set_frame_rate(8000)
        .set_channels(1)
        .set_sample_width(2)
    )
    ulaw = pcm16_to_ulaw(audio.raw_data)
    log.info("[TTS] Synthesized %d bytes ulaw for: %s...", len(ulaw), text[:40])
    return ulaw
