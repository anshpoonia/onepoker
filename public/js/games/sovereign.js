// Sovereign: a hex-map strategy game. Explore, capture villages, grow cities,
// research a tech tree and go to war — wars must be declared, and tribes at
// peace move at the same time. The map is drawn on a canvas (pan, zoom,
// pinch); panels on the side show whatever is selected, the tech tree and the
// tribes (diplomacy).
import { $, esc, setHTML, storage } from '../util.js';
import { sfx } from '../sound.js';
import { matchHostButtons, plural } from '../match.js';

const SQ3 = Math.sqrt(3);
const COLORS = ['#e8504a', '#3d8bfd', '#3fbf6f', '#f2c230', '#a35cf0', '#ff8c2e', '#1fc7c2', '#ec5fa8'];
const TERRAIN = { g: '#5b9643', f: '#2e6532', h: '#8b8a52', m: '#77726b', w: '#2d6fae', o: '#19396a' };
const EMOJI_FONT = '"Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif';
const IMP_ICON = { farm: '🌾', mine: '⛏️', lumber: '🪓', trade: '🐪', mill: '⚙️', sawmill: '🪚', forge: '🔥', market: '🏪', temple: '🏛️', harbor: '⚓', fort: '🏯' };
const WONDER_ICON = { terraces: '🌺', grove: '🌳', citadel: '🏰', bazaar: '🎪', lighthouse: '🗼', hall: '📚' };
const RES_ICON = { fruit: '🍎', game: '🦌', grain: '🌾', fish: '🐟', ore: '🪨', lux: '💎' };
const REL = { war: ['⚔️', 'At war'], peace: ['🕊️', 'At peace'], ally: ['🤝', 'Allies'], self: ['', 'You'] };
const SIZE = { 1: 'Tiny', 2: 'Small', 3: 'Medium', 4: 'Large', 5: 'Huge', 6: 'Massive' };
const WORLD = ['Continents', 'Pangaea', 'Archipelago', 'Highlands'];
const VICTORY = ['Conquest', 'Crown', 'Score'];

export const meta = {
  id: 'sovereign',
  title: 'Sovereign',
  icon: '👑',
  blurb: 'Hex-map strategy for long nights: pick a tribe, capture villages, grow cities, climb a tech tree and declare war. Peaceful tribes move at the same time.',
  players: '1–8 players + AI tribes',
  minPlayers: 1,
  startLabel: 'Begin the age',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Map, tribes and victory apply to the next game; the turn timer changes right away.',
  fields: [
    { key: 'ai', label: 'AI tribes', type: 'select', def: 1, options: [[0, 'None'], [1, '1'], [2, '2'], [3, '3'], [4, '4'], [5, '5'], [6, '6'], [7, '7']] },
    { key: 'ai_level', label: 'AI strength', type: 'select', def: 1, options: [[0, 'Easy'], [1, 'Normal'], [2, 'Hard']] },
    { key: 'map_size', label: 'Map size', type: 'select', def: 0, options: [[0, 'Auto (fits the tribes)'], [1, 'Tiny · 11×11'], [2, 'Small · 14×14'], [3, 'Medium · 18×18'], [4, 'Large · 22×22'], [5, 'Huge · 27×27'], [6, 'Massive · 32×32']] },
    { key: 'map_type', label: 'World', type: 'select', def: 0, options: [[0, 'Continents'], [1, 'Pangaea'], [2, 'Archipelago'], [3, 'Highlands']] },
    { key: 'victory', label: 'Victory', type: 'select', def: 0, options: [[0, 'Conquest'], [1, 'Crown (hold the centre)'], [2, 'Score after a round limit']] },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 120, options: [[60, '1 min'], [120, '2 min'], [180, '3 min'], [300, '5 min'], [600, '10 min'], [0, 'No limit']] },
    { key: 'rounds', label: 'Round limit (Score games)', type: 'select', def: 60, more: true, options: [[30, '30 rounds'], [45, '45 rounds'], [60, '60 rounds'], [90, '90 rounds'], [120, '120 rounds']] },
    { key: 'teams', label: 'Teams', type: 'select', def: 0, more: true, options: [[0, 'Free-for-all'], [2, '2 teams'], [3, '3 teams'], [4, '4 teams']] },
    { key: 'peace_start', label: 'Start at peace — wars must be declared', type: 'check', def: true, more: true },
    { key: 'wilds', label: 'Ruins and beast lairs', type: 'check', def: true, more: true },
  ],
  validate() { return null; },
};

const ROOT_HTML = `
  <div class="sv-wrap" id="sv-wrap">
    <div class="sv-mapbox" id="sv-mapbox">
      <canvas id="sv-canvas" class="sv-canvas"></canvas>
      <div class="sv-hud" id="sv-hud"></div>
      <div class="sv-perk hidden" id="sv-perk"></div>
      <canvas id="sv-mini" class="sv-mini"></canvas>
      <div class="sv-zoom" id="sv-zoom">
        <button class="icon-btn" data-g="zin" title="Zoom in">＋</button>
        <button class="icon-btn" data-g="zout" title="Zoom out">－</button>
        <button class="icon-btn" data-g="home" title="Back to your capital">⌂</button>
      </div>
      <div class="sv-lobby hidden" id="sv-lobby"></div>
    </div>
    <aside class="sv-side" id="sv-side">
      <nav class="sv-tabs" id="sv-tabs"></nav>
      <div class="sv-pane" id="sv-pane"></div>
    </aside>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner sv-dock">
    <div class="dock-status" id="sv-status"></div>
    <div class="actions" id="sv-actions"></div>
  </div>`;

const PILLS_HTML = '<span class="pill" id="sv-pill"></span><span class="pill sv-goldpill" id="sv-gold"></span>';

let ctx = null;
let D = null;
let RULES = null;

function fresh() {
  return {
    st: null, m: null, cam: null, sel: null, target: null, skip: new Set(), skipRound: -1, lastFx: null,
    anims: [], raf: 0, dpr: 1, cw: 0, ch: 0, ptr: new Map(), drag: null, pinch: null, tab: 'sel', techSel: null,
    geo: null, unitAt: new Map(), cityAt: new Map(), endArm: 0, hover: -1, wasTurn: false, asked: 0, lobbyTribe: null,
    upload: null,
  };
}

// ===================================================================== shell hooks
export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = ROOT_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  const cv = $('#sv-canvas');
  cv.addEventListener('pointerdown', onDown);
  cv.addEventListener('pointermove', onMove);
  cv.addEventListener('pointerup', onUp);
  cv.addEventListener('pointercancel', onUp);
  cv.addEventListener('pointerleave', () => { if (D) { D.hover = -1; } });
  cv.addEventListener('wheel', onWheel, { passive: false });
  cv.addEventListener('contextmenu', (e) => e.preventDefault());
  $('#sv-mini').addEventListener('pointerdown', onMini);
  c.root.addEventListener('change', (e) => { if (e.target.id === 'sv-file') onFile(e.target); });
  askRules();
}

export function unmount() {
  if (D?.raf) cancelAnimationFrame(D.raf);
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  return document.querySelector(`.sv-chip[data-id="${pid}"]`);
}

export function title(st) {
  return st.legal?.kind === 'turn' ? '● Your turn' : null;
}

function askRules() {
  if (RULES || !ctx) return;
  const now = Date.now();
  if (now - (D?.asked || 0) < 3000) return;
  D.asked = now;
  ctx.send({ t: 'rules' });
}

export function onEvent(e) {
  if (!D) return;
  if (e.type === 'rules') {
    RULES = e.rules;
    if (D.st) render(D.st);
  } else if (e.type === 'save') {
    downloadSave(e.file, e.name);
  }
}

