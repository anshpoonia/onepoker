// House of Karts: toy cars, a giant card table, and a hand of cards to throw at
// your friends.
//
// This file is the wiring. Every browser drives its own kart (karts/race.js) and
// draws the race (three/karts.js, or karts/flat.js without 3D). The server only
// passes positions on and referees, so it hardly has to do anything.
import { $, esc, setHTML, storage } from '../util.js';
import { simple } from '../look.js';
import { reach, webgl } from '../stage.js';
import { engine, sfx } from '../sound.js';
import { matchHostButtons, plural } from '../match.js';
import { CARS, CAR_IDS, Kart, PAINT, paintOf } from '../karts/kart.js';
import { Race } from '../karts/race.js';
import { makeWorld } from '../karts/world.js';
import { RACES, TRACKS } from '../karts/tracks.js';
import { Controls } from '../karts/controls.js';
import { clock, Hud, HUD_HTML, ordinal, suitHTML, trackName } from '../karts/hud.js';

export const meta = {
  id: 'karts',
  title: 'House of Karts',
  icon: '🏎️',
  blurb: 'Toy cars on a giant card table. Drive through cards to draw them, play them to boost, shield, trap or shoot, and drift your way past your friends.',
  players: '1–10 players + robots',
  minPlayers: 1,
  startLabel: 'Start your engines',
  endConfirm: 'End this grand prix now? Nobody gets the cup.',
  resetConfirm: null,
  hostHint: 'Changes apply from the next grand prix.',
  fields: [
    { key: 'mode', label: 'What you play', type: 'select', def: 2, options: [[2, 'Races and chip battles'], [0, 'Races only'], [1, 'Chip battles only']] },
    { key: 'heats', label: 'Heats', type: 'select', def: 3, options: [1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => [n, n === 1 ? 'Just one' : String(n)]) },
    { key: 'robots', label: 'Karts on the grid', type: 'select', def: 6, options: [[0, 'Only us'], [4, 'At least 4'], [6, 'At least 6'], [8, 'At least 8'], [10, '10']] },
    { key: 'skill', label: 'Robot drivers', type: 'select', def: 2, options: [[1, 'Easy'], [2, 'Normal'], [3, 'Hard']] },
    { key: 'laps', label: 'Laps', type: 'select', def: 3, options: [1, 2, 3, 4, 5, 6].map((n) => [n, String(n)]), more: true },
    { key: 'track', label: 'Track', type: 'select', def: 0, options: [[0, 'A different one each race'], ...RACES.map((id, i) => [i + 1, TRACKS[id].name])], more: true },
    { key: 'secs', label: 'Chip battle length', type: 'select', def: 90, options: [[60, '1 minute'], [90, '90 sec'], [120, '2 minutes'], [180, '3 minutes']], more: true },
    { key: 'cards', label: 'Cards on the track (switch off for a pure race)', type: 'check', def: true, more: true },
  ],
  validate() { return null; },
};

const ROOT_HTML = `
  <div class="kt bleed-box" id="kt">
    <div class="kt-view reaches" id="kt-view"></div>
    ${HUD_HTML}
    <div class="kt-touch hidden" id="kt-touch">
      <div class="kt-steer" id="kt-steer" aria-label="Steer"><span>‹</span><i id="kt-knob"></i><span>›</span></div>
      <button type="button" class="kt-pedal brake" id="kt-brake">Brake</button>
      <button type="button" class="kt-pedal drift" id="kt-drift">Drift</button>
    </div>
    <div class="kt-tools" id="kt-tools"></div>
    <div class="kt-title hidden" id="kt-title"></div>
    <section class="kt-panel kt-garage hidden" id="kt-garage"></section>
    <section class="kt-panel kt-results hidden" id="kt-results"></section>
    <div class="kt-paused hidden" id="kt-paused">Paused</div>
    <div class="kt-loading" id="kt-loading">Opening the garage…</div>
  </div>`;

