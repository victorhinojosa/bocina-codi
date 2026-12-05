"""Demo sin iniciar sesión: su propia cookie, nunca toca la sesión de tu negocio, y regresa del link de pago."""

import pytest
from conftest import add_merchant

from app import auth, config, pey

DEMO = {"X-Din-Demo": "1"}
HTTPS = {"x-forwarded-proto": "https", "host": "din.example.com"}


@pytest.fixture
def lupita(anon):
    """Navegador de un negocio real (Lupita) con su sesión abierta."""
    add_merchant(phone="5511112222")
    assert anon.post("/api/auth/login", json={"phone": "5511112222", "pin": "730146"}).status_code == 200
    return anon


def test_demo_page_gives_the_demo_session_without_login(anon):
    r = anon.get("/demo")

    assert r.status_code == 200 and auth.DEMO_COOKIE in anon.cookies
    me = anon.get("/api/me", headers=DEMO).json()
    assert me["merchant"]["isDemo"] is True and me["role"] == "owner"
    assert anon.get("/api/fixed-qr", headers=DEMO).status_code == 200


def test_the_demo_never_replaces_your_own_session(lupita):
    lupita.get("/demo")

    assert lupita.get("/api/me", headers=DEMO).json()["merchant"]["isDemo"] is True
    assert lupita.get("/api/me").json()["merchant"]["businessName"] == "Tortas Lupita"  # tu cuenta sigue igual


def test_your_session_never_leaks_into_the_demo(lupita):
    # Sin cookie del demo, una llamada del demo no usa tu sesión: pide entrar
    assert lupita.get("/api/me", headers=DEMO).status_code == 401


def test_leaving_the_demo_keeps_you_logged_in(lupita):
    lupita.get("/demo")

    lupita.post("/api/auth/logout", headers=DEMO)

    assert lupita.get("/api/me", headers=DEMO).status_code == 401
    assert lupita.get("/api/me").status_code == 200


def test_demo_query_param_works_for_pages_and_live_events(anon):
    r = anon.get("/app?demo=1")
    assert r.status_code == 200 and auth.DEMO_COOKIE in anon.cookies
    assert anon.get("/api/me?demo=1").json()["merchant"]["isDemo"] is True


def test_a_real_session_in_the_demo_cookie_is_ignored(lupita):
    # Aunque alguien copie su cookie de negocio a din_demo, el demo solo acepta sesiones de la cuenta demo
    lupita.cookies.set(auth.DEMO_COOKIE, lupita.cookies.get(auth.SESSION_COOKIE))
    assert lupita.get("/api/me", headers=DEMO).status_code == 401


def test_no_demo_configured_still_serves_the_page(anon, monkeypatch):
    from app.db import connect
    with connect() as conn:
        conn.execute("UPDATE merchants SET is_demo = 0")
    r = anon.get("/demo")
    assert r.status_code == 200 and auth.DEMO_COOKIE not in anon.cookies


def test_each_demo_visitor_gets_its_own_push_limit(anon, monkeypatch):
    async def push(amount, phone, concept, expiration, metadata, bank_account_id=None):
        return {"transactionId": f"PN{phone}{amount}", "codiId": "C1"}
    monkeypatch.setattr(pey, "push", push)
    anon.get("/demo")
    for i in range(config.DEMO_PUSH_PER_SESSION):
        assert anon.post("/api/push", json={"amount": 0.01, "phone": f"551234560{i}"}, headers=DEMO).status_code == 200

    r = anon.post("/api/push", json={"amount": 0.01, "phone": "5512345699"}, headers=DEMO)

    assert r.status_code == 429 and r.json()["detail"]["code"] == "demo_limit"


def test_demo_link_brings_the_payer_back_to_the_demo(anon, monkeypatch):
    calls = []

    async def create(amount, success_url, back_url, reference, metadata):
        calls.append((amount, success_url, back_url))
        return {"id": "PL1", "url": "https://pay.pey.mx/l/PL1"}
    monkeypatch.setattr(pey, "create_payment_link", create)
    anon.get("/demo")

    r = anon.post("/api/links", json={"amount": 0.01, "returnTo": "demo"}, headers={**DEMO, **HTTPS})

    assert r.status_code == 200, r.text
    assert calls == [(0.01, "https://din.example.com/demo?pagado=1", "https://din.example.com/demo")]


def test_return_to_demo_is_only_for_the_demo_account(lupita, monkeypatch):
    calls = []

    async def create(amount, success_url, back_url, reference, metadata):
        calls.append(success_url)
        return {"id": "PL1", "url": "https://pay.pey.mx/l/PL1"}
    monkeypatch.setattr(pey, "create_payment_link", create)
    r = lupita.post("/api/links", json={"amount": 10, "returnTo": "elsewhere"}, headers=HTTPS)
    assert r.status_code == 422  # solo "demo" es válido
