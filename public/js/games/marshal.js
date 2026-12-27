// Marshal: claim the map, raise armies, roll the dice, take the world.
// The map is drawn as SVG (js/marshal/board.js has the shapes), so it always works;
// js/three/marshal.js puts carved land, playing pieces and rolling dice underneath it.
import { $, clamp, dieHTML, esc, initials, setHTML, storage } from '../util.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { plural, winsText } from '../match.js';
import {
  CONTINENTS, IDS, LAKES, LANDS, LANES, SIGNS, SIZE, at, bestSet, borders, boxOf, contOf, fixedValue, isSet, members,
  missionProgress, missionText, nameOf as land, near, odds, pale, pathOf, reach, shapeOf,
} from '../marshal/board.js';

export const COLOURS = [['#b4514e', 'Crimson'], ['#4c7ca3', 'Harbour blue'], ['#6c9152', 'Moss'], ['#cc9c43', 'Ochre'], ['#86669f', 'Plum'], ['#cbbfae', 'Ivory']];
const NEUTRAL = 'neutral';
const GREY = '#77706a';
const TINT = { na: '#b39a63', la: '#a96f58', eu: '#718ba5', af: '#a18563', as: '#7f9669', oc: '#8f799d' };
const GOALS = ['World conquest', 'Secret missions', 'Capitals'];
const SETUPS = ['Claim territories in turn', 'Deal them out', 'Deal and place for me'];
const KIND = { foot: 'Foot', horse: 'Horse', cannon: 'Cannon', wild: 'Wild' };
const [W, H] = SIZE;

const icon = (body, box = 24) => `<svg class="ma-i" viewBox="0 0 ${box} ${box}" aria-hidden="true">${body}</svg>`;
const I = {
  land: icon('<path d="M5 21V4M5 4.500h12l-3 4 3 4H5" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'),
  foot: icon('<circle cx="12" cy="6.500" r="3.600"/><path d="M9.300 10.500h5.400l1.700 7.500H7.600zM6 19h12v2.500H6z"/>'),
  horse: icon('<path d="M7 21.500h11v-2.300H7zM8 18c0-3.500 2.600-4.800 3-7.300l-3.700 1.700L5.600 10l4.200-5.200L10 2.500l2.300 1.700C16 5 17.800 8.500 17.300 18z"/>'),
  cannon: icon('<path d="M3 9.500L17.500 5l1.800 5L7 14.500z"/><circle cx="8.500" cy="16.500" r="4.200"/><path d="M12 17.500l9 2.300v1.700H9z"/>'),
  wild: icon('<path d="M12 2.500l2.700 6.200 6.800.6-5.100 4.500 1.500 6.700L12 17l-5.900 3.500 1.500-6.700-5.100-4.500 6.800-.6z"/>'),
  card: icon('<rect x="6" y="3.500" width="12" height="17" rx="2" fill="none" stroke="currentColor" stroke-width="2"/>'),
  star: icon('<path d="M12 2.500l2.700 6.200 6.800.6-5.100 4.500 1.500 6.700L12 17l-5.900 3.500 1.500-6.700-5.100-4.500 6.800-.6z"/>'),
};

export const meta = {
  id: 'marshal',
  title: 'Marshal',
  icon: '🎖️',
  blurb: 'World conquest the classic way: raise armies, roll the dice, hold continents, cash in cards. Play for the whole world, a secret mission, or every capital. Friends, robots, or both.',
  players: '1–6 players + robots',
  get minPlayers() { return D?.st?.room.settings.robots ? 1 : 2; },
  startLabel: 'Go to war',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Changes apply from the next game (the turn timer right away).',
  fields: [
    { key: 'goal', label: 'How to win', type: 'select', def: 0, options: GOALS.map((g, i) => [i, g]) },
    { key: 'setup', label: 'Setup', type: 'select', def: 0, options: [[0, 'Claim in turn (classic)'], [1, 'Deal the territories'], [2, 'Deal and place (fastest)']] },
    { key: 'robots', label: 'Robots', type: 'select', def: 0, options: [0, 1, 2, 3, 4, 5].map((n) => [n, n ? plural(n, 'robot') : 'None']) },
    { key: 'skill', label: 'Robot skill', type: 'select', def: 1, options: [[0, 'Easy'], [1, 'Normal'], [2, 'Hard']] },
    { key: 'turn_seconds', label: 'Time per move', type: 'select', def: 90, options: [[45, '45 sec'], [90, '90 sec'], [180, '3 min'], [0, 'No limit']] },
    { key: 'rounds', label: 'Game length', type: 'select', def: 0, options: [[0, 'Until someone wins'], [8, '8 rounds'], [12, '12 rounds'], [20, '20 rounds']] },
    { key: 'chunk', label: 'Armies placed at a time', type: 'select', def: 1, more: true, options: [[1, '1 (classic)'], [3, '3'], [5, '5']] },
    { key: 'rising', label: 'Card sets are worth more each time (4, 6, 8, 10, 12, 15, 20…)', type: 'check', def: true, more: true },
    { key: 'linked', label: 'Fortify along any chain of your own territories, not just next door', type: 'check', def: false, more: true },
    { key: 'defence', label: 'Defenders choose how many dice to roll (otherwise always as many as allowed)', type: 'check', def: false, more: true },
  ],
  validate() { return null; },
};

const ROOT_HTML = `
  <div class="ma-wrap">
    <div class="ma-armies" id="ma-armies"></div>
    <div class="ma-map" id="ma-map">
      <svg class="ma-svg" id="ma-svg"></svg>
      <svg class="ma-svg ma-marks" id="ma-marks"></svg>
      <div class="ma-battle hidden" id="ma-battle"></div>
      <div class="ma-hand hidden" id="ma-hand"></div>
      <div class="ma-zoom">
        <button class="icon-btn" data-g="zoom" data-d="1" title="Zoom in" aria-label="Zoom in">+</button>
        <button class="icon-btn" data-g="zoom" data-d="-1" title="Zoom out" aria-label="Zoom out">−</button>
        <button class="icon-btn" data-g="tints" id="ma-tints" title="Colour by continent (C)" aria-label="Colour by continent">◐</button>
      </div>
      <div class="ma-mid hidden" id="ma-mid"></div>
    </div>
  </div>`;
const DOCK_HTML = `
  <div class="dock-inner ma-dock">
    <div class="ma-steps" id="ma-steps"></div>
    <div class="dock-status" id="ma-status"></div>
    <div class="ma-row" id="ma-row"><div class="ma-slide hidden" id="ma-slide"></div><div class="actions" id="ma-actions"></div></div>
  </div>`;

let ctx = null;
let D = null;

export function mount(c) {
  ctx = c;
  D = {
    st: null, view: null, from: null, to: null, puts: {}, nputs: {}, step: 1, picks: [], n: null, dice: null, tints: false, spot: null,
    peek: null, battle: null, battleAt: 0, arrow: null, handOpen: storage.get('felt.ma.hand', innerWidth > 720 && innerHeight > 520), key: '', pointers: new Map(), sliding: false, grew: {},
  };
  c.root.innerHTML = ROOT_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = '<span class="pill" id="ma-pill"></span><span class="pill subtle" id="ma-pill2"></span>';
  buildMap();
  const map = $('#ma-map');
  map.addEventListener('pointerdown', onDown);
  map.addEventListener('pointermove', onMove);
  for (const e of ['pointerup', 'pointercancel', 'pointerleave']) map.addEventListener(e, onUp);
  map.addEventListener('wheel', onWheel, { passive: false });
  map.addEventListener('contextmenu', onContext);
  c.dock.addEventListener('input', onSlide);
  c.dock.addEventListener('pointerdown', (e) => { if (e.target.type === 'range') D.sliding = true; });
  D.up = () => { if (D?.sliding) { D.sliding = false; if (D.st) renderDock(D.st); } };
  window.addEventListener('pointerup', D.up);
  D.fx = open3D(map, 'marshal', {});
  D.size = new ResizeObserver(() => layout()); // the armies bar and the dock change the map's height
  D.size.observe(map);
}

