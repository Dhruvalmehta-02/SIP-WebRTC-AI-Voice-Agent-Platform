"""PCM ↔ μ-law conversion and resampling helpers."""
try:
    import audioop
except ImportError:
    import audioop_lts as audioop  # type: ignore


def pcm16_to_ulaw(pcm: bytes, sample_width: int = 2) -> bytes:
    return audioop.lin2ulaw(pcm, sample_width)


def ulaw_to_pcm16(ulaw: bytes) -> bytes:
    return audioop.ulaw2lin(ulaw, 2)


def resample(pcm: bytes, from_rate: int, to_rate: int, sample_width: int = 2) -> bytes:
    return audioop.ratecv(pcm, sample_width, 1, from_rate, to_rate, None)[0]
