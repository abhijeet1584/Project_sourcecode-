"""
Pika-AI — Flask proxy server  (laptop / desktop)
Serves the voice-input web UI and relays to Groq API.

Usage:
    pip install flask requests python-dotenv
    export GROQ_API_KEY="gsk_..."
    python server/serv.py
    # then open http://localhost:5000
"""

from flask import Flask, request, jsonify, render_template_string
import requests
import os, time, datetime
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env.local"))

app = Flask(__name__)

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_URL     = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL   = "llama-3.3-70b-versatile"
MAX_TOKENS   = 60   # bumped to 60 for slightly richer answers

# In-memory state — declared properly in the FLASK ROUTES section below

# ═══════════════════════════════════════════════════════════════
#  HTML / CSS / JS  (single-file template)
# ═══════════════════════════════════════════════════════════════

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Pika-AI</title>
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap');
/* ── Reset ── */
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

:root {
  --orange:      #FF8C00;
  --orange2:     #FF6400;
  --orange-dark: #B45A00;
  --orange-glow: rgba(255,140,0,.35);
  --bg:          #0A0A0A;
  --bg2:         #111111;
  --bg3:         #1A1A1A;
  --surface:     #1E1E1E;
  --border:      #2A2A2A;
  --text:        #F0F0F0;
  --text2:       #A0A0A0;
  --text3:       #606060;
  --green:       #3DFF8F;
  --red:         #FF4444;
  --radius:      12px;
}

body {
  font-family: 'Inter', sans-serif;
  background: var(--bg);
  color: var(--text);
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

/* ── Top nav ── */
nav {
  display: flex; align-items: center; gap: 12px;
  padding: 14px 24px;
  background: var(--bg2);
  border-bottom: 1px solid var(--border);
  position: sticky; top: 0; z-index: 100;
}
.nav-logo {
  font-size: 1.4rem; font-weight: 700; letter-spacing: .04em;
  color: var(--orange);
}
.nav-logo span { color: var(--text2); font-weight: 400; font-size: 1rem; margin-left: 6px; }
.nav-badge {
  margin-left: auto;
  display: flex; align-items: center; gap: 8px;
}
.badge {
  padding: 3px 10px; border-radius: 20px;
  font-size: .7rem; font-weight: 600; letter-spacing: .06em; text-transform: uppercase;
  background: var(--bg3); border: 1px solid var(--border);
  color: var(--text2);
}
.badge.online { border-color: var(--green); color: var(--green); }
#pico-dot {
  width: 8px; height: 8px; border-radius: 50%;
  background: var(--text3); transition: background .4s;
}
#pico-dot.online { background: var(--green); box-shadow: 0 0 6px var(--green); }

/* ── Layout ── */
main {
  flex: 1;
  display: grid;
  grid-template-columns: 1fr 340px;
  gap: 0;
  max-width: 1200px;
  margin: 0 auto;
  width: 100%;
  padding: 24px 24px;
  gap: 24px;
}

/* ── Cards ── */
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
}
.card-header {
  padding: 14px 18px;
  border-bottom: 1px solid var(--border);
  display: flex; align-items: center; gap: 8px;
  font-weight: 600; font-size: .85rem; letter-spacing: .05em; text-transform: uppercase;
  color: var(--text2);
}
.card-header .dot {
  width: 8px; height: 8px; border-radius: 50%; background: var(--orange);
}

/* ── Response panel ── */
.response-panel { display: flex; flex-direction: column; }
.response-area {
  flex: 1; padding: 24px;
  min-height: 220px;
  display: flex; flex-direction: column; justify-content: center;
}
#response-text {
  font-family: 'JetBrains Mono', monospace;
  font-size: 1.25rem;
  line-height: 1.65;
  color: var(--text);
  word-break: break-word;
  white-space: pre-wrap;
}
#response-text.placeholder { color: var(--text3); font-size: 1rem; font-style: italic; }

.response-meta {
  padding: 10px 24px;
  border-top: 1px solid var(--border);
  font-size: .72rem; color: var(--text3);
  display: flex; gap: 16px;
}
.response-meta span { display: flex; align-items: center; gap: 4px; }

