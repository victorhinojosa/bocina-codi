"""/healthz para Railway y /estado público: dicen si Din funciona, nunca nada de un negocio."""

import json

import pytest
from conftest import NOW, demo_ids, qr_payment, sign_and_post

from app import health
from app.db import connect


@pytest.fixture
def pey_up(monkeypatch):
    async def check():
        return {"ok": True, "ms": 42}
    monkeypatch.setattr(health, "pey_check", check)


def test_healthz(anon):
    r = anon.get("/healthz")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_healthz_fails_when_the_database_does_not_open(anon, monkeypatch):
    monkeypatch.setattr(health, "database_ok", lambda: False)
    assert anon.get("/healthz").status_code == 503


def test_estado_all_good(anon, pey_up):
    e = anon.get("/api/estado").json()
    assert e["ok"] is True and e["problems"] == []
    assert e["checks"]["database"] == {"ok": True, "persistent": True}
    assert e["checks"]["pey"] == {"ok": True, "ms": 42}
    assert e["checks"]["webhooks"] == {"configured": True, "lastAt": None}
    assert e["checks"]["backups"]["enabled"] is False  # las pruebas las apagan
    assert e["delivery24h"] == {"enough": False, "webhookPct": None, "recoveryPct": None}
    assert e["latency"]["samples"] == 0


def test_pey_down_is_a_problem(anon, monkeypatch):
    async def down():
        return {"ok": False, "ms": None}
    monkeypatch.setattr(health, "pey_check", down)
    e = anon.get("/api/estado").json()
    assert e["ok"] is False and e["problems"] == ["pey"]


def test_shows_the_last_webhook_and_how_payments_arrived_without_amounts(client, anon, pey_up):
    sign_and_post(client, qr_payment("TX1", 1234.56, qr_id="QR-ESTADO"), webhook_id="msg_e1")
    mid, sid = demo_ids()
    with connect() as conn:
        for i in range(5):
            conn.execute("INSERT INTO payments (transaction_id, kind, amount, paid_at, created_at, simulated, source,"
                         " merchant_id, store_id) VALUES (?, 'fixed', 777, ?, ?, 0, ?, ?, ?)",
                         (f"R{i}", NOW, NOW, "recovery" if i == 0 else "webhook", mid, sid))

    r = anon.get("/api/estado")
    e = r.json()

    assert e["checks"]["webhooks"]["lastAt"] == NOW
    assert e["delivery24h"] == {"enough": True, "webhookPct": 83, "recoveryPct": 17}
    body = r.text
    assert "1234" not in body and "777" not in body and "Ramón" not in body and mid not in body


def test_pey_check_is_cached_and_does_not_need_the_key(monkeypatch):
    import asyncio

    calls = []

    class FakeClient:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def get(self, url, **kw):
            calls.append((url, kw))
            return type("R", (), {"status_code": 401})()  # sin llave pey contesta 401: está arriba

    monkeypatch.setattr(health.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(health.config, "PEY_API_KEY", "k")
    monkeypatch.setattr(health, "_pey_cache", {"at": 0.0, "value": None})

    first = asyncio.run(health.pey_check())
    second = asyncio.run(health.pey_check())

    assert first["ok"] is True and second == first and len(calls) == 1
    assert calls[0][1] == {}  # no manda la llave ni ningún header


def test_pey_not_configured_is_not_a_problem(monkeypatch):
    import asyncio
    monkeypatch.setattr(health.config, "PEY_API_KEY", "")
    assert asyncio.run(health.pey_check()) == {"ok": None, "ms": None}


def test_status_page_is_public(anon):
    r = anon.get("/estado")
    assert r.status_code == 200 and "Estado del servicio" in r.text


def test_estado_has_no_merchant_fields(anon, pey_up):
    keys = json.dumps(anon.get("/api/estado").json()).lower()
    for word in ("merchant", "business", "phone", "clabe", "amount", "total"):
        assert word not in keys
