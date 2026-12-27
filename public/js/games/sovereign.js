// Sovereign: a war fought on a clock. Worlds circle a dying star on five
// orbits that turn every round; you score by holding worlds at the moment they
// line up. Everyone picks two commands in secret, then the round plays out.
//
// The server only judges and remembers. The 3D sky (sovereign/scene.js, loaded
// the first time it's needed), every preview and every forecast
// (sovereign/sky.js) are worked out right here in the browser.
import { $, esc, setHTML, storage } from '../util.js';
import { simple } from '../look.js';
import { sfx } from '../sound.js';
import { reach } from '../stage.js';
import { matchHostButtons, plural } from '../match.js';
import * as sky from './sovereign/sky.js';
import { SIGIL, CMD, RES, STRUCT, ICON } from './sovereign/art.js';

export const meta = {
  id: 'sovereign',
  wide: true, // the board wants the room
  title: 'Sovereign',
  icon: '🪐',
  blurb: 'A war on a clock. Worlds circle a dying star, and you score when yours line up. Everyone plots two moves in secret, every future sky is known, and nothing is left to dice.',
  players: '1–6 players + AI Houses',
  minPlayers: 1,
  startLabel: 'Light the star',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Length and AI Houses apply from the next game; planning time changes right away.',
  fields: [
    { key: 'rounds', label: 'Game length', type: 'select', def: 12, options: [[8, '8 rounds (short)'], [12, '12 rounds'], [16, '16 rounds (long)']] },
    { key: 'ai', label: 'AI Houses', type: 'select', def: 2, options: [[0, 'None'], [1, '1'], [2, '2'], [3, '3'], [4, '4'], [5, '5']] },
    { key: 'ai_level', label: 'AI strength', type: 'select', def: 1, options: [[0, 'Easy'], [1, 'Normal'], [2, 'Hard']] },
    { key: 'turn_seconds', label: 'Planning time', type: 'select', def: 120, options: [[60, '1 min'], [90, '90 sec'], [120, '2 min'], [180, '3 min'], [300, '5 min'], [0, 'No limit']] },
  ],
  validate() { return null; },
};

const RES_COLOR = { ore: '#ffb057', ice: '#8fe3ff', gas: '#d59bff' };
const CMD_NAME = { harvest: 'Harvest', forge: 'Forge', sail: 'Sail', raise: 'Raise', turn: 'Turn' };
const CMD_HINT = {
  harvest: 'Gather resources from your worlds. The orbit nearest the star pays double.',
  forge: 'Build ships for 1 ore each. New ships can sail next round.',
  sail: 'Tap one of your worlds, then a linked world. Fleets land before the heavens turn.',
  raise: 'Pick a structure, then one of your worlds. A world holds one structure.',
  turn: 'Push an orbit one extra mark forward or back this round, for everyone.',
};
const ORBIT_NAME = ['1st orbit', '2nd orbit', '3rd orbit', '4th orbit', '5th orbit'];
const LETTERS = 'ABCDEFGHJKLM';

const ROOT_HTML = `
  <div class="sv bleed-box" id="sv">
    <canvas id="sv-sky" class="reaches" aria-label="The star system"></canvas>
    <div class="sv-tags reaches" id="sv-tags"></div>
    <div class="sv-notes reaches" id="sv-notes"></div>
    <div class="sv-caption" id="sv-caption" aria-live="polite"></div>
    <div class="sv-left"><div class="sv-houses" id="sv-houses"></div><div class="sv-goals" id="sv-goals"></div></div>
    <aside class="sv-panel hidden" id="sv-panel"></aside>
    <div class="sv-foot" id="sv-foot"><div class="sv-cast" id="sv-cast"></div><div class="sv-time" id="sv-time"></div></div>
    <button class="sv-center" id="sv-center" data-g="center" title="Reset the view" aria-label="Reset the view">${ICON.center}</button>
    <button class="sv-center sv-goalfab" data-g="goals" title="Goals" aria-label="Goals">${ICON.goal}</button>
    <div class="sv-lobby hidden" id="sv-lobby"></div>
    <div class="sv-loading" id="sv-loading">Lighting the star…</div>
    <input type="file" id="sv-file" accept=".json,application/json" hidden>
  </div>`;
const PILLS_HTML = '<span class="pill" id="sv-pill"></span><span class="pill warn hidden" id="sv-swell"></span><span class="pill hidden" id="sv-clock"></span>';

let ctx = null;
let D = null;
let RULES = storage.get('felt.sv.rules', null); // the server's tables: kept from last time, refreshed on every visit

const blank = () => ({ harvest: [], forge: {}, sail: [], raise: [], turn: [] });
function fresh() {
  return {
    st: null, m: null, G: null, scene: null, built: null, wasLobby: null, view: 0, panel: null, from: null, kind: null, hover: null, draft: blank(), draftFor: null,
    playing: null, played: null, shown: null, tags: [], letters: {}, trade: { ore: 0, ice: 0, gas: 0, to: '' }, bank: { give: null, get: null }, seenOffers: new Set(),
    auto: null, asked: 0, upload: null, skyKey: '', warned: null, choosing: false,
  };
}

// ============================================================= module lifecycle
export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = ROOT_HTML;
  c.pills.innerHTML = PILLS_HTML;
  $('#sv-file').addEventListener('change', (e) => onFile(e.target));
  openSky();
}

export function unmount() {
  D?.scene?.dispose();
  document.body.classList.remove('bleeding');
  D = null;
  ctx = null;
}

async function openSky(forceFlat = false) {
  const mine = D, on = {
    tap: onTap, frame: onFrame, caption: onCaption, note: onNote, tally: onTally, battle: onBattle,
    hover(id) { if (D && D.hover !== id) { D.hover = id; const c = $('#sv-sky'); if (c) c.style.cursor = id == null ? 'grab' : 'pointer'; } },
    lost() { ctx?.toast('The 3D view stopped, so here is the simple one'); reopenSky(true); },
  };
  let scene = null;
  mine.simple = simple();
  if (!forceFlat && !mine.simple) {
    try {
      const mod = await import('./sovereign/scene.js');
      if (D !== mine) return;
      if (mod.supported()) scene = new mod.Scene($('#sv-sky'), on);
    } catch (e) { console.warn('Sovereign: no 3D here', e); scene = null; }
  }
  document.body.classList.toggle('bleeding', !!scene);
  if (!scene) {
    const mod = await import('./sovereign/flat.js');
    if (D !== mine) return;
    // a canvas that has tried WebGL can't become a 2D one, so start from a clean one
    const old = $('#sv-sky'), c = old.cloneNode();
    old.replaceWith(c);
    scene = new mod.FlatScene(c, on);
  }
  D.scene = scene;
  $('#sv-loading').classList.add('hidden');
  D.built = null;
  layout();
  if (D.st) { D.skyKey = ''; render(D.st); }
}

function reopenSky(flat) {
  if (!D) return;
  const old = D.scene;
  D.scene = null;
  D.playing = null;
  try { old?.dispose(); } catch { /* already gone */ }
  const c = $('#sv-sky');
  c.replaceWith(c.cloneNode());
  openSky(flat);
}

export function seatEl(pid) { return document.querySelector(`.sv-house[data-pid="${CSS.escape(pid)}"]`); }
export function title(st) { return st.legal ? '● Plan your round' : null; }

export function layout() {
  const s = D?.scene;
  if (!s) return;
  D.out = document.body.classList.contains('bleeding') ? reach($('#sv')) : { t: 0, r: 0, b: 0, l: 0 };
  s.resize();
  insets();
}

const wide = () => $('#sv').clientWidth >= 720;
function insets() {
  if (!D?.scene || !$('#sv')) return;
  const lobby = !live() && (!over() || D.choosing), panel = $('#sv-panel'), open = !panel.classList.contains('hidden');
  const foot = $('#sv-foot').offsetHeight, w = wide();
  const out = D.out || { t: 0, r: 0, b: 0, l: 0 };
  const set = (i) => D.scene.setInset({ l: i.l + out.l, r: i.r + out.r, t: i.t + out.t, b: i.b + out.b });
  if (lobby) { set({ l: 0, r: 0, t: 0, b: 0 }); return; }
  set(w
    ? { l: 208, r: open ? panel.offsetWidth + 12 : 0, t: D.playing ? 46 : 0, b: Math.max(foot, 34) }
    : { l: 0, r: 0, t: $('.sv-left').offsetHeight + 4, b: Math.max(foot, 26) + (open ? panel.offsetHeight : 0) });
}

// ============================================================= the state
const live = () => !!D.m && D.st.room.status === 'playing';
const over = () => !!D.m && D.m.phase === 'over' && D.st.room.status !== 'playing';
const planning = () => live() && D.m.phase === 'plan' && D.G && D.m.me >= 0;
const locked = () => D.m?.me >= 0 && D.m.houses[D.m.me].locked;
const canPlan = () => planning() && !locked() && !D.st.room.paused;
const myHouse = () => D.G.houses[D.G.me];
const color = (s) => RULES.colors[s];
const houseOf = (h) => RULES.houses[h.house];
const mine = (w) => w.owner != null && w.owner === D.G.me;