// ===================================================================== save & load
function downloadSave(file, name) {
  try {
    const blob = new Blob([JSON.stringify(file)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = name || 'sovereign-save.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    ctx.toast(`💾 Saved ${name} — load it in the lobby of any Sovereign room to carry on`, 'ok');
  } catch {
    ctx.toast('Couldn\'t save the file on this device', 'err');
  }
}

function toBase64(bytes) {
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

async function onFile(input) {
  const file = input.files?.[0];
  input.value = '';
  if (!file || !D) return;
  if (file.size > 8e6) { ctx.toast('That file is too big to be a Sovereign save', 'err'); return; }
  let text;
  try {
    text = await file.text();
    const doc = JSON.parse(text);
    if (doc?.format !== 'felt-sovereign-save') throw new Error('format');
  } catch {
    ctx.toast('That isn\'t a Sovereign save file', 'err');
    return;
  }
  let bytes = new TextEncoder().encode(text);
  let gz = false;
  if (window.CompressionStream) {
    try {
      const stream = new Blob([bytes]).stream().pipeThrough(new CompressionStream('gzip'));
      bytes = new Uint8Array(await new Response(stream).arrayBuffer());
      gz = true;
    } catch { gz = false; bytes = new TextEncoder().encode(text); }
  }
  const b64 = toBase64(bytes);
  const size = 6000;
  const parts = [];
  for (let i = 0; i < b64.length; i += size) parts.push(b64.slice(i, i + size));
  const id = Math.random().toString(36).slice(2, 10);
  D.upload = { n: 0, of: parts.length };
  render(D.st);
  for (let i = 0; i < parts.length; i++) {
    if (!D || !ctx) return;
    if (!ctx.send({ t: 'loadpart', id, n: i, of: parts.length, gz, data: parts[i] })) { if (D) { D.upload = null; render(D.st); } return; }
    D.upload = { n: i + 1, of: parts.length };
    if (parts.length > 1) { setHTML($('#sv-upl'), uploadText()); await new Promise((r) => setTimeout(r, 125)); }
  }
  setTimeout(() => { if (D) { D.upload = null; render(D.st); } }, 1500);
}

function uploadText() {
  const u = D.upload;
  return u ? `Uploading the save… ${Math.round((u.n / u.of) * 100)}%` : '';
}

export function onError() {}

function send(t, extra = {}) {
  const m = D.m;
  ctx.send({ t, ...(m && m.phase === 'play' ? { round: m.round } : {}), ...extra });
}

// ===================================================================== helpers
function live(st) { return st.match && st.room.status !== 'lobby' ? st.match : null; }
function color(seat) { return seat >= 0 ? (RULES?.colors?.[seat] || COLORS[seat % 8]) : '#9aa3ad'; }
function player(seat) { return D.m?.players?.[seat] || null; }
function mySeat() { return D.m ? D.m.me : -1; }
function mine() { return D.m?.mine || null; }
function myTurn() { return D.st?.legal?.kind === 'turn'; }
function tribeOf(seat) { const p = player(seat); return p && RULES ? RULES.tribes[p.tribe] : null; }
function uspec(k) { return RULES?.units?.[k] || { name: k, icon: '●', atk: 0, def: 0, hp: 1, mp: 1, rng: 1, ab: [] }; }
function gold() { return mine()?.gold ?? 0; }
function seatName(seat) { return seat < 0 ? 'The wilds' : esc(player(seat)?.name || '?'); }
function tName(t) { return RULES?.terrain?.[t] || t; }
function ico(s) { return `<span class="em">${s}</span>`; }
function coin(n) { return `<b class="coin">${n}</b>`; }

// ===================================================================== geometry
function geo() {
  const m = D.m;
  if (!m) return null;
  if (D.geo && D.geo.w === m.w && D.geo.h === m.h) return D.geo;
  const w = m.w, h = m.h, n = w * h;
  const cx = new Float32Array(n), cy = new Float32Array(n), nb = [];
  for (let i = 0; i < n; i++) {
    const x = i % w, y = (i / w) | 0;
    cx[i] = SQ3 * (x + 0.5 * (y & 1)) + SQ3 / 2;
    cy[i] = 1.5 * y + 1;
    const cand = y & 1 ? [[x, y - 1], [x + 1, y - 1], [x - 1, y], [x + 1, y], [x, y + 1], [x + 1, y + 1]]
      : [[x - 1, y - 1], [x, y - 1], [x - 1, y], [x + 1, y], [x - 1, y + 1], [x, y + 1]];
    nb.push(cand.filter(([a, b]) => a >= 0 && b >= 0 && a < w && b < h).map(([a, b]) => b * w + a));
  }
  D.geo = { w, h, n, cx, cy, nb, ww: SQ3 * (w + 0.5) , hh: 1.5 * h + 0.5 };
  return D.geo;
}

function toScreen(i) {
  const g = D.geo;
  const c = D.cam;
  return [g.cx[i] * c.s + c.x, g.cy[i] * c.s + c.y];
}

function pickTile(sx, sy) {
  const g = D.geo;
  if (!g) return -1;
  const c = D.cam;
  const px = (sx - c.x) / c.s - SQ3 / 2;
  const py = (sy - c.y) / c.s - 1;
  const q = (SQ3 / 3) * px - py / 3;
  const r = (2 / 3) * py;
  let x = q, z = r, y = -x - z;
  let rx = Math.round(x), ry = Math.round(y), rz = Math.round(z);
  const dx = Math.abs(rx - x), dy = Math.abs(ry - y), dz = Math.abs(rz - z);
  if (dx > dy && dx > dz) rx = -ry - rz; else if (dy > dz) ry = -rx - rz; else rz = -rx - ry;
  const row = rz, col = rx + (row - (row & 1)) / 2;
  if (col < 0 || row < 0 || col >= g.w || row >= g.h) return -1;
  return row * g.w + col;
}

function hexPath(c2, x, y, s) {
  c2.beginPath();
  for (let k = 0; k < 6; k++) {
    const a = (Math.PI / 180) * (60 * k - 30);
    const px = x + s * Math.cos(a), py = y + s * Math.sin(a);
    if (k) c2.lineTo(px, py); else c2.moveTo(px, py);
  }
  c2.closePath();
}

function hash(i) {
  let x = (i + 1) * 2654435761;
  x ^= x >>> 13;
  return ((x >>> 0) % 1000) / 1000;
}

function centerOn(i, instant = true) {
  const g = geo();
  if (!g || i < 0) return;
  D.cam.x = D.cw / 2 - g.cx[i] * D.cam.s;
  D.cam.y = D.ch / 2 - g.cy[i] * D.cam.s;
  clampCam();
  if (instant) draw();
}

function clampCam() {
  const g = D.geo;
  if (!g) return;
  const c = D.cam;
  const mw = g.ww * c.s, mh = g.hh * c.s;
  const padX = Math.min(D.cw * 0.6, mw), padY = Math.min(D.ch * 0.6, mh);
  c.x = Math.max(-(mw - padX * 0.3), Math.min(D.cw - padX * 0.3, c.x));
  c.y = Math.max(-(mh - padY * 0.3), Math.min(D.ch - padY * 0.3, c.y));
}

function zoomAt(f, sx, sy) {
  const c = D.cam;
  const s2 = Math.max(9, Math.min(80, c.s * f));
  const k = s2 / c.s;
  c.x = sx - (sx - c.x) * k;
  c.y = sy - (sy - c.y) * k;
  c.s = s2;
  clampCam();
  draw();
}

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  D.m = m;
  if (!RULES) askRules();
  if (!m) { D.lastFx = null; return; }
  geo();
  D.unitAt = new Map(m.units.map((u) => [u.t, u]));
  D.cityAt = new Map(m.cities.map((c) => [c.t, c]));
  if (D.sel?.kind === 'unit' && !m.units.some((u) => u.id === D.sel.id)) D.sel = null;
  if (D.skipRound !== m.round) { D.skip.clear(); D.skipRound = m.round; }
  if (D.target != null && !D.unitAt.has(D.target)) D.target = null;
  // animations for what happened since the last snapshot
  const pm = prev?.game === 'sovereign' && prev.match ? prev.match : null;
  if (D.lastFx == null || !pm) {
    D.lastFx = m.fx_n;
  } else if (m.fx_n > D.lastFx) {
    const fresh = m.fx.filter((f) => f.n > D.lastFx);
    D.lastFx = m.fx_n;
    playFx(fresh.slice(-24), m);
  }
  const turn = st.legal?.kind === 'turn';
  if (turn && !D.wasTurn) {
    ctx.yourTurn();
    if (!D.cam) initCam();
  }
  D.wasTurn = turn;
  if (pm && m.phase === 'over' && pm.phase !== 'over') (m.winners.includes(m.me) ? sfx.win : sfx.lose)();
}

function playFx(list, m) {
  const now = performance.now();
  let delay = 0;
  for (const f of list) {
    const at = now + delay;
    switch (f.k) {
      case 'move':
        if (f.tiles.length > 1) D.anims.push({ k: 'move', uid: f.u, path: f.tiles, t0: at, dur: 130 * (f.tiles.length - 1) + 60 });
        delay += 40;
        break;
      case 'atk': {
        const [a, d] = f.tiles;
        D.anims.push({ k: 'lunge', uid: f.a, from: a, to: d, t0: at, dur: 260 });
        D.anims.push({ k: 'float', tile: d, text: `-${f.dmg}`, col: '#ff6b6b', t0: at + 160, dur: 1100 });
        if (f.ret) D.anims.push({ k: 'float', tile: a, text: `-${f.ret}`, col: '#ffb36b', t0: at + 320, dur: 1100 });
        if (f.kill) D.anims.push({ k: 'float', tile: d, text: '💀', col: '#fff', t0: at + 420, dur: 1200 });
        D.anims.push({ k: 'flash', tile: d, col: 'rgba(255,90,90,', t0: at + 140, dur: 380 });
        if (f.ao === m.me || f.do === m.me) (f.kill || f.die ? sfx.slam : sfx.clack)();
        delay += 160;
        break;
      }
      case 'cap':
        D.anims.push({ k: 'flash', tile: f.tiles[0], col: 'rgba(255,215,90,', t0: at, dur: 900 });
        D.anims.push({ k: 'float', tile: f.tiles[0], text: '🏳️ Captured', col: '#ffd76b', t0: at, dur: 1600 });
        if (f.o === m.me) sfx.gain();
        break;
      case 'lvl':
        D.anims.push({ k: 'float', tile: f.tiles[0], text: `Level ${f.lv}!`, col: '#8dffb0', t0: at, dur: 1500 });
        D.anims.push({ k: 'flash', tile: f.tiles[0], col: 'rgba(120,255,170,', t0: at, dur: 700 });
        break;
      case 'train':
        D.anims.push({ k: 'flash', tile: f.tiles[0], col: 'rgba(255,255,255,', t0: at, dur: 400 });
        break;
      case 'build': case 'feast':
        D.anims.push({ k: 'float', tile: f.tiles[0], text: f.k === 'feast' ? '🍖 +1' : '✨', col: '#fff', t0: at, dur: 900 });
        break;
      case 'ruin':
        D.anims.push({ k: 'float', tile: f.tiles[0], text: '🏺 Ruins!', col: '#ffd76b', t0: at, dur: 1500 });
        break;
      case 'wonder':
        D.anims.push({ k: 'float', tile: f.tiles[0], text: `${WONDER_ICON[f.w] || '🏛️'} Wonder!`, col: '#ffd76b', t0: at, dur: 2000 });
        break;
      case 'pil':
        D.anims.push({ k: 'float', tile: f.tiles[0], text: '🔥', col: '#ff9a5a', t0: at, dur: 1000 });
        break;
      case 'mend':
        D.anims.push({ k: 'float', tile: f.tiles[0], text: '✚', col: '#8dffb0', t0: at, dur: 900 });
        break;
      case 'war':
        if (f.a === m.me || f.b === m.me) { ctx.toast(`⚔️ ${f.a === m.me ? `You declared war on ${seatName(f.b)}` : `${seatName(f.a)} declared war on you`} — fighting starts next round`, 'err'); sfx.alarm(); }
        break;
      case 'rel':
        if ((f.a === m.me || f.b === m.me) && f.to !== 'war') ctx.toast(`${f.to === 'ally' ? '🤝 Alliance' : '🕊️ Peace'} with ${seatName(f.a === m.me ? f.b : f.a)} is now in force`, 'ok');
        break;
      case 'fall':
        ctx.toast(`💀 ${seatName(f.seat)} has fallen`, f.seat === m.me ? 'err' : '');
        break;
    }
  }
  startAnim();
}

function startAnim() {
  if (!D.anims.length || D.raf) return;
  const loop = () => {
    if (!D) return;
    D.raf = 0;
    const now = performance.now();
    D.anims = D.anims.filter((a) => now < a.t0 + a.dur);
    draw(now);
    if (D.anims.length) D.raf = requestAnimationFrame(loop);
  };
  D.raf = requestAnimationFrame(loop);
}

function initCam() {
  const g = geo();
  if (!g || !D.cw) return;
  const small = D.cw < 560;
  D.cam = { x: 0, y: 0, s: small ? 22 : 30 };
  const m = D.m;
  const home = m.cities.find((c) => c.o === m.me && c.cap) || m.cities.find((c) => c.o === m.me);
  const u = m.units.find((x) => x.o === m.me);
  const fit = Math.min(D.cw / g.ww, D.ch / g.hh);
  if (!home && !u) { D.cam.s = Math.max(9, fit); centerOn(Math.floor(g.n / 2) + Math.floor(g.w / 2), false); return; }
  centerOn(home ? home.t : u.t, false);
}

// ===================================================================== render
export function render(st) {
  D.st = st;
  const m = live(st);
  D.m = m;
  renderPills(st);
  const lobby = !m;
  $('#sv-lobby').classList.toggle('hidden', !lobby);
  $('#sv-wrap').classList.toggle('lobby', lobby);
  if (lobby) {
    renderLobby(st);
    setHTML($('#sv-hud'), '');
    $('#sv-perk').classList.add('hidden');
    renderSide(st);
    renderDock(st);
    clearCanvas();
    return;
  }
  if (!D.cam) initCam();
  renderHud(st);
  renderPerk(st);
  renderSide(st);
  renderDock(st);
  draw();
}

function renderPills(st) {
  const m = live(st);
  const pill = $('#sv-pill');
  const gp = $('#sv-gold');
  if (!m) {
    const s = st.room.settings;
    pill.textContent = `${VICTORY[s.victory]} · ${s.map_size ? SIZE[s.map_size] : 'Auto'} ${WORLD[s.map_type]}`;
    gp.textContent = `${s.ai} AI`;
    return;
  }
  pill.textContent = m.phase === 'over' ? `Game over · round ${m.round_no}` : `Round ${m.round_no}${m.rounds ? ` / ${m.rounds}` : ''}`;
  const me = mine();
  gp.innerHTML = me ? `🪙 ${me.gold} <span class="zero">+${me.income}</span>` : '👁 Watching';
}

// ----------------------------------------------------------------- lobby
function renderLobby(st) {
  const r = st.room;
  const s = r.settings;
  const picks = r.picks || {};
  const teams = s.teams || 0;
  const myPick = picks[st.me] || 'random';
  const tribes = RULES ? Object.entries(RULES.tribes) : [];
  const cards = tribes.map(([id, t]) => {
    const taken = st.players.filter((p) => p.id !== st.me && picks[p.id] === id).map((p) => p.name);
    const uniq = RULES.units[t.unique[1]];
    return `<button class="sv-tribe${myPick === id ? ' on' : ''}" data-g="tribe" data-k="${id}">
      <span class="em big">${t.emblem}</span>
      <span class="tn">${esc(t.name)}</span>
      <span class="ta"><b>${esc(t.ability)}:</b> ${esc(t.text)}</span>
      <span class="tm">Starts with ${esc(RULES.techs[t.tech].name)} · ${ico(uniq.icon)} ${esc(uniq.name)}</span>
      ${taken.length ? `<span class="tt">Also: ${esc(taken.join(', '))}</span>` : ''}
    </button>`;
  }).join('');
  const rand = `<button class="sv-tribe rnd${myPick === 'random' ? ' on' : ''}" data-g="tribe" data-k="random"><span class="em big">🎲</span><span class="tn">Random</span><span class="ta">Let fate decide.</span></button>`;
  const teamRow = teams ? `<div class="sv-teams"><span>Your team:</span>${Array.from({ length: teams }, (_, k) => `<button class="btn small${(r.team_picks?.[st.me] || 0) === k + 1 ? ' primary' : ''}" data-g="team" data-k="${k + 1}">Team ${k + 1}</button>`).join('')}<button class="btn small ghost${!r.team_picks?.[st.me] ? ' primary' : ''}" data-g="team" data-k="0">Any</button></div>` : '';
  const who = st.players.map((p) => {
    const t = picks[p.id] && RULES ? RULES.tribes[picks[p.id]] : null;
    const tm = teams ? ` · team ${r.team_picks?.[p.id] || '?'}` : '';
    return `<li><span class="em">${t ? t.emblem : '🎲'}</span> <b>${esc(p.name)}</b>${p.id === st.me ? ' (you)' : ''} — ${t ? esc(t.name) : 'random tribe'}${tm}</li>`;
  }).join('') + (s.ai ? `<li><span class="em">🤖</span> ${s.ai} AI ${s.ai === 1 ? 'tribe' : 'tribes'} (${['easy', 'normal', 'hard'][s.ai_level]})</li>` : '');
  const host = ctx.isHost(st);
  const loader = host ? `<div class="sv-loadrow"><label class="btn small ghost sv-loadbtn">📂 Load a saved game<input type="file" id="sv-file" accept=".json,application/json" hidden></label><span class="zero small" id="sv-upl">${uploadText()}</span></div>` : '';
  if (r.save) {
    setHTML($('#sv-lobby'), `
      <div class="sv-lobby-in">
        <div class="sv-logo">SOVEREIGN</div>
        <div class="sv-sub">Room ${esc(r.code)} · invite friends with this code</div>
        ${savePanel(st)}
        ${loader}
      </div>`);
    return;
  }
  setHTML($('#sv-lobby'), `
    <div class="sv-lobby-in">
      <div class="sv-logo">SOVEREIGN</div>
      <div class="sv-sub">${VICTORY[s.victory]} · ${s.map_size ? SIZE[s.map_size] : 'Auto-sized'} ${WORLD[s.map_type]} · ${s.peace_start ? 'peace until war is declared' : 'everyone at war'}${teams ? ` · ${teams} teams` : ''}</div>
      ${ctx.lobbyBox(st)}
      ${loader}
      <h3>Choose your tribe</h3>
      ${RULES ? `<div class="sv-tribes">${cards}${rand}</div>` : '<p class="zero">Loading tribes…</p>'}
      ${teamRow}
      <h3>At the table</h3>
      <ul class="sv-who">${who}</ul>
    </div>`);
}

function savePanel(st) {
  const sv = st.room.save;
  const claims = sv.claims || {};
  const byPlayer = Object.fromEntries(Object.entries(claims).map(([t, p]) => [p, t]));
  const mineClaim = byPlayer[st.me];
  const rows = sv.tribes.map((t) => {
    const tr = RULES?.tribes?.[t.tribe];
    const who = claims[t.id];
    const whoName = who ? ctx.nameOf(who, st) : null;
    let act = '';
    if (!t.alive) act = '<span class="zero small">fallen</span>';
    else if (who === st.me) act = '<button class="btn small ghost" data-g="claim" data-k="">Not me</button>';
    else if (!who) act = `<button class="btn small${mineClaim ? ' ghost' : ' primary'}" data-g="claim" data-k="${esc(t.id)}">This is me</button>`;
    const note = !t.alive ? '' : who ? `<b>${esc(whoName)}</b>` : (t.human ? '<span class="zero">AI takes over unless claimed</span>' : '<span class="zero">AI</span>');
    return `<div class="sv-saverow${!t.alive ? ' dead' : ''}"><span class="em">${tr ? tr.emblem : '●'}</span><span class="sn"><b>${esc(t.name)}</b> <small class="zero">${tr ? esc(tr.name) : ''}${t.human ? '' : ' · AI'}</small></span><span class="sw">${note}</span>${act}</div>`;
  }).join('');
  const s = sv.settings || {};
  const host = ctx.isHost(st);
  const claimed = Object.keys(claims).length;
  return `<div class="sv-savebox">
    <h3>📂 Saved game · round ${sv.round}</h3>
    <div class="zero small">${sv.w}×${sv.h} · ${VICTORY[s.victory || 0]}${s.teams ? ` · ${s.teams} teams` : ''}${sv.saved_at ? ` · saved ${esc(sv.saved_at.replace('T', ' ').replace('Z', ' UTC'))}` : ''}</div>
    <div class="sv-saverows">${rows}</div>
    <div class="zero small">Everyone taps <b>This is me</b> on their old tribe. Tribes nobody claims are played by the AI.</div>
    ${host ? `<div class="sv-acts"><button class="btn primary" data-act="start" ${claimed ? '' : 'disabled'}>▶ Resume the game</button><button class="btn ghost small" data-g="dropsave">Put the save away</button></div>` : '<div class="zero small">Waiting for the host to resume the game.</div>'}
  </div>`;
}

// ----------------------------------------------------------------- HUD: turn order
function renderHud(st) {
  const m = D.m;
  if (m.phase === 'over') { setHTML($('#sv-hud'), ''); return; }
  const active = new Set(m.active);
  const done = new Set(m.done);
  const chips = m.slots.map((slot, k) => {
    const inner = slot.map((seat) => {
      const p = player(seat);
      const t = tribeOf(seat);
      const cls = ['sv-chip', active.has(seat) ? 'on' : '', done.has(seat) ? 'done' : '', seat === m.me ? 'me' : '', !p?.alive ? 'dead' : ''].join(' ');
      return `<span class="${cls}" data-id="${esc(p?.id || '')}" style="--c:${color(seat)}" title="${esc(p?.name || '')}">${t ? t.emblem : '●'}<i>${esc((p?.name || '?').slice(0, 10))}</i>${done.has(seat) ? '✓' : ''}</span>`;
    }).join('');
    return `<span class="sv-slot${k === m.slot ? ' cur' : ''}">${inner}</span>`;
  }).join('<span class="sv-arrow">›</span>');
  const crown = m.crown && m.crown.holder >= 0 ? `<span class="sv-crownpill" style="--c:${color(m.crown.holder)}">👑 ${esc(player(m.crown.holder)?.name || '')} · ${Math.max(0, m.crown.need - (m.round_no - m.crown.since))} rounds to go</span>` : '';
  setHTML($('#sv-hud'), `<div class="sv-order">${chips}</div>${crown}`);
}

function renderPerk(st) {
  const box = $('#sv-perk');
  const m = D.m;
  const c = myTurn() ? m.cities.find((x) => x.o === m.me && x.pend && x.pend.length) : null;
  if (!c || !RULES) { box.classList.add('hidden'); setHTML(box, ''); return; }
  box.classList.remove('hidden');
  const opts = c.pend[0].map((k) => {
    const p = RULES.perks[k];
    return `<button class="sv-perkbtn" data-g="perk" data-c="${c.id}" data-k="${k}"><span class="em">${p.icon}</span><b>${esc(p.name)}</b><small>${esc(p.text)}</small></button>`;
  }).join('');
  setHTML(box, `<div class="sv-perkh">🎉 <b>${esc(c.n)}</b> reached level ${c.lv - c.pend.length + 1} — pick a reward</div><div class="sv-perkopts">${opts}</div>`);
}

// ----------------------------------------------------------------- side panel
function renderSide(st) {
  const m = D.m;
  if (!m) {
    setHTML($('#sv-tabs'), '');
    setHTML($('#sv-pane'), `<div class="sv-help">${helpHTML()}</div>`);
    return;
  }
  const offers = (mine()?.offers || []).filter((o) => o.to === m.me).length;
  const tabs = [['sel', 'Selected'], ['tech', 'Tech'], ['tribes', `Tribes${offers ? ` <b class="dot">${offers}</b>` : ''}`]];
  setHTML($('#sv-tabs'), tabs.map(([k, l]) => `<button class="sv-tab${D.tab === k ? ' on' : ''}" data-g="tab" data-k="${k}">${l}</button>`).join(''));
  let html = '';
  if (!RULES) html = '<p class="zero">Loading…</p>';
  else if (D.tab === 'tech') html = techHTML();
  else if (D.tab === 'tribes') html = tribesHTML();
  else html = selHTML();
  setHTML($('#sv-pane'), html);
}

function helpHTML() {
  return `<h3>How it plays</h3>
    <ul class="sv-list">
      <li>🏳️ <b>Capture villages</b> with your units — they become your cities.</li>
      <li>🌾 <b>Grow cities</b> by harvesting food, building farms, mines and more inside your borders.</li>
      <li>📜 <b>Research</b> a tech tree of 30 discoveries; your tribe has its own start, ability and unique unit.</li>
      <li>⚔️ <b>Declare war</b> to fight — it starts next round. Tribes at peace move at the same time.</li>
      <li>👑 Win by conquest, by holding the Crown, or on score.</li>
    </ul>
    <p class="zero">Full guide: docs/sovereign.md on GitHub.</p>`;
}

// ---- selection panel
function selHTML() {
  const m = D.m;
  const sel = D.sel;
  if (m.phase === 'over') return overviewHTML();
  if (!sel) return overviewHTML();
  if (sel.kind === 'unit') {
    const u = m.units.find((x) => x.id === sel.id);
    return u ? unitHTML(u) : overviewHTML();
  }
  if (sel.kind === 'city') {
    const c = m.cities.find((x) => x.id === sel.id);
    return c ? cityHTML(c) : overviewHTML();
  }
  return tileHTML(sel.t);
}

function overviewHTML() {
  const m = D.m;
  const me = mine();
  if (!me) {
    const p = player(m.me);
    return `<div class="sv-card"><h3>${p && !p.alive ? '💀 Your tribe has fallen' : '👁 Watching'}</h3><p class="zero">The fog is lifted for you. Tap anything on the map to inspect it.</p></div>${saveCard()}${scoreTable()}`;
  }
  const parts = me.parts || {};
  const cities = m.cities.filter((c) => c.o === m.me).sort((a, b) => b.lv - a.lv);
  const ready = readyUnits();
  const t = tribeOf(m.me);
  return `<div class="sv-card">
      <h3>${t ? t.emblem : ''} ${esc(player(m.me)?.name || '')} <small class="zero">${t ? esc(t.name) : ''}</small></h3>
      <div class="sv-stats"><span>🪙 <b>${me.gold}</b> gold</span><span>+${me.income} a turn</span><span>⚔️ ${me.army}/${me.cap} units</span></div>
      <div class="zero small">Income: cities ${parts.cities || 0} · buildings ${parts.buildings || 0}${parts.other ? ` · other ${parts.other}` : ''}</div>
      ${t ? `<div class="small"><b>${esc(t.ability)}:</b> ${esc(t.text)}</div>` : ''}
    </div>
    ${myTurn() && ready.length ? `<div class="sv-card"><b>${plural(ready.length, 'unit')}</b> can still act. <button class="btn small" data-g="next">Next unit</button></div>` : ''}
    ${saveCard()}
    <div class="sv-card"><h4>Your cities</h4>${cities.length ? cities.map((c) => `<button class="sv-row" data-g="goto" data-t="${c.t}" data-c="${c.id}"><span>${c.cap ? '👑 ' : ''}${esc(c.n)}</span><span class="zero">lv ${c.lv} · ${c.pop}/${c.need}${c.pend?.length ? ' · 🎉' : ''}${c.sieged ? ' · ⚠️ besieged' : ''}</span></button>`).join('') : '<p class="zero">None</p>'}</div>
    <p class="zero small">Tap a unit, city or tile on the map. Drag to pan, pinch or scroll to zoom. Keys: <b>N</b> next unit · <b>E</b> end turn · <b>Esc</b> deselect.</p>`;
}

function saveCard() {
  const st = D.st;
  if (!ctx.isHost(st) || D.m.phase !== 'play') return '';
  const last = st.room.last_saved;
  return `<div class="sv-card sv-savecard"><div><b>💾 Save the game</b><div class="zero small">${last ? `Last saved at round ${last}.` : 'Not saved yet.'} Load the file in any Sovereign lobby to carry on later.</div></div><button class="btn small" data-g="save">Save</button></div>`;
}

function scoreTable() {
  const m = D.m;
  const rows = [...m.players].sort((a, b) => b.score - a.score).map((p) => `<tr><td><span class="dotc" style="--c:${color(p.seat)}"></span>${esc(p.name)}</td><td>${p.alive ? p.cities : '💀'}</td><td>${p.score}</td></tr>`).join('');
  return `<table class="sv-table"><thead><tr><th>Tribe</th><th>Cities</th><th>Score</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function readyUnits() {
  const m = D.m;
  const can = mine()?.can || {};
  return m.units.filter((u) => u.o === m.me && can[u.id] && (can[u.id].mv || can[u.id].atk || can[u.id].cap) && !D.skip.has(u.id));
}

function statLine(spec, u) {
  const atk = spec.atk + (u?.atkb || 0);
  return `<div class="sv-stats"><span title="Attack">⚔️ ${atk}</span><span title="Defence">🛡️ ${spec.def}</span><span title="Health">❤️ ${u ? `${u.hp}/${u.mhp}` : spec.hp}</span><span title="Moves">👣 ${spec.mp}</span>${spec.rng > 1 ? `<span title="Range">🎯 ${spec.rng}</span>` : ''}</div>`;
}

function unitHTML(u) {
  const m = D.m;
  const spec = uspec(u.k);
  const mineU = u.o === m.me;
  const owner = u.o < 0 ? 'The wilds' : esc(player(u.o)?.name || '');
  const can = mineU ? mine()?.can?.[u.id] || {} : {};
  const ab = spec.ab.map((a) => `<li>${esc(RULES.ab[a] || a)}</li>`).join('');
  const acts = [];
  let preview = '';
  if (mineU && myTurn()) {
    if (D.target != null) {
      const row = (can.atk || []).find((a) => a[0] === D.target);
      const foe = D.unitAt.get(D.target);
      if (row && foe) {
        preview = `<div class="sv-preview">Attack ${seatName(foe.o)}'s ${esc(uspec(foe.k).name)}: deal <b>${row[1]}</b>${row[3] ? ' — <b class="good">destroys it</b>' : ''}${row[2] ? `, take <b>${row[2]}</b> back${row[4] ? ' — <b class="bad">yours dies</b>' : ''}` : ', no counter-attack'}</div>`;
        acts.push(`<button class="btn primary" data-g="attack">⚔️ Attack</button>`);
      }
    }
    if (can.cap) acts.push('<button class="btn primary" data-g="capture">🏳️ Capture city</button>');
    if (can.pil) acts.push('<button class="btn" data-g="pillage">🔥 Pillage</button>');
    if (can.mend) acts.push('<button class="btn" data-g="mend">🩹 Heal neighbours</button>');
    if (can.promo) acts.push(...can.promo.map((k) => `<button class="btn" data-g="promote" data-k="${k}">⭐ ${esc(RULES.promos[k].name)} <small>${esc(RULES.promos[k].text)}</small></button>`));
    if (can.mv || can.atk) acts.push(`<button class="btn ghost small" data-g="skip">Skip this turn</button>`);
  }
  if (mineU) acts.push('<button class="btn ghost small danger" data-g="disband">Disband</button>');
  const status = mineU ? [u.fresh ? 'new — acts next turn' : '', u.emb ? 'embarked' : '', u.fort ? 'dug in (+25% defence)' : '', u.kills ? `${plural(u.kills, 'kill')}` : '', (u.promos || []).map((k) => RULES.promos[k]?.name).join(', '), `moves ${Math.floor((u.mp || 0) / 2)}${(u.mp || 0) % 2 ? '½' : ''}/${(u.mmp || 0) / 2}`].filter(Boolean).join(' · ') : (u.emb ? 'embarked' : '');
  return `<div class="sv-card"><h3>${ico(spec.icon)} ${esc(spec.name)} <small class="zero">${owner}</small></h3>
    ${statLine(spec, u)}${status ? `<div class="zero small">${esc(status)}</div>` : ''}
    ${ab ? `<ul class="sv-abs">${ab}</ul>` : ''}
    ${preview}
    ${mineU && myTurn() && !(can.mv || can.atk || can.cap || can.pil || can.mend || can.promo) ? '<div class="zero small">Done for this turn.</div>' : ''}
    ${mineU && myTurn() && (can.mv || can.atk) ? '<div class="zero small">Tap a lit tile to move, a red ring to attack.</div>' : ''}
    <div class="sv-acts">${acts.join('')}</div></div>
    ${tileHTML(u.t, true)}`;
}

