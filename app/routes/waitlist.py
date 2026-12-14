"""Lista de espera de la Din Box: la landing la llena, el admin la lee (GET /api/admin/waitlist).

Solo pide nombre, WhatsApp y tipo de negocio, y solo se usa para avisar cuando la Din Box esté lista.
"""

import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app import auth, pey, timeutil
from app.db import connect

log = logging.getLogger("bocina")
router = APIRouter()

BUSINESS_TYPES = {
    "tienda": "Tienda o abarrotes",
    "comida": "Comida, café o restaurante",
    "puesto": "Puesto o mercado",
    "servicios": "Servicios",
    "persona": "Persona o freelancer",
    "otro": "Otro",
}
MAX_PER_IP_HOUR = 5


class WaitlistIn(BaseModel):
    name: str = Field(max_length=80)
    phone: str = Field(max_length=20)
    businessType: str = Field(max_length=20)


@router.post("/api/waitlist")
async def join(body: WaitlistIn, request: Request) -> dict:
    name = " ".join(body.name.split())
    if len(name) < 2:
        raise HTTPException(422, "Escribe tu nombre.")
    phone = pey.clean_phone(body.phone)
    if not phone:
        raise HTTPException(422, "Escribe tu WhatsApp a 10 dígitos.")
    if body.businessType not in BUSINESS_TYPES:
        raise HTTPException(422, "Elige a qué te dedicas.")
    key, now = f"waitlist:{auth.client_ip(request)}", timeutil.now_ts()
    with connect() as conn:
        if auth._recent(conn, key, 3600) >= MAX_PER_IP_HOUR:
            raise HTTPException(429, "Ya recibimos varios registros desde aquí. Intenta más tarde.")
        conn.execute("INSERT INTO login_attempts (key, at) VALUES (?, ?)", (key, now))
        conn.execute(
            "INSERT INTO waitlist (phone, name, business_type, created_at, updated_at) VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(phone) DO UPDATE SET name=excluded.name, business_type=excluded.business_type, updated_at=excluded.updated_at",
            (phone, name, body.businessType, now, now))
    log.info("Lista de espera Din Box: +1 (%s)", body.businessType)
    return {"ok": True, "firstName": name.split()[0]}
