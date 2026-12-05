"""Estado del servidor (público: no dice nada de ningún negocio, salvo las credenciales de la demo)."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app import config, db, health, latency, timeutil, voice

router = APIRouter()


@router.get("/healthz", include_in_schema=False)
async def healthz() -> JSONResponse:
    """Para el healthcheck de Railway y monitores externos: el proceso responde y la base abre.
    No depende de pey: si pey se cae, Din sigue arriba (el respaldo trae los pagos cuando vuelva)."""
    ok = health.database_ok()
    return JSONResponse({"ok": ok}, status_code=200 if ok else 503, headers={"Cache-Control": "no-store"})


@router.get("/api/estado")
async def estado() -> JSONResponse:
    """Lo que muestra /estado: base, pey, avisos, respaldo, copias y latencia. Nada de ningún negocio."""
    return JSONResponse(await health.estado(), headers={"Cache-Control": "no-store"})


@router.get("/api/time")
async def server_time() -> dict:
    """Hora del servidor en ms: las bocinas ajustan su reloj con esto para reportar cuándo sonó un pago."""
    return {"serverMs": timeutil.now_ms()}


@router.get("/api/latency")
async def latency_stats() -> dict:
    """Del aviso de pey a que la bocina suena: mediana y p95 de los últimos 7 días (sin datos de ningún negocio)."""
    return latency.stats()


@router.get("/api/status")
async def status() -> dict:
    return {
        "pey": bool(config.PEY_API_KEY),
        "webhookSecret": bool(config.PEY_WEBHOOK_SECRET),
        "elevenlabs": bool(config.ELEVENLABS_API_KEY),
        "claude": bool(config.ANTHROPIC_API_KEY),
        "allowSimulation": config.ALLOW_SIMULATION,
        "persistentStorage": db.storage_is_persistent(),
        "chargeExpiration": config.CHARGE_EXPIRATION,
        "timezone": config.BUSINESS_TZ,
        "recoveryPollSeconds": config.RECOVERY_POLL_SECONDS,
        "webhookPath": "/webhooks/pey",
        # Voz pregenerada: si están todos los audios de esta voz, el navegador arma los anuncios con ellos
        "voice": {"id": config.ELEVENLABS_VOICE_ID, "clips": voice.available()},
        # La cuenta demo es pública a propósito: se muestra en /app en computadora para que cualquiera entre
        "demo": {"phone": config.DEMO_PHONE, "pin": config.DEMO_PIN, "name": config.DEMO_FIRST_NAME,
                 "pushPerSession": config.DEMO_PUSH_PER_SESSION, "pushMaxAmount": config.DEMO_PUSH_MAX_AMOUNT}
        if config.DEMO_PHONE and config.DEMO_PIN else None,
    }
