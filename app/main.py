"""
Bocina CoDi — la caja que te dice en voz alta cuando te pagaron.

Dos formas de cobrar con pey/CoDi:
  * QR FIJO   (amount=0, sin expiración): el cliente escanea y pone el monto. Como en las
                tienditas de India. Un solo QR recibe muchos pagos.
  * CON MONTO (amount>0): un QR por cobro, para tickets grandes, pedidos o proveedores.

La confirmación sale de un webhook de pey con firma válida (Standard Webhooks). Si el webhook no
llega, el respaldo (recovery.py) consulta a pey y recupera el pago. Cada pago se guarda una sola vez
en la tabla `payments`, con su transactionId como clave.

Módulos:
  config     variables de entorno            db         tablas y migraciones
  timeutil   horas en la zona del negocio    speech     montos y frases habladas
  pey        cliente de la API de pey        payments   registrar, anunciar e historial
  auth       celular + PIN, sesiones, bocinas merchants  alta en pey, activación y demo
  recovery   respaldo del webhook            events     SSE a las pantallas
  backup     copia diaria de la base y restaurar
  routes/    endpoints HTTP
"""

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app import backup, config, db, merchants
from app.recovery import recovery
from app.routes import account, admin, charges, history, links, pages, system, voice, waitlist, webhooks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bocina")


@asynccontextmanager
async def lifespan(_: FastAPI):
    backup.restore_if_requested()  # antes de abrir la base
    db.init_db()
    merchants.seed_demo()
    if not db.storage_is_persistent():
        log.warning(
            "⚠ La base de datos (%s) NO está en un volumen: el historial de pagos se borrará en cada despliegue. "
            "En Railway agrega un volumen en /data y define DB_PATH=/data/bocina.db.", config.DB_PATH,
        )
    log.info("Zona horaria del negocio: %s", config.BUSINESS_TZ)
    tasks = []
    if config.PEY_API_KEY and config.RECOVERY_POLL_SECONDS > 0:
        tasks.append(asyncio.create_task(recovery.run()))
        log.info("Respaldo del webhook: cada %d s mientras haya pantallas conectadas", config.RECOVERY_POLL_SECONDS)
    if config.BACKUP_ENABLED:
        tasks.append(asyncio.create_task(backup.run()))
        log.info("Respaldo diario de la base en %s", backup.backup_dir())
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Bocina CoDi", lifespan=lifespan)


@app.middleware("http")
async def revalidate_static(request: Request, call_next):
    """Los JS/CSS propios se revalidan (304 si no cambiaron); three.js sí se cachea."""
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/static/voice/") and path.endswith(".mp3"):
        # los audios se piden con ?v=<hash>: si se regeneran cambia la URL, así que se pueden guardar para siempre
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif path.startswith("/static/vendor/"):
        # three.js y GSAP no cambian entre despliegues
        response.headers["Cache-Control"] = "public, max-age=604800"
    elif path.startswith("/static/landing/") and path.endswith((".webp", ".mp4", ".png")):
        response.headers["Cache-Control"] = "public, max-age=86400"
    elif path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


# Comprime HTML/CSS/JS/SVG. Starlette no comprime text/event-stream, así que los avisos en vivo no se retrasan.
app.add_middleware(GZipMiddleware, minimum_size=1024)

for module in (system, account, admin, charges, links, history, webhooks, voice, waitlist, pages):
    app.include_router(module.router)
app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