export function unmount() {
  clearTimeout(D?.battleT);
  cancelAnimationFrame(D?.raf);
  if (D) window.removeEventListener('pointerup', D.up);
  D?.size.disconnect();
  D?.fx.close();
  D = null;
  ctx = null;
}

// ===================================================================== helpers
const live = (st) => (st?.match && st.room.status !== 'lobby' ? st.match : null);
const owner = (r) => D.st.match.map[r][0];
const count = (r) => D.st.match.map[r][1];
const myself = (st = D.st) => st.match?.players.find((p) => p.id === st.me);
const legal = (kind) => { const l = D.st?.legal; return l && (!kind || l.kind === kind) ? l : null; };
const hasEnemy = (r) => near(r).some((n) => owner(n) !== owner(r));
const total = (o) => Object.values(o).reduce((a, b) => a + b, 0);

function who(pid) {
  if (pid === NEUTRAL) return 'the neutral army';
  return D.st.room.robots?.[pid] || ctx.nameOf(pid, D.st);
}
function colour(pid) {
  if (pid === NEUTRAL) return GREY;
  const c = D.st.room.colours?.[pid];
  return c == null ? '#8d8378' : COLOURS[c][0];
}
function send(t, extra = {}) {
  const m = D.st.match;
  return ctx.send({ t, seq: m?.seq, round: m?.round, ...extra });
}
function clearPicks() {
  D.from = D.to = D.n = D.dice = D.spot = D.info = null;
  D.puts = {};
  D.nputs = {};
  D.picks = [];
}

export function seatEl(pid) { return document.querySelector(`.ma-army[data-p="${pid}"]`); }

export function title(st) {
  const l = st.legal;
  return l ? (l.kind === 'defend' ? '● Under attack!' : '● Your turn') : null;
}

// ===================================================================== the map
function buildMap() {
  const all = IDS.map((r) => [r, shapeOf(r)]);
  $('#ma-svg').innerHTML = `<g id="ma-world">
    <path class="ma-under" d="${all.map(([, d]) => d).join('')}" transform="translate(0 7)"/>
    <g class="ma-lanes">${Object.entries(LANES).map(([k, [a, b, c, d]]) => `<path d="M${a} ${b}L${c} ${d}" data-lane="${k}"/>`).join('')}
      <path d="M${at('ala')[0] - 125} ${at('ala')[1] + 6}H-40M${W - 58} ${at('ala')[1] - 18}H${W + 40}"/></g>
    <g class="ma-signs">${Object.entries(SIGNS).map(([c, [x, y]]) => `<g data-c="${c}" transform="translate(${x} ${y})"><text class="n">${esc(CONTINENTS[c][0])}</text><text class="b" y="25">+${CONTINENTS[c][1]}</text></g>`).join('')}</g>
    <g class="ma-lands">${all.map(([r, d]) => `<path id="ma-l-${r}" data-g="land" data-r="${r}" d="${d}"><title>${esc(land(r))}</title></path>`).join('')}</g>
    <path class="ma-lakes" d="${LAKES.map((l) => pathOf(l)).join('')}"/>
    <path class="ma-lines" d="${borders(false)}"/>
    <path class="ma-lines wide" d="${borders(true)}"/>
    <g id="ma-arrow"></g>
  </g>`;
  $('#ma-marks').innerHTML = IDS.map((r) => `<g id="ma-m-${r}" class="ma-mark" data-g="land" data-r="${r}">
    <circle class="hit" r="19"/><g class="badge"><rect/><text class="num"></text></g><text class="plus"></text><text class="name">${esc(land(r))}</text></g>`).join('');
}

function host() {
  const el = $('#ma-map');
  return { w: el.clientWidth, h: el.clientHeight };
}
function fitK() {
  const { w, h } = host();
  return Math.min((w - 16) / W, (h - 16) / H);
}
/** Keep the map on screen: centred when it's smaller than the window, never dragged out of sight. */
function settle(v) {
  const { w, h } = host();
  const mw = W * v.k;
  const mh = H * v.k;
  v.x = mw <= w ? (w - mw) / 2 : clamp(v.x, w - mw - 24, 24);
  v.y = mh <= h ? (h - mh) / 2 : clamp(v.y, h - mh - 24, 24);
  return v;
}
function firstView() {
  const { w, h } = host();
  const fit = fitK();
  const k = fit >= 0.42 ? fit : clamp((h - 16) / H, 0.42, 0.56); // on a phone, start closer and let them drag
  return settle({ k, x: (w - W * k) / 2, y: (h - H * k) / 2 });
}
function applyView() {
  const v = D.view;
  if (!v) return;
  $('#ma-world').setAttribute('transform', `translate(${v.x} ${v.y}) scale(${v.k})`);
  const map = $('#ma-map');
  const size = clamp(8 + 9.5 * v.k, 9.5, 21);
  map.style.setProperty('--fs', `${size}px`);
  map.classList.toggle('far', v.k < 0.6);
  for (const r of IDS) {
    const [x, y] = at(r);
    $(`#ma-m-${r}`).setAttribute('transform', `translate(${v.x + x * v.k} ${v.y + y * v.k})`);
  }
  if (D.battle) cover();
  syncFx();
}
function zoomAt(k, px, py) {
  const v = D.view;
  const to = clamp(k, fitK(), 3);
  const f = to / v.k;
  D.view = settle({ k: to, x: px - (px - v.x) * f, y: py - (py - v.y) * f });
  D.moved = true;
  applyView();
}
/** Bring a territory into view if it's off screen (phones). */
function show(r) {
  const { w, h } = host();
  const v = D.view;
  if (!v || !r || v.k <= fitK() * 1.01 || D.pointers.size) return;
  const [x, y] = at(r);
  const sx = v.x + x * v.k;
  const sy = v.y + y * v.k;
  if (sx > 50 && sx < w - 50 && sy > 50 && sy < h - 70) return;
  const goal = settle({ k: v.k, x: w / 2 - x * v.k, y: h / 2 - y * v.k });
  const start = { ...v };
  D.moved = true;
  const t0 = performance.now();
  cancelAnimationFrame(D.raf);
  const step = (now) => {
    if (!D) return;
    const t = Math.min(1, (now - t0) / 320);
    const e = 1 - (1 - t) ** 3;
    D.view = { k: v.k, x: start.x + (goal.x - start.x) * e, y: start.y + (goal.y - start.y) * e };
    applyView();
    if (t < 1) D.raf = requestAnimationFrame(step);
  };
  D.raf = requestAnimationFrame(step);
}

