"""Pruebas de punta a punta: un servidor Din real en otro proceso, Chromium con Playwright y webhooks firmados.

Corren solo si las pides: python -m pytest tests/e2e
(pip install -r requirements-e2e.txt && python -m playwright install chromium).
Un `pytest` a secas no las colecciona: la API síncrona de Playwright deja un event loop corriendo
toda la sesión y las pruebas que usan asyncio.run() fallarían después.
"""

import base64
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from standardwebhooks.webhooks import Webhook

try:
    import playwright  # noqa: F401
    HAS_PLAYWRIGHT = True
except ModuleNotFoundError:
    HAS_PLAYWRIGHT = False

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def pytest_ignore_collect(collection_path, config):
    """Solo con Playwright instalado y si la corrida nombra tests/e2e (o algo dentro)."""
    if not collection_path.name.startswith("test_"):
        return None
    asked = any(HERE == Path(a.split("::")[0]).resolve() or HERE in Path(a.split("::")[0]).resolve().parents
                for a in config.args)
    return True if not (HAS_PLAYWRIGHT and asked) else None


DEMO_PHONE, DEMO_PIN = "5500000001", "482915"
FIXED_QR_ID = "QR-E2E-FIJO"
SECRET = "whsec_" + base64.b64encode(b"bocina-e2e-secret-32-bytes-long!").decode()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    """URL de un Din real con base temporal y pey falso (tests/e2e/serve.py)."""
    port = _free_port()
    env = {**os.environ,
           "DB_PATH": str(tmp_path_factory.mktemp("e2e") / "din.db"),
           "PEY_API_KEY": "", "ANTHROPIC_API_KEY": "", "ELEVENLABS_API_KEY": "", "DEPOSIT_ACCOUNT_LABEL": "",
           "PEY_WEBHOOK_SECRET": SECRET,
           "DEMO_PHONE": DEMO_PHONE, "DEMO_PIN": DEMO_PIN, "BUSINESS_NAME": "Abarrotes Ramón",
           "FIXED_QR_ID": FIXED_QR_ID, "FIXED_QR_STRING": "https://codi.e2e.invalid/fijo",
           "PUBLIC_URL": "https://din.e2e.invalid",  # pey exige HTTPS para regresar del link
           "ALLOW_SIMULATION": "false", "BACKUP_ENABLED": "false", "RECOVERY_POLL_SECONDS": "0",
           "BUSINESS_TZ": "America/Mexico_City"}
    log_path = tmp_path_factory.mktemp("e2e-log") / "server.log"
    log = open(log_path, "w", encoding="utf-8")  # el registro del servidor; se muestra si no arranca
    proc = subprocess.Popen([sys.executable, str(HERE / "serve.py"), str(port)], cwd=ROOT, env=env,
                            stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 30
    while True:
        try:
            if httpx.get(base + "/api/status", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        if proc.poll() is not None or time.time() > deadline:
            proc.kill()
            log.close()
            raise RuntimeError("El servidor de pruebas no arrancó:\n" + log_path.read_text(encoding="utf-8")[-3000:])
        time.sleep(0.2)
    yield base
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
    log.close()


_n = iter(range(1, 1_000_000))


@pytest.fixture
def webhook(server):
    """Manda un webhook firmado como lo haría pey. Devuelve el instante en que se mandó (time.monotonic())."""
    def send(payload: dict) -> float:
        body = json.dumps(payload)
        msg_id = f"msg_e2e_{next(_n)}"
        now = datetime.now(timezone.utc)
        headers = {"webhook-id": msg_id, "webhook-timestamp": str(int(now.timestamp())),
                   "webhook-signature": Webhook(SECRET).sign(msg_id, now, body), "content-type": "application/json"}
        sent = time.monotonic()
        r = httpx.post(server + "/webhooks/pey", content=body, headers=headers, timeout=10)
        assert r.status_code == 200, r.text
        return sent
    return send


def fixed_payment(tx_id: str, amount: float) -> dict:
    return {"type": "codi.qr.payment_received", "transactionId": tx_id, "codiQrId": FIXED_QR_ID, "amount": amount,
            "datePaid": int(time.time()), "concept": "Abarrotes Ramón", "numRef": "1",
            "metadata": {"bankCode": 40012, "clabe": "012180000000000001", "trackingKey": "TRK" + tx_id}}


def push_payment(charge_id: str, amount: float) -> dict:
    return {"type": "codi.pn.payment_received", "transactionId": charge_id, "amount": amount,
            "datePaid": int(time.time()), "metadata": {"bankCode": 40012}}


def link_payment(link_id: str, tx_id: str, amount: float) -> dict:
    return {"type": "payment_link.status_updated", "paymentLinkId": link_id, "status": "PAID", "remainingAmount": 0,
            "transactions": [{"transactionId": tx_id, "paymentMethod": "CODI", "datePaid": int(time.time()),
                              "amount": amount, "amountBreakdown": {"base": amount, "tip": 0, "fee": 0},
                              "applicationFee": 0, "metadata": {}}]}


@pytest.fixture
def browser_context_args(browser_context_args):
    return {**browser_context_args, "locale": "es-MX", "timezone_id": "America/Mexico_City"}


# Con --tracing (como corre CI), Playwright deja cada iframe nuevo como si el visitante ya lo hubiera tocado:
# navigator.userActivation.hasBeenActive amanece en true. La bocina lee eso para saber si ya puede sonar, así que
# daba el sonido por desbloqueado y no mostraba "Toca para empezar" (solo fallaba con trazas). Aquí cada página
# responde como la de un visitante nuevo: false hasta su primer toque o tecla de verdad.
FRESH_VISITOR = """
(() => {
  const ua = navigator.userActivation;
  if (!ua) return;
  let touched = false;
  for (const ev of ["pointerdown", "keydown", "touchstart"])
    addEventListener(ev, (e) => { if (e.isTrusted) touched = true; }, { capture: true });
  Object.defineProperty(ua, "hasBeenActive", { configurable: true, get: () => touched });
})();
"""


@pytest.fixture(autouse=True)
def _fresh_visitor(request):
    if "page" in request.fixturenames:
        request.getfixturevalue("context").add_init_script(FRESH_VISITOR)


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    # la bocina usa Web Audio; sin esto Chromium sin pantalla puede negarse a sonar
    return {**browser_type_launch_args, "args": ["--autoplay-policy=no-user-gesture-required"]}
