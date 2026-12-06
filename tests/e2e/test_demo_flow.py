"""El demo de punta a punta, como lo vive un juez: abre /demo sin cuenta, paga $0.01 y lo escucha.

El pago entra igual que en producción (webhook firmado de pey → SSE → bocina, App y página del demo).
"""

import re
import time

import httpx
from playwright.sync_api import Page, expect

from .conftest import fixed_payment, link_payment, push_payment

# Del webhook a la bocina, en esta máquina. En producción se mide igual y se publica en /api/latency.
ANNOUNCE_BUDGET_S = 3.0   # visto desde la prueba, de punta a punta
LATENCY_BUDGET_MS = 1000  # webhook recibido -> la bocina empieza a sonar (lo reporta la bocina)

# Cuenta lo que suena: chime() es la campana; Voice.enqueue() es la frase hablada.
SPY = """
(() => {
  window.__sound = { chime: 0, voice: 0 };
  const wrap = (b) => {
    const chime = b.chime; b.chime = (...a) => { window.__sound.chime++; return chime(...a); };
    const enqueue = b.Voice.enqueue.bind(b.Voice); b.Voice.enqueue = (...a) => { window.__sound.voice++; return enqueue(...a); };
    return b;
  };
  let real;
  Object.defineProperty(window, "Bocina", { configurable: true, get: () => real, set: (v) => { real = wrap(v); } });
})();
"""


def wait_for_live_streams(page: Page, count: int, timeout: float = 10) -> None:
    """Espera a que `count` pantallas tengan su conexión en vivo (SSE) abierta antes de mandar el pago."""
    deadline = time.time() + timeout
    while len(page._din_streams) < count:
        if time.time() > deadline:
            raise AssertionError(f"Solo {len(page._din_streams)} de {count} conexiones en vivo")
        page.wait_for_timeout(100)


def track_streams(page: Page) -> None:
    page._din_streams = []
    page.on("response", lambda r: "/api/events" in r.url and r.status == 200 and page._din_streams.append(r.url))


def test_desktop_stage_announces_a_real_payment(page: Page, server, webhook):
    page.set_viewport_size({"width": 1440, "height": 900})
    track_streams(page)
    page.goto(server + "/demo")

    speaker = page.frame_locator("#spkFrame")
    app = page.frame_locator("#appFrame")
    expect(page.get_by_role("heading", name="Paga $0.01 y escúchalo")).to_be_visible()
    start = speaker.get_by_role("button", name=re.compile("Toca para empezar"))
    expect(start).to_be_visible()
    start.click()
    expect(start).to_be_hidden()
    expect(app.get_by_text("Abarrotes Ramón").first).to_be_attached()  # la App entró sola como el demo
    wait_for_live_streams(page, 3)  # página, bocina y App

    webhook(fixed_payment("TX-E2E-DESK", 0.01))
    # tope grueso, visto desde la prueba (incluye mandar el webhook desde aquí)
    expect(speaker.locator("#paylog")).to_contain_text("Pago verificado por pey · $0.01", timeout=ANNOUNCE_BUDGET_S * 1000)
    expect(app.locator("#receipt.on")).to_contain_text("$0.01")  # el celular del dueño imprime el comprobante
    expect(page.locator("#recentDesk")).to_contain_text("$0.01")  # y aparece en "Pagos reales en esta demo"

    # La cifra fina la reporta la bocina: del webhook recibido a que empezó a sonar, con su reloj ajustado
    # al del servidor (el de Chromium puede ir desfasado; aquí se vio casi un segundo). Es la que se presume.
    deadline = time.time() + 5
    while (stats := httpx.get(server + "/api/latency").json())["samples"] < 1:
        assert time.time() < deadline, stats
        page.wait_for_timeout(200)
    print(f"\nwebhook recibido -> bocina sonando: {stats['medianMs']} ms (dentro del servidor: {stats['serverMedianMs']} ms)")
    assert 0 <= stats["medianMs"] < LATENCY_BUDGET_MS


