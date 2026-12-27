// Colossus: farms, walking machines and one fallen giant.
// The map is SVG and always works; js/three/colossus.js builds the 3D country underneath.
// The server sends everything that's legal, so nothing here second-guesses the rules.
import { $, clamp, esc, setHTML } from '../util.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { plural, winsText } from '../match.js';
import * as R from '../colossus/data.js';
import { BOX, IDS, PLACE, S, STREAMS, at, hexPath, kindOf, nameOf as land, seeded, standing } from '../colossus/map.js';
import { COLOUR, I, PALE, beast, beastPath, scene } from '../colossus/art.js';

const KIND = { field: 'Fields', hills: 'Hills', woods: 'Woods', bog: 'Bog', village: 'Village', lake: 'Lake', heart: 'The Colossus' };
const TOP = {
  march: ['March', 'Move your leader, workers and war machines, or stay put and earn.'], drill: ['Drill', 'Pay $1 for might or combat cards.'],
  barter: ['Barter', 'Pay $1 for two goods, or for favour.'], work: ['Work', 'Everyone on a territory gathers what it yields.'],
};
const BOTTOM = { refit: 'Refit', raise: 'Raise', build: 'Build', enlist: 'Enlist' };
const DOES = { refit: 'Move a cog: one top action gets better, one bottom action gets cheaper', raise: 'Put down a walker, and learn what it teaches', build: 'Put up a building', enlist: 'Take on a recruit: a gift now, a reward for good' };
const COG = {
  march: ['March', 'move 3 units instead of 2'], wages: ['Wages', 'earn $2 instead of $1'], might: ['Might', 'drill for 3 might instead of 2'],
  cards: ['Cards', 'drill for 2 cards instead of 1'], favour: ['Favour', 'barter for 2 favour instead of 1'], work: ['Work', 'work 3 territories instead of 2'],
};
const COGS_ON = { march: ['march', 'wages'], drill: ['might', 'cards'], barter: ['favour'], work: ['work'] };
const BLUE = 4;
const cap = (s) => s[0].toUpperCase() + s.slice(1);

export const meta = {
  id: 'colossus',
  title: 'Colossus',
  icon: '🦿',
  blurb: 'Six rival nations, one broken valley, and a fallen war machine in the middle of it. Farm, trade, raise war machines of your own and hold what you take. A big, deep strategy game about building an engine out of four columns. Friends, robots, or both.',
  players: '1–6 players + robots',
  get minPlayers() { return D?.st?.room.settings.robots ? 1 : 2; },
  startLabel: 'Set out',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Changes apply from the next game (the turn timer right away).',
  fields: [
    { key: 'robots', label: 'Robots', type: 'select', def: 0, options: [0, 1, 2, 3, 4, 5].map((n) => [n, n ? plural(n, 'robot') : 'None']) },
    { key: 'skill', label: 'Robot skill', type: 'select', def: 1, options: [[0, 'Gentle'], [1, 'Fair'], [2, 'Sharp']] },
    { key: 'turn_seconds', label: 'Time per move', type: 'select', def: 120, options: [[60, '1 min'], [120, '2 min'], [240, '4 min'], [0, 'No limit']] },
    { key: 'rounds', label: 'Game length', type: 'select', def: 0, options: [[0, 'Until a sixth star (the real thing)'], [12, 'At most 12 rounds'], [18, 'At most 18 rounds'], [25, 'At most 25 rounds']] },
  ],
  validate() { return null; },
};

const ROOT_HTML = `
  <div class="co-wrap">
    <div class="co-peoples" id="co-peoples"></div>
    <div class="co-main">
      <div class="co-map" id="co-map">
        <svg class="co-svg" id="co-svg"></svg>
        <div class="co-zoom">
          <button class="icon-btn" data-g="zoom" data-d="1" title="Zoom in" aria-label="Zoom in">+</button>
          <button class="icon-btn" data-g="zoom" data-d="-1" title="Zoom out" aria-label="Zoom out">−</button>
        </div>
        <button class="btn small co-matbtn" data-g="mat">My board</button>
        <div class="co-battle hidden" id="co-battle"></div>
        <div class="co-tray hidden" id="co-tray"></div>
        <div class="co-mid hidden" id="co-mid"></div>
      </div>
      <aside class="co-mat" id="co-mat"></aside>
    </div>
    <input type="file" id="co-file" accept=".json,application/json" hidden>
  </div>`;
const DOCK_HTML = `
  <div class="dock-inner co-dock">
    <div class="dock-status" id="co-status"></div>
    <div class="co-cols" id="co-cols"></div>
    <div class="actions" id="co-actions"></div>
  </div>`;

let ctx = null;
let D = null;
const fresh = () => ({ col: null, act: null, sel: null, unit: null, load: {}, riders: [], sites: null, hands: null, at: null, goods: [], cog: null, onto: null, pick: null, gift: null, pay: null, might: 0, cards: [], option: null, sure: null, info: null });

export function mount(c) {
  ctx = c;
  D = { st: null, view: null, pointers: new Map(), key: '', peek: null, mat: false, battle: null, slide: null, rise: null, ...fresh() };
  c.root.innerHTML = ROOT_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = '<span class="pill" id="co-pill"></span><span class="pill subtle" id="co-pill2"></span>';
  buildMap();
  const map = $('#co-map');
  map.addEventListener('pointerdown', onDown);
  map.addEventListener('pointermove', onMove);
  for (const e of ['pointerup', 'pointercancel', 'pointerleave']) map.addEventListener(e, onUp);
  map.addEventListener('wheel', onWheel, { passive: false });
  $('#co-file').addEventListener('change', (e) => onFile(e.target));
  D.fx = open3D(map, 'colossus', {});
  D.size = new ResizeObserver(() => layout());
  D.size.observe(map);
}

export function unmount() {
  clearTimeout(D?.battleT);
  clearTimeout(D?.riseT);
  cancelAnimationFrame(D?.raf);
  D?.size.disconnect();
  D?.fx.close();
  D = null;
  ctx = null;
}

// ===================================================================== helpers
const live = (st = D.st) => (st?.match && st.room.status !== 'lobby' ? st.match : null);
const row = (pid, st = D.st) => st.match?.players.find((p) => p.id === pid);
const mine = (st = D.st) => row(st.me, st);
const total = (o) => Object.values(o || {}).reduce((a, b) => a + b, 0);
const better = (p, cog) => !p.cogs.includes(cog);
const column = (p, i) => {
  const [bottom, cost, slots, coins] = R.BOARDS[p.board].columns[R.TOPS[i]];
  return { top: R.TOPS[i], bottom, full: cost, cost: cost - p.taken[bottom], slots, coins, good: R.COST_IN[bottom] };
};
const amounts = (p) => ({ march: 2 + better(p, 'march'), wages: 1 + better(p, 'wages'), might: 2 + better(p, 'might'), cards: 1 + better(p, 'cards'), favour: 1 + better(p, 'favour'), work: 2 + better(p, 'work') });
const colOf = (p, bottom) => R.TOPS.findIndex((t) => R.BOARDS[p.board].columns[t][0] === bottom);
const who = (pid) => D.st.room.robots?.[pid] || ctx.nameOf(pid, D.st);
const folk = (p) => R.PEOPLES[p.people];
const hue = (pid) => COLOUR[row(pid)?.people] || '#8d8378';
const isMe = (pid) => pid === D.st.me;
const talentText = (people, i) => {
  const k = R.TALENTS[people][i];
  if (k === 'ford') { const [a, b] = R.PEOPLES[people].ford; return [R.FORD[0], R.FORD[1].replace('{0}', KIND[a].toLowerCase()).replace('{1}', b === 'village' ? 'villages' : KIND[b].toLowerCase()).replace('village and', 'villages and')]; }
  return k === 'stride' ? R.STRIDE : R.PEOPLES[people].talents[k];
};
const unitsAt = (p, h) => Object.keys(p.units).filter((u) => p.units[u] === h);
const occupants = (h, m = live()) => m.players.map((p) => [p, unitsAt(p, h)]).filter(([, u]) => u.length);
const fighters = (us) => us.filter((u) => u[0] !== 'W');
const unitName = (p, u) => (u === 'L' ? folk(p).leader : u[0] === 'M' ? `${folk(p).walker} (${talentText(p.people, +u[1])[0]})` : 'Worker');
/** {"coins": 2, "favour": 1} as little icons with numbers. */
const bag = (d, sep = '') => Object.entries(d).filter(([, n]) => n).map(([k, n]) => `<span class="co-x" title="${esc(wordFor(k, n))}">${I[k] || ''}<b>${R.BOTTOMS.includes(k) ? `free ${BOTTOM[k]}` : n}</b></span>`).join(sep);
const wordFor = (k, n) => (k === 'coins' ? `$${n}` : k === 'cards' ? plural(n, 'combat card') : k === 'workers' ? plural(n, 'worker') : k === 'any' ? `${plural(n, 'good')} of your choice` : R.BOTTOMS.includes(k) ? `a free ${BOTTOM[k]}` : `${n} ${k}`);
const kindTag = (h) => `${I[R.YIELDS[kindOf(h)] === 'worker' ? 'workers' : R.YIELDS[kindOf(h)]] || ''}`;

function send(t, extra = {}) {
  const m = D.st.match;
  const now = performance.now();
  if (D.sent?.seq === m?.seq && now - D.sent.at < 1500) return false; // a double click: the first one is on its way
  D.sent = { seq: m?.seq, at: now };
  return ctx.send({ t, seq: m?.seq, round: m?.round, ...extra });
}
export const seatEl = (pid) => document.querySelector(`.co-people[data-p="${pid}"]`);
export function title(st) {
  const l = st.legal;
  return l ? (l.kind === 'battle' ? '● Battle!' : '● Your turn') : null;
}

// ===================================================================== the map
const TREE = (x, y, s) => `<path d="M${x} ${y - 13 * s}l${6 * s} ${13 * s}h${-12 * s}z"/>`;
const SCENERY = { // for the flat map only: quiet marks round the edge of a hex
  woods: (r) => Array.from({ length: 6 }, (_, i) => { const a = -2.9 + i * 0.52; return TREE(Math.cos(a) * 41 + r() * 4, Math.sin(a) * 34 + 6 + r() * 4, 0.9 + r() * 0.4); }).join(''),
  hills: () => '<path d="M-44-14l13-20 11 14 8-10 15 20zM12-20l11-17 16 21-4 4z"/>',
  field: () => '<path class="l" d="M-36-26l24-14M-38-16L4-40M22-40l18 11M14-32l24 14"/>',
  bog: () => '<path class="l" d="M-38-18h18M-28-28h22M10-32h22M22-22h16M-8-39h16"/>',
  village: () => '<path d="M-42-12v-12l8-7 8 7v12zM-20-24v-11l8-7 8 7v11zM12-26v-11l8-7 8 7v11zM30-12v-10l7-6 6 6v10z"/>',
  lake: () => '<path class="l" d="M-30-12c6-6 10 6 16 0s10 6 16 0M0 10c6-6 10 6 16 0s10 6 16 0M-26 26c6-6 10 6 16 0"/>',
  heart: () => '',
};
const GIANT = '<g class="giant"><path d="M-40 26c-4-34 14-62 42-62 24 0 38 22 38 44 0 10-2 14-6 18z" fill="#7b5a41"/><path d="M-30 22c-2-26 8-48 28-54-10 14-14 34-12 54z" fill="#9b7450"/><circle cx="14" cy="-6" r="7" fill="#e9b45a"/><path d="M-46 28l-8-34 9-3 6 20 2-26 9 0 1 30z" fill="#6b4c37"/><path d="M-52 29h98" stroke="#4d3829" stroke-width="7" stroke-linecap="round"/></g>';

function buildMap() {
  const river = STREAMS.map((s) => `M${s.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join('L')}`).join('');
  $('#co-svg').innerHTML = `<g id="co-world">
    <g class="co-ground">${IDS.map((h) => `<g transform="translate(${at(h)})"><path class="${kindOf(h)}" d="${hexPath([0, 0], S)}"/><g class="art ${kindOf(h)}">${h === R.HEART ? GIANT : SCENERY[kindOf(h)](seeded(h))}</g></g>`).join('')}</g>
    <path class="co-river" d="${river}"/><path class="co-river in" d="${river}"/>
    <g class="co-stations">${R.STATIONS.map((h) => { const [x, y] = at(h); return `<g transform="translate(${x} ${y - 38})"><title>Railway station: move to any other station</title><path d="M-13 9V0a13 11 0 0 1 26 0v9h-6V1a7 6.5 0 0 0-14 0v8z"/><path class="t" d="M-5 6h10M-6 11h12"/></g>`; }).join('')}</g>
    <g id="co-owned"></g>
    <g id="co-homes"></g>
    <g class="co-hits">${[...IDS, ...Object.keys(R.HOMES)].map((h) => `<path id="co-h-${h}" data-g="hex" data-h="${h}" d="${R.HOMES[h] ? hexPath(at(h), S * 0.86) : hexPath(at(h), S - 1)}"><title>${esc(land(h))}</title></path>`).join('')}</g>
    <g id="co-things"></g>
    <g id="co-over"></g>
  </g>`;
}