// --------------------------------------------------------------- dragging and zooming
function spot(e) {
  const b = $('#ma-map').getBoundingClientRect();
  return { x: e.clientX - b.left, y: e.clientY - b.top };
}
function onDown(e) {
  if (e.target.closest('.ma-hand, .ma-zoom, .ma-mid, .ma-battle button')) return;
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
  const p = spot(e);
  const dx = p.x - D.grab.x;
  const dy = p.y - D.grab.y;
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
  if (e.target.closest('.ma-hand, .ma-mid')) return;
  e.preventDefault();
  const p = spot(e);
  zoomAt(D.view.k * Math.exp(-clamp(e.deltaY, -60, 60) * 0.006), p.x, p.y);
}
function onContext(e) { // right click takes an army back while placing
  const r = e.target.closest('[data-r]')?.dataset.r;
  if (!r || !(D.puts[r] || D.nputs[r])) return;
  e.preventDefault();
  takeBack(r);
}

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  const pm = prev && live(prev);
  if (!m) { clearPicks(); D.battle = null; return; }
  const key = `${st.room.game_no}|${m.turn}|${m.phase}|${m.round}|${st.legal ? 1 : 0}`;
  if (key !== D.key) {
    const [, turn, phase] = D.key.split('|');
    const war = ['attack', 'defend', 'occupy'];
    const same = turn === m.turn && m.turn === st.me && war.includes(phase) && war.includes(m.phase);
    const { from, to } = D;
    clearPicks();
    if (same) Object.assign(D, { from, to }); // still the same attack: don't make them pick it again
    else D.peek = null;
    D.key = key;
  }
  const b = m.battle;
  if (b && b.n !== D.took && m.phase === 'attack') { // carry on from the land just taken
    D.took = b.n;
    if (pm && b.won && b.att === st.me && m.map[b.to][1] > 1 && near(b.to).some((n) => m.map[n][0] !== st.me)) { D.from = b.to; D.to = null; }
  }
  if (m.phase === 'attack' && D.from && (m.map[D.from][0] !== st.me || m.map[D.from][1] < 2)) D.from = D.to = null;
  if (D.to && m.phase === 'attack' && m.map[D.to][0] === st.me) D.to = null;
  if (m.phase === 'reinforce' && total(D.puts) > m.deploy) D.puts = {};
  D.picks = D.picks.filter((c) => m.hand?.some(([id]) => id === c));
  if (!pm) { D.battle = null; D.seen = m.battle?.n || 0; D.grew = {}; return; }

  // what just happened, for the eye and the ear
  D.grew = {};
  for (const r of IDS) if (m.map[r][1] > pm.map[r][1] && m.map[r][0] === pm.map[r][0] && m.placed[r]) D.grew[r] = m.map[r][1] - pm.map[r][1];
  if (m.battle && m.battle.n !== D.seen) {
    D.seen = m.battle.n;
    D.battle = m.battle;
    D.battleAt = Date.now();
    clearTimeout(D.battleT);
    D.battleT = setTimeout(() => { if (D) { D.battle = null; renderBattle(D.st); drawArrow(D.st); syncFx(); } }, m.battle.att === st.me ? 4200 : 2600);
    sfx.rattle();
    if (m.battle.def === st.me && m.battle.won) sfx.fold();
    else if (m.battle.won) setTimeout(() => sfx.slam(), 420);
    if (m.battle.att !== st.me) show(m.battle.to);
  } else if (Object.keys(D.grew).length) {
    sfx.clack();
    if (!st.legal) show(Object.keys(D.grew)[0]);
  } else if (m.phase === 'claim' && m.seq !== pm.seq) sfx.clack();
  if ((m.hand?.length || 0) > (pm.hand?.length || 0)) sfx.card();
  if (m.sets > pm.sets) sfx.gain();
  if (m.out.length > pm.out.length) (m.out.at(-1).pid === st.me ? sfx.lose : sfx.allin)();
  if (m.phase === 'over' && pm.phase !== 'over') (m.winner === st.me ? sfx.win : sfx.gavel)();
  if (st.legal && !prev.legal) { ctx.yourTurn(); if (st.legal.kind === 'defend') show(st.legal.to); }
}

export function onEvent() {}
export function onError() {}
export function onLook() { if (D?.st) render(D.st); }

// ===================================================================== render
export function render(st) {
  D.st = st;
  if (!D.view) layout();
  const m = live(st);
  $('#ma-pill').textContent = m ? `Round ${m.round_no}${m.rounds ? ` of ${m.rounds}` : ''}` : GOALS[st.room.settings.goal];
  $('#ma-pill2').textContent = m ? (st.room.settings.rising && m.next_set ? `Next set: ${m.next_set} armies` : GOALS[['world', 'missions', 'capitals'].indexOf(m.goal)]) : SETUPS[st.room.settings.setup];
  renderArmies(st);
  renderBattle(st); // before the map: the 3D dice land on this card's dice
  renderMap(st);
  renderHand(st);
  renderMid(st);
  renderDock(st);
}

function renderArmies(st) {
  const m = live(st);
  const el = $('#ma-armies');
  el.classList.toggle('hidden', !m);
  if (!m) return;
  const rows = m.players.map((p) => {
    const pl = st.players.find((x) => x.id === p.id);
    const on = m.turn === p.id && m.phase !== 'over';
    const flags = [p.bot ? '<small title="Robot">bot</small>' : '', p.gone ? '<small title="Left; a robot leads their army">left</small>' : '', pl && !pl.connected ? '<small>offline</small>' : pl?.away ? '<small>away</small>' : ''].join('');
    const early = ['claim', 'place'].includes(m.phase);
    return `<button class="ma-army${on ? ' on' : ''}${p.alive ? '' : ' out'}${D.spot === p.id ? ' lit' : ''}" data-g="army" data-p="${p.id}" style="--c:${colour(p.id)}" title="Show ${esc(who(p.id))}'s territories">
      <i>${esc(initials(who(p.id)))}</i>
      <span class="n"><b>${esc(who(p.id))}</b>${flags}</span>
      <span class="s">${p.alive ? `<span title="Territories">${I.land}${p.lands}</span><span title="Armies">${I.foot}${p.armies}</span>${early ? `<span title="Still to place">+${p.pool}</span>` : `<span title="Cards">${I.card}${p.cards}</span><span class="in" title="Armies next turn">+${p.income}</span>`}` : 'Defeated'}</span>
    </button>`;
  });
  el.dataset.n = rows.length;
  setHTML(el, rows.join(''));
}

function targets(st) {
  /** Which territories can be tapped, and why: 'can' (pick this one), 'hit' (attack or move here). */
  const out = {};
  const l = st.legal;
  const m = live(st);
  if (!l || !m) return out;
  const mine = IDS.filter((r) => owner(r) === st.me);
  const set = (list, cls) => { for (const r of list) out[r] = cls; };
  if (l.kind === 'claim') set(IDS.filter((r) => !owner(r)), 'can');
  if (l.kind === 'place') {
    if (total(D.puts) < l.n) set(mine, 'can');
    if (total(D.nputs) < l.neutral) set(IDS.filter((r) => owner(r) === NEUTRAL), 'can');
  }
  if (l.kind === 'capital') set(mine, 'can');
  if (l.kind === 'reinforce' && !l.trade && total(D.puts) < l.n) set(mine, 'can');
  if (l.kind === 'attack') {
    set(mine.filter((r) => count(r) > 1 && hasEnemy(r)), 'can');
    if (D.from) set(near(D.from).filter((n) => owner(n) !== st.me), 'hit');
  }
  if (l.kind === 'fortify') {
    if (!D.from) set(mine.filter((r) => count(r) > 1 && reach(r, owner, m.linked).size), 'can');
    else set([...reach(D.from, owner, m.linked)], 'hit');
  }
  return out;
}

