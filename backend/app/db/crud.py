"""CRUD helpers for calls and transcripts."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Call, CallStatus, Transcript


async def create_call(
    db: AsyncSession,
    session_id: str,
    channel_id: str,
    caller_id: str,
) -> Call:
    call = Call(id=session_id, channel_id=channel_id, caller_id=caller_id)
    db.add(call)
    await db.flush()
    return call


async def get_call(db: AsyncSession, session_id: str) -> Call | None:
    result = await db.execute(select(Call).where(Call.id == session_id))
    return result.scalar_one_or_none()


async def list_calls(db: AsyncSession) -> list[Call]:
    result = await db.execute(select(Call).order_by(Call.started_at.desc()))
    return list(result.scalars().all())


async def end_call(db: AsyncSession, session_id: str) -> Call | None:
    result = await db.execute(select(Call).where(Call.id == session_id))
    call = result.scalar_one_or_none()
    if call:
        call.status = CallStatus.COMPLETED
        call.ended_at = datetime.now(timezone.utc)
        if call.started_at:
            call.duration_s = int((call.ended_at - call.started_at).total_seconds())
        await db.flush()
    return call


async def add_transcript(
    db: AsyncSession,
    session_id: str,
    speaker: str,
    text: str,
) -> Transcript:
    entry = Transcript(call_id=session_id, speaker=speaker, text=text)
    db.add(entry)
    await db.flush()
    return entry


async def list_transcripts(db: AsyncSession, session_id: str) -> list[Transcript]:
    result = await db.execute(
        select(Transcript)
        .where(Transcript.call_id == session_id)
        .order_by(Transcript.timestamp)
    )
    return list(result.scalars().all())