const TIPS = {
  keys: ['Hold <kbd>Shift</kbd> in a corner to drift, and let go when the sparks turn gold or red', 'Press <kbd>↑</kbd> on the last card of the countdown for a flying start. Too early and you stall', 'Two or three of the same suit play together, and do more', 'Tuck in behind someone for a second and you’ll be pulled along', '<kbd>C</kbd> looks behind you. <kbd>R</kbd> puts you back on the road'],
  touch: ['Hold Drift in a corner, and let go when the sparks turn gold or red', 'Hold Drift on the last card of the countdown for a flying start. Too early and you stall', 'Two or three of the same suit play together, and do more', 'Tuck in behind someone for a second and you’ll be pulled along', 'Tap a card to play it'],
};
const KEYS_HTML = '<kbd>↑</kbd> go · <kbd>←</kbd> <kbd>→</kbd> steer · <kbd>↓</kbd> brake · <kbd>Shift</kbd> drift · <kbd>Space</kbd> play your cards · <kbd>1</kbd>–<kbd>3</kbd> pick one · <kbd>C</kbd> look back · <kbd>R</kbd> back on the road';

let ctx = null;
let D = null;

// ============================================================= module lifecycle
export function mount(c) {
  ctx = c;
  c.root.innerHTML = ROOT_HTML;
  c.pills.innerHTML = '<span class="pill hidden" id="kt-pill"></span>';
  D = {
    st: null, race: null, key: null, phase: null, garage: null, view: null, opening: 0, drawn: 0, asked: 0, watch: null, last: 0, hudAt: 0, off: new AbortController(),
    clock: { samples: [], at: null, want: null, timer: 0 }, engine: engine(), rescued: -9, stuck: 0, beats: 0, dozing: false, dressed: false, beeped: 0, tip: Math.floor(Math.random() * 5),
  };
  D.hud = new Hud($('#kt'));
  D.ctl = new Controls($('#kt'), { act, active: () => !!D?.race && ['grid', 'race'].includes(D.phase) && !overlaid() });
  D.ctl.auto = !!storage.get('felt.karts.auto', false);
  D.ctl.bind({ steer: $('#kt-steer'), knob: $('#kt-knob'), drift: $('#kt-drift'), brake: $('#kt-brake') });
  D.size = new ResizeObserver(() => layout());
  D.size.observe($('#kt-view'));
  const signal = D.off.signal;
  document.addEventListener('visibilitychange', onSeen, { signal });
  document.addEventListener('fullscreenchange', tools, { signal });
  // back to the wheel: clicking the track takes the keyboard away from the chat box
  $('#kt').addEventListener('pointerdown', (e) => { if (!e.target.closest('input,button,select')) document.activeElement?.blur?.(); }, { signal });
  tools();
  openView();
  syncClock(true);
  D.raf = requestAnimationFrame(frame);
}

export function unmount() {
  if (!D) return;
  cancelAnimationFrame(D.raf);
  clearTimeout(D.clock.timer);
  D.off.abort();
  D.size.disconnect();
  D.ctl.close();
  D.engine.stop();
  D.view?.dispose();
  document.body.classList.remove('bleeding');
  if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
  D = null;
  ctx = null;
}

const overlaid = () => !$('#modal').classList.contains('hidden');

async function openView(flat = false) {
  const mine = D;
  const turn = ++mine.opening;
  mine.view?.dispose();
  mine.view = null;
  mine.simple = simple();
  let view = null;
  if (!flat && !mine.simple && webgl()) {
    try {
      const mod = await import('../three/karts.js');
      if (D !== mine || turn !== mine.opening) return;
      view = new mod.View($('#kt-view'), { lost() { if (D === mine && turn === mine.opening) { ctx.toast('The 3D view stopped, so here is the simple one'); openView(true); } } });
    } catch (e) { console.warn('House of Karts: no 3D here', e); $('#kt-view canvas')?.remove(); view = null; }
  }
  document.body.classList.toggle('bleeding', !!view);
  if (!view) {
    const mod = await import('../karts/flat.js');
    if (D !== mine || turn !== mine.opening) return;
    view = new mod.View($('#kt-view'));
  }
  D.view = view;
  layout();
  D.drawn = 0;
  $('#kt-loading').classList.add('hidden');
  showScene();
}

export function onLook() { if (D && D.simple !== simple()) openView(); }
export function layout() { const box = $('#kt-view')?.parentElement; if (box) reach(box); D?.view?.resize(); if (D?.race && D.hud.race === D.race) D.hud.drawTrack(D.race.world); }

