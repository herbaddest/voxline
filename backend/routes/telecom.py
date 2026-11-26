"""Inbound telecom webhooks (SMS / voice). Inert until a provider adapter is configured."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from database import get_db
from services.numbers.messaging import ingest_inbound_sms
from services.numbers.providers.base import ProviderError
from services.numbers.providers.registry import get_provider
from services.numbers.voice import ingest_inbound_call

router = APIRouter(prefix="/api/telecom", tags=["Telecom (provider webhooks)"])


async def _raw(request: Request) -> bytes:
    return await request.body()


@router.get("/status", summary="Which telecom provider is connected")
def telecom_status() -> dict:
    p = get_provider()
    return {"provider": p.name, "configured": p.is_configured(),
            "sms_reception": p.is_configured(), "voice": p.is_configured()}


@router.post("/sms", summary="Inbound SMS webhook (provider → Voxline)")
def inbound_sms(request: Request, raw: bytes = Depends(_raw), db: Session = Depends(get_db)):
    provider = get_provider()
    if not provider.is_configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "No telecom provider configured")
    try:
        sms = provider.parse_sms_webhook(dict(request.headers), raw)  # adapter must validate the provider signature
    except ProviderError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    ingest_inbound_sms(db, sms, provider.name)
    db.commit()
    return {"received": True}


@router.post("/voice", summary="Inbound call webhook (provider → Voxline)")
def inbound_call(request: Request, raw: bytes = Depends(_raw), db: Session = Depends(get_db)):
    provider = get_provider()
    if not provider.is_configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "No telecom provider configured")
    try:
        call = provider.parse_call_webhook(dict(request.headers), raw)
    except ProviderError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    ingest_inbound_call(db, call, provider.name)
    db.commit()
    return {"received": True}