const host = () => { const el = $('#co-map'); return { w: el.clientWidth, h: el.clientHeight }; };
const fitK = () => { const { w, h } = host(); return Math.min((w - 12) / BOX.w, (h - 12) / BOX.h); };
function settle(v) { // keep the map on screen
  const { w, h } = host();
  const [mw, mh] = [BOX.w * v.k, BOX.h * v.k];
  v.x = mw <= w ? (w - mw) / 2 : clamp(v.x, w - mw - 30, 30);
  v.y = mh <= h ? (h - mh) / 2 : clamp(v.y, h - mh - 30, 30);
  return v;
}
function firstView() {
  const { w, h } = host();
  const fit = fitK();
  const k = fit >= 0.42 ? fit : 0.5; // on a phone, start closer and let them drag
  const m = live();
  const me = m && mine();
  const [x, y] = k > fit && me ? at(folk(me).home).map((v) => v * 0.55) : [0, 0];
  return settle({ k, x: w / 2 - (x - BOX.x) * k, y: h / 2 - (y - BOX.y) * k });
}
function applyView() {
  const v = D.view;
  if (!v) return;
  $('#co-world').setAttribute('transform', `translate(${v.x - BOX.x * v.k} ${v.y - BOX.y * v.k}) scale(${v.k})`);
  $('#co-map').classList.toggle('near', v.k >= 0.85);
  syncFx();
}
function zoomAt(k, px, py) {
  const v = D.view;
  const to = clamp(k, fitK(), 2.6);
  const f = to / v.k;
  D.view = settle({ k: to, x: px - (px - v.x) * f, y: py - (py - v.y) * f });
  D.moved = true;
  applyView();
}
/** Bring a hex into view if it's off screen (phones). */
function show(h) {
  const v = D.view;
  if (!v || !h || !at(h) || v.k <= D.fit * 1.01 || D.pointers.size) return;
  const { w, h: hh } = host();
  const [x, y] = at(h);
  const sx = v.x + (x - BOX.x) * v.k;
  const sy = v.y + (y - BOX.y) * v.k;
  if (sx > 40 && sx < w - 40 && sy > 40 && sy < hh * 0.62) return;
  const goal = settle({ k: v.k, x: w / 2 - (x - BOX.x) * v.k, y: hh * 0.4 - (y - BOX.y) * v.k });
  const from = { ...v };
  const t0 = performance.now();
  D.moved = true;
  cancelAnimationFrame(D.raf);
  const step = (now) => {
    if (!D) return;
    const t = Math.min(1, (now - t0) / 340);
    const e = 1 - (1 - t) ** 3;
    D.view = { k: v.k, x: from.x + (goal.x - from.x) * e, y: from.y + (goal.y - from.y) * e };
    applyView();
    if (t < 1) D.raf = requestAnimationFrame(step);
  };
  D.raf = requestAnimationFrame(step);
}

const spot = (e) => { const b = $('#co-map').getBoundingClientRect(); return { x: e.clientX - b.left, y: e.clientY - b.top }; };
const INSIDE = '.co-tray, .co-zoom, .co-mid, .co-matbtn, .co-battle';
function onDown(e) {
  if (e.target.closest(INSIDE)) return;
  D.pointers.set(e.pointerId, spot(e));
  if (D.pointers.size === 1) { D.dragged = false; D.grab = { ...spot(e), view: { ...D.view } }; }
  if (D.pointers.size === 2) {
    const [a, b] = [...D.pointers.values()];
    D.pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, k: D.view.k };
    D.dragged = true;
  }
}
function onMove(e) {
  if (!D.pointers.has(e.pointerId)) return;
  D.pointers.set(e.pointerId, spot(e));
  if (D.pointers.size === 2 && D.pinch) {
    const [a, b] = [...D.pointers.values()];
    zoomAt(D.pinch.k * Math.hypot(a.x - b.x, a.y - b.y) / D.pinch.d, (a.x + b.x) / 2, (a.y + b.y) / 2);
    return;
  }
  const q = spot(e);
  const [dx, dy] = [q.x - D.grab.x, q.y - D.grab.y];
  if (!D.dragged && Math.hypot(dx, dy) < 8) return;
  D.dragged = true;
  cancelAnimationFrame(D.raf);
  D.moved = true;
  D.view = settle({ k: D.grab.view.k, x: D.grab.view.x + dx, y: D.grab.view.y + dy });
  applyView();
}
function onUp(e) {
  D.pointers.delete(e.pointerId);
  if (D.pointers.size < 2) D.pinch = null;
  if (D.pointers.size === 1) D.grab = { ...[...D.pointers.values()][0], view: { ...D.view } };
}
function onWheel(e) {
  if (e.target.closest('.co-tray, .co-mid')) return;
  e.preventDefault();
  const q = spot(e);
  zoomAt(D.view.k * Math.exp(-clamp(e.deltaY, -60, 60) * 0.006), q.x, q.y);
}

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  const pm = prev && live(prev);
  if (!m) { Object.assign(D, fresh(), { battle: null, peek: null, key: '' }); return; }
  const key = `${st.room.game_no}|${m.round}|${m.phase}|${st.legal ? 1 : 0}|${m.battle?.n || 0}|${m.gift || ''}`;
  if (key !== D.key) {
    Object.assign(D, fresh());
    D.key = key;
    if (!st.legal) D.mat = false;
  } else Object.assign(D, { sure: null });
  const l = st.legal;
  if (m.phase === 'top' && l && l.march) { // carry on with the unit that still has strides left, holding what it held
    const u = l.march.steps > 0 && l.moves[l.march.unit] ? l.march.unit : null;
    D.unit = u;
    D.sel = u ? mine(st).units[u] : null;
    const last = m.last_move;
    D.load = u && last?.unit === u ? { ...last.goods } : {};
    D.riders = u && last?.unit === u ? [...last.riders] : [];
  } else if (D.unit && !l?.moves?.[D.unit]) { D.unit = D.sel = null; D.load = {}; D.riders = []; }

  D.slide = D.rise = null;
  if (!pm) { D.seen = { battle: m.result?.n || 0 }; D.battle = null; return; }
  const lm = m.last_move;
  if (lm && lm.n !== pm.last_move?.n) {
    const [[x0, y0], [x1, y1]] = [at(lm.from), at(lm.to)];
    D.slide = { pid: lm.pid, units: [lm.unit, ...lm.riders], dx: x0 - x1, dy: y0 - y1 };
    sfx.clack();
    if (lm.pid !== st.me) show(lm.to);
  }
  if (m.last_yield && m.last_yield.n !== pm.last_yield?.n) {
    D.rise = m.last_yield.at;
    sfx.gain();
    if (m.last_yield.pid !== st.me) show(Object.keys(D.rise)[0]);
  }
  if (m.result && m.result.n !== D.seen?.battle) {
    D.seen = { battle: m.result.n };
    D.battle = m.result;
    clearTimeout(D.battleT);
    D.battleT = setTimeout(() => { if (D) { D.battle = null; renderBattle(D.st); } }, 6500);
    sfx.rattle();
    const inIt = [m.result.att, m.result.def].includes(st.me);
    setTimeout(() => (!inIt ? sfx.slam() : m.result.winner === st.me ? sfx.gain() : sfx.fold()), 350);
  }
  const stars = (x) => x.players.reduce((n, p) => n + p.stars.length, 0);
  if (stars(m) > stars(pm)) sfx.allin();
  if ((m.hand?.length || 0) > (pm.hand?.length || 0)) sfx.card();
  if (m.phase === 'over' && pm.phase !== 'over') (m.winner === st.me ? sfx.win : sfx.gavel)();
  if (st.legal && (!prev.legal || (st.legal.kind === 'battle' && prev.legal.kind !== 'battle'))) {
    ctx.yourTurn();
    if (st.legal.kind === 'battle') show(m.battle.at);
  }
}

export function onEvent(e) {
  if (e.type === 'save') downloadSave(e.file, e.name);
}
export function onError() { D.sent = null; }
export function onLook() { if (D?.st) render(D.st); }

// What you are in the middle of choosing: one of the four bottom actions, or null.
function doing(st = D.st) {
  const m = live(st);
  const l = st.legal;
  if (!m || !l) return null;
  if (m.phase === 'gift') return m.gift;
  if (m.phase === 'bottom') return l.ready ? column(mine(st), m.col).bottom : null;
  return m.phase === 'pick' ? D.act : null;
}
const spent = (p, act) => (act === 'refit' ? !p.cogs.length : act === 'raise' ? !['M0', 'M1', 'M2', 'M3'].some((u) => !p.units[u]) : act === 'build' ? !kindsLeft(p).length : p.recruits.length === 4);
const kindsLeft = (p) => Object.keys(R.BUILDINGS).filter((k) => !Object.values(live().buildings).some(([o, b]) => o === p.id && b === k));

// ===================================================================== render
export function render(st) {
  D.st = st;
  if (!D.view) layout();
  const m = live(st);
  $('#co-pill').textContent = m ? `Round ${m.round_no}${m.rounds ? ` of ${m.rounds}` : ''}` : 'Colossus';
  $('#co-pill2').textContent = m ? R.SURVEYS[m.survey][0] : `${plural(st.players.length + Math.min(st.room.settings.robots, 6 - st.players.length), 'player')}`;
  $('#co-pill2').title = m ? `${R.SURVEYS[m.survey][1]} earn money at the end` : '';
  renderPeoples(st);
  renderMap(st);
  renderBattle(st);
  renderMat(st);
  renderTray(st);
  renderMid(st);
  renderDock(st);
}
const repaint = () => render(D.st);

const pips = (p) => `<span class="co-stars" title="${esc(p.stars.map((s) => R.STARS[s]).join(', ') || 'No stars yet')}">${Array.from({ length: R.MAX.stars }, (_, i) => `<i class="${i < p.stars.length ? 'on' : ''}">${I.star}</i>`).join('')}</span>`;

const onClock = (m) => (m.phase === 'battle' ? [m.battle.att, m.battle.def].filter((p) => !m.battle.in.includes(p)) : [m.turn]);
function renderPeoples(st) {
  const m = live(st);
  const el = $('#co-peoples');
  el.classList.toggle('hidden', !m);
  if (!m) return;
  el.dataset.n = m.players.length;
  const clock = onClock(m);
  setHTML(el, m.players.map((p) => {
    const pl = st.players.find((x) => x.id === p.id);
    const state = p.bot || p.gone ? 'robot' : pl?.away ? 'away' : pl && !pl.connected ? 'offline' : isMe(p.id) ? 'you' : '';
    return `<button class="co-people${clock.includes(p.id) ? ' on' : ''}${D.peek === p.id ? ' lit' : ''}" data-g="peek" data-p="${p.id}" style="--c:${COLOUR[p.people]}" title="${esc(folk(p).name)}: see their board">
      <span class="em${PALE[p.people] ? ' pale' : ''}">${beast(p.people)}</span><span class="n"><b>${esc(who(p.id))}</b>${state ? ` <small>${state}</small>` : ''}</span>${pips(p)}
      <span class="s"><span title="Coins">${I.coins}${p.coins}</span><span title="Might">${I.might}${p.might}</span><span title="Favour">${I.favour}${p.favour}</span><span title="Combat cards" class="hc">${I.cards}${p.cards}</span></span></button>`;
  }).join(''));
}