// ============================================================= one clock for everybody
const mine = () => performance.now();
const serverNow = () => mine() + (D.clock.at ?? 0);

/** Ask the server the time every so often and trust the quickest answer. */
function syncClock(fresh = false) {
  const c = D.clock;
  if (fresh) { c.samples = []; c.asks = 0; }
  clearTimeout(c.timer);
  if (!document.hidden) ctx.post({ t: 'clock', c: mine() });
  c.asks = (c.asks || 0) + 1;
  c.timer = setTimeout(syncClock, c.samples.length < 6 && c.asks < 20 ? 300 : 12000);
}

function onClock(e) {
  const c = D.clock;
  const trip = mine() - e.c;
  if (!(trip >= 0) || trip > 5000) return;
  c.samples.push({ trip, at: e.s + trip / 2 - mine() });
  if (c.samples.length > 10) c.samples.shift();
  c.want = c.samples.reduce((a, b) => (b.trip < a.trip ? b : a)).at;
  if (c.samples.length === 1 || Math.abs(c.want - c.at) > 250) c.at = c.want;
}

/** A covered window can be slowed to a frame a second without being "hidden". Let somebody else do the driving meanwhile. */
function doze(gone) {
  D.beats = gone > 0.4 ? Math.max(0, D.beats) + 1 : gone < 0.12 ? Math.min(0, D.beats) - 1 : 0;
  if (!D.dozing && D.beats >= 4 && D.st?.players.filter((p) => p.connected).length > 1) { D.dozing = true; ctx.post({ t: 'here', on: false }); } else if (D.dozing && D.beats < -20) { D.dozing = false; ctx.post({ t: 'here', on: true }); }
}

function onSeen() {
  const here = !document.hidden;
  ctx.post({ t: 'here', on: here });
  if (here) { D.last = 0; syncClock(true); } else D.engine.stop();
}

// ============================================================= messages
export function onState(st) {
  const m = st.match;
  D.st = st;
  if (D.clock.at === null) D.clock.at = st.now - mine();
  dress(st);
  const live = m && st.room.status === 'playing' && m.phase !== 'over';
  if (!live) {
    D.race = null;
    D.key = null;
    D.phase = null;
    D.engine.stop();
  } else {
    const key = `${st.room.code}|${st.room.game_no}|${m.heat}`;
    const again = m.phase === 'load' && D.phase && D.phase !== 'load';
    if (!D.race || D.key !== key || again) {
      D.key = key;
      D.drawn = 0;
      D.asked = 0;
      D.watch = null;
      D.stuck = 0;
      D.rescued = -9;
      D.tip++;
      D.race = new Race(st, { now: serverNow, tell: (text) => { if (!D.dozing) ctx.fast(text); }, report: (ev) => ctx.post({ t: 'go', heat: m.heat, ev }), cue: onCue });
      D.hud.load(D.race);
    } else D.race.update(st);
    if (m.phase === 'grid' && D.phase !== 'grid') { const chat = $('#chat-input'); if (document.activeElement === chat && !chat.value) chat.blur(); }
    D.phase = m.phase;
  }
  showScene();
}

export function onFast(text) { D?.race?.hear(text); }

export function onEvent(e) {
  if (!D) return;
  if (e.type === 'clock') onClock(e);
  else if (e.type === 'karts' && D.race && e.heat === D.race.heat) D.race.events(e.ev);
}

/** Turn up in the car you drove last time. */
function dress(st) {
  const me = ctx.me(st);
  if (me && D.chose) storage.set('felt.karts.car', { car: me.car, color: me.color });
  if (D.dressed || !me) return;
  D.dressed = true;
  const fav = storage.get('felt.karts.car', null);
  if (fav && CARS[fav.car] && PAINT[fav.color]) ctx.post({ t: 'car', car: fav.car, color: fav.color, gently: true });
}

// ============================================================= what's on show
function showScene() {
  if (!D.view || !D.st) return;
  if (D.race) { if (D.view.race !== D.race) { D.view.load(D.race); D.drawn = 0; } else if (D.view.setNames) D.view.setNames(); D.garage = null; return; }
  const key = JSON.stringify([D.st.room.settings.track, D.st.players.map((p) => [p.id, p.name, p.car, p.color]), D.st.room.status]);
  if (D.garage?.key !== key || D.view.race !== D.garage) { D.garage = makeGarage(key); D.view.load(D.garage); }
}

