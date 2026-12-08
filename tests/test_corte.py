"""Corte del día: totales del día en la zona del negocio, comparaciones "a esta hora", qué revisar y el CSV."""

from datetime import timedelta

import pytest
from conftest import NOW, add_charge, add_merchant, demo_ids

from app import corte
from app.db import connect

# El reloj de las pruebas: miércoles 25 de noviembre de 2026, 1:46 pm en la Ciudad de México
AFTERNOON = NOW + 10 * 3600


@pytest.fixture
def day(client, clock):
    clock.now = AFTERNOON
    return corte.today()


def at(days_ago: int, hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return corte.day_start(corte.today() - timedelta(days=days_ago)) + h * 3600 + m * 60


def pay(tx: str, amount: float, paid_at: int, kind: str = "fixed", *, method: str = "CODI", expected: float | None = None,
        simulated: bool = False, duplicate: bool = False, source: str = "webhook", concept: str = "Venta",
        merchant: tuple[str, str] | None = None) -> None:
    mid, sid = merchant or demo_ids()
    with connect() as conn:
        conn.execute(
            "INSERT INTO payments (transaction_id, codi_qr_id, kind, amount, concept, paid_at, simulated, created_at,"
            " expected_amount, method, duplicate_sale, source, merchant_id, store_id, payer_bank, payer_clabe4, tracking_key)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'BBVA', '0001', ?)",
            (tx, "Q" + tx, kind, amount, concept, paid_at, int(simulated), paid_at, expected, method, int(duplicate),
             "simulation" if simulated else source, mid, sid, "TRK" + tx))


def get(client, fecha: str | None = None) -> dict:
    r = client.get("/api/corte", params={"fecha": fecha} if fecha else None)
    assert r.status_code == 200, r.text
    return r.json()


def test_empty_day(client, day):
    c = get(client)
    assert c["isToday"] and c["label"] == "hoy" and c["total"] == 0 and c["count"] == 0
    assert c["speech"] == "Hoy todavía no hay pagos."
    assert c["compare"]["yesterday"]["change"] is None  # sin ventas antes no hay porcentaje


def test_today_totals_kinds_hours_and_comparisons_at_this_hour(client, day):
    pay("A", 100, at(0, "10:15"))
    pay("B", 50, at(0, "13:05"), "push", expected=50)
    pay("C", 200, at(0, "13:30"), "link", method="CARD")
    pay("SIM", 999, at(0, "12:00"), simulated=True)
    pay("Y1", 100, at(1, "11:00"))
    pay("Y2", 500, at(1, "18:00"))  # ayer, pero después de esta hora: no cuenta para "ayer a esta hora"
    pay("W1", 175, at(7, "09:00"))
    pay("TOMORROW_UTC", 80, at(-1, "00:30"))  # ya es mañana en la Ciudad de México

    c = get(client)

    assert (c["total"], c["count"], c["average"]) == (350, 3, 116.67)
    assert [(k["label"], k["count"], k["total"]) for k in c["byKind"]] == [
        ("QR del mostrador", 1, 100), ("Cobro al celular", 1, 50), ("Link de pago", 1, 200)]
    assert c["cardCount"] == 1 and c["bestHour"] == 13 and c["hours"][13] == {"hour": 13, "count": 2, "total": 250}
    assert c["biggest"]["amount"] == 200
    assert c["compare"]["asOfNow"] is True
    assert c["compare"]["yesterday"] == {"total": 100, "count": 1, "change": 250}
    assert c["compare"]["lastWeek"]["total"] == 175 and c["compare"]["lastWeek"]["weekday"] == "miércoles"
    assert c["flags"]["simulatedExcluded"] == 1
    assert c["speech"] == ("Hoy llevas 350 pesos en 3 pagos. Tu mejor hora fue de una a dos de la tarde."
                           " Vas 250 por ciento arriba de ayer a esta hora.")


def test_a_past_day_is_compared_whole(client, day):
    pay("Y1", 100, at(1, "11:00"))
    pay("Y2", 500, at(1, "18:00"))
    pay("D2", 300, at(2, "20:00"))

    c = get(client, (day - timedelta(days=1)).isoformat())

    assert c["label"] == "ayer" and not c["isToday"] and not c["compare"]["asOfNow"]
    assert c["total"] == 600 and c["compare"]["yesterday"]["total"] == 300
    assert c["speech"].startswith("Ayer hiciste 600 pesos en 2 pagos.") and "100 por ciento más que el día anterior" in c["speech"]


def test_flags_what_to_review(client, day):
    pay("M", 90, at(0, "09:00"), "amount", expected=100)  # le pagaron otro monto
    pay("D", 45, at(0, "09:10"), "amount", expected=45, duplicate=True)  # posible cobro doble
    pay("R", 30, at(0, "09:20"), source="recovery")
    add_charge("PUSHX", kind="push", amount=75, created_at=at(0, "10:00"))  # nunca lo pagaron
    add_charge("PUSHOLD", kind="push", amount=20, created_at=at(1, "10:00"))  # de ayer: no es de este corte

    f = get(client)["flags"]

    assert f == {"amountMismatch": 1, "duplicateSale": 1, "recovered": 1, "unpaidCount": 1, "unpaidTotal": 75,
                 "simulatedExcluded": 0}
    assert "Hay pagos para revisar." in get(client)["speech"]


def test_only_your_business_counts(client, day):
    lupita = add_merchant(phone="5511112222")
    pay("L1", 1000, at(0, "10:00"), merchant=lupita)
    pay("A", 10, at(0, "10:00"))
    assert get(client)["total"] == 10


def test_csv_for_excel(client, day):
    pay("A", 100.5, at(0, "10:15"), concept="=HYPERLINK(\"http://x\")")
    pay("SIM", 9, at(0, "10:20"), simulated=True)

    r = client.get("/api/corte.csv")

    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert f'filename="corte-din-{day.isoformat()}.csv"' in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("﻿Fecha,Hora,Monto,Tipo")
    lines = text.strip().splitlines()
    assert len(lines) == 2  # encabezado + un pago (la simulación no va)
    assert "10:15:00,100.50,QR del mostrador,CoDi,BBVA,0001,TRKA" in lines[1]
    assert "'=HYPERLINK" in lines[1]  # Excel no la ejecuta como fórmula


@pytest.mark.parametrize("fecha", ["mañana", "2026-13-01", "2030-01-01", "2020-01-01"])
def test_bad_dates(client, day, fecha):
    r = client.get("/api/corte", params={"fecha": fecha})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "bad_date"


def test_corte_starts_the_day_the_account_was_created(client, day):
    first = corte.first_day(demo_ids()[0])
    assert get(client)["firstDay"] == first.isoformat()
    before = (first - timedelta(days=1)).isoformat()
    for path in ("/api/corte", "/api/corte.csv"):
        r = client.get(path, params={"fecha": before})
        assert r.status_code == 422 and r.json()["detail"]["code"] == "before_account"


def test_an_older_payment_moves_the_first_day_back(client, day):
    pay("OLD", 40, at(20, "12:00"))  # la demo o una CLABE ligada a mano pueden traer pagos de antes de la cuenta
    c = get(client, (corte.today() - timedelta(days=20)).isoformat())
    assert c["firstDay"] == c["date"] and c["total"] == 40


def test_needs_the_owner(anon):
    assert anon.get("/api/corte").status_code == 401
    assert anon.get("/api/corte.csv").status_code == 401


def test_assistant_answers_how_did_it_go(client, day):
    pay("A", 100, at(0, "10:15"))
    r = client.post("/api/assistant", json={"text": "¿Cómo me fue hoy?"})
    assert r.json()["answer"].startswith("Hoy llevas 100 pesos en un pago.")