function cityHTML(c) {
  const m = D.m;
  const own = c.o === m.me;
  const owner = c.o < 0 ? (c.crown ? 'Unclaimed — guarded by a Titan' : 'Free village — capture it!') : esc(player(c.o)?.name || '');
  let html = `<div class="sv-card"><h3>${c.crown ? '👑' : c.cap ? '🏛️' : '🏠'} ${esc(c.n)} <small class="zero">${owner}</small></h3>
    <div class="sv-stats"><span>Level <b>${c.lv}</b></span>${c.walls ? '<span>🧱 Walls</span>' : ''}${own ? `<span>Pop ${c.pop}/${c.need}</span>` : ''}</div>`;
  if (own) {
    html += `<div class="sv-pop">${Array.from({ length: c.need }, (_, k) => `<i class="${k < c.pop ? 'on' : ''}"></i>`).join('')}</div>`;
    if (c.sieged) html += '<div class="bad small">⚠️ An enemy holds the city: no gold, no training.</div>';
    if (c.perks?.length) html += `<div class="small zero">${c.perks.map((k) => `${RULES.perks[k].icon} ${esc(RULES.perks[k].name)}`).join(' · ')}</div>`;
    if (c.crown) html += `<div class="small">👑 Hold the Crown for ${RULES.crown_hold} rounds to win.</div>`;
  } else if (c.crown) {
    html += `<div class="small">👑 Whoever holds the Crown for ${RULES.crown_hold} rounds wins.</div>`;
  }
  html += '</div>';
  if (own && myTurn()) {
    const opts = mine()?.train?.[c.id] || {};
    const btns = Object.entries(opts).map(([k, why]) => {
      const s = uspec(k);
      return `<button class="sv-unitbtn" data-g="train" data-c="${c.id}" data-k="${k}" ${why ? `disabled title="${esc(why)}"` : ''}>
        <span class="em">${s.icon}</span><span class="un">${esc(s.name)}</span><span class="uc">${coin(s.cost)}</span>
        <span class="us">⚔${s.atk} 🛡${s.def} ❤${s.hp} 👣${s.mp}${s.rng > 1 ? ` 🎯${s.rng}` : ''}</span></button>`;
    }).join('');
    const blocked = Object.values(opts).find((w) => w && w !== 'Not enough gold');
    html += `<div class="sv-card"><h4>Train <small class="zero">(${mine().army}/${mine().cap} units)</small></h4>
      ${c.tr ? '<div class="zero small">Already trained a unit this turn.</div>' : blocked ? `<div class="zero small">${esc(blocked)}</div>` : ''}
      <div class="sv-units">${btns}</div></div>`;
    if (mine().techs.includes('festivals')) {
      html += `<div class="sv-card"><button class="btn small" data-g="feast" data-c="${c.id}" ${c.fed || gold() < c.feast ? 'disabled' : ''}>🍖 Hold a feast — ${coin(c.feast)} for +1 pop</button>${c.fed ? ' <span class="zero small">done this turn</span>' : ''}</div>`;
    }
  }
  return html + tileHTML(c.t, true);
}