function renderMap(st) {
  const m = live(st);
  const can = targets(st);
  const map = $('#ma-map');
  map.classList.toggle('choosing', Object.keys(can).length > 0);
  $('#ma-tints').classList.toggle('on', D.tints);
  const looks = {};
  for (const r of IDS) {
    const o = m?.map[r][0];
    const c = D.tints || !o ? TINT[contOf(r)] : colour(o);
    looks[r] = c;
    const el = $(`#ma-l-${r}`);
    const dim = D.spot && o !== D.spot;
    const cls = [can[r] || '', r === D.from ? 'from' : '', r === D.to ? 'to' : '', m && !o ? 'free' : '', !m ? 'idle' : '', dim ? 'dim' : ''].filter(Boolean).join(' ');
    if (el.getAttribute('class') !== cls) el.setAttribute('class', cls);
    if (el.dataset.c !== c) { el.dataset.c = c; el.style.setProperty('--c', c); }
    const mark = $(`#ma-m-${r}`);
    const n = m ? m.map[r][1] : 0;
    const plus = D.puts[r] || D.nputs[r] || 0;
    const cap = m?.players.find((p) => p.capital === r);
    const text = n ? String(n + plus) : '';
    const key = `${text}|${plus}|${o}|${cap ? cap.id : ''}|${can[r] || ''}|${dim}|${o && colour(o)}`;
    if (mark.dataset.k === key) continue;
    mark.dataset.k = key;
    mark.setAttribute('class', `ma-mark ${mark.classList.contains('under') ? 'under ' : ''}${can[r] || ''}${plus ? ' staged' : ''}${dim ? ' dim' : ''}${cap ? ' capital' : ''}${o ? '' : ' free'}`);
    mark.style.setProperty('--c', o ? colour(o) : 'transparent');
    mark.style.setProperty('--w', Math.max(1.75, 0.75 + 0.62 * (text.length + (cap ? 1.4 : 0))));
    mark.querySelector('.num').textContent = (cap ? '★' : '') + text;
    mark.querySelector('.plus').textContent = plus ? `+${plus}` : '';
  }
  for (const [r, n] of Object.entries(D.grew)) grow(r, n);
  D.grew = {};
  for (const g of document.querySelectorAll('.ma-signs g')) {
    const c = g.dataset.c;
    const first = m && m.map[members(c)[0]][0];
    const held = first && members(c).every((r) => m.map[r][0] === first) ? first : null;
    g.style.setProperty('--c', held && held !== NEUTRAL ? colour(held) : '');
    g.classList.toggle('held', !!held && held !== NEUTRAL);
  }
  D.looks = looks;
  drawArrow(st);
  syncFx();
}

/** A little "+3" that rises off the board. */
function grow(r, n) {
  const mark = $(`#ma-m-${r}`);
  const t = document.createElementNS('http://www.w3.org/2000/svg', 'text');
  t.setAttribute('class', 'ma-rise');
  t.textContent = `+${n}`;
  mark.appendChild(t);
  setTimeout(() => t.remove(), 1300);
}

function drawArrow(st) {
  const m = live(st);
  let a = null;
  let b = null;
  let c = 'var(--gold)';
  if (m && D.battle && Date.now() - D.battleAt < 2600) { a = D.battle.from; b = D.battle.to; c = colour(D.battle.att); }
  if (m && D.from && D.to) { a = D.from; b = D.to; c = colour(st.me); }
  else if (m && !st.legal && m.last_move && m.last_move.at === m.seq - 1) { a = m.last_move.from; b = m.last_move.to; c = colour(m.map[b][0]); }
  if (!a || !b) { setHTML($('#ma-arrow'), ''); return; }
  const line = (x0, y0, x1, y1, head = true) => {
    const d = Math.hypot(x1 - x0, y1 - y0) || 1;
    const bend = Math.min(40, d * 0.16);
    const mx = (x0 + x1) / 2 - ((y1 - y0) / d) * bend * Math.sign(x1 - x0 || 1) * -1;
    const my = (y0 + y1) / 2 - Math.abs((x1 - x0) / d) * bend;
    const ang = Math.atan2(y1 - my, x1 - mx);
    const gap = Math.min(28, d * 0.3); // stop short of the counter
    const tip = [x1 - Math.cos(ang) * gap, y1 - Math.sin(ang) * gap];
    const wing = (s) => `${tip[0] - Math.cos(ang - s) * 17} ${tip[1] - Math.sin(ang - s) * 17}`;
    return `<path class="l" d="M${x0} ${y0}Q${mx} ${my} ${tip[0]} ${tip[1]}"/>${head ? `<path class="h" d="M${tip[0] + Math.cos(ang) * 5} ${tip[1] + Math.sin(ang) * 5}L${wing(0.55)}L${wing(-0.55)}Z"/>` : ''}`;
  };
  const [x0, y0] = at(a);
  const [x1, y1] = at(b);
  let html;
  if (Math.abs(x0 - x1) > W * 0.6) { // Alaska and Kamchatka: off one edge, in from the other
    const left = x0 < x1;
    html = line(x0, y0, left ? -40 : W + 40, y0 - 10, false) + line(left ? W + 40 : -40, y1 - 10, x1, y1);
  } else html = line(x0, y0, x1, y1);
  setHTML($('#ma-arrow'), `<g style="--c:${c}">${html}</g>`);
}

function syncFx() {
  if (!D?.fx || !D.view) return;
  const m = live(D.st);
  const armies = {};
  if (m) for (const r of IDS) if (m.map[r][1]) armies[r] = [m.map[r][1] + (D.puts[r] || D.nputs[r] || 0), colour(m.map[r][0])];
  D.fx.sync({
    view: D.view, looks: D.looks || {}, armies, from: D.from, to: D.to,
    battle: D.battle && { n: D.battle.n, roll: D.battle.rolls.at(-1), colour: colour(D.battle.att), rounds: D.battle.rounds },
  });
}

// ----------------------------------------------------------------- battle card
function renderBattle(st) {
  const el = $('#ma-battle');
  const b = live(st) && D.battle;
  el.classList.toggle('hidden', !b);
  if (!b) { setHTML(el, ''); cover(); return; }
  const [att, dfn] = b.rolls.at(-1);
  const dice = (list, side) => list.map((v, i) => {
    const other = (side === 'a' ? dfn : att)[i];
    const lost = other != null && (side === 'a' ? v <= other : att[i] > v);
    return dieHTML(v, `is3d roll${lost ? ' lost' : ''}`).replace('<span ', `<span data-side="${side}" `);
  }).join('');
  setHTML(el, `<div class="dice" data-n="${b.n}"><span class="a${pale(colour(b.att)) ? ' pale' : ''}" style="--c:${colour(b.att)}">${dice(att, 'a')}</span><span class="d">${dice(dfn, 'd')}</span></div>
    <div class="t"><span class="dot" style="--c:${colour(b.att)}"></span><b>${esc(who(b.att))}</b><em>−${b.lost[0]}</em><span class="v">${land(b.from)} → ${land(b.to)}</span><em>−${b.lost[1]}</em><b>${esc(b.def === NEUTRAL ? 'Neutral' : who(b.def))}</b><span class="dot" style="--c:${colour(b.def)}"></span></div>
    <div class="r">${b.won ? `${esc(land(b.to))} falls` : b.rounds > 1 ? 'The defenders hold' : ''}${b.rounds > 1 ? ` · ${b.rounds} rolls` : ''}</div>`);
  cover();
}
/** Counters under the dice tray step aside while it's there. */
function cover() {
  const tray = $('#ma-battle .dice');
  const box = tray && { x: tray.parentElement.offsetLeft - tray.parentElement.offsetWidth / 2 + tray.offsetLeft, y: tray.parentElement.offsetTop + tray.offsetTop, w: tray.offsetWidth, h: tray.offsetHeight };
  for (const r of IDS) {
    const [x, y] = at(r);
    const px = D.view.x + x * D.view.k;
    const py = D.view.y + y * D.view.k + 14;
    $(`#ma-m-${r}`).classList.toggle('under', !!box && px > box.x - 10 && px < box.x + box.w + 10 && py > box.y - 12 && py < box.y + box.h + 12);
  }
}

// ----------------------------------------------------------------- cards and mission
function cardHTML([id, kind], picked) {
  const wild = kind === 'wild';
  const box = wild ? null : boxOf(id);
  const mine = !wild && owner(id) === D.st.me;
  const pad = box && Math.max(box[2], box[3]) * 0.06;
  return `<button class="ma-card k-${kind}${picked ? ' on' : ''}" data-g="card" data-id="${id}" title="${wild ? 'Wild: goes with any two' : `${esc(land(id))}${mine ? ' (yours: 2 extra armies there)' : ''}`}">
    ${wild ? `<span class="shape w">${I.wild}</span>` : `<svg class="shape" viewBox="${box[0] - pad} ${box[1] - pad} ${box[2] + pad * 2} ${box[3] + pad * 2}" preserveAspectRatio="xMidYMid meet"><path d="${shapeOf(id)}"/></svg>`}
    ${mine ? '<em>+2</em>' : ''}<span class="cn">${wild ? 'Wild' : esc(land(id))}</span><span class="ck">${I[kind]}${KIND[kind]}</span></button>`;
}

