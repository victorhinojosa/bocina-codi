"""Din de verdad (uvicorn, SQLite, SSE, webhooks firmados) pero con un pey falso, para las pruebas de punta a punta.

Uso: DB_PATH=... python tests/e2e/serve.py <puerto>
Las llaves reales nunca se usan: tests/e2e/conftest.py arranca este proceso con el .env vaciado.
Lo único falso es la llamada de salida a pey (crear QR, cobro al celular, link de pago);
los pagos entran como en producción: un webhook firmado a /webhooks/pey.
"""

import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app import config, pey  # noqa: E402

config.PEY_API_KEY = "e2e-fake"  # pey "configurado" para la App; la llave nunca sale de este proceso
config.PEY_BASE_URL = "http://pey.invalid"  # si algo se escapara, falla en vez de llegar a pey
_ids = itertools.count(1)


async def push(amount, phone, concept, expiration, metadata, bank_account_id=None):
    return {"transactionId": f"PN-E2E-{next(_ids)}", "codiId": "C1"}


async def create_payment_link(amount, success_url, back_url, reference, metadata):
    n = next(_ids)
    return {"id": f"PL-E2E-{n}", "url": f"https://pay.e2e.invalid/l/PL-E2E-{n}"}


async def create_qr(amount, concept, expiration, bank_account_id=None):
    n = next(_ids)
    return f"QR-E2E-{n}", f"https://codi.e2e.invalid/{n}", "0"


pey.push, pey.create_payment_link, pey.create_qr = push, create_payment_link, create_qr

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