/** Everyone's cars, parked on the grid. To the view it's just a race that isn't running. */
function makeGarage(key) {
  const st = D.st;
  const id = RACES[(st.room.settings.track || 1) - 1] || 'cardroom';
  const world = D.garage?.world.id === id ? D.garage.world : makeWorld(id);
  let list = [...st.players].sort((a, b) => (b.id === st.me) - (a.id === st.me));
  if (st.room.status === 'over' && st.match) { // the podium: whoever won stands in front
    const order = st.match.table.map((r) => r.pid);
    list = list.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
  }
  const karts = list.map((p, k) => {
    const kart = new Kart(k, { car: p.car });
    Object.assign(kart, { pid: p.id, name: p.name, color: p.color, bot: false, hand: [], shield: 0, solid: 0, ram: 0, done: null });
    const spot = world.spawn(k + 1);
    kart.put({ ...spot, h: spot.h + (k % 2 ? 0.16 : -0.16) });
    world.locate(kart.q, kart.x, kart.z, spot.s);
    kart.y = kart.q.y;
    return kart;
  });
  return { key, world, karts, mine: karts[0], places: karts, phase: 'garage', time: 0, alpha: 1, boxes: world.boxes.map(() => 0), shots: new Map(), chips: new Map(), drives: () => false };
}

/** Whose race are we watching? */
function target() {
  const r = D.race;
  const free = !r.mine || (r.mine.done != null && D.watch);
  if (!free) return r.mine;
  let k = D.watch && r.karts[D.watch.k];
  if (!k) { k = r.places.find((x) => x.done == null) || r.places[0]; D.watch = { k: k.k }; }
  return k;
}

function act(name) {
  const r = D.race;
  if (!r) return false;
  const me = r.mine;
  if (name === 'next') {
    if (me && me.done == null) return false;
    const on = r.places.filter((k) => k.done == null || k === me);
    const at = on.indexOf(target());
    if (on.length) D.watch = { k: on[(at + 1) % on.length].k };
    return true;
  }
  if (!me) return false;
  if (name === 'reset') {
    if (D.phase === 'race' && r.time > 0.5 && me.done == null && r.time - D.rescued > 3) { D.rescued = r.time; D.stuck = 0; r.rescue(me); }
    return true;
  }
  const suit = me.hand[name === 'play' ? 0 : Number(name.slice(-1)) - 1];
  if (suit) r.play(me, suit);
  return true;
}

// ============================================================= every frame
function frame(now) {
  if (!D) return;
  D.raf = requestAnimationFrame(frame);
  const gone = D.last ? (now - D.last) / 1000 : 1 / 60;
  const dt = Math.min(0.1, gone);
  D.last = now;
  doze(gone);
  const c = D.clock;
  if (c.want !== null) c.at += Math.max(-1.5, Math.min(1.5, c.want - c.at)); // ease on to a better reading
  const r = D.race;
  if (!r) {
    if (D.view && D.garage) { D.garage.time = now / 1000; D.view.frame(dt, { mode: 'garage', target: D.garage.mine }); }
    return;
  }
  D.ctl.read(r.input, r.time >= 0);
  r.advance(gone);
  const who = target();
  const mode = r.phase === 'load' || r.phase === 'results' ? 'sweep' : 'drive';
  if (D.view) {
    D.view.frame(dt, { mode, target: who, back: D.ctl.back && mode === 'drive' });
    D.drawn++;
    // drawn twice means the shaders are ready: tell the grid not to wait for us
    if (r.phase === 'load' && D.drawn > 2 && now - D.asked > 1500) { D.asked = now; ctx.post({ t: 'loaded', heat: r.heat }); }
  }
  if (r.phase !== 'load' && r.phase !== 'results') {
    const n = D.hud.count(r.paused ? -9 : r.time);
    if (n !== null) sfx.beep(n === 0);
  }
  if (now - D.hudAt > 80) { const gap = (now - D.hudAt) / 1000; D.hudAt = now; hudTick(r, who, gap); }
  const driving = r.mine && r.mine === who && !r.paused && (r.phase === 'race' || r.phase === 'grid') && r.mine.done == null;
  if (driving) {
    const rev = r.time < 0 ? (r.input.gas || r.input.drift ? 0.55 + Math.random() * 0.06 : 0.12) : Math.min(1, r.mine.speed / 40);
    D.engine.set(rev, r.mine.boost > 0 ? 1 : r.input.gas ? 0.6 : 0.15);
  } else D.engine.stop();
}

