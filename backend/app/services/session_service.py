import json

import redis.asyncio as aioredis

from app.config import settings

_BASE_RTP_PORT = 20000
_PORT_COUNTER_KEY = "rtp_port_counter"

redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)


class SessionService:
    @staticmethod
    async def allocate_rtp_port(session_id: str) -> int:
        port = await redis_client.incr(_PORT_COUNTER_KEY)
        actual_port = _BASE_RTP_PORT + (port % 5000)
        await redis_client.setex(
            f"session:{session_id}",
            settings.SESSION_TTL_SECONDS,
            json.dumps({"rtp_port": actual_port, "status": "active"}),
        )
        return actual_port

    @staticmethod
    async def get_session(session_id: str) -> dict | None:
        data = await redis_client.get(f"session:{session_id}")
        return json.loads(data) if data else None

    @staticmethod
    async def update_session(session_id: str, updates: dict):
        existing = await SessionService.get_session(session_id) or {}
        existing.update(updates)
        await redis_client.setex(
            f"session:{session_id}",
            settings.SESSION_TTL_SECONDS,
            json.dumps(existing),
        )

    @staticmethod
    async def delete_session(session_id: str):
        await redis_client.delete(f"session:{session_id}")