/* ── Mic button ── */
.mic-section {
  padding: 20px 24px;
  border-top: 1px solid var(--border);
  display: flex; flex-direction: column; align-items: center; gap: 14px;
}
#mic-btn {
  width: 80px; height: 80px; border-radius: 50%;
  background: linear-gradient(135deg, var(--orange2), var(--orange));
  border: 3px solid var(--orange);
  cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  transition: all .2s;
  box-shadow: 0 4px 20px var(--orange-glow);
  font-size: 1.8rem;
  color: black;
}
#mic-btn:hover { transform: scale(1.08); box-shadow: 0 6px 28px var(--orange-glow); }
#mic-btn.listening {
  animation: pulse 1.2s ease-in-out infinite;
  background: linear-gradient(135deg, var(--red), #FF6464);
  border-color: var(--red);
  box-shadow: 0 4px 24px rgba(255,68,68,.5);
}
@keyframes pulse {
  0%,100% { transform: scale(1);    box-shadow: 0 4px 24px rgba(255,68,68,.4); }
  50%      { transform: scale(1.12); box-shadow: 0 8px 36px rgba(255,68,68,.7); }
}

#mic-label {
  font-size: .8rem; color: var(--text2); letter-spacing: .04em;
  text-align: center;
}

/* ── Text input ── */
.text-input-row {
  padding: 0 24px 20px;
  display: flex; gap: 8px;
}
#text-input {
  flex: 1; padding: 10px 14px;
  background: var(--bg3); border: 1px solid var(--border); border-radius: 8px;
  color: var(--text); font-size: .9rem; font-family: inherit;
  outline: none; transition: border-color .2s;
}
#text-input:focus { border-color: var(--orange); }
#send-btn {
  padding: 10px 18px; border-radius: 8px;
  background: var(--orange); border: none; cursor: pointer;
  font-weight: 600; color: black; font-size: .9rem;
  transition: background .2s;
}
#send-btn:hover { background: var(--orange2); }

/* ── Side panel ── */
.side-col { display: flex; flex-direction: column; gap: 20px; }

/* ── History ── */
.history-list {
  padding: 8px 0;
  max-height: 340px;
  overflow-y: auto;
}
.history-list::-webkit-scrollbar { width: 4px; }
.history-list::-webkit-scrollbar-thumb { background: var(--border); border-radius: 2px; }

