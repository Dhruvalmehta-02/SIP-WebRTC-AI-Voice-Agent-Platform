"""
Asterisk Stasis Application — ARI WebSocket client.
Receives channel events, sets up RTP bridge to FastAPI backend.
"""
import asyncio
import logging
import os
import json
import socket
from dataclasses import dataclass
from typing import Dict, Optional

import httpx
import websockets

ARI_HOST = os.getenv("ASTERISK_HOST", "asterisk")
ARI_PORT = os.getenv("ASTERISK_ARI_PORT", "8088")
APP_NAME = os.getenv("STASIS_APP_NAME", "ai_voice_agent")
ARI_USER = os.getenv("ASTERISK_ARI_USER", "admin")
ARI_PASSWORD = os.getenv("ASTERISK_ARI_PASSWORD", "changeme")
BACKEND_HOST = os.getenv("BACKEND_HOST", "backend")
BACKEND_PORT = os.getenv("BACKEND_PORT", "8000")

# http.conf sets prefix=asterisk, so ARI lives at /asterisk/ari (not /ari)
ARI_BASE = f"http://{ARI_HOST}:{ARI_PORT}/asterisk/ari"
ARI_WS = f"ws://{ARI_HOST}:{ARI_PORT}/asterisk/ari/events"
BACKEND_URL = f"http://{BACKEND_HOST}:{BACKEND_PORT}"
ARI_AUTH = (ARI_USER, ARI_PASSWORD)

log = logging.getLogger(__name__)


@dataclass
class CallSession:
    channel_id: str
    caller_id: str
    bridge_id: str = ""
    snoop_channel_id: str = ""
    external_channel_id: str = ""
    rtp_port: int = 0
    session_id: str = ""


def resolve_ipv4(host: str) -> str:
    """Resolve Docker service name to IPv4 for RTP external_host."""
    try:
        return socket.getaddrinfo(host, None, socket.AF_INET)[0][4][0]
    except socket.gaierror:
        log.warning("[STASIS] Could not resolve %s — using hostname as-is", host)
        return host


active_sessions: Dict[str, CallSession] = {}


