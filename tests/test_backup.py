"""Respaldo diario de la base: copia consistente, retención, descarga del admin y restaurar al arrancar."""

import gc
import sqlite3
from datetime import date, timedelta

import pytest
from conftest import NOW, payment, qr_payment, sign_and_post

from app import backup, config
from app.db import connect

TOKEN = "admin-token-de-prueba-largo-123456"
H = {"Authorization": f"Bearer {TOKEN}"}


def rows(path, sql="SELECT transaction_id FROM payments") -> list:
    conn = sqlite3.connect(path)
    try:
        return [r[0] for r in conn.execute(sql)]
    finally:
        conn.close()


def fake_backups(days: list[date]) -> None:
    d = backup.backup_dir()
    d.mkdir(parents=True, exist_ok=True)
    for day in days:
        (d / f"bocina-{day.isoformat()}.db").write_bytes(b"x")


def test_daily_backup_is_a_consistent_copy(client):
    sign_and_post(client, qr_payment("TX1", 85))

    made = backup.make_backup()

    assert made.name == "bocina-2026-11-25.db"  # fecha de Ciudad de México (NOW = 03:46 del 25 ahí)
    assert made.parent == backup.backup_dir() and made.parent.name == "backups"
    assert rows(made) == ["TX1"]  # el pago está aunque siga en el WAL
    assert rows(made, "PRAGMA integrity_check") == ["ok"]


def test_only_one_backup_per_day(client):
    first = backup.make_backup()
    sign_and_post(client, qr_payment("TX2", 10))

    assert backup.make_backup() is None
    assert rows(first) == []  # la copia de hoy no se reescribe


def test_retention_keeps_7_daily_and_4_weekly(client):
    today = date(2026, 11, 24)  # martes
    fake_backups([today - timedelta(days=i) for i in range(60)])

    removed = backup.prune()

    kept = [d for d, _ in backup.list_backups()]
    assert kept[:7] == [today - timedelta(days=i) for i in range(7)]
    weekly = kept[7:]
    assert len(weekly) == 4 and len({d.isocalendar()[:2] for d in weekly}) == 4
    # Las diarias llegan al miércoles 18 (semana del 16 al 22); después, el domingo de cada semana anterior
    assert weekly == [date(2026, 11, 15), date(2026, 11, 8), date(2026, 11, 1), date(2026, 10, 25)]
    assert len(removed) == 60 - 11


def test_prune_ignores_files_that_are_not_daily_backups(client):
    d = backup.backup_dir()
    d.mkdir(parents=True)
    (d / "bocina-antes-de-restaurar-20261124-120000.db").write_bytes(b"x")
    (d / "notas.txt").write_text("hola")
    fake_backups([date(2026, 1, 1) + timedelta(days=i) for i in range(30)])

    backup.prune()

    assert (d / "bocina-antes-de-restaurar-20261124-120000.db").exists() and (d / "notas.txt").exists()


def test_restore_replaces_the_database_once_and_keeps_the_old_one(client, monkeypatch):
    sign_and_post(client, qr_payment("TX_VIEJO", 50))
    good = backup.make_backup()
    sign_and_post(client, qr_payment("TX_DESPUES", 20, paid_at=NOW + 60), webhook_id="msg_2")
    monkeypatch.setattr(config, "RESTORE_BACKUP", good.name)
    gc.collect()  # en Windows una conexión sin cerrar bloquea el -wal; en producción se restaura antes de abrir la base

    assert backup.restore_if_requested() is True

    assert payment("TX_VIEJO") and payment("TX_DESPUES") is None
    before = list(backup.backup_dir().glob("bocina-antes-de-restaurar-*.db"))
    assert len(before) == 1 and sorted(rows(before[0])) == ["TX_DESPUES", "TX_VIEJO"]  # nada se pierde
    # Si se olvida quitar la variable, el siguiente arranque no vuelve a restaurar
    sign_and_post(client, qr_payment("TX_NUEVO", 5, paid_at=NOW + 120), webhook_id="msg_3")
    assert backup.restore_if_requested() is False
    assert payment("TX_NUEVO")


def test_restore_with_a_missing_file_keeps_the_database(client, monkeypatch):
    sign_and_post(client, qr_payment("TX1", 50))
    monkeypatch.setattr(config, "RESTORE_BACKUP", "../../etc/passwd")

    assert backup.restore_if_requested() is False
    assert payment("TX1")


@pytest.fixture
def admin(client, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_TOKEN", TOKEN)
    return client


def test_admin_lists_and_downloads_backups(admin, anon):
    sign_and_post(admin, qr_payment("TX1", 85))
    r = admin.post("/api/admin/backups", headers=H)
    assert r.status_code == 200 and r.json()["created"] == "bocina-2026-11-25.db"

    listed = admin.get("/api/admin/backups", headers=H).json()["backups"]
    assert [b["name"] for b in listed] == ["bocina-2026-11-25.db"]
    latest = admin.get("/api/admin/backups/latest", headers=H)
    assert latest.status_code == 200 and latest.content[:15] == b"SQLite format 3"
    assert admin.get("/api/admin/backups/bocina-2026-11-25.db", headers=H).content == latest.content
    assert admin.get("/api/admin/backups/..%2Ftest.db", headers=H).status_code == 404
    assert anon.get("/api/admin/backups/latest").status_code == 401  # sin token, nada


def test_backup_survives_while_the_server_writes(client):
    # La copia toma un estado consistente: o tiene el pago completo o no lo tiene, nunca a medias
    for i in range(20):
        sign_and_post(client, qr_payment(f"TX{i}", i + 1, paid_at=NOW + i), webhook_id=f"msg_{i}")
    made = backup.make_backup()
    with connect() as conn:
        live = conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
    assert len(rows(made)) == live == 20
