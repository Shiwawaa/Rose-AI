/* ═══════════════════════════════════════════════════════════════════
   ROSE — Smart Bedroom AI
   File 3/3 : app.js

   Module Map:
   ┌──────────────────────────────────────────────────────────────┐
   │  State        → single source of truth for all device data   │
   │  VoiceEngine  → SpeechRecognition + SpeechSynthesis (offline)│
   │  API          → talks to the local Rose daemon (/api/*)      │
   │  Controls     → direct device interaction handlers           │
   │  UI           → all DOM rendering                            │
   │  App          → orchestrator — boots everything              │
   └──────────────────────────────────────────────────────────────┘

   PRODUCTION SWAP:
   Replace API.call() body with a fetch to:
     POST http://localhost:11434/api/chat  (Ollama)
   and use "mistral" or "llama3.1" as the model.
   Everything else stays identical.
   ═══════════════════════════════════════════════════════════════ */

"use strict";


/* ══════════════════════════════════════════════════════════════════
   2. DEVICE METADATA
   ══════════════════════════════════════════════════════════════════ */
const DEVICE_META = {
  lights:    { label:"Lights",    icon:"💡", clr:"#ffd166", rgb:"255,209,102" },
  neons:     { label:"Neons",     icon:"🌈", clr:"#c77dff", rgb:"199,125,255" },
  ac:        { label:"AC",        icon:"❄️",  clr:"#00d4ff", rgb:"0,212,255"   },
  curtains:  { label:"Curtains",  icon:"🪟",  clr:"#95d5b2", rgb:"149,213,178" },
  projector: { label:"Projector", icon:"🎬",  clr:"#ff9a3c", rgb:"255,154,60"  },
  tv:        { label:"TV",        icon:"📺",  clr:"#4cc9f0", rgb:"76,201,240"  },
};


/* ══════════════════════════════════════════════════════════════════
   3. STATE
   ══════════════════════════════════════════════════════════════════ */
const State = {
  status:      "idle",        // idle | thinking | speaking
  isRecording: false,
  history:     [],            // conversation history for the LLM

  devices: {
    lights:    { state:"off",    brightness:70, color:"warm"    },
    neons:     { state:"off",    color:"purple", effect:"solid" },
    ac:        { state:"off",    temp:22                        },
    curtains:  { position:"closed"                              },
    projector: { scene:"off"                                    },
    tv:        { state:"off"                                    },
  },
};


/* ══════════════════════════════════════════════════════════════════
   5. VOICE ENGINE
   Uses Web Speech API — works offline on Chrome/Edge/Safari iOS.
   SpeechRecognition  → mic input  (offline, on-device)
   SpeechSynthesis    → Rose speaks (offline, system TTS voices)
   ══════════════════════════════════════════════════════════════════ */
const VoiceEngine = {
  recognition: null,
  synth: window.speechSynthesis,
  _lastTranscript: "",
  _supported: false,

  init() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      console.warn("[Rose] SpeechRecognition not supported in this browser.");
      return;
    }
    this._supported = true;
    const r = new SR();
    r.continuous      = false;
    r.interimResults  = true;
    r.lang            = "en-US";
    r.maxAlternatives = 1;

    r.onstart = () => {
      State.isRecording = true;
      UI.setRecordingState(true);
    };

    r.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) this._lastTranscript = t;
        else interim = t;
      }
      // Show interim in input field
      const inp = $("userInput");
      if (inp && interim) inp.value = interim;
    };

    r.onend = () => {
      State.isRecording = false;
      UI.setRecordingState(false);
      const text = (this._lastTranscript || $("userInput")?.value || "").trim();
      this._lastTranscript = "";
      if ($("userInput")) $("userInput").value = "";
      if (text) App.sendMessage(text, true);
    };

    r.onerror = (e) => {
      console.error("[Rose] Speech error:", e.error);
      State.isRecording = false;
      UI.setRecordingState(false);
      if (e.error !== "no-speech" && e.error !== "aborted") {
        UI.addMessage("rose", "I couldn't catch that — please try again.", false);
      }
    };

    this.recognition = r;
  },

  toggle() {
    if (!this._supported) {
      UI.addMessage("rose", "Voice input isn't supported in this browser. Try Chrome or Edge.", false);
      return;
    }
    if (State.isRecording) {
      this.recognition.stop();
    } else {
      this._lastTranscript = "";
      try { this.recognition.start(); }
      catch(e) { /* already started */ }
    }
  },

  cancel() {
    if (this.recognition && State.isRecording) {
      this._lastTranscript = "";
      this.recognition.abort();
    }
    State.isRecording = false;
    UI.setRecordingState(false);
    if ($("userInput")) $("userInput").value = "";
  },

  speak(text) {
    if (!this.synth) return;
    this.synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.rate  = 0.96;
    u.pitch = 1.08;
    u.volume = 1;
    // Prefer a female voice if available
    const voices = this.synth.getVoices();
    const female = voices.find(v =>
      v.name.includes("Samantha") || v.name.includes("Google UK English Female") ||
      v.name.includes("Female")   || v.name.includes("Victoria") ||
      v.name.includes("Karen")    || v.name.includes("Moira")
    );
    if (female) u.voice = female;
    this.synth.speak(u);
  },

  replay(text) {
    this.speak(text);
  },
};