function tileHTML(t, compact = false) {
  const m = D.m;
  const ter = m.terrain[t];
  if (ter === ' ' || ter == null) return compact ? '' : '<div class="sv-card"><h3>☁️ Unexplored</h3><p class="zero">Send a unit to find out what lies here.</p></div>';
  const res = m.res[t];
  const imp = m.imp[t];
  const own = m.own[t];
  const ownerSeat = own === '.' ? -1 : Number(own);
  const bits = [tName(ter)];
  if (res) bits.push(`${RES_ICON[res]} ${RULES.res[res].name}`);
  if (imp) bits.push(imp.startsWith('w:') ? `${WONDER_ICON[imp.slice(2)]} ${RULES.wonders[imp.slice(2)].name}` : `${IMP_ICON[imp] || ''} ${RULES.builds[imp]?.name || imp}`);
  if (m.roads.includes(t)) bits.push('🛤️ Road');
  if (m.ruins.includes(t)) bits.push('🏺 Ruins (step on them)');
  if (m.lairs.includes(t)) bits.push('🐾 Beast lair (+8 gold if cleared)');
  let html = `<div class="sv-card"><h4>${compact ? 'Tile' : `${tName(ter)}`} <small class="zero">${ownerSeat >= 0 ? `${seatName(ownerSeat)}'s land` : 'unclaimed'}</small></h4><div class="small">${bits.map(esc).join(' · ')}</div>`;
  const foe = !compact && D.unitAt.get(t);
  if (foe && foe.o !== m.me) html += `<div class="small">${ico(uspec(foe.k).icon)} ${seatName(foe.o)}'s ${esc(uspec(foe.k).name)} · ❤️ ${foe.hp}/${foe.mhp}</div>`;
  const opts = myTurn() ? mine()?.builds?.[String(t)] : null;
  if (opts?.length) {
    html += `<div class="sv-builds">${opts.map((k) => buildBtn(t, k)).join('')}</div>`;
  } else if (!compact && ownerSeat === m.me && myTurn()) {
    html += '<div class="zero small">Nothing to build here right now — new techs unlock more.</div>';
  }
  return html + '</div>';
}

