// Bocina CoDi — utilidades compartidas entre el Mostrador (/) y la Caja (/caja).
(() => {
  // ---------- preferencias (mismo origen = compartidas entre pestañas) ----------
  const PREF_KEY = "bocina.prefs";
  const DEFAULTS = { voiceMode: "elevenlabs", cajaSound: false, volume: 0.8 };
  function prefs() {
    try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(PREF_KEY) || "{}") }; } catch { return { ...DEFAULTS }; }
  }
  function setPref(k, v) {
    try { const p = prefs(); p[k] = v; localStorage.setItem(PREF_KEY, JSON.stringify(p)); } catch {}
  }

  // ---------- utilidades ----------
  const $ = (id) => document.getElementById(id);
  const money = (n) => "$" + Number(n).toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const hhmm = (ts) => new Date(ts * 1000).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit" });
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // Demo (/demo, o una página con ?demo=1): cada llamada se marca y el servidor usa la cookie del demo,
  // nunca la de tu negocio.
  const DEMO = location.pathname === "/demo" || new URLSearchParams(location.search).get("demo") === "1";
  const demoHeaders = DEMO ? { "X-Din-Demo": "1" } : {};

  // La sesión vive en una cookie httpOnly (la página nunca ve el token). Si el servidor responde 401,
  // la sesión venció o la bocina se desvinculó: la página escucha "din:auth" y muestra cómo entrar.
  async function api(url, opts = {}) {
    const headers = { "Content-Type": "application/json", ...demoHeaders };
    const r = await fetch(url, { credentials: "same-origin", ...opts, headers: { ...headers, ...(opts.headers || {}) } });
    const d = await r.json().catch(() => ({}));
    if (r.status === 401 && !opts.quiet) window.dispatchEvent(new CustomEvent("din:auth"));
    if (!r.ok) {
      // El servidor manda {code, message} en errores de pey para que la página ofrezca la salida correcta
      const det = d.detail;
      const msg = typeof det === "string" ? det : det?.message || (Array.isArray(det) ? "Revisa los datos" : JSON.stringify(det || d));
      const err = new Error(msg); err.status = r.status; err.code = det?.code || null;
      throw err;
    }
    return d;
  }

  function toast(msg, ms = 3500) {
    let t = $("toast");
    if (!t) { t = document.createElement("div"); t.id = "toast"; t.className = "toast"; document.body.appendChild(t); }
    t.textContent = msg; t.classList.add("show");
    clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), ms);
  }

  let status = {};
  async function loadStatus() {
    try { status = await api("/api/status"); } catch { status = {}; }
    Clips.init();   // si hay voz pregenerada, empieza a descargarla
    return status;
  }

  // ---------- sonido ----------
  // Chrome no deja sonar audio hasta que la persona toca la página una vez.
  // No ponemos pantalla de bloqueo: desbloqueamos con el primer toque/tecla y avisamos si hace falta.
  let audioCtx = null;
  let unlocked = !!(navigator.userActivation && navigator.userActivation.hasBeenActive);
  const soundListeners = new Set();
  const notifySound = () => soundListeners.forEach((fn) => fn(unlocked));
  function unlockAudio() {
    // iPhone: sin esto el switch de silencio apaga Web Audio (Safari 16.4+)
    try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch {}
    try { audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)(); audioCtx.resume(); } catch {}
    try { speechSynthesis.speak(new SpeechSynthesisUtterance(" ")); } catch {}
    if (!unlocked) { unlocked = true; notifySound(); }
  }
  function markBlocked() { if (unlocked) { unlocked = false; notifySound(); } }
  ["pointerdown", "keydown", "touchstart"].forEach((ev) => document.addEventListener(ev, unlockAudio, { passive: true }));
  const volume = () => Math.max(0, Math.min(1, Number(prefs().volume ?? 0.8)));
  function setVolume(v) { setPref("volume", Math.round(Math.max(0, Math.min(1, v)) * 10) / 10); return volume(); }

  // Sonido de pago: "ka-ching" de caja registradora, sintetizado (sin archivos de audio).
  // Un golpecito metálico (ka) y dos campanadas brillantes que se desvanecen (ching).
  function chime() {
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      const ctx = audioCtx, vol = volume();
      if (ctx.state !== "running") ctx.resume().catch(() => {});   // al volver de otra app (p. ej. el banco)
      if (vol === 0) return;
      const out = ctx.createGain(); out.gain.value = 0.9 * vol; out.connect(ctx.destination);
      const t0 = ctx.currentTime + 0.01;
      // ka: ruido corto filtrado, como la palanca de la caja
      const len = Math.floor(ctx.sampleRate * 0.05), buf = ctx.createBuffer(1, len, ctx.sampleRate), d = buf.getChannelData(0);
      for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3);
      const noise = ctx.createBufferSource(); noise.buffer = buf;
      const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = 2800; bp.Q.value = 1.2;
      const ng = ctx.createGain(); ng.gain.value = 0.5;
      noise.connect(bp); bp.connect(ng); ng.connect(out); noise.start(t0);
      // ching: dos campanadas con parciales metálicos
      const bell = (t, base, peak) => {
        [[1, 1], [2.76, 0.35], [5.4, 0.12]].forEach(([mult, amp]) => {
          const o = ctx.createOscillator(), g = ctx.createGain();
          o.type = "sine"; o.frequency.value = base * mult;
          g.gain.setValueAtTime(0.0001, t);
          g.gain.exponentialRampToValueAtTime(peak * amp, t + 0.008);
          g.gain.exponentialRampToValueAtTime(0.0001, t + (mult === 1 ? 0.9 : 0.35));
          o.connect(g); g.connect(out); o.start(t); o.stop(t + 1);
        });
      };
      bell(t0 + 0.05, 1318.5, 0.32);   // Mi6
      bell(t0 + 0.17, 1975.5, 0.26);   // Si6
    } catch {}
  }

  function browserSay(text) {
    return new Promise((res) => {
      try {
        const u = new SpeechSynthesisUtterance(text); u.lang = "es-MX"; u.volume = volume();
        u.onend = res;
        u.onerror = (e) => { if (e.error === "not-allowed") markBlocked(); res(); };
        speechSynthesis.speak(u); // sin cancel(): la cola garantiza que no haya nada sonando
      } catch { res(); }
    });
  }

  async function elevenSay(text) {
    const r = await fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json", ...demoHeaders }, body: JSON.stringify({ text }) });
    if (!r.ok) throw new Error((await r.text()).slice(0, 200));
    const url = URL.createObjectURL(await r.blob());
    try {
      const a = new Audio(url); a.volume = volume();
      await new Promise((res, rej) => {
        a.onended = res; a.onerror = () => rej(new Error("audio"));
        a.play().catch((err) => { if (err.name === "NotAllowedError") markBlocked(); rej(err); });
      });
    } finally { URL.revokeObjectURL(url); }
  }

  // ---------- VOZ PREGENERADA ----------
  // Los anuncios se arman con audios cortos ("Recibiste" · "cincuenta" · "pesos"…) generados una sola vez con
  // ElevenLabs. Se descargan una vez (el navegador los guarda), se les quita el silencio de las orillas y se
  // reproducen seguidos con Web Audio. Así un pago nunca llama a ElevenLabs.
  const Clips = (() => {
    let manifest = null, base = "", started = false;
    const buffers = new Map();
    const ctx = () => (audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)());

    // AJUSTES DEL ARMADO (todo lo que decide cómo suena la frase). Se pueden probar en vivo desde la
    // consola del navegador, p. ej.:  Bocina.Clips.tuning.gaps.ultimo_pago = 0.3   y presionar "Último pago".
    const tuning = {
      threshold: 0.006,   // volumen bajo el cual se considera silencio al recortar las orillas de cada audio
      leadMs: 45,         // aire que se deja ANTES de la voz (más = no se come el inicio suave: "s", "f", "c")
      tailMs: 25,         // aire que se deja DESPUÉS de la voz
      fadeMs: 6,          // entrada/salida suave de cada audio para que no haga "clic"
      gap: 0.04,          // pausa normal entre palabras (segundos)
      gaps: { simulacion: 0.28, ultimo_pago: 0.05 },   // pausa después de estas piezas (los números empiezan en
                                                       // seco: tras una pausa larga suenan cortados)
      beforeTime: 0.18,   // pausa antes de la hora ("…pesos · a las siete…"), como una coma
    };
    // Recorta el silencio de las orillas según los ajustes (se hace al reproducir: así un cambio en
    // `tuning` se escucha de inmediato)
    function trimmed(buf) {
      const d = buf.getChannelData(0), sr = buf.sampleRate;
      let a = 0, b = d.length - 1;
      while (a < b && Math.abs(d[a]) < tuning.threshold) a++;
      while (b > a && Math.abs(d[b]) < tuning.threshold) b--;
      return { offset: Math.max(0, a - sr * tuning.leadMs / 1000) / sr, end: Math.min(d.length - 1, b + sr * tuning.tailMs / 1000) / sr };
    }
    async function load(key) {
      if (buffers.has(key)) return;
      const c = manifest.clips[key];
      const data = await (await fetch(`${base}${c.file}?v=${c.hash}`)).arrayBuffer();
      buffers.set(key, await ctx().decodeAudioData(data));
    }
    async function init() {
      if (started || !status.voice?.clips) return;
      started = true;
      base = `/static/voice/${encodeURIComponent(status.voice.id)}/`;
      try { manifest = await (await fetch(base + "manifest.json", { cache: "no-cache" })).json(); }
      catch { manifest = null; return; }
      const keys = Object.keys(manifest.clips || {});   // en segundo plano, de 8 en 8
      for (let i = 0; i < keys.length; i += 8) await Promise.all(keys.slice(i, i + 8).map((k) => load(k).catch(() => {})));
    }
    const has = (parts) => !!(manifest && parts?.length && parts.every((p) => manifest.clips?.[p]));
    const gapAfter = (p, next) => tuning.gaps[p] ?? (next?.startsWith("a_la") ? tuning.beforeTime : tuning.gap);
    async function play(parts) {
      await Promise.all(parts.map(load));
      const c = ctx();
      if (c.state !== "running") { try { await c.resume(); } catch {} }
      if (c.state !== "running") { markBlocked(); return; }
      const out = c.createGain(); out.gain.value = volume(); out.connect(c.destination);
      let t = c.currentTime + 0.05;
      const fade = tuning.fadeMs / 1000;
      parts.forEach((p, i) => {
        const buf = buffers.get(p), { offset, end } = trimmed(buf), len = end - offset;
        const src = c.createBufferSource(), g = c.createGain();
        src.buffer = buf; src.connect(g); g.connect(out);
        g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(1, t + fade);
        g.gain.setValueAtTime(1, t + len - fade); g.gain.linearRampToValueAtTime(0, t + len);
        src.start(t, offset, len);
        t += len + gapAfter(p, parts[i + 1]);
      });
      await sleep((t - c.currentTime) * 1000);
    }
    return { init, has, play, tuning, get ready() { return !!manifest; } };
  })();

  // Dice UN texto completo y resuelve cuando terminó de sonar.
  // `parts`: piezas de la voz pregenerada; si están todas, se usan (sin llamar a ElevenLabs).
  async function sayNow(text, parts) {
    const mode = prefs().voiceMode;
    if (mode === "off" || volume() === 0) { await sleep(2200); return; } // sin voz, igual damos tiempo a ver la pantalla
    const guard = sleep(Math.max(6000, text.length * 150)); // por si el audio se atora, la cola no se congela
    const speak = (async () => {
      if (mode === "elevenlabs" && Clips.has(parts)) {
        try { await Clips.play(parts); return; } catch (e) { console.warn("Voz pregenerada falló, uso respaldo:", e.message); }
      }
      if (mode === "elevenlabs" && status.elevenlabs) {
        try { await elevenSay(text); return; } catch (e) { console.warn("ElevenLabs falló, uso voz del navegador:", e.message); }
      }
      await browserSay(text);
    })();
    await Promise.race([speak, guard]);
  }

  // ---------- COLA DE VOZ: uno por uno, completos, en orden de llegada ----------
  const Voice = (() => {
    const queue = [];
    let busy = false;
    let idleCb = null;
    const listeners = new Set();
    const notify = () => listeners.forEach((fn) => fn(queue.length, busy));

    function enqueue(item) { queue.push(item); notify(); if (!busy) run(); }

    async function run() {
      busy = true;
      while (queue.length) {
        const it = queue.shift();
        notify();
        try {
          it.onStart?.(queue.length);
          if (it.chime) { chime(); await sleep(650); }   // que suene el ka-ching antes de la voz
          await sayNow(it.text, it.parts);
          await sleep(it.gap ?? 500); // pausa entre anuncios para que se distingan
          it.onEnd?.();
        } catch (e) { console.warn("Error en la cola de voz", e); }
      }
      busy = false; notify();
      idleCb?.();
    }

    return {
      enqueue,
      onIdle(fn) { idleCb = fn; },
      onChange(fn) { listeners.add(fn); },
      get pending() { return queue.length; },
      get busy() { return busy; },
    };
  })();

  // ---------- eventos en vivo ----------
  // Diferencia entre el reloj del servidor y el de este aparato, para medir la latencia con la hora del servidor
  // aunque el reloj del celular esté adelantado. Como NTP: 3 idas y vueltas, se queda la más rápida (menos error).
  let clockOffset = 0;
  const serverNow = () => Date.now() + clockOffset;
  async function syncClock() {
    let best = null;
    for (let i = 0; i < 3; i++) {
      try {
        const t0 = Date.now();
        const { serverMs } = await (await fetch("/api/time", { cache: "no-store" })).json();
        const t1 = Date.now();
        if (serverMs && (!best || t1 - t0 < best.rtt)) best = { rtt: t1 - t0, offset: serverMs - (t0 + t1) / 2 };
      } catch {}
    }
    if (best) clockOffset = best.offset;
  }
  function connect(handlers) {
    const live = $("live");
    let es = null, watchdog = null, lastBeat = 0, isOn = false;
    const setLive = (on, txt) => {
      if (on !== isOn) { isOn = on; handlers.connection?.(on); }   // la página decide cómo mostrarlo
      if (!live) return; live.classList.toggle("on", on); live.querySelector("span").textContent = txt;
    };
    const beat = () => { lastBeat = Date.now(); };
    function open() {
      if (es) es.close();
      es = new EventSource(DEMO ? "/api/events?demo=1" : "/api/events");
      es.addEventListener("hello", () => { beat(); setLive(true, "En vivo"); handlers.hello?.(); syncClock(); });
      es.addEventListener("ping", () => { beat(); if (!isOn) setLive(true, "En vivo"); });
      for (const type of ["payment", "history", "fixed", "pending", "account"]) {   // history = pago recuperado o tardío, sin voz; account = cambió el alta en CoDi
        es.addEventListener(type, (ev) => { beat(); handlers[type]?.(JSON.parse(ev.data)); });
      }
      es.onerror = () => setLive(false, "Reconectando…");
    }
    open();
    // el servidor manda un latido cada 15 s; si pasan 35 s sin nada, la conexión murió sin avisar
    watchdog = setInterval(() => {
      if (lastBeat && Date.now() - lastBeat > 35000) { setLive(false, "Reconectando…"); lastBeat = Date.now(); open(); }
    }, 5000);
    return { close() { clearInterval(watchdog); es?.close(); } };
  }

  // ---------- dictado ----------
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  function dictate({ onStart, onPartial, onFinal, onError, onEnd }) {
    if (!SR) { toast("Tu navegador no soporta dictado. Usa Chrome."); return null; }
    const rec = new SR(); rec.lang = "es-MX"; rec.interimResults = true;
    let finalText = "";
    rec.onresult = (e) => {
      const t = [...e.results].map((r) => r[0].transcript).join(" ");
      onPartial?.(t);
      if (e.results[e.results.length - 1].isFinal) finalText = t;
    };
    rec.onerror = (e) => onError?.(e.error);
    rec.onend = () => { onEnd?.(); if (finalText) onFinal?.(finalText); };
    onStart?.(); rec.start();
    return rec;
  }

  async function askAssistant(text) {
    return api("/api/assistant", { method: "POST", body: JSON.stringify({ text }) });
  }

  // Logo Din horizontal (símbolo D-moneda + "Din") en un canvas, centrado en (cx, cy).
  // S = lado de la caja del símbolo (viewBox 120). Separación = ancho del centro de la moneda.
  const DIN_D = "M18 12H58A48 48 0 0 1 58 108H18Z M58 38A22 22 0 1 0 58 82A22 22 0 1 0 58 38Z";
  function drawDinLogo(g, cx, cy, S, { ink, coin, font }) {
    g.save();
    g.font = `800 ${S * 1.1}px ${font}`;
    const tw = g.measureText("Din").width, symW = S * 88 / 120, gap = S * 22 / 120;
    const x0 = cx - (symW + gap + tw) / 2;
    g.translate(x0 - S * 18 / 120, cy - S / 2); g.scale(S / 120, S / 120);
    g.fillStyle = ink; g.fill(new Path2D(DIN_D), "evenodd");
    g.fillStyle = coin; g.beginPath(); g.arc(58, 60, 11, 0, Math.PI * 2); g.fill();
    g.restore(); g.save();
    g.font = `800 ${S * 1.1}px ${font}`; g.fillStyle = ink; g.textAlign = "left"; g.textBaseline = "alphabetic";
    g.fillText("Din", x0 + symW + gap, cy + S * 0.4);
    g.restore();
  }

  window.Bocina = {
    drawDinLogo, DEMO,
    $, money, hhmm, esc, sleep, api, toast, prefs, setPref,
    loadStatus, get status() { return status; },
    unlockAudio, chime, Voice, Clips, connect, serverNow, dictate, askAssistant, volume, setVolume,
    get soundUnlocked() { return unlocked; },
    // ¿Puede sonar ya? (al volver de otra app el celular puede tener el audio en pausa hasta otro toque)
    audioReady() { return !!audioCtx && audioCtx.state === "running"; },
    onSoundChange(fn) { soundListeners.add(fn); fn(unlocked); },
  };
})();