function setWorth(st, ids) {
  const m = st.match;
  return m.next_set || fixedValue(m.hand.filter(([id]) => ids.includes(id)));
}
function suggestion(st) {
  const m = st.match;
  return bestSet(m.hand || [], (r) => m.map[r]?.[0] === st.me, (s) => m.next_set || fixedValue(s));
}

/** Open as the player left it, but tucked away while they attack or move: it covers part of the map. */
function handOpen(st) {
  if (st.legal?.trade) return true;
  return D.peek ?? (D.handOpen && !['attack', 'occupy', 'fortify'].includes(st.legal?.kind));
}

function renderHand(st) {
  const m = live(st);
  const el = $('#ma-hand');
  const p = m && myself(st);
  if (!m || !p?.alive || m.phase === 'over' || (!m.hand?.length && !m.mission)) { el.classList.add('hidden'); setHTML(el, ''); return; }
  el.classList.remove('hidden');
  const l = legal('reinforce'); // l.cards: may trade now, l.trade: has to
  const open = handOpen(st);
  el.classList.toggle('closed', !open);
  const hand = m.hand || [];
  const best = suggestion(st);
  const picked = hand.filter(([id]) => D.picks.includes(id));
  const ok = isSet(picked);
  let html = `<button class="ma-tab" data-g="hand">${I.card}<b>${hand.length}</b> ${hand.length === 1 ? 'card' : 'cards'}${m.mission ? ` · ${I.star} Mission` : ''}${best ? '<span class="set">set</span>' : ''}<span class="arr">${open ? '▾' : '▴'}</span></button>`;
  if (open) {
    if (m.mission) {
      const bits = missionProgress(m.mission, st.me, m.map).map(([t, a, b]) => `<span class="${a >= b ? 'done' : ''}">${esc(t)} ${a}/${b}</span>`).join('');
      html += `<div class="ma-mission"><b>Your secret mission</b>${esc(missionText(m.mission, who))}${m.mission.was ? `<small>${m.mission.was === st.me ? 'Your first card named you, so this one counts instead.' : `${esc(who(m.mission.was))} is already beaten, so this counts instead.`}</small>` : ''}<div>${bits}</div></div>`;
    }
    if (hand.length) html += `<div class="ma-cards">${hand.map((c) => cardHTML(c, D.picks.includes(c[0]))).join('')}</div>`;
    if (l?.cards && hand.length >= 3) {
      html += `<div class="ma-trade">${ok ? `<button class="btn primary small" data-g="trade">Trade for ${setWorth(st, D.picks)} armies</button>` : best ? `<button class="btn small" data-g="suggest">Pick my best set (${setWorth(st, best)} armies)</button>` : '<span class="hint">No set yet: three alike, or one of each</span>'}</div>`;
    }
  }
  setHTML(el, html);
}

// ----------------------------------------------------------------- lobby
function renderMid(st) {
  const el = $('#ma-mid');
  const lobby = st.room.status === 'lobby';
  el.classList.toggle('hidden', !lobby);
  if (!lobby) { setHTML(el, ''); return; }
  const s = st.room.settings;
  const mineC = st.room.colours?.[st.me];
  const taken = Object.fromEntries(Object.entries(st.room.colours || {}).filter(([p]) => st.players.some((x) => x.id === p)).map(([p, c]) => [c, p]));
  const robots = Math.min(s.robots, 6 - st.players.length);
  const isHost = ctx.isHost(st);
  const rows = st.players.map((p) => `<li><i style="--c:${st.room.colours?.[p.id] != null ? colour(p.id) : 'transparent'}"></i>${esc(p.name)}${p.id === st.me ? ' <small>you</small>' : ''}</li>`).join('')
    + Array.from({ length: Math.max(0, robots) }, () => '<li class="bot"><i></i>Robot</li>').join('');
  setHTML(el, `${ctx.lobbyBox(st)}
    <div class="ma-lobby">
      <div><h4>Your colour</h4><div class="ma-colours">${COLOURS.map(([c, n], i) => `<button data-g="colour" data-c="${i}" style="--c:${c}" class="${mineC === i ? 'on' : ''}" ${taken[i] && taken[i] !== st.me ? 'disabled' : ''} title="${n}${taken[i] && taken[i] !== st.me ? ` (${esc(who(taken[i]))})` : ''}" aria-label="${n}"></button>`).join('')}</div></div>
      <div><h4>Armies${isHost ? `<span class="ma-bots">Robots <button class="btn small ghost" data-g="bots" data-d="-1" ${s.robots ? '' : 'disabled'} aria-label="One robot fewer">−</button><b>${robots < 0 ? 0 : robots}</b><button class="btn small ghost" data-g="bots" data-d="1" ${st.players.length + s.robots < 6 ? '' : 'disabled'} aria-label="One robot more">+</button></span>` : ''}</h4><ul>${rows}</ul></div>
      <p>${GOALS[s.goal]} · ${SETUPS[s.setup].toLowerCase()}${s.rounds ? ` · ${s.rounds} rounds` : ''}${st.players.length + s.robots === 2 ? ' · with a neutral army, as there are two of you' : ''}</p>
    </div>`);
}

// ----------------------------------------------------------------- dock
const STEPS = [['reinforce', 'Reinforce'], ['attack', 'Attack'], ['fortify', 'Fortify']];

function renderDock(st) {
  if (D.sliding) return; // don't redraw a slider under someone's finger
  const m = live(st);
  const l = st.legal;
  const bits = [];
  const btns = [];
  let slide = '';
  const stage = { occupy: 'attack', defend: 'attack' }[m?.phase] || m?.phase;
  const k = STEPS.findIndex(([id]) => id === stage);
  setHTML($('#ma-steps'), m && k >= 0 ? STEPS.map(([, t], i) => `<span class="${i === k ? 'on' : i < k ? 'done' : ''}">${t}</span>`).join('') : '');
  const p = m && myself(st);
  const row = st.players.find((x) => x.id === st.me);
  if (!m) {
    if (ctx.isHost(st)) bits.push('<span>Pick a colour, add robots if you like, and start when everyone\'s in</span>');
    else bits.push('<span>Waiting for the host to start</span>');
  } else if (m.phase === 'over') {
    bits.push(`<span>${m.winner ? `<b>${esc(who(m.winner))}</b> wins` : 'Game over'}</span>`);
    if (ctx.isHost(st)) btns.push('<button class="btn primary" data-act="start">Play again</button>');
  } else if (row?.away && p?.alive) {
    bits.push('<span>You\'re away, so the table is holding your ground for you</span>');
    btns.push('<button class="btn primary" data-g="back">I\'m back</button>');
  } else if (l) {
    slide = dockTurn(st, m, l, bits, btns) || '';
    bits.push('<span class="timer-text" id="ma-timer"></span>');
  } else {
    const free = p ? [] : m.players.filter((x) => (x.bot || x.gone) && x.alive);
    if (!p) bits.push(`<span>You're watching${free.length ? '. Lead a robot\'s army?' : ''}</span>`);
    else if (!p.alive) bits.push('<span>You\'re out of the war</span>');
    const doing = { claim: 'is claiming a territory', place: 'is placing armies', capital: 'is choosing a capital', reinforce: 'is raising armies', attack: 'is attacking', occupy: 'is moving in', fortify: 'is fortifying', defend: 'is attacking' }[m.phase];
    if (m.phase === 'defend') bits.push(`<span><b>${esc(who(m.map[m.defence.to][0]))}</b> is picking dice to defend ${esc(land(m.defence.to))}</span>`);
    else bits.push(`<span><i class="ma-dot" style="--c:${colour(m.turn)}"></i><b>${esc(who(m.turn))}</b> ${doing}</span>`);
    bits.push('<span class="timer-text" id="ma-timer"></span>');
    for (const b of free) btns.push(`<button class="btn small ma-lead" data-g="takeover" data-p="${b.id}" title="Lead ${esc(who(b.id))}'s army"><i class="ma-dot" style="--c:${colour(b.id)}"></i>${esc(who(b.id))}</button>`);
    if (D.info && !D.spot) bits.push(`<span class="ma-info">${infoText(D.info)}</span>`);
  }
  setHTML($('#ma-status'), bits.join(''));
  setHTML($('#ma-actions'), btns.join(''));
  $('#ma-row').classList.toggle('live', !!m && !!p?.alive && m.phase !== 'over'); // keeps its height, so the map never jumps
  $('#ma-slide').classList.toggle('hidden', !slide);
  setHTML($('#ma-slide'), slide);
  ctx.tick();
}

