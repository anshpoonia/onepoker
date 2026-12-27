// Cairn: five days in a lost city, high in the mountains.
// The board is ordinary HTML and always works; js/three/cairn.js builds the 3D city underneath.
// The server sends everything that's legal, so nothing here second-guesses the rules.
import { $, clamp, esc, setHTML, storage } from '../util.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { winsText } from '../match.js';
import * as R from '../cairn/data.js';
import { BOX, SITES, SPOT, WELL, hire, inGorge, isCamp, landings, short, stepY, waysOf } from '../cairn/map.js';
import { COLOUR, I, INK, beast, building, face, paneIcon, picture } from '../cairn/art.js';
import { bag, cap, cardName, crewName, glyphs, good, goods, kindOf, list, plural, say, sentence, signs, siteName, travel, wardenName } from '../cairn/words.js';

export const meta = {
  id: 'cairn',
  title: 'Cairn',
  icon: '🏔️',
  blurb: 'A lost city, high in the mountains, and five days before the pass closes. Build a deck of gear and relics, send scouts into the ruins, settle what guards them, and be first to the gate at the bottom of the stair. Friends, robots, or both.',
  players: '1–4 players + robots',
  get minPlayers() { return D?.st?.room.settings.robots ? 1 : 2; },
  startLabel: 'Set out',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Changes apply from the next game (the turn timer right away).',
  fields: [
    { key: 'robots', label: 'Robots', type: 'select', def: 0, options: [0, 1, 2, 3].map((n) => [n, n ? plural(n, 'robot') : 'None']) },
    { key: 'skill', label: 'Robot skill', type: 'select', def: 1, options: [[0, 'Gentle'], [1, 'Fair'], [2, 'Sharp']] },
    { key: 'turn_seconds', label: 'Time per move', type: 'select', def: 120, options: [[60, '1 min'], [120, '2 min'], [240, '4 min'], [0, 'No limit']] },
    { key: 'stair', label: 'The stair', type: 'select', def: 0, options: [[0, 'Whichever turns up'], ...Object.values(R.STAIRS).map((s, i) => [i + 1, s.name])] },
  ],
  validate() { return null; },
};

const ROOT_HTML = `
  <div class="fa-wrap" id="fa-wrap" data-mode="tabs" data-tab="city">
    <div class="fa-teams" id="fa-teams"></div>
    <div class="fa-main" id="fa-main">
      <nav class="fa-tabs" id="fa-tabs"></nav>
      <div class="fa-city" id="fa-city">
        <div class="fa-world" id="fa-world"></div>
        <div class="fa-zoom"><button class="icon-btn" data-g="zoom" data-d="1" aria-label="Zoom in">+</button><button class="icon-btn" data-g="zoom" data-d="-1" aria-label="Zoom out">−</button></div>
        <div class="fa-news" id="fa-news" aria-live="polite"></div>
      </div>
      <section class="fa-stair" id="fa-stair"><div class="fa-well" id="fa-well"></div></section>
      <section class="fa-wagon" id="fa-wagon"></section>
      <div class="fa-tray hidden" id="fa-tray"></div>
      <aside class="fa-mat" id="fa-mat"></aside>
      <div class="fa-mid hidden" id="fa-mid"></div>
    </div>
    <input type="file" id="fa-file" accept=".json,application/json" hidden>
  </div>`;
const DOCK_HTML = `
  <div class="dock-inner fa-dock">
    <div class="fa-line"><div class="dock-status" id="fa-status"></div><div class="actions" id="fa-actions"></div></div>
    <div class="fa-me" id="fa-me"></div>
  </div>`;

let ctx = null;
let D = null;
const fresh = () => ({ sel: null, pay: null, pick: null });

export function mount(c) {
  ctx = c;
  D = { st: null, view: null, pointers: new Map(), key: '', tab: 'city', peek: null, wall: false, ...fresh() };
  c.root.innerHTML = ROOT_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = '<span class="pill" id="fa-pill"></span><span class="pill subtle" id="fa-pill2"></span>';
  const city = $('#fa-city');
  city.addEventListener('pointerdown', onDown);
  city.addEventListener('pointermove', onMove);
  for (const e of ['pointerup', 'pointercancel', 'pointerleave']) city.addEventListener(e, onUp);
  city.addEventListener('wheel', onWheel, { passive: false });
  $('#fa-file').addEventListener('change', (e) => onFile(e.target));
  D.fx = open3D(city, 'cairn', {});
  D.size = new ResizeObserver(() => layout());
  D.size.observe($('#fa-wrap'));
  D.size.observe(city);
}

export function unmount() {
  for (const t of ['newsT', 'autoT']) clearTimeout(D?.[t]);
  D?.size.disconnect();
  D?.fx.close();
  D = null;
  ctx = null;
}

// ===================================================================== helpers
const live = (st = D.st) => (st?.match && st.room.status !== 'lobby' ? st.match : null);
const row = (pid, st = D.st) => st.match?.players.find((p) => p.id === pid);
const mine = (st = D.st) => row(st.me, st);
const who = (pid) => D.st.room.robots?.[pid] || ctx.nameOf(pid, D.st);
const isMe = (pid) => pid === D.st.me;
const tint = (banner) => `--c:${COLOUR[banner]};--k:${INK[banner]}`;
const hue = (pid) => COLOUR[row(pid)?.banner] || '#8d8378';
const at = (stair, id) => (id ? R.STAIRS[stair].landings[id][0] : 0);
const lacking = (cost, p) => Object.fromEntries(Object.entries(cost).filter(([k, n]) => p && p.stock[k] < n));
const helm = (banner, cls = '') => `<i class="helm ${cls}" style="${tint(banner)}">${I.scout}</i>`;

function send(t, extra = {}) {
  const m = D.st.match;
  const now = performance.now();
  if (D.sent?.seq === m?.seq && now - D.sent.at < 1500) return false; // a double click: the first one is on its way
  D.sent = { seq: m?.seq, at: now };
  return ctx.send({ t, seq: m?.seq, round: m?.round, ...extra });
}
export const seatEl = (pid) => document.querySelector(`.fa-team[data-p="${pid}"]`);
export function title(st) { return st.legal ? '● Your turn' : null; }

// ===================================================================== the view of the city
const host = () => { const el = $('#fa-city'); return { w: el.clientWidth, h: el.clientHeight }; };
const fitK = () => { const { w, h } = host(); return Math.min((w - 4) / BOX.w, (h - 4) / BOX.h); };
function settle(v) { // keep the city on screen
  const { w, h } = host();
  const [mw, mh] = [BOX.w * v.k, BOX.h * v.k];
  v.x = mw <= w ? (w - mw) / 2 : clamp(v.x, w - mw - 12, 12);
  v.y = mh <= h && !D.slack ? (h - mh) / 2 : clamp(v.y, h - Math.max(mh, h) - 12 - (D.slack || 0), 12);
  return v;
}
function firstView() {
  const { w, h } = host();
  const fit = fitK();
  const k = fit >= 0.6 ? Math.min(fit, 1.5) : 0.8; // on a phone, start close enough to read and let them drag
  return settle({ k, x: w / 2 - BOX.w * k * (k > fit ? 0.32 : 0.5), y: k > fit ? 0 : h / 2 - (BOX.h * k) / 2 });
}
function applyView() {
  const v = D.view;
  if (!v) return;
  $('#fa-world').style.transform = `translate(${v.x}px, ${v.y}px) scale(${v.k})`;
  syncFx();
}
function zoomAt(k, px, py) {
  const v = D.view;
  const to = clamp(k, Math.min(fitK(), 1.5), 2.4);
  const f = to / v.k;
  D.view = settle({ k: to, x: px - (px - v.x) * f, y: py - (py - v.y) * f });
  D.moved = true;
  applyView();
}
/** Bring a place into view if it's off screen (phones). */
function show(id) {
  const v = D.view;
  const p = SPOT[id];
  if (!v || !p || v.k <= D.fit * 1.01 || D.pointers.size) return;
  const { w, h } = host();
  const [sx, sy] = [v.x + p[0] * v.k, v.y + p[1] * v.k];
  if (sx > 60 && sx < w - 60 && sy > 60 && sy < h * 0.7) return;
  glide(settle({ k: v.k, x: w / 2 - p[0] * v.k, y: h * 0.45 - p[1] * v.k }));
}
function glide(goal) {
  const v = D.view;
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
const spot = (e) => { const b = $('#fa-city').getBoundingClientRect(); return { x: e.clientX - b.left, y: e.clientY - b.top }; };
function onDown(e) {
  if (e.target.closest('.fa-zoom')) return;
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
  e.preventDefault();
  const q = spot(e);
  zoomAt(D.view.k * Math.exp(-clamp(e.deltaY, -60, 60) * 0.006), q.x, q.y);
}

// ===================================================================== state
const AT = { dive: 'city', settle: 'city', again: 'city', home: 'city', buy: 'wagon', borrow: 'wagon', recruit: 'wagon', study: 'stair' }; // where each step is answered
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  const pm = prev && live(prev);
  clearTimeout(D.autoT);
  if (!m) { Object.assign(D, fresh(), { peek: null, key: '', wall: false }); return; }
  const l = st.legal;
  const key = `${st.room.game_no}|${m.seq}|${l ? 1 : 0}`;
  if (key !== D.key) { // somebody did something: whatever was half chosen may not hold any more
    const keep = l && D.key.split('|')[2] === '1' && !l.step && D.sel && stillThere(D.sel, st) && D.sel.t !== 'card' ? D.sel : null;
    Object.assign(D, fresh(), { key, sel: keep });
    if (keep?.t === 'site') suggest(st);
    if (l?.kind === 'step') {
      if (AT[l.step[0]]) D.tab = AT[l.step[0]];
      D.wall = false;
    }
  }
  if (!pm) return;
  const last = m.last;
  if (last && last.n !== pm.last?.n) {
    if (last.kind === 'night') { sfx.night(); if (D.tab === 'stair') D.tab = 'city'; } else if (last.kind === 'find') { sfx.reveal(); if (!isMe(last.pid)) show(last.site); } else if (last.kind === 'trek' || last.kind === 'again') { sfx.whoosh(); if (!isMe(last.pid)) show(last.site); } else if (last.kind === 'settle') sfx.shield();
    else if (last.kind === 'study') sfx.clack(); else if (last.kind === 'buy') sfx.chip();
  }
  const fromLog = (st.log || []).filter((e) => e.id > (D.logSeen || 0) && (e.kind === 'action' || e.kind === 'warn') && e.name);
  D.logSeen = st.log?.length ? st.log[st.log.length - 1].id : 0;
  if (fromLog.length && prev) news(fromLog[fromLog.length - 1]);
  if ((m.hand?.length || 0) > (pm.hand?.length || 0)) sfx.card();
  if (m.phase === 'over' && pm.phase !== 'over') (m.winner === st.me ? sfx.win : sfx.gavel)();
  if (l && !prev.legal) { ctx.yourTurn(); D.tab = l.step && AT[l.step[0]] ? AT[l.step[0]] : 'city'; }
  if (l && l.kind === 'act' && l.acted && storage.get('felt.cairn.auto', false) && nothingLeft(l)) D.autoT = setTimeout(() => { if (D?.st?.legal === l) send('done'); }, 1100);
}
const nothingLeft = (l) => !l.mains && !l.crew.length && !l.favours.length && !l.hooks.length && !Object.values(l.play).some((v) => v === true);
function stillThere(s, st) {
  const m = live(st);
  if (s.t === 'site') return !!st.legal.trek?.[s.k] || !!st.legal.settle?.[s.k];
  if (s.t === 'ware') return m.wagon.gear.includes(s.k) || m.wagon.relic.includes(s.k);
  return false;
}
function news(e) {
  const el = $('#fa-news');
  if (!el) return;
  const p = row(e.pid);
  setHTML(el, `<span style="${p ? tint(p.banner) : ''}"><i class="dot"></i>${esc(e.text)}</span>`);
  el.classList.remove('on');
  void el.offsetWidth; // start the animation again
  el.classList.add('on');
  clearTimeout(D.newsT);
  D.newsT = setTimeout(() => el.classList.remove('on'), 4200);
}
export function onEvent(e) { if (e.type === 'save') downloadSave(e.file, e.name); }
export function onError() { D.sent = null; }
export function onLook() { if (D?.st) render(D.st); }