.history-item {
  padding: 10px 18px;
  border-bottom: 1px solid var(--border);
  cursor: pointer;
  transition: background .15s;
}
.history-item:hover { background: var(--bg3); }
.history-item .q {
  font-size: .8rem; color: var(--text2); margin-bottom: 3px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.history-item .a {
  font-size: .75rem; color: var(--text3);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.history-item .ts {
  font-size: .65rem; color: var(--orange); margin-top: 3px;
}
.empty-history {
  padding: 24px 18px; text-align: center;
  color: var(--text3); font-size: .8rem;
}

/* ── Status card ── */
.status-grid {
  padding: 16px 18px;
  display: grid; grid-template-columns: 1fr 1fr; gap: 12px;
}
.stat-item { display: flex; flex-direction: column; gap: 3px; }
.stat-label { font-size: .65rem; text-transform: uppercase; letter-spacing: .06em; color: var(--text3); }
.stat-value { font-size: .9rem; font-weight: 600; font-family: 'JetBrains Mono', monospace; color: var(--text); }
.stat-value.orange { color: var(--orange); }

/* ── LED toggles ── */
.led-grid {
  padding: 16px 18px;
  display: flex; flex-direction: column; gap: 10px;
}
.led-row {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 14px;
  background: var(--bg3); border-radius: 8px;
  border: 1px solid var(--border);
  transition: border-color .2s;
}
.led-row.on { border-color: var(--orange); }
.led-info { display: flex; align-items: center; gap: 10px; }
.led-dot {
  width: 16px; height: 16px; border-radius: 50%;
  background: var(--text3); border: 2px solid var(--border);
  transition: background .25s, box-shadow .25s;
  flex-shrink: 0;
}
.led-dot.on-red   { background: #E03232; box-shadow: 0 0 8px #E0323288; border-color: #E03232; }
.led-dot.on-green { background: #32C864; box-shadow: 0 0 8px #32C86488; border-color: #32C864; }
.led-dot.on-blue  { background: #3C8CFF; box-shadow: 0 0 8px #3C8CFF88; border-color: #3C8CFF; }
.led-label { font-size: .85rem; font-weight: 600; }
.led-sublabel { font-size: .7rem; color: var(--text3); }
.toggle-btn {
  position: relative; width: 46px; height: 26px;
  background: var(--border); border-radius: 13px;
  border: none; cursor: pointer;
  transition: background .25s;
}
.toggle-btn.on { background: var(--orange); }
.toggle-btn::after {
  content: ''; position: absolute;
  width: 20px; height: 20px; border-radius: 50%;
  background: white; top: 3px; left: 3px;
  transition: left .2s;
}
.toggle-btn.on::after { left: 23px; }
.led-voice-hint {
  padding: 10px 18px 14px;
  font-size: .72rem; color: var(--text3); line-height: 1.6;
}
.led-voice-hint code {
  background: var(--bg3); border-radius: 4px;
  padding: 1px 5px; color: var(--orange); font-family: 'JetBrains Mono', monospace;
}
#toast {
  position: fixed; bottom: 24px; right: 24px;
  background: var(--surface); border: 1px solid var(--orange);
  border-radius: 8px; padding: 10px 18px;
  font-size: .82rem; color: var(--text);
  opacity: 0; transform: translateY(12px);
  transition: all .3s; pointer-events: none; z-index: 999;
}
#toast.show { opacity: 1; transform: none; }

/* ── Waveform canvas ── */
#waveform {
  width: 100%; height: 36px;
  display: none;
}
#waveform.active { display: block; }

/* ── Footer ── */
footer {
  text-align: center; padding: 14px;
  font-size: .72rem; color: var(--text3);
  border-top: 1px solid var(--border);
}

/* ── Responsive ── */
@media(max-width:760px){
  main { grid-template-columns: 1fr; }
  .side-col { display: none; }
}
</style>
</head>
<body>

<nav>
  <div class="nav-logo">PIKA&#8209;AI <span>v2.0</span></div>
  <div class="nav-badge">
    <div id="pico-dot"></div>
    <span class="badge" id="pico-badge">Pico Offline</span>
    <span class="badge online">Groq LLaMA 3.3</span>
  </div>
</nav>

<main>
  <!-- ── Left: response + controls ── -->
  <div style="display:flex;flex-direction:column;gap:20px">

    <div class="card response-panel">
      <div class="card-header"><div class="dot"></div>AI Response</div>
      <div class="response-area">
        <div id="response-text" class="placeholder">Ask me anything — tap the mic or type below.</div>
      </div>
      <canvas id="waveform"></canvas>
      <div class="response-meta">
        <span id="meta-time">—</span>
        <span id="meta-tokens">—</span>
        <span id="meta-model">llama-3.3-70b</span>
      </div>
      <div class="mic-section">
        <button id="mic-btn" title="Hold to speak">🎙</button>
        <div id="mic-label">Tap to speak</div>
      </div>
      <div class="text-input-row">
        <input id="text-input" type="text" placeholder="Or type your question here…" />
        <button id="send-btn">Send</button>
      </div>
    </div>

  </div>

  <!-- ── Right: sidebar ── -->
  <div class="side-col">

    <div class="card">
      <div class="card-header"><div class="dot"></div>System Status</div>
      <div class="status-grid">
        <div class="stat-item">
          <div class="stat-label">Server</div>
          <div class="stat-value orange">Online</div>
        </div>
        <div class="stat-item">
          <div class="stat-label">Pico Status</div>
          <div class="stat-value" id="stat-pico">Unknown</div>
        </div>
        <div class="stat-item">
          <div class="stat-label">Requests</div>
          <div class="stat-value" id="stat-reqs">0</div>
        </div>
        <div class="stat-item">
          <div class="stat-label">Latency</div>
          <div class="stat-value" id="stat-lat">—</div>
        </div>
        <div class="stat-item">
          <div class="stat-label">Model</div>
          <div class="stat-value" style="font-size:.72rem;color:var(--text2)">LLaMA 3.3 70B</div>
        </div>
        <div class="stat-item">
          <div class="stat-label">Transport</div>
          <div class="stat-value" style="font-size:.72rem;color:var(--text2)">Groq API</div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><div class="dot"></div>LED Control</div>
      <div class="led-grid">

        <div class="led-row" id="row-led1">
          <div class="led-info">
            <div class="led-dot" id="dot-led1"></div>
            <div>
              <div class="led-label">Red LED</div>
              <div class="led-sublabel">GP2 · pin 4</div>
            </div>
          </div>
          <button class="toggle-btn" id="toggle-led1" onclick="toggleLed('led1')"></button>
        </div>

        <div class="led-row" id="row-led2">
          <div class="led-info">
            <div class="led-dot" id="dot-led2"></div>
            <div>
              <div class="led-label">Green LED</div>
              <div class="led-sublabel">GP3 · pin 5</div>
            </div>
          </div>
          <button class="toggle-btn" id="toggle-led2" onclick="toggleLed('led2')"></button>
        </div>

        <div class="led-row" id="row-led3">
          <div class="led-info">
            <div class="led-dot" id="dot-led3"></div>
            <div>
              <div class="led-label">Blue LED</div>
              <div class="led-sublabel">GP4 · pin 6</div>
            </div>
          </div>
          <button class="toggle-btn" id="toggle-led3" onclick="toggleLed('led3')"></button>
        </div>

      </div>
      <div class="led-voice-hint">
        Try saying: <code>turn on red</code> · <code>turn off all</code> · <code>toggle blue</code>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><div class="dot"></div>History</div>
      <div class="history-list" id="history-list">
        <div class="empty-history">No conversations yet.</div>
      </div>
    </div>

  </div>
</main>

<div id="toast"></div>

<footer>Pika-AI &mdash; Raspberry Pi Pico 2W &times; Groq &times; LLaMA 3.3 70B &mdash; open your browser mic permission for voice input</footer>

<script>
// ── LED colours for the dot indicator ───────────────────────────────────
const LED_ON_CLASS  = { led1: 'on-red',   led2: 'on-green',  led3: 'on-blue'  };
let currentLedState = { led1: false, led2: false, led3: false };

function applyLedUI(newState) {
  for (const key of ['led1', 'led2', 'led3']) {
    const on      = !!newState[key];
    const dot     = document.getElementById('dot-' + key);
    const btn     = document.getElementById('toggle-' + key);
    const row     = document.getElementById('row-' + key);
    const onClass = LED_ON_CLASS[key];

    if (on) {
      dot.className = 'led-dot ' + onClass;
      btn.classList.add('on');
      row.classList.add('on');
    } else {
      dot.className = 'led-dot';
      btn.classList.remove('on');
      row.classList.remove('on');
    }
  }
  currentLedState = {...newState};
}

async function toggleLed(key) {
  const newVal  = !currentLedState[key];
  const payload = { ...currentLedState, [key]: newVal };
  // Optimistic UI update
  applyLedUI(payload);
  try {
    const res  = await fetch('/led_state', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    applyLedUI(data);   // apply server-confirmed state
  } catch(e) {
    toast('LED update failed', true);
    applyLedUI(currentLedState);  // revert on error
  }
}

// ── State ────────────────────────────────────────────────────────────────
let recognition  = null;
let listening    = false;
let requestCount = 0;
let lastState    = "";   // tracks last known server state to avoid redundant UI updates

// ── Speech recognition setup ─────────────────────────────────────────────
const micBtn   = document.getElementById('mic-btn');
const micLabel = document.getElementById('mic-label');

if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  recognition = new SR();
  recognition.continuous     = false;
  recognition.interimResults = true;
  recognition.lang           = 'en-US';

  recognition.onresult = e => {
    let interim = '', final = '';
    for (let r of e.results) {
      if (r.isFinal) final += r[0].transcript;
      else           interim += r[0].transcript;
    }
    if (interim) showResponse('Hearing: ' + interim + '…', true);
    if (final)   sendText(final.trim());
  };

  recognition.onend  = () => stopListening();
  recognition.onerror = err => { stopListening(); toast('Mic error: ' + err.error, true); };
} else {
  micBtn.title = 'Voice input not supported in this browser';
}

micBtn.addEventListener('click', () => {
  if (!recognition) { toast('Voice input not supported', true); return; }
  if (listening) stopListening();
  else           startListening();
});

function startListening() {
  listening = true;
  micBtn.classList.add('listening');
  micBtn.textContent  = '⏹';
  micLabel.textContent = 'Listening… tap to stop';
  recognition.start();
}

function stopListening() {
  listening = false;
  micBtn.classList.remove('listening');
  micBtn.textContent  = '🎙';
  micLabel.textContent = 'Tap to speak';
  try { recognition.stop(); } catch(e) {}
}

// ── Text input ───────────────────────────────────────────────────────────
document.getElementById('send-btn').addEventListener('click', () => {
  const v = document.getElementById('text-input').value.trim();
  if (v) { sendText(v); document.getElementById('text-input').value = ''; }
});
document.getElementById('text-input').addEventListener('keydown', e => {
  if (e.key === 'Enter') document.getElementById('send-btn').click();
});

// ── Send question to /ask ────────────────────────────────────────────────
async function sendText(text) {
  if (!text) return;
  stopListening();
  showResponse('Thinking…', true);
  requestCount++;
  document.getElementById('stat-reqs').textContent = requestCount;
  const t0 = Date.now();
  try {
    const res  = await fetch('/ask', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text})
    });
    const data = await res.json();
    if (data.error) {
      showResponse('Error: ' + data.error, false);
      toast('API error', true);
    } else {
      showResponse(data.reply, false);
      document.getElementById('meta-time').textContent   = new Date().toLocaleTimeString();
      document.getElementById('meta-tokens').textContent = '~' + data.reply.split(' ').length + ' words';
      document.getElementById('stat-lat').textContent    = (Date.now() - t0) + ' ms';
      // Sync LED state immediately if voice command changed it
      if (data.led_state) applyLedUI(data.led_state);
    }
  } catch(err) {
    showResponse('Connection error — is the server running?', false);
    toast('Network error', true);
  }
}