function hudTick(r, who, gap) {
  const touch = D.ctl.used === 'touch';
  const me = r.mine;
  const watching = who !== me;
  curtain();
  D.hud.update(r, who, { spectating: watching || me?.done != null, touch });
  const racing = r.phase === 'race' && me && me.done == null && r.time > 0 && !r.paused;
  $('#kt-touch').classList.toggle('hidden', !(touch && me && me.done == null && (r.phase === 'race' || (r.phase === 'grid' && r.time > -3.7))));
  $('#kt').classList.toggle('touching', touch);
  // lost, or stuck against something
  const stuck = racing && me.hurt <= 0 && r.time > 3 && Math.abs(me.forward) < 1.5 && (r.input.gas || r.input.brake);
  D.stuck = stuck ? D.stuck + gap : Math.max(0, D.stuck - gap * 2);
  let tip = '';
  if (racing && me.away > 1.2) tip = '<b>Wrong way</b>';
  else if (racing && D.stuck > 1.5) tip = touch ? '<button type="button" class="btn small" data-g="rescue">Back on the road</button>' : 'Press <kbd>R</kbd> to get back on the road';
  else if (r.phase === 'grid') tip = TIPS[touch ? 'touch' : 'keys'][r.heat === 1 ? 1 : D.tip % 5];
  else if (r.phase === 'race' && !me) tip = `You’re in from the next heat · ${touch ? '<button type="button" class="btn small" data-g="next">Watch someone else</button>' : '<kbd>Tab</kbd> watches someone else'}`;
  else if (r.phase === 'race' && me.done != null) tip = touch ? '<button type="button" class="btn small" data-g="next">Watch someone else</button>' : '<kbd>Tab</kbd> watches the others';
  setHTML($('#kt-tip'), tip);
  // someone's dart has your name on it
  if (racing && D.hud.hunted < 60 && r.time - D.beeped > 0.18 + D.hud.hunted / 90) { D.beeped = r.time; sfx.spark(D.hud.hunted < 20 ? 4 : 2); }
}

function onCue(name, kart, extra) {
  const r = D?.race;
  if (!r) return;
  D.view?.cue(name, kart, extra);
  const h = D.hud;
  const me = !!kart && kart === r.mine;
  if (name === 'jackpot') { h.feed('A <b>jackpot chip</b> is out: worth 5'); sfx.reveal(); return; }
  if (name === 'finish') { if (me) { h.banner(`${ordinal(extra)}!`, extra === 1 ? 'gold big' : 'big', 2600); if (extra === 1) sfx.win(); else sfx.gain(); } else h.feed(`${h.who(kart)} ${extra === 1 ? 'wins it' : `finishes ${ordinal(extra)}`}`); return; }
  if (name === 'ruling') {
    const by = r.karts[extra.by];
    const suit = extra.kind === 'trap' ? 'C' : extra.kind === 'wave' ? 'H' : extra.kind === 'ram' ? 'D' : 'S';
    if (extra.result === 'hit' && by) h.feed(by === kart ? `${h.who(kart)} hit ${me ? 'your' : 'their'} own trap ${suitHTML('C')}` : `${h.who(by)} ${suitHTML(suit)} ${h.who(kart)}`);
    if (by === r.mine && by !== kart) { if (extra.result === 'hit') sfx.gain(); else h.feed(`${h.who(kart)} blocked it ${suitHTML('H')}`); }
    return;
  }
  if (name === 'lap' && extra.best) h.feed(`${h.who(kart)} fastest lap <b class="num">${clock(extra.secs)}</b>`);
  if (!me) return;
  if (name === 'lap') { const next = Math.floor(kart.gates / r.world.gates) + 1; if (next <= r.laps) { h.banner(next === r.laps ? 'Final lap' : `Lap ${next}`, next === r.laps ? 'gold' : ''); sfx.pick(); } } else if (name === 'hop') sfx.whoosh();
  else if (name === 'tier') sfx.spark(extra);
  else if (name === 'boost' || name === 'pad') sfx.boost(name === 'pad' ? 1 : extra);
  else if (name === 'draft') { h.banner('Slipstream', 'small', 900); sfx.boost(1); } else if (name === 'launch') { if (extra) { h.banner(extra === 2 ? 'Perfect start' : 'Good start', extra === 2 ? 'gold' : '', 1100); sfx.boost(2); } else { h.banner('Stalled', 'bad', 1000); sfx.bonk(1); } } else if (name === 'bump' || name === 'nudge') sfx.bonk(Math.min(1, extra / 20));
  else if (name === 'land') sfx.bonk(0.4);
  else if (name === 'draw' && extra > 0) sfx.card();
  else if (name === 'play') { if (extra.suit === 'S') sfx.whoosh(); else if (extra.suit === 'C') sfx.slam(); else if (extra.suit === 'H') sfx.shield(); } else if (name === 'chip') sfx.chip();
  else if (name === 'hurt') { sfx.wipeout(); try { if (navigator.userActivation?.hasBeenActive) navigator.vibrate?.(120); } catch { /* no */ } } else if (name === 'block') { h.banner('Blocked', 'small', 800); sfx.shield(); } else if (name === 'ache') { h.banner('Heartache', 'bad', 1100); sfx.lose(); }
}