// ===================================================================== render
export function render(st) {
  D.st = st;
  const m = live(st);
  layout(true);
  $('#fa-pill').textContent = m ? `Day ${m.day} of ${m.days}` : 'Cairn';
  $('#fa-pill2').textContent = m ? R.STAIRS[m.stair].name : plural(Math.min(4, st.players.length + st.room.settings.robots), 'company', 'companies');
  $('#fa-pill2').title = m ? R.STAIRS[m.stair].about : '';
  $('#fa-wrap').classList.toggle('playing', !!m);
  renderTeams(st);
  renderTabs(st);
  renderCity(st);
  renderStair(st);
  renderWagon(st);
  renderTray(st);
  renderMat(st);
  renderMid(st);
  renderDock(st);
  if (!D.view) layout();
  // the stair is taller than a phone: open it where your next step is
  if (D.tab === 'stair' && D.shown !== 'stair') {
    const box = $('#fa-stair');
    const n = box.querySelector('.fa-node.can') || box.querySelector('.fa-node.near');
    if (n) box.scrollTop = (n.offsetTop * box.scrollHeight) / WELL.h - box.clientHeight / 2;
  }
  D.shown = D.tab;
}
const repaint = () => render(D.st);

function renderTeams(st) {
  const m = live(st);
  const el = $('#fa-teams');
  el.classList.toggle('hidden', !m);
  if (!m) return;
  el.dataset.n = m.players.length;
  setHTML(el, m.players.map((p) => {
    const pl = st.players.find((x) => x.id === p.id);
    const state = p.passed ? 'done for the day' : p.bot || p.gone ? 'robot' : pl?.away ? 'away' : pl && !pl.connected ? 'offline' : isMe(p.id) ? 'you' : '';
    const idle = p.scouts.filter((d) => !d).length;
    return `<button class="fa-team${m.turn === p.id ? ' on' : ''}${p.passed ? ' out' : ''}${D.peek === p.id ? ' lit' : ''}" data-g="peek" data-p="${p.id}" style="${tint(p.banner)}" title="The ${esc(R.BANNERS[p.banner])} Company: see everything they have">
      <i class="helm">${I.scout}</i><span class="n"><b>${esc(who(p.id))}</b>${state ? ` <small>${state}</small>` : ''}</span><span class="pts" title="Points if the pass closed now">${p.score.total}</span>
      <span class="s">${R.GOODS.map((g) => `<span class="${p.stock[g] ? '' : 'nil'}" title="${cap(R.PLURAL[g])}">${I[g]}${p.stock[g]}</span>`).join('')}<span title="Cards in hand" class="hc">${I.card}${p.cards}</span><span title="Scouts still in camp" class="dv">${Array.from({ length: R.SCOUTS }, (_, i) => `<i class="${i < idle ? 'on' : ''}"></i>`).join('')}</span></span></button>`;
  }).join(''));
}

function renderTabs(st) {
  const m = live(st);
  const el = $('#fa-tabs');
  const l = st.legal;
  $('#fa-wrap').dataset.tab = D.tab;
  el.classList.toggle('hidden', !m);
  if (!m) return;
  const want = l?.step ? AT[l.step[0]] : null;
  const side = D.mode === 'side';
  const now = side && D.tab === 'city' ? D.side || 'wagon' : D.tab;
  setHTML(el, [['city', 'City', I.scout], ['wagon', 'Wagon', I.gear], ['stair', 'Stair', I.lamp]].filter(([k]) => !side || k !== 'city')
    .map(([k, t, i]) => `<button class="${now === k ? 'on' : ''}${want === k ? ' want' : ''}" data-g="tab" data-k="${k}">${i}${t}</button>`).join(''));
  $('#fa-wrap').dataset.side = now === 'city' ? 'wagon' : now;
}

// --------------------------------------------------------------------- the city
/** Which places can be tapped for what right now: {site: class}. */
function targets(st) {
  const l = st.legal;
  const out = {};
  if (!l) return out;
  const op = l.step?.[0];
  if (l.trek && (!l.step || op === 'trek')) for (const [k, r] of Object.entries(l.trek)) if (r.pay) out[k] = 'can';
  if (l.settle && (!l.step || op === 'settle')) for (const [k, r] of Object.entries(l.settle)) if (r.ok) out[k] = 'can calm';
  if (op === 'again') for (const k of l.options) out[k] = 'can';
  if (op === 'home') for (const k of mine(st).scouts) if (k) out[k] = 'can';
  if (D.sel?.t === 'site') out[D.sel.k] = `${out[D.sel.k] || ''} sel`;
  return out;
}

const slot = (need, p) => (p ? `<span class="berth full" style="${tint(p.banner)}" title="${esc(who(p.id))}">${I.scout}</span>` : `<span class="berth" title="To get here: ${travel(need)}">${signs(need)}</span>`);
function plaque(id, m, st) {
  const n = m ? m.players.length : 2;
  const camp = isCamp(id);
  const x = m?.spots[id];
  const known = camp || x?.tile;
  const tile = camp ? id : x?.tile || '?';
  const berths = camp ? (n > 2 ? [R.CAMPS[id][1], R.CAMPS[id][2]] : [R.CAMPS[id][1]]) : [inGorge(id) ? R.GORGE[id] : R.LEDGES[id]];
  const here = m ? m.players.flatMap((p) => p.scouts.filter((d) => d === id).map(() => p)) : [];
  const gives = camp ? R.CAMPS[id][3] : known ? R.TILES[tile][1] : null;
  const find = m && !known ? (st.legal?.trek?.[id]?.find ?? (inGorge(id) ? R.FIND_GORGE : R.FIND_LEDGE)) : 0;
  const w = x?.warden;
  const cost = w ? st.legal?.settle?.[id]?.cost || R.WARDENS[w][1] : null;
  return `<span class="pic">${building(tile)}${w ? `<i class="wd">${beast(w)}</i>` : ''}</span>
    <span class="sign"><b class="nm">${esc(known ? siteName(id, m) : inGorge(id) ? 'The gorge' : 'Unfound')}</b>
    <span class="ln">${berths.map((b, i) => slot(b, here[i])).join('')}${known ? `<span class="gives">${glyphs(gives)}</span>` : `<span class="cost" title="Leagues to find it">${m ? find : ''}${I.league}</span><span class="gives masks">${(x?.masks || []).map((k) => `<span class="mk" title="A mask (3 points), and: ${esc(sentence(R.MASKS[k]))}">${I.mask}${glyphs(R.MASKS[k])}</span>`).join('')}</span>`}</span>
    ${w ? `<span class="ln guard" title="${esc(wardenName(w))}: settle it for ${esc(goods(R.WARDENS[w][1]))}">${I.warden}<span class="gives">${bag(cost)}</span><span class="v">${R.WARDENS[w][2]}${I.star}</span></span>` : ''}</span>`;
}