/* ══════════════════════════════════════════════════════════════════
   6. API
   Preview  → Claude API  (requires internet)
   Production (swap this):
     POST http://localhost:11434/api/chat
     body: { model:"mistral", messages:[...], stream:false }
   ══════════════════════════════════════════════════════════════════ */
const TOKEN = document.querySelector('meta[name="rose-token"]')?.content || "";

const API = {
  async post(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Rose-Token": TOKEN },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`API ${res.status}`);
    return res.json();
  },
  async get(path) {
    const res = await fetch(path, { headers: { "X-Rose-Token": TOKEN } });
    if (!res.ok) throw new Error(`API ${res.status}`);
    return res.json();
  },
  // The Rose daemon (brain + skills + permissions) answers; the page only displays.
  async call(userText) {
    const r = await this.post("/api/chat", { text: userText });
    return { spoken: r.spoken, devices: null, _server: r };
  },
  syncDevices() {
    this.post("/api/devices", { devices: State.devices }).catch(() => {});
  },
};

/* Live sync: voice conversations + device/level changes made outside this page */
const Sync = {
  lastEvent: 0,
  lastDevices: "",
  levelNames: ["SAFE", "APPS", "CODE", "FULL"],
  async tick() {
    try {
      const s = await API.get("/api/state?since=" + this.lastEvent);
      for (const ev of s.events) {
        this.lastEvent = Math.max(this.lastEvent, ev.id);
        if (ev.source === "chat") continue;               // typed here → already displayed
        if (ev.kind === "user")        UI.addMessage("user", ev.text, ev.source === "voice");
        else if (ev.kind === "rose")   UI.addMessage("rose", ev.text, false);
        else if (ev.kind === "system") UI.addMessage("rose", "⚙ " + ev.text, false);
      }
      const sig = JSON.stringify(s.devices);
      if (sig !== this.lastDevices) {          // don't rebuild the controls (and kill a slider drag) needlessly
        this.lastDevices = sig;
        State.devices = s.devices;
        UI.renderControls();
        UI.updateDots();
      }
      State.level = s.level;
      State.serverActivity = s.activity;
      UI.refreshStatusLabel();
    } catch (e) { /* daemon restarting — try again next tick */ }
  },
  start() { this.tick(); setInterval(() => this.tick(), 1500); },
};


/* ══════════════════════════════════════════════════════════════════
   7. CONTROLS — direct device interaction (bypass AI, instant)
   Each function updates State + re-renders + updates dots
   ══════════════════════════════════════════════════════════════════ */
const Controls = {
  toggleDevice(name) {
    const d = State.devices[name];
    if (!d) return;
    if (name === "projector") {
      d.scene = d.scene !== "off" ? "off" : "ocean";
    } else if (name === "curtains") {
      d.position = d.position === "closed" ? "open" : "closed";
    } else {
      d.state = d.state === "on" ? "off" : "on";
    }
    UI.renderControls();
    UI.updateDots();
    API.syncDevices();
  },

  setLightBrightness(val) {
    State.devices.lights.brightness = parseInt(val,10);
    // Update slider fill without full re-render for smoothness
    const slider = document.querySelector(".brightness-slider");
    if (slider) {
      slider.style.setProperty("--slide-pct", val + "%");
      const lbl = document.querySelector(".brightness-val");
      if (lbl) lbl.textContent = val + "%";
    }
    API.syncDevices();
  },

  setLightColor(color) {
    State.devices.lights.color = color;
    UI.renderControls();
    API.syncDevices();
  },

  setNeonColor(color) {
    State.devices.neons.color = color;
    UI.renderControls();
    API.syncDevices();
  },

  setNeonEffect(effect) {
    State.devices.neons.effect = effect;
    UI.renderControls();
    API.syncDevices();
  },

  adjustACTemp(delta) {
    const ac = State.devices.ac;
    ac.temp = Math.min(30, Math.max(16, ac.temp + delta));
    const disp = document.querySelector(".temp-display");
    if (disp) disp.textContent = ac.temp + "°C";
    API.syncDevices();
  },

  setCurtains(position) {
    State.devices.curtains.position = position;
    UI.renderControls();
    UI.updateDots();
    API.syncDevices();
  },

  setProjectorScene(scene) {
    State.devices.projector.scene = scene;
    UI.renderControls();
    UI.updateDots();
    API.syncDevices();
  },
};