// ============================================================= around the race
export function render(st) {
  const m = st.match;
  const live = !!D.race;
  $('#kt').dataset.phase = D.phase || (st.room.status === 'over' ? 'over' : 'lobby');
  $('#kt-paused').classList.toggle('hidden', !(live && st.room.paused));
  const pill = $('#kt-pill');
  pill.classList.toggle('hidden', !live);
  if (live) setHTML(pill, m.heats > 1 ? `<span>${esc(trackName(m.track))} · </span>Heat ${m.heat} of ${m.heats}` : esc(trackName(m.track)));
  const title = $('#kt-title');
  if (live && (m.phase === 'load' || m.phase === 'grid')) {
    const waiting = st.players.filter((p) => p.connected && !m.loaded.includes(p.id));
    setHTML(title, `<p>${m.heats > 1 ? `Heat ${m.heat} of ${m.heats}` : 'One heat for the cup'}</p><h2>${esc(trackName(m.track))}</h2><p>${esc(TRACKS[m.track].blurb)}. ${m.mode === 'arena' ? `Most chips after ${m.secs} seconds wins.` : `${plural(m.laps, 'lap')}.`}</p>
      <p class="hint">${waiting.length && m.phase === 'load' ? `Waiting for ${esc(waiting.slice(0, 3).map((p) => (p.id === st.me ? 'you' : p.name)).join(', '))}` : 'Everyone’s here'}</p>`);
  }
  curtain();
  $('#kt-garage').classList.toggle('hidden', live);
  if (!live) renderGarage(st);
  $('#kt-results').classList.toggle('hidden', !(live && m.phase === 'results'));
  if (live && m.phase === 'results') renderResults(st);
}

/** The track's name stays up until the countdown is about to begin. */
function curtain() {
  const r = D.race;
  const title = r && (r.phase === 'load' || (r.phase === 'grid' && r.time < -3.7));
  $('#kt-title').classList.toggle('hidden', !title);
  D.hud.show(!!r && !title && (r.phase === 'grid' || r.phase === 'race'));
  if (!r) $('#kt-touch').classList.add('hidden');
}

