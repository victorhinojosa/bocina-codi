"""Latencia: del webhook de pey a que la bocina suena. Se mide con instantes en ms y se publica sin datos de negocios."""

from conftest import NOW, add_merchant, demo_ids, payment, qr_payment, sign_and_post

from app import latency
from app.db import connect


def heard(client, tx: str, ms: int):
    return client.post("/api/latency/heard", json={"transactionId": tx, "heardMs": ms})


def test_webhook_payment_keeps_when_it_arrived_and_when_it_was_sent_to_the_screens(client):
    sign_and_post(client, qr_payment("TX1", 85))
    p = payment("TX1")
    assert p["received_ms"] and p["published_ms"] and 0 <= p["published_ms"] - p["received_ms"] < 5000
    assert p["heard_ms"] is None


def test_the_speaker_reports_when_it_started_sounding(client):
    sign_and_post(client, qr_payment("TX1", 85))
    received = payment("TX1")["received_ms"]

    assert heard(client, "TX1", received + 800).json() == {"recorded": True}
    assert heard(client, "TX1", received + 2000).json() == {"recorded": False}  # cuenta la primera bocina
    assert payment("TX1")["heard_ms"] == received + 800


def test_impossible_times_are_ignored(client):
    sign_and_post(client, qr_payment("TX1", 85))
    received = payment("TX1")["received_ms"]
    assert heard(client, "TX1", received - 1).json()["recorded"] is False  # antes de que llegara el aviso
    assert heard(client, "TX1", received + 61_000).json()["recorded"] is False  # bocina en pausa: no es latencia
    assert heard(client, "NOPE", received + 500).json()["recorded"] is False


def test_only_your_own_payments(client, anon):
    sign_and_post(client, qr_payment("TX1", 85))
    add_merchant(phone="5511112222")
    anon.post("/api/auth/login", json={"phone": "5511112222", "pin": "730146"})
    assert heard(anon, "TX1", payment("TX1")["received_ms"] + 500).json()["recorded"] is False
    assert anon.post("/api/latency/heard", json={"transactionId": "TX1", "heardMs": 1}).status_code == 200


def test_needs_a_session(anon):
    assert anon.post("/api/latency/heard", json={"transactionId": "TX1", "heardMs": 1}).status_code == 401


def add(tx: str, received_ms: int, heard_after: int | None, published_after: int | None = 10, *,
        source: str = "webhook", simulated: bool = False) -> None:
    mid, sid = demo_ids()
    with connect() as conn:
        conn.execute(
            "INSERT INTO payments (transaction_id, kind, amount, paid_at, simulated, source, merchant_id, store_id,"
            " received_ms, published_ms, heard_ms) VALUES (?, 'fixed', 10, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tx, received_ms // 1000, int(simulated), source, mid, sid, received_ms,
             None if published_after is None else received_ms + published_after,
             None if heard_after is None else received_ms + heard_after))


def test_stats_median_and_p95_of_the_last_7_days(client):
    base = NOW * 1000 - 3600_000
    for i, ms in enumerate([700, 800, 900, 1000, 1100, 1200, 1300, 1400, 1500, 4000]):
        add(f"T{i}", base + i, ms)
    add("NOT_HEARD", base, None)                   # ninguna bocina sonando: no cuenta para la mediana
    add("OLD", base - 8 * 86400_000, 50)          # hace 8 días
    add("REC", base, 50, source="recovery")       # el respaldo llega tarde por definición
    add("SIM", base, 50, source="simulation", simulated=True)

    s = client.get("/api/latency").json()

    assert s == {"days": 7, "samples": 10, "medianMs": 1100, "p95Ms": 4000, "serverMedianMs": 10, "serverSamples": 11}


def test_stats_are_public_and_empty_at_first(anon):
    assert anon.get("/api/latency").json() == {"days": 7, "samples": 0, "medianMs": None, "p95Ms": None,
                                               "serverMedianMs": None, "serverSamples": 0}


def test_percentile():
    assert latency._pct([], 50) is None
    assert latency._pct([5], 95) == 5
    assert latency._pct([1, 2, 3, 4], 50) == 2
