import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import crud
from app.db.database import get_db
from app.services.call_service import CallService
from app.services.session_service import SessionService
from app.utils.metrics import CALLS_ENDED, CALLS_STARTED

router = APIRouter()
log = logging.getLogger(__name__)

_active_calls: dict[str, CallService] = {}


class StartCallRequest(BaseModel):
    channel_id: str
    caller_id: str
    bridge_id: str


class StartCallResponse(BaseModel):
    session_id: str
    rtp_port: int


class MediaTargetRequest(BaseModel):
    host: str
    port: int


class WebSessionResponse(BaseModel):
    session_id: str


@router.post("/start", response_model=StartCallResponse)
async def start_call(req: StartCallRequest, db: AsyncSession = Depends(get_db)):
    session_id = str(uuid.uuid4())
    rtp_port = await SessionService.allocate_rtp_port(session_id)

    await crud.create_call(
        db,
        session_id=session_id,
        channel_id=req.channel_id,
        caller_id=req.caller_id,
    )

    svc = CallService(
        session_id=session_id,
        channel_id=req.channel_id,
        rtp_port=rtp_port,
        asterisk_host=settings.ASTERISK_HOST,
    )
    await svc.start()
    _active_calls[session_id] = svc
    CALLS_STARTED.labels(source="sip").inc()

    return StartCallResponse(session_id=session_id, rtp_port=rtp_port)


@router.post("/{session_id}/media-target")
async def set_media_target(session_id: str, req: MediaTargetRequest):
    svc = _active_calls.get(session_id)
    if not svc:
        raise HTTPException(status_code=404, detail="Active call not found")
    await svc.set_media_target(req.host, req.port)
    return {"status": "ok"}


@router.post("/web-session", response_model=WebSessionResponse)
async def start_web_session(db: AsyncSession = Depends(get_db)):
    session_id = str(uuid.uuid4())
    await SessionService.update_session(session_id, {"status": "web", "type": "webrtc"})
    await crud.create_call(
        db,
        session_id=session_id,
        channel_id="web",
        caller_id="web-client",
    )
    CALLS_STARTED.labels(source="web").inc()
    return WebSessionResponse(session_id=session_id)


@router.post("/event")
async def call_event(payload: dict, db: AsyncSession = Depends(get_db)):
    event = payload.get("event")
    session_id = payload.get("session_id")
    if event == "call_ended" and session_id in _active_calls:
        _active_calls[session_id].stop()
        del _active_calls[session_id]
        await crud.end_call(db, session_id=session_id)
        await SessionService.delete_session(session_id)
        CALLS_ENDED.inc()
    return {"status": "ok"}


@router.get("/{session_id}")
async def get_call(session_id: str, db: AsyncSession = Depends(get_db)):
    call = await crud.get_call(db, session_id=session_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    return {
        "id": call.id,
        "channel_id": call.channel_id,
        "caller_id": call.caller_id,
        "status": call.status.value,
        "started_at": call.started_at,
        "ended_at": call.ended_at,
        "duration_s": call.duration_s,
    }


@router.get("/")
async def list_calls(db: AsyncSession = Depends(get_db)):
    calls = await crud.list_calls(db)
    return [
        {
            "id": c.id,
            "channel_id": c.channel_id,
            "caller_id": c.caller_id,
            "status": c.status.value,
            "started_at": c.started_at,
            "ended_at": c.ended_at,
            "duration_s": c.duration_s,
        }
        for c in calls
    ]