export function onState(st, prev) {
  D.st = st;
  const m = st.match, was = D.m;
  if (RULES && m && m.v !== RULES.v) RULES = null;
  if (!D.asked || (!RULES && Date.now() - D.asked > 2500)) { D.asked = Date.now(); ctx.send({ t: 'rules' }); }
  D.m = m;
  if (!m || !RULES) return;
  D.G = sky.read(m, RULES);
  const key = `${st.room.code}:${st.room.game_no}:${m.round_no}`;
  if (m.phase === 'plan' && D.draftFor !== key) {
    D.draftFor = key;
    D.draft = m.plan ? fromPlan(m.plan) : blank();
    D.view = 0;
    D.from = D.kind = null;
    if (['cmd', 'trade'].includes(D.panel?.type)) D.panel = null;
    if (prev && st.legal && !D.playing) ctx.yourTurn();
  } else if (m.phase === 'plan') {
    prune();
  }
  if (m.phase === 'plan' && m.me >= 0) {
    for (const o of m.offers) {
      if (!D.seenOffers.has(o.id) && o.from !== m.me) { D.seenOffers.add(o.id); if (was) { ctx.toast(`${m.houses[o.from].name} offers ${bundle(o.give)} for ${bundle(o.get)}`); sfx.chip(); } }
    }
  }
  if (!live()) D.panel = D.panel?.type === 'world' || D.panel?.type === 'house' ? D.panel : null;
}

export function onEvent(e) {
  if (!D) return;
  if (e.type === 'rules') { RULES = e.rules; storage.set('felt.sv.rules', RULES); if (D.st) { onState(D.st, null); render(D.st); } } else if (e.type === 'save') downloadSave(e.file, e.name);
}
export function onError() {}

const send = (t, extra = {}) => ctx.send({ t, ...(D.m && live() ? { round: D.m.round } : {}), ...extra });
const bundle = (b) => Object.entries(b).map(([r, n]) => `${n} ${r}`).join(' + ');

// ============================================================= my orders
function orders(d = D.draft) {
  const out = [], ships = Object.entries(d.forge).filter(([, n]) => n > 0).map(([w, n]) => [Number(w), n]);
  if (d.harvest.length) out.push({ c: 'harvest', worlds: [...d.harvest] });
  if (ships.length) out.push({ c: 'forge', ships });
  if (d.sail.length) out.push({ c: 'sail', moves: d.sail.map((x) => [...x]) });
  if (d.raise.length) out.push({ c: 'raise', builds: d.raise.map((x) => [...x]) });
  if (d.turn.length) out.push({ c: 'turn', orbits: d.turn.map((x) => [...x]) });
  return out;
}

function fromPlan(plan) {
  const d = blank();
  for (const c of plan) {
    if (c.c === 'harvest') d.harvest = [...c.worlds];
    if (c.c === 'forge') d.forge = Object.fromEntries(c.ships);
    if (c.c === 'sail') d.sail = c.moves.map((x) => [...x]);
    if (c.c === 'raise') d.raise = c.builds.map((x) => [...x]);
    if (c.c === 'turn') d.turn = c.orbits.map((x) => [...x]);
  }
  return d;
}

/** Drop anything from the draft that no longer makes sense (say, after taking over a House mid-round). */
function prune() {
  const G = D.G, d = D.draft, ok = (id) => G.worlds[id]?.owner === G.me;
  d.harvest = d.harvest.filter(ok);
  for (const id of Object.keys(d.forge)) if (!ok(id)) delete d.forge[id];
  d.sail = d.sail.filter(([a]) => ok(a));
  d.raise = d.raise.filter(([a]) => ok(a));
}

const used = () => orders().map((c) => c.c);
const limit = (c) => sky.reach[c](D.G, myHouse());
const spare = (id, except = -1) => D.G.worlds[id].ships - D.draft.sail.reduce((s, [a, , n], i) => s + (a === id && i !== except ? n : 0), 0);
/** Is there room for this command among my two? */
const roomFor = (c) => used().includes(c) || used().length < RULES.picks;

function money() {
  const o = orders(), have = sky.income(D.G, D.G.me, D.draft.harvest), cost = sky.costOf(D.G, D.G.me, o);
  const short = RULES.resources.filter((r) => cost[r] > have[r]);
  return { have, cost, short };
}