/** Where every piece stands, for the flat map and the 3D one alike. */
function pieces(m) {
  const out = { units: [], crowds: [], goods: [], buildings: [], tokens: m.tokens, homes: [] };
  const spots = {};
  for (const p of m.players) for (const [u, h] of Object.entries(p.units)) ((spots[h] ||= {})[p.id] ||= []).push(u);
  for (const [h, by] of Object.entries(spots)) {
    const x = at(h)[0];
    const y = at(h)[1] + (h === R.HEART ? 14 : 0); // in front of the giant, not inside it
    const sides = Object.entries(by);
    sides.forEach(([pid, us], i) => {
      const p = row(pid);
      const big = fighters(us).sort();
      const w = us.length - big.length;
      const two = sides.length > 1; // a battle is coming: face each other
      const st = standing(big, w, !!m.goods[h] || two);
      const [ox, oy, k] = two ? [(i ? 1 : -1) * 23, i ? 8 : -10, 0.72] : [0, 0, 1];
      big.forEach((u, j) => out.units.push({ key: `${pid}-${u}`, pid, u, h, people: p.people, x: x + ox + st.big[j][0] * k, y: y + oy + st.big[j][1] * k, k }));
      if (w) out.crowds.push({ key: `${pid}-${h}`, pid, h, people: p.people, n: w, units: us.filter((u) => u[0] === 'W'), x: x + ox + st.workers[0] * k, y: y + oy + st.workers[1] * k, k });
    });
  }
  for (const [h, g] of Object.entries(m.goods)) {
    const [x, y] = at(h);
    const list = R.GOODS.filter((k) => g[k]);
    list.forEach((k, i) => out.goods.push({ h, good: k, n: g[k], x: x + (i - (list.length - 1) / 2) * 23, y: y + PLACE.goods }));
  }
  for (const [h, [pid, kind]] of Object.entries(m.buildings)) out.buildings.push({ h, kind, pid, people: row(pid).people, x: at(h)[0] + PLACE.building[0], y: at(h)[1] + PLACE.building[1] });
  return out;
}

/** Which hexes can be tapped for what right now: {hex: class}. */
function targets(st) {
  const m = live(st);
  const l = st.legal;
  const out = {};
  if (!m) return out;
  if (m.battle) out[m.battle.at] = 'war';
  if (m.meeting) out[m.meeting.at] = 'meet';
  if (!l) { if (D.info) out[D.info] = 'look'; return out; }
  const act = doing(st);
  if (l.moves && !act && (D.col === 0 || m.phase === 'top' || D.col === null)) {
    if (D.unit) for (const h of l.moves[D.unit] || []) out[h] = occupants(h, m).some(([p, u]) => !isMe(p.id) && u.length) ? 'foe' : 'go';
    else if (D.col === 0 || m.phase === 'top') for (const u of Object.keys(l.moves)) out[mine(st).units[u]] = 'can';
    if (D.unit) out[mine(st).units[D.unit]] = 'from';
  }
  if (m.phase === 'pick' && D.col === 3) for (const h of Object.keys(l.sites)) out[h] = (D.sites || []).includes(h) ? 'on' : 'can';
  if ((m.phase === 'pick' && D.col === 2 && D.pick === 'goods') || (D.col === BLUE && l.gifts && needsPlace(st))) for (const h of D.col === BLUE ? l.gifts : l.spots) out[h] = h === place(st) ? 'on' : 'can';
  if ((act === 'raise' || act === 'build') && !spent(mine(st), act)) for (const h of act === 'raise' ? l.spots : l.lots) out[h] = h === D.at ? 'on' : 'can';
  if (D.sure) out[D.sure] = 'foe on';
  return out;
}

function renderMap(st) {
  const m = live(st);
  const map = $('#co-map');
  const goal = targets(st);
  for (const h of [...IDS, ...Object.keys(R.HOMES)]) $(`#co-h-${h}`).setAttribute('class', goal[h] || '');
  map.classList.toggle('busy', Object.keys(goal).some((h) => ['go', 'can', 'foe', 'on'].includes(goal[h].split(' ')[0])));
  const taken = new Map((m?.players || []).map((p) => [folk(p).home, p]));
  const lobby = !m ? new Map(Object.entries(st.room.picks || {}).filter(([p]) => st.players.some((x) => x.id === p)).map(([, k]) => [R.PEOPLES[k].home, k])) : null;
  setHTML($('#co-homes'), Object.entries(R.PEOPLES).map(([k, p]) => {
    const [x, y] = at(p.home);
    const on = m ? taken.has(p.home) : lobby.has(p.home);
    return `<g transform="translate(${x} ${y})" class="co-home${on ? '' : ' off'}" style="--c:${COLOUR[k]}"><path d="${hexPath([0, 0], S * 0.86)}"/><g class="em" transform="translate(-19 -19) scale(1.6)">${beastPath(k)}</g></g>`;
  }).join(''));
  if (!m) { setHTML($('#co-owned'), ''); setHTML($('#co-things'), ''); setHTML($('#co-over'), ''); D.things = null; syncFx(); return; }
  setHTML($('#co-owned'), Object.entries(m.rulers).map(([h, pid]) => `<path d="${hexPath(at(h), S - 5)}" style="--c:${hue(pid)}"/>`).join(''));

  const t = pieces(m);
  D.things = t;
  const slid = (pid, units) => (D.slide && D.slide.pid === pid && units.some((u) => D.slide.units.includes(u)) ? ` class="co-slid" style="--dx:${D.slide.dx}px;--dy:${D.slide.dy}px"` : '');
  const tag = (x, y, n, cls) => `<g class="co-tag ${cls}" transform="translate(${x} ${y})"><rect x="${n > 9 ? -11 : -8}" y="-9" width="${n > 9 ? 22 : 16}" height="18" rx="9"/><text>${n}</text></g>`;
  setHTML($('#co-things'), [
    ...m.tokens.map((h) => `<g class="co-stranger" transform="translate(${at(h)[0] + PLACE.stranger[0]} ${at(h)[1] + PLACE.stranger[1]})"><title>Somebody to meet</title><circle r="13"/><g transform="translate(-8.5 -8.5) scale(.71)">${I.stranger}</g></g>`),
    ...t.buildings.map((b) => `<g class="co-bld" transform="translate(${b.x} ${b.y})" style="--c:${COLOUR[b.people]}"><title>${esc(R.BUILDINGS[b.kind][0])}</title><rect x="-13" y="-13" width="26" height="26" rx="5"/><g transform="translate(-9.5 -9.5) scale(.79)">${I[b.kind]}</g></g>`),
    ...t.goods.map((g) => `<g class="co-good" transform="translate(${g.x} ${g.y})"><title>${g.n} ${g.good}</title><g class="flat" transform="translate(-10 -9) scale(.78)">${I[g.good]}</g>${g.n > 1 ? tag(8, 6, g.n, 'g') : ''}</g>`),
    ...t.crowds.map((c) => `<g transform="translate(${c.x} ${c.y})"><g${slid(c.pid, c.units)}><g class="co-unit w${PALE[c.people] ? ' pale' : ''}" style="--c:${COLOUR[c.people]}" transform="scale(${c.k})"><g class="flat"><circle r="13"/><g transform="translate(-9 -10) scale(.76)">${I.workers}</g></g>${c.n > 1 ? tag(12, 10, c.n, 'w') : ''}</g></g></g>`),
    ...t.units.map((u) => `<g transform="translate(${u.x} ${u.y})"><g${slid(u.pid, [u.u])}><g class="co-unit ${u.u === 'L' ? 'l' : 'm'}${PALE[u.people] ? ' pale' : ''}${isMe(u.pid) && D.unit === u.u ? ' sel' : ''}" style="--c:${COLOUR[u.people]}" transform="scale(${u.k})"><title>${esc(unitName(row(u.pid), u.u))}</title><g class="flat"><path d="${hexPath([0, 0], 19)}"/><g transform="translate(-12 -12)">${u.u === 'L' ? I.leader : beast(u.people)}</g></g></g></g></g>`),
  ].join(''));
  setHTML($('#co-over'), [
    ...Object.entries(D.rise || {}).filter(([, n]) => n).map(([h, n]) => `<text class="co-rise" x="${at(h)[0]}" y="${at(h)[1] - 8}">+${n}</text>`),
    ...(m.battle ? [`<g class="co-clash" transform="translate(${at(m.battle.at)[0] - 17} ${at(m.battle.at)[1] - 48}) scale(1.4)">${I.drill}</g>`] : []),
    ...(D.sites && D.col === 3 ? D.sites.map((h) => `<text class="co-yield" x="${at(h)[0]}" y="${at(h)[1] - 30}">+${st.legal?.sites?.[h] || 0} ${kindOf(h) === 'village' ? 'workers' : R.YIELDS[kindOf(h)]}</text>`) : []),
  ].join(''));
  clearTimeout(D.riseT);
  if (D.rise) D.riseT = setTimeout(() => { if (D) { D.rise = null; setHTML($('#co-over'), $('#co-over').innerHTML.replace(/<text class="co-rise".*?<\/text>/g, '')); } }, 1500);
  syncFx();
}

function syncFx() {
  if (!D?.fx || !D.view) return;
  D.fx.sync({ view: D.view, box: BOX, things: D.things, slide: D.slide, homes: homesOn(), sel: D.unit ? `${D.st?.me}-${D.unit[0] === 'W' ? D.sel : D.unit}` : null, colours: COLOUR, battle: D.st && live() ? live().battle?.at : null });
}
function homesOn() {
  const m = D.st && live();
  if (m) return Object.fromEntries(m.players.map((p) => [folk(p).home, p.people]));
  return Object.fromEntries(Object.entries(R.PEOPLES).map(([k, p]) => [p.home, k]));
}

// ===================================================================== a battle's outcome
function renderBattle(st) {
  const el = $('#co-battle');
  const b = live(st) && st.legal?.kind !== 'battle' && D.battle;
  el.classList.toggle('hidden', !b);
  if (!b) { setHTML(el, ''); return; }
  const side = (pid) => {
    const s = b.sides[pid];
    const p = row(pid);
    return `<div class="side${b.winner === pid ? ' won' : ''}" style="--c:${COLOUR[p.people]}"><span class="em${PALE[p.people] ? ' pale' : ''}">${beast(p.people)}</span><b class="n">${esc(who(pid))}</b><span class="sum">${I.might}${s.might}${s.cards.map((c) => `<i class="cd">${c}</i>`).join('')}${s.edge ? `<i class="ed" title="From a talent">+${s.edge}</i>` : ''}</span><b class="tot">${s.total}</b></div>`;
  };
  setHTML(el, `<div class="t">${b.winner === b.att ? 'Attack won' : 'Attack beaten off'} at ${esc(land(b.at))}</div>${side(b.att)}<em>against</em>${side(b.def)}`);
}