// ── UI helpers ───────────────────────────────────────────────────────────
function showResponse(text, muted) {
  const el = document.getElementById('response-text');
  el.classList.remove('placeholder');
  el.textContent  = text;
  el.style.color  = muted ? 'var(--text3)' : '';
}

function escHtml(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

let toastTimer;
function toast(msg, isError) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.borderColor = isError ? 'var(--red)' : 'var(--orange)';
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 3000);
}

// ── Poll /status — drives both Pico badge and auto-mic trigger ───────────
async function pollStatus() {
  try {
    const res  = await fetch('/status');
    const data = await res.json();

    // Pico online badge
    const dot   = document.getElementById('pico-dot');
    const badge = document.getElementById('pico-badge');
    const stat  = document.getElementById('stat-pico');
    if (data.pico_online) {
      dot.classList.add('online');
      badge.textContent = 'Pico Online';
      stat.textContent  = 'Online';
      stat.style.color  = 'var(--green)';
    } else {
      dot.classList.remove('online');
      badge.textContent = 'Pico Offline';
      stat.textContent  = 'Offline';
      stat.style.color  = 'var(--text3)';
    }

    // React to state changes from the Pico button
    if (data.state !== lastState) {
      lastState = data.state;

      if (data.state === 'listening') {
        // Pico button was pressed — auto-start mic
        showResponse('Pico is listening — speak now!', true);
        if (recognition && !listening) startListening();

      } else if (data.state === 'idle') {
        // Pico cleared the screen
        stopListening();
        showResponse('Ready — press the Pico button or type below.', true);

      }
      // Any other value is a reply string — don't overwrite the displayed reply
    }

    // Sync LED state from server (catches voice-command changes)
    if (data.led_state) {
      const s = data.led_state;
      const changed = ['led1','led2','led3'].some(k => s[k] !== currentLedState[k]);
      if (changed) applyLedUI(s);
    }

    // Sync history sidebar from server
    if (data.history && data.history.length) {
      renderHistory(data.history);
    }

  } catch(e) {}
}

