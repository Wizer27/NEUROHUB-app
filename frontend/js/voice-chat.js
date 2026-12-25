import { api } from "./api.js";
import { h, icon, toast, errorText } from "./dom.js";
import { lang } from "./i18n.js";
import { bufferToWav, cleanTranscript } from "./voice-input.js";
import { createOrb } from "./voice-orb.js";

// Voice chat: a sphere you talk to. A pause ends your turn, the words are recognized and go to the chat
// as a normal message, and the answer is spoken sentence by sentence while it is still being written.
// Talking over the answer (or tapping the sphere) interrupts it.

// Mirrors VOICE_CHAT_VOICES and VOICE_CHAT_PLANS in backend/api/config.py.
const VOICES = [
  { id: "aoede", name: "Aoede", note: "Light and friendly" },
  { id: "charon", name: "Charon", note: "Calm and deep" },
  { id: "kore", name: "Kore", note: "Confident and clear", plus: true },
  { id: "puck", name: "Puck", note: "Playful and lively", plus: true },
  { id: "eve", name: "Eve", note: "Bright and energetic", plus: true },
  { id: "ara", name: "Ara", note: "Warm and soft", plus: true },
  { id: "rex", name: "Rex", note: "Firm and businesslike", plus: true },
  { id: "leo", name: "Leo", note: "Strong and solid", plus: true },
];
const VOICE_PLANS = ["Plus", "Premium", "Max", "Elite"];
const VOICE_KEY = "veora_chat_voice";

const PAUSE = 1.1;             // seconds of silence that end the user's turn
const MIN_SPEECH = 0.25;       // shorter sounds are clicks and coughs
const MAX_SPEECH = 60;
const PRE_ROLL = 0.8;          // kept from before the speech was noticed, so the first word isn't cut
const IDLE_SECONDS = 180;      // nobody talks for this long: the microphone goes off
const SPEAK_CHARS = 280;       // text per audio request (the backend takes up to 600)
// What Whisper "hears" in noise and silence.
const PHANTOMS = /^[\s.…!]*(продолжение следует|субтитры .*|редактор субтитров.*|спасибо за просмотр|thanks? (you )?for watching|you)?[\s.…!]*$/i;

const STATUS = {
  connecting: "Connecting…", listening: "Listening", hearing: "Listening", thinking: "Thinking",
  speaking: "Tap or start talking to interrupt", muted: "Microphone is off", failed: "",
};

let active = null;

/**
 * ask(text, onDelta) -> Promise: sends the text to the open chat and streams the answer.
 * getProfile(): for the plan; onUpgrade(): opens the plans.
 */