function infoText(r) {
  const o = owner(r);
  return `<b>${esc(land(r))}</b> · ${o ? `${esc(o === NEUTRAL ? 'neutral' : who(o))}, ${plural(count(r), 'army', 'armies')}` : 'unclaimed'}`;
}

function slider(min, max, value, label) {
  return `<span class="lab" id="ma-slab">${label(value)}</span>
    <button class="btn small ghost" data-g="n" data-d="-1" aria-label="One fewer">−</button>
    <input type="range" id="ma-range" min="${min}" max="${max}" value="${value}" aria-label="Armies">
    <button class="btn small ghost" data-g="n" data-d="1" aria-label="One more">+</button>`;
}
const occupyLabel = (l) => (n) => `<b>${n}</b> to ${esc(land(l.to))}, <b>${count(l.from) + l.min - n}</b> stay`;
const fortLabel = (n) => `<b>${n}</b> to ${esc(land(D.to))}, <b>${count(D.from) - n}</b> stay`;

function dockTurn(st, m, l, bits, btns) {
  const say = (html) => bits.push(`<span>${html}</span>`);
  if (l.kind === 'claim') {
    const left = IDS.filter((r) => !owner(r)).length;
    say(`<b>Claim a territory.</b> ${plural(left, 'territory', 'territories')} free`);
  } else if (l.kind === 'place') {
    const left = l.n - total(D.puts);
    const nl = l.neutral - total(D.nputs);
    say(`<b>Place ${left ? plural(left, 'army', 'armies') : 'done'}</b>${nl > 0 ? ` and ${plural(nl, 'neutral army', 'neutral armies')}` : ''} · ${plural(myself(st).pool, 'army', 'armies')} left to place in all`);
    if (total(D.puts) + total(D.nputs)) btns.push('<button class="btn" data-g="undo">Undo</button>');
  } else if (l.kind === 'capital') {
    say(D.from ? `<b>${esc(land(D.from))}</b> as your capital? Nobody sees it until everyone has chosen` : '<b>Choose your capital.</b> Lose it and you can still win it back, but someone who holds them all wins');
    if (D.from) btns.push(`<button class="btn primary" data-g="capital">Make it my capital</button>`);
  } else if (l.kind === 'reinforce') {
    const left = l.n - total(D.puts);
    if (l.trade) {
      const own = isSet(m.hand.filter(([id]) => D.picks.includes(id)));
      const set = own ? D.picks : suggestion(st);
      say('<b>You hold too many cards.</b> Trade a set first');
      if (set) btns.push(`<button class="btn primary" data-g="trade">Trade ${own ? 'these' : 'my best set'} for ${setWorth(st, set)} armies <kbd>↵</kbd></button>`);
    }
    else {
      say(left ? `<b>Place ${plural(left, 'army', 'armies')}</b> on your territories` : '<b>All placed.</b> Send them in?');
      if (left > 4) for (const n of [1, 5, 10].filter((v) => v === 1 || v <= left)) btns.push(`<button class="btn small ma-step${D.step === n ? ' on' : ''}" data-g="step" data-n="${n}">+${n} a tap</button>`);
      if (total(D.puts)) {
        btns.push('<button class="btn" data-g="undo">Undo</button>');
        btns.push(`<button class="btn primary" data-g="deploy">${left ? `Send ${total(D.puts)} now` : 'Send them'} <kbd>↵</kbd></button>`);
      } else if (l.cards && suggestion(st) && !D.picks.length) btns.push(`<button class="btn" data-g="suggest">Trade a card set</button>`);
    }
  } else if (l.kind === 'attack') {
    if (D.from && D.to) {
      const a = count(D.from);
      const most = Math.min(3, a - 1);
      const n = Math.min(D.dice || most, most);
      say(`<b>${esc(land(D.from))}</b> (${a}) against <b>${esc(land(D.to))}</b> (${count(D.to)}) · <b class="ma-odds">${Math.round(odds(a, count(D.to)) * 100)}%</b> to take it`);
      btns.push(`<span class="ma-dicepick" role="group" aria-label="Dice">${[1, 2, 3].map((v) => `<button data-g="dice" data-n="${v}" class="${v === n ? 'on' : ''}" ${v > most ? 'disabled' : ''} title="Roll ${plural(v, 'die', 'dice')}">${v}</button>`).join('')}</span>`);
      btns.push(`<button class="btn primary" data-g="attack">Roll ${plural(n, 'die', 'dice')} <kbd>↵</kbd></button>`);
      btns.push('<button class="btn" data-g="blitz" title="Keep rolling until you win or can\'t go on">All in <kbd>A</kbd></button>');
    } else if (D.from) say(`Attack from <b>${esc(land(D.from))}</b>: pick a neighbour`);
    else say('<b>Attack?</b> Tap one of yours, or an enemy beside it');
    btns.push(`<button class="btn${D.from && D.to ? ' ghost' : ''}" data-g="stop">${D.from && D.to ? 'Stop' : 'Done attacking'} <kbd>E</kbd></button>`);
  } else if (l.kind === 'occupy') {
    const n = clamp(D.n ?? l.max, l.min, l.max);
    say(`<b>${esc(land(l.to))} is yours.</b> How many move in?`);
    btns.push('<button class="btn primary" data-g="occupy">Move in <kbd>↵</kbd></button>');
    return slider(l.min, l.max, n, occupyLabel(l));
  } else if (l.kind === 'fortify') {
    if (D.from && D.to) {
      const n = clamp(D.n ?? count(D.from) - 1, 1, count(D.from) - 1);
      say(`<b>Fortify</b> ${esc(land(D.to))} from ${esc(land(D.from))}. That ends your turn`);
      btns.push('<button class="btn primary" data-g="fortify">Move <kbd>↵</kbd></button><button class="btn ghost" data-g="endturn">Skip</button>');
      return slider(1, count(D.from) - 1, n, fortLabel);
    }
    say(D.from ? `Move armies from <b>${esc(land(D.from))}</b> to…` : '<b>One last move?</b> Pick where to take armies from');
    btns.push('<button class="btn primary" data-g="endturn">End turn <kbd>E</kbd></button>');
  } else if (l.kind === 'defend') {
    say(`<b>${esc(who(m.turn))}</b> attacks <b>${esc(land(l.to))}</b> with ${plural(l.dice, 'die', 'dice')}. You have ${plural(count(l.to), 'army', 'armies')} there`);
    for (let n = l.most; n >= 1; n--) btns.push(`<button class="btn${n === l.most ? ' primary' : ''}" data-g="defend" data-n="${n}">Defend with ${plural(n, 'die', 'dice')}</button>`);
  }
  return '';
}

