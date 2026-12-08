"""Corte del día: cuánto entró, cómo, a qué hora y qué hay que revisar. Solo pagos verificados (sin simulaciones).

Los días empiezan a medianoche en la zona del negocio (BUSINESS_TZ). Si el día es hoy, las comparaciones son
"a esta hora": ayer hasta la misma hora del reloj, no ayer completo, para que la mañana no se vea mal.
"""

import csv
import io
from datetime import date, datetime, timedelta

from num2words import num2words

from app import timeutil
from app.db import connect
from app.speech import money_words

KINDS = {  # en este orden se muestran
    "fixed": "QR del mostrador",
    "amount": "Cobro con monto",
    "push": "Cobro al celular",
    "link": "Link de pago",
    "external": "Otros pagos a tu cuenta",
}
WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")


def today() -> date:
    return timeutil.local(timeutil.now_ts()).date()


def day_start(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timeutil.tz()).timestamp())


def first_day(merchant_id: str) -> date:
    """Desde qué día hay corte: el día en que se creó la cuenta, o el de su primer pago si es anterior
    (la demo y una CLABE ligada a mano pueden traer pagos de antes). Nunca después de hoy."""
    with connect() as conn:
        created = conn.execute("SELECT created_at FROM merchants WHERE id=?", (merchant_id,)).fetchone()
        first_paid = conn.execute("SELECT MIN(paid_at) FROM payments WHERE merchant_id=?", (merchant_id,)).fetchone()[0]
    stamps = [t for t in ((created["created_at"] if created else None), first_paid) if t]
    return min([timeutil.local(min(stamps)).date(), today()]) if stamps else today()


def day_label(d: date) -> str:
    """'hoy', 'ayer' o 'sábado 28 de noviembre'."""
    t = today()
    if d == t:
        return "hoy"
    if d == t - timedelta(days=1):
        return "ayer"
    return f"{WEEKDAYS[d.weekday()]} {d.day} de {MONTHS[d.month - 1]}"


def _mismatch(r) -> bool:
    return r["expected_amount"] is not None and abs(r["amount"] - r["expected_amount"]) > 0.001


def _total(conn, merchant_id: str, start: int, end: int) -> tuple[float, int]:
    total, count = conn.execute(
        "SELECT COALESCE(SUM(amount), 0), COUNT(*) FROM payments WHERE merchant_id=? AND simulated=0"
        " AND paid_at >= ? AND paid_at < ?", (merchant_id, start, end)).fetchone()
    return round(total, 2), count


def _change(now: float, before: float) -> float | None:
    """Cambio en %, o None si antes no hubo ventas (no hay contra qué comparar)."""
    return None if before <= 0 else round((now - before) / before * 100)


def _hour_words(h: int) -> str:
    """'de 1 a 2 de la tarde' en palabras para la voz."""
    def word(x):
        x12 = x % 12 or 12
        return "una" if x12 == 1 else num2words(x12, lang="es")
    part = "de la mañana" if h < 12 else "de la tarde" if h < 19 else "de la noche"
    return f"de {word(h)} a {word(h + 1)} {part}"