function renderCity(st) {
  const m = live(st);
  const goal = targets(st);
  const el = $('#fa-world');
  const last = m?.last;
  el.classList.toggle('busy', !!st.legal && Object.values(goal).some((c) => c.includes('can')));
  el.dataset.day = m?.day || 1;
  setHTML(el, `<div class="land"><i class="t1"></i><i class="t2"></i><i class="t3"></i><i class="mist"></i></div>${SITES.map((id) => {
    const [x, y] = SPOT[id];
    const lit = last && last.site === id && ['trek', 'find', 'again', 'settle'].includes(last.kind) && m.seq - last.n < 2;
    return `<button class="fa-site ${isCamp(id) ? 'camp' : inGorge(id) ? 'gorge' : 'ledge'}${m && !isCamp(id) && !m.spots[id].tile ? ' lost' : ''} ${goal[id] || ''}${lit ? ' lit' : ''}" style="left:${x}px;top:${y}px" data-g="site" data-k="${id}">${plaque(id, m, st)}</button>`;
  }).join('')}`);
  syncFx();
}

function syncFx() {
  if (!D?.fx || !D.view) return;
  const m = D.st && live();
  const scouts = [];
  if (m) {
    const seen = {};
    for (const p of m.players) p.scouts.forEach((d, i) => { if (d) { seen[d] = (seen[d] || 0) + 1; scouts.push({ key: `${p.id}-${i}`, site: d, n: seen[d], banner: p.banner }); } });
  }
  D.fx.sync({
    view: D.view, day: m?.day || 1, scouts, colours: COLOUR, last: m?.last, seq: m?.seq,
    sites: SITES.map((id) => ({ id, tile: isCamp(id) ? id : m?.spots[id].tile || '?', warden: m?.spots[id]?.warden || null })),
    sel: D.sel?.t === 'site' ? D.sel.k : null,
  });
}

// --------------------------------------------------------------------- the stair
const landingInfo = (stair, id) => R.STAIRS[stair].landings[id];
function renderStair(st) {
  const m = live(st);
  const stair = m?.stair || Object.keys(R.STAIRS)[Math.max(0, st.room.settings.stair - 1)];
  const spots = landings(stair);
  const l = st.legal;
  const me = m && mine(st);
  const paths = (l?.study || []);
  const by = {};
  for (const r of paths) if (r.who !== 'pane') (by[r.to] ||= []).push(r);
  const lines = waysOf(stair).map(([a, b]) => {
    const [[x1, y1], [x2, y2]] = [spots[a], spots[b]];
    return `<path d="M${x1} ${y1 + 17}C${x1} ${y1 + 28} ${x2} ${y2 - 28} ${x2} ${y2 - 17}"/>`;
  }).join('');
  const marks = {};
  if (m) for (const p of m.players) for (const w of ['lamp', 'log']) (marks[p[w]] ||= []).push([p, w]);
  const nodes = Object.entries(spots).map(([id, [x, y]]) => {
    const cost = id ? landingInfo(stair, id)[1] : null;
    const open = by[id];
    const ok = open?.some((r) => r.ok);
    const find = m?.finds[id];
    const on = marks[id] || [];
    return `<button class="fa-node${id === 'gate' ? ' gate' : id ? '' : ' head'}${ok ? ' can' : open ? ' near' : ''}${D.sel?.t === 'node' && D.sel.k === id ? ' sel' : ''}" style="left:${x}px;top:${y}px" data-g="node" data-k="${id}" ${open ? '' : 'tabindex="-1"'}>
      <span class="c">${id ? bag(cost, me && open ? lacking(open[0].cost, me) : {}) : 'Head of the stair'}</span>${find ? `<span class="fd" title="${esc(R.FINDS[find][0])}: for the first lamp here, ${esc(sentence(R.FINDS[find][1]))}">${glyphs(R.FINDS[find][1])}</span>` : ''}
      ${on.length ? `<span class="who">${on.map(([p, w]) => `<i class="m-${w}" style="${tint(p.banner)}" title="${esc(who(p.id))}'s ${w}">${I[w]}</i>`).join('')}</span>` : ''}</button>`;
  }).join('');
  const rows = Array.from({ length: R.LAST }, (_, i) => i + 1).map((n) => {
    const [lg, lp] = R.LAMP[n];
    const [gg, gp] = R.LOG[n];
    return `<div class="fa-step" style="top:${stepY(n)}px"><span class="l"><b>${lp}</b>${glyphs(lg)}</span><span class="r">${glyphs(gg)}<b>${gp}</b></span></div>`;
  }).join('');
  const rank = m ? R.GATE_RANK.slice(0, m.players.length) : R.GATE_RANK;
  const panes = Object.entries(R.PANES).map(([k, [name, cost, pts]]) => {
    const r = paths.find((x) => x.who === 'pane' && x.to === k);
    return `<button class="fa-pane${r?.ok ? ' can' : ''}${D.sel?.t === 'pane' && D.sel.k === k ? ' sel' : ''}" data-g="pane" data-k="${k}" title="${esc(name)}: ${pts} points for ${esc(goods(cost))}">${paneIcon(k)}<b>${pts}</b><span>${bag(cost)}</span><small>${m ? m.panes[k] : ''} left</small></button>`;
  }).join('');
  setHTML($('#fa-well'), `<svg class="ways" viewBox="0 0 ${WELL.w} ${WELL.h}" width="${WELL.w}" height="${WELL.h}" aria-hidden="true">${lines}</svg>
    <div class="fa-cap l" title="The lamp goes first">${I.lamp}Lamp</div><div class="fa-cap r" title="The log can never be further down than the lamp">Log${I.log}</div>${rows}${nodes}
    <div class="fa-panes"><small class="first" title="Extra points for reaching the gate first, second, third…">first lamps here: ${rank.filter(Boolean).map((n) => `+${n}`).join(', ')}</small>${panes}</div>`);
}

// --------------------------------------------------------------------- cards and the wagon
function cardHTML(k, { g = 'ware', cls = '', price = null, dear = {}, attr = '', off = false, tag = '' } = {}) {
  const kind = kindOf(k);
  const [name, pts, go, quick, steps] = R.CARDS[k];
  return `<button class="fa-card ${kind} ${cls}" data-g="${g}" data-k="${k}" ${attr} ${off ? 'disabled' : ''} title="${esc(name)}${steps.length ? `: ${esc(say(steps))}` : ''}">
    <span class="top"><span class="go">${signs(go)}</span>${quick ? '<i class="q" title="Quick: doesn\'t use your action">quick</i>' : ''}${pts ? `<span class="pt" title="Points at the end">${pts}</span>` : ''}</span>
    ${picture(k, kind)}<b class="nm">${esc(name)}</b><span class="fx">${glyphs(steps) || '<em>only boots</em>'}</span>${price ? `<span class="pr">${Object.keys(price).length ? bag(price, dear) : 'free'}</span>` : ''}${tag}</button>`;
}
const wareCost = (k) => (k in R.RELICS ? { league: R.RELICS[k] } : { coin: R.GEAR[k] });

function renderWagon(st) {
  const m = live(st);
  const el = $('#fa-wagon');
  if (!m) { setHTML(el, ''); return; }
  const l = st.legal;
  const me = mine(st);
  const op = l?.step?.[0];
  const one = (k) => {
    if (!k) return '<span class="fa-card gap" aria-hidden="true"></span>';
    const r = l?.buy?.[k];
    const cost = r ? r.cost : wareCost(k);
    const can = op === 'borrow' ? l.options.includes(k) : !!r?.ok;
    return cardHTML(k, { cls: `${can ? 'can' : ''}${D.sel?.t === 'ware' && D.sel.k === k ? ' sel' : ''}`, price: cost, dear: r && me ? lacking(cost, me) : {} });
  };
  const crew = m.offer.map((k, i) => (k ? `<button class="fa-hire${op === 'recruit' ? ' can' : ''}${D.sel?.t === 'hire' && D.sel.k === k ? ' sel' : ''}" data-g="hire" data-k="${k}" data-i="${i}" title="${esc(R.CREW[k][0])}. ${esc(say(R.CREW[k][1]))}">${face(k)}<b>${esc(crewName(k))}</b><span class="fx">${glyphs(R.CREW[k][1])}</span></button>` : '<span class="fa-hire gap"></span>')).join('');
  setHTML(el, `<div class="row"><div class="set relics"><h4>Relics<small>paid in leagues, work at once</small></h4><div class="cards">${m.wagon.relic.map(one).join('')}</div></div>
    <div class="line" title="The rope. Every night it moves one card on, and the traders take away the card on either side">${I.rope}</div>
    <div class="set gears"><h4>Gear<small>paid in coins, goes under your deck</small></h4><div class="cards">${m.wagon.gear.map(one).join('')}</div></div>
    <div class="set crews"><h4>Looking for work<small>the log takes them on</small></h4><div class="cards">${crew}</div></div></div>`);
}

// ===================================================================== choosing
/** Mark the cards the server suggests for a journey. */
function suggest(st) {
  const r = st.legal?.trek?.[D.sel?.k];
  D.pay = null;
  if (!r?.pay) return;
  const hand = [...st.match.hand];
  D.pay = r.pay.cards.map((c) => { const i = hand.indexOf(c); hand[i] = null; return i; });
}
/** What a journey costs with the cards marked now. */
function fare(st) {
  const l = st.legal;
  const r = l.trek[D.sel.k];
  const hand = st.match.hand;
  const me = mine(st);
  let left = short(r.need, l.step?.[0] === 'trek' ? l.step[1] : '');
  for (const k of [...me.credit].sort((a, b) => 'frbB'.indexOf(a) - 'frbB'.indexOf(b))) { const after = short(left, k); if (after.length < left.length) left = after; }
  const picked = (D.pay || []).map((i) => hand[i]);
  const miss = short(left, picked.map((c) => R.CARDS[c][2]).join(''));
  const extra = picked.find((c, i) => short(left, picked.filter((_, j) => j !== i).map((x) => R.CARDS[x][2]).join('')) === miss);
  const coins = hire(miss);
  return { need: r.need, left, miss, coins, extra, find: r.find, ok: !extra && coins <= me.stock.coin && r.find <= me.stock.league };
}