// ===================================================================== the player's board
function renderMat(st) {
  const el = $('#co-mat');
  const m = live(st);
  const p = m && (row(D.peek) || mine(st) || m.players[0]);
  $('#co-map').classList.toggle('playing', !!m);
  el.classList.toggle('hidden', !p);
  el.classList.toggle('open', !!p && (D.mat || !!D.peek));
  if (!p) return;
  const me = isMe(p.id);
  const l = me ? st.legal : null;
  const picking = l && m.phase === 'pick';
  const act = me ? doing(st) : null;
  const am = amounts(p);
  const cogHTML = (k) => `<i class="cog${better(p, k) ? ' gone' : ''}" title="${esc(COG[k][0])} cog: ${better(p, k) ? 'moved, so you ' : 'move it to '}${esc(COG[k][1])}">${I.cog}</i>`;
  const lines = {
    march: `<span>${am.march} moves${cogHTML('march')}</span><em>or</em><span>${I.coins}${am.wages}${cogHTML('wages')}</span>`,
    drill: `<span>${I.might}${am.might}${cogHTML('might')}</span><em>or</em><span>${I.cards}${am.cards}${cogHTML('cards')}</span>`,
    barter: `<span>${I.any}2</span><em>or</em><span>${I.favour}${am.favour}${cogHTML('favour')}</span>`,
    work: `<span>${am.work} lands${cogHTML('work')}</span>${bagSmall(upkeep(p))}`,
  };
  const cols = R.TOPS.map((t, i) => {
    const c = column(p, i);
    const usable = picking && l.cols.includes(i);
    const barred = p.last === i && p.people !== 'high'; // Highfold may repeat themselves
    const inUse = me && m.turn === p.id && m.col === i;
    const have = p.stores[c.good];
    const canPay = have >= c.cost;
    const holes = Array.from({ length: c.slots }, (_, k) => `<i class="hole${k < p.taken[c.bottom] ? ' full' : ''}">${k < p.taken[c.bottom] ? I.cog : ''}</i>`).join('');
    const cost = Array.from({ length: c.cost }, (_, k) => `<i class="${k < have ? '' : 'no'}">${I[c.good]}</i>`).join('');
    const recruit = p.recruits.includes(c.bottom);
    return `<div class="co-col${barred ? ' last' : ''}${inUse ? ' use' : ''}${picking && D.col === i ? ' pick' : ''}">
      <button class="top" data-g="col" data-i="${i}" ${usable ? '' : 'disabled'} title="${esc(TOP[t][1])}"><span class="h">${I[t]}<b>${TOP[t][0]}</b></span><span class="w">${t === 'drill' || t === 'barter' ? `<small>pay $1</small>` : ''}${lines[t]}</span></button>
      <button class="bot${canPay ? ' ok' : ''}${act === c.bottom ? ' pick' : ''}" data-g="straight" data-i="${i}" ${usable && l.short[i] === 0 ? '' : 'disabled'} title="${esc(DOES[c.bottom])}"><span class="h">${I[c.bottom]}<b>${BOTTOM[c.bottom]}</b></span>
        <span class="c">${cost}${holes}</span><span class="r"><span class="${c.coins ? '' : 'nil'}">+$${c.coins}</span><i class="rec${recruit ? ' on' : ''}" title="${recruit ? `Recruit enlisted: whenever you or a neighbour ${BOTTOM[c.bottom].toLowerCase()}s, gain ${esc(Object.entries(R.PERKS[c.bottom]).map(([k, n]) => wordFor(k, n)).join())}` : 'No recruit here yet'}">${I.enlist}</i></span></button>
      ${barred ? '<span class="was">used last turn</span>' : ''}</div>`;
  }).join('');
  const blue = p.blueprint ? (() => {
    const [n, pay, gain] = R.BLUEPRINTS[p.blueprint];
    const usable = picking && l.cols.includes(BLUE);
    return `<button class="co-blue${p.last === BLUE && p.people !== 'high' ? ' last' : ''}${(picking && D.col === BLUE) || (me && m.turn === p.id && m.col === BLUE) ? ' pick' : ''}" data-g="col" data-i="4" ${usable ? '' : 'disabled'}><b>${esc(n)}</b><span>${bag(pay) || 'free'} <em>→</em> ${bag(gain)}</span><small>then a long march</small></button>`;
  })() : '';
  const track = (k, n, max) => `<div class="co-track ${k}" title="${cap(k)}: ${n} of ${max}">${I[k]}<span>${Array.from({ length: max }, (_, i) => `<i class="${i < n ? 'on' : ''}${k === 'favour' && (i === 6 || i === 12) ? ' step' : ''}"></i>`).join('')}</span><b>${n}</b></div>`;
  const talents = R.TALENTS[p.people].map((_, i) => {
    const [n, d] = talentText(p.people, i);
    const on = !!p.units[`M${i}`];
    return `<li class="${on ? 'on' : ''}" title="${esc(d)}"><i>${beast(p.people)}</i><b>${esc(n)}</b><small>${esc(d)}</small></li>`;
  }).join('');
  const own = Object.values(m.buildings).filter(([o]) => o === p.id).map(([, k]) => k);
  const builds = Object.entries(R.BUILDINGS).map(([k, [n, d]]) => `<li class="${own.includes(k) ? 'on' : ''}" title="${esc(d)}"><i>${I[k]}</i><b>${esc(n)}</b></li>`).join('');
  const goals = (p.ambitions || []).map((a) => {
    const [n, d] = R.AMBITIONS[a];
    const met = p.met?.includes(a) && !p.stars.includes('ambition');
    const done = p.stars.includes('ambition');
    return `<div class="co-goal${met ? ' met' : ''}${done ? ' done' : ''}">${I.star}<span><b>${esc(n)}</b>${esc(d)}</span>${met && l && m.phase !== 'battle' ? `<button class="btn primary small" data-g="reveal" data-a="${a}">Reveal</button>` : ''}</div>`;
  }).join('');
  const hand = me && m.hand?.length ? `<div class="co-hand" title="Combat cards">${m.hand.map((c) => `<i class="cd v${c}">${c}</i>`).join('')}</div>` : '';
  setHTML(el, `<div class="co-matin" style="--c:${COLOUR[p.people]}">
    <header><span class="em${PALE[p.people] ? ' pale' : ''}">${beast(p.people)}</span><div><b>${esc(folk(p).name)}</b><small>${me ? 'your board' : `${esc(who(p.id))}'s board`} · ${esc(R.BOARDS[p.board].name)}</small></div><span class="worth" title="What this position is worth if the game ended now">$${p.score}</span><button class="icon-btn x" data-g="closemat" aria-label="Close">✕</button></header>
    <p class="pow"><b>${esc(folk(p).power[0])}.</b> ${esc(folk(p).power[1])}</p>
    <div class="co-columns">${cols}</div>${blue}
    <div class="co-stock">${R.GOODS.map((g) => `<span class="${p.stores[g] ? '' : 'nil'}" title="${cap(g)} on territories ${me ? 'you control' : 'they control'}">${I[g]}${p.stores[g]}</span>`).join('')}<span title="Workers out">${I.workers}${Object.keys(p.units).filter((u) => u[0] === 'W').length}/8</span>${hand}</div>
    ${track('might', p.might, R.MAX.might)}${track('favour', p.favour, R.MAX.favour)}
    <ul class="co-talents">${talents}</ul><ul class="co-builds">${builds}</ul>${goals}</div>`);
}
const bagSmall = (d) => (Object.keys(d).length ? `<small>costs ${Object.entries(d).map(([k, n]) => `${I[k]}${n}`).join('')}</small>` : '');
function upkeep(p) {
  const n = Object.keys(p.units).filter((u) => u[0] === 'W').length;
  return { ...(n >= 4 && { might: 1 }), ...(n >= 6 && { favour: 1 }), ...(n >= 8 && { coins: 1 }) };
}

// ===================================================================== the tray: every choice that needs more than a button
const choice = (g, key, on, off, head, text, icon = '') => `<button class="co-choice${on ? ' on' : ''}" data-g="${g}" data-k="${key}" ${off ? 'disabled' : ''}>${icon ? `<i>${icon}</i>` : ''}<b>${head}</b><small>${text}</small></button>`;
const group = (label, body, cls = '') => `<div class="co-group ${cls}"><h4>${label}</h4><div class="co-choices">${body}</div></div>`;
const goodsPad = (n) => `<div class="co-pad"><span class="put">${Array.from({ length: n }, (_, i) => (D.goods[i] ? `<button data-g="ungood" data-i="${i}" title="Take back">${I[D.goods[i][0]]}${D.goods[i][1] ? `<small>${esc(land(D.goods[i][1]))}</small>` : ''}</button>` : '<i></i>')).join('')}</span><span class="add">${R.GOODS.map((g) => `<button class="btn small" data-g="good" data-k="${g}" ${D.goods.length >= n ? 'disabled' : ''}>${I[g]}${cap(g)}</button>`).join('')}</span></div>`;

function renderTray(st) {
  const el = $('#co-tray');
  const m = live(st);
  const l = st.legal;
  let html = '';
  let cls = '';
  if (m && l) {
    const act = doing(st);
    if (l.kind === 'battle') { html = battleTray(st, l); cls = 'big'; } else if (l.kind === 'meet') { html = meetTray(st, l); cls = 'big'; } else if (l.kind === 'blueprint') { html = blueprintTray(l); cls = 'big'; } else if (act) html = actTray(st, act); else if (l.moves && (m.phase === 'top' || D.unit || D.sel)) html = marchTray(st, l);
    else if (m.phase === 'pick' && D.col === 2 && D.pick === 'goods') html = `<h4>Two goods, put down beside any of your workers</h4>${goodsPad(2)}<p class="hint">They go to <b>${esc(land(place(st)))}</b>. Tap another lit territory to change where the next one lands.</p>`;
    else if (m.phase === 'pick' && D.col === 3) html = workTray(st, l);
    else if (m.phase === 'pick' && D.col === BLUE) html = inventTray(st);
  } else if (m && (m.phase === 'battle' || m.phase === 'meet')) html = watchTray(st, m);
  el.className = `co-tray${html ? '' : ' hidden'} ${cls}`;
  setHTML(el, html);
  if (html) keepClear(el, cls, st);
}

/** Sit at whichever edge of the map hides fewer of the territories that can be tapped. */
function keepClear(el, cls, st) {
  if (cls || !D.view) return;
  const { w, h } = host();
  const { x, y, k } = D.view;
  const spots = Object.entries(targets(st)).filter(([, c]) => /^(go|can|foe|on)/.test(c)).map(([id]) => [x + (at(id)[0] - BOX.x) * k, y + (at(id)[1] - BOX.y) * k]);
  const [tw, th, r] = [el.offsetWidth / 2, el.offsetHeight + 8, S * k * 0.7];
  const hidden = (top) => spots.filter(([a, b]) => Math.abs(a - w / 2) < tw + r && (top ? b < th + r : b > h - th - r)).length;
  el.classList.toggle('up', hidden(true) < hidden(false));
}

function marchTray(st, l) {
  const p = mine(st);
  const m = live(st);
  if (!D.sel) return '';
  const here = unitsAt(p, D.sel).filter((u) => l.moves[u]);
  const workers = here.filter((u) => u[0] === 'W');
  const chips = [...here.filter((u) => u[0] !== 'W'), ...workers.slice(0, 1)];
  const goods = m.goods[D.sel] || {};
  const all = unitsAt(p, D.sel);
  const crew = all.filter((u) => u[0] === 'W' && u !== D.unit);
  const carries = D.unit && (D.unit[0] === 'M' || (D.unit === 'L' && p.people === 'wind')) && crew.length;
  const unitRow = chips.length > 1 || !D.unit ? `<div class="co-chips">${chips.map((u) => `<button class="co-chip${D.unit === u || (u[0] === 'W' && D.unit?.[0] === 'W') ? ' on' : ''}" data-g="unit" data-k="${u}">${u === 'L' ? I.leader : u[0] === 'W' ? I.workers : beast(p.people)}${u[0] === 'W' && workers.length > 1 ? `Worker <small>of ${workers.length}</small>` : esc(unitName(p, u))}</button>`).join('')}</div>` : '';
  if (!D.unit) return unitRow;
  const kinds = R.GOODS.filter((g) => goods[g]);
  const load = kinds.map((g) => `<button class="co-chip${D.load[g] ? ' on' : ''}" data-g="load" data-k="${g}" title="Tap to take one more">${I[g]}${D.load[g] || 0}<small>/${goods[g]}</small></button>`).join('');
  const ride = carries ? `<button class="co-chip${D.riders.length ? ' on' : ''}" data-g="ride-on" title="Tap to take one more">${I.workers}${D.riders.length}<small>/${crew.length}</small></button>` : '';
  const some = kinds.length || carries;
  return `${unitRow}${some ? `<div class="co-chips"><span class="lab">Take along</span>${load}${ride}<button class="btn small ghost" data-g="load-all">${total(D.load) + D.riders.length ? 'Nothing' : 'Everything'}</button></div>` : ''}`;
}

function births(st) { // how many workers the chosen villages would add
  const l = st.legal;
  const n = (D.sites || []).filter((h) => kindOf(h) === 'village').reduce((a, h) => a + l.sites[h], 0);
  return Math.min(n, R.MAX.workers - Object.keys(mine(st).units).filter((u) => u[0] === 'W').length);
}
function workTray(st, l) {
  const got = {};
  for (const h of D.sites || []) { const g = R.YIELDS[kindOf(h)]; if (g !== 'worker') got[g] = (got[g] || 0) + l.sites[h]; }
  const b = births(st);
  if (b) got.workers = D.hands ?? b;
  const cost = Object.keys(l.upkeep).length ? `<span class="co-x">costs</span>${bag(l.upkeep)}` : '';
  return `<div class="co-chips"><span class="lab">You'd gather</span>${bag(got) || '<span class="co-x">nothing yet</span>'}${cost}${b ? `<span class="co-step">New workers <button class="btn small" data-g="hands" data-d="-1" aria-label="Fewer">−</button><b>${D.hands ?? b}</b><button class="btn small" data-g="hands" data-d="1" aria-label="More">+</button></span>` : ''}</div>`;
}

const blueGain = (st) => R.BLUEPRINTS[mine(st).blueprint][2];
const needsPlace = (st) => { const g = mine(st)?.blueprint ? blueGain(st) : {}; return !!(g.any || g.workers || R.GOODS.some((k) => g[k])); };
function place(st) { // where goods land by default: with the biggest crowd of workers
  const l = st.legal;
  const spots = D.col === BLUE ? l.gifts : l.spots;
  if (D.at && spots?.includes(D.at)) return D.at;
  const p = mine(st);
  return [...(spots || [])].sort((a, b) => unitsAt(p, b).length - unitsAt(p, a).length)[0];
}
function inventTray(st) {
  const [n, pay, gain] = R.BLUEPRINTS[mine(st).blueprint];
  return `<h4>${esc(n)}</h4><div class="co-chips">${bag(pay) || '<span class="co-x">free</span>'}<span class="lab">→</span>${bag(gain)}</div>${gain.any ? goodsPad(gain.any) : ''}${needsPlace(st) ? `<p class="hint">It lands at <b>${esc(land(place(st)))}</b>. Tap another lit territory to change that.</p>` : ''}`;
}

function payRow(st, act) { // where the goods come from, if there's a choice
  const m = live(st);
  if (m.phase === 'gift') return '';
  const p = mine(st);
  const c = column(p, colOf(p, act));
  const piles = Object.entries(m.goods).filter(([h, g]) => g[c.good] && m.rulers[h] === p.id);
  const have = piles.reduce((n, [, g]) => n + g[c.good], 0);
  if (piles.length < 2 || have <= c.cost) return '';
  if (!D.pay) return `<div class="co-chips"><button class="btn small ghost" data-g="paymode">Choose where the ${c.good} comes from</button></div>`;
  return `<div class="co-chips"><span class="lab">Take ${c.cost} ${c.good}: ${total(D.pay)} chosen</span>${piles.map(([h, g]) => `<button class="co-chip${D.pay[h] ? ' on' : ''}" data-g="payfrom" data-k="${h}" data-n="${g[c.good]}" data-max="${c.cost}">${esc(land(h))} ${D.pay[h] || 0}<small>/${g[c.good]}</small></button>`).join('')}</div>`;
}

function actTray(st, act) {
  const p = mine(st);
  const m = live(st);
  const l = st.legal;
  const free = m.phase === 'gift';
  const c = column(p, colOf(p, act));
  const head = free ? `A free ${BOTTOM[act]}` : `${BOTTOM[act]} for ${c.cost} ${c.good}${c.coins ? `, and earn $${c.coins}` : ''}`;
  if (spent(p, act)) return `<h4>${head}</h4><p class="hint">There's nothing left to ${act} here, but you can still pay for the ${c.coins ? `$${c.coins}` : 'recruits\' rewards'}.</p>${payRow(st, act)}`;
  if ((act === 'raise' || act === 'build') && D.pick != null) { // out of the way, so the map can be tapped
    const [name, icon] = act === 'raise' ? [talentText(p.people, D.pick)[0], beast(p.people)] : [R.BUILDINGS[D.pick][0], I[D.pick]];
    return `<div class="co-chips"><span class="co-chip on">${icon}${esc(name)}</span><button class="btn small ghost" data-g="repick">Change</button></div><p class="hint">${D.at ? `Going up at <b>${esc(land(D.at))}</b>.${(act === 'raise' ? l.spots : l.lots).length > 1 ? ' Tap another lit territory to move it.' : ''}` : 'Now tap a lit territory where one of your workers stands.'}</p>${payRow(st, act)}`;
  }
  let body = '';
  if (act === 'refit') {
    const am = amounts(p);
    body = group('Take a cog from', R.COGS.map((k) => choice('cog', k, D.cog === k, better(p, k), COG[k][0], better(p, k) ? 'done' : `${am[k]} → ${am[k] + 1}`, I[{ march: 'march', wages: 'coins', might: 'might', cards: 'cards', favour: 'favour', work: 'work' }[k]])).join(''), 'six')
      + group('Put it down on', R.BOTTOMS.map((b) => { const x = column(p, colOf(p, b)); const full = p.taken[b] >= x.slots; return choice('onto', b, D.onto === b, full, BOTTOM[b], full ? 'no room' : `${x.cost} → ${x.cost - 1} ${x.good}`, I[b]); }).join(''));
  } else if (act === 'raise') {
    body = group(`Which ${folk(p).walker}? Your leader and every walker learn what it knows`, R.TALENTS[p.people].map((_, i) => { const [n, d] = talentText(p.people, i); return choice('talent', i, D.pick === i, !!p.units[`M${i}`], esc(n), p.units[`M${i}`] ? 'already raised' : esc(d), beast(p.people)); }).join(''), 'wide');
  } else if (act === 'build') {
    body = group('What will you build?', Object.entries(R.BUILDINGS).map(([k, [n, d]]) => choice('kind', k, D.pick === k, !kindsLeft(p).includes(k), esc(n), kindsLeft(p).includes(k) ? esc(d) : 'already built', I[k])).join(''), 'wide');
  } else {
    body = group('Which recruit? From now on, whenever you or a neighbour…', R.BOTTOMS.map((b) => choice('onto', b, D.onto === b, p.recruits.includes(b), `…${BOTTOM[b].toLowerCase()}s`, p.recruits.includes(b) ? 'enlisted' : `gain ${Object.entries(R.PERKS[b]).map(([k, n]) => wordFor(k, n)).join()}`, I[Object.keys(R.PERKS[b])[0]])).join(''))
      + group('And right now they bring', Object.entries(R.GIFTS).map(([k, g]) => choice('gift', k, D.gift === k, p.gifts.includes(k), cap(k), p.gifts.includes(k) ? 'had it' : wordFor(k, g[k]), I[k])).join(''));
  }
  const where = act === 'raise' || act === 'build' ? '<p class="hint">Then you\'ll pick the place: anywhere one of your workers stands.</p>' : '';
  const none = act === 'build' && !l.lots.length ? '<p class="hint">None of your workers stand where you can build.</p>' : '';
  return `<h4>${head}</h4>${body}${none || where}${payRow(st, act)}`;
}

function battleTray(st, l) {
  const m = live(st);
  const b = m.battle;
  const foe = b.att === st.me ? b.def : b.att;
  const f = row(foe);
  const sum = D.might + D.cards.reduce((a, i) => a + m.hand[i], 0) + l.edge;
  const notes = b.notes.map(([p, k, n]) => (k === 'press' ? `${isMe(p) ? 'You' : esc(who(p))} pressed ${n} might` : `${isMe(p) ? 'You' : esc(who(p))} drew a card`)).join(' · ');
  const most = b.limits[foe];
  return `<div class="co-fight"><div class="vs"><span class="em${PALE[f.people] ? ' pale' : ''}" style="--c:${COLOUR[f.people]}">${beast(f.people)}</span><div><b>${b.att === st.me ? 'You attack' : `${esc(who(foe))} attacks`} at ${esc(land(b.at))}</b><small>${esc(who(foe))} has ${f.might} might and may play ${plural(most, 'card')}${b.edges[foe] ? `, and fights with +${b.edges[foe]}` : ''}${notes ? ` · ${notes}` : ''}</small></div></div>
    <div class="dial"><button class="btn" data-g="dial" data-d="-1" ${D.might > 0 ? '' : 'disabled'} aria-label="Less might">−</button><div class="face"><svg viewBox="0 0 120 70" aria-hidden="true">${Array.from({ length: 8 }, (_, i) => { const a = Math.PI + (Math.PI / 7) * i; return `<circle cx="${60 + 46 * Math.cos(a)}" cy="${60 + 46 * Math.sin(a)}" r="${i === D.might ? 6.5 : 3.5}" class="${i <= D.might ? 'on' : ''}${i > l.max ? ' off' : ''}"/>`; }).join('')}</svg><b>${D.might}</b><small>might</small></div><button class="btn" data-g="dial" data-d="1" ${D.might < l.max ? '' : 'disabled'} aria-label="More might">+</button></div>
    <div class="cards">${l.cards ? m.hand.map((c, i) => `<button class="cd v${c}${D.cards.includes(i) ? ' on' : ''}" data-g="ccard" data-i="${i}" ${!D.cards.includes(i) && D.cards.length >= l.cards && l.cards > 1 ? 'disabled' : ''}>${c}</button>`).join('') : '<small>No combat cards to play here</small>'}</div>
    <p class="sum">Your strength: <b>${sum}</b>${l.edge ? ` <small>(${l.edge} from a talent)</small>` : ''}<small>${b.att === st.me ? 'Ties go to you.' : 'Ties go to the attacker.'} You both spend what you dial, win or lose.</small></p></div>`;
}

function meetTray(st, l) {
  const m = live(st);
  const [t, motif, story, answers] = R.ENCOUNTERS[m.meeting.id];
  const seed = Object.keys(R.ENCOUNTERS).indexOf(m.meeting.id);
  const any = D.option != null ? answers[D.option][2].any : 0;
  return `<div class="co-meet">${scene(motif, seed)}<div class="in"><h3>${esc(t)}</h3><p>${esc(story)}</p>
    <div class="answers">${answers.map(([said, pay, gain], i) => `<button class="${D.option === i ? 'on' : ''}" data-g="answer" data-i="${i}" ${l.can[i] ? '' : 'disabled'}><b>${esc(said)}</b><span>${Object.keys(pay).length ? `<span class="pay">pay ${bag(pay)}</span>` : ''}${bag(gain)}</span></button>`).join('')}</div>${any ? goodsPad(any) : ''}</div></div>`;
}

function blueprintTray(l) {
  return `<h3>Inside the Colossus</h3><p class="hint">Bring out one blueprint. It becomes your fifth column: pay for the top once a turn, then move one unit up to two spaces.</p><div class="co-prints">${l.offer.map((k) => { const [n, pay, gain] = R.BLUEPRINTS[k]; return `<button class="${D.pick === k ? 'on' : ''}" data-g="print" data-k="${k}"><b>${esc(n)}</b><span>${bag(pay) || '<span class="co-x">free</span>'}</span><em>↓</em><span>${bag(gain)}</span></button>`; }).join('')}</div>`;
}

function watchTray(st, m) { // what everyone else sees meanwhile
  if (m.phase === 'meet') {
    const [t, motif, story] = R.ENCOUNTERS[m.meeting.id];
    return `<div class="co-watch">${scene(motif, Object.keys(R.ENCOUNTERS).indexOf(m.meeting.id))}<div><b>${esc(t)}</b><small>${esc(story)}</small></div></div>`;
  }
  const b = m.battle;
  if (b.mine) return `<div class="co-chips"><span class="lab">You put in</span><span class="co-x">${I.might}<b>${b.mine.might}</b></span>${b.mine.cards.map((c) => `<i class="cd v${c}">${c}</i>`).join('')}<span class="lab">waiting for ${esc(who(b.att === st.me ? b.def : b.att))}</span></div>`;
  return `<div class="co-chips"><span class="lab">${esc(who(b.att))} against ${esc(who(b.def))} at ${esc(land(b.at))}: both are choosing in secret</span></div>`;
}

// ===================================================================== lobby
function renderMid(st) {
  const el = $('#co-mid');
  const lobby = st.room.status === 'lobby' || (st.room.status === 'over' && !!st.room.save);
  el.classList.toggle('hidden', !lobby);
  if (!lobby) { setHTML(el, ''); return; }
  const s = st.room.settings;
  const picks = st.room.picks || {};
  const isHost = ctx.isHost(st);
  const save = st.room.save;
  const robots = clamp(Math.min(s.robots, 6 - st.players.length), 0, 5);
  let body;
  if (save) {
    const when = save.saved_at ? new Date(save.saved_at) : null;
    body = `<div class="co-lobby wide"><h4>Saved game<span class="soft">round ${save.round}${when && !Number.isNaN(+when) ? ` · ${when.toLocaleDateString()}` : ''}</span></h4><p>Claim the nation you were leading. Robots take whatever nobody claims.</p>
      <ul class="co-claims">${save.seats.map((h) => { const by = save.claims[h.id]; return `<li style="--c:${COLOUR[h.people]}"><span class="em${PALE[h.people] ? ' pale' : ''}">${beast(h.people)}</span><span><b>${esc(R.PEOPLES[h.people].name)}</b><small>${esc(h.name)} · ${plural(h.stars, 'star')} · $${h.score}</small></span><button class="btn small${by === st.me ? ' primary' : ''}" data-g="claim" data-p="${h.id}" ${by && by !== st.me ? 'disabled' : ''}>${by ? (by === st.me ? 'Yours' : esc(who(by))) : 'Claim'}</button></li>`; }).join('')}</ul>
      ${isHost ? '<div class="btns"><button class="btn small ghost" data-g="dropsave">Play a new game instead</button></div>' : ''}</div>`;
  } else {
    const by = Object.fromEntries(Object.entries(picks).filter(([p]) => st.players.some((x) => x.id === p)).map(([p, k]) => [k, p]));
    body = `<div class="co-lobby wide"><h4>Choose your nation<span class="soft">or leave it to chance</span></h4>
      <div class="co-pickers">${Object.entries(R.PEOPLES).map(([k, p]) => `<button data-g="people" data-k="${k}" class="${by[k] === st.me ? 'on' : ''}" style="--c:${COLOUR[k]}" ${by[k] && by[k] !== st.me ? 'disabled' : ''}><span class="em${PALE[k] ? ' pale' : ''}">${beast(k)}</span><b>${esc(p.name)}</b><small>${by[k] ? esc(by[k] === st.me ? 'you' : who(by[k])) : esc(p.walker)}</small></button>`).join('')}</div>
      ${tale(picks[st.me])}
      <h4>Round the table${isHost ? `<span class="co-bots">Robots <button class="btn small ghost" data-g="bots" data-d="-1" ${s.robots ? '' : 'disabled'} aria-label="One robot fewer">−</button><b>${robots}</b><button class="btn small ghost" data-g="bots" data-d="1" ${st.players.length + s.robots < 6 ? '' : 'disabled'} aria-label="One robot more">+</button></span>` : ''}</h4>
      <p>${st.players.map((p) => `${esc(p.name)}${picks[p.id] ? ` (${esc(R.PEOPLES[picks[p.id]].name)})` : ''}`).join(', ')}${robots ? ` and ${plural(robots, 'robot')}` : ''}</p>
      ${isHost ? `<div class="btns"><button class="btn small ghost" data-g="load">${D.upload ? `Loading ${Math.round((D.upload.n / D.upload.of) * 100)}%` : 'Load a saved game'}</button></div>` : ''}</div>`;
  }
  setHTML(el, `${ctx.lobbyBox(st)}${body}`);
}
function tale(k) {
  if (!k) return '<p class="tale">Six rival nations, each with a power of its own and four war machines that teach different tricks.</p>';
  const p = R.PEOPLES[k];
  return `<div class="tale"><p>${esc(p.tale)}</p><p><b>${esc(p.power[0])}.</b> ${esc(p.power[1])}</p><p>${R.TALENTS[k].map((_, i) => `<b>${esc(talentText(k, i)[0])}</b>`).join(' · ')}</p></div>`;
}

// ===================================================================== dock
function renderDock(st) {
  const m = live(st);
  const l = st.legal;
  const bits = [];
  const btns = [];
  const p = m && mine(st);
  const seat = st.players.find((x) => x.id === st.me);
  let cols = '';
  if (!m || (m.phase === 'over' && st.room.save)) bits.push(`<span>${ctx.isHost(st) ? (st.room.save ? 'Start when everyone has claimed their nation' : 'Pick a nation, add robots if you like, and set out when everyone\'s in') : (st.room.save ? 'Claim the nation you were leading, then the host sets out' : 'Waiting for the host to start')}</span>`);
  else if (m.phase === 'over') {
    bits.push(`<span>${m.winner ? `<b>${esc(who(m.winner))}</b> wins` : 'Game over'}</span>`);
    if (ctx.isHost(st)) btns.push('<button class="btn primary" data-act="start">Play again</button>');
  } else if (seat?.away && p && !p.gone) {
    bits.push('<span>You\'re away, so the table is keeping your nation ticking over</span>');
    btns.push('<button class="btn primary" data-g="back">I\'m back</button>');
  } else if (l) {
    cols = dockTurn(st, m, l, p, bits, btns) || '';
    bits.push('<span class="timer-text" id="co-timer"></span>');
  } else {
    if (!p) {
      // somebody who left and came back finds their own people first
      const me = who(st.me), old = (x) => x.gone && who(x.id) === me;
      const free = m.players.filter((x) => x.bot || x.gone).sort((a, b) => old(b) - old(a));
      bits.push(`<span>You're watching${free.length ? '. Lead a robot\'s nation?' : ''}</span>`);
      for (const x of free) btns.push(`<button class="btn small co-lead${old(x) ? ' primary' : ''}" data-g="takeover" data-p="${x.id}"><i${old(x) ? '' : ` style="color:${COLOUR[x.people]}"`}>${beast(x.people)}</i>${esc(folk(x).name)}${old(x) ? ' (yours before)' : ''}</button>`);
    }
    const now = { pick: 'is thinking', top: 'is marching', meet: 'has met somebody', blueprint: 'is inside the Colossus', gift: 'is choosing', bottom: 'is thinking' }[m.phase];
    const next = m.players[(m.players.findIndex((x) => x.id === m.turn) + 1) % m.players.length].id === st.me;
    bits.push(m.phase === 'battle' ? (m.battle.in.includes(st.me) ? '<span>Your bid is in</span>' : '<span>A battle is being settled</span>') : `<span><i class="dot" style="--c:${hue(m.turn)}"></i><b>${esc(who(m.turn))}</b> ${now}${next ? ' · you\'re next' : ''}</span>`);
    bits.push('<span class="timer-text" id="co-timer"></span>');
  }
  if (m && D.info && !D.unit && (!l || (m.phase === 'pick' && D.col == null && !D.act))) bits.splice(-1, 0, `<span class="co-info">${aboutHex(D.info)}</span>`);
  setHTML($('#co-status'), bits.join(''));
  setHTML($('#co-cols'), cols);
  setHTML($('#co-actions'), btns.join(''));
  $('#co-actions').classList.toggle('none', !btns.length);
  tick(ctx.now ? ctx.now() : Date.now());
}

function aboutHex(h) {
  const m = live();
  const who_ = occupants(h).map(([p, us]) => { const w = us.filter((u) => u[0] === 'W').length; return `${esc(who(p.id))}: ${[...fighters(us).map((u) => esc(unitName(p, u))), ...(w ? [plural(w, 'worker')] : [])].join(', ')}`; });
  const b = m.buildings[h];
  const g = m.goods[h] ? Object.entries(m.goods[h]).map(([k, n]) => `${n} ${k}`).join(', ') : '';
  if (R.HOMES[h]) { const p = m.players.find((x) => folk(x).home === h); return `<b>${p ? `Home of the ${esc(folk(p).name)}` : 'An empty home'}</b>${who_.length ? ` · ${who_.join(' · ')}` : ''}`; }
  return `<b>${esc(cap(land(h)))}</b> · ${KIND[kindOf(h)].toLowerCase()}${R.STATIONS.includes(h) ? ' · station' : ''}${m.tokens.includes(h) ? ' · somebody to meet' : ''}${who_.length ? ` · ${who_.join(' · ')}` : ''}${b ? ` · ${esc(who(b[0]))}'s ${R.BUILDINGS[b[1]][0].toLowerCase()}` : ''}${g ? ` · ${g}` : ''}`;
}

const btn = (g, text, { cls = '', off = false, data = '', key = '' } = {}) => `<button class="btn ${cls}" data-g="${g}" ${data} ${off ? 'disabled' : ''}>${text}${key ? ` <kbd>${key}</kbd>` : ''}</button>`;

function dockTurn(st, m, l, p, bits, btns) {
  const say = (t) => bits.push(`<span>${t}</span>`);
  const act = doing(st);
  const reveal = l.ambitions?.length && l.kind !== 'battle' ? btn('reveal', `Reveal: ${esc(R.AMBITIONS[l.ambitions[0]][0])}`, { cls: 'gold', data: `data-a="${l.ambitions[0]}"` }) : '';
  if (l.kind === 'battle') {
    say('<b>Battle.</b> Choose in secret, then both sides show');
    btns.push(btn('fight', `Commit ${D.might}${D.cards.length ? ` + ${plural(D.cards.length, 'card')}` : ''}`, { cls: 'primary', key: '↵' }));
    return '';
  }
  if (l.kind === 'meet') {
    const any = D.option != null ? R.ENCOUNTERS[m.meeting.id][3][D.option][2].any || 0 : 0;
    say(`<b>${esc(R.ENCOUNTERS[m.meeting.id][0])}</b> · how do you answer?`);
    btns.push(btn('meet', any && D.goods.length < any ? `Choose ${plural(any - D.goods.length, 'good')}` : 'That one', { cls: 'primary', off: D.option == null || D.goods.length < any, key: '↵' }));
    return '';
  }
  if (l.kind === 'blueprint') {
    say('<b>You reached the Colossus.</b> Choose a blueprint');
    btns.push(btn('blueprint', 'Take it', { cls: 'primary', off: !D.pick, key: '↵' }));
    return '';
  }
  if (act) {
    const done = spent(p, act);
    const ok = done || (act === 'refit' ? D.cog && D.onto : act === 'raise' ? D.pick != null && D.at : act === 'build' ? D.pick && D.at : D.onto && D.gift);
    const c = column(p, colOf(p, act));
    const paid = !total(D.pay) || total(D.pay) === Math.min(c.cost, p.stores[c.good]);
    const short = m.phase !== 'gift' && p.stores[c.good] < c.cost;
    say(m.phase === 'gift' ? `<b>A free ${BOTTOM[act]}</b>` : m.phase === 'bottom' ? `<b>Now ${BOTTOM[act]}?</b>` : `<b>Straight to ${BOTTOM[act]}</b>, with no top action`);
    if (short) say(`One ${c.good} short: you'll haggle for it at $1`);
    btns.push(btn('do', `${done ? 'Pay anyway' : BOTTOM[act]}`, { cls: 'primary', off: !ok || !paid, key: '↵' }));
    if (reveal) btns.push(reveal);
    btns.push(m.phase === 'pick' ? btn('cancel', 'Back', { cls: 'ghost' }) : btn('skip', m.phase === 'gift' ? 'No thanks' : 'End turn', { key: 'E' }));
    return '';
  }
  if (m.phase === 'bottom') {
    say('Your turn is nearly done');
    if (reveal) btns.push(reveal);
    btns.push(btn('skip', 'End turn', { cls: 'primary', key: 'E' }));
    return '';
  }
  if (m.phase === 'top' || D.col === 0 || D.unit) {
    const left = l.march ? l.march.left : amounts(p).march;
    if (D.sure) {
      const [q, us] = occupants(D.sure).find(([x]) => !isMe(x.id));
      const n = us.filter((u) => u[0] === 'W').length;
      const war = fighters(us).length;
      const loses = p.units.M2 && p.people === 'ember' ? 0 : Math.min(n, p.favour);
      say(war ? `<b>Attack ${esc(who(q.id))}</b> at ${esc(land(D.sure))}? ${esc(who(q.id))} has ${q.might} might${n ? `. Win, and driving off ${plural(n, 'worker')} costs ${loses} favour` : ''}` : `<b>Drive ${plural(n, 'worker')} home?</b> ${loses ? `It costs you ${loses} favour` : 'It costs you nothing'}`);
      btns.push(btn('sure', war ? 'Attack' : 'Drive them off', { cls: 'primary', key: '↵' }), btn('cancel', 'No', { cls: 'ghost' }));
      return '';
    }
    if (D.unit) say(`<b>${esc(unitName(p, D.unit))}</b> · tap where to go${l.march?.unit === D.unit && l.march.steps > 0 ? ' (still moving)' : ''}`);
    else say(l.march?.long ? '<b>Long march.</b> One unit goes a space further than usual. Tap one of yours' : `<b>March.</b> ${plural(left, 'unit')} left to move. Tap one of yours`);
    if (m.phase === 'pick') btns.push(btn('wages', `Stay put, earn $${amounts(p).wages}`), ...straight(st, 0), btn('cancel', 'Back', { cls: 'ghost' }));
    else btns.push(btn('skip', 'Done marching', { cls: D.unit ? '' : 'primary', key: 'E' }));
    if (reveal) btns.push(reveal);
    return '';
  }
  const am = amounts(p);
  if (D.col === 1) {
    say(p.coins ? '<b>Drill</b> for $1' : '<b>Drill</b> costs $1, and you have nothing');
    btns.push(btn('drill', `${I.might} ${am.might} might`, { cls: 'primary', off: p.coins < 1, data: 'data-k="might"' }), btn('drill', `${I.cards} ${plural(am.cards, 'combat card')}`, { cls: 'primary', off: p.coins < 1, data: 'data-k="cards"' }), ...straight(st, 1), btn('cancel', 'Back', { cls: 'ghost' }));
  } else if (D.col === 2) {
    say(p.coins ? '<b>Barter</b> for $1' : '<b>Barter</b> costs $1, and you have nothing');
    if (D.pick === 'goods') btns.push(btn('barter', D.goods.length < 2 ? `Choose ${plural(2 - D.goods.length, 'good')}` : 'Barter', { cls: 'primary', off: D.goods.length < 2, data: 'data-k="goods"', key: '↵' }), btn('cancel', 'Back', { cls: 'ghost' }));
    else btns.push(btn('goods', `${I.any} 2 goods`, { cls: 'primary', off: p.coins < 1 || !l.spots.length }), btn('barter', `${I.favour} ${am.favour} favour`, { cls: 'primary', off: p.coins < 1, data: 'data-k="favour"' }), ...straight(st, 2), btn('cancel', 'Back', { cls: 'ghost' }));
  } else if (D.col === 3) {
    const cost = Object.entries(l.upkeep);
    const poor = cost.some(([k, n]) => p[k] < n);
    say(!Object.keys(l.sites).length ? '<b>Work.</b> None of your workers are out on the land' : `<b>Work</b> up to ${l.limit} territories${poor ? `. You can't pay ${cost.map(([k, n]) => wordFor(k, n)).join(' and ')}` : ''}`);
    btns.push(btn('work', 'Work', { cls: 'primary', off: !D.sites?.length || poor, key: '↵' }), ...straight(st, 3), btn('cancel', 'Back', { cls: 'ghost' }));
  } else if (D.col === BLUE) {
    const [n, pay, gain] = R.BLUEPRINTS[p.blueprint];
    const poor = Object.entries(pay).some(([k, x]) => p[k] < x);
    say(`<b>${esc(n)}</b>${poor ? `. You can't pay ${Object.entries(pay).map(([k, x]) => wordFor(k, x)).join(' and ')}` : ''}`);
    btns.push(btn('invent', gain.any && D.goods.length < gain.any ? `Choose ${plural(gain.any - D.goods.length, 'good')}` : 'Start it up', { cls: 'primary', off: poor || D.goods.length < (gain.any || 0) || (needsPlace(st) && !l.gifts.length), key: '↵' }), btn('longmarch', 'Just the long march'), btn('cancel', 'Back', { cls: 'ghost' }));
  } else {
    say('<b>Your turn.</b> Pick a column');
    if (reveal) btns.push(reveal);
    if (!l.cols.some((i) => canUse(l, p, i))) { say('None of them can do anything for you just now'); btns.push(btn('rest', 'Let the turn go by')); }
    return l.cols.concat(p.last != null && !l.cols.includes(p.last) ? [p.last] : []).sort().map((i) => {
      const c = i < 4 ? column(p, i) : null;
      return `<button data-g="col" data-i="${i}" ${l.cols.includes(i) ? '' : 'disabled'}><span>${i < 4 ? I[c.top] : I.cog}${i < 4 ? TOP[c.top][0] : esc(R.BLUEPRINTS[p.blueprint][0])}</span><small class="${c && l.short[i] === 0 ? 'ok' : ''}">${c ? `${BOTTOM[c.bottom]} ${Math.min(p.stores[c.good], c.cost)}/${c.cost}` : 'long march'}</small></button>`;
    }).join('');
  }
  return '';
}
/** Is there anything at all to do in this column? */
function canUse(l, p, i) {
  if (i === 0 || i === BLUE || l.short[i] === 0) return true;
  return i === 3 ? Object.keys(l.sites).length > 0 && Object.entries(l.upkeep).every(([k, n]) => p[k] >= n) : p.coins > 0;
}
const straight = (st, i) => (st.legal.short[i] === 0 ? [btn('straight', `Skip to ${BOTTOM[column(mine(st), i).bottom]}`, { data: `data-i="${i}"` })] : []);

// ===================================================================== input
function selectAt(h, st) { // pick up one of your units
  const l = st.legal;
  const here = unitsAt(mine(st), h).filter((u) => l.moves?.[u]);
  D.load = {};
  D.riders = [];
  D.sure = null;
  if (!here.length) { D.sel = D.unit = null; return false; }
  D.sel = h;
  const big = here.filter((u) => u[0] !== 'W');
  D.unit = here.length === 1 || !big.length ? here[0] : big.length === 1 && here.length === 1 ? big[0] : null;
  return true;
}

function tap(h) {
  const st = D.st;
  const m = live(st);
  if (!m) return;
  const l = st.legal;
  const look = () => { D.info = D.info === h ? null : h; };
  if (!l || ['battle', 'meet', 'blueprint'].includes(l.kind)) { look(); repaint(); return; }
  const act = doing(st);
  if (act) {
    if ((act === 'raise' && l.spots.includes(h)) || (act === 'build' && l.lots.includes(h))) D.at = h;
    else look();
  } else if (m.phase === 'pick' && D.col === 3) {
    if (!(h in l.sites)) { ctx.toast('Tap a territory where your workers stand'); return; }
    D.sites = D.sites.includes(h) ? D.sites.filter((x) => x !== h) : [...D.sites, h];
    trimSites(st);
    D.hands = null;
  } else if (m.phase === 'pick' && (D.col === 2 || D.col === BLUE)) {
    if ((D.col === BLUE ? l.gifts : l.spots).includes(h)) D.at = h;
    else look();
  } else if (l.moves && Object.keys(l.moves).length) {
    if (D.unit && l.moves[D.unit].includes(h)) { step(h); return; }
    if (D.sel === h && D.unit) { D.unit = null; D.sel = null; if (m.phase === 'pick') D.col = null; } else if (selectAt(h, st)) { if (m.phase === 'pick') D.col = 0; } else { if (D.unit) ctx.toast(`It can't get to ${land(h)} in one step`); D.unit = D.sel = null; look(); }
  } else look();
  repaint();
}

function step(h) {
  const others = occupants(h).filter(([p, u]) => !isMe(p.id) && u.length);
  if (others.length && D.sure !== h) { D.sure = h; repaint(); return; }
  const goods = Object.fromEntries(Object.entries(D.load).filter(([, n]) => n));
  send('move', { unit: D.unit, to: h, goods, riders: D.riders });
}

function trimSites(st) { // the mill is free; past the limit, the oldest choice goes
  const l = st.legal;
  const mill = Object.entries(live(st).buildings).find(([, [p, k]]) => p === st.me && k === 'mill')?.[0];
  let rest = D.sites.filter((h) => h !== mill);
  if (rest.length > l.limit) rest = rest.slice(-l.limit);
  D.sites = [...rest, ...(D.sites.includes(mill) ? [mill] : [])];
}

function choose(i) {
  const st = D.st;
  const l = st.legal;
  if (!l?.cols?.includes(i)) return;
  const was = D.col;
  Object.assign(D, fresh());
  if (was === i) return; // tapping it again puts it back
  D.col = i;
  if (i === 3) { // everything, if everything fits; otherwise the busiest places
    D.sites = Object.keys(l.sites).sort((a, b) => l.sites[a] - l.sites[b]);
    trimSites(st);
  }
  if (i === 0) { const spots = new Set(Object.keys(l.moves).map((u) => mine(st).units[u])); if (spots.size === 1) selectAt([...spots][0], st); }
}

function go(what) {
  const st = D.st;
  const l = st.legal;
  if (!l) return;
  const m = live(st);
  const p = mine(st);
  const act = doing(st);
  switch (what) {
    case 'fight': send('fight', { n: m.battle.n, might: D.might, cards: D.cards.map((i) => m.hand[i]) }); break;
    case 'meet': send('meet', { option: D.option, goods: D.goods.map(([g]) => g) }); break;
    case 'blueprint': send('blueprint', { which: D.pick }); break;
    case 'work': send('work', { at: D.sites, ...(births(st) && D.hands != null ? { hands: D.hands } : {}) }); break;
    case 'invent': send('invent', { goods: D.goods.map(([g]) => g), at: place(st) }); break;
    case 'do': {
      const done = spent(p, act);
      const pay = total(D.pay) ? D.pay : undefined; // otherwise the server takes it from the fullest piles
      if (act === 'refit') send('refit', { cog: done ? null : D.cog, onto: done ? null : D.onto, pay });
      else if (act === 'raise') send('raise', { at: done ? null : D.at, talent: done ? null : D.pick, pay });
      else if (act === 'build') send('build', { at: done ? null : D.at, kind: done ? null : D.pick, pay });
      else send('enlist', { onto: done ? null : D.onto, gift: done ? null : D.gift, pay });
      break;
    }
    default: send(what);
  }
}

export function onClick(t) {
  const st = D.st;
  const g = t.dataset.g;
  const k = t.dataset.k;
  const i = Number(t.dataset.i);
  const m = live(st);
  const l = st.legal;
  switch (g) {
    case 'hex': if (D.dragged) { D.dragged = false; return true; } tap(t.dataset.h); return true;
    case 'zoom': { const { w, h } = host(); zoomAt(D.view.k * (t.dataset.d === '1' ? 1.4 : 1 / 1.4), w / 2, h / 2); return true; }
    case 'peek': D.peek = D.peek === t.dataset.p ? null : t.dataset.p; D.mat = false; break;
    case 'mat': D.mat = !D.mat; D.peek = null; break;
    case 'closemat': D.mat = false; D.peek = null; break;
    case 'col': if (l) { choose(i); D.mat = false; } break;
    case 'straight': { const b = column(mine(st), i).bottom; Object.assign(D, fresh(), { act: b, mat: false }); oneSpot(st, b); break; }
    case 'cancel': if (D.sure) D.sure = null; else if (D.pick === 'goods') Object.assign(D, { pick: null, goods: [], at: null }); else Object.assign(D, fresh()); break;
    case 'unit': D.unit = k; D.load = {}; D.riders = []; break;
    case 'load': { const most = m.goods[D.sel][k]; D.load = { ...D.load, [k]: ((D.load[k] || 0) + 1) % (most + 1) }; break; }
    case 'ride-on': { const crew = unitsAt(mine(st), D.sel).filter((u) => u[0] === 'W'); const n = (D.riders.length + 1) % (crew.length + 1); D.riders = crew.slice(0, n); break; }
    case 'load-all': {
      const any = total(D.load) + D.riders.length;
      D.load = any ? {} : { ...(m.goods[D.sel] || {}) };
      const carries = D.unit[0] === 'M' || (D.unit === 'L' && mine(st).people === 'wind');
      D.riders = any || !carries ? [] : unitsAt(mine(st), D.sel).filter((u) => u[0] === 'W');
      break;
    }
    case 'sure': step(D.sure); return true;
    case 'hands': D.hands = clamp((D.hands ?? births(st)) + Number(t.dataset.d), 0, births(st)); break;
    case 'goods': D.pick = 'goods'; D.goods = []; break;
    case 'good': D.goods = [...D.goods, [k, D.col === 2 ? place(st) : null]]; sfx.tally?.(); break;
    case 'ungood': D.goods = D.goods.filter((_, j) => j !== i); break;
    case 'cog': D.cog = D.cog === k ? null : k; break;
    case 'onto': D.onto = D.onto === k ? null : k; break;
    case 'gift': D.gift = D.gift === k ? null : k; break;
    case 'repick': D.pick = null; break;
    case 'talent': D.pick = Number(k); oneSpot(st, 'raise'); break;
    case 'kind': D.pick = k; oneSpot(st, 'build'); break;
    case 'print': D.pick = k; break;
    case 'answer': D.option = i; D.goods = []; break;
    case 'dial': D.might = clamp(D.might + Number(t.dataset.d), 0, l.max); break;
    case 'ccard': D.cards = D.cards.includes(i) ? D.cards.filter((x) => x !== i) : [...D.cards, i].slice(-l.cards); sfx.card(); break;
    case 'paymode': D.pay = {}; break;
    case 'payfrom': { const n = Number(t.dataset.n); const room = Number(t.dataset.max) - total(D.pay); const now = D.pay[k] || 0; D.pay = { ...D.pay, [k]: now < n && room > 0 ? now + 1 : 0 }; if (!D.pay[k]) delete D.pay[k]; break; }
    case 'wages': case 'skip': go(g); return true;
    case 'longmarch': go('ride'); return true;
    case 'drill': send('drill', { take: k }); return true;
    case 'barter': send('barter', k === 'favour' ? { take: 'favour' } : { take: 'goods', goods: D.goods.map(([x]) => x), at: D.goods.map(([, h]) => h) }); return true;
    case 'reveal': send('reveal', { which: t.dataset.a }); return true;
    case 'rest': send('rest', { col: l.cols[0] }); return true;
    case 'fight': case 'meet': case 'blueprint': case 'work': case 'invent': case 'do': go(g); return true;
    case 'people': ctx.send({ t: 'people', people: st.room.picks?.[st.me] === k ? null : k }); return true;
    case 'bots': ctx.send({ t: 'settings', settings: { robots: clamp(st.room.settings.robots + Number(t.dataset.d), 0, 6 - st.players.length) } }); return true;
    case 'takeover': { const p = row(t.dataset.p); if (confirm(`Lead the ${folk(p).name} for the rest of the game?`)) ctx.send({ t: 'takeover', seat: p.id }); return true; }
    case 'claim': ctx.send({ t: 'claim', seat: st.room.save?.claims[t.dataset.p] === st.me ? null : t.dataset.p }); return true;
    case 'dropsave': ctx.send({ t: 'dropsave' }); return true;
    case 'load': $('#co-file').click(); return true;
    case 'save': ctx.send({ t: 'save' }); return true;
    case 'back': ctx.send({ t: 'back' }); return true;
    case 'reset-scores': if (confirm('Reset everyone\'s wins to zero?')) ctx.send({ t: 'reset' }); return true;
    default: return false;
  }
  repaint();
  return true;
}
function oneSpot(st, act) { // nothing to choose if there's only one place for it
  const spots = act === 'raise' ? st.legal.spots : act === 'build' ? st.legal.lots : [];
  if (spots.length === 1) [D.at] = spots;
}

export function onKey(e) {
  if (e.typing || !D?.st || !live()) return false;
  const st = D.st;
  const l = st.legal;
  const k = e.key.toLowerCase();
  if (k === '+' || k === '=' || k === '-') { const { w, h } = host(); zoomAt(D.view.k * (k === '-' ? 1 / 1.3 : 1.3), w / 2, h / 2); return true; }
  if (k === 'escape') { if (D.peek || D.mat) { D.peek = null; D.mat = false; } else if (live().phase === 'pick' || D.sure) Object.assign(D, fresh()); else { D.unit = D.sel = null; } repaint(); return true; }
  if (!l) return false;
  if (l.kind === 'pick' && '12345'.includes(k)) { choose(Number(k) - 1); repaint(); return true; }
  if (l.kind === 'battle' && (k === 'arrowup' || k === 'arrowright' || k === 'arrowdown' || k === 'arrowleft')) { D.might = clamp(D.might + (k === 'arrowup' || k === 'arrowright' ? 1 : -1), 0, l.max); repaint(); return true; }
  if (k === 'enter') {
    if (e.target.tagName === 'BUTTON' && !e.target.closest('.co-tray, .co-mat, .co-cols')) return false;
    const b = $('#co-actions .btn.primary:not(:disabled)');
    if (b && $$n('#co-actions .btn.primary') === 1) { onClick(b); return true; }
  }
  if (k === 'e' && ['top', 'gift', 'bottom'].includes(l.kind)) { go('skip'); return true; }
  return false;
}
const $$n = (s) => document.querySelectorAll(s).length;

// ===================================================================== time & size
export function tick(now) {
  const st = D?.st;
  const el = $('#co-timer');
  if (!st || !el) return;
  const m = live(st);
  const on = m?.deadline && st.room.status === 'playing' && !st.room.paused && !onClock(m).some((p) => !p || row(p).bot || row(p).gone);
  const left = on ? Math.max(0, Math.ceil((m.deadline - now) / 1000)) : null;
  el.textContent = st.room.paused ? 'Paused' : st.room.idle ? 'Frozen' : left != null ? (left >= 60 ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : `${left}s`) : '';
  el.classList.toggle('hurry', left != null && left <= 15 && !!st.legal);
}

export function layout() {
  const el = $('#co-map');
  if (!el || !D) return;
  const { w, h } = host();
  if (w < 40 || h < 40) return;
  const was = D.box;
  const whole = !D.view || D.view.k <= D.fit * 1.01; // showing all of it: keep it that way
  D.box = { w, h };
  D.fit = fitK();
  if (whole || !D.moved || D.view.k < D.fit) { cancelAnimationFrame(D.raf); D.view = firstView(); }
  else settle(Object.assign(D.view, { x: D.view.x + (w - was.w) / 2, y: D.view.y + (h - was.h) / 2 }));
  applyView();
}

// ===================================================================== saves
function downloadSave(file, name) {
  try {
    const url = URL.createObjectURL(new Blob([JSON.stringify(file)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = name || 'colossus-save.json';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    ctx.toast('Saved. Load the file in any Colossus lobby to carry on', 'ok');
  } catch { ctx.toast('Couldn\'t save the file on this device', 'err'); }
}

async function onFile(input) {
  const file = input.files?.[0];
  input.value = '';
  if (!file || !D) return;
  const bad = () => ctx?.toast('That isn\'t a Colossus save file', 'err');
  if (file.size > 1e6) { bad(); return; }
  let bytes;
  let gz = false;
  try {
    const text = await file.text();
    if (JSON.parse(text)?.format !== 'felt-colossus-save') { bad(); return; }
    bytes = new TextEncoder().encode(text);
    if (window.CompressionStream) {
      bytes = new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer());
      gz = true;
    }
  } catch { bad(); return; }
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  const b64 = btoa(bin);
  const size = 6000;
  const of = Math.ceil(b64.length / size);
  const id = Math.random().toString(36).slice(2, 10);
  for (let n = 0; n < of; n++) {
    if (!D || !ctx) return;
    D.upload = { n, of };
    if (D.st) renderMid(D.st);
    if (!ctx.send({ t: 'loadpart', id, n, of, gz, data: b64.slice(n * size, (n + 1) * size) })) break;
    if (n > 20) await new Promise((r) => { setTimeout(r, 120); }); // stay under the server's message limit
  }
  if (D) { D.upload = null; if (D.st) renderMid(D.st); }
}

// ===================================================================== side panel
export const extraTab = {
  label: 'Guide',
  html(st) {
    const m = live(st);
    const [sn, sd, pays] = m ? R.SURVEYS[m.survey] : [];
    const now = m ? `<h3>This game: ${esc(sn)}</h3><p>${esc(sd)}: ${[1, 2, 3, 4].map((n) => `${n} → $${pays[n]}`).join(', ')}.</p>
      <table><thead><tr><th>If it ended now</th><th>Coins</th><th>${I.star}</th><th>Worth</th></tr></thead><tbody>${[...m.players].sort((a, b) => b.score - a.score).map((p) => `<tr><td><i class="co-dot" style="--c:${COLOUR[p.people]}"></i>${esc(who(p.id))}</td><td>${p.coins}</td><td>${p.stars.length}</td><td><b>$${p.score}</b></td></tr>`).join('')}</tbody></table>` : '';
    return `<div class="co-guide">${now}
      <h3>Your turn</h3><ol><li>Pick a column, but never the one you used last turn.</li><li>Take its <b>top</b> action, then its <b>bottom</b> action if you can pay. Either one is optional.</li><li>Goods stay out on the map. You can spend whatever lies on territories you control, and so can anybody who takes them.</li></ol>
      <h3>Top actions</h3><dl>${R.TOPS.map((t) => `<dt>${I[t]}${TOP[t][0]}</dt><dd>${esc(TOP[t][1])}</dd>`).join('')}</dl><p>Work costs 1 might with four or more workers out, 1 favour as well from six, and $1 as well with all eight.</p>
      <h3>Bottom actions</h3><dl>${R.BOTTOMS.map((b) => `<dt>${I[b]}${BOTTOM[b]}</dt><dd>${esc(DOES[b])}. Costs ${R.COST_IN[b]}.</dd>`).join('')}</dl>
      <h3>Getting about</h3><p>One space a move. Rivers stop everybody until you raise the walker that fords them, and nobody walks onto a lake without a talent for it. From a railway station you can move to any other. Only your leader meets strangers. A leader who reaches the Colossus brings out a blueprint: a fifth column.</p>
      <h3>Trouble</h3><p>Walk into someone's workers and they run home, but you lose 1 favour for each. Walk into their leader or a walker and you fight: both sides secretly dial 0 to 7 might and may add one card for each leader or walker there. The attacker wins ties, both pay, and the loser goes home.</p>
      <h3>The end</h3><p>Six stars and it's over, that very moment. Stars come from: ${Object.values(R.STARS).map((s) => s.toLowerCase()).join(', ')} (up to two battles).</p>
      <table><thead><tr><th>Favour</th><th>Each star</th><th>Each territory</th><th>Every 2 goods</th></tr></thead><tbody>${R.TIERS.map(([top, a, b, c], i) => `<tr><td>${i ? R.TIERS[i - 1][0] + 1 : 0}–${top}</td><td>$${a}</td><td>$${b}</td><td>$${c}</td></tr>`).join('')}</tbody></table>
      <p>The Colossus counts as ${R.HEART_WORTH} territories. Most money wins.</p>
      ${m ? `<h3>The nations</h3>${m.players.map((p) => `<p><i class="co-dot" style="--c:${COLOUR[p.people]}"></i><b>${esc(folk(p).name)}</b> (${esc(who(p.id))}). ${esc(folk(p).power[1])} ${R.TALENTS[p.people].map((_, i) => `<b>${esc(talentText(p.people, i)[0])}:</b> ${esc(talentText(p.people, i)[1])}`).join(' ')}</p>`).join('')}` : ''}
      <p class="hint">Keys: 1 to 5 pick a column, Enter confirms, E ends, Esc goes back.</p></div>`;
  },
};

export function playerRow(p, st) {
  const r = live(st)?.players.find((x) => x.id === p.id);
  return { status: [r ? `${folk(r).name}, ${plural(r.stars.length, 'star')}` : p.spectating ? 'watching' : p.people ? R.PEOPLES[p.people].name : ''], nums: `<div class="zero">${winsText(p)}</div>` };
}
export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${winsText(r)}</div>` };
}

export function hostButtons(st) {
  const r = st.room;
  const few = !r.save && st.players.length + r.settings.robots < 2;
  const out = [];
  if (r.status === 'lobby') out.push(`<button class="btn primary small" data-act="start" ${few ? 'disabled' : ''}>Start game</button>`);
  if (r.status === 'playing') out.push(r.paused ? '<button class="btn primary small" data-act="resume">Resume</button>' : '<button class="btn small" data-act="pause">Pause</button>', '<button class="btn small" data-g="save">Save game</button>', '<button class="btn danger small" data-act="end">End game</button>');
  if (r.status === 'over') out.push('<button class="btn primary small" data-act="start">Play again</button>', '<button class="btn small" data-g="load">Load a saved game</button>');
  if (r.status !== 'playing' && r.game_no) out.push('<button class="btn ghost small" data-g="reset-scores">Reset scores</button>');
  return out.join('');
}

export function overModal(st) {
  const m = st.match;
  if (!m || m.phase !== 'over' || st.room.save) return null;
  const won = m.winner === st.me;
  const name = (pid) => (pid === st.me ? 'You' : who(pid));
  const rows = m.table.map((r, i) => {
    const p = row(r.id, st);
    return `<tr class="${r.id === m.winner ? 'first' : ''}"><td><i class="co-dot" style="--c:${COLOUR[p.people]}"></i>${m.winner ? `${i + 1}. ` : ''}${esc(who(r.id))}${r.id === st.me ? ' <small class="me">(you)</small>' : ''}<br><small class="fv" title="${esc(folk(p).name)}, favour ${p.favour}">${esc(folk(p).name)} ${I.favour}${p.favour}</small></td><td>${r.coins}</td><td>${r.from_stars}<br><small>${r.stars} × ${r.per[0]}</small></td><td>${r.from_lands}<br><small>${r.lands} × ${r.per[1]}</small></td><td>${r.from_goods}<br><small>${r.goods >> 1} ${r.goods >> 1 === 1 ? 'pair' : 'pairs'} × ${r.per[2]}</small></td><td>${r.from_survey}</td><td><b>$${r.total}</b></td></tr>`;
  }).join('');
  const win = m.winner && row(m.winner, st);
  // a narrow phone shows the picture, anything wider the word
  const head = [['Coins', I.coins], ['Stars', I.star], ['Land', '<svg class="co-i" viewBox="0 0 24 24"><path d="M12 2l8.7 5v10L12 22l-8.7-5V7z"/></svg>'], ['Goods', I.any], ['Survey', I.build, R.SURVEYS[m.survey][1]]]
    .map(([t, pic, tip]) => `<th title="${esc(tip || t)}"><i aria-hidden="true">${pic}</i><span>${t}</span></th>`).join('');
  return {
    key: `${st.room.code}-colossus-${st.room.game_no}`,
    html: `${win ? `<div class="co-crown" style="--c:${COLOUR[win.people]}">${beast(win.people)}</div>` : ''}<h2>${m.winner ? (won ? 'The valley is yours' : `${esc(name(m.winner))} wins the valley`) : 'The game is called off'}</h2>
      <p class="sub">${win ? `${esc(folk(win).name)}, with $${m.table[0].total}` : 'Nobody gets the win'} · ${plural(m.round_no, 'round')}</p>
      <div class="co-scroll"><table class="standings"><thead><tr><th>Nation</th>${head}<th>Total</th></tr></thead><tbody>${rows}</tbody></table></div>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  const p = live(st) && st.room.status === 'playing' && mine(st);
  return p && !p.gone ? 'Leave the game? A robot takes over your nation. If you come back, you can take over from a robot.' : 'Leave the room?';
}