def corte(merchant_id: str, d: date) -> dict:
    start, end = day_start(d), day_start(d + timedelta(days=1))
    is_today = d == today()
    now = timeutil.now_ts()
    cut = min(end, now) if is_today else end  # hasta dónde comparar

    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM payments WHERE merchant_id=? AND simulated=0 AND paid_at >= ? AND paid_at < ?"
            " ORDER BY paid_at, rowid", (merchant_id, start, end)).fetchall()
        simulated = conn.execute(
            "SELECT COUNT(*) FROM payments WHERE merchant_id=? AND simulated=1 AND paid_at >= ? AND paid_at < ?",
            (merchant_id, start, end)).fetchone()[0]
        compare = {}
        for key, days in (("yesterday", 1), ("lastWeek", 7)):
            s = day_start(d - timedelta(days=days))
            e = s + (cut - start) if is_today else day_start(d - timedelta(days=days - 1))
            compare[key] = _total(conn, merchant_id, s, e)
        unpaid = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM charges WHERE merchant_id=? AND kind IN ('push', 'link')"
            " AND status='pending' AND created_at >= ? AND created_at < ?", (merchant_id, start, end)).fetchone()

    total = round(sum(r["amount"] for r in rows), 2)
    count = len(rows)
    by_kind = []
    for kind, label in KINDS.items():
        ks = [r for r in rows if (r["kind"] or "external") == kind]
        if ks:
            card = sum(1 for r in ks if r["method"] == "CARD")
            by_kind.append({"kind": kind, "label": label, "count": len(ks), "total": round(sum(r["amount"] for r in ks), 2),
                            "cardCount": card})
    hours = [{"hour": h, "count": 0, "total": 0.0} for h in range(24)]
    for r in rows:
        b = hours[timeutil.local(r["paid_at"]).hour]
        b["count"] += 1
        b["total"] = round(b["total"] + r["amount"], 2)
    best = max(hours, key=lambda b: b["total"]) if rows else None
    biggest = max(rows, key=lambda r: r["amount"]) if rows else None

    yest_total, lw_total = compare["yesterday"][0], compare["lastWeek"][0]
    result = {
        "date": d.isoformat(),
        "label": day_label(d),
        "isToday": is_today,
        "firstDay": first_day(merchant_id).isoformat(),
        "total": total,
        "count": count,
        "average": round(total / count, 2) if count else 0,
        "firstAt": rows[0]["paid_at"] if rows else None,
        "lastAt": rows[-1]["paid_at"] if rows else None,
        "biggest": {"amount": biggest["amount"], "paidAt": biggest["paid_at"], "kind": biggest["kind"]} if biggest else None,
        "bestHour": best["hour"] if best else None,
        "byKind": by_kind,
        "cardCount": sum(1 for r in rows if r["method"] == "CARD"),
        "hours": hours,
        "compare": {
            "asOfNow": is_today,  # True: comparaciones hasta esta misma hora
            "yesterday": {"total": yest_total, "count": compare["yesterday"][1], "change": _change(total, yest_total)},
            "lastWeek": {"total": lw_total, "count": compare["lastWeek"][1], "change": _change(total, lw_total),
                         "weekday": WEEKDAYS[d.weekday()]},
        },
        "flags": {
            "amountMismatch": sum(1 for r in rows if _mismatch(r)),
            "duplicateSale": sum(1 for r in rows if r["duplicate_sale"]),
            "recovered": sum(1 for r in rows if r["source"] == "recovery"),
            "unpaidCount": unpaid[0],
            "unpaidTotal": round(unpaid[1], 2),
            "simulatedExcluded": simulated,
        },
    }
    result["speech"] = speech(result)
    return result


def speech(c: dict) -> str:
    """El corte en una o dos frases para decirse en voz alta."""
    if c["isToday"]:
        when, nothing = "Hoy llevas", "Hoy todavía no hay pagos."
    elif c["label"] == "ayer":
        when, nothing = "Ayer hiciste", "Ayer no hubo pagos."
    else:
        when, nothing = f"El {c['label']} hiciste", f"El {c['label']} no hubo pagos."
    if not c["count"]:
        return nothing
    pagos = "un pago" if c["count"] == 1 else f"{c['count']} pagos"
    parts = [f"{when} {money_words(c['total'])} en {pagos}."]
    if c["count"] > 1 and c["bestHour"] is not None:
        parts.append(f"Tu mejor hora fue {_hour_words(c['bestHour'])}.")
    ch = c["compare"]["yesterday"]["change"]
    if ch is not None and abs(ch) >= 5:
        ref = "ayer a esta hora" if c["isToday"] else "el día anterior"
        parts.append(f"Vas {abs(ch)} por ciento {'arriba' if ch > 0 else 'abajo'} de {ref}." if c["isToday"]
                     else f"Fue {abs(ch)} por ciento {'más' if ch > 0 else 'menos'} que {ref}.")
    f = c["flags"]
    if f["amountMismatch"] or f["duplicateSale"]:
        parts.append("Hay pagos para revisar.")
    return " ".join(parts)


CSV_HEADER = ["Fecha", "Hora", "Monto", "Tipo", "Método", "Banco", "CLABE (últimos 4)", "Clave de rastreo", "Concepto",
              "Cobro esperado", "Origen", "ID de transacción"]


def _cell(v: str) -> str:
    """Excel ejecuta una celda que empieza con = + - @ como fórmula; así se queda como texto."""
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


def csv_text(merchant_id: str, d: date) -> str:
    """Los pagos verificados del día, para Excel (separador coma, UTF-8 con BOM para los acentos)."""
    start, end = day_start(d), day_start(d + timedelta(days=1))
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM payments WHERE merchant_id=? AND simulated=0 AND paid_at >= ? AND paid_at < ?"
            " ORDER BY paid_at, rowid", (merchant_id, start, end)).fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(CSV_HEADER)
    for r in rows:
        t = timeutil.local(r["paid_at"])
        w.writerow([t.date().isoformat(), t.strftime("%H:%M:%S"), f"{r['amount']:.2f}", KINDS.get(r["kind"], r["kind"]),
                    "Tarjeta" if r["method"] == "CARD" else "CoDi", _cell(r["payer_bank"] or ""), r["payer_clabe4"] or "",
                    _cell(r["tracking_key"] or ""), _cell(r["concept"] or ""),
                    "" if r["expected_amount"] is None else f"{r['expected_amount']:.2f}",
                    {"recovery": "Respaldo", "webhook": "Aviso de pey"}.get(r["source"], r["source"] or ""),
                    r["transaction_id"]])
    return "﻿" + out.getvalue()