const btn = (g, text, { cls = '', off = false, data = '', key = '' } = {}) => `<button class="btn ${cls}" data-g="${g}" ${data} ${off ? 'disabled' : ''}>${text}${key ? ` <kbd>${key}</kbd>` : ''}</button>`;
const yes = (g, text, off = false, data = '') => btn(g, text, { cls: 'primary', off, data, key: '↵' });
const nope = (text = 'Cancel') => btn('cancel', text, { cls: 'ghost' });
const no = (text = 'No thanks') => btn('skip', text, { cls: 'ghost' });
const tray = (pic, head, body, btns, cls = '') => `<div class="fa-pick ${cls}">${pic ? `<div class="p">${pic}</div>` : ''}<div class="t"><h3>${head}</h3>${body}<div class="b">${btns}</div></div></div>`;
const aside = (s) => `<p class="aside">${esc(s)}</p>`;

function renderTray(st) {
  const el = $('#fa-tray');
  const m = live(st);
  let html = '';
  if (m && m.phase !== 'over') html = (st.legal?.kind === 'step' && stepTray(st, m, st.legal)) || (D.sel ? lookTray(st, m) : '') || (D.wall ? wallTray(st, m) : '');
  // when everything is on screen at once, sit over whichever part isn't being used
  const op = st.legal?.step?.[0];
  const buying = ['ware', 'hire'].includes(D.sel?.t) || ['buy', 'borrow', 'recruit'].includes(op);
  el.classList.toggle('low', !buying);
  el.classList.toggle('hidden', !html);
  setHTML(el, html);
  keepClear(el);
}
/** Don't cover the place that's being talked about. */
function keepClear(el) {
  const k = el.offsetHeight && D.sel?.t === 'site' && D.mode !== 'all' ? D.sel.k : null;
  if (!D.view || (!k && !D.slack)) return;
  if (!k) { D.slack = 0; glide(settle({ ...D.view })); return; }
  const over = D.view.y + (SPOT[k][1] + 78) * D.view.k - (host().h - el.offsetHeight - 14); // how much of its sign is covered
  if (over <= 0) return;
  D.slack = Math.max(D.slack || 0, el.offsetHeight + 20); // let the city slide further up than usual while the tray is open
  D.moved = true;
  glide(settle({ ...D.view, y: D.view.y - over }));
}

function lookTray(st, m) {
  const l = st.legal;
  const me = mine(st);
  const { t, k } = D.sel;
  if (t === 'site') return siteTray(st, m, l, me, k);
  if (t === 'ware') {
    const relic = k in R.RELICS;
    const r = l?.buy?.[k];
    const cost = r ? r.cost : wareCost(k);
    const [name, pts, go, quick, steps, line] = R.CARDS[k];
    const why = !l ? '' : !l.buy ? 'You\'ve had your action this turn' : r && !r.ok ? `You need ${goods(Object.fromEntries(Object.entries(lacking(cost, me)).map(([g, n]) => [g, n - me.stock[g]])))} more` : '';
    return tray(picture(k, relic ? 'relic' : 'gear'), esc(name), `<p>${relic ? '<b>Works as soon as you buy it:</b> ' : ''}${esc(relic ? sentence(steps) : say(steps))}${relic ? '. Waking it from your hand later costs 1 tile.' : quick ? ' <span class="tag">quick</span>' : ''}</p>
      <p class="facts"><span>${signs(go)} for travel</span><span>${plural(pts, 'point')}</span><span>${relic ? 'Then it joins today\'s cards' : 'Goes to the bottom of your deck'}</span></p>${aside(line)}`,
    `${l ? yes('buy', `Buy for ${goods(cost) === 'nothing' ? 'nothing' : goods(cost)}`, !r?.ok, `data-k="${k}"`) : ''}${why ? `<small class="why">${why}</small>` : ''}${nope('Close')}`);
  }
  if (t === 'card') {
    const c = m.hand[k];
    if (!c) return '';
    const kind = kindOf(c);
    const [name, pts, go, quick, steps, line] = R.CARDS[c];
    const ok = l?.play?.[c];
    return tray(picture(c, kind), esc(name), `<p>${esc(say(steps)) || 'Worth −1 at the end, and gets in the way until then. Use it for its boots, or get rid of it.'}${quick ? ' <span class="tag">quick</span>' : ''}</p>
      <p class="facts"><span>${signs(go)} for travel</span><span>${plural(pts, 'point')}</span>${kind === 'relic' ? '<span>Waking it costs 1 tile</span>' : ''}</p>${aside(line)}`,
    `${l && steps.length ? yes('play', kind === 'relic' ? 'Wake it for 1 tile' : 'Play it', ok !== true, `data-k="${c}"`) : ''}${l && typeof ok === 'string' && steps.length ? `<small class="why">${esc(ok)}</small>` : ''}${nope('Close')}`);
  }
  if (t === 'node') {
    const [n, cost] = k ? landingInfo(m.stair, k) : [0, {}];
    if (!k) return '';
    const find = m.finds[k];
    const rows = (l?.study || []).filter((r) => r.to === k && r.who !== 'pane');
    const info = (w, T) => `<p>${I[w]} <b>${cap(w)}:</b> ${T[n][0].length ? `${esc(sentence(T[n][0]))}. ` : ''}${plural(T[n][1], 'point')} for being here</p>`;
    const buttons = rows.map((r) => yes('study', `${I[r.who]} Bring the ${r.who}`, !r.ok, `data-w="${r.who}" data-k="${k}"`)).join('');
    return tray('', k === 'gate' ? 'The Last Gate' : `Step ${n}`, `<p>Costs ${goods(rows[0]?.cost || cost)}.</p>${info('lamp', R.LAMP)}${info('log', R.LOG)}
      ${find ? `<p>${I.find} <b>${esc(R.FINDS[find][0])}</b> for the first lamp here: ${esc(sentence(R.FINDS[find][1]))}.</p>` : ''}${k === 'gate' ? '<p>With your lamp here, you can set panes in the great mosaic.</p>' : ''}`,
    `${buttons || (l && !l.study ? '<small class="why">You\'ve had your action this turn</small>' : '')}${rows.length && !rows.some((r) => r.ok) ? `<small class="why">You need ${goods(Object.fromEntries(Object.entries(lacking(rows[0].cost, me)).map(([g, x]) => [g, x - me.stock[g]])))} more</small>` : ''}${nope('Close')}`);
  }
  if (t === 'pane') {
    const [name, cost, pts] = R.PANES[k];
    const r = (l?.study || []).find((x) => x.who === 'pane' && x.to === k);
    return tray('', esc(name), `<p>${plural(pts, 'point')}. Costs ${goods(r?.cost || cost)}.</p>${me?.lamp === 'gate' ? '' : '<p>Your lamp has to reach the Last Gate first.</p>'}`, `${r ? yes('study', 'Set it in the mosaic', !r.ok, `data-w="pane" data-k="${k}"`) : ''}${nope('Close')}`);
  }
  if (t === 'hire') {
    const [name, a, b, line] = R.CREW[k];
    return tray(face(k), esc(name), `<p><b>Once a day:</b> ${esc(sentence(a))}.</p><p><b>As an old hand:</b> ${esc(sentence(b))}.</p>${aside(line)}`, nope('Close'), 'crew');
  }
  if (t === 'aide') {
    const c = me?.crew[k];
    if (!c) return '';
    const [name, a, b, line] = R.CREW[c[0]];
    const ok = l?.crew?.includes(k);
    return tray(face(c[0]), esc(name), `<p>${esc(say(c[1] ? b : a))} <span class="tag">quick</span></p>${c[1] ? '<p class="soft">An old hand.</p>' : `<p class="soft">As an old hand: ${esc(sentence(b))}.</p>`}${aside(line)}`,
      `${l ? yes('use', c[2] ? 'Send them' : 'Worked today', !ok, `data-i="${k}"`) : ''}${nope('Close')}`, 'crew');
  }
  if (t === 'warden') {
    const w = me?.wardens[k];
    if (!w) return '';
    const ok = l?.favours?.includes(k);
    return tray(beast(w[0]), esc(wardenName(w[0])), `<p>It owes you a favour, once: ${esc(sentence(R.WARDENS[w[0]][3]))}. <span class="tag">quick</span></p><p class="facts"><span>${R.WARDENS[w[0]][2]} points</span></p>${aside(R.WARDENS[w[0]][4])}`,
      `${l ? yes('favour', w[1] ? 'Already repaid' : 'Call it in', !ok, `data-i="${k}"`) : ''}${nope('Close')}`);
  }
  return '';
}

