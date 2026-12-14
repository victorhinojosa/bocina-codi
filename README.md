# Din

[![Pruebas](https://github.com/victorhinojosa/bocina-codi/actions/workflows/tests.yml/badge.svg)](https://github.com/victorhinojosa/bocina-codi/actions/workflows/tests.yml)

**[Producto](https://usadin.com) · [Demo en vivo](https://usadin.com/demo) · [Pitch: oportunidad y modelo de negocio](https://drive.google.com/file/d/1UA0cyiJY0zvlr5gl0Mjhl56gh1URVMoD/view?usp=sharing
) · [Estado del servicio](https://usadin.com/estado)**

**Cobra con CoDi y confirma al instante que te pagaron.** El cliente paga desde la app de su banco y, en cuanto pey confirma el dinero, tu celular suena y te muestra el comprobante: monto, banco y clave de rastreo. Nada de capturas de pantalla que revisar, sin terminal y sin nada que instalar para el cliente.

Y en el mostrador, la bocina Din lo dice en voz alta:

> "Recibiste 85 pesos."

![La demo en computadora: la bocina del mostrador anuncia el pago y el celular del dueño imprime el comprobante](docs/demo.jpg)

Construido sobre la API de [pey](https://docs.pey.mx) para el Hackatón México 2026. Está en producción y cobra con CoDi de verdad.

## Pruébalo en 30 segundos, con un pago real

1. Abre el **[demo](https://usadin.com/demo)** en tu computadora y toca **"Toca para empezar"** para activar el sonido. No necesitas cuenta.
2. Escanea el QR de la bocina con la app de tu banco, en la sección **CoDi**, y paga **$0.01** (o cualquier monto).
3. En segundos la bocina dice **"Recibiste un centavo"** y el celular del dueño imprime el comprobante con tu banco y la clave de rastreo.

En el celular, el mismo `/demo` es más simple: escribe tu número para recibir un cobro de $0.01 en la app de tu banco, o genera un link de pago y ábrelo o compártelo por WhatsApp. Al pagar suena la campana de Din. El pago es real y llega a la cuenta del proyecto. También puedes abrir por separado la [app del dueño](https://usadin.com/app).

---

## El problema

Son las dos de la tarde en una tiendita y hay fila. Un cliente paga con transferencia y le enseña su celular a Doña Mari: "ya quedó". Ella no tiene tiempo de abrir la app de su banco, así que confía en la captura de pantalla. Las capturas se pueden falsificar, y por eso muchos negocios todavía prefieren el efectivo.

CoDi existe desde 2019: transferencias inmediatas, sin terminal y sin comisión por tarjeta. Lo que le falta en el mostrador es responder al instante, sin abrir la app del banco, la única pregunta que importa: **¿de verdad me pagaron?**

## Simple a propósito

En India, millones de comercios tienen una bocina que anuncia cada pago en voz alta; la Soundbox de Paytm es la más conocida. Din lleva esa idea a CoDi, con una regla: si algo se puede quitar del camino del tendero, se quita.

- **Darte de alta son dos pantallas.** El nombre del negocio, tu nombre y tu CLABE; luego tu celular y un PIN. Sin correo, sin documentos y sin terminal. Din registra tu CLABE en CoDi con pey; Banxico la activa en hasta 5 días hábiles; mientras tanto la App muestra el avance y no permite cobrar, y cambia sola cuando queda lista.
- **Cada pago llega como un comprobante, con sonido.** Solo cuando pey lo confirma, con el monto en letra, el banco de quien pagó y la clave de rastreo. Sin abrir la app del banco.
- **La bocina suma, no es requisito.** La Din Box anuncia cada pago en voz alta en el mostrador, así que quien atiende escucha "Recibiste 85 pesos" y sigue atendiendo. Hoy es un prototipo: el modelo 3D de la demo funciona en el navegador (`/bocina`) y se vincula a tu tienda con un código de 6 dígitos.
- **El cliente no instala nada.** Escanea el QR con la app de su banco, pone el monto y paga.
- **Un solo botón para cobrar.** "Cobrar" muestra el QR fijo; desde ahí se agrega un monto exacto, se manda el cobro al celular del cliente o un link de pago.
- **El dueño pregunta en lugar de buscar.** "¿Cuánto vendí hoy?", "¿Cómo me fue hoy?" o "Cóbrale 90 de dos tortas", por texto o por voz. Y el corte del día está a un toque.

| Para el cliente | Para el tendero | Para el dueño |
|---|---|---|
| Escanea, pone el monto y paga. Nada que instalar. | Escucha "Recibiste 85 pesos" y sigue atendiendo. Nada que revisar. | Ve cada pago al instante con el banco de quien pagó, cobra a distancia y saca su corte. |

## Cómo funciona

```
Cliente escanea el QR (o acepta el cobro en su celular) ──► paga desde su app bancaria (CoDi)
                                         │
                                         ▼
                       pey ──► POST /webhooks/pey
                                 ├─ verifica la firma
                                 ├─ descarta duplicados (webhook-id / transactionId)
                                 └─ guarda el pago
                       respaldo: si el webhook no llega, el servidor consulta
                       a pey los pagos cada 45 s y al reconectar
                                         │
                                  Server-Sent Events
                         ┌───────────────┴───────────────┐
                         ▼                               ▼
                 Bocina: "Recibiste 85 pesos"    App: comprobante y
                 + registro del pago             movimientos al instante
```

**La confirmación nunca viene del cliente.** Un pago solo se anuncia cuando pey lo confirma: por el aviso con firma verificada ([Standard Webhooks](https://www.standardwebhooks.com/)) o, si ese aviso se pierde, consultando directamente la API de pey. Una captura de pantalla no hace sonar la bocina.

**Cada negocio cobra en su propia cuenta.** Al registrarse, el servidor da de alta la CLABE en pey (`POST /bank-account`). Cuando pey avisa con el webhook `bank.account.updated` que Banxico la activó, se crea el QR fijo del negocio con su `bankAccountId`: el dinero de cada pago cae directo en su cuenta, no en la nuestra. Cada negocio solo ve y escucha sus propios pagos.

**Voz pregenerada.** Los anuncios no esperan a un servicio de voz: se arman con 148 audios cortos generados una sola vez con ElevenLabs ("Recibiste" · "cincuenta" · "pesos" · "con" · "veinte" · "centavos"). Cubren cualquier monto hasta $99,999.99, el botón "Último pago" con su hora y avisos como "Sin conexión". El servidor manda en cada aviso la lista de piezas (`speechParts`) y el navegador las reproduce seguidas con Web Audio. Si falta algún audio o el monto es mayor, se usa ElevenLabs en vivo o la voz del teléfono. Si llegan varios pagos a la vez, se anuncian uno por uno, completos y en orden.

### Cómo usamos la API de pey

| Para qué | pey |
|---|---|
| QR fijo (`amount: 0`, el cliente pone el monto) y QR con monto exacto (vence a los 15 min) | `POST /codi/qr`, con el `bankAccountId` del negocio |
| Cobro directo al celular del cliente | `POST /codi/pn` |
| Link de pago (tarjeta o CoDi) para mandar por WhatsApp | `POST /payment-link/create` · `GET /payment-link/{id}` |
| Alta del negocio con su CLABE | `POST /bank-account` · `GET /bank-account/{id}` · webhook `bank.account.updated` |
| Pagos confirmados | webhooks `codi.qr.payment_received`, `codi.pn.payment_received` y `payment_link.status_updated`, firmados con Standard Webhooks |
| Respaldo si un webhook no llega | `GET /transaction/codi/qr/{id}` · `GET /transaction/bank-account/{id}` · `GET /transaction/{id}` |

### Confiabilidad y seguridad

- **Un pago, un anuncio.** El `webhook-id` y el `transactionId` son la clave: un pago nunca se guarda ni se anuncia dos veces, llegue primero por el webhook o por el respaldo.
- **Respaldo del webhook.** Mientras haya una pantalla conectada, el servidor consulta a pey cada 45 s (y en cuanto una pantalla se reconecta) los pagos del QR fijo, de los QR con monto y de los cobros al celular pendientes. Solo se anuncian en voz los pagos de los últimos 2 minutos; los más viejos entran al historial marcados como *Recuperado*. Cada pago guarda `paid_at` (según pey), `received_at` (cuándo llegó el webhook) y `created_at`.
- **Latencia medida en producción.** Cada bocina reporta cuándo empezó a sonar un pago real, con su reloj ajustado al del servidor (tres idas y vueltas, como NTP). La landing publica la mediana y el p95 de los últimos 7 días, del webhook de pey a que la bocina suena. El tiempo del banco hasta el webhook de pey no lo controlamos ni lo sumamos: por eso dice "después de que pey confirma".
- **Cuentas.** El PIN se guarda con scrypt y las sesiones como sha256 del token de su cookie (`HttpOnly`, `SameSite=Lax`, `Secure` en HTTPS; duran 90 días). 5 PIN equivocados bloquean ese celular 15 minutos (y 20 intentos, la IP).
- **Límites del cobro al celular.** Para que una sesión robada o un error no llene de solicitudes a nadie: 6 por minuto, 150 al día y 4 por hora al mismo número, por negocio. Si una misma venta se paga dos veces, se marca como pago duplicado.
- **El link de pago no desvía dinero.** pey no permite elegir la cuenta de depósito de un link, así que solo lo usan los negocios que cobran en la cuenta de la API key (la demo): a un negocio con CLABE propia nunca se le cobra en nuestra cuenta. El pago llega con `payment_link.status_updated` (y el respaldo lo revisa con `GET /payment-link/{id}`) y se registra la base más la propina, sin la comisión que paga el cliente. Necesita HTTPS (Railway o `PUBLIC_URL`).
- **Demo aislada.** La demo entra con su propia cookie y no toca la sesión de tu negocio. El cobro al celular está limitado (3 por sesión, 30 al día, máximo $50) y no se puede cambiar el QR fijo.
- **Datos seguros.** Copia diaria de la base, consistente aunque estén llegando pagos y verificada con `PRAGMA integrity_check`; el CSV del corte escapa las celdas que Excel ejecutaría como fórmula.
- **Monitoreo público.** [`/estado`](https://usadin.com/estado) dice si Din funciona (servidor, base, pey, último aviso, respaldo, copias, latencia) sin mostrar datos de ningún negocio; `/healthz` es para monitores externos.

### Pruebas

- **Unitarias** (`pytest`): firma inválida, webhooks duplicados, monto incorrecto, dos pagos de la misma venta, webhook que llega después de recuperar el pago, el respaldo al reconectar, cuentas y sesiones, el corte del día, la latencia, el estado y las horas en la zona del negocio. No llaman a pey ni usan las llaves del `.env`.
- **De punta a punta** ([`tests/e2e`](tests/e2e)): un servidor Din real con base temporal y un pey falso, Chromium con Playwright y pagos que entran como webhooks firmados. La bocina lo anuncia en menos de 3 segundos y el celular del dueño imprime el comprobante; el cobro al celular suena con la campana; el link de pago regresa de pey a `/demo?pagado=1`; y la bocina sigue funcionando en un dispositivo sin WebGL.
- Corren en GitHub en cada push y pull request, con Python 3.12 (el de producción) y 3.13 ([`tests.yml`](.github/workflows/tests.yml)). Railway solo despliega si pasan.

## Funcionalidades

**Bocina (mostrador, `/bocina`)**
- QR fijo del negocio, sin expiración: el cliente pone el monto al pagar.
- Anuncio por voz de cada pago, con fila, y registro en vivo de los pagos verificados por pey; avisa en voz si se pierde la conexión.
- Bocina 3D interactiva: botones de volumen y repetir el último pago (también con teclado: ↑ ↓ y U); el LED indica el estado. En dispositivos sin WebGL o sin GPU se muestra en plano y sigue anunciando.
- Se vincula a la tienda con un código de 6 dígitos que el dueño escribe en su App (Perfil → Vincular una bocina).

**App del dueño (`/app`)**
- Total de hoy (y de ayer) y movimientos de los últimos 30 días agrupados por día, en tiempo real; cada movimiento muestra el banco y los últimos 4 dígitos de la cuenta de quien pagó.
- "Cobrar": QR fijo, QR con monto exacto, cobro al celular (queda pendiente con cuenta regresiva; si vence o falla, se reenvía o se genera un QR con el mismo monto) y link de pago.
- Comprobante de "Pago recibido" con el monto en letra, el banco de origen y la clave de rastreo.
- Corte del día (toca la tarjeta de Hoy): total y ticket promedio, comparación con ayer y con el mismo día de la semana pasada (si es hoy, hasta esta misma hora), pagos por hora, cuánto entró por cada tipo de cobro y qué revisar: pagos con otro monto, ventas pagadas dos veces, cobros sin pagar y pagos que trajo el respaldo. Se escucha en voz, se comparte por WhatsApp y se baja para Excel. Cualquier día desde que se creó la cuenta (hasta un año atrás).
- Búsqueda de pagos y asistente por texto o voz en la misma barra.
- Sonido en el celular con cada pago: un "ka-ching" y, si se activa, el monto en voz alta ("Recibiste 85 pesos"); se ajusta con el ícono de sonido, arriba a la derecha. Suena mientras Din está abierto, así que la App pide al teléfono no apagar la pantalla mientras haya algún sonido prendido.
- Tu QR se comparte como imagen desde Cobrar. En el perfil: cuenta de depósito y cambio de nombre del negocio (sin crear otro QR: el impreso sigue funcionando).
- Registro con CLABE validada al escribirla (con el nombre del banco), entrada con celular y PIN, y pantalla de activación mientras Banxico da de alta la CLABE.
- Instalable como app (PWA).

**Demo (`/demo`)**
- En computadora: la bocina y la app del dueño lado a lado reaccionando al mismo pago, "Escuchar el último pago real", el cobro a tu celular y los pagos reales recientes.
- En el celular: paga $0.01 desde el mismo teléfono con un cobro CoDi a tu número o un link de pago. Al volver de la app del banco o de pey, suena la campana de Din.

## Stack

- **Backend:** Python, FastAPI, SQLite (WAL), Server-Sent Events.
- **Pagos:** API de pey (CoDi y links de pago), webhooks firmados con Standard Webhooks.
- **Voz:** audios pregenerados con ElevenLabs y Web Audio, con respaldo en ElevenLabs en vivo y la voz del navegador; Web Speech API para dictado.
- **Asistente:** Claude vía la API de Anthropic (opcional; sin llave funciona con reglas simples).
- **Frontend:** HTML, CSS y JavaScript sin frameworks; three.js para la bocina 3D.
- **Infraestructura:** Railway con volumen persistente; GitHub Actions para las pruebas.

## Estructura

```
app/
  main.py            Arma la app: rutas, arranque y respaldo en segundo plano
  config.py          Variables de entorno
  db.py              Tablas SQLite y migraciones
  auth.py            PIN, sesiones, bocinas vinculadas y cookie de la demo
  merchants.py       Negocios: alta con su CLABE en pey, activación en CoDi y la cuenta demo
  pey.py             Cliente de la API de pey
  payments.py        Registrar un pago (una sola vez), anunciarlo e historial
  recovery.py        Respaldo del webhook: recupera pagos consultando a pey
  corte.py           Corte del día y su CSV
  latency.py         Del webhook a que la bocina suena: mediana y p95
  health.py          Lo que muestra /estado
  backup.py          Copia diaria de la base, retención y restaurar al arrancar
  speech.py          Montos en letra y frases para la voz
  voice.py           Voz pregenerada: qué audios arman cada anuncio
  timeutil.py        Horas en la zona del negocio (BUSINESS_TZ) y horas habladas
  events.py          Eventos en vivo (SSE)
  routes/            Endpoints: cuentas, cobros, links, historial, webhook, voz, páginas, estado, admin
  static/
    landing.html     Página de inicio (y landing/)
    index.html       Mostrador: la bocina
    app.html         App del dueño
    demo.html        Demo: bocina y app lado a lado con el mismo pago
    estado.html      Estado público del servicio
    common.js        Fila de voz, eventos en vivo y utilidades compartidas
    din-stage.js     Escena 3D de la bocina (o vista plana sin WebGL)
    soundbox-display.js  Modelo 3D de la Din Box (three.js)
    voice/           Los 148 audios pregenerados
    vendor/          three.js y GSAP
docs/demo.jpg        Captura del demo para este README
scripts/             Generar los audios de la voz
tests/               Pruebas (pytest) y tests/e2e (Playwright)
requirements.txt     · requirements-dev.txt (pruebas) · requirements-e2e.txt (Playwright)
Procfile · railway.json · .python-version · .env.example
```

## Desarrollo

### Correr en local

Requisitos: Python 3.12+ y una cuenta en [pey](https://portal.pey.mx).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # agrega tu PEY_API_KEY
uvicorn app.main:app --reload --port 8000
```

Landing en http://localhost:8000, bocina en `/bocina`, app del dueño en `/app`, demo en `/demo` y estado en `/estado`.

### Correr las pruebas

```bash
pip install -r requirements-dev.txt
pytest                                   # unitarias

pip install -r requirements-e2e.txt
python -m playwright install chromium
pytest tests/e2e                         # de punta a punta
```

### Conectar el webhook

pey necesita una URL pública para avisar de los pagos. En local puedes usar un túnel:

```bash
ngrok http 8000        # o: cloudflared tunnel --url http://localhost:8000
```

1. En [portal.pey.mx](https://portal.pey.mx) → **Desarrollador** → ⚙︎ de tu API key, registra `https://<tu-url>/webhooks/pey`.
2. Copia el secreto (`whsec_...`) en `PEY_WEBHOOK_SECRET` y reinicia el servidor.
3. Haz un pago de prueba. Si no llega, revisa los **Logs de Webhook** del portal.

### Generar la voz

Una sola vez, con `ELEVENLABS_API_KEY` en el `.env`:

```bash
python scripts/generate_voice.py          # genera lo que falte en app/static/voice/<voz>/
```

<details>
<summary><b>Variables de entorno</b></summary>

| Variable | Requerida | Descripción |
|---|---|---|
| `PEY_API_KEY` | Sí | API key de pey |
| `PEY_WEBHOOK_SECRET` | Sí | Secreto del webhook (`whsec_...`) |
| `DEMO_PHONE` / `DEMO_PIN` | Recomendada | Cuenta demo pública (Ramón); sus credenciales se muestran en `/app` en computadora |
| `DEMO_PUSH_PER_SESSION` / `DEMO_PUSH_PER_DAY` / `DEMO_PUSH_MAX_AMOUNT` | No | Límites del cobro al celular en la demo (3, 30 y $50) |
| `BUSINESS_NAME` | No | Nombre del negocio demo |
| `DEPOSIT_ACCOUNT_LABEL` | No | Cómo se muestra la cuenta de depósito de la demo, ej. `BBVA ···· 2702` |
| `SESSION_DAYS` | No | Días que dura la sesión (por defecto 90) |
| `PUBLIC_URL` | No | URL pública `https://` para las páginas de regreso del link de pago (por defecto la del proxy) |
| `ADMIN_TOKEN` | No | Activa `/api/admin/merchants` (ver negocios), `/api/admin/waitlist` (lista de espera), `/api/admin/merchants/link` (ligar una CLABE ya registrada en pey) y las copias de la base. Vacío = apagado |
| `PUSH_EXPIRATION` | No | Segundos que dura una solicitud de cobro al celular (mínimo 360; por defecto 900) |
| `PUSH_PER_MINUTE` / `PUSH_PER_DAY` / `PUSH_PER_PHONE_HOUR` | No | Límites del cobro al celular de cada negocio (por defecto 6 por minuto, 150 al día y 4 por hora al mismo número) |
| `FIXED_QR_ID` / `FIXED_QR_STRING` | No | Amarra el QR fijo de la demo; sobrevive reinicios y deploys |
| `ELEVENLABS_API_KEY` / `ELEVENLABS_VOICE_ID` | No | Voz natural; sin llave se usa la voz del navegador |
| `ANTHROPIC_API_KEY` | No | Asistente con lenguaje natural; sin llave usa reglas |
| `CHARGE_EXPIRATION` | No | Segundos que dura un QR con monto (mínimo 360; por defecto 900). El QR fijo nunca expira |
| `BUSINESS_TZ` | No | Zona horaria del negocio para decir las horas y calcular "hoy" (por defecto `America/Mexico_City`) |
| `RECOVERY_POLL_SECONDS` | No | Cada cuántos segundos el respaldo consulta a pey si hay pantallas conectadas (por defecto 45; 0 = apagado) |
| `ANNOUNCE_WINDOW_SECONDS` | No | Solo se anuncian en voz los pagos de los últimos N segundos (por defecto 120) |
| `DB_PATH` | No | Ruta de la base SQLite (en Railway: `/data/bocina.db`) |
| `BACKUP_ENABLED` | No | Copia diaria de la base (por defecto `true`) |
| `BACKUP_DIR` | No | Carpeta de las copias (por defecto `backups/` junto a la base: `/data/backups` en Railway) |
| `BACKUP_KEEP_DAILY` / `BACKUP_KEEP_WEEKLY` | No | Copias diarias que se guardan y semanas anteriores con una copia cada una (por defecto 7 y 4) |
| `RESTORE_BACKUP` | No | Nombre de una copia para restaurarla al arrancar (ver Respaldos). Quitar después |
| `ALLOW_SIMULATION` | No | Permite simular pagos para pruebas; dejar en `false` en producción |

</details>

### Despliegue

El servidor necesita un proceso siempre activo (para los eventos en vivo) y un disco persistente (para SQLite), por lo que se despliega en [Railway](https://railway.com) en lugar de una plataforma serverless.

1. **New Project → Deploy from GitHub repo** y selecciona este repositorio. El comando de arranque se toma de `railway.json`.
2. En el servicio, agrega un **Volume** montado en `/data` (sin volumen, el historial se borra en cada despliegue; el servidor lo avisa en los logs al arrancar).
3. En **Variables**, pega el contenido de tu `.env` (Raw Editor) y define `DB_PATH=/data/bocina.db`.
4. En **Settings → Networking**, genera un dominio público.
5. Actualiza la URL del webhook en el portal de pey a `https://<tu-dominio>/webhooks/pey`.

**Estado y monitoreo.** `/estado` es una página pública que dice si Din funciona: servidor (y desde cuándo), base de datos, si pey contesta, el último aviso de pey, el respaldo de pagos, la última copia de la base, qué parte de los pagos de las últimas 24 h llegó por aviso y qué parte por respaldo, y la latencia. No muestra datos de ningún negocio: ni montos ni cuántos pagos. Los datos en bruto están en `/api/estado`. `/healthz` responde `{"ok": true}` si el proceso contesta y la base abre (503 si no); no depende de pey: si pey se cae, Din sigue arriba y el respaldo trae los pagos al volver. Es el indicado para el healthcheck de Railway (`healthcheckPath` en `railway.json`) y para un monitor externo gratuito como UptimeRobot o Better Stack.

<details>
<summary><b>Respaldos y cómo restaurar una copia</b></summary>

Una vez al día el servidor copia la base a `/data/backups/bocina-AAAA-MM-DD.db` (fecha de `BUSINESS_TZ`), con la API de respaldo de SQLite: la copia es consistente aunque en ese momento lleguen pagos, y se verifica con `PRAGMA integrity_check`. Se guardan las 7 copias diarias más recientes y la más reciente de cada una de las 4 semanas anteriores (se puede volver hasta unas 5 semanas atrás). La copia del día se hace al arrancar si todavía no existe y luego se revisa cada hora.

Esas copias viven en el mismo volumen: sirven si un error o una migración daña la base, no si se pierde el volumen. Para tener una copia fuera de Railway, actívale **Backups** al volumen en Railway y, además, baja una copia de vez en cuando (con `ADMIN_TOKEN`):

```bash
curl -fsS -H "Authorization: Bearer $ADMIN_TOKEN" https://<tu-dominio>/api/admin/backups/latest -o bocina-$(date +%F).db
```

**Restaurar una copia**

1. Elige la copia: `GET /api/admin/backups` (con el token) lista los nombres, o entra con `railway ssh` y corre `ls /data/backups`.
2. En Railway, en **Variables**, agrega `RESTORE_BACKUP=bocina-AAAA-MM-DD.db`. Railway vuelve a desplegar.
3. Al arrancar, antes de abrir la base, el servidor guarda la base actual como `/data/backups/bocina-antes-de-restaurar-<hora>.db`, borra los archivos `-wal` y `-shm` y pone la copia en `/data/bocina.db`. En los logs aparece `Base restaurada desde …`.
4. Quita `RESTORE_BACKUP` de las variables. Si se te olvida, no pasa nada: una marca evita que la misma copia se restaure dos veces.
5. Lo que pasó entre la copia y la restauración (cuentas nuevas, cobros, sesiones) no está en la base restaurada; sigue en `bocina-antes-de-restaurar-…`. Los pagos de las últimas 24 h se recuperan solos: en cuanto se abre una pantalla de un negocio, el respaldo del webhook vuelve a consultar a pey su cuenta (o el QR fijo, en la demo) y los registra sin anunciarlos.

Para restaurar una copia que bajaste a tu compu, súbela a `/data/backups/` (por ejemplo con `railway ssh`) y sigue los mismos pasos.

</details>

<details>
<summary><b>API</b></summary>

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/webhooks/pey` | Recibe pagos de pey (firma verificada e idempotencia) |
| `GET` | `/api/events` | Eventos en vivo (SSE) |
| `GET` | `/api/fixed-qr` | QR fijo activo |
| `POST` | `/api/auth/signup` | Crea la cuenta y registra la CLABE en pey |
| `POST` | `/api/auth/login` · `/api/auth/logout` | Entrar con celular y PIN · salir |
| `GET` | `/api/me` | Persona, negocio y estado de su alta en CoDi |
| `POST` | `/api/account/bank` | Corregir la CLABE si Banxico la rechazó |
| `POST` | `/api/account/store` | Cambiar el nombre del negocio (dueño; bloqueado en la demo) |
| `POST` | `/api/devices/pair` · `/api/devices/claim` | La bocina pide un código · el dueño lo vincula |
| `GET` | `/api/devices/pair` | La bocina pregunta si ya la vincularon; la primera vez que sí, recibe su cookie |
| `POST` | `/api/devices/forget` | La bocina se desvincula a sí misma |
| `POST` | `/api/fixed-qr` | Crea un QR fijo nuevo (dueño; bloqueado en la demo) |
| `POST` | `/api/charges` | Crea un QR con monto |
| `POST` | `/api/push` | Envía un cobro CoDi al celular del cliente |
| `POST` | `/api/push/{id}/dismiss` | Quita de la lista un cobro al celular pendiente |
| `POST` | `/api/links` | Crea un link de pago (tarjeta o CoDi) para mandar por WhatsApp |
| `POST` | `/api/links/{id}/dismiss` | Quita de la lista un link de pago pendiente |
| `GET` | `/api/payments` | Pagos, cobros al celular pendientes y totales de hoy y ayer |
| `GET` | `/api/corte?fecha=AAAA-MM-DD` | Corte del día (dueño): totales, por hora, por tipo, comparaciones y qué revisar; sin fecha es hoy |
| `GET` | `/api/corte.csv?fecha=AAAA-MM-DD` | Los pagos verificados del día para Excel |
| `GET` | `/api/last-payment` | Último pago, con la frase para anunciarlo |
| `POST` | `/api/assistant` | Asistente: responde sobre las ventas o genera un cobro |
| `POST` | `/api/tts` | Texto a voz |
| `GET` | `/api/status` | Estado de la configuración |
| `GET` | `/api/estado` | Estado del servicio (lo que muestra `/estado`) |
| `GET` | `/healthz` | El proceso contesta y la base abre |
| `GET` | `/api/latency` | Del webhook a que la bocina suena: mediana y p95 de 7 días (público, sin datos de negocios) |
| `POST` | `/api/latency/heard` | La bocina reporta cuándo empezó a sonar un pago |
| `GET` | `/api/time` | Hora del servidor en ms, para que las bocinas ajusten su reloj |
| `POST` | `/api/dev/simulate/{id}` | Simula el pago de un cobro (solo con `ALLOW_SIMULATION=true`) |
| `POST` | `/api/waitlist` | Lista de espera de la Din Box desde la landing: nombre, WhatsApp y giro (5 por IP por hora) |
| `GET` | `/api/admin/merchants` | Lista los negocios (con `ADMIN_TOKEN`) |
| `GET` | `/api/admin/waitlist` | Lista de espera de la Din Box, la más reciente primero (con `ADMIN_TOKEN`) |
| `POST` | `/api/admin/merchants/link` | Liga una CLABE ya registrada en pey a un negocio (con `ADMIN_TOKEN`) |
| `GET` · `POST` | `/api/admin/backups` | Lista las copias de la base · hace la de hoy si falta (con `ADMIN_TOKEN`) |
| `GET` | `/api/admin/backups/latest` · `/api/admin/backups/{nombre}` | Baja una copia de la base (con `ADMIN_TOKEN`) |

</details>

## Estado del proyecto

Din está en producción con pagos CoDi reales: cualquier negocio puede crear su cuenta en [usadin.com](https://usadin.com), registrar su CLABE y empezar a cobrar. La Din Box está en lista de espera.
