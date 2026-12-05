"""Cuánto tarda Din en decir un pago: del webhook de pey a que la bocina empieza a sonar.

Solo pagos reales que llegaron por webhook (no simulaciones ni pagos que trajo el respaldo, que por
definición llegaron tarde). Tres instantes por pago, en ms Unix:
  received_ms   llegó el webhook (antes de verificar la firma)
  published_ms  se mandó a las pantallas por SSE
  heard_ms      una bocina empezó a sonar (el "ka-ching"); lo reporta la bocina, con su reloj corregido
                contra el del servidor (el SSE le manda la hora del servidor al conectarse)
El tiempo de pey (del pago en el banco a su webhook) no lo controlamos ni lo medimos: por eso la cifra
dice "desde que pey confirma".
"""

from app import timeutil
from app.db import connect

MAX_PLAUSIBLE_MS = 60_000  # más de un minuto no es latencia: la bocina estaba en pausa o con la fila llena


def record_heard(merchant_id: str, transaction_id: str, heard_ms: int) -> bool:
    """La bocina avisa que empezó a sonar. Cuenta la primera bocina; se ignoran valores imposibles."""
    with connect() as conn:
        return conn.execute(
            "UPDATE payments SET heard_ms=? WHERE transaction_id=? AND merchant_id=? AND heard_ms IS NULL"
            " AND source='webhook' AND simulated=0 AND received_ms IS NOT NULL"
            " AND ? >= received_ms AND ? - received_ms <= ?",
            (heard_ms, transaction_id, merchant_id, heard_ms, heard_ms, MAX_PLAUSIBLE_MS)).rowcount == 1


def _pct(values: list[int], p: float) -> int | None:
    """Percentil por rango más cercano (p50 = mediana)."""
    if not values:
        return None
    v = sorted(values)
    k = max(0, min(len(v) - 1, -(-len(v) * p // 100) - 1))
    return v[int(k)]


def stats(days: int = 7) -> dict:
    """Mediana y p95 de los últimos `days` días, de todos los negocios. No dice nada de ningún negocio."""
    since = (timeutil.now_ts() - days * 86400) * 1000
    with connect() as conn:
        rows = conn.execute(
            "SELECT received_ms, published_ms, heard_ms FROM payments WHERE source='webhook' AND simulated=0"
            " AND received_ms >= ?", (since,)).fetchall()
    heard = [r["heard_ms"] - r["received_ms"] for r in rows if r["heard_ms"]]
    server = [r["published_ms"] - r["received_ms"] for r in rows if r["published_ms"]]
    return {
        "days": days,
        "samples": len(heard),
        "medianMs": _pct(heard, 50),
        "p95Ms": _pct(heard, 95),
        "serverMedianMs": _pct(server, 50),  # solo dentro de Din: webhook verificado y mandado a las pantallas
        "serverSamples": len(server),
    }
