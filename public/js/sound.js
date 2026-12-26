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

/** A running engine: call set() every frame, stop() when you're done. Silent whenever sound is off. */
export function engine() {
  let n = null;
  const build = () => {
    const out = ctx.createGain();
    out.gain.value = 0;
    const soft = ctx.createBiquadFilter();
    soft.type = 'lowpass';
    soft.frequency.value = 500;
    const oscs = [['sawtooth', 1, 0.5], ['square', 0.5, 0.35], ['triangle', 2.01, 0.25]].map(([type, ratio, level]) => {
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = type;
      g.gain.value = level;
      o.connect(g).connect(soft);
      o.start();
      return { o, ratio };
    });
    soft.connect(out).connect(ctx.destination);
    n = { out, soft, oscs };
  };
  const stop = () => {
    if (!n) return;
    for (const { o } of n.oscs) { try { o.stop(); } catch {} }
    n.out.disconnect();
    n = null;
  };
  return {
    /** revs and load from 0 to 1 */
    set(revs, load) {
      if (muted || !ctx || ctx.state !== 'running') { stop(); return; }
      if (!n) build();
      const t = ctx.currentTime;
      for (const { o, ratio } of n.oscs) o.frequency.setTargetAtTime((46 + revs * 118) * ratio, t, 0.05);
      n.soft.frequency.setTargetAtTime(260 + revs * 700 + load * 500, t, 0.06);
      n.out.gain.setTargetAtTime(0.012 + load * 0.016, t, 0.08);
    },
    stop,
  };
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
  // dice
  rattle() { for (let i = 0; i < 9; i++) noise(0.035, { gain: 0.09, freq: 2600 + Math.random() * 2600, at: i * 0.04 + Math.random() * 0.02 }); },
  clack() { noise(0.04, { gain: 0.1, freq: 3600 }); tone(1300, 0.04, { type: 'triangle', gain: 0.03 }); },
  slam() { tone(95, 0.18, { gain: 0.12, slide: 0.55 }); noise(0.08, { gain: 0.08, freq: 500 }); },
  liar() { tone(523, 0.12, { type: 'sawtooth', gain: 0.035 }); tone(392, 0.28, { type: 'sawtooth', gain: 0.035, at: 0.11, slide: 0.8 }); },
  tally() { tone(1500, 0.035, { type: 'triangle', gain: 0.04 }); },
  lose() { [392, 330, 247].forEach((f, i) => tone(f, 0.18, { type: 'triangle', gain: 0.05, at: i * 0.11 })); },
  gain() { [523, 659, 988].forEach((f, i) => tone(f, 0.16, { type: 'triangle', gain: 0.05, at: i * 0.08 })); },
  // mafia
  night() { tone(196, 0.9, { gain: 0.05, slide: 0.85 }); tone(147, 1.2, { gain: 0.04, at: 0.35, slide: 0.9 }); tone(587, 0.25, { type: 'triangle', gain: 0.02, at: 0.9 }); tone(523, 0.4, { type: 'triangle', gain: 0.02, at: 1.15 }); },
  dawn() { [392, 494, 587, 784].forEach((f, i) => tone(f, 0.45, { type: 'triangle', gain: 0.04, at: i * 0.12 })); },
  death() { tone(110, 0.5, { gain: 0.11, slide: 0.5 }); noise(0.25, { gain: 0.05, freq: 400 }); tone(466, 0.6, { type: 'sawtooth', gain: 0.02, at: 0.15 }); tone(440, 0.7, { type: 'sawtooth', gain: 0.02, at: 0.15 }); },
  gavel() { noise(0.05, { gain: 0.14, freq: 1200 }); tone(140, 0.12, { gain: 0.1 }); noise(0.05, { gain: 0.14, freq: 1200, at: 0.22 }); tone(140, 0.14, { gain: 0.1, at: 0.22 }); },
  pick() { tone(660, 0.06, { type: 'triangle', gain: 0.05 }); tone(880, 0.08, { type: 'triangle', gain: 0.04, at: 0.05 }); },
  alarm() { for (let i = 0; i < 4; i++) { tone(880, 0.22, { type: 'square', gain: 0.035, at: i * 0.42, slide: 0.62 }); tone(620, 0.2, { type: 'square', gain: 0.03, at: i * 0.42 + 0.21, slide: 1.4 }); } },
  // karts
  beep(go) { tone(go ? 1047 : 523, go ? 0.5 : 0.16, { type: 'triangle', gain: 0.08 }); },
  boost(n = 1) { noise(0.35, { gain: 0.1, freq: 900 }); tone(180, 0.35, { type: 'sawtooth', gain: 0.03, slide: 2 + n * 0.5 }); },
  spark(n) { tone(900 + n * 260, 0.07, { type: 'triangle', gain: 0.04 }); },
  whoosh() { noise(0.22, { gain: 0.1, freq: 1700 }); },
  bonk(k = 1) { tone(120, 0.12, { gain: 0.05 + 0.05 * k, slide: 0.6 }); noise(0.05, { gain: 0.05 * k, freq: 700 }); },
  wipeout() { noise(0.4, { gain: 0.12, freq: 600 }); tone(420, 0.6, { type: 'sawtooth', gain: 0.035, slide: 0.3 }); },
  shield() { [659, 988, 1319].forEach((f, i) => tone(f, 0.25, { gain: 0.03, at: i * 0.05 })); },
  reveal() { [880, 1175, 1568].forEach((f, i) => tone(f, 0.3, { gain: 0.025, at: i * 0.06 })); },
};