def test_desktop_demo_does_not_touch_your_own_session(page: Page, server):
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(server + "/demo")
    expect(page.frame_locator("#appFrame").get_by_text("Abarrotes Ramón").first).to_be_attached()
    names = {c["name"] for c in page.context.cookies()}
    assert "din_demo" in names and "din_session" not in names


def test_phone_push_rings_the_bell_not_the_voice(page: Page, server, webhook):
    page.set_viewport_size({"width": 390, "height": 844})
    page.add_init_script(SPY)
    page.goto(server + "/demo")
    expect(page.locator("#live")).to_have_class(re.compile(r"\bon\b"))
    expect(page.locator("iframe[src]")).to_have_count(0)  # en el celular no se cargan la bocina ni la App

    page.get_by_label("Tu celular").fill("55 1234 5678")
    with page.expect_response("**/api/push") as resp:
        page.get_by_role("button", name="Recibir cobro de $0.01").click()
    charge = resp.value.json()
    assert charge["amount"] == 0.01
    expect(page.locator("#waiting")).to_be_visible()
    expect(page.locator("#waitText")).to_contain_text("acepta el cobro de $0.01")

    webhook(push_payment(charge["id"], 0.01))

    expect(page.locator("#done")).to_be_visible()
    expect(page.locator("#doneAmt")).to_have_text("$0.01")
    sound = page.evaluate("window.__sound")
    assert sound == {"chime": 1, "voice": 0}


def test_phone_link_payment_celebrates_after_returning_from_pey(page: Page, server, webhook):
    page.set_viewport_size({"width": 390, "height": 844})
    page.add_init_script(SPY)
    page.route("https://pay.e2e.invalid/**", lambda route: route.fulfill(
        content_type="text/html", body="<!DOCTYPE html><title>pey</title><h1>Pagar $0.01</h1>"))
    page.goto(server + "/demo")
    expect(page.locator("#live")).to_have_class(re.compile(r"\bon\b"))

    with page.expect_response("**/api/links") as resp:
        page.get_by_role("button", name="Generar link de pago").click()
    link = resp.value.json()
    expect(page.get_by_role("button", name="Compartir por WhatsApp")).to_be_visible()
    page.get_by_role("link", name="Abrir y pagar").click()
    expect(page.get_by_role("heading", name="Pagar $0.01")).to_be_visible()  # ya está en "pey"

    # paga mientras está fuera de Din: el aviso en vivo no le llega a esta página
    webhook(link_payment(link["id"], "TX-E2E-LINK", 0.01))
    page.goto(server + "/demo?pagado=1")  # la página de regreso que pey abre al terminar

    expect(page.locator("#done")).to_be_visible()
    expect(page.locator("#doneAmt")).to_have_text("$0.01")
    expect(page).to_have_url(server + "/demo")  # sin ?pagado=1: recargar no lo celebra otra vez
    assert page.evaluate("window.__sound")["voice"] == 0

    page.reload()
    expect(page.locator("#choose")).to_be_visible()
    expect(page.locator("#done")).to_be_hidden()


NO_WEBGL = """
(() => {
  const get = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type, ...a) {
    return /webgl/i.test(type) ? null : get.call(this, type, ...a);
  };
})();
"""


def test_speaker_without_webgl_still_announces(page: Page, server, webhook):
    """Un celular o tablet viejo sin WebGL: la bocina se ve en plano, pero se conecta, muestra el QR y avisa."""
    page.set_viewport_size({"width": 1024, "height": 768})
    page.add_init_script(NO_WEBGL)
    track_streams(page)
    page.goto(server + "/bocina?demo=1")

    expect(page.locator("html")).to_have_class(re.compile(r"\bflat\b"))
    expect(page.locator("#flatQr svg")).to_be_visible()
    page.get_by_role("button", name=re.compile("Toca para empezar")).click()
    wait_for_live_streams(page, 1)

    webhook(fixed_payment("TX-E2E-FLAT", 0.01))

    expect(page.locator("#paylog")).to_contain_text("Pago verificado por pey · $0.01")
    expect(page.locator("#flatPay")).to_have_text("+$0.01")
