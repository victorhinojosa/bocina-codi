# Bocina CoDi

[![Pruebas](https://github.com/victorhinojosa/bocina-codi/actions/workflows/tests.yml/badge.svg)](https://github.com/victorhinojosa/bocina-codi/actions/workflows/tests.yml)

**Cobra con CoDi y escucha cada pago.** El cliente escanea el QR del mostrador, paga desde la app de su banco y, en cuanto pey confirma el dinero, la bocina lo dice en voz alta:

> "Recibiste 85 pesos."

Sin terminal, sin capturas de pantalla que revisar y sin instalar nada para el cliente. Y para el dueño, una app en el celular para ver cada pago al instante y cobrar a distancia.

![Demo: un pago real con CoDi; la bocina lo anuncia y la app del dueño lo muestra al instante](docs/demo.gif)

Construido sobre la API de [pey](https://docs.pey.mx) para el Hackatón México 2026.

## Pruébalo en vivo, con un pago real

Esto no es una simulación: está en producción y cobra con CoDi de verdad a través de pey.

1. Abre el **[demo completo](https://web-production-e9e63f91.up.railway.app/demo)** en tu computadora y toca **"Toca para empezar"** para activar el sonido. No necesitas cuenta: entras directo a la tienda demo.
2. Escanea el QR de la bocina con la app de tu banco, en la sección **CoDi**.
3. Paga **$0.01** (o cualquier monto).
4. En segundos la bocina dice **"Recibiste un centavo"** y el celular del dueño imprime el comprobante con tu banco y la clave de rastreo.

En el celular, el mismo `/demo` es más simple: escribe tu número para recibir un cobro de $0.01 en la app de tu banco, o genera un link de pago (ábrelo o compártelo por WhatsApp). Al pagar suena la campana de Din.

El pago es real y llega a la cuenta del proyecto. También puedes abrir por separado la [bocina 3D](https://web-production-e9e63f91.up.railway.app/bocina) o la [app del dueño](https://web-production-e9e63f91.up.railway.app/app).

---

## El problema

Son las dos de la tarde en una tiendita y hay fila. Un cliente paga con transferencia y le enseña su celular a Doña Mari: "ya quedó". Ella no tiene tiempo de abrir la app de su banco, así que confía en la captura de pantalla. Las capturas se pueden falsificar, y por eso muchos negocios todavía prefieren el efectivo.

CoDi existe desde 2019: transferencias inmediatas, sin terminal y sin comisión por tarjeta. Lo que le falta en el mostrador es responder, sin mirar ninguna pantalla, la única pregunta que importa: **¿de verdad me pagaron?**

## La solución: escucharlo

| Para el cliente | Para el tendero | Para el dueño |
|---|---|---|
| Escanea el QR con la app de su banco, pone el monto y paga. Nada que instalar. | Escucha "Recibiste 85 pesos" y sigue atendiendo. Nada que revisar. | Ve cada pago al instante en su celular, con el banco de quien pagó, y cobra a distancia. |

- **La bocina (`/bocina`)**: lleva el QR fijo del negocio y anuncia cada pago en voz alta, uno por uno y en orden aunque lleguen varios a la vez. En el demo es un modelo 3D interactivo; en el roadmap, un aparato de bajo costo.
- **La app del dueño (`/app`)**: los pagos del día y del historial, cobros con monto exacto, cobro directo al celular del cliente y un asistente al que se le pregunta "¿cuánto vendí hoy?".

**La confirmación nunca viene del cliente.** Un pago solo se anuncia cuando pey lo confirma: por el aviso con firma verificada ([Standard Webhooks](https://www.standardwebhooks.com/)) o, si ese aviso se pierde, consultando directamente la API de pey. Una captura de pantalla no hace sonar la bocina.

**Cuentas.** Cada negocio se registra desde la App con el nombre del negocio, el nombre del titular, su CLABE, su celular y un PIN de 6 dígitos. El servidor registra la CLABE en pey (`POST /bank-account`) y Banxico la activa en CoDi en hasta 5 días hábiles; mientras tanto la App muestra el avance y no permite cobrar. Cuando pey avisa con el webhook `bank.account.updated`, se crea el QR fijo del negocio con su `bankAccountId`, así el dinero de cada pago cae directo en su cuenta. Se entra con celular y PIN (5 intentos fallidos bloquean 15 minutos); la sesión dura 90 días en una cookie segura. Cada negocio solo ve y escucha sus propios pagos.

**Bocina vinculada.** La bocina del mostrador no tiene usuario: muestra un código de 6 dígitos y el dueño lo escribe en su App (Perfil → Bocina → Vincular una bocina). Desde ahí solo anuncia los pagos de esa tienda.

**Cuenta demo.** Con `DEMO_PHONE` y `DEMO_PIN`, en computadora `/app` muestra las credenciales de Ramón al lado del teléfono. Todo es real: la cuenta, el QR y los pagos. El cobro al celular está limitado (3 por sesión, 30 al día, máximo $50) y no se puede cambiar el QR fijo.

**Link de pago.** Desde "Agregar monto", "Mandar link de pago" crea una página de pago de pey (tarjeta o CoDi) para mandarla por WhatsApp a quien no está enfrente. El pago llega con el webhook `payment_link.status_updated` (y el respaldo lo revisa con `GET /payment-link/{id}`), se anuncia con sonido y entra al historial como *Link de pago*; el monto es la base más la propina, sin la comisión que paga el cliente. pey no permite elegir la cuenta de depósito del link, así que por ahora solo está disponible en la cuenta que cobra en la cuenta de la API key (la demo): a un negocio con CLABE propia nunca se le cobra en nuestra cuenta. Necesita HTTPS (Railway o `PUBLIC_URL`).

**Sonido de pago.** Cada pago suena con un "ka-ching" sintetizado en la bocina y, por defecto, también en el celular del dueño (se puede apagar en Perfil → Bocina).

**Voz pregenerada.** Los anuncios no llaman a ElevenLabs: se arman con 148 audios cortos generados una sola vez ("Recibiste" · "cincuenta" · "pesos" · "con" · "veinte" · "centavos"). Cubren cualquier monto hasta $99,999.99, el botón "Último pago" con su hora y los avisos ("Sin conexión"). El servidor manda en cada aviso la lista de piezas (`speechParts`) y el navegador las reproduce seguidas con Web Audio. Si falta algún audio o el monto es mayor, se usa ElevenLabs en vivo o la voz del teléfono. Las respuestas del asistente sí se generan en vivo, solo cuando se pregunta por voz. Para generar la voz (una vez, con `ELEVENLABS_API_KEY` en el `.env`):

```bash
python scripts/generate_voice.py          # genera lo que falte en app/static/voice/<voz>/
```

**Respaldo del webhook.** Mientras haya una pantalla conectada, el servidor consulta a pey cada 45 s (y en cuanto una pantalla se reconecta) los pagos del QR fijo, de los QR con monto y de los cobros al celular pendientes. El `transactionId` es la clave: un pago nunca se guarda ni se anuncia dos veces, llegue primero por el webhook o por el respaldo. Solo se anuncian en voz los pagos de los últimos 2 minutos; los más viejos entran al historial marcados como *Recuperado*. Cada pago guarda `paid_at` (cuándo pagó, según pey), `received_at` (cuándo llegó el webhook) y `created_at` (cuándo lo registró la app).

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
                       GET /transaction/codi/qr/{id} cada 45 s y al reconectar
                                         │
                                  Server-Sent Events
                         ┌───────────────┴───────────────┐
                         ▼                               ▼
                 Bocina: "Recibiste 85 pesos"    App: comprobante y
                 + registro del pago             movimientos al instante
```

## Funcionalidades

**Bocina (mostrador)**
- QR fijo (`amount: 0`, sin expiración): el cliente ingresa el monto al pagar.
- Anuncio por voz de cada pago, con fila: si llegan varios pagos a la vez se anuncian uno por uno, completos y en orden.
- Bocina 3D interactiva: botones de volumen y repetir el último pago (también con teclado: ↑ ↓ y U); el LED indica el estado.
- Registro en vivo de los pagos verificados por pey y de la conexión; avisa en voz si se pierde la conexión.
- Mide su latencia: cada bocina reporta cuándo empezó a sonar un pago real, con su reloj ajustado al del servidor (tres idas y vueltas, como NTP). La landing publica la mediana y el p95 de los últimos 7 días, del webhook de pey a que suena. El tiempo de pey (del banco a su webhook) no lo controlamos ni lo sumamos: por eso dice "después de que pey confirma".

**App del dueño**
- Total de hoy (y de ayer) y movimientos de los últimos 30 días agrupados por día, en tiempo real.
- Cada movimiento muestra el banco y los últimos 4 dígitos de la cuenta de quien pagó.
- Botón "Cobrar": muestra el QR fijo y permite agregar un monto para generar un QR con monto exacto, que vence a los 15 minutos (el QR fijo nunca vence).
- Cobro al celular: con el monto y el número del cliente, pey le envía el cobro CoDi a la app de su banco. Queda como pendiente con cuenta regresiva y se confirma al llegar el pago; si vence o falla, se puede reenviar o generar un QR con el mismo monto. Si una misma venta se paga dos veces, se marca como pago duplicado. Para que una sesión robada o un error no llene de solicitudes a nadie, cada negocio puede mandar 6 por minuto, 150 al día y 4 por hora al mismo número.
- Comprobante de "Pago recibido" con el monto en letra, el banco de origen y la clave de rastreo.
- Corte del día (toca la tarjeta de Hoy): total y ticket promedio, comparación con ayer y con el mismo día de la semana pasada (si es hoy, hasta esta misma hora), pagos por hora, cuánto entró por cada tipo de cobro y qué revisar: pagos con otro monto, ventas pagadas dos veces, cobros sin pagar y pagos que trajo el respaldo. Se escucha en voz, se comparte por WhatsApp y se baja para Excel. Se puede ver cualquier día del último año.
- Búsqueda de pagos y asistente por texto o voz en la misma barra: "¿Cuánto vendí hoy?", "¿Cómo me fue hoy?", "Cóbrale 90 de dos tortas".
- Perfil con Mi QR para compartir como imagen, cuenta de depósito y ajustes de sonido.
- Registro con CLABE (validada al escribirla, con el nombre del banco) y entrada con celular y PIN.
- Pantalla de activación mientras Banxico da de alta la CLABE en CoDi; cambia sola al quedar lista.
- Vincular la bocina del mostrador con un código de 6 dígitos.
- Ajustes para cambiar el nombre del negocio (sin crear otro QR: el impreso sigue funcionando).
- Instalable como app (PWA).

**Demo (`/demo`)**
- Sin cuenta: entra solo a la tienda demo con su propia cookie, sin tocar la sesión de tu negocio si tienes una.
- En computadora: la bocina con el QR y "Toca para empezar" (activa el sonido), la app del dueño al lado reaccionando al mismo pago, "Escuchar el último pago real", el cobro a tu celular y los pagos reales recientes.
- En el celular: paga $0.01 desde el mismo teléfono con un cobro CoDi a tu número o un link de pago (ábrelo o compártelo por WhatsApp). Al volver de la app del banco o de pey, suena la campana de Din.

## Stack

- **Backend:** Python, FastAPI, SQLite, Server-Sent Events.
- **Pagos:** API de pey (CoDi), webhooks firmados con Standard Webhooks.
- **Voz:** ElevenLabs (texto a voz) con respaldo en la voz del navegador; Web Speech API para dictado.
- **Asistente:** LLM vía API de Anthropic (opcional; sin llave funciona con reglas simples).
- **Frontend:** HTML, CSS y JavaScript sin frameworks.

## Estructura

```
app/
  main.py            Arma la app: rutas, arranque y respaldo en segundo plano
  config.py          Variables de entorno
  db.py              Tablas SQLite y migraciones
  timeutil.py        Horas en la zona del negocio (BUSINESS_TZ) y horas habladas
  speech.py          Montos en letra y frases para la voz
  pey.py             Cliente de la API de pey
  payments.py        Registrar un pago (una sola vez), anunciarlo e historial
  recovery.py        Respaldo del webhook: recupera pagos consultando a pey
  backup.py          Copia diaria de la base, retención y restaurar al arrancar
  events.py          Eventos en vivo (SSE)
  routes/            Endpoints: cobros, historial, webhook, voz, páginas, estado
  static/
    index.html       Mostrador: bocina 3D interactiva
    app.html         App del dueño
    demo.html        Demo: bocina y app lado a lado con el mismo pago
    soundbox-display.js  Modelo 3D de la bocina (three.js)
    pey-codi.svg     Logo pey · CoDi
    vendor/three/    three.js r170
    common.js        Fila de voz, eventos en vivo y utilidades compartidas
    icon.svg
docs/demo.gif        GIF del demo para este README
tests/               Pruebas (pytest)
requirements.txt
requirements-dev.txt Dependencias para las pruebas
requirements-e2e.txt Playwright, para las pruebas de punta a punta
Procfile             Comando de arranque
railway.json         Configuración de despliegue en Railway
.env.example         Variables de entorno
```

## Correr en local

Requisitos: Python 3.12+ y una cuenta en [pey](https://portal.pey.mx).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # agrega tu PEY_API_KEY
uvicorn app.main:app --reload --port 8000
```

- Landing: http://localhost:8000
- Bocina: http://localhost:8000/bocina
- App del dueño: http://localhost:8000/app
- Demo: http://localhost:8000/demo

### Pruebas

```bash
pip install -r requirements-dev.txt
pytest
```

Cubren firma inválida, webhooks duplicados, monto incorrecto, dos pagos de la misma venta, webhook que llega después de recuperar el pago, el respaldo al reconectar y las horas en la zona del negocio. No llaman a pey ni usan las llaves del `.env`.

De punta a punta, el demo en un navegador de verdad ([`tests/e2e`](tests/e2e)): un servidor Din real con base temporal y un pey falso, Chromium con Playwright y pagos que entran como webhooks firmados. Prueba el escenario de la compu (la bocina lo anuncia en menos de 3 segundos y el celular del dueño imprime el comprobante), el cobro al celular (suena la campana, no la frase) y el link de pago que regresa de pey a `/demo?pagado=1`.

```bash
pip install -r requirements-e2e.txt
python -m playwright install chromium
pytest tests/e2e
```

En GitHub corren solas en cada push a `main` y en cada pull request, con Python 3.12 (el de producción) y 3.13, y las de punta a punta en un trabajo aparte ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)).

### Conectar el webhook

pey necesita una URL pública para avisar de los pagos. En local puedes usar un túnel:

```bash
ngrok http 8000        # o: cloudflared tunnel --url http://localhost:8000
```

1. En [portal.pey.mx](https://portal.pey.mx) → **Desarrollador** → ⚙︎ de tu API key, registra `https://<tu-url>/webhooks/pey`.
2. Copia el secreto (`whsec_...`) en `PEY_WEBHOOK_SECRET` y reinicia el servidor.
3. Haz un pago de prueba. Si no llega, revisa los **Logs de Webhook** del portal.

## Variables de entorno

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
| `ADMIN_TOKEN` | No | Activa `/api/admin/merchants` (ver negocios) y `/api/admin/merchants/link` (ligar una CLABE ya registrada en pey). Vacío = apagado |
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
| `RESTORE_BACKUP` | No | Nombre de una copia para restaurarla al arrancar (ver [Respaldos](#respaldos)). Quitar después |
| `ALLOW_SIMULATION` | No | Permite simular pagos para pruebas; dejar en `false` en producción |

## Despliegue

El servidor necesita un proceso siempre activo (para los eventos en vivo) y un disco persistente (para SQLite), por lo que se despliega en [Railway](https://railway.com) en lugar de una plataforma serverless.

1. **New Project → Deploy from GitHub repo** y selecciona este repositorio. El comando de arranque se toma de `railway.json`.
2. En el servicio, agrega un **Volume** montado en `/data` (sin volumen, el historial se borra en cada despliegue; el servidor lo avisa en los logs al arrancar).
3. En **Variables**, pega el contenido de tu `.env` (Raw Editor) y define `DB_PATH=/data/bocina.db`.
4. En **Settings → Networking**, genera un dominio público.
5. Actualiza la URL del webhook en el portal de pey a `https://<tu-dominio>/webhooks/pey`.

### Estado y monitoreo

- **`/estado`**: página pública que dice si Din funciona: servidor (y desde cuándo), base de datos, si pey contesta, el último aviso de pey, el respaldo de pagos, la última copia de la base, qué parte de los pagos de las últimas 24 h llegó por aviso y qué parte por respaldo, y la latencia. No muestra datos de ningún negocio: ni montos ni cuántos pagos. Los datos en bruto están en `/api/estado`.
- **`/healthz`**: responde `{"ok": true}` si el proceso contesta y la base abre (503 si no). No depende de pey: si pey se cae, Din sigue arriba y el respaldo trae los pagos al volver. Es el indicado para el healthcheck de Railway (`healthcheckPath` en `railway.json`) y para un monitor externo gratuito como UptimeRobot o Better Stack, que avisa por correo si Din deja de contestar.

### Respaldos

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

## API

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
| `POST` | `/api/fixed-qr` | Crea un QR fijo nuevo (dueño; bloqueado en la demo) |
| `POST` | `/api/charges` | Crea un QR con monto |
| `POST` | `/api/push` | Envía un cobro CoDi al celular del cliente |
| `POST` | `/api/push/{id}/dismiss` | Quita de la lista un cobro al celular pendiente |
| `POST` | `/api/links` | Crea un link de pago (tarjeta o CoDi) para mandar por WhatsApp |
| `GET` | `/api/payments` | Pagos, cobros al celular pendientes y totales de hoy y ayer |
| `GET` | `/api/corte?fecha=AAAA-MM-DD` | Corte del día (dueño): totales, por hora, por tipo, comparaciones y qué revisar; sin fecha es hoy |
| `GET` | `/api/corte.csv?fecha=AAAA-MM-DD` | Los pagos verificados del día para Excel |
| `GET` | `/api/last-payment` | Último pago, con la frase para anunciarlo |
| `POST` | `/api/assistant` | Asistente: responde sobre las ventas o genera un cobro |
| `POST` | `/api/tts` | Texto a voz |
| `GET` | `/api/status` | Estado de la configuración |
| `GET` | `/api/latency` | Del webhook a que la bocina suena: mediana y p95 de 7 días (público, sin datos de negocios) |
| `POST` | `/api/latency/heard` | La bocina reporta cuándo empezó a sonar un pago |
| `GET` | `/api/time` | Hora del servidor en ms, para que las bocinas ajusten su reloj |
| `GET` · `POST` | `/api/admin/backups` | Lista las copias de la base · hace la de hoy si falta (con `ADMIN_TOKEN`) |
| `GET` | `/api/admin/backups/latest` · `/api/admin/backups/{nombre}` | Baja una copia de la base (con `ADMIN_TOKEN`) |

## Roadmap

- **Bocina física de bajo costo** (ESP32 + bocina + WiFi) conectada al mismo flujo de eventos.
- **Enlace de pago** para compartir por WhatsApp, como respaldo cuando el cliente no tiene CoDi ligado a su número.
- **Ajustes de la bocina desde la app:** voz y volumen guardados en el servidor, para controlar la bocina del mostrador desde el celular.
- **Varios negocios:** alta con nombre y cuenta propios, en lugar de un solo negocio configurado por variables de entorno.
