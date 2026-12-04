"""Respaldo diario de la base SQLite (en el mismo volumen) y restauración al arrancar.

- Una copia al día: `<BACKUP_DIR>/bocina-AAAA-MM-DD.db` (fecha en la zona del negocio). Se hace al arrancar
  si hoy no hay copia y luego se revisa cada hora. Usa la API de respaldo de SQLite: copia consistente aunque
  el servidor esté escribiendo (webhooks), sin detenerlo.
- Cada copia se verifica con `PRAGMA integrity_check`; si sale mal se borra y se reintenta en la siguiente vuelta.
- Se guardan las últimas BACKUP_KEEP_DAILY copias diarias y, además, la más reciente de cada una de las
  BACKUP_KEEP_WEEKLY semanas anteriores a esas. Con 7 y 4 se puede volver hasta ~5 semanas atrás.
- Restaurar: definir RESTORE_BACKUP=<archivo> y reiniciar. Antes de nada se guarda la base actual como
  `bocina-antes-de-restaurar-<hora>.db`. Una marca evita restaurar dos veces si se olvida quitar la variable.

Ojo: una copia en el mismo volumen protege de un error o una migración mala, no de perder el volumen.
Para eso hay que bajar una copia fuera de Railway (GET /api/admin/backups/latest) o usar los respaldos de Railway.
"""

import asyncio
import logging
import os
import re
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

from app import config, timeutil

log = logging.getLogger("bocina")

NAME = re.compile(r"^bocina-(\d{4}-\d{2}-\d{2})\.db$")
CHECK_EVERY = 3600


def backup_dir() -> Path:
    return Path(config.BACKUP_DIR) if config.BACKUP_DIR else Path(config.DB_PATH).parent / "backups"


def _today() -> date:
    return timeutil.local(timeutil.now_ts()).date()


def list_backups() -> list[tuple[date, Path]]:
    """Copias diarias, la más reciente primero."""
    d = backup_dir()
    if not d.is_dir():
        return []
    out = [(date.fromisoformat(m.group(1)), p) for p in d.iterdir() if (m := NAME.match(p.name))]
    return sorted(out, reverse=True)


def make_backup(day: date | None = None) -> Path | None:
    """Copia de la base de hoy, si todavía no existe. Devuelve la ruta nueva (None si ya había)."""
    day = day or _today()
    d = backup_dir()
    d.mkdir(parents=True, exist_ok=True)
    final = d / f"bocina-{day.isoformat()}.db"
    if final.exists():
        return None
    tmp = d / f".{final.name}.tmp"
    tmp.unlink(missing_ok=True)
    src = sqlite3.connect(config.DB_PATH, timeout=30)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
        ok = dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        dst.close()
        src.close()
    if not ok:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("la copia no pasó integrity_check")
    os.replace(tmp, final)  # atómico: nunca queda una copia a medias con el nombre final
    return final


def prune(keep_daily: int | None = None, keep_weekly: int | None = None) -> list[Path]:
    """Borra las copias que ya no hacen falta. Devuelve las borradas."""
    keep_daily = config.BACKUP_KEEP_DAILY if keep_daily is None else keep_daily
    keep_weekly = config.BACKUP_KEEP_WEEKLY if keep_weekly is None else keep_weekly
    backups = list_backups()
    keep = {p for _, p in backups[:keep_daily]}
    seen = {day.isocalendar()[:2] for day, _ in backups[:keep_daily]}  # semanas que ya cubren las diarias
    weekly = 0
    for day, p in backups[keep_daily:]:
        week = day.isocalendar()[:2]
        if week not in seen and weekly < keep_weekly:
            seen.add(week)  # la más reciente de esa semana
            keep.add(p)
            weekly += 1
    removed = [p for _, p in backups if p not in keep]
    for p in removed:
        p.unlink(missing_ok=True)
    return removed


def run_once() -> Path | None:
    made = make_backup()
    removed = prune()
    if made:
        log.info("Respaldo de la base: %s (%d KB)%s", made.name, made.stat().st_size // 1024,
                 f"; borradas {len(removed)} copias viejas" if removed else "")
    return made


async def run() -> None:
    while True:
        try:
            await asyncio.to_thread(run_once)  # no frena los webhooks mientras copia
        except Exception:
            log.exception("Respaldo de la base: falló (se reintenta en una hora)")
        await asyncio.sleep(CHECK_EVERY)


def restore_if_requested() -> bool:
    """Si RESTORE_BACKUP nombra una copia, la pone en lugar de la base. Se llama antes de abrir la base."""
    name = config.RESTORE_BACKUP
    if not name:
        return False
    d = backup_dir()
    src = d / Path(name).name  # solo un nombre de archivo dentro de la carpeta de respaldos
    marker = d / f".restaurado-{src.name}"
    if marker.exists():
        log.warning("RESTORE_BACKUP=%s ya se restauró antes; no se repite. Quita la variable en Railway.", name)
        return False
    if not src.is_file():
        log.error("RESTORE_BACKUP=%s no existe en %s; arranco con la base actual", name, d)
        return False
    db = Path(config.DB_PATH)
    if db.exists():
        # La copia de seguridad de la base actual también pasa por la API de SQLite (incluye lo que esté en el WAL)
        stamp = datetime.fromtimestamp(timeutil.now_ts(), timeutil.tz()).strftime("%Y%m%d-%H%M%S")
        keep = d / f"bocina-antes-de-restaurar-{stamp}.db"
        src_conn, dst_conn = sqlite3.connect(db), sqlite3.connect(keep)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()
    for extra in (db.with_name(db.name + "-wal"), db.with_name(db.name + "-shm")):
        extra.unlink(missing_ok=True)
    shutil.copyfile(src, db)
    marker.write_text(f"{timeutil.now_ts()}\n")
    log.warning("Base restaurada desde %s. Quita RESTORE_BACKUP en Railway.", src.name)
    return True