export async function openVoiceChat({ ask, getProfile, onUpgrade }) {
  if (active) return;
  if (!navigator.mediaDevices?.getUserMedia || typeof AudioWorkletNode === "undefined") {
    toast("Voice input isn't supported in this browser.");
    return;
  }

  const hasPlus = () => VOICE_PLANS.some((p) => getProfile()?.[p]);
  const savedVoice = () => {
    let id = null;
    try { id = localStorage.getItem(VOICE_KEY); } catch { /* private mode */ }
    const found = VOICES.find((v) => v.id === id);
    return found && (!found.plus || hasPlus()) ? found : VOICES[0];
  };

  let voice = savedVoice();
  let state = "connecting";
  let muted = false;
  let closed = false;
  let turn = 0;               // grows with every turn and interruption: older answers fall silent
  let stream = null;
  let wakeLock = null;
  let playing = null;         // the audio source being heard now
  const previousFocus = document.activeElement;

  // Created right in the tap: phones only allow sound that starts from one.
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const output = ctx.createAnalyser();
  output.fftSize = 512;
  output.connect(ctx.destination);
  const outputData = new Uint8Array(output.fftSize);

  // ---------- view ----------
  let micLevel = 0;
  const orb = createOrb({
    getLevel() {
      if (!playing) return state === "hearing" || state === "listening" ? micLevel : 0;
      output.getByteTimeDomainData(outputData);
      let sum = 0;
      for (const v of outputData) sum += ((v - 128) / 128) ** 2;
      return Math.sqrt(sum / outputData.length) * 4;
    },
    getMode: () => (state === "muted" || state === "failed" ? "off" : state === "connecting" ? "thinking" : state),
  });
  const orbBtn = h("button", { class: "vc-orb", type: "button", "aria-label": "Interrupt or send now", onclick: tapOrb }, orb.el);
  const status = h("p", { class: "vc-status", role: "status" });
  const caption = h("p", { class: "vc-caption" });
  const plansBtn = h("button", { class: "btn primary", type: "button", hidden: true, onclick: () => onUpgrade() }, "See plans");
  const voiceName = h("span", { class: "vc-voice-name" }, voice.name);
  const voiceBtn = h("button", { class: "vc-voice-btn", type: "button", "aria-label": "Choose a voice", title: "Choose a voice", "aria-expanded": "false", onclick: () => toggleVoices() },
    voiceName, icon("chevronDown"));
  const micBtn = h("button", { class: "vc-round", type: "button", onclick: () => setMuted(!muted) }, icon("mic"));
  const closeBtn = h("button", { class: "vc-round vc-end", type: "button", "aria-label": "End the conversation", title: "End the conversation", onclick: close }, icon("close"));
  const voiceList = h("div", { class: "vc-voices", hidden: true });
  const root = h("div", { class: "voice-chat", role: "dialog", "aria-modal": "true", "aria-label": "Voice chat", tabindex: "-1" },
    h("div", { class: "vc-stage" }, orbBtn, status, caption, plansBtn),
    voiceList,
    h("div", { class: "vc-controls" }, micBtn, voiceBtn, closeBtn));

  function setState(next, message = "") {
    state = next;
    root.dataset.state = next;
    status.textContent = message || STATUS[next];
    if (next !== "failed") plansBtn.hidden = true;
  }
  function drawMic() {
    micBtn.classList.toggle("off", muted);
    const label = muted ? "Turn the microphone on" : "Turn the microphone off";
    micBtn.setAttribute("aria-label", label);
    micBtn.title = label;
    micBtn.setAttribute("aria-pressed", String(muted));
  }

  // ---------- microphone ----------
  let before = [];            // the last moments of sound (PRE_ROLL)
  let speech = null;          // { chunks, total, talk, silence } while the user talks
  let onset = 0;
  let floor = 0.004;          // loudness of the room
  let echo = 0.02;            // loudness of our own voice coming back through the microphone
  let quiet = 0;              // seconds since anyone said anything
  let recent = [];

  function forget() {
    before = [];
    speech = null;
    onset = 0;
    recent = [];
  }

  function hear(chunk) {
    if (closed) return;
    if (!root.isConnected) { close(); return; }   // signed out or the page was redrawn
    const seconds = chunk.length / ctx.sampleRate;
    let sum = 0;
    for (const v of chunk) sum += v * v;
    const rms = Math.sqrt(sum / chunk.length);
    micLevel = Math.min(1, Math.max(0, rms - floor) * 9);
    if (muted || !voiceList.hidden || !["listening", "hearing", "speaking"].includes(state)) { forget(); return; }

    const interrupting = state === "speaking";
    let threshold;
    if (interrupting) {
      echo += (rms - echo) * 0.02;
      threshold = Math.max(0.04, echo * 3);
    } else {
      if (!speech) floor += (rms - floor) * (rms < floor ? 0.2 : 0.01);
      threshold = Math.max(0.01, floor * 3);
      quiet += seconds;
      if (quiet > IDLE_SECONDS && !speech) { setMuted(true); return; }
    }

    if (!speech) {
      before.push(chunk);
      if (before.length * seconds > PRE_ROLL) before.shift();
      onset = rms > threshold ? onset + seconds : Math.max(0, onset - seconds);
      if (onset < (interrupting ? 0.36 : 0.12)) return;
      if (interrupting) silence();
      speech = { chunks: before, total: 0, talk: onset, silence: 0 };
      before = [];
      onset = 0;
      recent = [];
      quiet = 0;
      setState("hearing");
      return;
    }

    speech.chunks.push(chunk);
    speech.total += seconds;
    // A steady hum that started later looks like endless speech: people pause for breath, a fan doesn't.
    recent.push(rms);
    if (recent.length * seconds > 3) {
      recent.shift();
      const lowest = Math.min(...recent);
      if (lowest > threshold * 0.6) floor = lowest;
    }
    if (rms > threshold * 0.6) { speech.talk += seconds; speech.silence = 0; } else speech.silence += seconds;
    if (speech.silence >= PAUSE || speech.total >= MAX_SPEECH) finishSpeech();
  }

  function finishSpeech() {
    const said = speech;
    forget();
    if (!said || said.talk < MIN_SPEECH) { listen(); return; }
    answer(said.chunks);
  }

  function listen() {
    forget();
    quiet = 0;
    setState(muted ? "muted" : "listening");
  }

  function setMuted(value) {
    muted = value;
    stream?.getAudioTracks().forEach((t) => { t.enabled = !muted; });
    drawMic();
    if (["listening", "hearing", "muted", "failed"].includes(state)) listen();
  }

  // ---------- one turn ----------
  async function answer(chunks) {
    const run = ++turn;
    const current = () => run === turn && !closed;
    setState("thinking");
    try {
      const length = chunks.reduce((n, c) => n + c.length, 0);
      const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
      let offset = 0;
      for (const c of chunks) { buffer.copyToChannel(c, 0, offset); offset += c.length; }
      const wav = await bufferToWav(buffer);
      const heard = await api.voiceToText(new File([wav], "speech.wav", { type: "audio/wav" }));
      if (!current()) return;
      const text = cleanTranscript(heard?.result);
      if (PHANTOMS.test(text)) { listen(); return; }
      caption.textContent = text;

      const speaker = createSpeaker(current);
      const written = ask(text, (piece) => speaker.feed(piece)).then(() => speaker.end());
      // Whichever fails first ends the turn: the answer itself or its voice.
      await Promise.all([written, speaker.finished]);
      if (current()) listen();
    } catch (e) {
      if (current()) fail(e);
    }
  }

  // Cuts the growing answer into sentences, fetches their audio two at a time and plays them in order.
  function createSpeaker(current) {
    let text = "";
    let first = true;
    let ended = false;
    const loading = [];
    let queue = Promise.resolve();
    let settle;
    const finished = new Promise((resolve, reject) => { settle = { resolve, reject }; });

    function say(part) {
      if (!/[\p{L}\p{N}]/u.test(part) || !current()) return;
      const spokenBy = voice.id;
      const previous = loading[loading.length - 2];
      const audio = (async () => {
        await previous?.catch(() => {});
        if (!current()) return null;
        const blob = await api.speak(part, spokenBy);
        return ctx.decodeAudioData(await blob.arrayBuffer());
      })();
      audio.catch(() => {});   // handled below, in order
      loading.push(audio);
      queue = queue.then(async () => {
        const sound = await audio;
        if (!sound || !current()) return;
        if (state !== "speaking") { forget(); echo = 0.02; setState("speaking"); }
        caption.textContent = part;
        await play(sound);
      });
      queue.catch(settle.reject);
    }

    function cut() {
      for (;;) {
        // The first sentence goes out at once, so the answer starts quickly; later ones are grouped.
        const from = first ? 12 : 90;
        let end = -1;
        for (const m of text.matchAll(/[.!?…]+["»”)]*(?=\s)|\n+/g)) {
          const at = m.index + m[0].length;
          if (at > SPEAK_CHARS) break;
          if (at >= from) { end = at; if (first) break; }
        }
        if (end < 0 && text.length > SPEAK_CHARS) {
          const space = Math.max(text.lastIndexOf(", ", SPEAK_CHARS), text.lastIndexOf(" ", SPEAK_CHARS));
          end = space > 0 ? space + 1 : SPEAK_CHARS;
        }
        if (end < 0) return;
        say(text.slice(0, end).trim());
        text = text.slice(end);
        first = false;
      }
    }

    return {
      finished,
      feed(piece) { if (!ended) { text += piece; cut(); } },
      end() {
        ended = true;
        cut();
        if (text.trim()) say(text.trim());
        queue.then(settle.resolve, settle.reject);
      },
    };
  }

  function play(buffer) {
    return new Promise((resolve) => {
      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.connect(output);
      source.onended = () => { if (playing === source) playing = null; resolve(); };
      playing = source;
      source.start();
    });
  }

  function silence() {
    turn++;
    const source = playing;
    playing = null;
    try { source?.stop(); } catch { /* already over */ }
  }

  function fail(e) {
    silence();
    // Out of credits, or a Plus voice after the plan ended.
    const message = e?.message || "";
    const broke = /Not enough credits|Doesnt have requests/.test(message);
    setState("failed", broke ? "You're out of credits for today. They refill tomorrow." : errorText(e));
    if (/Upgrade required/.test(message)) { voice = VOICES[0]; voiceName.textContent = voice.name; }
    plansBtn.hidden = !broke && !/Upgrade required/.test(message);
  }

  function tapOrb() {
    ctx.resume().catch(() => {});
    if (!voiceList.hidden) { toggleVoices(false); return; }
    if (state === "speaking") { silence(); listen(); }
    else if (state === "hearing") finishSpeech();
    else if (state === "muted") setMuted(false);
    else if (state === "failed") { caption.textContent = ""; listen(); }
  }

  // ---------- voices ----------
  const samples = new Map();
  let sampleRun = 0;
  let sampleOf = null;

  function toggleVoices(open = voiceList.hidden) {
    if (open) {
      if (state === "speaking") { silence(); listen(); }
      drawVoices();
    } else stopSample();
    voiceList.hidden = !open;
    voiceBtn.setAttribute("aria-expanded", String(open));
    root.classList.toggle("choosing", open);
    if (!open) voiceBtn.focus({ preventScroll: true });
  }

  function stopSample() {
    sampleRun++;
    if (sampleOf && playing) { try { playing.stop(); } catch { /* over */ } playing = null; }
    sampleOf = null;
  }

  async function playSample(v) {
    const again = sampleOf === v.id;
    stopSample();
    if (again) { drawVoices(); return; }
    const run = sampleRun;
    sampleOf = v.id;
    drawVoices();
    try {
      if (!samples.has(v.id)) samples.set(v.id, await ctx.decodeAudioData(await (await api.voicePreview(v.id, lang === "ru" ? "ru" : "en")).arrayBuffer()));
      if (run === sampleRun && !closed) await play(samples.get(v.id));
    } catch (e) {
      if (run === sampleRun) toast(errorText(e));
    }
    if (run === sampleRun && !closed) { sampleOf = null; drawVoices(); }
  }

  function chooseVoice(v) {
    if (v.plus && !hasPlus()) { stopSample(); drawVoices(); onUpgrade(); return; }
    voice = v;
    voiceName.textContent = v.name;
    try { localStorage.setItem(VOICE_KEY, v.id); } catch { /* private mode */ }
    toggleVoices(false);
  }

  function drawVoices() {
    const focused = voiceList.contains(document.activeElement) ? document.activeElement.dataset.key : null;
    voiceList.replaceChildren(
      h("h2", {}, "Voice"),
      ...VOICES.map((v) => {
        const locked = v.plus && !hasPlus();
        return h("div", { class: `vc-voice${v.id === voice.id ? " selected" : ""}` },
          h("button", { class: `vc-sample${sampleOf === v.id ? " on" : ""}`, type: "button", "data-key": `s-${v.id}`, "aria-label": sampleOf === v.id ? "Stop" : "Play a sample", title: "Play a sample", onclick: () => playSample(v) },
            icon(sampleOf === v.id ? "close" : "play")),
          h("button", { class: "vc-pick", type: "button", "data-key": `p-${v.id}`, "aria-pressed": String(v.id === voice.id), onclick: () => chooseVoice(v) },
            h("span", { class: "vc-pick-text" }, h("strong", { class: "vc-voice-name" }, v.name), h("span", { class: "muted small" }, v.note)),
            locked ? h("span", { class: "vc-lock" }, icon("lock"), "Plus") : v.id === voice.id && icon("check")));
      }));
    if (focused) voiceList.querySelector(`[data-key="${focused}"]`)?.focus();
  }

  // ---------- open / close ----------
  function onKey(e) {
    if (document.querySelector("dialog[open]")) return;   // the plans are open on top
    if (e.key === "Escape") { e.preventDefault(); if (voiceList.hidden) close(); else toggleVoices(false); return; }
    if (e.key !== "Tab") return;
    const items = [...root.querySelectorAll("button")].filter((b) => b.offsetParent);
    const edge = e.shiftKey ? items[0] : items[items.length - 1];
    if (document.activeElement === edge || !root.contains(document.activeElement)) {
      e.preventDefault();
      (e.shiftKey ? items[items.length - 1] : items[0])?.focus();
    }
  }
  function onVisible() {
    if (document.hidden || closed) return;
    ctx.resume().catch(() => {});
    keepAwake();
  }
  async function keepAwake() {
    try { wakeLock = await navigator.wakeLock?.request("screen"); } catch { /* not allowed: fine */ }
    if (closed) wakeLock?.release().catch(() => {});
  }

  function close() {
    if (closed) return;
    closed = true;
    active = null;
    silence();
    orb.stop();
    stream?.getTracks().forEach((t) => t.stop());
    ctx.close().catch(() => {});
    wakeLock?.release().catch(() => {});
    document.removeEventListener("keydown", onKey);
    document.removeEventListener("visibilitychange", onVisible);
    root.remove();
    if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true });
  }

  active = close;
  drawMic();
  setState("connecting");
  document.getElementById("app").append(root);
  document.addEventListener("keydown", onKey);
  document.addEventListener("visibilitychange", onVisible);
  root.focus({ preventScroll: true });
  keepAwake();

  try {
    ctx.resume().catch(() => {});
    const microphone = navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    microphone.then((s) => { stream = s; if (closed) s.getTracks().forEach((t) => t.stop()); }, () => {});
    await microphone;
  } catch {
    if (!closed) { close(); toast("Microphone access was blocked. Allow it in your browser settings to talk."); }
    return;
  }
  try {
    await ctx.audioWorklet.addModule(new URL("./pcm-worklet.js", import.meta.url));
    if (closed) return;
    const capture = new AudioWorkletNode(ctx, "pcm-capture");
    capture.port.onmessage = (e) => hear(e.data);
    ctx.createMediaStreamSource(stream).connect(capture);
    // Safari only runs nodes that lead to the output; the capture node itself is silent.
    capture.connect(ctx.destination);
    listen();
  } catch (e) {
    if (!closed) { close(); toast(errorText(e)); }
  }
}