function onSlide(e) {
  if (e.target.id !== 'ma-range') return;
  D.n = Number(e.target.value);
  const l = legal('occupy');
  $('#ma-slab').innerHTML = (l ? occupyLabel(l) : fortLabel)(D.n);
}

// ===================================================================== input
function repaint() {
  renderMap(D.st);
  renderHand(D.st);
  renderDock(D.st);
}

function takeBack(r) {
  for (const o of [D.puts, D.nputs]) if (o[r]) { o[r] -= 1; if (!o[r]) delete o[r]; }
  repaint();
}

function tap(r) {
  const st = D.st;
  const m = live(st);
  if (!m) return;
  const l = st.legal;
  D.spot = null;
  if (!l) { D.info = D.info === r ? null : r; renderMap(st); renderDock(st); return; } // just looking
  const mine = owner(r) === st.me;
  if (l.kind === 'claim') {
    if (owner(r)) ctx.toast(`${land(r)} is taken`); else send('claim', { at: r });
    return;
  }
  if (l.kind === 'place') {
    if (mine && total(D.puts) < l.n) D.puts[r] = (D.puts[r] || 0) + 1;
    else if (owner(r) === NEUTRAL && total(D.nputs) < l.neutral) D.nputs[r] = (D.nputs[r] || 0) + 1;
    else { ctx.toast(mine ? 'Now one for the neutral army (grey)' : 'Pick one of your own territories'); return; }
    if (total(D.puts) === l.n && total(D.nputs) === l.neutral) send('place', { puts: D.puts, ...(l.neutral ? { neutral: D.nputs } : {}) });
  } else if (l.kind === 'capital') {
    if (!mine) { ctx.toast('Your capital has to be one of your own'); return; }
    D.from = r;
  } else if (l.kind === 'reinforce') {
    if (l.trade) { ctx.toast('Trade a set of cards first'); return; }
    if (!mine) { ctx.toast('New armies go on your own territories'); return; }
    const n = Math.min(D.step, l.n - total(D.puts));
    if (n > 0) { D.puts[r] = (D.puts[r] || 0) + n; sfx.tally(); }
  } else if (l.kind === 'attack') {
    if (mine) {
      D.from = D.from === r || count(r) < 2 || !hasEnemy(r) ? null : r;
      if (!D.from && count(r) < 2) ctx.toast('You need at least 2 armies there to attack');
      D.to = null;
    } else {
      if (!D.from || !near(D.from).includes(r)) { // tapping an enemy first: bring the biggest neighbour
        const best = near(r).filter((n) => owner(n) === st.me && count(n) > 1).sort((a, b) => count(b) - count(a))[0];
        if (!best) { ctx.toast(`None of your armies can reach ${land(r)}`); return; }
        D.from = best;
      }
      D.to = D.to === r ? null : r;
      D.dice = null;
    }
  } else if (l.kind === 'fortify') {
    if (!mine) return;
    if (D.from && reach(D.from, owner, m.linked).has(r)) { D.to = r; D.n = null; }
    else if (D.from === r) D.from = D.to = null;
    else if (count(r) > 1 && reach(r, owner, m.linked).size) { D.from = r; D.to = null; D.n = null; }
    else ctx.toast(count(r) > 1 ? 'Nowhere to go from there' : 'One army always has to stay behind');
  }
  repaint();
}

function go(what) {
  const l = D.st.legal;
  if (!l) return;
  switch (what) {
    case 'deploy': if (total(D.puts)) send('deploy', { puts: D.puts }); break;
    case 'attack': if (D.from && D.to) send('attack', { from: D.from, to: D.to, dice: Math.min(D.dice || 3, 3, count(D.from) - 1) }); break;
    case 'blitz': if (D.from && D.to) send('blitz', { from: D.from, to: D.to, keep: 1 }); break;
    case 'occupy': send('occupy', { n: clamp(D.n ?? l.max, l.min, l.max) }); break;
    case 'fortify': if (D.from && D.to) send('fortify', { from: D.from, to: D.to, n: clamp(D.n ?? count(D.from) - 1, 1, count(D.from) - 1) }); break;
    case 'trade': { // with nothing picked, the best set goes
      const picked = isSet(D.st.match.hand.filter(([id]) => D.picks.includes(id)));
      send('trade', { cards: picked ? D.picks : suggestion(D.st) });
      break;
    }
    case 'capital': if (D.from) send('capital', { at: D.from }); break;
    default: send(what);
  }
}

export function onClick(t) {
  const st = D.st;
  const g = t.dataset.g;
  switch (g) {
    case 'land':
      if (D.dragged) { D.dragged = false; return true; }
      tap(t.dataset.r);
      return true;
    case 'zoom': { const { w, h } = host(); zoomAt(D.view.k * (t.dataset.d === '1' ? 1.4 : 1 / 1.4), w / 2, h / 2); return true; }
    case 'tints': D.tints = !D.tints; renderMap(st); return true;
    case 'army': D.spot = D.spot === t.dataset.p ? null : t.dataset.p; renderArmies(st); renderMap(st); return true;
    case 'hand':
      D.peek = !handOpen(st);
      if (!['attack', 'occupy', 'fortify'].includes(st.legal?.kind)) { D.handOpen = D.peek; storage.set('felt.ma.hand', D.handOpen); }
      renderHand(st);
      return true;
    case 'card': {
      const id = t.dataset.id;
      D.picks = D.picks.includes(id) ? D.picks.filter((c) => c !== id) : [...D.picks, id].slice(-3);
      renderHand(st);
      renderDock(st);
      return true;
    }
    case 'suggest': D.picks = suggestion(st) || []; D.peek = true; sfx.card(); renderHand(st); renderDock(st); return true;
    case 'step': D.step = Number(t.dataset.n); renderDock(st); return true;
    case 'undo': D.puts = {}; D.nputs = {}; repaint(); return true;
    case 'dice': D.dice = Number(t.dataset.n); renderDock(st); return true;
    case 'n': {
      const r = $('#ma-range');
      r.value = Number(r.value) + Number(t.dataset.d);
      onSlide({ target: r });
      return true;
    }
    case 'defend': send('defend', { dice: Number(t.dataset.n) }); return true;
    case 'attack': case 'blitz': case 'deploy': case 'occupy': case 'fortify': case 'trade': case 'capital': case 'stop': case 'endturn': go(g); return true;
    case 'colour': { const c = Number(t.dataset.c); ctx.send({ t: 'colour', colour: st.room.colours?.[st.me] === c ? null : c }); return true; }
    case 'bots': ctx.send({ t: 'settings', settings: { robots: clamp(st.room.settings.robots + Number(t.dataset.d), 0, 6 - st.players.length) } }); return true;
    case 'takeover': if (confirm(`Lead ${who(t.dataset.p)}'s army for the rest of the game?`)) ctx.send({ t: 'takeover', seat: t.dataset.p }); return true;
    case 'back': ctx.send({ t: 'back' }); return true;
    case 'reset-scores': if (confirm('Reset everyone\'s wins to zero?')) ctx.send({ t: 'reset' }); return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.typing || !live(D.st)) return false;
  const l = D.st.legal;
  const k = e.key.toLowerCase();
  if (k === 'c') { D.tints = !D.tints; renderMap(D.st); return true; }
  if (k === 'escape') { D.from = D.to = D.spot = null; D.puts = {}; D.nputs = {}; repaint(); return true; }
  if (k === '+' || k === '=' || k === '-') { const { w, h } = host(); zoomAt(D.view.k * (k === '-' ? 1 / 1.3 : 1.3), w / 2, h / 2); return true; }
  if (!l || (k === 'enter' && e.target.tagName === 'BUTTON')) return false;
  if (k === 'enter') {
    const next = { reinforce: l.trade || (l.cards && isSet(D.st.match.hand.filter(([id]) => D.picks.includes(id)))) ? 'trade' : 'deploy', attack: 'attack', occupy: 'occupy', fortify: 'fortify', capital: 'capital' }[l.kind];
    if (next) go(next);
    return true;
  }
  if (l.kind === 'attack') {
    if (['1', '2', '3'].includes(k)) { D.dice = Number(k); renderDock(D.st); return true; }
    if (k === 'a') { go('blitz'); return true; }
    if (k === 'e') { go('stop'); return true; }
  } else if (l.kind === 'fortify' && k === 'e') { go('endturn'); return true; }
  return false;
}