function siteTray(st, m, l, me, k) {
  const r = l?.trek?.[k];
  const calm = l?.settle?.[k];
  const x = m.spots[k];
  const known = isCamp(k) || x.tile;
  const w = x?.warden;
  const name = siteName(k, m);
  const line = isCamp(k) ? R.CAMPS[k][4] : known ? R.TILES[x.tile][2] : '';
  const gives = isCamp(k) ? R.CAMPS[k][3] : known ? R.TILES[x.tile][1] : null;
  let body = known ? `<p>${esc(say(gives))}</p>` : `<p>Whoever finds it takes ${x.masks.length > 1 ? 'both masks' : 'the mask'}, worth ${x.masks.length * R.MASK_KEPT} points and <span class="inl">${x.masks.map((q) => glyphs(R.MASKS[q])).join('')}</span>, and uses whatever is there. ${inGorge(k) ? 'The richest places are down here. ' : ''}Something will be guarding it.</p>`;
  const b = [];
  if (w) {
    const [wn, cost, pts, favour, wl] = R.WARDENS[w];
    body += `<div class="fa-guard">${beast(w)}<p><b>${esc(wn)}</b> watches this place. A scout still here at nightfall catches a chill.<br>Settle it for ${bag(calm?.cost || cost)}: ${pts} points, and once, ${esc(sentence(favour))}.<br><i>${esc(wl)}</i></p></div>`;
    if (calm) b.push(yes('settle', 'Settle it', !calm.ok, `data-k="${k}"`));
  }
  if (r) {
    const f = fare(st);
    const miss = f.miss ? `, and ${plural(f.coins, 'coin')} to hire ${travel(f.miss)}` : '';
    const chosen = (D.pay || []).map((i) => cardName(m.hand[i]));
    body += `<div class="fa-fare"><span class="need">Needs ${signs(f.need)}${f.find ? `<span class="g">${f.find > 1 ? `<b>${f.find}</b>` : ''}${I.league}</span>` : ''}</span><span>${chosen.length || f.miss ? `Paying with ${chosen.length ? esc(list(chosen)) : 'no cards'}${miss}` : 'The journey is already paid'}</span><small>Tap cards in your hand to change it</small></div>`;
    const why = f.extra ? `You don't need the ${cardName(f.extra)}` : f.find > me.stock.league ? `You need ${good('league', f.find - me.stock.league)} more` : f.coins > me.stock.coin ? `You need ${travel(f.miss)}, or ${good('coin', f.coins)}` : '';
    b.unshift(yes('trek', known ? 'Go there' : 'Go and find it', !f.ok, `data-k="${k}"`) + (why ? `<small class="why">${esc(why)}</small>` : ''));
  } else if (l) {
    const full = m.players.flatMap((p) => p.scouts).filter((d) => d === k).length;
    b.push(`<small class="why">${!l.trek ? 'You\'ve had your action this turn' : !me.scouts.includes(null) ? 'Both your scouts are out' : full ? 'There\'s no berth free' : ''}</small>`);
  }
  if (line) body += aside(line);
  return tray(building(isCamp(k) ? k : x.tile || '?'), esc(name), body, `${b.join('')}${nope('Close')}`, 'place');
}

function wallTray(st, m) {
  const me = mine(st);
  const l = st.legal;
  if (!me) return '';
  const hooks = R.WALL.map((steps, i) => {
    const used = me.hooks.includes(i);
    return `<button class="fa-hook${used ? ' used' : ''}${l?.hooks?.includes(i) ? ' can' : ''}" data-g="hang" data-i="${i}" ${l?.hooks?.includes(i) ? '' : 'disabled'}>${used ? I.mask : I.hook}<span>${glyphs(steps)}</span><small>${used ? 'hung' : esc(sentence(steps))}</small></button>`;
  }).join('');
  return tray('', 'Your masks', `<p>${me.masks ? `You have ${plural(me.masks, 'mask')} in the chest, worth ${R.MASK_KEPT} points each.` : 'Your chest is empty. Every find comes with a mask or two.'} Hang one on the wall for a quick favour, and it's worth ${R.MASK_HUNG} instead.</p><div class="fa-hooks">${hooks}</div>`, nope('Close'));
}

// Steps with a decision in them.
function stepTray(st, m, l) {
  const [op, a, b] = l.step;
  const me = mine(st);
  const pickCard = (cards, g = 'pick') => `<div class="fa-minis">${cards.map(([k, where, key]) => cardHTML(k, { g, cls: D.pick === key ? 'sel can' : 'can', attr: `data-v="${key}"`, tag: where === 'table' ? '<span class="wh">used</span>' : '' })).join('')}</div>`;
  switch (op) {
    case 'banish': {
      const cards = Object.entries(l.options).flatMap(([where, cs]) => cs.map((c) => [c, where, `${where}:${c}`]));
      cards.sort((x, y) => (y[0] === 'chill') - (x[0] === 'chill'));
      return tray('', `Get rid of ${b === 'chill' ? 'a chill' : a > 1 ? `up to ${a} cards` : 'a card'} for good`, pickCard(cards), `${yes('choose', 'Over the edge with it', !D.pick)}${no('Keep everything')}`, 'wide');
    }
    case 'trade': return tray('', 'Make a swap?', `<div class="fa-swap">${bag(a)}<em>→</em>${bag(b)}</div>`, `${yes('choose', 'Swap')}${no()}`);
    case 'either': return tray('', 'One or the other', `<div class="fa-opts">${[a, b].map((s, i) => `<button class="fa-opt${D.pick === String(i) ? ' sel' : ''}" data-g="pick" data-v="${i}" ${l.options[i] ? '' : 'disabled'}><span>${glyphs(s)}</span><small>${esc(cap(sentence(s)))}</small></button>`).join('')}</div>`, `${yes('choose', 'That one', D.pick == null)}${no()}`);
    case 'again': return tray('', a === 'camp' ? 'Use any camp' : 'Use a place once more', `<div class="fa-opts">${l.options.map((k) => `<button class="fa-opt${D.pick === k ? ' sel' : ''}" data-g="pick" data-v="${k}"><span>${glyphs(isCamp(k) ? R.CAMPS[k][3] : R.TILES[m.spots[k].tile][1])}</span><small>${esc(siteName(k, m))}</small></button>`).join('')}</div>`, `${yes('choose', 'Use it', !D.pick)}${no()}`);
    case 'home': return tray('', 'Which scout comes home?', `<div class="fa-opts">${me.scouts.map((d, i) => (d ? `<button class="fa-opt${D.pick === String(i) ? ' sel' : ''}" data-g="pick" data-v="${i}"><span>${helm(me.banner)}</span><small>${esc(siteName(d, m))}${m.spots[d]?.warden ? `, with ${esc(wardenName(m.spots[d].warden))}` : ''}</small></button>` : '')).join('')}</div>`, `${yes('choose', 'Bring them up', D.pick == null)}${no('Leave them there')}`);
    case 'ready': case 'train': return tray('', op === 'ready' ? 'Wake one of your crew' : 'Who becomes an old hand?', `<div class="fa-opts">${me.crew.map((c, i) => ((op === 'ready' ? !c[2] : !c[1]) ? `<button class="fa-opt crew${D.pick === String(i) ? ' sel' : ''}" data-g="pick" data-v="${i}">${face(c[0])}<span>${glyphs(R.CREW[c[0]][op === 'train' || c[1] ? 2 : 1])}</span><small><b>${esc(R.CREW[c[0]][0])}</b><br>${esc(cap(sentence(R.CREW[c[0]][op === 'train' || c[1] ? 2 : 1])))}</small></button>` : '')).join('')}</div>`, `${yes('choose', 'Them', D.pick == null)}${no()}`, 'wide');
    case 'recruit': return tray('', 'Who will you take on?', `<div class="fa-opts">${m.offer.map((k, i) => (k ? `<button class="fa-opt crew${D.pick === String(i) ? ' sel' : ''}" data-g="pick" data-v="${i}">${face(k)}<span>${glyphs(R.CREW[k][1])}</span><small><b>${esc(R.CREW[k][0])}</b><br>${esc(cap(sentence(R.CREW[k][1])))}.<br><i>Old hand: ${esc(sentence(R.CREW[k][2]))}.</i></small></button>` : '')).join('')}</div>`, `${yes('choose', 'Welcome to the company', D.pick == null)}${no('Nobody')}`, 'wide');
    case 'cycle': return tray('', `Put a card down and draw ${a === 1 ? 'another' : a}`, pickCard([...new Set(m.hand)].map((c) => [c, 'hand', `hand:${c}`])), `${yes('choose', 'Put it down', !D.pick)}${no()}`, 'wide');
    case 'borrow': return tray('', 'Whose reflection?', `<p>Use the effect of a gear card on the wagon.</p>${pickCard(l.options.map((c) => [c, 'wagon', `wagon:${c}`]))}`, `${yes('choose', 'Borrow it', !D.pick)}${no()}`, 'wide');
    case 'trek': return D.sel?.t === 'site' ? '' : tray('', 'Send a scout', `<p>${cap(travel(a))} already paid${b ? `, and ${good('league', b)} off a find` : ''}. Tap a lit place in the city.</p>`, no('Stay in camp'), 'slim');
    case 'settle': return D.sel?.t === 'site' ? '' : tray('', 'Settle a warden', `<p>For ${a} less than usual. Tap a lit place where one of your scouts stands.</p>`, no(), 'slim');
    case 'buy': return D.sel?.t === 'ware' ? '' : tray('', `Buy ${a === 'gear' ? 'gear' : 'a relic'}`, `<p>For ${b} less than usual. Tap a lit card on the wagon.</p>`, no(), 'slim');
    case 'study': return D.sel ? '' : tray('', `Carry your ${a === 'any' ? 'lamp or log' : a} down a step`, `<p>For ${b} less than usual. Tap a lit landing on the stair.</p>`, no(), 'slim');
    default: return '';
  }
}

