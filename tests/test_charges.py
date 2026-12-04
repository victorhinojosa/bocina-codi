"""Cobrar: cuánto dura cada QR y los límites del cobro al celular."""

import pytest
from conftest import add_merchant

from app import config, pey


@pytest.fixture
def fake_pey(monkeypatch):
    calls = {"qr": [], "push": []}

    async def create_qr(amount, concept, expiration, bank_account_id=None):
        calls["qr"].append({"amount": amount, "expiration": expiration, "bank": bank_account_id})
        n = len(calls["qr"])
        return f"QR{n}", f"QRSTRING{n}", "1"

    async def push(amount, phone, concept, expiration, metadata, bank_account_id=None):
        calls["push"].append({"amount": amount, "phone": phone, "bank": bank_account_id})
        return {"transactionId": f"PN{len(calls['push'])}", "codiId": "C1"}

    monkeypatch.setattr(pey, "create_qr", create_qr)
    monkeypatch.setattr(pey, "push", push)
    return calls


def login_as_lupita(anon) -> None:
    add_merchant(phone="5511112222")
    assert anon.post("/api/auth/login", json={"phone": "5511112222", "pin": "730146"}).status_code == 200


# --- expiración ------------------------------------------------------------------
def test_amount_qr_expires_after_the_server_setting(client, fake_pey):
    r = client.post("/api/charges", json={"amount": 85})

    assert r.status_code == 200, r.text
    assert fake_pey["qr"][-1]["expiration"] == config.CHARGE_EXPIRATION == 900
    assert r.json()["expiration"] == 900  # la App muestra la cuenta regresiva con esto


def test_app_cannot_choose_the_expiration_anymore(client, fake_pey):
    # Una App vieja que todavía manda `expiration: 0` (no expira) recibe el valor del servidor
    r = client.post("/api/charges", json={"amount": 85, "expiration": 0})

    assert r.status_code == 200, r.text
    assert fake_pey["qr"][-1]["expiration"] == 900


def test_fixed_qr_never_expires(anon, fake_pey):
    login_as_lupita(anon)

    r = anon.post("/api/fixed-qr", json={"name": "Tortas Lupita"})

    assert r.status_code == 200, r.text
    assert fake_pey["qr"][-1] == {"amount": 0, "expiration": 0, "bank": "BA_LUPITA"}


# --- límites del cobro al celular (todos los negocios) ------------------------------
def send_push(c, phone="5512345678", amount=120):
    return c.post("/api/push", json={"amount": amount, "phone": phone})


def test_real_merchant_has_no_demo_limits(anon, fake_pey):
    login_as_lupita(anon)

    r = send_push(anon, amount=2500)  # más que el máximo de la demo ($50)

    assert r.status_code == 200, r.text
    assert fake_pey["push"][-1] == {"amount": 2500, "phone": "5512345678", "bank": "BA_LUPITA"}


def test_push_burst_is_limited_per_minute(anon, fake_pey, clock):
    login_as_lupita(anon)
    for i in range(config.PUSH_PER_MINUTE):
        assert send_push(anon, phone=f"55123400{i:02d}").status_code == 200

    r = send_push(anon, phone="5512349999")

    assert r.status_code == 429 and r.json()["detail"]["code"] == "push_limit"
    assert len(fake_pey["push"]) == config.PUSH_PER_MINUTE  # no llegó a pey
    clock.now += 61
    assert send_push(anon, phone="5512349999").status_code == 200


def test_same_customer_gets_at_most_four_requests_per_hour(anon, fake_pey, clock):
    login_as_lupita(anon)
    for _ in range(config.PUSH_PER_PHONE_HOUR):
        assert send_push(anon).status_code == 200
        clock.now += 61

    r = send_push(anon)

    assert r.status_code == 429 and "este número" in r.json()["detail"]["message"]
    assert send_push(anon, phone="5598765432").status_code == 200  # otro cliente sí
    clock.now += 3600
    assert send_push(anon).status_code == 200


def test_daily_push_limit(anon, fake_pey, clock, monkeypatch):
    monkeypatch.setattr(config, "PUSH_PER_DAY", 3)
    login_as_lupita(anon)
    for i in range(3):
        assert send_push(anon, phone=f"55123400{i:02d}").status_code == 200

    r = send_push(anon, phone="5512349999")

    assert r.status_code == 429 and "de hoy" in r.json()["detail"]["message"]


def test_limits_are_per_merchant(anon, client, fake_pey):
    login_as_lupita(anon)
    for i in range(config.PUSH_PER_MINUTE):
        assert send_push(anon, phone=f"55123400{i:02d}").status_code == 200

    # La demo (otro negocio) no se ve afectada por los cobros de Lupita
    assert send_push(client, amount=20).status_code == 200
