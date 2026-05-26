"""
Listens on a UDP port for RTP packets from Asterisk.
Decodes μ-law (ulaw) audio, accumulates frames, sends to STT pipeline.
Sends ulaw RTP back on the same socket/port (required by Asterisk external media).
"""
import asyncio
import logging
import random
import struct
from typing import Callable, Optional

try:
    import audioop
except ImportError:
    import audioop_lts as audioop  # type: ignore

RTP_HEADER_SIZE = 12
SAMPLES_PER_PACKET = 160  # 20ms at 8kHz ulaw

log = logging.getLogger(__name__)


class RTPServer:
    def __init__(self, host: str, port: int, on_audio: Callable[[bytes], None]):
        self.host = host
        self.port = port
        self.on_audio = on_audio
        self._transport: Optional[asyncio.DatagramTransport] = None
        self._remote_addr: Optional[tuple] = None
        self._send_addr: Optional[tuple] = None
        self._sequence = random.randint(0, 65535)
        self._timestamp = random.randint(0, 2**32 - 1)
        self._ssrc = random.randint(0, 2**32 - 1)
        self._payload_type = 0  # PCMU
        self._rx_packets = 0
        self._tx_packets = 0

    class _Protocol(asyncio.DatagramProtocol):
        def __init__(self, server: "RTPServer"):
            self.server = server

        def datagram_received(self, data: bytes, addr):
            if len(data) <= RTP_HEADER_SIZE:
                return
            self.server._rx_packets += 1
            if self.server._rx_packets == 1:
                log.info(
                    "RTP peer connected: %s -> port %s (first packet %d bytes)",
                    addr,
                    self.server.port,
                    len(data),
                )
            elif self.server._rx_packets % 250 == 0:
                log.info(
                    "RTP rx port %s: %d packets from %s",
                    self.server.port,
                    self.server._rx_packets,
                    self.server._remote_addr or addr,
                )
            if self.server._remote_addr != addr:
                if self.server._remote_addr is not None:
                    log.info("RTP peer updated: %s -> %s (port %s)", self.server._remote_addr, addr, self.server.port)
            self.server._remote_addr = addr
            payload = data[RTP_HEADER_SIZE:]
            pcm = audioop.ulaw2lin(payload, 2)
            pcm_16k = audioop.ratecv(pcm, 2, 1, 8000, 16000, None)[0]
            self.server.on_audio(pcm_16k)

    async def start(self):
        loop = asyncio.get_event_loop()
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: self._Protocol(self),
            local_addr=(self.host, self.port),
        )
        log.info("RTP server listening on %s:%s", self.host, self.port)

    @property
    def remote_addr(self) -> Optional[tuple]:
        return self._remote_addr

    @property
    def send_addr(self) -> Optional[tuple]:
        return self._send_addr or self._remote_addr

    def set_send_addr(self, host: str, port: int) -> None:
        self._send_addr = (host, port)
        log.info("RTP send target set: %s:%s (listen port %s)", host, port, self.port)

    def _build_header(self) -> bytes:
        byte0 = 2 << 6
        byte1 = self._payload_type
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
        """Send ulaw RTP back to Asterisk on the same port we receive from."""
        if not self._transport:
            log.warning("RTP server: cannot send — not started")
            return

        addr = remote_addr or self._send_addr or self._remote_addr
        if addr is None:
            log.warning("RTP server: no remote address — cannot send audio")
            return

        for i in range(0, len(ulaw_data), SAMPLES_PER_PACKET):
            chunk = ulaw_data[i : i + SAMPLES_PER_PACKET]
            if len(chunk) < SAMPLES_PER_PACKET:
                chunk = chunk + b"\xff" * (SAMPLES_PER_PACKET - len(chunk))
            packet = self._build_header() + chunk
            self._transport.sendto(packet, addr)
            self._tx_packets += 1
            await asyncio.sleep(0.02)

    def stop(self):
        if self._transport:
            self._transport.close()
            self._transport = None
