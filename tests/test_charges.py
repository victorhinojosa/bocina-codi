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
