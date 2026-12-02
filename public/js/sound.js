// Tiny synthesized sound effects (no audio files). Muted state persists.

let ctx = null;
let muted = false;
try { muted = localStorage.getItem('felt.muted') === '1'; } catch {}

export function isMuted() { return muted; }
export function setMuted(v) {
  muted = !!v;
  try { localStorage.setItem('felt.muted', muted ? '1' : '0'); } catch {}
}

export function unlock() {
  try {
    if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (ctx.state === 'suspended') ctx.resume();
  } catch {}
}

function tone(freq, dur, { type = 'sine', gain = 0.07, at = 0, slide = 0 } = {}) {
  if (muted || !ctx || ctx.state !== 'running') return;
  const t0 = ctx.currentTime + at;
  const osc = ctx.createOscillator();
  const g = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, t0);
  if (slide) osc.frequency.exponentialRampToValueAtTime(freq * slide, t0 + dur);
  g.gain.setValueAtTime(0, t0);
  g.gain.linearRampToValueAtTime(gain, t0 + 0.008);
  g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
  osc.connect(g).connect(ctx.destination);
  osc.start(t0);
  osc.stop(t0 + dur + 0.02);
}

function noise(dur, { gain = 0.05, at = 0, freq = 3000 } = {}) {
  if (muted || !ctx || ctx.state !== 'running') return;
  const t0 = ctx.currentTime + at;
  const len = Math.max(1, Math.floor(ctx.sampleRate * dur));
  const buf = ctx.createBuffer(1, len, ctx.sampleRate);
  const data = buf.getChannelData(0);
  for (let i = 0; i < len; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / len) ** 2;
  const src = ctx.createBufferSource();
  src.buffer = buf;
  const filter = ctx.createBiquadFilter();
  filter.type = 'bandpass';
  filter.frequency.value = freq;
  const g = ctx.createGain();
  g.gain.value = gain;
  src.connect(filter).connect(g).connect(ctx.destination);
  src.start(t0);
}

export const sfx = {
  turn() { tone(740, 0.13, { gain: 0.08 }); tone(988, 0.2, { gain: 0.08, at: 0.12 }); },
  card() { noise(0.07, { gain: 0.12, freq: 2400 }); },
  deal(n = 2) { for (let i = 0; i < n; i++) noise(0.06, { gain: 0.1, freq: 2600, at: i * 0.07 }); },
  chip() { tone(2200, 0.05, { type: 'triangle', gain: 0.05 }); tone(2900, 0.05, { type: 'triangle', gain: 0.04, at: 0.04 }); },
  check() { tone(180, 0.06, { type: 'square', gain: 0.03 }); tone(160, 0.06, { type: 'square', gain: 0.03, at: 0.09 }); },
  fold() { noise(0.12, { gain: 0.06, freq: 900 }); },
  win() { [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.22, { gain: 0.06, at: i * 0.09, type: 'triangle' })); },
  allin() { tone(220, 0.35, { type: 'sawtooth', gain: 0.03, slide: 2 }); },
  hurry() { tone(880, 0.08, { type: 'square', gain: 0.03 }); },
};