// ===================================================================== everything one company has
function renderMat(st) {
  const el = $('#fa-mat');
  const m = live(st);
  const p = m && row(D.peek);
  el.classList.toggle('open', !!p);
  if (!p) { setHTML(el, ''); return; }
  const parts = [['stair', 'The stair'], ['panes', 'Panes'], ['masks', 'Masks'], ['wardens', 'Wardens'], ['cards', 'Cards'], ['chills', 'Chills']];
  const crew = p.crew.map(([k, old, ready]) => `<li class="${ready ? '' : 'spent'}">${face(k)}<span><b>${esc(R.CREW[k][0])}</b>${old ? ' <span class="tag">old hand</span>' : ''}<small>${esc(cap(sentence(R.CREW[k][old ? 2 : 1])))}</small></span></li>`).join('');
  const wardens = p.wardens.map(([k, used]) => `<li>${beast(k)}<span><b>${esc(wardenName(k))}</b><small>${R.WARDENS[k][2]} points${used ? '' : `, owes a favour: ${esc(sentence(R.WARDENS[k][3]))}`}</small></span></li>`).join('');
  const cards = (cs) => Object.entries(cs.reduce((o, c) => ({ ...o, [c]: (o[c] || 0) + 1 }), {})).map(([c, n]) => `<span class="fa-tagcard ${kindOf(c)}" title="${esc(say(R.CARDS[c][4]))}">${esc(cardName(c))}${n > 1 ? ` ×${n}` : ''}</span>`).join('');
  setHTML(el, `<div class="fa-matin" style="${tint(p.banner)}"><header><i class="helm">${I.scout}</i><div><b>The ${esc(R.BANNERS[p.banner])} Company</b><small>${esc(isMe(p.id) ? 'yours' : who(p.id))}</small></div><span class="worth">${p.score.total}</span><button class="icon-btn" data-g="closemat" aria-label="Close">✕</button></header>
    <p class="fa-parts">${parts.map(([k, t]) => `<span class="${p.score[k] ? '' : 'nil'}">${t} <b>${p.score[k]}</b></span>`).join('')}</p>
    <h4>Crew</h4>${crew ? `<ul>${crew}</ul>` : '<p class="soft">Nobody yet. The log takes them on.</p>'}
    <h4>Wardens settled</h4>${wardens ? `<ul>${wardens}</ul>` : '<p class="soft">None yet.</p>'}
    <h4>Masks</h4><p class="soft">${p.masks} in the chest, ${p.hooks.length} on the wall${p.panes.length ? ` · ${p.panes.map((k) => paneIcon(k)).join('')}` : ''}</p>
    <h4>Used today</h4><p>${cards(p.table) || '<span class="soft">Nothing yet.</span>'}</p>
    ${isMe(p.id) && m.pile ? `<h4>Still in your deck (${m.pile.length})</h4><p>${cards(m.pile) || '<span class="soft">Empty until tonight.</span>'}</p>` : `<p class="soft">${plural(p.cards, 'card')} in hand, ${p.deck} in the deck.</p>`}</div>`);
}

// ===================================================================== lobby
function renderMid(st) {
  const el = $('#fa-mid');
  const lobby = st.room.status === 'lobby' || (st.room.status === 'over' && !!st.room.save);
  el.classList.toggle('hidden', !lobby);
  if (!lobby) { setHTML(el, ''); return; }
  const s = st.room.settings;
  const picks = st.room.picks || {};
  const isHost = ctx.isHost(st);
  const save = st.room.save;
  const robots = clamp(Math.min(s.robots, 4 - st.players.length), 0, 3);
  let body;
  if (save) {
    const when = save.saved_at ? new Date(save.saved_at) : null;
    body = `<div class="fa-lobby"><h4>Saved game<span class="soft">day ${save.day}${when && !Number.isNaN(+when) ? ` · ${when.toLocaleDateString()}` : ''}</span></h4><p>Claim the company you were leading. Robots take whatever nobody claims.</p>
      <ul class="fa-claims">${save.seats.map((h) => { const by = save.claims[h.id]; return `<li style="${tint(h.banner)}"><i class="helm">${I.scout}</i><span><b>The ${esc(R.BANNERS[h.banner])} Company</b><small>${esc(h.name)} · ${plural(h.score, 'point')}</small></span><button class="btn small${by === st.me ? ' primary' : ''}" data-g="claim" data-p="${h.id}" ${by && by !== st.me ? 'disabled' : ''}>${by ? (by === st.me ? 'Yours' : esc(who(by))) : 'Claim'}</button></li>`; }).join('')}</ul>
      ${isHost ? '<div class="btns"><button class="btn small ghost" data-g="dropsave">Play a new game instead</button></div>' : ''}</div>`;
  } else {
    const by = Object.fromEntries(Object.entries(picks).filter(([p]) => st.players.some((x) => x.id === p)).map(([p, k]) => [k, p]));
    body = `<div class="fa-lobby"><p class="tale">For five days a year the snow lets go of the pass. Beyond it, down in the mist, lies the lost city of Vell, and a stair that goes further down than anybody has ever been.</p>
      <h4>Choose your company<span class="soft">or leave it to chance</span></h4>
      <div class="fa-pickers">${Object.entries(R.BANNERS).map(([k, name]) => `<button data-g="banner" data-k="${k}" class="${by[k] === st.me ? 'on' : ''}" style="${tint(k)}" ${by[k] && by[k] !== st.me ? 'disabled' : ''}><i class="helm">${I.scout}</i><b>${esc(name)}</b><small>${by[k] ? esc(by[k] === st.me ? 'you' : who(by[k])) : 'free'}</small></button>`).join('')}</div>
      <h4>Setting out${isHost ? `<span class="fa-bots">Robots <button class="btn small ghost" data-g="bots" data-d="-1" ${s.robots ? '' : 'disabled'} aria-label="One robot fewer">−</button><b>${robots}</b><button class="btn small ghost" data-g="bots" data-d="1" ${st.players.length + s.robots < 4 ? '' : 'disabled'} aria-label="One robot more">+</button></span>` : ''}</h4>
      <p>${esc(list([...st.players.map((p) => p.name + (picks[p.id] ? ` (${R.BANNERS[picks[p.id]]})` : '')), ...(robots ? [plural(robots, 'robot')] : [])]))}</p>
      ${isHost ? `<div class="btns"><button class="btn small ghost" data-g="load">${D.upload ? `Loading ${Math.round((D.upload.n / D.upload.of) * 100)}%` : 'Load a saved game'}</button></div>` : ''}</div>`;
  }
  setHTML(el, `${ctx.lobbyBox(st)}${body}`);
}

// ===================================================================== dock
function renderDock(st) {
  const m = live(st);
  const l = st.legal;
  const bits = [];
  const btns = [];
  const p = m && mine(st);
  const seat = st.players.find((x) => x.id === st.me);
  if (!m || (m.phase === 'over' && st.room.save)) bits.push(`<span>${ctx.isHost(st) ? (st.room.save ? 'Start when everyone has claimed their company' : 'Pick a company, add robots if you like, and set out when everyone\'s in') : (st.room.save ? 'Claim the company you were leading, then the host sets out' : 'Waiting for the host to start')}</span>`);
  else if (m.phase === 'over') {
    bits.push(`<span>${m.winner ? `<b>${esc(who(m.winner))}</b> wins` : 'Game over'}</span>`);
    if (ctx.isHost(st)) btns.push('<button class="btn primary" data-act="start">Play again</button>');
  } else if (seat?.away && p && !p.gone) {
    bits.push('<span>You\'re away, so your turns are being let go by</span>');
    btns.push('<button class="btn primary" data-g="back">I\'m back</button>');
  } else if (l) {
    if (l.kind === 'step') bits.push('<span><b>Your choice</b> · see above</span>');
    else if (l.acted) bits.push(`<span>${l.mains ? '<b>You have another action</b>' : nothingLeft(l) ? 'That was your action' : '<span class="more">That was your action. </span>Anything quick?'}</span>`);
    else bits.push('<span><b>Your turn</b><span class="more">. One action, and any quick things you like</span></span>');
    if (p.credit) bits.push(`<span class="fa-credit">${signs(p.credit)} to use this turn</span>`);
    for (const [k, n] of Object.entries(p.perk)) bits.push(`<span class="fa-credit">${esc(cap(sentence([['perk', k, n]])))}</span>`);
    bits.push('<span class="timer-text" id="fa-timer"></span>');
    if (l.undo) btns.push(btn('undo', 'Undo', { cls: 'ghost', key: 'U' }));
    if (l.kind === 'act') btns.push(l.acted ? btn('done', 'End turn', { cls: D.sel ? '' : 'primary', key: 'E' }) : btn('finish', 'Finish for the day', { cls: 'ghost' }));
  } else {
    if (!p) {
      const me = who(st.me); // somebody who left and came back finds their own company first
      const old = (x) => x.gone && who(x.id) === me;
      const free = m.players.filter((x) => x.bot || x.gone).sort((a, b) => old(b) - old(a));
      bits.push(`<span>You're watching${free.length ? '. Take over from a robot?' : ''}</span>`);
      for (const x of free) btns.push(`<button class="btn small fa-lead${old(x) ? ' primary' : ''}" data-g="takeover" data-p="${x.id}">${helm(x.banner)}The ${esc(R.BANNERS[x.banner])} Company${old(x) ? ' (yours before)' : ''}</button>`);
    }
    const doing = { banish: 'is sorting cards', recruit: 'is taking somebody on', trade: 'is haggling' }[m.doing] || 'is thinking';
    if (p?.passed) bits.push('<span>You\'re done for the day.</span>');
    bits.push(`<span><i class="dot" style="--c:${hue(m.turn)}"></i><b>${esc(who(m.turn))}</b> ${doing}</span><span class="timer-text" id="fa-timer"></span>`);
  }
  setHTML($('#fa-status'), bits.join(''));
  setHTML($('#fa-actions'), btns.join(''));
  $('#fa-actions').classList.toggle('none', !btns.length);
  renderMe(st, m, l, p);
  tick(ctx.now ? ctx.now() : Date.now());
}