/* ══════════════════════════════════════════════════════════════════
   8. UI — all DOM updates
   ══════════════════════════════════════════════════════════════════ */
const UI = {

  /* ─── Status ────────────────────────── */
  setStatus(s) {
    State.status = s;
    const core   = $("avatarCore");
    const led    = $("statusLed");
    const label  = $("statusLabel");
    const send   = $("sendBtn");

    core.classList.remove("thinking","speaking");
    led.classList.remove("thinking");

    if (s === "thinking") {
      core.classList.add("thinking");
      led.classList.add("thinking");
      if (label) label.textContent = "PROCESSING…";
      if (send)  send.disabled = true;
    } else if (s === "speaking") {
      core.classList.add("speaking");
      if (label) label.textContent = "RESPONDING…";
      if (send)  send.disabled = false;
    } else {
      UI.refreshStatusLabel();
      if (send)  send.disabled = false;
    }
  },

  refreshStatusLabel() {
    const label = $("statusLabel");
    if (!label || State.status !== "idle") return;
    const lv = Sync.levelNames[State.level ?? 1];
    const act = State.serverActivity && State.serverActivity !== "idle" ? " · " + State.serverActivity.toUpperCase() : "";
    label.textContent = `ONLINE · ACCESS ${lv}` + act;
  },

  /* ─── Recording state ───────────────── */
  setRecordingState(active) {
    const banner = $("recordingBanner");
    const mic    = $("micBtn");
    if (banner) banner.classList.toggle("hidden", !active);
    if (mic)    mic.classList.toggle("recording", active);
  },

  /* ─── Tab switching ─────────────────── */
  switchTab(name) {
    document.querySelectorAll(".tab").forEach(t => {
      const on = t.dataset.tab === name;
      t.classList.toggle("active", on);
      t.setAttribute("aria-selected", on);
    });
    document.querySelectorAll(".tab-panel").forEach(p => {
      p.classList.toggle("hidden", p.id !== `panel-${name}`);
    });
  },

  /* ─── Header dots ───────────────────── */
  updateDots() {
    document.querySelectorAll(".hdot").forEach(dot => {
      const n = dot.dataset.device;
      if (!n) return;
      dot.classList.toggle("active", _isActive(n));
    });
  },

  /* ─── Render controls panel ─────────── */
  renderControls() {
    const c = $("controlsContainer");
    if (!c) return;
    c.innerHTML = "";

    // ── Lights card ──────────────────────
    const lights = State.devices.lights;
    const lCard  = makeCard("lights", _isActive("lights"));

    // Toggle
    lCard.head.appendChild(makeToggle("lights", lights.state === "on"));

    // Brightness slider
    const sliderSec = el("div","slider-section");
    const sliderRow = el("div","slider-row");
    const sliderLbl = el("span","slider-label"); sliderLbl.textContent = "Brightness";
    const sliderVal = el("span","brightness-val slider-value"); sliderVal.textContent = lights.brightness + "%";
    sliderRow.append(sliderLbl, sliderVal);

    const slider = document.createElement("input");
    slider.type  = "range"; slider.min = "0"; slider.max = "100";
    slider.value = lights.brightness;
    slider.className = "brightness-slider";
    slider.style.setProperty("--slide-fill","var(--clr-lights)");
    slider.style.setProperty("--slide-pct", lights.brightness + "%");
    slider.addEventListener("input", e => Controls.setLightBrightness(e.target.value));
    slider.addEventListener("change", e => {
      State.devices.lights.brightness = parseInt(e.target.value,10);
    });
    sliderSec.append(sliderRow, slider);
    lCard.body.appendChild(sliderSec);

    // Color swatches
    const swatchData = [
      { color:"warm",   hex:"#ffd166", label:"Warm"   },
      { color:"cool",   hex:"#a0d4ff", label:"Cool"   },
      { color:"pink",   hex:"#ffb3c6", label:"Pink"   },
      { color:"blue",   hex:"#7eb8f7", label:"Lavender"},
      { color:"green",  hex:"#95d5b2", label:"Green"  },
      { color:"purple", hex:"#c77dff", label:"Purple" },
    ];
    const sw = el("div","swatches");
    swatchData.forEach(s => {
      const b = document.createElement("button");
      b.className = "swatch" + (lights.color === s.color ? " selected" : "");
      b.style.background = s.hex;
      b.style.setProperty("--sw-color", s.hex);
      b.title = s.label;
      b.onclick = () => Controls.setLightColor(s.color);
      sw.appendChild(b);
    });
    lCard.body.appendChild(sw);
    c.appendChild(lCard.card);

    // ── Neons card ──────────────────────
    const neons = State.devices.neons;
    const nCard = makeCard("neons", _isActive("neons"));
    nCard.head.appendChild(makeToggle("neons", neons.state === "on"));

    const neonColors = [
      { label:"cyan",    rgb:"0,212,255",   hex:"#00d4ff" },
      { label:"blue",    rgb:"76,160,255",  hex:"#4ca0ff" },
      { label:"purple",  rgb:"199,125,255", hex:"#c77dff" },
      { label:"red",     rgb:"255,75,110",  hex:"#ff4b6e" },
      { label:"green",   rgb:"0,230,118",   hex:"#00e676" },
      { label:"pink",    rgb:"255,100,180", hex:"#ff64b4" },
      { label:"rainbow", rgb:"255,209,102", hex:"linear-gradient(135deg,#ff4b6e,#ffd166,#00e676,#00d4ff,#c77dff)" },
    ];

    const nChips = el("div","chips");
    neonColors.forEach(nc => {
      const b = document.createElement("button");
      b.className = "chip" + (neons.color === nc.label ? " selected" : "");
      b.textContent = nc.label;
      if (neons.color === nc.label) {
        b.style.setProperty("--chip-clr", nc.hex);
        b.style.setProperty("--chip-rgb", nc.rgb);
      }
      b.onclick = () => Controls.setNeonColor(nc.label);
      nChips.appendChild(b);
    });
    nCard.body.appendChild(nChips);

    // Effect chips
    const effects = ["solid","pulse","wave","breathe"];
    const eChips  = el("div","chips");
    eChips.style.marginTop = "4px";
    effects.forEach(ef => {
      const b = document.createElement("button");
      b.className = "chip" + (neons.effect === ef ? " selected" : "");
      b.textContent = ef;
      if (neons.effect === ef) {
        b.style.setProperty("--chip-clr","var(--clr-neons)");
        b.style.setProperty("--chip-rgb","199,125,255");
      }
      b.onclick = () => Controls.setNeonEffect(ef);
      eChips.appendChild(b);
    });
    nCard.body.appendChild(eChips);
    c.appendChild(nCard.card);

    // ── AC card ─────────────────────────
    const ac    = State.devices.ac;
    const acOn  = ac.state === "on";
    const aCard = makeCard("ac", acOn);
    aCard.card.style.setProperty("--card-clr","var(--clr-ac)");
    aCard.card.style.setProperty("--card-rgb","0,212,255");
    aCard.head.appendChild(makeToggle("ac", acOn));

    if (acOn) {
      const tempCtrl = el("div","temp-control");
      const btnM = document.createElement("button");
      btnM.className = "temp-btn"; btnM.textContent = "−";
      btnM.onclick = () => Controls.adjustACTemp(-1);

      const tempDisp = el("div","temp-display");
      tempDisp.textContent = ac.temp + "°C";

      const btnP = document.createElement("button");
      btnP.className = "temp-btn"; btnP.textContent = "+";
      btnP.onclick = () => Controls.adjustACTemp(1);

      tempCtrl.append(btnM, tempDisp, btnP);
      aCard.body.appendChild(tempCtrl);
    }
    c.appendChild(aCard.card);

    // ── Curtains card ───────────────────
    const curtains = State.devices.curtains;
    const crCard   = makeCard("curtains", curtains.position !== "closed");
    crCard.card.style.setProperty("--card-clr","var(--clr-curtains)");
    crCard.card.style.setProperty("--card-rgb","149,213,178");

    const cBtns = el("div","curtain-btns");
    [
      { val:"open",   icon:"🔓", label:"Open"   },
      { val:"half",   icon:"🌙", label:"Half"   },
      { val:"closed", icon:"🔒", label:"Closed" },
    ].forEach(opt => {
      const b = document.createElement("button");
      b.className = "curtain-btn" + (curtains.position === opt.val ? " selected" : "");
      b.innerHTML = `<span class="cb-icon">${opt.icon}</span>${opt.label}`;
      b.onclick = () => Controls.setCurtains(opt.val);
      cBtns.appendChild(b);
    });
    crCard.body.appendChild(cBtns);
    c.appendChild(crCard.card);

    // ── Projector card ──────────────────
    const proj    = State.devices.projector;
    const projOn  = proj.scene !== "off";
    const pCard   = makeCard("projector", projOn);
    pCard.card.style.setProperty("--card-clr","var(--clr-proj)");
    pCard.card.style.setProperty("--card-rgb","255,154,60");

    const projToggle = document.createElement("button");
    projToggle.className = "toggle-btn" + (projOn ? " on" : "");
    projToggle.textContent = projOn ? "ON" : "OFF";
    projToggle.style.setProperty("--card-clr","var(--clr-proj)");
    projToggle.style.setProperty("--card-rgb","255,154,60");
    projToggle.onclick = () => Controls.toggleDevice("projector");
    pCard.head.appendChild(projToggle);

    const scenes = ["off","ocean","galaxy","sunrise","fire","forest","party","rain"];
    const sChips = el("div","chips");
    scenes.forEach(sc => {
      const b = document.createElement("button");
      b.className = "chip" + (proj.scene === sc ? " selected" : "");
      b.textContent = sc;
      if (proj.scene === sc) {
        b.style.setProperty("--chip-clr","var(--clr-proj)");
        b.style.setProperty("--chip-rgb","255,154,60");
      }
      b.onclick = () => Controls.setProjectorScene(sc);
      sChips.appendChild(b);
    });
    pCard.body.appendChild(sChips);
    c.appendChild(pCard.card);

    // ── TV card ──────────────────────────
    const tvCard = makeCard("tv", _isActive("tv"));
    tvCard.card.style.setProperty("--card-clr","var(--clr-tv)");
    tvCard.card.style.setProperty("--card-rgb","76,201,240");
    tvCard.head.appendChild(makeToggle("tv", State.devices.tv.state === "on"));
    c.appendChild(tvCard.card);

    // Update dots
    UI.updateDots();
  },

  /* ─── Message bubbles ───────────────── */
  addMessage(role, text, isVoice) {
    const container = $("messages");
    if (!container) return;

    const row = document.createElement("div");
    row.className = `msg-row ${role}`;

    const time = new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});
    const safe = escHtml(text);

    if (isVoice && role === "user") {
      // Voice note bubble with play button + waveform + transcript
      const bars  = Array.from({length:8}, (_,i) =>
        `<div class="vn-bar" style="height:${4+Math.sin(i*0.9)*8+Math.random()*6}px"></div>`
      ).join("");

      row.innerHTML = `
        <div class="msg-bubble voice-note">
          <button class="vn-play" onclick="VoiceEngine.replay('${safe.replace(/'/g,"\\'")}')">▶</button>
          <div class="vn-bars">${bars}</div>
          <span class="vn-text">${safe}</span>
        </div>
        <div class="msg-meta">
          <span class="msg-time">${time}</span>
        </div>
      `;
    } else if (role === "rose") {
      row.innerHTML = `
        <div class="msg-bubble">${safe}</div>
        <div class="msg-meta">
          <div class="msg-avatar">🌹</div>
          <span class="msg-time">${time}</span>
        </div>
      `;
    } else {
      row.innerHTML = `
        <div class="msg-bubble">${safe}</div>
        <div class="msg-meta">
          <span class="msg-time">${time}</span>
        </div>
      `;
    }

    container.appendChild(row);
    UI.scrollChatToEnd();
  },

  /* The scrolling element is the chat PANEL (#panel-chat), not #messages. */
  scrollChatToEnd() {
    const panel = $("panel-chat");
    if (panel) setTimeout(() => { panel.scrollTop = panel.scrollHeight; }, 40);
  },

  /* ─── Typing indicator ──────────────── */
  showTyping() {
    this.removeTyping();
    const container = $("messages");
    if (!container) return;
    const row = document.createElement("div");
    row.id = "typingRow"; row.className = "typing-row";
    row.innerHTML = `
      <div class="typing-bubble">
        <div class="t-dot"></div>
        <div class="t-dot"></div>
        <div class="t-dot"></div>
      </div>
    `;
    container.appendChild(row);
    UI.scrollChatToEnd();
  },

  removeTyping() {
    const el = $("typingRow");
    if (el) el.remove();
  },
};


