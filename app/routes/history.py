"""Historial de pagos y eventos en vivo (SSE), siempre del negocio de quien está viendo."""

import asyncio
import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from app import auth, corte, latency, payments, timeutil, voice
from app.auth import Viewer
from app.events import bus
from app.recovery import recovery
from app.speech import money_words

router = APIRouter()


@router.get("/api/last-payment")
async def last_payment(v: Viewer = Depends(auth.viewer)) -> dict:
    """Botón 'Último pago' del dispositivo (una bocina vinculada solo ve los de su tienda)."""
    r = payments.last_payment(v.merchant_id, v.store_id if v.is_device else None)
    if not r:
        return {"payment": None, "speech": "Todavía no hay pagos.", "speechParts": ["sin_pagos"]}
    p = payments.payment_to_dict(r)
    sim = "Simulación. " if p["simulated"] else ""
    return {"payment": p, "speech": f"{sim}Último pago: {money_words(p['amount'])}, {timeutil.spoken_time(p['paidAt'])}.",
            "speechParts": voice.last_payment_parts(p["amount"], p["paidAt"], p["simulated"])}


class HeardIn(BaseModel):
    transactionId: str = Field(min_length=1, max_length=100)
    heardMs: int = Field(gt=0)


@router.post("/api/latency/heard")
async def payment_heard(body: HeardIn, v: Viewer = Depends(auth.viewer)) -> dict:
    """La bocina empezó a decir este pago (hora en ms, ya corregida al reloj del servidor)."""
    return {"recorded": latency.record_heard(v.merchant_id, body.transactionId, body.heardMs)}


@router.get("/api/payments")
async def list_payments(limit: int = 50, days: int = 1, v: Viewer = Depends(auth.owner)) -> dict:
    return payments.today_summary(v.merchant_id, min(limit, 500), min(days, 90))


def _corte_day(fecha: str | None, merchant_id: str) -> date:
    """AAAA-MM-DD en la zona del negocio; vacío = hoy. Nada del futuro, de hace más de un año
    ni de antes de que existiera la cuenta (antes no hay nada que contar)."""
    today = corte.today()
    if not fecha:
        return today
    try:
        d = date.fromisoformat(fecha)
    except ValueError:
        raise HTTPException(422, {"code": "bad_date", "message": "La fecha va como AAAA-MM-DD."})
    if d > today or d < today - timedelta(days=366):
        raise HTTPException(422, {"code": "bad_date", "message": "Elige un día del último año, hasta hoy."})
    if d < corte.first_day(merchant_id):
        raise HTTPException(422, {"code": "before_account", "message": "Tu corte empieza el día que creaste tu cuenta."})
    return d


@router.get("/api/corte")
async def corte_del_dia(fecha: str | None = None, v: Viewer = Depends(auth.owner)) -> dict:
    """Corte del día: total, por tipo de cobro, por hora, comparación con ayer y la semana pasada, y qué revisar."""
    return corte.corte(v.merchant_id, _corte_day(fecha, v.merchant_id))


@router.get("/api/corte.csv")
async def corte_csv(fecha: str | None = None, v: Viewer = Depends(auth.owner)) -> Response:
    d = _corte_day(fecha, v.merchant_id)
    return Response(corte.csv_text(v.merchant_id, d), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="corte-din-{d.isoformat()}.csv"',
                             "Cache-Control": "no-store"})


@router.get("/api/events")
async def events(request: Request, v: Viewer = Depends(auth.viewer)) -> StreamingResponse:
    q = bus.subscribe(v.merchant_id, v.store_id if v.is_device else None)
    recovery.kick()  # pantalla nueva o reconectada: buscar pagos que se hayan perdido mientras no estaba

    async def stream():
        try:
            yield "event: hello\ndata: {}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield "event: ping\ndata: {}\n\n"  # latido: la página detecta si se cae la conexión
        finally:
            bus.unsubscribe(q)

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