function renderHistory(items) {
  const list = document.getElementById('history-list');
  if (!items || !items.length) {
    list.innerHTML = '<div class="empty-history">No conversations yet.</div>';
    return;
  }
  list.innerHTML = items.map((item, i) => `
    <div class="history-item" onclick="this.querySelector('.a').style.display=this.querySelector('.a').style.display==='none'?'block':'none'">
      <div class="q">Q: ${escHtml(item.q)}</div>
      <div class="a">A: ${escHtml(item.reply)}</div>
      <div class="ts">${item.ts}</div>
    </div>`).join('');
}

setInterval(pollStatus, 2000);
pollStatus();
</script>
</body>
</html>
"""

# ═══════════════════════════════════════════════════════════════
#  FLASK ROUTES
# ═══════════════════════════════════════════════════════════════

state        = "idle"
last_pico_ts = 0.0
history      = []
led_state    = {"led1": False, "led2": False, "led3": False}

LED_KEYWORDS = {
    # Maps spoken colour/number words → led key
    "red":   "led1", "one":   "led1", "1": "led1", "first":  "led1",
    "green": "led2", "two":   "led2", "2": "led2", "second": "led2",
    "blue":  "led3", "three": "led3", "3": "led3", "third":  "led3",
}

def parse_led_command(text):
    """
    Parse a voice/text command and return updated led_state dict, or None
    if the text is not an LED command.

    Understood patterns:
      turn on/off red/green/blue
      turn on/off all / all lights / all leds / everything
      toggle red/green/blue
    """
    t = text.lower()

    # Detect intent
    is_on     = any(w in t for w in ("turn on", "switch on", "enable", "activate", "on"))
    is_off    = any(w in t for w in ("turn off", "switch off", "disable", "deactivate", "off"))
    is_toggle = "toggle" in t
    is_all    = any(w in t for w in ("all", "everything", "every light", "all lights", "all leds"))

    if not (is_on or is_off or is_toggle):
        return None   # not an LED command

    new = dict(led_state)   # copy current state

    if is_all:
        val = True if is_on else (False if is_off else None)
        for k in new:
            new[k] = (not new[k]) if val is None else val
        return new

    # Find which LED(s) are mentioned
    matched = False
    for word, key in LED_KEYWORDS.items():
        if word in t:
            matched = True
            if is_toggle:
                new[key] = not new[key]
            else:
                new[key] = is_on
    return new if matched else None


def call_groq(text):
    """Call Groq API and return reply string, or raise on error."""
    r = requests.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
        json={
            "model": GROQ_MODEL,
            "max_tokens": MAX_TOKENS,
            "messages": [
                {"role": "system", "content": (
                    "You are Pika-AI, a concise IoT assistant on a small LCD screen. "
                    "The user has three LEDs: Red (LED 1), Green (LED 2), Blue (LED 3). "
                    "When asked to control LEDs, confirm the action in under 10 words. "
                    "For all other questions keep answers under 40 words. Be clear and direct."
                )},
                {"role": "user", "content": text},
            ],
        },
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


# ── Routes ────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/ask", methods=["POST"])
def ask():
    global state, led_state
    if not GROQ_API_KEY:
        return jsonify({"error": "GROQ_API_KEY not set"}), 500
    text = (request.json or {}).get("text", "").strip()
    if not text:
        return jsonify({"error": "empty text"}), 400

    # Check if this is an LED command first (fast path — no Groq needed to toggle)
    new_leds = parse_led_command(text)
    if new_leds:
        led_state = new_leds
        # Still call Groq for a friendly confirmation reply
    try:
        reply = call_groq(text)
    except Exception as e:
        return jsonify({"error": str(e)}), 502

    state = reply
    history.insert(0, {"q": text, "reply": reply, "ts": datetime.datetime.now().strftime("%H:%M:%S")})
    if len(history) > 20:
        history.pop()
    return jsonify({"reply": reply, "led_state": led_state})


@app.route("/led_state", methods=["GET", "POST"])
def led_state_route():
    """GET → current LED state.  POST {led1,led2,led3} → update and return new state."""
    global led_state
    if request.method == "POST":
        data = request.json or {}
        for k in ("led1", "led2", "led3"):
            if k in data:
                led_state[k] = bool(data[k])
    return jsonify(led_state)


@app.route("/listening", methods=["POST"])
def pico_listening():
    global state
    state = "listening"
    return jsonify({"ok": True})


@app.route("/cleared", methods=["POST"])
def pico_cleared():
    global state
    state = "idle"
    return jsonify({"ok": True})


@app.route("/latest", methods=["GET"])
def latest():
    global last_pico_ts
    last_pico_ts = time.time()
    return jsonify({"reply": state})


@app.route("/status", methods=["GET"])
def status():
    return jsonify({
        "state":       state,
        "pico_online": (time.time() - last_pico_ts) < 10,
        "history":     history,
        "led_state":   led_state,
    })


# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print("  Pika-AI server  :5000")
    print("  GROQ_API_KEY:", "SET ✓" if GROQ_API_KEY else "NOT SET ✗")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    app.run(host="0.0.0.0", port=5000, debug=False)