function buildBtn(t, k) {
  if (k.startsWith('w:')) {
    const w = RULES.wonders[k.slice(2)];
    return `<button class="sv-buildbtn wonder" data-g="build" data-t="${t}" data-k="${k}" ${gold() < w.cost ? 'disabled' : ''}><span class="em">${w.icon}</span><b>${esc(w.name)}</b> ${coin(w.cost)}<small>Wonder · ${esc(w.text)}</small></button>`;
  }
  const b = RULES.builds[k];
  const eff = [b.pop ? `+${b.pop} pop` : '', b.gold ? `+${b.gold} gold a turn` : '', b.gain ? `+${b.gain} gold now` : '',
    k === 'mill' ? '+1 pop per farm next to it' : '', k === 'sawmill' ? '+1 pop per lumber camp next to it' : '',
    k === 'forge' ? '+1 gold a turn per mine next to it' : '', k === 'market' ? '+1 gold a turn per building next to it' : '',
    k === 'fort' ? 'units here defend ×2' : '', k === 'road' ? 'faster moves; links cities' : ''].filter(Boolean).join(', ');
  return `<button class="sv-buildbtn" data-g="build" data-t="${t}" data-k="${k}" ${gold() < b.cost ? 'disabled' : ''}><span class="em">${b.icon}</span><b>${esc(b.name)}</b> ${b.cost ? coin(b.cost) : '<b class="coin">free</b>'}<small>${esc(eff)}</small></button>`;
}

// ---- tech tree
function techHTML() {
  const me = mine();
  const known = new Set(me?.techs || []);
  const costs = me?.costs || {};
  const T = RULES.techs;
  const cell = (id, cls) => {
    const t = T[id];
    const k = known.has(id);
    const cost = costs[id];
    const state = k ? 'known' : cost != null ? (gold() >= cost ? 'can' : 'avail') : 'locked';
    return `<button class="sv-tech ${cls} ${state}${D.techSel === id ? ' sel' : ''}" data-g="tech" data-k="${id}"><b>${esc(t.name)}</b><span>${k ? '✓' : cost != null ? coin(cost) : '🔒'}</span></button>`;
  };
  let detail = '';
  if (D.techSel && T[D.techSel]) {
    const t = T[D.techSel];
    const cost = costs[D.techSel];
    const k = known.has(D.techSel);
    const units = Object.entries(RULES.units).filter(([, u]) => u.tech === D.techSel).map(([, u]) => `${u.icon} ${u.name}`).join(', ');
    detail = `<div class="sv-card sv-techd"><h4>${esc(t.name)} <small class="zero">tier ${t.tier}${t.req ? ` · after ${esc(T[t.req].name)}` : ''}</small></h4>
      <div class="small">${esc(t.text)}</div>${units ? `<div class="small zero">Units: ${esc(units)}</div>` : ''}
      ${k ? '<div class="good small">✓ Known</div>' : cost != null ? `<button class="btn primary small" data-g="research" data-k="${D.techSel}" ${!myTurn() || gold() < cost ? 'disabled' : ''}>📜 Research — ${coin(cost)}</button>${!myTurn() ? ' <span class="zero small">on your turn</span>' : ''}` : `<div class="zero small">🔒 Needs ${esc(T[t.req].name)} first</div>`}</div>`;
  }
  const branches = Object.entries(RULES.branches).map(([b, info]) => {
    const ids = Object.keys(T).filter((id) => T[id].branch === b);
    const t1 = ids.find((id) => T[id].tier === 1);
    const t2 = ids.filter((id) => T[id].tier === 2);
    const rows = t2.map((id, k) => cell(id, `t2 r${k + 1}`) + (ids.filter((x) => T[x].req === id).map((x) => cell(x, `t3 r${k + 1}`)).join(''))).join('');
    return `<div class="sv-branch"><div class="sv-bh">${info.icon} ${esc(info.name)}</div><div class="sv-tree">${cell(t1, 't1')}${rows}</div></div>`;
  }).join('');
  const note = me ? `<div class="zero small">Costs rise with every city you own. Techs a tribe you've met already knows are 25% cheaper.</div>` : '';
  return `${detail}${branches}${note}`;
}

// ---- tribes & diplomacy
function tribesHTML() {
  const m = D.m;
  const me = mine();
  const offers = me?.offers || [];
  const pend = m.pending || [];
  const rows = m.players.map((p) => {
    const t = RULES.tribes[p.tribe];
    const meRow = p.seat === m.me;
    const rel = p.rel;
    const [ri, rl] = REL[rel] || ['', ''];
    const inc = offers.find((o) => o.from === p.seat && o.to === m.me);
    const out = offers.find((o) => o.from === m.me && o.to === p.seat);
    const pc = pend.find((x) => (x.a === p.seat && x.b === m.me) || (x.b === p.seat && x.a === m.me));
    const btns = [];
    if (!meRow && me && p.alive && m.phase === 'play') {
      if (inc) {
        btns.push(`<div class="sv-offer">${inc.kind === 'peace' ? '🕊️ Offers peace' : '🤝 Offers an alliance'} <button class="btn small primary" data-g="respond" data-o="${inc.id}" data-yes="1">Accept</button><button class="btn small ghost" data-g="respond" data-o="${inc.id}" data-yes="0">Decline</button></div>`);
      }
      if (pc) btns.push(`<span class="zero small">From next round: ${pc.to === 'war' ? '⚔️ war' : pc.to === 'ally' ? '🤝 alliance' : '🕊️ peace'}</span>`);
      else if (rel === 'peace') {
        if (p.truce > m.round_no) btns.push(`<span class="zero small">Truce until round ${p.truce}</span>`);
        else btns.push(`<button class="btn small danger" data-g="war" data-id="${esc(p.id)}">⚔️ Declare war</button>`);
        if (!out) btns.push(`<button class="btn small" data-g="propose" data-id="${esc(p.id)}" data-k="alliance">🤝 Propose alliance</button>`);
      } else if (rel === 'war') {
        if (!out) btns.push(`<button class="btn small" data-g="propose" data-id="${esc(p.id)}" data-k="peace">🕊️ Propose peace</button>`);
      } else if (rel === 'ally' && !(m.teams && p.team === player(m.me)?.team)) {
        btns.push(`<button class="btn small ghost" data-g="unally" data-id="${esc(p.id)}">💔 End alliance</button>`);
      }
      if (out) btns.push(`<span class="zero small">Waiting for an answer to your ${out.kind === 'peace' ? 'peace' : 'alliance'} offer…</span>`);
    }
    const tags = [meRow ? 'you' : '', p.ai ? (p.left ? 'AI (took over)' : 'AI') : '', m.teams ? `team ${p.team}` : '', !p.alive ? 'fallen' : ''].filter(Boolean).join(' · ');
    return `<div class="sv-tribe-row${!p.alive ? ' dead' : ''}" style="--c:${color(p.seat)}">
      <div class="trh"><span class="em">${t.emblem}</span><b>${esc(p.name)}</b><small class="zero">${esc(t.name)}${tags ? ` · ${esc(tags)}` : ''}</small>${!meRow && rel ? `<span class="rel ${rel}">${ri} ${rl}</span>` : ''}</div>
      <div class="trs zero small">🏆 ${p.score} · 🏙️ ${p.cities} · 📜 ${p.techs}${!p.met && !meRow ? ' · not met yet' : ''}</div>
      ${btns.length ? `<div class="sv-acts">${btns.join('')}</div>` : ''}
    </div>`;
  }).join('');
  const wonders = Object.entries(m.wonders || {}).map(([w, seat]) => `${WONDER_ICON[w]} ${esc(RULES.wonders[w].name)} — ${seat >= 0 ? seatName(seat) : 'ruined'}`).join('<br>');
  return `<div class="zero small sv-dipnote">War, peace and alliances take effect at the start of the next round. Tribes at peace can't cross each other's borders, and move at the same time.</div>${rows}${wonders ? `<div class="sv-card"><h4>Wonders of the world</h4><div class="small">${wonders}</div></div>` : ''}`;
}

// ----------------------------------------------------------------- dock
function renderDock(st) {
  const m = D.m;
  const status = $('#sv-status');
  const acts = $('#sv-actions');
  if (!m) {
    const saved = st.room.save;
    const lobbyish = st.room.status !== 'playing';
    if (saved && lobbyish) {
      setHTML(status, '<span>Claim your tribe from the saved game</span>');
      setHTML(acts, ctx.isHost(st) ? '<button class="btn primary" data-act="start">▶ Resume the game</button>' : '');
      return;
    }
    setHTML(status, st.room.status === 'lobby' ? (ctx.isHost(st) ? '<span>Pick your tribe, then start when everyone\'s in</span>' : '<span>Pick your tribe — waiting for the host to start</span>') : '');
    setHTML(acts, ctx.isHost(st) && st.room.status === 'lobby' ? `<button class="btn primary" data-act="start">${esc(meta.startLabel)}</button>` : '');
    return;
  }
  if (m.phase === 'over') {
    setHTML(status, `<span>👑 ${m.winners.map((s) => seatName(s)).join(' & ') || 'Nobody'} ${esc(m.end_reason || 'won')}</span>`);
    setHTML(acts, ctx.isHost(st) ? '<button class="btn primary" data-act="start">Play again</button>' : '');
    return;
  }
  const waiting = m.active.filter((s) => !m.done.includes(s)).map((s) => seatName(s));
  const timer = m.deadline && !st.room.paused ? ` <span class="timer-text" id="sv-timer"></span>` : '';
  if (st.room.idle) {
    setHTML(status, '<span>⏸ Frozen — nobody is here. The clock waits for you.</span>');
  } else if (myTurn()) {
    const ready = readyUnits().length;
    setHTML(status, `<span><b>Your turn</b>${ready ? ` · ${plural(ready, 'unit')} ready` : ''}${m.active.length > 1 ? ` · moving together with ${m.active.filter((s) => s !== m.me).map(seatName).join(', ')}` : ''}</span>${timer}`);
  } else if (m.active.includes(m.me)) {
    setHTML(status, `<span>Turn ended — waiting for ${waiting.join(', ') || 'the round to finish'}</span>${timer}`);
  } else {
    setHTML(status, `<span>${waiting.length ? `${waiting.join(', ')} ${waiting.length === 1 ? 'is' : 'are'} moving` : 'Next turn coming up'}</span>${timer}`);
  }
  if (myTurn()) {
    const ready = readyUnits().length;
    setHTML(acts, `<button class="btn" data-g="next" ${ready ? '' : 'disabled'}>Next unit <kbd>N</kbd></button><button class="btn primary" data-g="endturn">End turn <kbd>E</kbd></button>`);
  } else {
    setHTML(acts, '');
  }
}

