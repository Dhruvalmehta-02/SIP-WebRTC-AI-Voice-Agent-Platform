"""
UDP RTP sender — streams ulaw audio back to Asterisk external media channel.
"""
import asyncio
import logging
import random
import struct
import time
from typing import Optional

try:
    import audioop
except ImportError:
    import audioop_lts as audioop  # type: ignore

RTP_HEADER_SIZE = 12
SAMPLES_PER_PACKET = 160  # 20ms at 8kHz ulaw

log = logging.getLogger(__name__)


class RTPSender:
    def __init__(
        self,
        host: str,
        port: int,
        remote_host: Optional[str] = None,
        remote_port: Optional[int] = None,
    ):
        self.host = host
        self.port = port
        self.remote_host = remote_host
        self.remote_port = remote_port
        self._transport: Optional[asyncio.DatagramTransport] = None
        self._sequence = random.randint(0, 65535)
        self._timestamp = random.randint(0, 2**32 - 1)
        self._ssrc = random.randint(0, 2**32 - 1)
        self._payload_type = 0  # PCMU

    class _Protocol(asyncio.DatagramProtocol):
        def __init__(self, sender: "RTPSender"):
            self.sender = sender

        def connection_made(self, transport):
            self.sender._transport = transport

    async def start(self):
        loop = asyncio.get_event_loop()
        await loop.create_datagram_endpoint(
            lambda: self._Protocol(self),
            local_addr=(self.host, self.port),
        )
        log.info("RTP sender bound on %s:%s", self.host, self.port)

    def set_remote(self, host: str, port: int):
        self.remote_host = host
        self.remote_port = port

    def _build_header(self) -> bytes:
        version = 2
        padding = 0
        extension = 0
        csrc_count = 0
        marker = 0
        byte0 = (version << 6) | (padding << 5) | (extension << 4) | csrc_count
        byte1 = (marker << 7) | self._payload_type
        header = struct.pack(
            "!BBHII",
            byte0,
            byte1,
            self._sequence & 0xFFFF,
            self._timestamp & 0xFFFFFFFF,
            self._ssrc & 0xFFFFFFFF,
        )
        self._sequence = (self._sequence + 1) & 0xFFFF
        self._timestamp = (self._timestamp + SAMPLES_PER_PACKET) & 0xFFFFFFFF
        return header

    async def send(self, ulaw_data: bytes, remote_addr: Optional[tuple] = None):
        if not self._transport:
            await self.start()

        addr = remote_addr
        if addr is None and self.remote_host and self.remote_port:
            addr = (self.remote_host, self.remote_port)
        if addr is None:
            log.warning("RTP sender: no remote address configured")
            return

        chunk_size = SAMPLES_PER_PACKET
        for i in range(0, len(ulaw_data), chunk_size):
            chunk = ulaw_data[i : i + chunk_size]
            if len(chunk) < chunk_size:
                chunk = chunk + b"\xff" * (chunk_size - len(chunk))
            packet = self._build_header() + chunk
            self._transport.sendto(packet, addr)
            await asyncio.sleep(0.02)

    def close(self):
        if self._transport:
            self._transport.close()
            self._transport = None
