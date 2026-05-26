from fastapi import APIRouter, Response

from app.utils.metrics import metrics_response

router = APIRouter()


@router.get("/health")
async def health_check():
    return {"status": "ok", "service": "sip-ai-voice-agent"}


@router.get("/metrics")
async def prometheus_metrics():
    content, media_type = metrics_response()
    return Response(content=content, media_type=media_type)