export function tick(now) {
  const m = D?.m;
  const el = document.getElementById('sv-timer');
  if (!m || !el) return;
  if (!m.deadline) { el.textContent = ''; return; }
  const left = Math.max(0, Math.ceil((m.deadline - now) / 1000));
  if (left > 3600) { el.textContent = ''; return; }
  el.textContent = left >= 60 ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : `${left}s`;
  el.classList.toggle('hurry', left <= 15);
}

// ===================================================================== drawing
function clearCanvas() {
  const cv = $('#sv-canvas');
  if (!cv) return;
  const c2 = cv.getContext('2d');
  c2.clearRect(0, 0, cv.width, cv.height);
  const mini = $('#sv-mini');
  if (mini) mini.getContext('2d').clearRect(0, 0, mini.width, mini.height);
}

export function layout() {
  const box = $('#sv-mapbox');
  const cv = $('#sv-canvas');
  if (!box || !cv || !D) return;
  const r = box.getBoundingClientRect();
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  D.dpr = dpr;
  D.cw = Math.max(50, r.width);
  D.ch = Math.max(50, r.height);
  cv.width = Math.round(D.cw * dpr);
  cv.height = Math.round(D.ch * dpr);
  cv.style.width = `${D.cw}px`;
  cv.style.height = `${D.ch}px`;
  if (D.m) {
    if (!D.cam) initCam(); else clampCam();
    draw();
  }
}

function unitPos(u, now) {
  const g = D.geo;
  let x = g.cx[u.t], y = g.cy[u.t];
  for (const a of D.anims) {
    if (a.uid !== u.id || now < a.t0) continue;
    const p = Math.min(1, (now - a.t0) / a.dur);
    if (a.k === 'move') {
      const segs = a.path.length - 1;
      const f = p * segs;
      const k = Math.min(segs - 1, Math.floor(f));
      const t = f - k;
      const e = t * t * (3 - 2 * t);
      x = g.cx[a.path[k]] + (g.cx[a.path[k + 1]] - g.cx[a.path[k]]) * e;
      y = g.cy[a.path[k]] + (g.cy[a.path[k + 1]] - g.cy[a.path[k]]) * e;
    } else if (a.k === 'lunge') {
      const s = Math.sin(p * Math.PI) * 0.35;
      x += (g.cx[a.to] - g.cx[a.from]) * s;
      y += (g.cy[a.to] - g.cy[a.from]) * s;
    }
  }
  return [x, y];
}

function draw(now = performance.now()) {
  const cv = $('#sv-canvas');
  const m = D?.m;
  const g = D?.geo;
  if (!cv || !m || !g || !D.cam) return;
  const c2 = cv.getContext('2d');
  const dpr = D.dpr;
  c2.setTransform(dpr, 0, 0, dpr, 0, 0);
  c2.fillStyle = '#070b12';
  c2.fillRect(0, 0, D.cw, D.ch);
  const s = D.cam.s;
  const ox = D.cam.x, oy = D.cam.y;
  const terr = m.terrain, vis = m.vis, own = m.own;
  const inView = (i) => {
    const x = g.cx[i] * s + ox, y = g.cy[i] * s + oy;
    return x > -s * 2 && y > -s * 2 && x < D.cw + s * 2 && y < D.ch + s * 2;
  };
  const tiles = [];
  for (let i = 0; i < g.n; i++) if (inView(i)) tiles.push(i);
  // terrain
  for (const i of tiles) {
    const x = g.cx[i] * s + ox, y = g.cy[i] * s + oy;
    const t = terr[i];
    hexPath(c2, x, y, s * 1.01);
    if (t === ' ') {
      c2.fillStyle = hash(i) > 0.5 ? '#0c111a' : '#0a0f17';
      c2.fill();
      continue;
    }
    c2.fillStyle = shade(TERRAIN[t], (hash(i) - 0.5) * 0.12);
    c2.fill();
    if (s >= 11) decorate(c2, t, x, y, s, i);
  }
  // territory tint
  for (const i of tiles) {
    const o = own[i];
    if (o === '.' || terr[i] === ' ') continue;
    const x = g.cx[i] * s + ox, y = g.cy[i] * s + oy;
    hexPath(c2, x, y, s);
    c2.fillStyle = hexA(color(Number(o)), 0.16);
    c2.fill();
  }
  // roads
  const roadSet = new Set(m.roads);
  c2.strokeStyle = 'rgba(214,180,120,.85)';
  c2.lineWidth = Math.max(1.5, s * 0.1);
  c2.lineCap = 'round';
  for (const i of m.roads) {
    if (!inView(i)) continue;
    const x = g.cx[i] * s + ox, y = g.cy[i] * s + oy;
    let any = false;
    for (const n of g.nb[i]) {
      if (roadSet.has(n) || D.cityAt.has(n)) {
        if (n < i && roadSet.has(n)) continue;
        c2.beginPath();
        c2.moveTo(x, y);
        c2.lineTo(g.cx[n] * s + ox, g.cy[n] * s + oy);
        c2.stroke();
        any = true;
      }
    }
    if (!any) { c2.beginPath(); c2.arc(x, y, s * 0.12, 0, Math.PI * 2); c2.fillStyle = 'rgba(214,180,120,.85)'; c2.fill(); }
  }
  // borders
  c2.lineWidth = Math.max(1.5, s * 0.09);
  for (const i of tiles) {
    const o = own[i];
    if (o === '.' || terr[i] === ' ') continue;
    const x = g.cx[i] * s + ox, y = g.cy[i] * s + oy;
    c2.strokeStyle = color(Number(o));
    for (const n of g.nb[i]) {
      if (own[n] === o) continue;
      const ang = Math.atan2(g.cy[n] - g.cy[i], g.cx[n] - g.cx[i]) * 180 / Math.PI;
      const k = Math.round(ang / 60);
      const a1 = (Math.PI / 180) * (60 * k - 30), a2 = (Math.PI / 180) * (60 * k + 30);
      const inset = 0.93;
      c2.beginPath();
      c2.moveTo(x + s * inset * Math.cos(a1), y + s * inset * Math.sin(a1));
      c2.lineTo(x + s * inset * Math.cos(a2), y + s * inset * Math.sin(a2));
      c2.stroke();
    }
  }
  // resources, buildings, ruins, lairs
  const emo = (txt, x, y, size, alpha = 1) => {
    c2.globalAlpha = alpha;
    c2.font = `${size}px ${EMOJI_FONT}`;
    c2.textAlign = 'center';
    c2.textBaseline = 'middle';
    c2.fillText(txt, x, y);
    c2.globalAlpha = 1;
  };
  const ruins = new Set(m.ruins);
  const lairs = new Set(m.lairs);
  if (s >= 10) {
    for (const i of tiles) {
      if (terr[i] === ' ' || D.cityAt.has(i)) continue;
      const x = g.cx[i] * s + ox, y = g.cy[i] * s + oy;
      const imp = m.imp[i];
      const res = m.res[i];
      if (imp) {
        if (imp === 'farm') {
          c2.save(); hexPath(c2, x, y, s * 0.82); c2.clip();
          c2.strokeStyle = 'rgba(240,210,110,.55)'; c2.lineWidth = s * 0.07;
          for (let k = -3; k <= 3; k++) { c2.beginPath(); c2.moveTo(x - s, y + k * s * 0.22); c2.lineTo(x + s, y + k * s * 0.22 - s * 0.3); c2.stroke(); }
          c2.restore();
        }
        emo(imp.startsWith('w:') ? (WONDER_ICON[imp.slice(2)] || '🏛️') : (IMP_ICON[imp] || '▪'), x, y, s * (imp.startsWith('w:') ? 0.95 : 0.62));
      } else if (res) {
        c2.beginPath();
        c2.arc(x, y, s * 0.36, 0, Math.PI * 2);
        c2.fillStyle = 'rgba(8,12,18,.38)';
        c2.fill();
        emo(RES_ICON[res], x, y + s * 0.02, s * 0.5);
      }
      if (ruins.has(i)) emo('🏺', x, y, s * 0.7);
      if (lairs.has(i) && !D.unitAt.has(i)) emo('🕳️', x, y, s * 0.6);
    }
  }
  // cities
  for (const c of m.cities) {
    if (!inView(c.t)) continue;
    const x = g.cx[c.t] * s + ox, y = g.cy[c.t] * s + oy;
    const hasUnit = D.unitAt.has(c.t);
    const cyy = hasUnit ? y - s * 0.32 : y - s * 0.05;
    const col = c.o >= 0 ? color(c.o) : c.crown ? '#ffd76b' : '#9aa3ad';
    c2.beginPath();
    c2.arc(x, cyy, s * (hasUnit ? 0.36 : 0.5), 0, Math.PI * 2);
    c2.fillStyle = 'rgba(10,14,20,.72)';
    c2.fill();
    c2.lineWidth = Math.max(1.5, s * (c.walls ? 0.12 : 0.07));
    c2.strokeStyle = col;
    c2.stroke();
    const icon = c.crown ? '🏯' : c.o < 0 ? '🛖' : c.lv >= 6 ? '🏰' : c.lv >= 4 ? '🏘️' : c.lv >= 2 ? '🏠' : '🛖';
    emo(icon, x, cyy, s * (hasUnit ? 0.42 : 0.62));
    if (c.cap) emo('👑', x + s * 0.36, cyy - s * 0.34, s * 0.32);
    if (s >= 16) {
      const label = `${c.n}${c.o >= 0 ? ` ${c.lv}` : ''}`;
      c2.font = `700 ${Math.max(9, s * 0.3)}px ui-sans-serif, system-ui, sans-serif`;
      c2.textAlign = 'center';
      c2.textBaseline = 'middle';
      const tw = c2.measureText(label).width + s * 0.3;
      const ly = y + s * 0.78;
      c2.fillStyle = 'rgba(8,11,17,.78)';
      roundRect(c2, x - tw / 2, ly - s * 0.21, tw, s * 0.42, s * 0.12);
      c2.fill();
      c2.fillStyle = col;
      c2.fillRect(x - tw / 2, ly + s * 0.17, tw, Math.max(1.5, s * 0.04));
      c2.fillStyle = '#eef2f7';
      c2.fillText(label, x, ly);
    }
  }
  // fog over explored-but-unseen tiles
  for (const i of tiles) {
    if (terr[i] === ' ' || vis[i] === '1') continue;
    const x = g.cx[i] * s + ox, y = g.cy[i] * s + oy;
    hexPath(c2, x, y, s * 1.01);
    c2.fillStyle = 'rgba(6,9,15,.5)';
    c2.fill();
  }
  // selection highlights
  const sel = D.sel;
  let can = null;
  if (sel?.kind === 'unit' && myTurn()) can = mine()?.can?.[sel.id] || null;
  if (can?.mv) {
    for (const t of can.mv) {
      if (!inView(t)) continue;
      const x = g.cx[t] * s + ox, y = g.cy[t] * s + oy;
      hexPath(c2, x, y, s * 0.86);
      c2.fillStyle = 'rgba(255,255,255,.17)';
      c2.fill();
      c2.strokeStyle = 'rgba(255,255,255,.45)';
      c2.lineWidth = 1.2;
      c2.stroke();
    }
  }
  if (sel) {
    const t = sel.kind === 'tile' ? sel.t : sel.kind === 'unit' ? m.units.find((u) => u.id === sel.id)?.t : m.cities.find((c) => c.id === sel.id)?.t;
    if (t != null && t >= 0) {
      const x = g.cx[t] * s + ox, y = g.cy[t] * s + oy;
      hexPath(c2, x, y, s * 0.95);
      c2.strokeStyle = '#ffd76b';
      c2.lineWidth = Math.max(2, s * 0.08);
      c2.stroke();
    }
  }
  // units
  const pulse = 0.5 + 0.5 * Math.sin(now / 220);
  const myCan = myTurn() ? mine()?.can || {} : null;
  for (const u of m.units) {
    const [ux, uy] = unitPos(u, now);
    const x = ux * s + ox, y = uy * s + oy;
    if (x < -s * 2 || y < -s * 2 || x > D.cw + s * 2 || y > D.ch + s * 2) continue;
    const onCity = D.cityAt.has(u.t);
    const yy = onCity ? y + s * 0.2 : y;
    const r = s * (onCity ? 0.36 : 0.42);
    const spec = uspec(u.k);
    const idle = myCan && u.o === m.me && !(myCan[u.id] && (myCan[u.id].mv || myCan[u.id].atk || myCan[u.id].cap));
    c2.globalAlpha = idle ? 0.62 : 1;
    if (u.emb) {
      c2.beginPath();
      c2.ellipse(x, yy + r * 0.55, r * 1.15, r * 0.45, 0, 0, Math.PI * 2);
      c2.fillStyle = '#6b4a2b';
      c2.fill();
    }
    c2.beginPath();
    c2.arc(x, yy, r, 0, Math.PI * 2);
    c2.fillStyle = u.o >= 0 ? color(u.o) : '#4a3b2a';
    c2.fill();
    c2.lineWidth = Math.max(1.2, s * 0.06);
    c2.strokeStyle = u.o >= 0 ? 'rgba(0,0,0,.55)' : '#c9853b';
    c2.stroke();
    if (sel?.kind === 'unit' && sel.id === u.id) {
      c2.beginPath();
      c2.arc(x, yy, r + s * 0.08 + pulse * s * 0.04, 0, Math.PI * 2);
      c2.strokeStyle = '#fff';
      c2.lineWidth = Math.max(1.5, s * 0.06);
      c2.stroke();
    }
    emo(spec.icon, x, yy + r * 0.04, r * 1.12);
    c2.globalAlpha = 1;
    // health
    const hw = r * 1.6, hh = Math.max(2, s * 0.08);
    const frac = Math.max(0, u.hp / u.mhp);
    c2.fillStyle = 'rgba(0,0,0,.65)';
    c2.fillRect(x - hw / 2, yy + r + 1, hw, hh);
    c2.fillStyle = frac > 0.6 ? '#5ee08a' : frac > 0.3 ? '#ffd166' : '#ff5c5c';
    c2.fillRect(x - hw / 2, yy + r + 1, hw * frac, hh);
    if (u.vet) emo('⭐'.repeat(u.vet), x + r * 0.85, yy - r * 0.85, s * 0.24);
    if (s >= 18 && u.o === m.me && myCan && myCan[u.id] && (myCan[u.id].mv || myCan[u.id].atk) && !D.skip.has(u.id)) {
      c2.beginPath();
      c2.arc(x + r * 0.8, yy + r * 0.7, s * 0.09, 0, Math.PI * 2);
      c2.fillStyle = '#ffd76b';
      c2.fill();
    }
  }
  // attack targets
  if (can?.atk) {
    for (const [t, , , kill] of can.atk) {
      const x = g.cx[t] * s + ox, y = g.cy[t] * s + oy;
      hexPath(c2, x, y, s * 0.92);
      c2.fillStyle = t === D.target ? 'rgba(255,50,50,.32)' : 'rgba(255,60,60,.16)';
      c2.fill();
      c2.beginPath();
      c2.arc(x, y, s * 0.6, 0, Math.PI * 2);
      c2.strokeStyle = t === D.target ? '#ff3b3b' : `rgba(255,80,80,${0.6 + pulse * 0.4})`;
      c2.lineWidth = Math.max(2.5, s * (t === D.target ? 0.15 : 0.11));
      c2.setLineDash(t === D.target ? [] : [s * 0.18, s * 0.12]);
      c2.stroke();
      c2.setLineDash([]);
      if (kill && s >= 14) emo('💀', x + s * 0.5, y - s * 0.5, s * 0.3);
    }
  }
  if (can?.cap) {
    const u = m.units.find((x) => x.id === sel.id);
    if (u) { const [x, y] = toScreen(u.t); emo('🏳️', x + s * 0.45, y - s * 0.6, s * 0.4); }
  }
  // effects
  for (const a of D.anims) {
    if (now < a.t0) continue;
    const p = Math.min(1, (now - a.t0) / a.dur);
    if (a.k === 'float') {
      const [x, y] = toScreen(a.tile);
      c2.globalAlpha = p < 0.8 ? 1 : (1 - p) / 0.2;
      c2.font = `800 ${Math.max(12, s * 0.45)}px ui-sans-serif, system-ui, ${EMOJI_FONT}`;
      c2.textAlign = 'center';
      c2.lineWidth = 3;
      c2.strokeStyle = 'rgba(0,0,0,.7)';
      c2.strokeText(a.text, x, y - s * 0.4 - p * s * 0.9);
      c2.fillStyle = a.col;
      c2.fillText(a.text, x, y - s * 0.4 - p * s * 0.9);
      c2.globalAlpha = 1;
    } else if (a.k === 'flash') {
      const [x, y] = toScreen(a.tile);
      hexPath(c2, x, y, s * (0.9 + p * 0.3));
      c2.fillStyle = `${a.col}${(0.45 * (1 - p)).toFixed(3)})`;
      c2.fill();
    }
  }
  drawMini();
}