// ===================================================================== time & size
export function tick(now) {
  const st = D?.st;
  const el = $('#ma-timer');
  if (!st || !el) return;
  const m = live(st);
  const on = m?.deadline && st.room.status === 'playing' && !st.room.paused && (st.legal || st.players.some((p) => p.id === m.turn));
  const left = on ? Math.max(0, Math.ceil((m.deadline - now) / 1000)) : null;
  el.textContent = st.room.paused ? 'Paused' : st.room.idle ? 'Frozen' : left != null ? `${left}s` : '';
  el.classList.toggle('hurry', left != null && left <= 10 && !!st.legal);
}

export function layout() {
  const el = $('#ma-map');
  if (!el || !D) return;
  const { w, h } = host();
  if (w < 40 || h < 40) return;
  const was = D.box;
  D.box = { w, h };
  if (!D.view || !D.moved || D.view.k < fitK()) D.view = firstView();
  else settle(Object.assign(D.view, { x: D.view.x + (w - was.w) / 2, y: D.view.y + (h - was.h) / 2 })); // keep looking at the same spot
  applyView();
}

// ===================================================================== side panel
export const extraTab = {
  label: 'Atlas',
  html(st) {
    const m = live(st);
    const rows = Object.entries(CONTINENTS).map(([c, [n, pays]]) => {
      const lands = members(c);
      let bar = '';
      if (m) {
        const by = {};
        for (const r of lands) if (m.map[r][0]) by[m.map[r][0]] = (by[m.map[r][0]] || 0) + 1;
        bar = `<div class="ma-bar">${Object.entries(by).sort((a, b) => b[1] - a[1]).map(([p, k]) => `<i style="flex:${k};--c:${colour(p)}" title="${esc(p === NEUTRAL ? 'Neutral' : who(p))}: ${k}"></i>`).join('')}</div>`;
      }
      return `<tr><td><i class="ma-dot" style="--c:${TINT[c]}"></i>${esc(n)}${bar}</td><td>${lands.length}</td><td><b>+${pays}</b></td></tr>`;
    }).join('');
    const rising = st.room.settings.rising;
    return `<div class="ma-atlas">
      <h3>Continents</h3><table><thead><tr><th></th><th>Territories</th><th>Each turn</th></tr></thead><tbody>${rows}</tbody></table>
      <h3>Your turn</h3><ol><li><b>Reinforce.</b> A third of your territories (at least 3), plus whole continents, plus card sets.</li>
      <li><b>Attack</b> as often as you like. You roll up to 3 dice (one fewer than your armies there), they roll up to 2. Highest meets highest, and ties go to the defender.</li>
      <li><b>Fortify.</b> One move between ${st.room.settings.linked ? 'connected' : 'neighbouring'} territories, and your turn is over.</li></ol>
      <p>Take at least one territory in a turn and you draw a card. Knock someone out and their cards are yours.</p>
      <h3>Card sets</h3><p>Three alike, one of each, or any two with a wild. ${rising ? '4, 6, 8, 10, 12 and 15 armies, then 5 more every time, whoever trades.' : 'Foot 4, horse 6, cannon 8, one of each 10.'} A card showing your own territory puts 2 more armies there. With five cards you have to trade.</p>
      <h3>Chances to win a battle</h3>${oddsTable()}
      <p class="hint">Tap an army at the top to see where it stands. Press C to colour the map by continent. Pinch or scroll to zoom.</p></div>`;
  },
};
let table = '';
function oddsTable() {
  if (!table) {
    const list = [3, 5, 8, 12, 20];
    table = `<table class="ma-chances"><thead><tr><th>Attack with</th>${list.map((d) => `<th>vs ${d}</th>`).join('')}</tr></thead><tbody>${list.map((a) => `<tr><td>${a}</td>${list.map((d) => { const p = Math.round(odds(a, d) * 100); return `<td class="${p >= 60 ? 'good' : p <= 40 ? 'bad' : ''}">${p}%</td>`; }).join('')}</tr>`).join('')}</tbody></table>`;
  }
  return table;
}

export function playerRow(p, st) {
  const r = live(st)?.players.find((x) => x.id === p.id);
  return { status: [r ? (r.alive ? `${plural(r.lands, 'territory', 'territories')}, ${plural(r.armies, 'army', 'armies')}` : 'defeated') : p.spectating ? 'watching' : ''], nums: `<div class="zero">${winsText(p)}</div>` };
}
export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${winsText(r)}</div>` };
}

export function hostButtons(st) {
  const r = st.room;
  const few = st.players.length + r.settings.robots < 2;
  const out = [];
  if (r.status === 'lobby') out.push(`<button class="btn primary small" data-act="start" ${few ? 'disabled' : ''}>Start game</button>`);
  if (r.status === 'playing') out.push(r.paused ? '<button class="btn primary small" data-act="resume">Resume</button>' : '<button class="btn small" data-act="pause">Pause</button>', '<button class="btn danger small" data-act="end">End game</button>');
  if (r.status === 'over') out.push('<button class="btn primary small" data-act="start">Play again</button>');
  if (r.status !== 'playing' && r.game_no) out.push('<button class="btn ghost small" data-g="reset-scores">Reset scores</button>');
  return out.join('');
}

export function overModal(st) {
  const m = st.match;
  if (!m || m.phase !== 'over') return null;
  const won = m.winner === st.me;
  const how = { world: 'conquered the world', mission: 'completed a secret mission', capitals: 'captured every capital', rounds: `held the most territories after ${plural(m.rounds, 'round')}` }[m.won_by];
  const order = m.placings || m.order;
  const rows = order.map((pid, i) => {
    const p = m.players.find((x) => x.id === pid);
    const mission = m.missions?.[pid];
    return `<tr class="${pid === m.winner ? 'first' : ''}"><td><i class="ma-dot" style="--c:${colour(pid)}"></i>${m.winner ? `${i + 1}. ` : ''}${esc(who(pid))}${pid === st.me ? ' <small>(you)</small>' : ''}${mission ? `<br><small>${mission.done ? '✓ ' : ''}${esc(missionText(mission, who))}</small>` : ''}</td><td>${p.lands}</td><td>${p.taken}</td><td>${p.won}&nbsp;/&nbsp;${p.lost}</td><td>${p.beaten || ''}</td></tr>`;
  }).join('');
  return {
    key: `${st.room.code}-marshal-${st.room.game_no}`,
    html: `<h2>${m.winner ? (won ? 'You win the war' : `${esc(who(m.winner))} wins the war`) : 'The war is called off'}</h2>
      <p class="sub">${m.winner ? `${won ? 'You' : esc(who(m.winner))} ${how}` : 'Nobody gets the win'} · ${plural(m.round_no, 'round')}</p>
      <div class="ma-scroll"><table class="standings"><thead><tr><th>Army</th><th>Holds</th><th>Took</th><th>Beat / lost</th><th>Knocked out</th></tr></thead><tbody>${rows}</tbody></table></div>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  const p = live(st) && st.room.status === 'playing' && myself(st);
  return p?.alive ? 'Leave the war? A robot takes over your army. If you come back, you can take over from a robot.' : 'Leave the room?';
}