const bar = (v) => `<i style="--v:${Math.round(v * 100)}%"></i>`;
function renderGarage(st) {
  const me = ctx.me(st);
  const owner = Object.fromEntries(st.players.map((p) => [p.color, p]));
  const cars = CAR_IDS.map((id) => {
    const c = CARS[id];
    return `<button type="button" class="kt-car${me?.car === id ? ' on' : ''}" data-g="car" data-car="${id}" aria-pressed="${me?.car === id}">
      <b>${c.name}</b><small>${c.note}</small>
      <span class="kt-stats"><em>Speed</em>${bar((c.top - 28) / 3.4)}<em>Start</em>${bar((c.accel - 9) / 14)}<em>Drift</em>${bar((c.charge - 0.5) / 0.9)}<em>Weight</em>${bar(c.mass / 1.5)}</span></button>`;
  }).join('');
  const paints = PAINT.slice(1).map(([name, color], i) => {
    const p = owner[i + 1];
    const mineToo = p && p.id === st.me;
    return `<button type="button" class="kt-paint${mineToo ? ' on' : ''}" data-g="paint" data-n="${i + 1}" style="--c:${color}" title="${name}${p && !mineToo ? ` (${esc(p.name)})` : ''}" aria-label="${name}" ${p && !mineToo ? 'disabled' : ''}></button>`;
  }).join('');
  setHTML($('#kt-garage'), `<header><h2>Pick your car</h2>${ctx.isHost(st) ? '<button type="button" class="btn ghost small" data-g="settings">Race settings</button>' : ''}</header><div class="kt-cars">${cars}</div><div class="kt-paints" role="group" aria-label="Colour">${paints}</div>
    ${ctx.lobbyBox(st)}
    <p class="kt-keys">${matchMedia('(pointer: coarse)').matches ? 'Your car goes by itself. Steer on the left, hold Drift on the right, and tap a card to play it.' : KEYS_HTML}</p>
    <div class="kt-suits">${[['D', 'Boost'], ['S', 'Dart'], ['C', 'Trap'], ['H', 'Shield']].map(([s, t]) => `<span>${suitHTML(s)} ${t}</span>`).join('')}<span class="hint">Two or three of a kind do more</span></div>`);
}

function renderResults(st) {
  const m = st.match;
  const totals = Object.fromEntries(m.table.map((r, i) => [r.id, { ...r, at: i + 1 }]));
  const name = (id) => totals[id]?.name || 'Someone';
  const arena = m.mode === 'arena';
  const rows = m.results.map((r) => {
    const t = totals[r.id] || {};
    const tags = (r.bonus || []).map((b) => `<small class="kt-tag">${b === 'lap' ? 'fastest lap' : b === 'hits' ? 'most hits' : esc(b)} +1</small>`).join('');
    return `<tr class="${t.pid === st.me ? 'me' : ''}"><td>${r.place}</td><td><i class="kt-dot" style="--c:${paintOf(t.color)}"></i>${esc(name(r.id))} ${tags}</td><td class="num">${arena ? r.purse : r.time != null ? clock(r.time) : 'still out'}</td><td class="num">${r.hits}</td><td class="num gain">+${r.gained}</td><td class="num"><b>${r.points}</b></td></tr>`;
  }).join('');
  const last = m.heat >= m.heats;
  const ready = m.ready.includes(st.me);
  const others = st.players.filter((p) => p.connected && !m.ready.includes(p.id)).length;
  setHTML($('#kt-results'), `<h2>${esc(name(m.results[0]?.id))} wins ${arena ? 'the battle' : 'the race'}</h2>
    <div class="kt-scroll"><table><thead><tr><th></th><th>Driver</th><th>${arena ? 'Chips' : 'Time'}</th><th>Hits</th><th>Points</th><th>Total</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="kt-next"><span>${last ? 'Next: the prize-giving' : `Next: ${esc(trackName(m.programme[m.heat]))}`}${m.deadline && !st.room.paused ? ` in <b class="num" data-until="${m.deadline}"></b>` : ''}</span>
    <button type="button" class="btn primary" data-g="ready" ${ready ? 'disabled' : ''}>${ready ? (others ? `Waiting for ${others}` : 'Ready') : last ? 'To the podium' : 'Ready'}</button></div>`);
}

function tools() {
  const el = $('#kt-tools');
  if (!el) return;
  const can = document.fullscreenEnabled && $('#kt').requestFullscreen;
  const on = !!document.fullscreenElement;
  setHTML(el, can ? `<button type="button" class="icon-btn" data-g="full" title="${on ? 'Leave full screen' : 'Full screen'} (F)" aria-label="${on ? 'Leave full screen' : 'Full screen'}"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${on ? 'M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5' : 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5'}"/></svg></button>` : '');
}