function decorate(c2, t, x, y, s, i) {
  const h = hash(i);
  if (t === 'f') {
    c2.fillStyle = 'rgba(14,52,22,.75)';
    for (const [dx, dy] of [[-0.32, 0.12], [0.3, 0.2], [0.02, -0.25]]) {
      const tx = x + (dx + (h - 0.5) * 0.1) * s, ty = y + dy * s;
      c2.beginPath();
      c2.moveTo(tx, ty - s * 0.3);
      c2.lineTo(tx - s * 0.17, ty + s * 0.12);
      c2.lineTo(tx + s * 0.17, ty + s * 0.12);
      c2.closePath();
      c2.fill();
    }
  } else if (t === 'h') {
    c2.strokeStyle = 'rgba(60,55,25,.55)';
    c2.lineWidth = Math.max(1, s * 0.07);
    for (const dx of [-0.25, 0.22]) {
      c2.beginPath();
      c2.arc(x + dx * s, y + s * 0.2, s * 0.28, Math.PI * 1.1, Math.PI * 1.9);
      c2.stroke();
    }
  } else if (t === 'm') {
    c2.fillStyle = 'rgba(60,56,52,.9)';
    c2.beginPath();
    c2.moveTo(x - s * 0.55, y + s * 0.35);
    c2.lineTo(x - s * 0.08, y - s * 0.45);
    c2.lineTo(x + s * 0.18, y - s * 0.05);
    c2.lineTo(x + s * 0.3, y - s * 0.25);
    c2.lineTo(x + s * 0.6, y + s * 0.35);
    c2.closePath();
    c2.fill();
    c2.fillStyle = 'rgba(240,244,250,.9)';
    c2.beginPath();
    c2.moveTo(x - s * 0.22, y - s * 0.2);
    c2.lineTo(x - s * 0.08, y - s * 0.45);
    c2.lineTo(x + s * 0.05, y - s * 0.24);
    c2.closePath();
    c2.fill();
  } else if (t === 'w' || t === 'o') {
    c2.strokeStyle = t === 'w' ? 'rgba(170,215,255,.25)' : 'rgba(120,170,230,.15)';
    c2.lineWidth = Math.max(1, s * 0.05);
    c2.beginPath();
    const wy = y + (h - 0.5) * s * 0.5;
    c2.moveTo(x - s * 0.35, wy);
    c2.quadraticCurveTo(x - s * 0.17, wy - s * 0.12, x, wy);
    c2.quadraticCurveTo(x + s * 0.17, wy + s * 0.12, x + s * 0.35, wy);
    c2.stroke();
  }
}

function drawMini() {
  const mini = $('#sv-mini');
  const m = D.m;
  const g = D.geo;
  if (!mini || !g) return;
  const W = Math.min(170, Math.max(78, D.cw * 0.22));
  const k = W / g.ww;
  const H = g.hh * k;
  const dpr = D.dpr;
  if (mini.width !== Math.round(W * dpr)) { mini.width = Math.round(W * dpr); mini.height = Math.round(H * dpr); mini.style.width = `${W}px`; mini.style.height = `${H}px`; }
  const c2 = mini.getContext('2d');
  c2.setTransform(dpr, 0, 0, dpr, 0, 0);
  c2.fillStyle = '#05080d';
  c2.fillRect(0, 0, W, H);
  const r = Math.max(1, k * 1.05);
  for (let i = 0; i < g.n; i++) {
    const t = m.terrain[i];
    if (t === ' ') continue;
    const o = m.own[i];
    c2.fillStyle = o !== '.' ? color(Number(o)) : (t === 'o' || t === 'w') ? TERRAIN[t] : shade(TERRAIN[t], -0.15);
    c2.fillRect(g.cx[i] * k - r, g.cy[i] * k - r, r * 2, r * 2);
  }
  for (const c of m.cities) {
    c2.fillStyle = c.o >= 0 ? '#fff' : '#bbb';
    c2.fillRect(g.cx[c.t] * k - r * 1.2, g.cy[c.t] * k - r * 1.2, r * 2.4, r * 2.4);
  }
  const c = D.cam;
  c2.strokeStyle = '#ffd76b';
  c2.lineWidth = 1;
  c2.strokeRect(-c.x / c.s * k, -c.y / c.s * k, D.cw / c.s * k, D.ch / c.s * k);
}

function roundRect(c2, x, y, w, h, r) {
  c2.beginPath();
  c2.moveTo(x + r, y);
  c2.arcTo(x + w, y, x + w, y + h, r);
  c2.arcTo(x + w, y + h, x, y + h, r);
  c2.arcTo(x, y + h, x, y, r);
  c2.arcTo(x, y, x + w, y, r);
  c2.closePath();
}