async def notify_backend(
    session: CallSession,
    event: str,
    data: Optional[dict] = None,
) -> None:
    """Tell FastAPI backend about call lifecycle events."""
    payload = {
        "event": event,
        "session_id": session.session_id,
        "channel_id": session.channel_id,
        "caller_id": session.caller_id,
        **(data or {}),
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.post(
                f"{BACKEND_URL}/api/v1/calls/event",
                json=payload,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            log.error("[STASIS] Backend notify failed: %s", exc)


async def create_bridge(client: httpx.AsyncClient) -> str:
    resp = await client.post(
        f"{ARI_BASE}/bridges",
        auth=ARI_AUTH,
        json={"type": "mixing"},
    )
    resp.raise_for_status()
    return resp.json()["id"]


async def add_channel_to_bridge(
    client: httpx.AsyncClient,
    bridge_id: str,
    channel_id: str,
) -> None:
    resp = await client.post(
        f"{ARI_BASE}/bridges/{bridge_id}/addChannel",
        auth=ARI_AUTH,
        params={"channel": channel_id},
    )
    resp.raise_for_status()


async def wait_for_channel_up(
    client: httpx.AsyncClient,
    channel_id: str,
    timeout_s: float = 5.0,
) -> None:
    """Wait until ARI reports the channel is Up (RTP path ready)."""
    deadline = asyncio.get_running_loop().time() + timeout_s
    while asyncio.get_running_loop().time() < deadline:
        resp = await client.get(
            f"{ARI_BASE}/channels/{channel_id}",
            auth=ARI_AUTH,
        )
        if resp.status_code == 200 and resp.json().get("state") == "Up":
            return
        await asyncio.sleep(0.1)
    log.warning("[STASIS] Channel %s not Up after %.1fs", channel_id, timeout_s)


async def create_snoop_channel(
    client: httpx.AsyncClient,
    channel_id: str,
) -> str:
    """
    Tap the caller channel for bridge mixing.
    Direct PJSIP channels in a bridge with externalMedia often drop inbound audio;
    snoop (spy+whisper both) fixes mic -> backend RTP on Docker/Asterisk setups.
    """
    resp = await client.post(
        f"{ARI_BASE}/channels/{channel_id}/snoop",
        auth=ARI_AUTH,
        params={
            "app": APP_NAME,
            "spy": "both",
            "whisper": "both",
        },
        timeout=30.0,
    )
    if resp.status_code >= 400:
        log.error("[STASIS] snoop failed: %s", resp.text)
    resp.raise_for_status()
    snoop_id = resp.json()["id"]
    log.info("[STASIS] Snoop channel %s on caller %s", snoop_id, channel_id)
    return snoop_id


async def create_external_media(
    client: httpx.AsyncClient,
    bridge_id: str,
    external_host: str,
) -> tuple[str, dict]:
    """Create external media channel and add to bridge."""
    resp = await client.post(
        f"{ARI_BASE}/channels/externalMedia",
        auth=ARI_AUTH,
        params={
            "app": APP_NAME,
            "external_host": external_host,
            "format": "ulaw",
            "direction": "both",
            "encapsulation": "rtp",
            "connection_type": "client",
        },
        timeout=30.0,
    )
    if resp.status_code >= 400:
        log.error("[STASIS] externalMedia failed: %s", resp.text)
    resp.raise_for_status()
    data = resp.json()
    channel_id = data["id"]
    await add_channel_to_bridge(client, bridge_id, channel_id)
    return channel_id, data


def _is_auxiliary_stasis_channel(channel: dict) -> bool:
    """Ignore StasisStart for channels we create (not the original caller)."""
    name = channel.get("name", "")
    return name.startswith("UnicastRTP/") or name.startswith("Snoop/")


async def handle_stasis_start(event: dict, client: httpx.AsyncClient) -> None:
    channel = event["channel"]
    channel_id = channel["id"]
    caller_id = channel.get("caller", {}).get("number", "unknown")

    if _is_auxiliary_stasis_channel(channel):
        log.debug("[STASIS] Ignoring auxiliary channel %s", channel.get("name"))
        return

    if channel_id in active_sessions:
        log.warning("[STASIS] Duplicate StasisStart for %s", channel_id)
        return

    log.info("[STASIS] New call: %s from %s", channel_id, caller_id)

    try:
        # Reserve backend RTP port before building media bridge
        session_resp = await client.post(
            f"{BACKEND_URL}/api/v1/calls/start",
            json={
                "channel_id": channel_id,
                "caller_id": caller_id,
                "bridge_id": "",
            },
            timeout=60.0,
        )
        session_resp.raise_for_status()
        session_data = session_resp.json()

        bridge_id = await create_bridge(client)

        session = CallSession(
            channel_id=channel_id,
            caller_id=caller_id,
            bridge_id=bridge_id,
            rtp_port=session_data["rtp_port"],
            session_id=session_data["session_id"],
        )
        active_sessions[channel_id] = session

        # Dialplan should Answer() before Stasis — only answer here if still ringing
        channel_state = channel.get("state", "")
        if channel_state != "Up":
            ans = await client.post(
                f"{ARI_BASE}/channels/{channel_id}/answer",
                auth=ARI_AUTH,
            )
            if ans.status_code >= 400:
                log.error("[STASIS] answer failed: %s", ans.text)
            ans.raise_for_status()
            log.info("[STASIS] Answered channel %s via ARI", channel_id)
        else:
            log.info("[STASIS] Channel %s already answered (dialplan)", channel_id)

        # Snoop tap (not raw caller) — fixes inbound mic RTP to externalMedia/backend
        snoop_id = await create_snoop_channel(client, channel_id)
        session.snoop_channel_id = snoop_id
        await add_channel_to_bridge(client, bridge_id, snoop_id)
        log.info("[STASIS] Snoop %s added to bridge %s", snoop_id, bridge_id)
        await wait_for_channel_up(client, snoop_id)

        backend_ip = resolve_ipv4(BACKEND_HOST)
        external_host = f"{backend_ip}:{session.rtp_port}"
        external_channel_id, external_data = await create_external_media(
            client, bridge_id, external_host
        )
        session.external_channel_id = external_channel_id
        await wait_for_channel_up(client, external_channel_id)

        channel_vars = external_data.get("channelvars", {})
        rtp_host = channel_vars.get("UNICASTRTP_LOCAL_ADDRESS")
        rtp_port = channel_vars.get("UNICASTRTP_LOCAL_PORT")
        if not (rtp_host and rtp_port):
            # Vars are sometimes empty on create — fetch from live channel
            ch_resp = await client.get(
                f"{ARI_BASE}/channels/{external_channel_id}/variable",
                auth=ARI_AUTH,
                params={"variable": "UNICASTRTP_LOCAL_ADDRESS"},
            )
            port_resp = await client.get(
                f"{ARI_BASE}/channels/{external_channel_id}/variable",
                auth=ARI_AUTH,
                params={"variable": "UNICASTRTP_LOCAL_PORT"},
            )
            if ch_resp.status_code == 200:
                rtp_host = ch_resp.json().get("value") or rtp_host
            if port_resp.status_code == 200:
                rtp_port = port_resp.json().get("value") or rtp_port

        if rtp_host and rtp_port:
            await client.post(
                f"{BACKEND_URL}/api/v1/calls/{session.session_id}/media-target",
                json={"host": rtp_host, "port": int(rtp_port)},
                timeout=10.0,
            )
            log.info(
                "[STASIS] Asterisk RTP return path: %s:%s → backend:%s",
                rtp_host,
                rtp_port,
                session.rtp_port,
            )
        else:
            log.warning(
                "[STASIS] Missing UNICASTRTP vars — backend may not receive caller audio: %s",
                channel_vars,
            )

        log.info(
            "[STASIS] Session %s bridged — RTP → %s",
            session.session_id,
            external_host,
        )
    except Exception as exc:
        log.exception("[STASIS] Failed to setup call %s: %s", channel_id, exc)
        try:
            await client.delete(
                f"{ARI_BASE}/channels/{channel_id}",
                auth=ARI_AUTH,
            )
        except httpx.HTTPError:
            pass


async def handle_stasis_end(event: dict, client: httpx.AsyncClient) -> None:
    channel_id = event["channel"]["id"]
    session = active_sessions.pop(channel_id, None)

    if not session:
        log.debug("[STASIS] StasisEnd for unknown channel %s", channel_id)
        return

    try:
        if session.external_channel_id:
            await client.delete(
                f"{ARI_BASE}/channels/{session.external_channel_id}",
                auth=ARI_AUTH,
            )
        if session.snoop_channel_id:
            await client.delete(
                f"{ARI_BASE}/channels/{session.snoop_channel_id}",
                auth=ARI_AUTH,
            )
        if session.bridge_id:
            await client.delete(
                f"{ARI_BASE}/bridges/{session.bridge_id}",
                auth=ARI_AUTH,
            )
    except httpx.HTTPError as exc:
        log.warning("[STASIS] Cleanup error: %s", exc)

    await notify_backend(session, "call_ended")
    log.info("[STASIS] Call ended: %s (session %s)", channel_id, session.session_id)


async def handle_channel_destroyed(event: dict, client: httpx.AsyncClient) -> None:
    channel_id = event["channel"]["id"]
    for key, session in list(active_sessions.items()):
        if session.external_channel_id == channel_id:
            log.info("[STASIS] External media channel destroyed: %s", channel_id)
            break
        if session.channel_id == channel_id:
            await handle_stasis_end({"channel": {"id": channel_id}}, client)
            break


async def handle_channel_hangup(event: dict, client: httpx.AsyncClient) -> None:
    channel_id = event["channel"]["id"]
    if channel_id in active_sessions:
        log.info("[STASIS] Hangup request for %s", channel_id)
        await handle_stasis_end(event, client)


async def process_event(event: dict, client: httpx.AsyncClient) -> None:
    etype = event.get("type")
    if etype == "StasisStart":
        await handle_stasis_start(event, client)
    elif etype == "StasisEnd":
        await handle_stasis_end(event, client)
    elif etype == "ChannelDestroyed":
        await handle_channel_destroyed(event, client)
    elif etype in ("ChannelHangupRequest", "ChannelLeftBridge"):
        ch_id = event.get("channel", {}).get("id", "")
        if ch_id in active_sessions:
            await handle_channel_hangup(event, client)


async def run() -> None:
    ws_url = (
        f"{ARI_WS}?app={APP_NAME}"
        f"&api_key={ARI_USER}:{ARI_PASSWORD}"
        f"&subscribeAll=true"
    )
    backoff = 1

    while True:
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                async with websockets.connect(
                    ws_url,
                    ping_interval=20,
                    ping_timeout=10,
                ) as ws:
                    log.info("[STASIS] Connected to Asterisk ARI WebSocket")
                    backoff = 1
                    async for raw in ws:
                        event = json.loads(raw)
                        asyncio.create_task(process_event(event, client))
        except Exception as exc:
            log.error(
                "[STASIS] WebSocket disconnected: %s — reconnect in %ss",
                exc,
                backoff,
            )
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    asyncio.run(run())