/* ══════════════════════════════════════════════════════════════════
   9. APP — orchestrator
   ══════════════════════════════════════════════════════════════════ */
const App = {

  async sendMessage(overrideText, isVoice) {
    const inp    = $("userInput");
    const text   = (overrideText ?? inp?.value ?? "").trim();
    if (!text || State.status === "thinking") return;
    if (inp) inp.value = "";

    UI.addMessage("user", text, isVoice === true);
    UI.showTyping();
    UI.setStatus("thinking");

    try {
      const result = await API.call(text);

      // Device changes are applied by the daemon and arrive via Sync.tick()
      Sync.tick();

      UI.removeTyping();
      UI.addMessage("rose", result.spoken || "Done.", false);
      UI.setStatus("speaking");

      // The daemon speaks through your PC speakers; the page stays silent.

      setTimeout(() => UI.setStatus("idle"), 3000);

    } catch(err) {
      console.error("[Rose] Error:", err);
      UI.removeTyping();
      UI.addMessage("rose", "I can't reach the Rose daemon. Is it running?", false);
      UI.setStatus("idle");
    }
  },

  init() {
    // Keyboard — Enter to send
    const inp = $("userInput");
    if (inp) {
      inp.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          App.sendMessage(null, false);
        }
      });
    }

    // Expose globals for HTML onclick attributes
    window.UI           = UI;
    window.App          = App;
    window.VoiceEngine  = VoiceEngine;
    window.Controls     = Controls;

    // Init voice engine
    VoiceEngine.init();

    // Initial greeting
    UI.addMessage("rose",
      "Hello. I'm Rose — your bedroom AI. I control your lights, neons, AC, curtains, projector, and TV. What can I do for you?",
      false
    );

    // Render controls
    UI.renderControls();
    UI.updateDots();
    Sync.start();
  },
};