function renderMe(st, m, l, p) {
  const el = $('#fa-me');
  el.classList.toggle('hidden', !p || m.phase === 'over');
  if (!p || m.phase === 'over') { setHTML(el, ''); return; }
  const paying = D.sel?.t === 'site' && l?.trek?.[D.sel.k];
  const idle = p.scouts.filter((d) => !d).length;
  const hand = m.hand.map((c, i) => {
    const ok = l?.play?.[c] === true;
    const on = paying ? D.pay?.includes(i) : D.sel?.t === 'card' && D.sel.k === i;
    return cardHTML(c, { g: 'card', attr: `data-i="${i}"`, cls: `${ok && !paying ? 'can' : ''}${on ? ' sel' : ''}${paying ? ' paying' : ''}` });
  }).join('');
  const crew = p.crew.map(([k, old, ready], i) => `<button class="fa-aide${ready ? '' : ' spent'}${l?.crew?.includes(i) ? ' can' : ''}${D.sel?.t === 'aide' && D.sel.k === i ? ' sel' : ''}" data-g="aide" data-i="${i}" title="${esc(R.CREW[k][0])}: ${esc(sentence(R.CREW[k][old ? 2 : 1]))}">${face(k)}<span class="fx">${glyphs(R.CREW[k][old ? 2 : 1])}</span>${old ? `<i class="old">${I.star}</i>` : ''}</button>`).join('');
  const owed = p.wardens.map(([k, used], i) => (used ? '' : `<button class="fa-aide warden${l?.favours?.includes(i) ? ' can' : ''}${D.sel?.t === 'warden' && D.sel.k === i ? ' sel' : ''}" data-g="warden" data-i="${i}" title="${esc(wardenName(k))} owes you: ${esc(sentence(R.WARDENS[k][3]))}">${beast(k)}<span class="fx">${glyphs(R.WARDENS[k][3])}</span></button>`)).join('');
  setHTML(el, `<div class="fa-goods">${R.GOODS.map((g) => `<span class="${p.stock[g] ? '' : 'nil'}" title="${cap(R.PLURAL[g])}">${I[g]}<b>${p.stock[g]}</b></span>`).join('')}<span class="${idle ? '' : 'nil'}" title="${plural(idle, 'scout')} still in camp">${helm(p.banner)}<b>${idle}</b></span><button data-g="mydeck" title="${plural(p.deck, 'card')} left in your deck. Tap to see everything you have">${I.card}<b>${p.deck}</b></button></div>
    <div class="fa-hand" style="--n:${m.hand.length}">${hand || '<p class="soft">No cards left in hand</p>'}</div>
    <div class="fa-aides">${crew}${owed}<button class="fa-aide masks${l?.hooks?.length ? ' can' : ''}${D.wall ? ' sel' : ''}" data-g="wall" title="Your masks">${I.mask}<b>${p.masks}</b><span class="hk">${R.WALL.map((_, i) => `<i class="${p.hooks.includes(i) ? 'on' : ''}"></i>`).join('')}</span></button></div>`);
}

// ===================================================================== input
function tapSite(k) {
  const st = D.st;
  const l = st.legal;
  const m = live(st);
  if (!m) return;
  const op = l?.step?.[0];
  if (op === 'again') { if (l.options.includes(k)) D.pick = k; } else if (op === 'home') { const i = mine(st).scouts.indexOf(k); if (i >= 0) D.pick = String(i); } else if (l?.step && op !== 'trek' && op !== 'settle') return;
  else if (D.sel?.t === 'site' && D.sel.k === k) Object.assign(D, fresh());
  else { Object.assign(D, fresh(), { sel: { t: 'site', k }, wall: false }); if (l?.trek?.[k]) suggest(st); }
  repaint();
}
function pick(t, k) { // tapping the same thing again puts it back
  const same = D.sel?.t === t && D.sel.k === k;
  Object.assign(D, fresh(), { sel: same ? null : { t, k }, wall: false, peek: null });
}
function answerValue(st) {
  const op = st.legal.step[0];
  if (op === 'trade') return { pick: true };
  if (op === 'banish') { const [where, c] = D.pick.split(':'); return { pick: c, where }; }
  if (op === 'cycle' || op === 'borrow') return { pick: D.pick.split(':')[1] };
  return { pick: op === 'again' ? D.pick : Number(D.pick) };
}

export function onClick(t) {
  const st = D.st;
  const { g, k } = t.dataset;
  const i = Number(t.dataset.i);
  const l = st.legal;
  switch (g) {
    case 'site': if (D.dragged) { D.dragged = false; return true; } tapSite(k); return true;
    case 'zoom': { const { w, h } = host(); zoomAt(D.view.k * (t.dataset.d === '1' ? 1.35 : 1 / 1.35), w / 2, h / 2); return true; }
    case 'tab': D.tab = k; D.side = k === 'city' ? D.side : k; break;
    case 'peek': Object.assign(D, fresh(), { peek: D.peek === t.dataset.p ? null : t.dataset.p, wall: false }); break;
    case 'mydeck': Object.assign(D, fresh(), { peek: D.peek === st.me ? null : st.me, wall: false }); break;
    case 'closemat': D.peek = null; break;
    case 'ware': if (l?.step?.[0] === 'borrow') D.pick = `wagon:${k}`; else if (!l?.step || l.step[0] === 'buy') pick('ware', k); break;
    case 'hire': if (l?.step?.[0] === 'recruit') D.pick = String(i); else pick('hire', k); break;
    case 'node': if (!l?.step || l.step[0] === 'study') { if (k) pick('node', k); } break;
    case 'pane': if (!l?.step || l.step[0] === 'study') pick('pane', k); break;
    case 'card': {
      if (l?.step && ['cycle', 'banish'].includes(l.step[0])) { const c = live(st).hand[i]; if (l.step[0] === 'cycle' || l.options.hand?.includes(c)) D.pick = `hand:${c}`; break; }
      if (D.sel?.t === 'site' && l?.trek?.[D.sel.k]) { const p = D.pay || []; D.pay = p.includes(i) ? p.filter((x) => x !== i) : [...p, i]; sfx.tally(); break; }
      if (l?.step) break;
      if (D.sel?.t === 'card' && D.sel.k === i && l?.play?.[live(st).hand[i]] === true) { send('play', { card: live(st).hand[i] }); return true; } // a second tap plays it
      pick('card', i);
      break;
    }
    case 'aide': if (D.sel?.t === 'aide' && D.sel.k === i && l?.crew?.includes(i)) { send('use', { i }); return true; } pick('aide', i); break;
    case 'warden': pick('warden', i); break;
    case 'wall': Object.assign(D, fresh(), { wall: !D.wall, peek: null }); break;
    case 'pick': D.pick = D.pick === t.dataset.v ? null : t.dataset.v; break;
    case 'cancel': Object.assign(D, fresh(), { wall: false }); break;
    case 'choose': send('choose', answerValue(st)); return true;
    case 'trek': send('trek', { site: k, cards: (D.pay || []).map((x) => live(st).hand[x]) }); return true;
    case 'settle': send('settle', { site: k }); return true;
    case 'buy': send('buy', { card: k }); return true;
    case 'play': send('play', { card: k }); return true;
    case 'study': send('study', { who: t.dataset.w, to: k }); return true;
    case 'use': send('use', { i }); return true;
    case 'favour': send('favour', { i }); return true;
    case 'hang': send('hang', { hook: i }); D.wall = false; return true;
    case 'skip': case 'undo': case 'done': send(g); return true;
    case 'finish': {
      const idle = mine(st).scouts.filter((d) => !d).length;
      if (idle && l.trek && Object.values(l.trek).some((r) => r.pay) && !confirm(`Finish for the day? ${idle === 1 ? 'One scout hasn\'t' : 'Your scouts haven\'t'} been out yet.`)) return true;
      send('finish');
      return true;
    }
    case 'banner': ctx.send({ t: 'banner', banner: st.room.picks?.[st.me] === k ? null : k }); return true;
    case 'bots': ctx.send({ t: 'settings', settings: { robots: clamp(st.room.settings.robots + Number(t.dataset.d), 0, 4 - st.players.length) } }); return true;
    case 'takeover': { const p = row(t.dataset.p); if (confirm(`Lead the ${R.BANNERS[p.banner]} Company for the rest of the game?`)) ctx.send({ t: 'takeover', seat: p.id }); return true; }
    case 'claim': ctx.send({ t: 'claim', seat: st.room.save?.claims[t.dataset.p] === st.me ? null : t.dataset.p }); return true;
    case 'dropsave': ctx.send({ t: 'dropsave' }); return true;
    case 'load': $('#fa-file').click(); return true;
    case 'save': ctx.send({ t: 'save' }); return true;
    case 'back': ctx.send({ t: 'back' }); return true;
    case 'auto': storage.set('felt.cairn.auto', t.checked); return true;
    case 'reset-scores': if (confirm('Reset everyone\'s wins to zero?')) ctx.send({ t: 'reset' }); return true;
    default: return false;
  }
  repaint();
  return true;
}

export function onKey(e) {
  if (e.typing || !D?.st || !live()) return false;
  const st = D.st;
  const l = st.legal;
  const k = e.key.toLowerCase();
  if (k === '+' || k === '=' || k === '-') { const { w, h } = host(); zoomAt(D.view.k * (k === '-' ? 1 / 1.3 : 1.3), w / 2, h / 2); return true; }
  if (k === 'escape') { if (D.peek) D.peek = null; else Object.assign(D, fresh(), { wall: false }); repaint(); return true; }
  const tab = { c: 'city', r: 'wagon', s: 'stair' }[k];
  if (tab && !e.metaKey && !e.ctrlKey) { D.tab = tab; if (tab !== 'city') D.side = tab; repaint(); return true; }
  if (/^[1-9]$/.test(k) && live().hand?.[k - 1]) { const el = document.querySelectorAll('.fa-hand .fa-card')[k - 1]; if (el) onClick(el); return true; }
  if (!l) return false;
  if (k === 'enter') {
    if (e.target.tagName === 'BUTTON' && !e.target.closest('.fa-main, .fa-me')) return false;
    const bs = document.querySelectorAll('#fa-tray .btn.primary:not(:disabled)');
    if (bs.length === 1) { onClick(bs[0]); return true; }
    if (!bs.length && $('#fa-tray').classList.contains('hidden') && l.acted && l.kind === 'act') { send('done'); return true; }
    return false;
  }
  if (k === 'e' && l.kind === 'act' && l.acted) { send('done'); return true; }
  if (k === 'u' && l.undo) { send('undo'); return true; }
  return false;
}