function fullScreen() {
  const el = $('#kt');
  if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
  else el.requestFullscreen?.().catch(() => {});
}

// ============================================================= shell hooks
export function tick() {}

export function onClick(t) {
  const g = t.dataset.g;
  if (!g || !D) return false;
  switch (g) {
    // only what changed: tapping a colour and then a car mustn't undo the colour
    case 'car': case 'paint': if (ctx.send({ t: 'car', ...(g === 'car' ? { car: t.dataset.car } : { color: Number(t.dataset.n) }) })) { D.chose = true; sfx.pick(); } return true;
    case 'play': if (D.race?.mine) D.race.play(D.race.mine, t.dataset.s); t.blur(); return true;
    case 'ready': ctx.send({ t: 'ready', heat: D.st.match.heat }); return true;
    case 'rescue': act('reset'); return true;
    case 'next': act('next'); return true;
    case 'settings': ctx.openTab('host'); return true;
    case 'full': fullScreen(); t.blur(); return true;
    case 'reset-scores': ctx.ask('Reset everyone’s wins?').then((ok) => ok && ctx.send({ t: 'reset' })); return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.key === 'f' || e.key === 'F') { fullScreen(); e.preventDefault(); } else if (e.key === 'Enter' && D.phase === 'results' && !overlaid()) ctx.post({ t: 'ready', heat: D.st.match.heat });
}

export function prefsHTML() {
  return `<label class="check"><input type="checkbox" data-pref="kt-auto" ${storage.get('felt.karts.auto', false) ? 'checked' : ''}><span>Accelerate by itself (always on with touch)</span></label>`;
}
export function onPref(key, on) { if (key === 'kt-auto') { storage.set('felt.karts.auto', on); if (D) D.ctl.auto = on; } }

export function seatEl(pid) { return document.querySelector(`.kt-board li[data-pid="${CSS.escape(pid)}"]:not(.off)`) || $('#kt-tools'); }
export function title() { return D?.phase === 'grid' ? '● On the grid' : null; }

export function playerRow(p, st) {
  const row = st.match?.table.find((r) => r.pid === p.id);
  const car = CARS[p.car]?.name || '';
  return { status: [p.spectating ? 'watching' : '', row && st.room.status !== 'lobby' ? plural(row.points, 'point') : car], nums: `<div class="zero">${plural(p.wins || 0, 'cup')}</div>` };
}
export function departedRow(r) { return { status: `left · played ${r.played}`, nums: `<div class="zero">${plural(r.wins || 0, 'cup')}</div>` }; }
export function hostButtons(st) { return matchHostButtons(st).replace(/ disabled/g, '').replace('Start game', meta.startLabel); }

export function overModal(st) {
  const m = st.match;
  if (!m || m.phase !== 'over') return null;
  const won = m.winners.includes(st.me);
  const names = m.table.filter((r) => m.winners.includes(r.id)).map((r) => r.name);
  const head = !names.length ? 'Grand prix ended' : won ? (names.length > 1 ? 'You share the cup!' : 'The cup is yours!') : `${names.join(' and ')} ${names.length > 1 ? 'share' : 'takes'} the cup`;
  const rows = m.table.map((r, i) => `<tr class="${m.winners.includes(r.id) ? 'first' : ''}"><td>${['🥇', '🥈', '🥉'][i] || `${i + 1}.`} ${esc(r.name)}${r.pid === st.me ? ' <small>(you)</small>' : ''}</td><td>${r.wins}</td><td>${r.hits}</td><td>${r.points}</td></tr>`).join('');
  return {
    key: `${st.room.code}-karts-${st.room.game_no}`,
    html: `<div class="trophy">${won ? '🏆' : '🏁'}</div><h2>${esc(head)}</h2><p class="sub">${m.history.length ? plural(m.history.length, 'heat') : 'No heat was finished'}</p>
      ${m.history.length ? `<table class="standings"><thead><tr><th>Driver</th><th>Heats won</th><th>Hits</th><th>Points</th></tr></thead><tbody>${rows}</tbody></table>` : ''}`,
    again: '<button class="btn primary" data-act="start">Race again</button>',
  };
}

export function leaveText(st) { return st.room.status === 'playing' ? 'Leave the race? A robot will bring your kart home.' : 'Leave the room?'; }