/* ══════════════════════════════════════════════════════════════════
   10. HELPERS
   ══════════════════════════════════════════════════════════════════ */

/** getElementById shorthand */
function $(id) { return document.getElementById(id); }

/** Create element with class */
function el(tag, className) {
  const e = document.createElement(tag);
  if (className) e.className = className;
  return e;
}

/** Escape HTML */
function escHtml(str) {
  return String(str)
    .replace(/&/g,"&amp;").replace(/</g,"&lt;")
    .replace(/>/g,"&gt;").replace(/"/g,"&quot;")
    .replace(/'/g,"&#39;");
}

/** Is a device currently active? */
function _isActive(name) {
  const d = State.devices[name];
  if (!d) return false;
  if (name === "projector") return d.scene !== "off";
  if (name === "curtains")  return d.position !== "closed";
  return d.state === "on";
}

/**
 * Build a device card shell.
 * Returns { card, head, body } so callers can append content.
 */
function makeCard(name, active) {
  const meta = DEVICE_META[name];
  const card = el("div", "d-card" + (active ? " active" : ""));
  card.style.setProperty("--card-clr", meta.clr);
  card.style.setProperty("--card-rgb", meta.rgb);

  const head  = el("div","d-head");
  const title = el("div","d-title");
  const icon  = el("span","d-icon");  icon.textContent  = meta.icon;
  const lbl   = el("span","d-label"); lbl.textContent   = meta.label;
  title.append(icon, lbl);
  head.appendChild(title);

  const body = el("div","d-body");

  card.append(head, body);
  return { card, head, body };
}

/** Build a standard ON/OFF toggle button for a device */
function makeToggle(name, isOn) {
  const btn = document.createElement("button");
  const meta = DEVICE_META[name];
  btn.className   = "toggle-btn" + (isOn ? " on" : "");
  btn.textContent = isOn ? "ON" : "OFF";
  btn.style.setProperty("--card-clr", meta.clr);
  btn.style.setProperty("--card-rgb", meta.rgb);
  btn.onclick = () => Controls.toggleDevice(name);
  return btn;
}


/* ══════════════════════════════════════════════════════════════════
   11. BOOT
   ══════════════════════════════════════════════════════════════════ */
document.addEventListener("DOMContentLoaded", () => App.init());