// ===================================================================== time & size
export function tick(now) {
  const st = D?.st;
  const el = $('#fa-timer');
  if (!st || !el) return;
  const m = live(st);
  const p = m?.turn && row(m.turn);
  const on = m?.deadline && st.room.status === 'playing' && !st.room.paused && p && !p.bot && !p.gone;
  const left = on ? Math.max(0, Math.ceil((m.deadline - now) / 1000)) : null;
  el.textContent = st.room.paused ? 'Paused' : st.room.idle ? 'Frozen' : left != null ? (left >= 60 ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : `${left}s`) : '';
  el.classList.toggle('hurry', left != null && left <= 15 && !!st.legal);
}

export function layout(quiet = false) {
  const wrap = $('#fa-wrap');
  if (!wrap || !D) return;
  const [W, H] = [$('#fa-main').clientWidth, $('#fa-main').clientHeight];
  if (W < 40 || H < 40) return;
  // all at once if there's room; the city with one panel beside it; or one thing at a time
  const mode = !D.st || !live() ? 'tabs' : W >= 1000 && H >= 560 ? 'all' : W >= 860 && H >= 300 ? 'side' : 'tabs';
  if (mode !== D.mode) { D.mode = mode; wrap.dataset.mode = mode; if (D.st) renderTabs(D.st); }
  const { w, h } = host();
  if (w >= 40 && h >= 40) {
    const was = D.box;
    const whole = !D.view || D.view.k <= D.fit * 1.01; // showing all of it: keep it that way
    if (!was || was.w !== w || was.h !== h) {
      D.box = { w, h };
      D.fit = Math.min(fitK(), 1.5);
      if (whole || !D.moved || D.view.k < D.fit) { cancelAnimationFrame(D.raf); D.view = firstView(); } else settle(Object.assign(D.view, { x: D.view.x + (w - was.w) / 2, y: D.view.y + (h - was.h) / 2 }));
      applyView();
    }
  }
  const s = $('#fa-stair');
  if (s.clientWidth > 40) {
    const k = Math.min((s.clientWidth - 8) / WELL.w, mode === 'tabs' ? 1.25 : (s.clientHeight - 8) / WELL.h, 1.25);
    const kk = Math.max(k, 0.62);
    $('#fa-well').style.setProperty('--s', kk);
  }
  if (!quiet) syncFx();
}

// ===================================================================== saves
function downloadSave(file, name) {
  try {
    const url = URL.createObjectURL(new Blob([JSON.stringify(file)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = name || 'cairn-save.json';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    ctx.toast('Saved. Load the file in any Cairn lobby to carry on', 'ok');
  } catch { ctx.toast('Couldn\'t save the file on this device', 'err'); }
}

async function onFile(input) {
  const file = input.files?.[0];
  input.value = '';
  if (!file || !D) return;
  const bad = () => ctx?.toast('That isn\'t a Cairn save file', 'err');
  if (file.size > 1e6) { bad(); return; }
  let bytes;
  let gz = false;
  try {
    const text = await file.text();
    if (JSON.parse(text)?.format !== 'felt-cairn-save') { bad(); return; }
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
    const parts = ['stair', 'panes', 'masks', 'wardens', 'cards', 'chills'];
    const now = m ? `<h3>If the pass closed now</h3><table><thead><tr><th></th><th>Stair</th><th>Panes</th><th>Masks</th><th>Wardens</th><th>Cards</th><th>Chills</th><th></th></tr></thead><tbody>${[...m.players].sort((a, b) => b.score.total - a.score.total).map((p) => `<tr><td><i class="fa-dot" style="${tint(p.banner)}"></i>${esc(who(p.id))}</td>${parts.map((k) => `<td>${p.score[k]}</td>`).join('')}<td><b>${p.score.total}</b></td></tr>`).join('')}</tbody></table>` : '';
    const sign = (i, t) => `<dt>${i}</dt><dd>${t}</dd>`;
    return `<div class="fa-guide">${now}
      <h3>Your turn</h3><p>Take <b>one action</b>, and as many <b>quick</b> things as you like before or after it. Then the next player goes. When you can't or won't do any more, finish for the day.</p>
      <ul><li><b>Send a scout.</b> One of your two goes somewhere, and you take what it gives.</li><li><b>Find a new place.</b> The same, but pay leagues too. You get its mask, use the place at once, and meet its warden.</li><li><b>Settle a warden</b> beside one of your scouts, for points and one favour.</li><li><b>Buy</b> gear (coins, goes under your deck) or a relic (leagues, works at once).</li><li><b>Play a card</b> for what it does. Relics cost 1 tile to wake.</li><li><b>Study the stair.</b> Carry your lamp or your log one step down. The log can't pass the lamp.</li></ul>
      <p>Quick things: cards marked quick, your crew, a favour from a warden, and hanging a mask on your wall.</p>
      <h3>Getting there</h3><p>Every place shows the symbols it takes. Put cards down for the symbols in their corner: then they do nothing else today. Rope and mule also count as boots, and the balloon counts as anything. Whatever you're short of, a guide will see to for ${R.HIRE} coins a symbol.</p>
      <h3>Night</h3><p>When everyone has finished, scouts come home. Any who stood beside a warden catch a <b>chill</b>. The cards you used are shuffled and go under your deck, you draw back up to ${R.HAND}, and your crew wake. The rope moves along the wagon: one more relic, one less gear, and the cards on either side of it are gone.</p>
      <h3>The end</h3><p>After day ${R.DAYS}: points for your lamp and log, panes, masks (${R.MASK_KEPT} in the chest, ${R.MASK_HUNG} on the wall), wardens and cards. Each chill costs 1. Goods are worth nothing.</p>
      <h3>What the pictures mean</h3><dl>${sign(signs('f'), 'boots')}${sign(signs('r'), 'rope')}${sign(signs('b'), 'mule')}${sign(signs('B'), 'the balloon, which does for anything')}${R.GOODS.map((g) => sign(I[g], g)).join('')}${sign(I.card, 'draw a card')}${sign(I.cycle, 'put a card down, draw another')}${sign(I.banish, 'get rid of a card for good')}${sign(I.chill, 'a chill')}${sign(I.scout, 'send a scout')}${sign(I.home, 'bring a scout home')}${sign(I.again, 'use a place once more')}${sign(I.warden, 'settle a warden')}${sign(I.lamp, 'a step for the lamp')}${sign(I.log, 'a step for the log')}${sign(I.recruit, 'take on crew')}${sign(I.train, 'make them an old hand')}${sign(I.ready, 'wake crew')}${sign(I.borrow, 'borrow gear from the wagon')}${sign(I.extra, 'one more action')}</dl>
      <p class="hint">Keys: 1 to 9 pick a card, Enter confirms, E ends your turn, U takes something back, Esc closes, C, W and S show the city, wagon and stair.</p></div>`;
  },
};
export function prefsHTML() {
  return `<label class="check"><input type="checkbox" data-g="auto" ${storage.get('felt.cairn.auto', false) ? 'checked' : ''}> End my turn by itself when there's nothing quick left to do</label>`;
}

export function playerRow(p, st) {
  const r = live(st)?.players.find((x) => x.id === p.id);
  return { status: [r ? `${R.BANNERS[r.banner]} Company, ${plural(r.score.total, 'point')}` : p.spectating ? 'watching' : p.banner ? `${R.BANNERS[p.banner]} Company` : ''], nums: `<div class="zero">${winsText(p)}</div>` };
}
export function departedRow(r) { return { status: `left · played ${r.played}`, nums: `<div class="zero">${winsText(r)}</div>` }; }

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
  const head = [['Stair', I.lamp], ['Panes', I.pane], ['Masks', I.mask], ['Wardens', I.warden], ['Cards', I.card], ['Chills', I.chill]];
  const rows = m.table.map((r, i) => {
    const p = row(r.id, st);
    return `<tr class="${r.id === m.winner ? 'first' : ''}"><td><i class="fa-dot" style="${tint(p.banner)}"></i>${m.winner ? `${i + 1}. ` : ''}${esc(who(r.id))}${r.id === st.me ? ' <small class="me">(you)</small>' : ''}</td>${['stair', 'panes', 'masks', 'wardens', 'cards', 'chills'].map((k) => `<td>${r[k]}</td>`).join('')}<td><b>${r.total}</b></td></tr>`;
  }).join('');
  const win = m.winner && row(m.winner, st);
  return {
    key: `${st.room.code}-cairn-${st.room.game_no}`,
    html: `${win ? `<div class="fa-crown" style="${tint(win.banner)}">${I.scout}</div>` : ''}<h2>${m.winner ? (m.winner === st.me ? 'The city gave up its secrets to you' : `${esc(who(m.winner))} went deepest`) : 'The snow came early'}</h2>
      <p class="sub">${win ? `The ${esc(R.BANNERS[win.banner])} Company, with ${plural(m.table[0].total, 'point')}` : 'Nobody gets the win'}</p>
      <div class="fa-scroll"><table class="standings"><thead><tr><th>Company</th>${head.map(([t, i]) => `<th title="${t}"><i aria-hidden="true">${i}</i><span>${t}</span></th>`).join('')}<th>Total</th></tr></thead><tbody>${rows}</tbody></table></div>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  const p = live(st) && st.room.status === 'playing' && mine(st);
  return p && !p.gone ? 'Leave the game? A robot takes over your company. If you come back, you can take over from it.' : 'Leave the room?';
}