function shade(hex, amt) {
  const n = parseInt(hex.slice(1), 16);
  const f = (v) => Math.max(0, Math.min(255, Math.round(v + 255 * amt)));
  return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`;
}

function hexA(hex, a) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
}

// ===================================================================== input: map
// Canvas-local coordinates (offsetX/Y is unreliable across browsers and synthetic events).
function local(e) {
  const r = $('#sv-canvas').getBoundingClientRect();
  return [e.clientX - r.left, e.clientY - r.top];
}

function onDown(e) {
  if (!D?.m) return;
  const cv = e.currentTarget;
  try { cv.setPointerCapture(e.pointerId); } catch { /* synthetic or already-released pointer */ }
  const [x, y] = local(e);
  D.ptr.set(e.pointerId, { x, y, x0: x, y0: y, moved: false });
  if (D.ptr.size === 2) {
    const [a, b] = [...D.ptr.values()];
    D.pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), s: D.cam.s };
  }
}

function onMove(e) {
  if (!D?.m) return;
  const p = D.ptr.get(e.pointerId);
  const [lx, ly] = local(e);
  if (!p) {
    if (e.pointerType === 'mouse') D.hover = pickTile(lx, ly);
    return;
  }
  const dx = lx - p.x, dy = ly - p.y;
  p.x = lx;
  p.y = ly;
  if (Math.hypot(p.x - p.x0, p.y - p.y0) > 6) p.moved = true;
  if (D.ptr.size === 2 && D.pinch) {
    const [a, b] = [...D.ptr.values()];
    const d = Math.hypot(a.x - b.x, a.y - b.y);
    const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    const target = Math.max(9, Math.min(80, D.pinch.s * d / Math.max(1, D.pinch.d)));
    zoomAt(target / D.cam.s, mx, my);
    for (const q of D.ptr.values()) q.moved = true;
    return;
  }
  if (p.moved) {
    D.cam.x += dx;
    D.cam.y += dy;
    clampCam();
    draw();
  }
}

function onUp(e) {
  if (!D?.m) return;
  const p = D.ptr.get(e.pointerId);
  D.ptr.delete(e.pointerId);
  if (D.ptr.size < 2) D.pinch = null;
  if (!p || p.moved || D.ptr.size) return;
  const [lx, ly] = local(e);
  tapTile(pickTile(lx, ly));
}

function onWheel(e) {
  if (!D?.m) return;
  e.preventDefault();
  const f = Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0015));
  const [lx, ly] = local(e);
  zoomAt(f, lx, ly);
}

function onMini(e) {
  if (!D?.m || !D.geo) return;
  const mini = e.currentTarget;
  const r = mini.getBoundingClientRect();
  const k = r.width / D.geo.ww;
  const wx = (e.clientX - r.left) / k, wy = (e.clientY - r.top) / k;
  D.cam.x = D.cw / 2 - wx * D.cam.s;
  D.cam.y = D.ch / 2 - wy * D.cam.s;
  clampCam();
  draw();
  e.preventDefault();
}

function tapTile(t) {
  const m = D.m;
  if (t < 0 || !m) return;
  const sel = D.sel;
  const turn = myTurn();
  const can = sel?.kind === 'unit' && turn ? mine()?.can?.[sel.id] : null;
  // attack (two taps: preview, then confirm)
  if (can?.atk && can.atk.some((a) => a[0] === t)) {
    if (D.target === t) { doAttack(); return; }
    D.target = t;
    D.tab = 'sel';
    render(D.st);
    return;
  }
  D.target = null;
  // move
  if (can?.mv && can.mv.includes(t)) {
    send('move', { unit: sel.id, to: t });
    return;
  }
  const u = D.unitAt.get(t);
  const c = D.cityAt.get(t);
  if (sel?.kind === 'unit' && u && sel.id === u.id) {
    D.sel = c ? { kind: 'city', id: c.id } : { kind: 'tile', t };
  } else if (sel?.kind === 'city' && c && sel.id === c.id) {
    D.sel = { kind: 'tile', t };
  } else if (u && (u.o === m.me || !c)) {
    D.sel = { kind: 'unit', id: u.id };
  } else if (c) {
    D.sel = { kind: 'city', id: c.id };
  } else if (u) {
    D.sel = { kind: 'unit', id: u.id };
  } else {
    D.sel = { kind: 'tile', t };
  }
  D.tab = 'sel';
  render(D.st);
}

function doAttack() {
  if (D.sel?.kind !== 'unit' || D.target == null) return;
  send('attack', { unit: D.sel.id, to: D.target });
  D.target = null;
}

function nextUnit() {
  const list = readyUnits();
  if (!list.length) { ctx.toast('Every unit has moved'); return; }
  const cur = D.sel?.kind === 'unit' ? list.findIndex((u) => u.id === D.sel.id) : -1;
  const u = list[(cur + 1) % list.length];
  D.sel = { kind: 'unit', id: u.id };
  D.target = null;
  D.tab = 'sel';
  centerOn(u.t, false);
  render(D.st);
}

function endTurn() {
  const left = readyUnits().length;
  const now = Date.now();
  if (left && now - D.endArm > 3500) {
    D.endArm = now;
    ctx.toast(`${plural(left, 'unit')} can still act — press End turn again to finish`);
    return;
  }
  D.endArm = 0;
  D.sel = null;
  D.target = null;
  send('endturn');
}

// ===================================================================== input: buttons & keys
export function onClick(t) {
  if (!D) return false;
  const g = t.dataset.g;
  const m = D.m;
  switch (g) {
    case 'tribe': ctx.send({ t: 'tribe', tribe: t.dataset.k }); return true;
    case 'team': ctx.send({ t: 'team', team: Number(t.dataset.k) }); return true;
    case 'tab': D.tab = t.dataset.k; render(D.st); return true;
    case 'zin': zoomAt(1.25, D.cw / 2, D.ch / 2); return true;
    case 'zout': zoomAt(0.8, D.cw / 2, D.ch / 2); return true;
    case 'home': {
      const home = m?.cities.find((c) => c.o === m.me && c.cap) || m?.cities.find((c) => c.o === m.me);
      if (home) centerOn(home.t);
      return true;
    }
    case 'next': nextUnit(); return true;
    case 'endturn': endTurn(); return true;
    case 'attack': doAttack(); return true;
    case 'capture': send('capture', { unit: D.sel.id }); return true;
    case 'pillage': send('pillage', { unit: D.sel.id }); return true;
    case 'mend': send('mend', { unit: D.sel.id }); return true;
    case 'promote': send('promote', { unit: D.sel.id, kind: t.dataset.k }); return true;
    case 'skip': D.skip.add(D.sel.id); nextUnit(); return true;
    case 'disband': if (confirm('Disband this unit? It\'s gone for good.')) send('disband', { unit: D.sel.id }); return true;
    case 'train': send('train', { city: t.dataset.c, kind: t.dataset.k }); return true;
    case 'feast': send('feast', { city: t.dataset.c }); return true;
    case 'perk': send('choose', { city: t.dataset.c, perk: t.dataset.k }); return true;
    case 'build': send('build', { tile: Number(t.dataset.t), kind: t.dataset.k }); return true;
    case 'tech': D.techSel = t.dataset.k; render(D.st); return true;
    case 'research': send('research', { tech: t.dataset.k }); return true;
    case 'goto': {
      const tile = Number(t.dataset.t);
      centerOn(tile, false);
      D.sel = t.dataset.c ? { kind: 'city', id: t.dataset.c } : { kind: 'tile', t: tile };
      render(D.st);
      return true;
    }
    case 'war': if (confirm('Declare war? Fighting starts at the start of next round, and everyone will know.')) ctx.send({ t: 'war', target: t.dataset.id }); return true;
    case 'propose': ctx.send({ t: 'propose', target: t.dataset.id, kind: t.dataset.k }); return true;
    case 'respond': ctx.send({ t: 'respond', offer: Number(t.dataset.o), accept: t.dataset.yes === '1' }); return true;
    case 'unally': if (confirm('End the alliance? You\'ll be at peace from next round.')) ctx.send({ t: 'unally', target: t.dataset.id }); return true;
    case 'reset-scores': if (confirm('Reset everyone\'s wins to zero?')) ctx.send({ t: 'reset' }); return true;
    case 'save': ctx.send({ t: 'save' }); return true;
    case 'claim': ctx.send({ t: 'claim', tribe: t.dataset.k || null }); return true;
    case 'dropsave': if (confirm('Put the saved game away? You can load the file again any time.')) ctx.send({ t: 'dropsave' }); return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.typing || !D?.m) return false;
  const k = e.key;
  if (k === 'Escape') { D.sel = null; D.target = null; render(D.st); return true; }
  if (k === '+' || k === '=') { zoomAt(1.2, D.cw / 2, D.ch / 2); return true; }
  if (k === '-' || k === '_') { zoomAt(1 / 1.2, D.cw / 2, D.ch / 2); return true; }
  const pan = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] }[k];
  if (pan) { D.cam.x += pan[0]; D.cam.y += pan[1]; clampCam(); draw(); e.preventDefault?.(); return true; }
  if (!myTurn()) return false;
  const low = k.toLowerCase();
  if (low === 'n' || k === ' ') { nextUnit(); e.preventDefault?.(); return true; }
  if (low === 'e') { endTurn(); return true; }
  if (k === 'Enter' && D.target != null) { doAttack(); return true; }
  return false;
}

// ===================================================================== drawer & modal hooks
export function playerRow(p, st) {
  const m = live(st);
  const row = m?.players.find((x) => x.id === p.id);
  const t = row && RULES ? RULES.tribes[row.tribe] : p.tribe && RULES ? RULES.tribes[p.tribe] : null;
  const status = row ? [`${t ? t.emblem + ' ' + t.name : ''}`, row.alive ? `score ${row.score}` : 'fallen'] : [t ? `${t.emblem} ${t.name}` : 'random tribe'];
  return { status, nums: `<div class="zero">${plural(p.wins || 0, 'win')}</div>` };
}

export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${plural(r.wins || 0, 'win')}</div>` };
}

export function hostButtons(st) {
  const live = st.match && st.room.status === 'playing' && st.match.phase === 'play';
  return matchHostButtons(st) + (live ? '<button class="btn small" data-g="save">💾 Save game</button>' : '');
}

export function overModal(st) {
  const m = st.match;
  if (!m || m.phase !== 'over' || !RULES) return null;
  const won = m.winners.includes(m.me);
  const names = m.winners.map((s) => m.players[s]?.name).filter(Boolean);
  const titleText = !names.length ? 'The age ends' : won ? 'You are Sovereign!' : `${names.join(' & ')} ${names.length > 1 ? 'rule' : 'rules'} the world`;
  const rows = [...m.players].sort((a, b) => (m.winners.includes(b.seat) - m.winners.includes(a.seat)) || b.score - a.score).map((p, i) => {
    const t = RULES.tribes[p.tribe];
    return `<tr class="${m.winners.includes(p.seat) ? 'first' : ''}"><td>${['🥇', '🥈', '🥉'][i] || `#${i + 1}`} ${t.emblem} ${esc(p.name)}${p.seat === m.me ? ' <small>(you)</small>' : ''}</td><td>${p.alive ? p.cities : '💀'}</td><td>${p.techs}</td><td>${p.score}</td></tr>`;
  }).join('');
  return {
    key: `${st.room.code}-sovereign-${st.room.game_no}`,
    html: `<div class="trophy">${won ? '👑' : '🏳️'}</div><h2>${esc(titleText)}</h2><p class="sub">${esc(m.end_reason || '')} · round ${m.round_no}</p>
      <table class="standings"><thead><tr><th>Tribe</th><th>Cities</th><th>Techs</th><th>Score</th></tr></thead><tbody>${rows}</tbody></table>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return live(st) && st.room.status === 'playing' ? 'Leave the game? An AI will take over your tribe.' : 'Leave the room?';
}