function problem() {
  const { have, cost, short } = money();
  return short.length ? `Needs ${short.map((r) => `${cost[r]} ${r} (you'll have ${have[r]})`).join(' and ')}` : null;
}

/** How a landing would go if nothing else changes: {text, good}. */
function landing(to, n) {
  const G = D.G, w = G.worlds[to];
  if (mine(w)) return { text: 'joins your ships', good: true };
  if (w.owner == null) return { text: 'claims it', good: true };
  const g = sky.guard(G, w), edge = myHouse().house === 'korrin' ? 1 : 0, f = n + edge;
  if (w.ships < 0) return { text: `${f} against ${g} + hidden ships`, good: f > g };
  const wall = w.ships + g;
  return { text: f > wall ? `takes it, ${f} v ${wall}` : f === wall ? `a dead heat, ${f} v ${wall}` : `not enough, ${f} v ${wall}`, good: f > wall };
}

const known = (w) => (w.ships < 0 ? '?' : w.ships);
function defence(w) { return w.ships < 0 ? `${sky.guard(D.G, w)}+?` : w.ships + sky.guard(D.G, w); }

/** The table as it'd be with my draft carried out, for forecasts. */
function ahead() {
  if (planning()) return sky.rehearse(D.G, D.G.me, orders());
  return { worlds: D.G.worlds, shift: null };
}

// ============================================================= touching the sky
function onTap(id) {
  if (!D?.G || D.playing || (!live() && !over())) return;
  const p = D.panel, cmd = p?.type === 'cmd' ? p.id : null;
  if (id == null) {
    if (D.from != null) D.from = null; else if (p && p.type !== 'cmd') D.panel = null;
    render(D.st);
    return;
  }
  if (!cmd || !canPlan()) { D.panel = p?.type === 'world' && p.id === id ? null : { type: 'world', id }; sfx.pick(); render(D.st); return; }
  if (!roomFor(cmd)) { ctx.toast('You already have two commands. Drop one first'); return; }
  touch(cmd, id);
}

function touch(cmd, id) {
  const G = D.G, d = D.draft, w = G.worlds[id];
  const notMine = () => ctx.toast(`${w.name} isn't yours`);
  if (cmd === 'harvest') {
    if (!mine(w)) return notMine();
    if (d.harvest.includes(id)) d.harvest = d.harvest.filter((x) => x !== id);
    else { d.harvest.push(id); if (d.harvest.length > limit('harvest')) d.harvest.shift(); }
  } else if (cmd === 'forge') {
    if (!mine(w)) return notMine();
    addShips(id, 1);
  } else if (cmd === 'sail') {
    if (D.from == null || (D.from !== id && !links().get(D.from)?.has(id))) {
      if (!mine(w)) { D.from == null ? ctx.toast('Start from one of your worlds') : ctx.toast(`${w.name} isn't linked to ${G.worlds[D.from].name} right now`); return; }
      if (spare(id) < 1) return ctx.toast(`${w.name} has no ships to send`);
      D.from = id;
    } else if (D.from === id) D.from = null;
    else sendFleet(D.from, id);
  } else if (cmd === 'raise') {
    if (!mine(w)) return notMine();
    if (d.raise.some(([a]) => a === id)) d.raise = d.raise.filter(([a]) => a !== id);
    else if (D.kind) build(id, D.kind);
    else { ctx.toast('Pick a structure first'); return; }
  } else if (cmd === 'turn') {
    const cur = d.turn.find(([o]) => o === w.orbit)?.[1] || 0;
    push(w.orbit, cur === 0 ? 1 : cur === 1 ? -1 : 0);
  }
  sfx.pick();
  render(D.st);
  return undefined;
}

let linkCache = { G: null };
function links() {
  if (linkCache.G !== D.G) linkCache = { G: D.G, map: sky.linksFor(D.G, D.G.me) };
  return linkCache.map;
}

function addShips(id, n) {
  const d = D.draft, total = Object.values(d.forge).reduce((a, b) => a + b, 0);
  if (n > 0 && total >= limit('forge')) { ctx.toast(`Your Forge builds up to ${limit('forge')} this round`); return; }
  d.forge[id] = Math.max(0, (d.forge[id] || 0) + n);
  if (!d.forge[id]) delete d.forge[id];
}

function sendFleet(a, b) {
  const d = D.draft, i = d.sail.findIndex(([x, y]) => x === a && y === b);
  if (i >= 0) { D.from = null; return; }
  if (d.sail.length >= limit('sail')) { ctx.toast(`You can send ${plural(limit('sail'), 'fleet')} this round`); return; }
  const w = D.G.worlds[b], have = spare(a);
  // unclaimed worlds need just one ship; for anything else suggest the lot
  d.sail.push([a, b, w.owner == null ? 1 : have]);
  onlyFleet();
}

function build(id, kind) {
  const d = D.draft, w = D.G.worlds[id];
  if (w.structure === kind) { ctx.toast(`${w.name} already has a ${RULES.structures[kind].name}`); return; }
  d.raise = d.raise.filter(([a]) => a !== id);
  d.raise.push([id, kind]);
  if (d.raise.length > limit('raise')) d.raise.shift();
}

const turnable = (o) => o >= D.G.burned && (myHouse().house === 'vael' || D.G.worlds.some((w) => w.orbit === o && mine(w)));
function push(o, way) {
  const d = D.draft;
  if (!turnable(o)) { ctx.toast(o < D.G.burned ? 'That orbit is gone' : 'You can only turn an orbit where you hold a world'); return; }
  d.turn = d.turn.filter(([x]) => x !== o);
  if (way) { d.turn.push([o, way]); if (d.turn.length > limit('turn')) d.turn.shift(); }
}

/** With ships on just one world there's nothing to choose: start from there. */
function onlyFleet() {
  const from = D.G.worlds.filter((w) => mine(w) && w.orbit >= D.G.burned && spare(w.id) > 0);
  D.from = canPlan() && from.length === 1 && roomFor('sail') && D.draft.sail.length < limit('sail') ? from[0].id : null;
}

function openCmd(c) {
  if (!planning()) return;
  D.panel = D.panel?.type === 'cmd' && D.panel.id === c ? null : { type: 'cmd', id: c };
  D.from = D.kind = null;
  if (D.panel && c === 'sail') onlyFleet();
  if (D.panel && c === 'turn') D.view = 1;
  if (D.panel && (c === 'sail' || c === 'harvest' || c === 'forge')) D.view = 0;
}

function bestHarvest() {
  const G = D.G, have = { ...myHouse().stock }, left = G.worlds.filter((w) => mine(w) && w.orbit >= G.burned), out = [];
  while (left.length && out.length < limit('harvest')) {
    const val = (w) => { const [r, n] = sky.yieldOf(G, w, have); return n * 10 - have[r]; };
    left.sort((a, b) => val(b) - val(a));
    const w = left.shift(), [r, n] = sky.yieldOf(G, w, have);
    have[r] += n;
    out.push(w.id);
  }
  D.draft.harvest = out;
}

function lockIn() {
  if (!canPlan()) return;
  const bad = problem();
  if (bad) { ctx.toast(bad, 'err'); return; }
  if (send('lock', { plan: orders() })) { D.panel = null; D.from = null; sfx.clack(); }
}

// ============================================================= acting a round out
async function playRound() {
  const m = D.m, R = m.report, token = {};
  D.playing = token;
  D.played = playKey();
  D.panel = null;
  D.from = null;
  D.view = 0;
  D.shown = [...R.before.radiance];
  render(D.st);
  insets();
  if (!document.hidden) {
    await D.scene.play(R, { drift: RULES.drift, palette: RES_COLOR, structures: Object.fromEntries(Object.entries(RULES.structures).map(([k, s]) => [k, s.name])) });
  }
  if (D?.playing === token) endPlay();
}
const playKey = () => `${D.st.room.game_no}:${D.m.report?.round}`;

function endPlay() {
  const m = D.m;
  D.playing = null;
  D.shown = null;
  D.skyKey = '';
  if (m?.phase === 'reveal' && m.me >= 0) ctx.send({ t: 'seen', round: m.round });
  render(D.st);
}

function skipPlay() {
  if (!D.playing) return;
  D.scene.skip();
  endPlay();
}

function onCaption(text, kind) {
  const el = $('#sv-caption');
  if (!el) return;
  el.textContent = text || '';
  el.className = `sv-caption${text ? ` on k-${kind}` : ''}`;
  if (!text) return;
  el.style.animation = 'none';
  void el.offsetWidth;
  el.style.animation = '';
  ({ harvest: sfx.chip, forge: sfx.clack, sail: sfx.fold, line: sfx.reveal, burn: sfx.allin })[kind]?.();
}

function onNote(world, html, cls = '') {
  const box = $('#sv-notes');
  if (!box || !D?.scene) return;
  const p = D.scene.project(world, 1), el = document.createElement('div');
  if (p.behind) return;
  el.className = `sv-note ${cls}`;
  el.innerHTML = html;
  // two things can happen at one world at once: stack them
  const stack = [...box.children].filter((n) => n.dataset.w === String(world) && n.dataset.fresh).length;
  el.dataset.w = world;
  el.dataset.fresh = 1;
  el.style.left = `${p.x}px`;
  el.style.top = `${p.y - 10 - stack * 24}px`;
  box.appendChild(el);
  setTimeout(() => { delete el.dataset.fresh; }, 500);
  setTimeout(() => el.remove(), cls === 'points' ? 2300 : 1700);
}

function onTally(seat, pts) {
  if (!D?.shown) return;
  D.shown[seat] += pts;
  const el = document.querySelector(`.sv-house[data-seat="${seat}"] .sv-rad b`);
  if (el) { el.textContent = D.shown[seat]; const r = el.parentElement; r.classList.remove('bump'); void r.offsetWidth; r.classList.add('bump'); }
  sfx.tally();
}

function onBattle(f) {
  const rows = Object.entries(f.force).sort((a, b) => b[1] - a[1]).map(([s, n]) => `<i class="s${s}">${n}</i>`).join('<em>v</em>');
  onNote(f.world, `${rows}${f.tie ? '<em>all lost</em>' : ''}`, 'fight');
  sfx.slam();
}

// ============================================================= keeping the map in step
function syncSky() {
  const s = D.scene, m = D.m;
  if (!s) return;
  if (!m || !RULES || (!live() && !over())) { lobbySky(); return; }
  const gameKey = `${D.st.room.code}:${D.st.room.game_no}:${m.worlds.length}`;
  if (D.built !== gameKey) {
    D.built = gameKey;
    s.show_off(false);
    s.build(D.G.worlds, D.G.spokes, RULES.colors);
    makeTags();
    const home = D.G.worlds.find((w) => w.kind === 'throne' && w.owner === m.me) || D.G.worlds.find((w) => w.kind === 'throne');
    if (home) s.faceMark(sky.markAt(D.G, home));
    s.recenter?.();
    s.show(D.G.worlds);
    s.glide([...m.turned], m.burned, 1);
    D.skyKey = '';
  }
  if (D.playing) return;
  s.setDead(m.phase === 'over' ? m.winners.length > 0 : m.phase === 'reveal' && !!m.report?.final && D.played === playKey());
  const G = D.G, plan = ahead(), k = m.phase === 'plan' ? D.view : 0, shift = k ? plan.shift : null;
  s.show(G.worlds);
  const goal = G.turned.map((t, o) => t + RULES.drift[o] * k + (shift ? shift[o] : 0));
  const burned = k ? sky.burnedAt(G, G.next + k - 1) : G.burned;
  const at = `${goal.join()}|${burned}`;
  const cmd = D.panel?.type === 'cmd' ? D.panel.id : null;
  const draw = () => {
    if (!D || D.scene !== s || D.playing || D.skyKey !== at) return;
    s.setLanes(k ? [] : lanes(cmd));
  };
  if (D.skyKey !== at) {
    const first = !D.skyKey;
    D.skyKey = at;
    s.setLanes([]);
    s.glide(goal, burned, first ? 500 : 900).then(draw);
  } else draw();
  // lines of the sky on show (or a hint of this round's when looking at the present)
  D.letters = {};
  const show = m.phase === 'plan' ? sky.pointsAt(G, k || 1, plan).lines : [];
  show.forEach((l, i) => { for (const w of l.worlds) D.letters[w] = LETTERS[i]; });
  const beams = k ? show.map((l) => { const top = Math.max(...l.points); return { mark: l.mark, color: top ? color(l.points.indexOf(top)) : '#93a0c4', power: top ? 0.55 : 0.28 }; }) : [];
  s.setLines(beams);
  const ways = [0, 0, 0, 0, 0];
  if (planning()) for (const [o, w] of D.draft.turn) ways[o] = w;
  s.hintTurns(ways, m.me >= 0 ? color(m.me) : '#fff');
  s.focus(glow(cmd));
}

function lanes(cmd) {
  const G = D.G, out = [];
  if (!planning()) return out;
  const c = color(G.me);
  if (cmd === 'sail' && canPlan()) {
    const from = D.from != null ? [D.from] : G.worlds.filter((w) => mine(w) && spare(w.id) > 0).map((w) => w.id);
    for (const a of from) for (const b of links().get(a) || []) if (D.from != null || !mine(G.worlds[b])) out.push({ from: a, to: b, color: '#a9bbff', mode: 0 });
  } else if (D.panel?.type === 'world') {
    for (const b of links().get(D.panel.id) || []) out.push({ from: D.panel.id, to: b, color: '#a9bbff', mode: 0 });
  }
  for (const [a, b] of D.draft.sail) out.push({ from: a, to: b, color: c, mode: 1 });
  return out;
}

function glow(cmd) {
  const G = D.G, out = {};
  if (planning() && cmd) {
    if (cmd === 'sail' && D.from != null) { for (const b of links().get(D.from) || []) out[b] = 0.8; out[D.from] = 1.6; }
    else if (cmd !== 'turn') for (const w of G.worlds) if (mine(w)) out[w.id] = 0.6;
    if (cmd === 'harvest') for (const id of D.draft.harvest) out[id] = 1.7;
    if (cmd === 'forge') for (const id of Object.keys(D.draft.forge)) out[id] = 1.7;
    if (cmd === 'raise') for (const [id] of D.draft.raise) out[id] = 1.7;
  }
  if (D.panel?.type === 'world') out[D.panel.id] = 1.7;
  if (D.panel?.type === 'house') for (const w of G.worlds) if (w.owner === D.panel.id) out[w.id] = 1.2;
  return out;
}

/** Something to look at while friends arrive. */
function lobbySky() {
  const s = D.scene;
  if (D.built === 'lobby') return;
  D.built = 'lobby';
  D.skyKey = '';
  $('#sv-tags').innerHTML = '';
  D.tags = [];
  const kinds = ['ore', 'ice', 'gas'], per = [3, 4, 5, 6, 6], worlds = [];
  per.forEach((n, orbit) => { for (let i = 0; i < n; i++) worlds.push({ id: worlds.length, kind: orbit === 3 && i % 2 === 0 ? 'throne' : kinds[(i + orbit) % 3], orbit, mark: Math.round((i * 24) / n + orbit * 1.7) }); });
  s.build(worlds, 24, RULES?.colors || ['#ff5d5d', '#4da3ff', '#4fe0a0', '#ffc94d', '#b98cff', '#ff8fd0']);
  let k = 0;
  s.show(worlds.map((w) => ({ id: w.id, owner: w.kind === 'throne' ? k++ : null, ships: w.kind === 'throne' ? 3 : 0, structure: null })));
  s.show_off(true);
  s.recenter?.();
}

// ------------------------------------------------------------- the little labels under each world
function makeTags() {
  const box = $('#sv-tags');
  box.innerHTML = D.G.worlds.map((w) => `<div class="sv-tag" data-w="${w.id}"></div>`).join('');
  D.tags = [...box.children].map((el) => ({ el, html: '', shown: true }));
}

function tagHTML(p) {
  const G = D.G, w = G.worlds[p.id], d = D.draft, plan = planning() && !D.playing;
  const near = D.hover === p.id || (D.panel?.type === 'world' && D.panel.id === p.id) || D.from === p.id;
  let html = '';
  if (!D.playing && D.letters[p.id]) html += `<u>${D.letters[p.id]}</u>`;
  if (p.owner != null) html += `<b style="--c:${color(p.owner)}">${ICON.ship}${p.ships < 0 ? '?' : p.ships}</b>`;
  if (plan) {
    const moving = d.sail.reduce((s, [a, , n]) => s + (a === p.id ? n : 0), 0), coming = d.sail.reduce((s, [, b, n]) => s + (b === p.id ? n : 0), 0);
    if (d.harvest.includes(p.id)) html += `<s>${RES[sky.yieldOf(G, w, myHouse().stock)[0]]}</s>`;
    if (d.forge[p.id]) html += `<s>+${d.forge[p.id]}</s>`;
    if (moving) html += `<s>−${moving}</s>`;
    if (coming) html += `<s>◂${coming}</s>`;
    const b = d.raise.find(([a]) => a === p.id);
    if (b) html += `<s>${STRUCT[b[1]]}</s>`;
  }
  if (near) html += `<em>${esc(w.name)}</em>`;
  return html;
}

function onFrame() {
  if (!D?.tags.length || !D.scene || !D.G || D.scene.planets.length !== D.tags.length) return;
  D.scene.planets.forEach((p, i) => {
    const t = D.tags[i], html = p.gone ? '' : tagHTML(p), q = html ? D.scene.project(p.id) : null, on = !!q && !q.behind;
    if (t.html !== html) { t.html = html; t.el.innerHTML = html; }
    if (t.shown !== on) { t.shown = on; t.el.style.display = on ? '' : 'none'; }
    if (on) t.el.style.transform = `translate(${q.x.toFixed(1)}px, ${(q.y + q.r * 1.15 + 5).toFixed(1)}px) translateX(-50%)`;
  });
}

// ============================================================= drawing the panels
export function render(st) {
  if (!D) return;
  if (live()) D.choosing = false;
  $('#sv').classList.toggle('is-lobby', !live() && (!over() || !!D.choosing));
  if (!RULES) return;
  if (D.scene && D.playing && !(D.m?.phase === 'reveal' && playKey() === D.played)) {
    // the table has moved on without us: drop the show and catch up
    D.scene.skip();
    D.playing = null;
    D.shown = null;
    D.skyKey = '';
    if (st.legal) ctx.yourTurn();
  }
  syncSky();
  if (D.scene && !D.playing && D.m?.phase === 'reveal' && D.m.report && D.played !== playKey() && live() && !st.room.paused) { playRound(); return; }
  renderPills(st);
  renderLobby(st);
  renderHouses();
  renderGoals();
  renderPanel();
  renderTime();
  renderDock(st);
  insets();
}

function renderPills(st) {
  const m = D.m, on = live() || over();
  setHTML($('#sv-pill'), on ? `<span class="sv-long">Round </span><b>${m.round_no}</b>/${m.rounds}` : 'Sovereign');
  const next = on ? D.G.swallow.find((r) => r >= m.round_no) : null, n = next == null ? null : next - m.round_no, el = $('#sv-swell');
  el.classList.toggle('hidden', !live() || n == null || n > 2 || m.phase !== 'plan');
  if (n != null) setHTML(el, n === 0 ? '🔥 <span class="sv-long">Star swells after this round</span><span class="sv-short">now</span>' : `🔥 <span class="sv-long">Star swells </span>in ${n + 1}<span class="sv-long"> rounds</span>`);
  $('#sv-clock').classList.toggle('hidden', !(live() && m.phase === 'plan' && m.deadline && st.room.settings.turn_seconds));
}

function renderHouses() {
  const m = D.m, box = $('#sv-houses');
  if (!live() && !over()) { setHTML(box, ''); return; }
  const plans = m.phase === 'reveal' ? m.report?.plans : null;
  setHTML(box, m.houses.map((h) => {
    const rad = D.shown ? D.shown[h.seat] : h.radiance, cmds = plans?.[h.seat];
    const line = cmds ? `<span class="sv-did">${cmds.length ? cmds.map((c) => `<i title="${CMD_NAME[c.c]}">${CMD[c.c]}</i>`).join('') : '<small>waited</small>'}</span>`
      : `<span class="sv-eq" title="How charged each command is">${RULES.commands.map((c) => `<i style="--n:${h.charge[c]}"></i>`).join('')}</span>`;
    return `<button class="sv-house${h.seat === m.me ? ' me' : ''}${D.panel?.type === 'house' && D.panel.id === h.seat ? ' on' : ''}" style="--c:${color(h.seat)}" data-g="house" data-seat="${h.seat}" data-pid="${esc(h.pid)}">
      <span class="sv-sig">${SIGIL[h.house]}${h.locked && m.phase === 'plan' ? '<em class="sv-tick">✓</em>' : ''}</span>
      <span class="sv-who"><b>${esc(h.name)}${h.ai ? ' <small>AI</small>' : ''}</b><span class="sv-stock">${RULES.resources.map((r) => `<i class="res-${r}">${RES[r]}${h.stock[r]}</i>`).join('')}</span></span>
      <span class="sv-end"><span class="sv-rad">${ICON.star}<b>${rad}</b></span>${line}</span></button>`;
  }).join(''));
}

function goalRows(full) {
  const m = D.m, rows = m.mandates.map((k) => {
    const v = m.standing[k], top = Math.max(...v), lead = top > 0 ? m.houses.filter((h) => v[h.seat] === top) : [];
    return `<div class="sv-goal"><b>${RULES.mandates[k].name} <em>+${RULES.mandate_points}</em></b>${full ? `<small>${RULES.mandates[k].text}</small>` : ''}
      <span>${full ? m.houses.map((h) => `<i style="color:${color(h.seat)}">${SIGIL[h.house]}${v[h.seat] < 0 ? '?' : v[h.seat]}</i>`).join('') : lead.length ? lead.map((h) => `<i style="color:${color(h.seat)}">${SIGIL[h.house]}${top}</i>`).join('') : '<small>nobody yet</small>'}</span></div>`;
  });
  const mineH = m.me >= 0 ? m.houses[m.me] : null;
  if (mineH?.ambition) {
    rows.push(`<div class="sv-goal secret${m.ambition_lead ? ' won' : ''}"><b>${RULES.mandates[mineH.ambition].name} <em>+${RULES.ambition_points}</em></b><small>${full ? `${RULES.mandates[mineH.ambition].text}. ` : ''}Your secret ambition${m.ambition_lead ? ': you lead ✓' : ''}</small></div>`);
  }
  return rows.join('');
}

function renderGoals() {
  setHTML($('#sv-goals'), live() || over() ? `<button class="sv-goallist" data-g="goals" title="Bonus radiance at the end of the game">${goalRows(false)}</button>` : '');
}

// ------------------------------------------------------------- the timeline
function renderTime() {
  const box = $('#sv-time'), cast = $('#sv-cast');
  if (!live() || !D.G) { setHTML(box, ''); setHTML(cast, ''); return; }
  if (D.m.phase !== 'plan') { setHTML(box, ''); setHTML(cast, ''); return; }
  const G = D.G, plan = ahead(), chips = [`<button class="sv-when${D.view === 0 ? ' on' : ''}" data-g="view" data-k="0"><small>Now</small><b>◉</b></button>`];
  for (let k = 1; G.next + k - 1 <= G.rounds; k++) {
    const t = G.next + k - 1, { lines, total } = sky.pointsAt(G, k, plan), best = Math.max(...total), top = total.indexOf(best), me = G.me >= 0 ? total[G.me] : best;
    chips.push(`<button class="sv-when${D.view === k ? ' on' : ''}${k === 1 ? ' next' : ''}" data-g="view" data-k="${k}" style="--c:${best ? color(top) : 'transparent'}" title="${plural(lines.length, 'conjunction')} at the end of round ${t}">
      <small>${k === 1 ? 'This round' : `R${t}`}${t === G.rounds ? ' ×2' : ''}</small><b>${me ? `+${me}` : lines.length ? '0' : '–'}</b></button>`);
    if (G.swallow.includes(t) && t < G.rounds) chips.push(`<span class="sv-burnmark" title="The star swallows an orbit after round ${t}">${ICON.flame}</span>`);
  }
  const keep = box.scrollLeft;
  setHTML(box, chips.join(''));
  box.scrollLeft = keep;
  const k = D.view || 1, { total } = sky.pointsAt(G, k, plan), t = G.next + k - 1;
  const rows = G.houses.map((h) => [h, total[h.seat]]).filter(([, p]) => p).sort((a, b) => b[1] - a[1]);
  setHTML(cast, `<span>${k === 1 ? 'At the end of this round' : `Round ${t}'s sky`}${t === G.rounds ? ', counted double' : ''}:</span> ${rows.length ? rows.map(([h, p]) => `<b style="color:${color(h.seat)}">${h.seat === G.me ? 'You' : esc(h.name)} +${p}</b>`).join(' ') : '<span>nobody scores as things stand</span>'}`);
}

// ------------------------------------------------------------- the side panel
const close = '<button class="sv-x" data-g="close" aria-label="Close">✕</button>';
const resCost = (cost) => Object.entries(cost).map(([r, n]) => `<i class="res-${r}">${RES[r]}${n}</i>`).join('');
const worldBtn = (w, act, extra = '', cls = '') => `<button class="sv-row ${cls}" data-g="${act}" data-w="${w.id}"><i class="sv-dot k-${w.kind}"></i><b>${esc(w.name)}</b>${extra}</button>`;
const step = (g, id, n, more = '') => `<span class="sv-step"><button data-g="${g}" data-w="${id}" data-n="-1" aria-label="Fewer"${more}>−</button><b>${n}</b><button data-g="${g}" data-w="${id}" data-n="1" aria-label="More"${more}>+</button></span>`;

function renderPanel() {
  const el = $('#sv-panel'), p = D.panel;
  let html = '';
  if (p && (live() || over()) && !D.playing) {
    if (p.type === 'cmd' && planning()) html = cmdPanel(p.id);
    else if (p.type === 'world') html = worldPanel(D.G.worlds[p.id]);
    else if (p.type === 'house') html = housePanel(D.G.houses[p.id]);
    else if (p.type === 'trade' && planning()) html = tradePanel();
    else if (p.type === 'goals') html = `<header><h3>Goals</h3>${close}</header><p>Paid once, when the star dies. Leaders who tie share a mandate.</p>${goalRows(true)}`;
  }
  const top = el.scrollTop, key = p ? `${p.type}${p.id}` : '';
  el.classList.toggle('hidden', !html);
  $('#sv').classList.toggle('sv-reading', !!html && ['trade', 'goals'].includes(p.type));
  setHTML(el, html);
  el.scrollTop = el.dataset.key === key ? top : 0;
  el.dataset.key = key;
}

function cmdPanel(c) {
  const G = D.G, d = D.draft, h = myHouse(), n = limit(c), own = G.worlds.filter((w) => mine(w) && w.orbit >= G.burned).sort((a, b) => a.orbit - b.orbit || a.id - b.id);
  const head = `<header><h3>${CMD[c]} ${CMD_NAME[c]}</h3>${close}</header><p>${CMD_HINT[c]}</p>`;
  if (locked()) return `${head}<p class="sv-warn">You're locked in. Choose “Change plan” to edit.</p>`;
  if (!roomFor(c)) return `${head}<p class="sv-warn">You already have two commands. Drop one to use this.</p>${used().map((x) => `<button class="btn small" data-g="drop" data-c="${x}">Drop ${CMD_NAME[x]}</button>`).join(' ')}`;
  const count = (x, unit) => `<div class="sv-count"><b>${x}</b> of ${plural(n, unit)}${used().includes(c) ? `<button class="sv-link" data-g="drop" data-c="${c}">Clear</button>` : ''}</div>`;
  let body = '';
  if (c === 'harvest') {
    const stock = { ...h.stock };
    body = count(d.harvest.length, 'world') + `<button class="btn small sv-best" data-g="best">Pick the best for me</button><div class="sv-rows">${own.map((w) => {
      const [r, k] = sky.yieldOf(G, w, stock);
      return worldBtn(w, 'touch', `<span class="res-${r}">+${k} ${RES[r]}</span>`, d.harvest.includes(w.id) ? 'on' : '');
    }).join('')}</div>`;
  } else if (c === 'forge') {
    const total = Object.values(d.forge).reduce((a, b) => a + b, 0);
    body = count(total, 'ship') + `<div class="sv-rows">${own.map((w) => `<div class="sv-row${d.forge[w.id] ? ' on' : ''}"><i class="sv-dot k-${w.kind}"></i><b>${esc(w.name)}</b><small>${ICON.ship}${w.ships}</small>${step('ships', w.id, d.forge[w.id] || 0)}</div>`).join('')}</div>`;
  } else if (c === 'sail') {
    body = count(d.sail.length, 'fleet') + d.sail.map(([a, b, k], i) => {
      const l = landing(b, k);
      return `<div class="sv-move"><div><b>${esc(G.worlds[a].name)}</b> → <b>${esc(G.worlds[b].name)}</b><button class="sv-link" data-g="unsail" data-n="${i}">Cancel</button></div><div>${step('fleet', i, k)}<small class="${l.good ? 'good' : 'bad'}">${l.text}</small></div></div>`;
    }).join('');
    if (d.sail.length < n) {
      if (D.from == null) {
        const from = own.filter((w) => spare(w.id) > 0);
        body += `<h4>From</h4><div class="sv-rows">${from.map((w) => worldBtn(w, 'touch', `<small>${ICON.ship}${spare(w.id)} ready</small>`)).join('') || '<p>No ships to send. Forge some first.</p>'}</div>`;
      } else {
        const to = [...(links().get(D.from) || [])].map((id) => G.worlds[id]).sort((a, b) => mine(a) - mine(b) || (b.owner == null) - (a.owner == null) || a.orbit - b.orbit);
        body += `<h4>${esc(G.worlds[D.from].name)} to… <button class="sv-link" data-g="touch" data-w="${D.from}">Back</button></h4><div class="sv-rows">${to.map((w) => worldBtn(w, 'touch', `<small>${w.owner == null ? 'unclaimed' : mine(w) ? 'yours' : `<i style="color:${color(w.owner)}">${esc(G.houses[w.owner].name)}</i> ${ICON.shield}${defence(w)}`}</small>`)).join('')}</div>`;
      }
    }
  } else if (c === 'raise') {
    body = count(d.raise.length, 'structure') + `<div class="sv-kinds">${Object.entries(RULES.structures).map(([k, s]) => `<button class="sv-kind${D.kind === k ? ' on' : ''}" data-g="kind" data-k="${k}">${STRUCT[k]}<b>${s.name}</b><span>${resCost(sky.structureCost(G, h, k))}</span><small>${s.text}</small></button>`).join('')}</div>
      <div class="sv-rows">${own.map((w) => { const b = d.raise.find(([a]) => a === w.id); return worldBtn(w, 'touch', b ? `<small>${STRUCT[b[1]]}${RULES.structures[b[1]].name}</small>` : `<small>${w.structure ? `has a ${RULES.structures[w.structure].name}` : ''}</small>`, b ? 'on' : ''); }).join('')}</div>`;
  } else {
    const base = (o, way) => { const plan = sky.rehearse(G, G.me, orders({ ...d, turn: [] })); const shift = [0, 0, 0, 0, 0]; if (o != null) shift[o] = way; return sky.pointsAt(G, 1, { worlds: plan.worlds, shift }).total; };
    const now = base(null), rival = (t) => Math.max(...t.filter((_, s) => s !== G.me), 0);
    const btn = (o, way) => {
      const t = base(o, way), on = d.turn.some(([x, y]) => x === o && y === way), diff = t[G.me] - now[G.me], foe = rival(t) - rival(now);
      const say = (v) => (v > 0 ? `+${v}` : v < 0 ? `−${-v}` : '±0');
      return `<button class="sv-push${on ? ' on' : ''}" data-g="push" data-o="${o}" data-n="${way}">${way > 0 ? 'Forward ↻' : '↺ Back'}<small><em class="${diff > 0 ? 'good' : diff < 0 ? 'bad' : ''}">you ${say(diff)}</em> · <em class="${foe < 0 ? 'good' : foe > 0 ? 'bad' : ''}">top rival ${say(foe)}</em></small></button>`;
    };
    body = count(d.turn.length, 'orbit') + ORBIT_NAME.map((name, o) => (o < G.burned || !turnable(o) ? '' : `<div class="sv-orbit"><h4>${name}</h4>${btn(o, -1)}${btn(o, 1)}</div>`)).join('')
      + `<p class="sv-fine">${h.house === 'vael' ? 'Free for House Vael, on any orbit.' : 'Costs 1 gas per orbit. You can only turn orbits where you hold a world.'} If rivals push the other way, you cancel out.</p>`;
  }
  return head + body;
}

function worldPanel(w) {
  const G = D.G, own = w.owner == null ? null : G.houses[w.owner], when = [];
  if (w.orbit < G.burned) return `<header><h3>${esc(w.name)}</h3>${close}</header><p>Swallowed by the star.</p>`;
  if (live() && D.m.phase === 'plan') for (let k = 1; G.next + k - 1 <= G.rounds; k++) if (sky.linesAt(G, k, ahead().shift).some((l) => l.worlds.includes(w.id))) when.push([k, G.next + k - 1]);
  const burn = G.swallow[w.orbit], kind = RULES.kinds[w.kind], [r, n] = sky.yieldOf(G, w, (own || G.houses[0]).stock);
  const act = canPlan() && mine(w) ? `<div class="sv-acts">${[['harvest', 'Harvest'], ['forge', 'Forge here'], ['sail', 'Sail from here'], ['raise', 'Build here']].filter(([c]) => c !== 'sail' || spare(w.id) > 0).map(([c, t]) => `<button class="btn small" data-g="quick" data-c="${c}" data-w="${w.id}">${t}</button>`).join('')}</div>` : '';
  return `<header><h3><i class="sv-dot k-${w.kind}"></i> ${esc(w.name)}</h3>${close}</header>
    <p>${kind}, ${ORBIT_NAME[w.orbit]}. ${own ? `Held by <b style="color:${color(own.seat)}">${own.seat === G.me ? 'you' : esc(own.name)}</b>.` : 'Unclaimed: any fleet that lands takes it.'}</p>
    <dl>${own ? `<dt>Ships</dt><dd>${known(w)}</dd><dt>Defends with</dt><dd>${defence(w)}</dd>` : ''}
    <dt>Harvest</dt><dd class="res-${r}">+${n} ${w.kind === 'throne' ? 'of what its House has least of' : `${RES[r]} ${r}`}</dd>
    ${w.structure ? `<dt>${STRUCT[w.structure]} ${RULES.structures[w.structure].name}</dt><dd>${RULES.structures[w.structure].text}</dd>` : ''}
    ${burn && burn < G.rounds ? `<dt>${ICON.flame} Burns</dt><dd>after round ${burn}</dd>` : ''}</dl>
    ${when.length ? `<h4>In line with the star</h4><div class="sv-chips">${when.map(([k, t]) => `<button data-g="view" data-k="${k}" class="${D.view === k ? 'on' : ''}">${k === 1 ? 'This round' : `R${t}`}</button>`).join('')}</div>` : live() && D.m.phase === 'plan' ? '<p class="sv-fine">Never lines up again, unless someone turns the heavens.</p>' : ''}${act}`;
}

function housePanel(h) {
  const G = D.G, r = houseOf(h), held = G.worlds.filter((w) => w.owner === h.seat), veiled = held.some((w) => w.ships < 0);
  return `<header style="--c:${color(h.seat)}"><h3 style="color:${color(h.seat)}">${SIGIL[h.house]} ${esc(h.name)}</h3>${close}</header>
    <p><b>House ${r.name}, ${r.title}.</b> ${h.seat === G.me ? r.text : `<i>“${r.text}”</i>`}</p>
    <dl><dt>Worlds</dt><dd>${held.length}</dd><dt>Ships</dt><dd>${veiled ? 'hidden' : held.reduce((s, w) => s + w.ships, 0)}</dd><dt>Captured</dt><dd>${h.tally.captured}</dd></dl>
    <h4>What they can do this round</h4>
    <div class="sv-power">${RULES.commands.map((c) => `<div>${CMD[c]}<b>${CMD_NAME[c]}</b>${pips(h.charge[c])}<small>${reachText(c, h)}</small></div>`).join('')}</div>`;
}

function tradePanel() {
  const G = D.G, m = D.m, h = myHouse(), T = D.trade, B = D.bank, rate = h.house === 'orsa' ? 2 : RULES.bank;
  const offers = m.offers.map((o) => {
    const me = o.from === G.me, can = Object.entries(o.get).every(([r, n]) => h.stock[r] >= n);
    return `<div class="sv-offer"><div>${me ? `You offer ${o.to == null ? 'anyone' : esc(G.houses[o.to].name)}` : `<b style="color:${color(o.from)}">${esc(G.houses[o.from].name)}</b> offers`} ${resCost(o.give)} for ${resCost(o.get)}</div>
      ${me ? `<button class="btn small" data-g="answer" data-id="${o.id}">Withdraw</button>` : `<button class="btn small primary" data-g="answer" data-id="${o.id}" data-yes="1" ${can ? '' : 'disabled'}>${can ? 'Accept' : 'Can\'t afford'}</button>${o.to === G.me ? `<button class="btn small" data-g="answer" data-id="${o.id}">Decline</button>` : ''}`}</div>`;
  }).join('');
  const pick = (side) => RULES.resources.map((r) => `<button class="sv-res res-${r}${B[side] === r ? ' on' : ''}" data-g="bankres" data-side="${side}" data-r="${r}" ${side === 'give' && h.stock[r] < rate ? 'disabled' : ''}>${RES[r]}</button>`).join('');
  const valid = RULES.resources.some((r) => T[r] < 0) && RULES.resources.some((r) => T[r] > 0);
  return `<header><h3>${ICON.swap} Trade</h3>${close}</header>
    ${offers ? `<h4>Open offers</h4>${offers}` : ''}
    <h4>Offer a deal</h4><p class="sv-fine">Minus is what you give, plus is what you get.</p>
    ${RULES.resources.map((r) => `<div class="sv-row"><i class="res-${r}">${RES[r]}</i><b>${r[0].toUpperCase() + r.slice(1)}</b><small>you have ${h.stock[r]}</small><span class="sv-step"><button data-g="deal" data-r="${r}" data-n="-1" aria-label="Less ${r}">−</button><b class="${T[r] < 0 ? 'bad' : T[r] > 0 ? 'good' : ''}">${T[r] > 0 ? '+' : ''}${T[r]}</b><button data-g="deal" data-r="${r}" data-n="1" aria-label="More ${r}">+</button></span></div>`).join('')}
    <div class="sv-chips"><button data-g="dealto" data-seat="" class="${T.to === '' ? 'on' : ''}">Anyone</button>${G.houses.filter((x) => x.seat !== G.me).map((x) => `<button data-g="dealto" data-seat="${x.seat}" class="${T.to === String(x.seat) ? 'on' : ''}" style="--c:${color(x.seat)}">${esc(x.name)}</button>`).join('')}</div>
    <button class="btn small primary" data-g="offer" ${valid ? '' : 'disabled'}>Send offer</button>
    <h4>The bank: ${rate} for 1</h4><div class="sv-bank"><span>Give ${rate}</span>${pick('give')}<i></i><span>Get 1</span>${pick('get')}<button class="btn small" data-g="bank" ${B.give && B.get && B.give !== B.get && h.stock[B.give] >= rate ? '' : 'disabled'}>Swap</button></div>`;
}

const pips = (n) => `<span class="sv-pips">${Array.from({ length: RULES.max_charge }, (_, i) => `<i class="${i < n ? 'on' : ''}"></i>`).join('')}</span>`;
function reachText(c, h) {
  const n = sky.reach[c](D.G, h);
  return plural(n, { harvest: 'world', forge: 'ship', sail: 'fleet', raise: 'build', turn: 'orbit' }[c]);
}

// ------------------------------------------------------------- the dock
function renderDock(st) {
  const m = D.m, bits = [];
  let html;
  if (live() && m.phase === 'plan' && m.me >= 0) {
    const h = myHouse(), o = used(), isLocked = locked(), { have, cost, short } = money(), waiting = m.houses.filter((x) => !x.locked && x.seat !== m.me);
    const cards = RULES.commands.map((c, i) => `<button class="sv-cmd${o.includes(c) ? ' set' : ''}${D.panel?.type === 'cmd' && D.panel.id === c ? ' open' : ''}" data-g="cmd" data-c="${c}" ${isLocked ? 'disabled' : ''} title="${CMD_NAME[c]} (${i + 1})">${CMD[c]}<b>${CMD_NAME[c]}</b>${pips(h.charge[c])}<small>${reachText(c, h)}</small></button>`).join('');
    const spend = RULES.resources.filter((r) => cost[r]).map((r) => `<i class="res-${r}${short.includes(r) ? ' bad' : ''}">${RES[r]}${cost[r]}/${have[r]}</i>`).join('');
    let status;
    if (st.room.paused) status = st.room.idle ? 'Frozen until a player comes back' : 'Paused';
    else if (isLocked) status = waiting.length ? `Locked in. Waiting for ${esc(waiting.map((x) => x.name).join(', '))}` : 'Everyone is in';
    else if (short.length) status = `<span class="bad">${esc(problem())}</span>`;
    else if (!o.length) status = 'Pick two commands. The rest charge up';
    else status = `${o.map((c) => CMD_NAME[c]).join(' + ')}${o.length < 2 ? '. One more to pick' : ''}`;
    html = `<div class="sv-cards">${cards}</div><div class="sv-go"><div class="sv-status">${status} ${spend}</div>
      <button class="btn sv-tradebtn" data-g="trade" ${isLocked ? 'disabled' : ''}>${ICON.swap} Trade${m.offers.some((x) => x.from !== m.me) ? '<em class="sv-badge"></em>' : ''}</button>
      ${isLocked ? '<button class="btn" data-g="unlock">Change plan</button>' : `<button class="btn${o.length ? ' primary' : ''}" data-g="lock" ${short.length || st.room.paused ? 'disabled' : ''}>${o.length ? 'Lock in' : 'Pass and charge'}</button>`}</div>`;
  } else if (live() && m.phase === 'plan') {
    html = `<div class="sv-go center"><div class="sv-status">You're watching. Lead an AI House?</div>${m.houses.filter((h) => h.ai).map((h) => `<button class="btn small" data-g="takeover" data-seat="${h.seat}" style="color:${color(h.seat)}">${SIGIL[h.house]} ${esc(h.name)}</button>`).join('')}</div>`;
  } else if (live()) {
    html = D.playing ? `<div class="sv-go center"><div class="sv-status">Round ${m.report?.round} plays out</div><button class="btn small" data-g="skip">Skip</button></div>`
      : `<div class="sv-go center"><div class="sv-status">${st.room.paused ? 'Paused' : 'Waiting for the others to finish watching'}</div></div>`;
  } else {
    if (over()) bits.push(`<button class="btn" data-g="lobby">${D.choosing ? 'Back to the sky' : 'Change House'}</button>`);
    if (ctx.isHost(st)) bits.push(`<button class="btn primary" data-act="start">${D.st.room.save ? 'Resume saved game' : over() ? 'Play again' : meta.startLabel}</button>`);
    html = `<div class="sv-go center"><div class="sv-status">${over() ? (m.winners.length ? 'The star is dead. Long live the Sovereign' : 'The game ended early') : ctx.isHost(st) ? '' : 'Waiting for the host to start'}</div>${bits.join('')}</div>`;
  }
  setHTML(ctx.dock, `<div class="sv-dock">${html}</div>`);
}

// ------------------------------------------------------------- the lobby
function renderLobby(st) {
  const box = $('#sv-lobby'), show = !live() && (!over() || D.choosing);
  box.classList.toggle('hidden', !show);
  if (!show) { setHTML(box, ''); return; }
  const picks = st.room.picks || {}, by = Object.fromEntries(Object.entries(picks).map(([p, h]) => [h, p])), host = ctx.isHost(st), save = st.room.save;
  const saveBox = save ? `<section class="sv-saved"><h3>Saved game: round ${save.round} of ${save.rounds}</h3><p>Tap the House you're leading. The AI plays any that nobody claims.</p><div class="sv-chips">${save.houses.map((h) => {
    const who = save.claims[h.seat];
    return `<button data-g="claim" data-seat="${h.seat}" class="${who === st.me ? 'on' : ''}" style="--c:${RULES.colors[h.seat]}" ${who && who !== st.me ? 'disabled' : ''}>${SIGIL[h.house]} ${esc(h.name)} · ${h.radiance}${who ? `<small>${esc(ctx.nameOf(who))}</small>` : ''}</button>`;
  }).join('')}</div>${host ? '<button class="sv-link" data-g="dropsave">Forget this save</button>' : ''}</section>` : '';
  const load = host && !save ? `<button class="btn small ghost" data-g="load">${D.upload ? `Loading ${Math.round((D.upload.n / D.upload.of) * 100)}%` : 'Load a saved game'}</button>` : '';
  setHTML(box, `<div class="sv-lobbyin">
    <h2>Sovereign</h2><p class="sv-tagline">The star is dying. Own the sky before it goes.</p>
    ${ctx.lobbyBox(st)}${load}${saveBox}
    ${save ? '' : `<section><h3>Choose your House</h3><div class="sv-picks">${Object.entries(RULES.houses).map(([id, h]) => {
      const who = by[id], me = who === st.me;
      return `<button class="sv-pick${me ? ' on' : ''}" data-g="pickhouse" data-h="${id}" ${who && !me ? 'disabled' : ''}><span class="sv-sig">${SIGIL[id]}</span><b>${h.name}</b><em>${h.title}</em><small>${h.text}</small>${who ? `<i>${me ? 'You' : esc(ctx.nameOf(who))}</i>` : ''}</button>`;
    }).join('')}</div><p class="sv-fine">No pick? You'll be dealt one.</p></section>`}
    <section class="sv-how"><h3>How it works</h3><ol>
      <li><b>The map is a clock.</b> Each orbit turns at its own speed every round, so you can see every future sky before it happens.</li>
      <li><b>Hold worlds that line up.</b> When three or more worlds fall in line with the star, your 1st world there pays 1 radiance, the 2nd pays 2 more, the 3rd 3 more.</li>
      <li><b>Two commands a round, in secret.</b> Harvest, Forge, Sail, Raise or Turn. Commands you rest grow stronger.</li>
      <li><b>No dice.</b> The bigger fleet wins, and loses as many ships as it beat. You can even turn the heavens to spoil someone's line.</li>
      <li><b>The star swells,</b> swallowing the inner orbits, and the last sky counts double.</li></ol></section></div>`);
}

// ============================================================= clicks and keys
export function onClick(t) {
  if (!D || !t.dataset.g) return false;
  const x = t.dataset, w = Number(x.w), n = Number(x.n);
  switch (x.g) {
    case 'cmd': openCmd(x.c); sfx.pick(); break;
    case 'close': D.panel = null; D.from = D.kind = null; break;
    case 'touch': if (canPlan() && D.panel?.type === 'cmd') { touch(D.panel.id, w); return true; } break;
    case 'best': if (canPlan()) bestHarvest(); sfx.pick(); break;
    case 'ships': if (canPlan()) addShips(w, n); break;
    case 'fleet': if (canPlan() && D.draft.sail[w]) { const f = D.draft.sail[w]; f[2] = Math.max(1, Math.min(spare(f[0], w), f[2] + n)); } break;
    case 'unsail': if (canPlan()) D.draft.sail.splice(n, 1); break;
    case 'kind': D.kind = D.kind === x.k ? null : x.k; break;
    case 'push': if (canPlan()) { const o = Number(x.o), on = D.draft.turn.some(([a, b]) => a === o && b === n); push(o, on ? 0 : n); D.view = 1; sfx.pick(); } break;
    case 'drop': if (canPlan()) D.draft[x.c] = blank()[x.c]; break;
    case 'quick':
      if (!canPlan()) break;
      openCmd(x.c);
      if (!roomFor(x.c) || x.c === 'raise') break;
      if (x.c === 'sail') D.from = null;
      touch(x.c, w);
      return true;
    case 'view': D.view = Number(x.k); sfx.tally(); break;
    case 'house': { const s = Number(x.seat); D.panel = D.panel?.type === 'house' && D.panel.id === s ? null : { type: 'house', id: s }; break; }
    case 'goals': D.panel = D.panel?.type === 'goals' ? null : { type: 'goals', id: 0 }; break;
    case 'trade': if (planning()) D.panel = D.panel?.type === 'trade' ? null : { type: 'trade', id: 0 }; break;
    case 'lock': lockIn(); break;
    case 'unlock': send('unlock'); break;
    case 'skip': skipPlay(); return true;
    case 'center': D.scene?.recenter(); return true;
    case 'takeover': send('takeover', { seat: Number(x.seat) }); break;
    case 'deal': D.trade[x.r] = Math.max(-myHouse().stock[x.r], Math.min(9, D.trade[x.r] + n)); break;
    case 'dealto': D.trade.to = x.seat; break;
    case 'offer': {
      const give = {}, get = {};
      for (const r of RULES.resources) { if (D.trade[r] < 0) give[r] = -D.trade[r]; if (D.trade[r] > 0) get[r] = D.trade[r]; }
      if (send('offer', { to: D.trade.to === '' ? null : Number(D.trade.to), give, get })) Object.assign(D.trade, { ore: 0, ice: 0, gas: 0 });
      break;
    }
    case 'answer': send('answer', { id: Number(x.id), yes: !!x.yes }); break;
    case 'bankres': D.bank[x.side] = x.r; break;
    case 'bank': send('bank', { give: D.bank.give, get: D.bank.get }); sfx.chip(); break;
    case 'pickhouse': ctx.send({ t: 'house', house: D.st.room.picks?.[D.st.me] === x.h ? null : x.h }); sfx.pick(); break;
    case 'load': $('#sv-file').click(); return true;
    case 'claim': { const s = Number(x.seat); ctx.send({ t: 'claim', seat: D.st.room.save?.claims[s] === D.st.me ? null : s }); break; }
    case 'dropsave': ctx.send({ t: 'dropsave' }); break;
    case 'save': ctx.send({ t: 'save' }); break;
    case 'lobby': D.choosing = !D.choosing; break;
    case 'reset-scores': ctx.ask('Reset everyone\'s wins?').then((ok) => ok && ctx.send({ t: 'reset' })); break;
    default: return false;
  }
  if (D?.st) render(D.st);
  return true;
}

export function onKey(e) {
  if (e.typing || !D?.G || !live()) return;
  const i = '12345'.indexOf(e.key);
  if (D.playing) { if (e.key === 'Escape' || e.key === ' ') { e.preventDefault(); skipPlay(); } return; }
  if (i >= 0 && canPlan()) openCmd(RULES.commands[i]);
  else if (e.key === 'Enter' && canPlan() && e.target.tagName !== 'BUTTON') lockIn();
  else if (e.key === 'Escape') { D.panel = null; D.from = D.kind = null; } else if ((e.key === 'ArrowRight' || e.key === 'ArrowLeft') && D.m.phase === 'plan') {
    D.view = Math.max(0, Math.min(D.G.rounds - D.G.next + 1, D.view + (e.key === 'ArrowRight' ? 1 : -1)));
    e.preventDefault();
  } else return;
  render(D.st);
}

export function tick(now) {
  const m = D?.m;
  if (!m || !live() || m.phase !== 'plan' || !m.deadline) return;
  const left = Math.max(0, m.deadline - now), el = $('#sv-clock'), s = Math.ceil(left / 1000);
  if (el) { setHTML(el, `<span class="sv-long">⏱ </span>${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`); el.classList.toggle('warn', s <= 15); }
  if (!RULES || !D.G || !canPlan() || !D.st.room.settings.turn_seconds) return;
  if (s === 15 && D.warned !== m.round) { D.warned = m.round; sfx.hurry(); }
  // out of time: send whatever is on the board rather than lose it
  if (left < 1600 && D.auto !== m.round && orders().length && !problem()) { D.auto = m.round; send('lock', { plan: orders() }); ctx.toast('Time! Your plan was locked in as it stood'); }
}

// ============================================================= saves
function downloadSave(file, name) {
  try {
    const url = URL.createObjectURL(new Blob([JSON.stringify(file)], { type: 'application/json' })), a = document.createElement('a');
    a.href = url;
    a.download = name || 'sovereign-save.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    ctx.toast('💾 Saved. Load the file in any Sovereign lobby to carry on', 'ok');
  } catch { ctx.toast('Couldn\'t save the file on this device', 'err'); }
}

async function onFile(input) {
  const file = input.files?.[0];
  input.value = '';
  if (!file || !D) return;
  const bad = () => ctx?.toast('That isn\'t a Sovereign save file', 'err');
  if (file.size > 2e6) { bad(); return; }
  let bytes, gz = false;
  try {
    const text = await file.text();
    if (JSON.parse(text)?.format !== 'felt-sovereign-save') { bad(); return; }
    bytes = new TextEncoder().encode(text);
    if (window.CompressionStream) {
      bytes = new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer());
      gz = true;
    }
  } catch { bad(); return; }
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  const b64 = btoa(bin), size = 6000, of = Math.ceil(b64.length / size), id = Math.random().toString(36).slice(2, 10);
  for (let i = 0; i < of; i++) {
    if (!D || !ctx) return;
    D.upload = { n: i, of };
    if (D.st) render(D.st);
    if (!ctx.send({ t: 'loadpart', id, n: i, of, gz, data: b64.slice(i * size, (i + 1) * size) })) break;
    if (i > 20) await new Promise((r) => { setTimeout(r, 120); }); // stay under the server's message limit
  }
  if (D) { D.upload = null; if (D.st) render(D.st); }
}

// ============================================================= what the shell asks for
export function playerRow(p, st) {
  const h = st.match?.houses.find((x) => x.pid === p.id), pick = h?.house || p.house, name = pick && RULES ? `House ${RULES.houses[pick].name}` : '';
  const status = [name || (st.room.status === 'lobby' ? 'no House yet' : 'watching')];
  if (h && st.room.status !== 'lobby') status.push(`${h.radiance} radiance`);
  return { status, nums: `<div class="zero">${plural(p.wins || 0, 'win')}</div>` };
}
export function departedRow(r) { return { status: `left · played ${r.played}`, nums: `<div class="zero">${plural(r.wins || 0, 'win')}</div>` }; }

export function hostButtons(st) {
  const base = matchHostButtons(st).replace('data-act="start" disabled', 'data-act="start"'); // one player and an AI is enough
  return base + (st.match && st.room.status === 'playing' && st.match.phase !== 'over' ? '<button class="btn small" data-g="save">💾 Save game</button>' : '');
}

// The shell's graphics setting; the palettes don't touch the night sky.
export function onLook() { if (D && D.simple !== simple()) reopenSky(simple()); }

export function overModal(st) {
  const m = st.match;
  if (!m || m.phase !== 'over' || !RULES) return null;
  const won = m.winners.includes(m.me), names = m.winners.map((s) => m.houses[s].name);
  const head = !names.length ? 'The game ends early' : won ? 'You are Sovereign!' : `${names.join(' & ')} ${names.length > 1 ? 'are' : 'is'} Sovereign`;
  const rows = [...m.houses].sort((a, b) => m.winners.includes(b.seat) - m.winners.includes(a.seat) || b.radiance - a.radiance).map((h) => {
    const bonus = h.bonus.reduce((s, [, n]) => s + n, 0);
    return `<tr class="${m.winners.includes(h.seat) ? 'first' : ''}"><td><span class="sv-oversig" style="color:${RULES.colors[h.seat]}">${SIGIL[h.house]}</span> ${esc(h.name)}${h.seat === m.me ? ' <small>(you)</small>' : ''}<br><small>${h.bonus.map(([k, n, secret]) => `${RULES.mandates[k].name} +${n}${secret ? ' (secret)' : ''}`).join(', ') || (names.length ? 'no goals' : '')}</small></td><td>${h.radiance - bonus}</td><td>${bonus ? `+${bonus}` : '–'}</td><td><b>${h.radiance}</b></td></tr>`;
  }).join('');
  return {
    key: `${st.room.code}-sovereign-${st.room.game_no}`,
    html: `<div class="sv-crown" ${names.length ? `style="color:${RULES.colors[m.winners[0]]}"` : ''}>${names.length ? SIGIL[m.houses[m.winners[0]].house] : ICON.flame}</div><h2>${esc(head)}</h2><p class="sub">${esc(m.end_reason || '')}</p>
      <table class="standings"><thead><tr><th>House</th><th>Skies</th><th>Goals</th><th>Radiance</th></tr></thead><tbody>${rows}</tbody></table>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return st.match && st.room.status === 'playing' ? 'Leave the game? An AI will lead your House from here.' : 'Leave the room?';
}
