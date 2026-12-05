"""Salud del servicio para /healthz (Railway) y la página pública /estado.

Público a propósito: dice si Din funciona, nunca nada de un negocio (ni montos, ni cuántos pagos).
"""

import os
import time

import httpx

from app import backup, config, db, latency, timeutil
from app.db import connect
from app.recovery import recovery

STARTED = int(time.time())  # cuándo arrancó este proceso (cada despliegue lo reinicia)
PEY_CACHE_SECONDS = 60
_pey_cache: dict = {"at": 0.0, "value": None}


def database_ok() -> bool:
    try:
        with connect() as conn:
            conn.execute("SELECT 1").fetchone()
        return True
    except Exception:
        return False


async def pey_check() -> dict:
    """¿Contesta pey? Una petición sin llave a su dirección base (cualquier respuesta HTTP sirve), cacheada 60 s
    para que recargar /estado no le pegue a pey."""
    if not config.PEY_API_KEY:
        return {"ok": None, "ms": None}
    if time.monotonic() - _pey_cache["at"] < PEY_CACHE_SECONDS and _pey_cache["value"]:
        return _pey_cache["value"]
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=4) as client:
            r = await client.get(config.PEY_BASE_URL)
        value = {"ok": r.status_code < 500, "ms": round((time.monotonic() - t0) * 1000)}
    except httpx.HTTPError:
        value = {"ok": False, "ms": None}
    _pey_cache.update(at=time.monotonic(), value=value)
    return value


def _delivery_24h() -> dict:
    """De los pagos reales de las últimas 24 h, qué parte llegó por el aviso de pey y qué parte la trajo el respaldo.
    Solo porcentajes, y solo con 5 pagos o más (con menos se podría adivinar la actividad de un negocio)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT source, COUNT(*) AS n FROM payments WHERE simulated=0 AND created_at >= ? GROUP BY source",
            (timeutil.now_ts() - 86400,)).fetchall()
    counts = {r["source"]: r["n"] for r in rows}
    total = sum(counts.values())
    if total < 5:
        return {"enough": False, "webhookPct": None, "recoveryPct": None}
    rec = round(counts.get("recovery", 0) / total * 100)
    return {"enough": True, "webhookPct": 100 - rec, "recoveryPct": rec}


def _last_webhook() -> int | None:
    with connect() as conn:
        return conn.execute("SELECT MAX(received_at) FROM webhook_events").fetchone()[0]


async def estado() -> dict:
    db_ok = database_ok()
    pey = await pey_check()
    recovery_on = bool(config.PEY_API_KEY) and config.RECOVERY_POLL_SECONDS > 0
    recovery_failing = recovery.failures >= 3
    backups = backup.list_backups() if config.BACKUP_ENABLED else []
    last_backup = backups[0][0] if backups else None
    backup_stale = config.BACKUP_ENABLED and (last_backup is None or (timeutil.local(timeutil.now_ts()).date() - last_backup).days > 1)
    problems = [name for name, bad in (("database", not db_ok), ("pey", pey["ok"] is False),
                                       ("recovery", recovery_on and recovery_failing)) if bad]
    return {
        "ok": not problems,
        "problems": problems,
        "checkedAt": timeutil.now_ts(),
        "upSince": STARTED,
        "version": (os.getenv("RAILWAY_GIT_COMMIT_SHA") or "")[:7] or None,
        "checks": {
            "database": {"ok": db_ok, "persistent": db.storage_is_persistent()},
            "pey": pey,
            "webhooks": {"configured": bool(config.PEY_WEBHOOK_SECRET), "lastAt": _last_webhook() if db_ok else None},
            "recovery": {"on": recovery_on, "lastRun": int(recovery.last_run) or None, "failing": recovery_failing,
                         "everySeconds": config.RECOVERY_POLL_SECONDS},
            "backups": {"enabled": config.BACKUP_ENABLED, "lastDate": last_backup.isoformat() if last_backup else None,
                        "count": len(backups), "stale": backup_stale},
        },
        "delivery24h": _delivery_24h() if db_ok else {"enough": False, "webhookPct": None, "recoveryPct": None},
        "latency": latency.stats() if db_ok else None,
    }
