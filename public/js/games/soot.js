// Soot: the canal age and the railway age in one small valley.
// The board is ordinary HTML and always works; js/three/soot.js builds the 3D valley underneath.
// The server sends everything that's legal and what it would cost, so nothing here second-guesses the rules.
import { $, clamp, esc, setHTML, storage } from '../util.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { Lens } from '../lens.js';
import { winsText } from '../match.js';
import * as R from '../soot/data.js';
import { BOX, LINES, MIDDLE, PLOTS, RIVER, SITES, SPOT, isMarket, kindsAt, nameOf, pathOf, townOf } from '../soot/map.js';
import { COLOUR, GOODS, HOLDS, I, INK, crest, face, townPic, wildPic, works, worksPic } from '../soot/art.js';

export const meta = {
  id: 'soot',
  wide: true, // the board wants the room
  title: 'Soot',
  icon: '🏭',
  blurb: 'One green valley, two ages of industry. Dig canals, then lay railways over the top of them. Build mines, mills and breweries, burn each other\'s coal, and sell what you make to anyone who\'ll buy you a drink. Friends, robots, or both.',
  players: '1–4 players + robots',
  get minPlayers() { return D?.st?.room.settings.robots ? 1 : 2; },
  startLabel: 'Open for business',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Changes apply from the next game (the turn timer right away).',
  fields: [
    { key: 'robots', label: 'Robots', type: 'select', def: 0, options: [0, 1, 2, 3].map((n) => [n, n ? plural(n, 'robot') : 'None']) },
    { key: 'skill', label: 'Robot skill', type: 'select', def: 1, options: [[0, 'Gentle'], [1, 'Fair'], [2, 'Sharp']] },
    { key: 'turn_seconds', label: 'Time per move', type: 'select', def: 180, options: [[60, '1 min'], [120, '2 min'], [180, '3 min'], [300, '5 min'], [0, 'No limit']] },
  ],
  validate() { return null; },
};

const ROOT_HTML = `
  <div class="so-wrap" id="so-wrap" data-mode="tabs" data-tab="valley">
    <div class="so-houses" id="so-houses"></div>
    <div class="so-main" id="so-main">
      <nav class="so-tabs" id="so-tabs"></nav>
      <div class="so-valley" id="so-valley">
        <div class="so-world" id="so-world"></div>
        <div class="so-zoom" data-hold><button class="icon-btn" data-g="zoom" data-d="1" aria-label="Zoom in">+</button><button class="icon-btn" data-g="zoom" data-d="-1" aria-label="Zoom out">−</button><button class="icon-btn" data-g="zoom" data-d="0" aria-label="Show everything">⤢</button></div>
        <div class="so-news" id="so-news" aria-live="polite"></div>
      </div>
      <section class="so-prices" id="so-prices"></section>
      <section class="so-mat" id="so-mat"></section>
      <div class="so-tray hidden" id="so-tray"></div>
      <div class="so-mid hidden" id="so-mid"></div>
    </div>
    <input type="file" id="so-file" accept=".json,application/json" hidden>
  </div>`;
const DOCK_HTML = `
  <div class="dock-inner so-dock">
    <div class="so-line"><div class="dock-status" id="so-status"></div><div class="actions" id="so-actions"></div></div>
    <div class="so-me" id="so-me"></div>
  </div>`;

let ctx = null;
let D = null;
const fresh = () => ({ mode: null, w: null, at: null, ways: [], dev: [], stall: null, src: [], card: null, cards: null, look: null, bill: null, asked: null });

export function mount(c) {
  ctx = c;
  D = { st: null, key: '', tab: 'valley', peek: null, ...fresh() };
  c.root.innerHTML = ROOT_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = '<span class="pill" id="so-pill"></span><span class="pill subtle" id="so-pill2"></span>';
  const v = $('#so-valley');
  D.lens = new Lens(v, $('#so-world'), { box: BOX, tilt: 40, first: firstView, room: () => (D.mode_ === 'all' ? { right: $('#so-mat').offsetWidth + 14, top: 6, bottom: 4, left: 4 } : { top: 4, bottom: 4 }), change: applyView });
  $('#so-file').addEventListener('change', (e) => onFile(e.target));
  D.fx = open3D(v, 'soot', {});
  D.size = new ResizeObserver(() => layout());
  D.size.observe($('#so-wrap'));
  D.size.observe(v);
}

export function unmount() {
  for (const t of ['newsT', 'autoT']) clearTimeout(D?.[t]);
  D?.lens.stop();
  D?.size.disconnect();
  D?.fx.close();
  D = null;
  ctx = null;
}

// ===================================================================== helpers
function plural(n, one, many = `${one}s`) { return `${n} ${n === 1 ? one : many}`; }
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
const list = (xs, and = 'and') => (xs.length > 1 ? `${xs.slice(0, -1).join(', ')} ${and} ${xs[xs.length - 1]}` : xs[0] || '');
const live = (st = D.st) => (st?.match && st.room.status !== 'lobby' ? st.match : null);
const row = (pid, st = D.st) => st.match?.players.find((p) => p.id === pid);
const mine = (st = D.st) => row(st.me, st);
const who = (pid) => D.st.room.robots?.[pid] || ctx.nameOf(pid, D.st);
const isMe = (pid) => pid === D.st.me;
const tint = (house) => `--c:${COLOUR[house]};--k:${INK[house]}`;
const hue = (pid) => COLOUR[row(pid)?.house] || '#8d8378';
const badge = (house, cls = '') => `<i class="so-badge ${cls}" style="${tint(house)}">${crest[house]}</i>`;
const pounds = (n) => (n < 0 ? `−£${-n}` : `£${n}`);
const workName = (k) => R.WORKS[k][0];
const goodsOf = (k) => R.WORKS[k][2];
const TRADES = 'mtg';
const ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII'];
const tileOf = (k, level) => R.TILES[k][level];
const nextOf = (p, k) => { const i = p.mat[k].findIndex((n) => n > 0); return i < 0 ? null : i; };
const cardName = (c) => (c === '*t' ? 'Any town' : c === '*w' ? 'Any works' : R.TOWNS[c] ? R.TOWNS[c][0] : [...c].map(workName).join(' or '));
const holds = (x, m) => tileOf(x[1], x[2]).holds * (x[1] === 'b' && m.era === 'rail' ? R.RAIL_BEER : 1);
const wayName = (w) => { const e = R.WAYS[w][0]; return `${nameOf(e[0])} to ${nameOf(e[e.length - 1])}${e.length > 2 ? `, by ${nameOf(e[1])}` : ''}`; };

function send(t, extra = {}) {
  const m = D.st.match;
  const now = performance.now();
  if (D.sent?.seq === m?.seq && now - D.sent.at < 1500) return false; // a double click: the first one is on its way
  D.sent = { seq: m?.seq, at: now };
  return ctx.send({ t, seq: m?.seq, round: m?.round, ...extra });
}
export const seatEl = (pid) => document.querySelector(`.so-house[data-p="${pid}"]`);
export function title(st) { return st.legal ? '● Your turn' : null; }

// ===================================================================== the view of the valley
/** Closer in on a phone, so signs can be read; everything at once if there's room. */
function firstView(all, lens) {
  if (all.k >= 0.56) return all;
  const { w, h } = lens.size;
  const k = 0.8;
  const q = lens.under(w / 2, h / 2);
  return lens.settle({ k, x: q.x - BOX.w * k * 0.34, y: q.y - BOX.h * k * 0.5 });
}
const show = (p, cover) => { if (D.lens.view && D.lens.view.k > D.lens.fit * 1.05) D.lens.show(p, cover); };
const applyView = () => syncFx();

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  const pm = prev && live(prev);
  clearTimeout(D.autoT);
  if (!m) { Object.assign(D, fresh(), { peek: null, key: '' }); return; }
  const l = st.legal;
  const key = `${st.room.game_no}|${m.seq}|${l ? 1 : 0}`;
  if (key !== D.key) { // somebody did something: whatever was half chosen may not hold any more
    const again = l?.selling && m.last?.kind === 'sell' && isMe(m.last.pid) && Object.values(l.sell).some(canSell);
    Object.assign(D, fresh(), { key, mode: again ? 'sell' : null });
    if (l && l.kind !== 'act') D.tab = 'valley';
  }
  if (!pm) return;
  const last = m.last;
  if (last && last.n !== pm.last?.n) {
    const at = last.at ? PLOTS[last.at] : last.ways ? MIDDLE[last.ways[0]] : null;
    if (at && !isMe(last.pid)) show(at);
    ({ build: sfx.clack, link: sfx.whoosh, sell: sfx.chip, loan: sfx.chip, develop: sfx.reveal, scout: sfx.card, rest: sfx.fold, debt: sfx.lose, age: sfx.night, round: sfx.tally })[last.kind]?.();
  }
  const fromLog = (st.log || []).filter((e) => e.id > (D.logSeen || 0) && (e.kind === 'action' || e.kind === 'warn') && e.name);
  D.logSeen = st.log?.length ? st.log[st.log.length - 1].id : 0;
  if (fromLog.length && prev) news(fromLog[last?.kind === 'build' ? 0 : fromLog.length - 1]);
  if (m.phase === 'over' && pm.phase !== 'over') (m.winner === st.me ? sfx.win : sfx.gavel)();
  if (l && !prev.legal) { ctx.yourTurn(); D.tab = 'valley'; }
  if (l?.kind === 'act' && !l.left && storage.get('felt.soot.auto', false) && !(l.selling && Object.values(l.sell || {}).some(canSell))) D.autoT = setTimeout(() => { if (D?.st?.legal === l) send('done'); }, 1200);
}
function news(e) {
  const el = $('#so-news');
  if (!el) return;
  const p = row(e.pid);
  setHTML(el, `<span style="${p ? tint(p.house) : ''}"><i class="dot"></i>${esc(e.text)}</span>`);
  el.classList.remove('on');
  void el.offsetWidth; // start the animation again
  el.classList.add('on');
  clearTimeout(D.newsT);
  D.newsT = setTimeout(() => el.classList.remove('on'), 4600);
}
export function onEvent(e) {
  if (e.type === 'save') downloadSave(e.file, e.name);
  if (e.type === 'bill' && D?.asked === e.key && e.seq === live()?.seq) { D.bill = e.bill; render(D.st); }
}
export function onError() { D.sent = null; }
export function onLook() { if (D?.st) render(D.st); }

// ===================================================================== render
export function render(st) {
  D.st = st;
  const m = live(st);
  layout(true);
  $('#so-pill').textContent = m ? R.ERAS[m.era] : 'Soot';
  $('#so-pill2').textContent = m ? `Round ${m.round_no} of ${m.rounds}` : plural(Math.min(4, st.players.length + st.room.settings.robots), 'house');
  $('#so-wrap').classList.toggle('playing', !!m);
  $('#so-wrap').dataset.era = m?.era || 'canal';
  pickCard(st);
  ask(st);
  renderHouses(st);
  renderTabs(st);
  renderValley(st);
  renderPrices(st);
  renderMat(st);
  renderTray(st);
  renderMid(st);
  renderDock(st);
}
const repaint = () => render(D.st);

function renderHouses(st) {
  const m = live(st);
  const el = $('#so-houses');
  el.classList.toggle('hidden', !m);
  if (!m) return;
  el.dataset.n = m.players.length;
  setHTML(el, m.players.map((p, i) => {
    const pl = st.players.find((x) => x.id === p.id);
    const state = p.bot || p.gone ? 'robot' : pl?.away ? 'away' : pl && !pl.connected ? 'offline' : isMe(p.id) ? 'you' : '';
    return `<button class="so-house${m.turn === p.id ? ' on' : ''}${D.peek === p.id ? ' lit' : ''}" data-g="peek" data-p="${p.id}" style="${tint(p.house)}" title="${esc(R.HOUSES[p.house][0])}: see what they have left to build">
      ${badge(p.house)}<span class="n"><small class="o" title="Goes ${['first', 'second', 'third', 'last'][i]} this round">${i + 1}</small><b>${esc(who(p.id))}</b>${state ? ` <small>${state}</small>` : ''}</span><span class="pts" title="Points now, and what the board would add if the age ended here">${p.points}${p.now ? `<small>+${p.now}</small>` : ''}</span>
      <span class="s"><span title="Money">${I.money}${p.money}</span><span title="Income each round" class="${p.income < 0 ? 'neg' : ''}">${I.income}${p.income < 0 ? '−' : '+'}${Math.abs(p.income)}</span><span class="sp" title="Spent this round. Whoever spends least goes first next round">spent ${p.spent}</span></span></button>`;
  }).join(''));
}

function renderTabs(st) {
  const m = live(st);
  const el = $('#so-tabs');
  $('#so-wrap').dataset.tab = D.tab;
  el.classList.toggle('hidden', !m);
  if (!m) return;
  setHTML(el, [['valley', 'Valley', I.link], ['prices', 'Prices', I.coal], ['works', 'Works', I.build]]
    .map(([k, t, i]) => `<button class="${D.tab === k ? 'on' : ''}" data-g="tab" data-k="${k}">${i}${t}</button>`).join(''));
}

// --------------------------------------------------------------------- the valley
const canSell = (o) => Object.values(o.to).some((beer) => o.have + (beer ? 1 : 0) >= o.need);
/** Works that could go up on a plot now: {works: [£, cards]}, whatever card is chosen allowing. */
function buildable(l, at, w = null) {
  const out = {};
  for (const k of w ? [w] : kindsAt(at)) { const o = l?.build?.[k]?.[at]; if (Array.isArray(o)) out[k] = o; }
  return out;
}
/** What can be tapped for what right now: {plots: {at: class}, ways: {way: class}}. */
function targets(st) {
  const l = st.legal;
  const out = { plots: {}, ways: {} };
  if (!l) return out;
  const money = mine(st).money;
  if (l.kind === 'debt') { for (const at of Object.keys(l.sell)) out.plots[at] = 'can'; return out; }
  if (l.kind !== 'act') return out;
  const held = D.card != null && D.mode === 'build' && D.chosen ? live(st).hand[D.card] : null;
  if (D.mode === 'build' && l.build) {
    for (const at of Object.keys(PLOTS)) {
      const o = Object.values(buildable(l, at, D.w)).filter(([, cards]) => !held || cards.includes(held));
      if (o.length) out.plots[at] = o.some(([n]) => n <= money) ? 'can' : 'dear';
    }
  }
  if (D.mode === 'sell' && l.sell) for (const [at, o] of Object.entries(l.sell)) if (canSell(o)) out.plots[at] = 'can';
  if (D.mode === 'link' && l.link) {
    const seconds = D.ways.length ? l.pairs[D.ways[0]] || {} : null;
    for (const [w, n] of Object.entries(l.link)) out.ways[w] = n !== 'coal' && n <= money ? 'can' : 'dear';
    if (seconds) for (const w of Object.keys(out.ways)) out.ways[w] = '';
    if (seconds) for (const [w, n] of Object.entries(seconds)) out.ways[w] = n <= money ? 'can' : 'dear';
    for (const w of D.ways) out.ways[w] = 'can sel';
  }
  if (D.at) out.plots[D.at] = `${out.plots[D.at] || ''} sel`;
  return out;
}

function plotHTML(at, m, goal) {
  const x = m?.board[at];
  const kinds = kindsAt(at);
  const [px, py] = PLOTS[at];
  const cls = goal.plots[at] || '';
  const pos = `left:${px}px;top:${py}px`;
  if (!x) return `<button class="so-plot ${cls}" style="${pos}" data-g="plot" data-k="${at}" title="${esc(nameOf(townOf(at)))}: room for a ${esc(list([...kinds].map((k) => workName(k).toLowerCase()), 'or'))}"><span class="pad"></span><span class="strip">${[...kinds].map((k) => I[k]).join('')}</span></button>`;
  const [pid, w, level, held, done] = x;
  const p = row(pid);
  const t = tileOf(w, level);
  const strip = done ? `<b>${t.points}</b>${I.star}` : TRADES.includes(w) ? `${GOODS[w]}${t.beer ? `<em>${t.beer > 1 ? t.beer : ''}${I.beer}</em>` : ''}` : `<b>${held}</b>${HOLDS[w]}`;
  const last = m.last;
  const lit = last && m.seq - last.n < 2 && (last.at === at || last.bill?.some((b) => b.endsWith(`>${at}`)));
  return `<button class="so-plot built${done ? ' done' : ''} ${cls}${lit ? ' lit' : ''}" style="${pos};${tint(p.house)}" data-g="plot" data-k="${at}" title="${esc(who(pid))}'s level ${level + 1} ${esc(workName(w).toLowerCase())} at ${esc(nameOf(townOf(at)))}${done ? '' : TRADES.includes(w) ? ', waiting to be sold' : `, ${held} left`}"><span class="pad">${works(w, COLOUR[p.house], done)}</span><span class="strip"><i class="lv">${ROMAN[level]}</i>${strip}</span></button>`;
}
const BONUS = { develop: () => `${I.develop}`, money: (n) => `+£${n}`, income: (n) => `+${n}${I.income}`, points: (n) => `+${n}${I.star}` };
const bonusText = (m) => { const [k, n] = R.MARKETS[m][5]; return { develop: 'a free development', money: `£${n}`, income: `${n} steps up the income track`, points: plural(n, 'point') }[k]; };

function renderValley(st) {
  const m = live(st);
  const goal = targets(st);
  const el = $('#so-world');
  const net = st.legal?.net;
  const era = m?.era || 'canal';
  const usable = era === 'rail' ? 'br' : 'bc';
  el.classList.toggle('busy', !!D.mode);
  const lines = Object.keys(R.WAYS).filter((w) => usable.includes(R.WAYS[w][1])).map((w) => {
    const own = m?.links[w];
    return `<path d="${pathOf(LINES[w])}" class="way ${own ? 'own' : ''} ${goal.ways[w] || ''}" ${own ? `style="--c:${hue(own)}"` : ''}/>${own ? `<path d="${pathOf(LINES[w])}" class="core"/>` : ''}`;
  }).join('');
  const dots = Object.keys(R.WAYS).filter((w) => usable.includes(R.WAYS[w][1])).map((w) => {
    const [x, y] = MIDDLE[w];
    const own = m?.links[w];
    return `<button class="so-way ${own ? 'own' : ''} ${goal.ways[w] || ''}" style="left:${x.toFixed(1)}px;top:${y.toFixed(1)}px${own ? `;${tint(row(own).house)}` : ''}" data-g="way" data-k="${w}" title="${esc(wayName(w))}${own ? `: ${esc(who(own))}'s` : ''}">${own || goal.ways[w] ? I[era] : ''}</button>`;
  }).join('');
  const names = Object.entries(SITES).map(([k, [name, x, y]]) => `<span class="so-name${net?.includes(k) ? ' in' : ''}${R.BREWHOUSES[k] ? ' lone' : ''}" style="left:${x}px;top:${y + 18}px">${esc(name)}</span>`).join('');
  const markets = Object.entries(R.MARKETS).map(([k, [name, x, y, , , bonus]]) => {
    const stalls = m ? m.stalls[k] : Array.from({ length: R.MARKETS[k][3] }, () => ['', false]);
    const open = stalls.some(([want]) => want);
    return `<button class="so-market${open ? '' : ' shut'}${D.look?.market === k ? ' sel' : ''}${D.stall?.startsWith(`${k}:`) ? ' sel' : ''}" style="left:${x}px;top:${y}px" data-g="market" data-k="${k}" title="${esc(name)}"><span class="pad"></span><span class="sign"><b>${esc(name)}</b><span class="st">${stalls.map(([want, beer]) => (want ? `<i class="stall">${GOODS[want]}<em class="${beer ? '' : 'nil'}">${I.beer}</em></i>` : `<i class="stall none">${I.shut}</i>`)).join('')}${open ? `<i class="bn">${BONUS[bonus[0]](bonus[1])}</i>` : ''}</span></span></button>`;
  }).join('');
  setHTML(el, `<div class="land"></div><svg class="lines" viewBox="0 0 ${BOX.w} ${BOX.h}" width="${BOX.w}" height="${BOX.h}" aria-hidden="true"><path class="river" d="${pathOf(RIVER)}"/>${lines}</svg>${Object.keys(PLOTS).map((at) => plotHTML(at, m, goal)).join('')}${names}${markets}${dots}`);
  syncFx();
}

function syncFx() {
  if (!D?.fx || !D.lens?.view) return;
  const m = D.st && live();
  const goal = D.st ? targets(D.st) : { ways: {} };
  D.fx.sync({
    view: D.lens.view, tilt: D.lens.tilt, distance: D.lens.distance, round: m?.round_no || 1, rounds: m?.rounds || 8, era: m?.era || 'canal', board: m?.board || {}, links: m?.links || {}, last: m?.last, seq: m?.seq || 0, game: D.st?.room.game_no || 0,
    house: m ? Object.fromEntries(m.players.map((p) => [p.id, p.house])) : {}, colours: COLOUR, open: m ? Object.keys(R.MARKETS).filter((k) => m.stalls[k].some(([w]) => w)) : Object.keys(R.MARKETS),
    at: D.at, ways: goal.ways,
  });
}

// --------------------------------------------------------------------- prices and works
function ladder(kind, left) {
  const size = R.SPACES[kind];
  const cells = Array.from({ length: size / 2 }, (_, i) => {
    const price = i + 1; // the cheapest are bought first, so the empty spaces are at the cheap end
    const full = [0, 1].filter((j) => size - left <= i * 2 + j).length;
    return `<span class="step${full ? '' : ' empty'}"><b>£${price}</b>${[1, 0].map((j) => `<i class="${full > j ? 'on' : ''}"></i>`).join('')}</span>`;
  }).join('');
  return `<div class="so-ladder ${kind}" title="${left} ${kind} on the market. The next one costs £${left ? 1 + Math.floor((size - left) / 2) : R.DEAREST[kind]}"><h4>${I[kind]}${cap(kind)}<small>next £${left ? 1 + Math.floor((size - left) / 2) : R.DEAREST[kind]}</small></h4><div class="steps">${cells}<span class="step last${left ? '' : ' now'}"><b>£${R.DEAREST[kind]}</b><em>∞</em></span></div></div>`;
}
function renderPrices(st) {
  const m = live(st);
  const el = $('#so-prices');
  if (!m) { setHTML(el, ''); return; }
  const brews = Object.entries(m.board).filter(([, x]) => x[3]).reduce((o, [, x]) => ({ ...o, [x[1]]: (o[x[1]] || 0) + x[3] }), {});
  setHTML(el, `${ladder('coal', m.coal)}${ladder('iron', m.iron)}<p class="so-about" title="What's sitting on works in the valley, waiting to be used">In the valley: ${['c', 'i', 'b'].map((k) => `<span class="${brews[k] ? '' : 'nil'}">${HOLDS[k]}<b>${brews[k] || 0}</b></span>`).join('')}</p>`);
}

const cost = (t) => `<span class="so-cost"><b>£${t.money}</b>${t.coal ? `<span>${t.coal > 1 ? t.coal : ''}${I.coal}</span>` : ''}${t.iron ? `<span>${t.iron > 1 ? t.iron : ''}${I.iron}</span>` : ''}</span>`;
const gain = (t) => `<span class="so-gain"><span title="Points when it's finished">${t.points}${I.star}</span><span title="Income when it's finished">+${t.income}${I.income}</span>${t.link ? `<span title="Points for each link beside it">${t.link}${I.link}</span>` : ''}</span>`;
function renderMat(st) {
  const m = live(st);
  const el = $('#so-mat');
  if (!m) { setHTML(el, ''); return; }
  const p = row(D.peek) || mine(st) || m.players[0];
  const l = isMe(p.id) ? st.legal : null;
  const rows = Object.keys(R.WORKS).map((k) => {
    const n = nextOf(p, k);
    const left = p.mat[k].reduce((a, b) => a + b, 0);
    const pips = p.mat[k].map((c, i) => `<i class="${i === n ? 'nx' : ''}${c ? '' : ' nil'}" title="Level ${i + 1}: ${c} of ${R.TILES[k][i].n} left">${ROMAN[i]}<b>${c}</b></i>`).join('');
    if (n == null) return `<div class="so-row out">${I[k]}<span class="nm">${workName(k)}</span><span class="pips">${pips}</span><span class="soft">all built</span></div>`;
    const t = tileOf(k, n);
    const wrong = t.era === (m.era === 'rail' ? 'c' : 'r');
    return `<button class="so-row${D.mode === 'build' && D.w === k ? ' sel' : ''}${l?.build && Object.values(l.build[k]).some((o) => Array.isArray(o)) ? ' can' : ''}${wrong ? ' wrong' : ''}" data-g="row" data-k="${k}" title="${plural(left, 'left', 'left')}">${I[k]}<span class="nm">${workName(k)}${wrong ? `<small>${m.era === 'rail' ? 'develop past it' : 'railways only'}</small>` : t.skip ? '' : `<small title="This one can't be skipped by developing">${I.noskip}</small>`}</span><span class="pips">${pips}</span>${cost(t)}${gain(t)}</button>`;
  }).join('');
  setHTML(el, `<header style="${tint(p.house)}">${face(p.house)}<div><b>${esc(R.HOUSES[p.house][0])}</b><small>${esc(isMe(p.id) ? 'yours' : who(p.id))} · ${plural(p.links, `${m.era === 'rail' ? 'railway' : 'canal'}`)} left</small></div>${D.peek && !isMe(D.peek) ? '<button class="icon-btn" data-g="closemat" aria-label="Close">✕</button>' : ''}</header><div class="rows">${rows}</div>`);
}

// ===================================================================== choosing
/** The card an action will use: the one picked, or the least useful one that will do. */
function eligible(st) {
  const l = st.legal;
  const m = live(st);
  if (!l || l.kind !== 'act' || !m?.hand || !D.mode) return [];
  if (D.mode === 'sell' && l.selling) return [];
  if (D.mode !== 'build') return m.hand.map((_, i) => i);
  const o = D.at ? Object.values(buildable(l, D.at, D.w)) : Object.keys(PLOTS).flatMap((at) => Object.values(buildable(l, at, D.w)));
  const ok = new Set(o.flatMap(([, cards]) => cards));
  return m.hand.map((c, i) => (ok.has(c) ? i : -1)).filter((i) => i >= 0);
}
function pickCard(st) {
  const l = st.legal;
  if (!l || l.kind !== 'act' || !D.mode) { D.card = null; D.chosen = false; return; }
  const can = eligible(st);
  if (D.card != null && D.chosen && can.includes(D.card)) return;
  D.chosen = false;
  D.card = (l.spare || []).find((i) => can.includes(i)) ?? can[0] ?? null;
  if (D.mode === 'scout' && !D.cards) D.cards = (l.spare || []).slice(0, 3);
}
/** Ask the server for the exact bill once enough has been chosen. */
function ask(st) {
  const l = st.legal;
  if (l?.kind !== 'act') { D.asked = D.bill = null; return; }
  let q = null;
  if (D.mode === 'build' && D.at && D.w && Array.isArray(l.build?.[D.w]?.[D.at])) q = { works: D.w, at: D.at };
  if (D.mode === 'link' && D.ways.length && (st.match.era === 'rail') && (D.ways.length === 2 || l.link[D.ways[0]] !== 'coal')) q = { ways: D.ways };
  if (D.mode === 'develop' && D.dev.length) q = { works: D.dev };
  const key = q ? `${st.match.seq}|${JSON.stringify([q, D.src])}`.slice(0, 60) : null;
  if (key === D.asked) return;
  D.asked = key;
  D.bill = null;
  if (q) ctx.send({ t: 'ask', key, seq: st.match.seq, round: st.match.round, ...q, src: D.src });
}
/** "1 coal from Greave (Barnaby)", and a way to choose if there's a choice. */
function billHTML(m) {
  const b = D.bill;
  if (!b) return D.asked ? '<p class="so-bill soft">Adding it up…</p>' : '';
  if (b.no) return `<p class="so-bill no">${esc(b.no)}</p>`;
  const line = ['coal', 'iron', 'beer'].filter((k) => b[k].length).map((k) => {
    const from = Object.entries(b[k].reduce((o, at) => ({ ...o, [at]: (o[at] || 0) + 1 }), {}));
    const options = b.could[k];
    const chips = options.length > 1 ? options.map((at) => sourceChip(at, m, b[k].includes(at))).join('') : '';
    return `<li>${I[k]}<span>${from.map(([at, n]) => `${n} ${k} from ${at === 'market' ? 'the market' : placeOf(at, m)}`).join(', ')}</span>${chips ? `<span class="chips">${chips}</span>` : ''}</li>`;
  }).join('');
  return line ? `<ul class="so-bill">${line}</ul>` : '';
}
const placeOf = (at, m) => { const x = m.board[at]; return `${esc(nameOf(townOf(at)))}${x ? ` <i class="ow" style="--c:${hue(x[0])}">${esc(isMe(x[0]) ? 'yours' : who(x[0]))}</i>` : ''}`; };
const sourceChip = (at, m, on) => { const x = m.board[at]; return `<button class="so-src${on ? ' on' : ''}" data-g="src" data-k="${at}" style="--c:${hue(x[0])}" title="${esc(who(x[0]))}'s">${esc(nameOf(townOf(at)))}<b>${x[3]}</b></button>`; };

const btn = (g, text, { cls = '', off = false, data = '', key = '' } = {}) => `<button class="btn ${cls}" data-g="${g}" ${data} ${off ? 'disabled' : ''}>${text}${key ? ` <kbd>${key}</kbd>` : ''}</button>`;
const yes = (g, text, off = false, data = '') => btn(g, text, { cls: 'primary', off, data, key: '↵' });
const nope = (text = 'Cancel') => btn('cancel', text, { cls: 'ghost' });
const why = (text) => (text ? `<small class="why">${esc(text)}</small>` : '');
const tray = (pic, head, body, btns, cls = '') => `<div class="so-pick ${cls}">${pic ? `<div class="p">${pic}</div>` : ''}<div class="t"><h3>${head}</h3>${body}<div class="b">${btns}</div></div></div>`;
const aside = (s) => (s ? `<p class="aside">${esc(s)}</p>` : '');
const uses = (m) => (D.card != null ? `<p class="so-uses">${I.card}Uses your <b>${esc(cardName(m.hand[D.card]))}</b> card<small>tap another to change it</small></p>` : '');
const short = (n, me) => (n > me.money ? `You need £${n - me.money} more` : '');

function renderTray(st) {
  const el = $('#so-tray');
  const m = live(st);
  let html = '';
  if (m && m.phase !== 'over') {
    const l = st.legal;
    if (l?.kind === 'debt') html = debtTray(st, m, l);
    else if (l?.kind === 'favour') html = favourTray(st, m, l);
    else if (D.look) html = lookTray(st, m);
    else if (l && D.mode) html = ({ build: buildTray, link: linkTray, develop: developTray, sell: sellTray, loan: loanTray, scout: scoutTray, rest: restTray })[D.mode](st, m, l, mine(st));
  }
  const at = D.at || D.look?.plot;
  const spot = at ? PLOTS[at] : D.ways.length ? MIDDLE[D.ways[D.ways.length - 1]] : D.look?.way ? MIDDLE[D.look.way] : D.look?.market ? SPOT[D.look.market] : null;
  el.classList.toggle('hidden', !html);
  setHTML(el, html);
  keepClear(el, spot);
}
/** On a phone, slide the valley so the tray doesn't cover what's being talked about. */
function keepClear(el, p) {
  if (!D.lens.view || D.mode_ === 'all') return;
  if (el.offsetHeight && p) { show(p, el.offsetHeight + 10); return; }
  if (D.lens.slack) { D.lens.slack = 0; D.lens.glide(D.lens.settle({ ...D.lens.view })); }
}

const NOT = {
  card: 'You have no card for this: you need its own card, or one for the works if it\'s in your network',
  coal: 'There\'s no way to get coal there yet: it needs a link to a colliery with coal, or to a market',
  full: 'Something is standing there already',
  one: 'In the canal age, you can have only one works in each town',
  single: 'There\'s a plot here just for this. Use that first',
};
function whyNot(k, at, st) {
  const l = st.legal;
  const me = mine(st);
  const n = nextOf(me, k);
  if (n == null) return `You've built every ${workName(k).toLowerCase()} you have`;
  const t = tileOf(k, n);
  if (t.era === (st.match.era === 'rail' ? 'c' : 'r')) return st.match.era === 'rail' ? `Your next ${workName(k).toLowerCase()} belongs to the canal age. Develop past it` : 'That one has to wait for the railways';
  return NOT[l.build?.[k]?.[at]] || '';
}
function buildTray(st, m, l, me) {
  if (!l.left) return tray('', 'Build', '<p>You\'ve had your actions this turn.</p>', nope('Close'), 'slim');
  const kinds = D.at ? [...kindsAt(D.at)] : Object.keys(R.WORKS);
  const chip = (k) => {
    const n = nextOf(me, k);
    const places = D.at ? (Array.isArray(l.build[k]?.[D.at]) ? 1 : 0) : Object.values(l.build[k] || {}).filter(Array.isArray).length;
    return `<button class="so-kind${D.w === k ? ' on' : ''}" data-g="kind" data-k="${k}" ${places ? '' : 'data-none="1"'} title="${esc(R.WORKS[k][0])}">${I[k]}<b>${workName(k)}</b><small>${n == null ? 'none left' : `level ${ROMAN[n]}`}</small></button>`;
  };
  if (!D.at) {
    const k = D.w;
    const n = k && nextOf(me, k);
    const places = k ? Object.values(l.build[k]).filter(Array.isArray) : [];
    const detail = k ? (n == null ? `<p>${esc(whyNot(k, '', st))}.</p>` : `<p class="so-next">${cost(tileOf(k, n))}${gain(tileOf(k, n))}${makes(k, n, m)}</p><p>${places.length ? `Tap one of the ${places.length > 1 ? `${places.length} lit plots` : 'lit plots'}.` : esc(whyNot(k, '', st) || 'There\'s nowhere you can build one with the cards you have.')}</p>`) : '<p>What will it be? Pick a kind of works, or tap a lit plot.</p>';
    return tray('', 'Build', `<div class="so-kinds">${kinds.map(chip).join('')}</div>${detail}`, nope(), 'wide');
  }
  const k = D.w || (kinds.length === 1 ? kinds[0] : null);
  const n = k ? nextOf(me, k) : null;
  const o = k && l.build[k]?.[D.at];
  const ok = Array.isArray(o);
  const town = nameOf(townOf(D.at));
  const old = m.board[D.at];
  const head = k && n != null ? `${workName(k)} ${ROMAN[n]} at ${esc(town)}` : esc(town);
  const pay = D.bill && !D.bill.no ? D.bill.pay : ok ? o[0] : 0;
  const body = `${kinds.length > 1 ? `<div class="so-kinds">${kinds.map(chip).join('')}</div>` : ''}${k && n != null ? `<p class="so-next">${cost(tileOf(k, n))}${gain(tileOf(k, n))}${makes(k, n, m)}</p>` : ''}${old && ok ? `<p>Goes up over ${isMe(old[0]) ? 'your' : `${esc(who(old[0]))}'s`} level ${old[2] + 1} ${workName(old[1]).toLowerCase()}, which comes down.</p>` : ''}${ok ? billHTML(m) + uses(m) : k ? `<p class="no">${esc(whyNot(k, D.at, st))}.</p>` : '<p>Which will it be?</p>'}${ok ? '' : aside(SITES[townOf(D.at)][4])}`;
  return tray(k ? works(k, COLOUR[me.house], true) : '', head, body, `${ok ? yes('build', `Build for £${pay}`, pay > me.money || !!D.bill?.no) + why(short(pay, me)) : ''}${nope(ok ? 'Cancel' : 'Close')}`);
}
function makes(k, n, m) {
  const t = tileOf(k, n);
  if (t.holds) { const h = t.holds * (k === 'b' && m.era === 'rail' ? R.RAIL_BEER : 1); return `<span>holds ${h > 1 ? h : ''}${HOLDS[k]}</span>`; }
  return `<span>makes ${GOODS[k]}${t.beer ? `, sold with ${t.beer > 1 ? t.beer : ''}${I.beer}` : ', sold without a drink'}</span>`;
}

function linkTray(st, m, l, me) {
  const rail = m.era === 'rail';
  const verb = rail ? 'Lay a railway' : 'Dig a canal';
  if (!l.left) return tray('', verb, '<p>You\'ve had your actions this turn.</p>', nope('Close'), 'slim');
  const [a, b] = D.ways;
  if (!a) {
    const any = Object.values(l.link).some((n) => n !== 'coal');
    return tray('', verb, `<p>${any ? `Tap a lit ${rail ? 'line' : 'route'} next to your network. ${rail ? `£${R.RAIL} and 1 coal for one, or £${R.RAIL_PAIR}, 2 coal and 1 beer for two at once.` : `£${R.CANAL} each.`}` : me.links ? `There's nowhere you can ${rail ? 'lay one: it needs coal that can reach it' : 'dig one'} just now.` : 'You\'ve none left in this age.'}</p>`, nope(), 'slim');
  }
  const n = b ? l.pairs[a]?.[b] : l.link[a];
  const bad = n === 'coal' ? 'There\'s no way to get coal there: it has to reach a colliery with coal, or a market' : n == null ? 'That can\'t be done now' : '';
  const pay = D.bill && !D.bill.no ? D.bill.pay : n;
  const worth = D.ways.flatMap((w) => R.WAYS[w][0]).reduce((s, p) => s + worthAt(p, m), 0);
  const two = rail && !b && Object.keys(l.pairs[a] || {}).length;
  const body = `<p>${esc(cap(D.ways.map(wayName).join(', and ')))}. Worth ${plural(worth, 'point')} as things stand, and more as the towns fill up.</p>${bad ? `<p class="no">${esc(bad)}.</p>` : billHTML(m)}${two ? `<p class="so-tip">Tap a second lit line to lay both for £${R.RAIL_PAIR}, 2 coal and 1 beer.</p>` : ''}${bad ? '' : uses(m)}`;
  return tray('', b ? 'Lay two railways' : verb, body, `${bad ? '' : yes('link', `${rail ? 'Lay' : 'Dig'} ${b ? 'them' : 'it'} for £${pay}`, pay > me.money || !!D.bill?.no) + why(short(pay, me))}${nope()}`);
}
const worthAt = (p, m) => (isMarket(p) ? R.MARKET_WORTH : SITES[p][3].reduce((s, _, i) => { const x = m.board[`${p}:${i}`]; return s + (x?.[4] ? tileOf(x[1], x[2]).link : 0); }, 0));

function developTray(st, m, l, me) {
  if (!l.left) return tray('', 'Develop', '<p>You\'ve had your actions this turn.</p>', nope('Close'), 'slim');
  const left = Object.fromEntries(Object.entries(me.mat).map(([k, r]) => [k, [...r]]));
  for (const k of D.dev) left[k][left[k].findIndex((n) => n > 0)] -= 1;
  const chips = Object.keys(R.WORKS).map((k) => {
    const n = left[k].findIndex((x) => x > 0);
    const ok = n >= 0 && tileOf(k, n).skip && D.dev.length < 2;
    const times = D.dev.filter((x) => x === k).length;
    return `<button class="so-kind${times ? ' on' : ''}" data-g="dev" data-k="${k}" ${ok || times ? '' : 'disabled'} title="${n >= 0 && !tileOf(k, n).skip ? 'This one can\'t be skipped' : ''}">${I[k]}<b>${workName(k)}</b><small>${n < 0 ? 'none left' : `next is ${ROMAN[n]}`}</small>${times ? `<i class="x">−${times}</i>` : ''}</button>`;
  }).join('');
  const n = D.dev.length;
  const pay = D.bill && !D.bill.no ? D.bill.pay : n ? l.iron[n - 1] : 0;
  return tray('', 'Develop', `<p>Give up one or two of your lowest works, for 1 iron each, to get at the better ones behind them.</p><div class="so-kinds">${chips}</div>${n ? billHTML(m) + uses(m) : ''}`,
    `${yes('develop', n ? `Give ${n > 1 ? 'them' : 'it'} up${pay ? ` for £${pay}` : ''}` : 'Pick one or two', !n || pay > me.money)}${n ? why(short(pay, me)) : ''}${nope()}`, 'wide');
}

/** Which beer a sale would use: the buyer's first, then yours, then other people's, unless you say otherwise. */
function drinks(o, m) {
  const beer = o.to[D.stall];
  const all = [...(beer ? [D.stall] : []), ...[...o.from].sort((a, b) => isMe(m.board[b][0]) - isMe(m.board[a][0])).flatMap((at) => Array.from({ length: m.board[at][3] }, () => at))];
  const out = [];
  for (const x of [...D.src, ...all]) if (out.length < o.need && out.filter((y) => y === x).length < all.filter((y) => y === x).length) out.push(x);
  return out;
}
function sellTray(st, m, l, me) {
  if (!l.sell) return tray('', 'Sell', '<p>You\'ve had your actions this turn.</p>', nope('Close'), 'slim');
  const rows = Object.entries(l.sell);
  if (!D.at || !l.sell[D.at]) {
    const ready = rows.filter(([, o]) => canSell(o));
    const items = rows.map(([at, o]) => {
      const x = m.board[at];
      const reason = canSell(o) ? '' : Object.keys(o.to).length ? 'not enough beer' : 'no way to a buyer';
      return `<button class="so-lot${reason ? '' : ' can'}" data-g="plot" data-k="${at}">${GOODS[x[1]]}<b>${esc(nameOf(townOf(at)))}</b><small>${reason || `${tileOf(x[1], x[2]).points} points`}</small></button>`;
    }).join('');
    return tray('', l.selling ? 'Sell something else?' : 'Sell', `<p>${rows.length ? (ready.length ? `${l.selling ? 'It won\'t cost another card. ' : 'Sell as much as you like on one card. '}What goes first?` : 'Nothing can go just now.') : `You've nothing waiting to be sold.${l.selling ? '' : ' Build a mill, toolworks or glassworks first.'}`}</p>${items ? `<div class="so-lots">${items}</div>` : ''}`, nope(l.selling ? 'That\'s all' : 'Cancel'), 'wide');
  }
  const o = l.sell[D.at];
  const x = m.board[D.at];
  const t = tileOf(x[1], x[2]);
  const stalls = Object.keys(o.to);
  if (!stalls.length) return tray(works(x[1], COLOUR[me.house]), `${cap(goodsOf(x[1]))} from ${esc(nameOf(townOf(D.at)))}`, `<p class="no">There's no way from here to anybody who buys ${goodsOf(x[1])}.</p>`, nope('Back'));
  if (!stalls.includes(D.stall)) D.stall = stalls.find((s) => o.to[s]) || stalls[0];
  const seen = new Set();
  const chips = stalls.filter((s) => { const k = s.split(':')[0] + o.to[s]; if (seen.has(k)) return false; seen.add(k); return true; })
    .map((s) => `<button class="so-src${D.stall === s ? ' on' : ''}" data-g="stall" data-k="${s}">${esc(nameOf(s.split(':')[0]))}${o.to[s] ? I.beer : ''}</button>`).join('');
  const use = drinks(o, m);
  const beer = o.to[D.stall];
  const from = o.need ? `<li>${I.beer}<span>${use.length ? list([...new Set(use)].map((b) => `${use.filter((y) => y === b).length} from ${b === D.stall ? `the buyers, with <b>${bonusText(b.split(':')[0])}</b>` : placeOf(b, m)}`)) : `Needs ${plural(o.need, 'beer')}`}</span>${o.from.length + (beer ? 1 : 0) > 1 ? `<span class="chips">${beer ? `<button class="so-src${use.includes(D.stall) ? ' on' : ''}" data-g="src" data-k="${D.stall}">The buyers'</button>` : ''}${o.from.map((at) => sourceChip(at, m, use.includes(at))).join('')}</span>` : ''}</li>` : '';
  const ok = use.length >= o.need;
  return tray(works(x[1], COLOUR[me.house], true), `${cap(goodsOf(x[1]))} from ${esc(nameOf(townOf(D.at)))}`, `<p class="so-next">${gain(t)}<span>for good, once it's sold</span></p><ul class="so-bill"><li>${I.sell}<span>To the buyers at ${esc(nameOf(D.stall.split(':')[0]))}</span>${seen.size > 1 ? `<span class="chips">${chips}</span>` : ''}</li>${from}</ul>${l.selling ? '' : uses(m)}`,
    `${yes('sell', 'Sell it', !ok)}${ok ? '' : why('There isn\'t enough beer')}${nope(rows.length > 1 ? 'Back' : 'Cancel')}`);
}

function loanTray(st, m, l, me) {
  if (!l.left) return tray('', 'Borrow', '<p>You\'ve had your actions this turn.</p>', nope('Close'), 'slim');
  return tray('', `Borrow £${R.LOAN}`, l.loan ? `<p>Your income falls from ${pounds(me.income)} to <b>${pounds(me.income - R.LOAN_COST)}</b> a round. That's the whole price: you never have to pay it back.</p>${uses(m)}` : '<p class="no">Nobody will lend you any more.</p>', `${l.loan ? yes('loan', `Take the £${R.LOAN}`) : ''}${nope()}`);
}
function scoutTray(st, m, l) {
  if (!l.left) return tray('', 'Scout', '<p>You\'ve had your actions this turn.</p>', nope('Close'), 'slim');
  if (!l.scout) return tray('', 'Scout', `<p class="no">${m.hand.length < 3 ? 'You need three cards for that.' : 'Use the wild card you have first.'}</p>`, nope('Close'), 'slim');
  const c = D.cards || [];
  return tray('', 'Scout the valley', `<p>Put down three cards, and take two that can do anything: one for <b>any town</b>, one for <b>any works</b>.</p><p class="so-uses">${I.card}${c.length ? `Putting down ${esc(list(c.map((i) => cardName(m.hand[i]))))}` : 'Tap three cards'}<small>tap your cards to change them</small></p>`, `${yes('scout', c.length === 3 ? 'Swap them' : `Pick ${3 - c.length} more`, c.length !== 3)}${nope()}`);
}
const restTray = (st, m, l) => (l.left ? tray('', 'Let an action go by', `<p>You still put a card down for it.</p>${uses(m)}`, `${yes('rest', 'Let it go')}${nope()}`) : tray('', 'Pass', '<p>You\'ve had your actions this turn.</p>', nope('Close'), 'slim'));

function favourTray(st, m, l) {
  const me = mine(st);
  const chips = Object.keys(R.WORKS).map((k) => { const n = nextOf(me, k); return `<button class="so-kind${D.dev[0] === k ? ' on' : ''}" data-g="fav" data-k="${k}" ${l.develop.includes(k) ? '' : 'disabled'}>${I[k]}<b>${workName(k)}</b><small>${n == null ? 'none left' : `next is ${ROMAN[n]}`}</small></button>`; }).join('');
  return tray('', 'A favour from the buyers', `<p>Develop one of your works for nothing: give up the next one, to get at what's behind it.</p><div class="so-kinds">${chips}</div>`, `${yes('favour', 'Give it up', !D.dev.length)}${btn('nofavour', 'No thanks', { cls: 'ghost' })}`, 'wide');
}
function debtTray(st, m, l) {
  const me = mine(st);
  const items = Object.entries(l.sell).sort((a, b) => a[1] - b[1]).map(([at, n]) => { const x = m.board[at]; return `<button class="so-lot can${D.at === at ? ' on' : ''}" data-g="owe" data-k="${at}">${I[x[1]]}<b>${esc(nameOf(townOf(at)))}</b><small>level ${ROMAN[x[2]]} for £${n}${x[4] ? `, losing ${tileOf(x[1], x[2]).points} points` : ''}</small></button>`; }).join('');
  return tray('', `You owe £${l.owes}`, `<p>You have £${me.money}. Something has to go, for half of what it cost.</p><div class="so-lots">${items}</div>`, yes('liquidate', D.at ? `Sell it for £${l.sell[D.at]}` : 'Pick one', !D.at || !(D.at in l.sell)), 'wide');
}

// Looking at something that isn't part of a move.
function lookTray(st, m) {
  const { plot, market, way, card } = D.look;
  if (market) {
    const [name, , , , open, , line] = R.MARKETS[market];
    const stalls = m.stalls[market].filter(([w]) => w);
    const wants = stalls.map(([w, beer]) => `<li>${GOODS[w]}<span>Buys ${w === '*' ? 'anything' : goodsOf(w)}. ${beer ? `Their beer is still here, and comes with ${bonusText(market)}` : 'Their beer has been drunk. It\'s back with the next age'}.</span></li>`).join('');
    return tray('', esc(name), `${wants ? `<ul class="so-bill">${wants}</ul>` : `<p>${m.players.length < open ? `Closed with ${plural(m.players.length, 'house')}: nobody is buying here.` : 'Nobody is buying here this game.'}</p>`}<p class="soft">Any market also buys and sells coal and iron. Coal has to be joined up to one. Each link here is worth ${R.MARKET_WORTH} points.</p>${aside(line)}`, nope('Close'));
  }
  if (way) {
    const own = m.links[way];
    return tray('', esc(cap(wayName(way))), own ? `<p><i class="ow" style="--c:${hue(own)}">${esc(isMe(own) ? 'Yours' : `${who(own)}'s`)}</i> ${m.era === 'rail' ? 'railway' : 'canal'}, worth ${plural(R.WAYS[way][0].reduce((s, p) => s + worthAt(p, m), 0), 'point')} as things stand. Anybody can move coal and goods along it.</p>` : `<p>Nobody has joined these up${R.WAYS[way][1] === 'c' ? '. No railway will ever go this way' : R.WAYS[way][1] === 'r' ? '. Only a railway can' : ' yet'}.</p>`, nope('Close'), 'slim');
  }
  if (plot) {
    const x = m.board[plot];
    if (!x) return tray('', esc(nameOf(townOf(plot))), `<p>Room for a ${esc(list([...kindsAt(plot)].map((k) => workName(k).toLowerCase()), 'or'))}.</p>${aside(SITES[townOf(plot)][4])}`, nope('Close'), 'slim');
    const [pid, w, lv, held, done] = x;
    const t = tileOf(w, lv);
    const p = row(pid);
    return tray(works(w, COLOUR[p.house], done), `${workName(w)} ${ROMAN[lv]} at ${esc(nameOf(townOf(plot)))}`, `<p><i class="ow" style="--c:${COLOUR[p.house]}">${esc(isMe(pid) ? 'Yours' : `${who(pid)}'s`)}</i> ${done ? 'It\'s finished, and scores at the end of the age' : TRADES.includes(w) ? `Waiting to be sold${t.beer ? `, with ${plural(t.beer, 'beer')}` : ''}. Until then it scores nothing` : `${held} of ${holds(x, m)} ${goodsOf(w)} left. When it's empty, it scores and brings its owner income`}.</p><p class="so-next">${gain(t)}</p>${lv === 0 && m.era === 'canal' ? '<p class="soft">Level I works come down when the railways arrive.</p>' : ''}`, nope('Close'));
  }
  if (card != null) {
    const c = m.hand[card];
    if (!c) return '';
    const town = R.TOWNS[c];
    return tray(cardPic(c), esc(cardName(c)), `<p>${c === '*t' ? 'Build anything, in any town with room. (Not the lone breweries.)' : c === '*w' ? 'Build any kind of works, anywhere in your network.' : town ? `Build anything there's room for at ${esc(town[0])}, even if it's nowhere near your network.` : `Build a ${esc(cardName(c).toLowerCase())}, anywhere in your network.`} Or put it down for any other action.</p>${aside(town?.[4])}`, nope('Close'));
  }
  return '';
}

// ===================================================================== lobby
function renderMid(st) {
  const el = $('#so-mid');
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
    body = `<div class="so-lobby"><h4>Saved game<span class="soft">${esc(save.when)}${when && !Number.isNaN(+when) ? ` · ${when.toLocaleDateString()}` : ''}</span></h4><p>Claim the house you were running. Robots take whatever nobody claims.</p>
      <ul class="so-claims">${save.seats.map((h) => { const by = save.claims[h.id]; return `<li style="${tint(h.house)}">${badge(h.house)}<span><b>${esc(R.HOUSES[h.house][0])}</b><small>${esc(h.name)} · ${plural(h.points, 'point')}</small></span><button class="btn small${by === st.me ? ' primary' : ''}" data-g="claim" data-p="${h.id}" ${by && by !== st.me ? 'disabled' : ''}>${by ? (by === st.me ? 'Yours' : esc(who(by))) : 'Claim'}</button></li>`; }).join('')}</ul>
      ${isHost ? '<div class="btns"><button class="btn small ghost" data-g="dropsave">Play a new game instead</button></div>' : ''}</div>`;
  } else {
    const by = Object.fromEntries(Object.entries(picks).filter(([p]) => st.players.some((x) => x.id === p)).map(([p, k]) => [k, p]));
    body = `<div class="so-lobby"><p class="tale">The Tarrow valley has a river, some sheep, and no idea what's coming. First the canals, then the railways, and over all of it, soot.</p>
      <h4>Choose your house<span class="soft">or leave it to chance</span></h4>
      <div class="so-pickers">${Object.entries(R.HOUSES).map(([k, [name, boss, line]]) => `<button data-g="house" data-k="${k}" class="${by[k] === st.me ? 'on' : ''}" style="${tint(k)}" ${by[k] && by[k] !== st.me ? 'disabled' : ''} title="${esc(line)}">${face(k)}<b>${esc(name)}</b><small>${by[k] ? esc(by[k] === st.me ? 'you' : who(by[k])) : esc(boss)}</small></button>`).join('')}</div>
      <h4>Round the table${isHost ? `<span class="so-bots">Robots <button class="btn small ghost" data-g="bots" data-d="-1" ${s.robots ? '' : 'disabled'} aria-label="One robot fewer">−</button><b>${robots}</b><button class="btn small ghost" data-g="bots" data-d="1" ${st.players.length + s.robots < 4 ? '' : 'disabled'} aria-label="One robot more">+</button></span>` : ''}</h4>
      <p>${esc(list([...st.players.map((p) => p.name + (picks[p.id] ? ` (${R.HOUSES[picks[p.id]][0]})` : '')), ...(robots ? [plural(robots, 'robot')] : [])]))}</p>
      ${isHost ? `<div class="btns"><button class="btn small ghost" data-g="load">${D.upload ? `Loading ${Math.round((D.upload.n / D.upload.of) * 100)}%` : 'Load a saved game'}</button></div>` : ''}</div>`;
  }
  setHTML(el, `${ctx.lobbyBox(st)}${body}`);
}

// ===================================================================== dock
const ACTS = [['build', 'Build', 'B'], ['link', '', 'L'], ['sell', 'Sell', 'S'], ['develop', 'Develop', 'D'], ['loan', 'Borrow', 'O'], ['scout', 'Scout', 'C'], ['rest', 'Pass', 'P']];
function renderDock(st) {
  const m = live(st);
  const l = st.legal;
  const bits = [];
  const btns = [];
  const p = m && mine(st);
  const seat = st.players.find((x) => x.id === st.me);
  if (!m || (m.phase === 'over' && st.room.save)) bits.push(`<span>${ctx.isHost(st) ? (st.room.save ? 'Start when everyone has claimed their house' : 'Pick a house, add robots if you like, and open for business when everyone\'s in') : (st.room.save ? 'Claim the house you were running, then the host starts' : 'Waiting for the host to start')}</span>`);
  else if (m.phase === 'over') {
    bits.push(`<span>${m.winner ? `<b>${esc(who(m.winner))}</b> wins` : 'Game over'}</span>`);
    if (ctx.isHost(st)) btns.push('<button class="btn primary" data-act="start">Play again</button>');
  } else if (seat?.away && p && !p.gone) {
    bits.push('<span>You\'re away, so a robot is minding your house</span>');
    btns.push('<button class="btn primary" data-g="back">I\'m back</button>');
  } else if (l) {
    if (l.kind !== 'act') bits.push(`<span><b>${l.kind === 'debt' ? 'You can\'t pay what you owe' : 'Your choice'}</b> · see above</span>`);
    else if (l.left) bits.push(`<span><b>Your turn</b> · ${plural(l.left, 'action')} left</span>`);
    else bits.push(`<span>That was your turn${l.selling && Object.values(l.sell || {}).some(canSell) ? ', but you can still sell' : ''}</span>`);
    bits.push('<span class="timer-text" id="so-timer"></span>');
    if (l.kind === 'act' && l.left) for (const [k, t] of ACTS) btns.push(`<button class="btn so-act${D.mode === k ? ' on' : ''}" data-g="mode" data-k="${k}" ${k === 'sell' && !Object.keys(l.sell).length ? 'data-none="1"' : ''}>${k === 'link' ? I[m.era] : I[k]}<span>${t || (m.era === 'rail' ? 'Railway' : 'Canal')}</span></button>`);
    else if (l.kind === 'act') { if (l.selling && Object.values(l.sell || {}).some(canSell)) btns.push(btn('mode', 'Sell more', { data: 'data-k="sell"' })); btns.push(btn('done', 'End turn', { cls: D.mode ? '' : 'primary', key: 'E' })); }
    if (l.undo) btns.push(btn('undo', 'Undo', { cls: 'ghost', key: 'U' }));
  } else {
    if (!p) {
      const me = who(st.me); // somebody who left and came back finds their own house first
      const old = (x) => x.gone && who(x.id) === me;
      const free = m.players.filter((x) => x.bot || x.gone).sort((a, b) => old(b) - old(a));
      bits.push(`<span>You're watching${free.length ? '. Take over from a robot?' : ''}</span>`);
      for (const x of free) btns.push(`<button class="btn small so-lead${old(x) ? ' primary' : ''}" data-g="takeover" data-p="${x.id}">${badge(x.house)}${esc(R.HOUSES[x.house][0])}${old(x) ? ' (yours before)' : ''}</button>`);
    }
    bits.push(`<span><i class="dot" style="--c:${hue(m.turn)}"></i><b>${esc(who(m.turn))}</b> ${{ debt: 'has to pay a debt', favour: 'is calling in a favour' }[m.doing] || 'is thinking'}</span><span class="timer-text" id="so-timer"></span>`);
  }
  setHTML($('#so-status'), bits.join(''));
  setHTML($('#so-actions'), btns.join(''));
  $('#so-actions').classList.toggle('none', !btns.length);
  $('#so-actions').classList.toggle('many', btns.length > 5);
  renderMe(st, m, l, p);
  tick(ctx.now ? ctx.now() : Date.now());
}

const cardPic = (c) => (c[0] === '*' ? wildPic(c === '*t') : R.TOWNS[c] ? townPic(R.TOWNS[c][0], R.TOWNS[c][3].length) : worksPic(c));
function renderMe(st, m, l, p) {
  const el = $('#so-me');
  el.classList.toggle('hidden', !p || m.phase === 'over');
  if (!p || m.phase === 'over') { setHTML(el, ''); return; }
  const can = eligible(st);
  const hand = m.hand.map((c, i) => {
    const town = R.TOWNS[c];
    const on = D.mode === 'scout' ? D.cards?.includes(i) : D.mode ? D.card === i : D.look?.card === i;
    const off = D.mode && D.mode !== 'scout' && !can.includes(i);
    return `<button class="so-card${town ? ' town' : c[0] === '*' ? ' wild' : ' works'}${on ? ' sel' : ''}${off ? ' off' : ''}" data-g="card" data-i="${i}" title="${esc(cardName(c))}">${cardPic(c)}<b>${esc(cardName(c))}</b><span class="k" style="--m:${town ? Math.max(3, town[3].join('').length + town[3].length * 0.25) : 3}">${town ? town[3].map((x) => `<i>${[...x].map((k) => I[k]).join('')}</i>`).join('') : c[0] === '*' ? I.wild : [...c].map((k) => I[k]).join('')}</span></button>`;
  }).join('');
  setHTML(el, `<div class="so-purse"><span class="big" title="Money">${I.money}<b>£${p.money}</b></span><span class="${p.income < 0 ? 'neg' : ''}" title="Income each round">${I.income}<b>${p.income < 0 ? '−' : '+'}${Math.abs(p.income)}</b></span><span title="Points so far">${I.star}<b>${p.points}</b></span></div><div class="so-hand" style="--n:${m.hand.length}">${hand || '<p class="soft">No cards left in this age</p>'}</div>`);
  const sel = el.querySelector('.so-card.sel');
  const box = sel?.parentElement;
  if (sel && D.shown !== `${D.mode}${D.card}` && (sel.offsetLeft < box.scrollLeft + 4 || sel.offsetLeft + sel.offsetWidth > box.scrollLeft + box.clientWidth - 4)) box.scrollLeft = sel.offsetLeft - (box.clientWidth - sel.offsetWidth) / 2;
  D.shown = `${D.mode}${D.card}`;
}

// ===================================================================== input
function setMode(k) {
  const same = D.mode === k;
  Object.assign(D, fresh(), { mode: same ? null : k, peek: null });
  if (!same) D.tab = 'valley';
}
function tapPlot(at) {
  const st = D.st;
  const l = st.legal;
  const m = live(st);
  if (!m) return;
  const x = m.board[at];
  if (l?.kind === 'debt') { D.at = at in l.sell ? at : D.at; return; }
  if (l?.kind === 'act') {
    if (l.sell?.[at] && (D.mode === 'sell' || !D.mode)) { Object.assign(D, { ...fresh(), mode: 'sell', at: D.mode === 'sell' && D.at === at ? null : at }); return; }
    const some = Object.keys(buildable(l, at));
    if (l.left && (some.length || (D.mode === 'build' && !x) || (!x && !D.mode))) {
      if (D.mode === 'build' && D.at === at) { D.at = null; return; }
      const keep = D.mode === 'build' && D.chosen ? { card: D.card, chosen: true } : {};
      const held = keep.chosen ? m.hand[D.card] : null;
      const fit = held ? some.filter((k) => l.build[k][at][1].includes(held)) : some;
      const w = D.mode === 'build' && D.w && kindsAt(at).includes(D.w) ? D.w : fit.length === 1 ? fit[0] : kindsAt(at).length === 1 ? kindsAt(at) : null;
      Object.assign(D, { ...fresh(), mode: 'build', w, at }, keep);
      return;
    }
  }
  Object.assign(D, fresh(), { look: D.look?.plot === at ? null : { plot: at } });
}
function tapWay(w) {
  const st = D.st;
  const l = st.legal;
  if (l?.kind === 'act' && l.left && !live(st).links[w] && (D.mode === 'link' || !D.mode)) {
    if (D.mode !== 'link') Object.assign(D, fresh(), { mode: 'link' });
    if (D.ways.includes(w)) D.ways = D.ways.filter((x) => x !== w).filter((x) => l.link[x] != null);
    else if (D.ways.length === 1 && l.pairs?.[D.ways[0]]?.[w] != null) D.ways = [D.ways[0], w];
    else if (l.link[w] != null) D.ways = [w];
    else { Object.assign(D, fresh(), { look: { way: w } }); return; }
    D.src = [];
    return;
  }
  Object.assign(D, fresh(), { look: D.look?.way === w ? null : { way: w } });
}
function tapCard(i) {
  const st = D.st;
  const l = st.legal;
  const m = live(st);
  if (D.mode === 'scout') { const c = D.cards || []; D.cards = c.includes(i) ? c.filter((x) => x !== i) : [...c, i].slice(-3); sfx.tally(); return; }
  if (D.mode) {
    if (eligible(st).includes(i)) { D.card = i; D.chosen = true; sfx.tally(); } else ctx.toast(D.mode === 'build' ? 'That card won\'t let you build that there' : 'That card won\'t do');
    return;
  }
  const c = m.hand[i];
  const good = l?.kind === 'act' && l.left && Object.keys(PLOTS).some((at) => Object.values(buildable(l, at)).some(([, cards]) => cards.includes(c)));
  if (good) { Object.assign(D, fresh(), { mode: 'build', card: i, chosen: true }); D.tab = 'valley'; return; }
  Object.assign(D, fresh(), { look: D.look?.card === i ? null : { card: i } });
}
const card = () => (D.card != null ? live().hand[D.card] : null);

export function onClick(t) {
  const st = D.st;
  const { g, k } = t.dataset;
  const l = st.legal;
  switch (g) {
    case 'plot': if (D.lens.tookDrag()) return true; tapPlot(k); break;
    case 'way': if (D.lens.tookDrag()) return true; tapWay(k); break;
    case 'market': if (D.lens.tookDrag()) return true; { const s = D.mode === 'sell' && D.at && l?.sell?.[D.at] ? Object.keys(l.sell[D.at].to).find((x) => x.startsWith(`${k}:`)) : null; if (s) { D.stall = s; D.src = []; } else Object.assign(D, fresh(), { look: D.look?.market === k ? null : { market: k } }); } break;
    case 'zoom': if (t.dataset.d === '0') { D.lens.moved = false; D.lens.glide(); } else D.lens.zoom(D.lens.view.k * (t.dataset.d === '1' ? 1.35 : 1 / 1.35)); return true;
    case 'tab': D.tab = k; break;
    case 'peek': D.peek = D.peek === t.dataset.p ? null : t.dataset.p; if (D.mode_ === 'tabs' && D.peek) D.tab = 'works'; break;
    case 'closemat': D.peek = null; break;
    case 'row': if (l?.kind === 'act' && l.left && (!D.peek || isMe(D.peek))) { Object.assign(D, fresh(), { mode: 'build', w: D.w === k ? null : k }); D.tab = 'valley'; } break;
    case 'mode': setMode(k); break;
    case 'kind': D.w = D.w === k ? null : k; D.src = []; if (!D.chosen) D.card = null; break;
    case 'dev': D.dev = D.dev.length < 2 && l.develop.includes(k) ? [...D.dev, k] : D.dev.filter((x) => x !== k); D.src = []; break;
    case 'fav': D.dev = [k]; break;
    case 'owe': D.at = k; show(PLOTS[k]); break;
    case 'stall': D.stall = k; D.src = []; break;
    case 'src': D.src = [k, ...D.src.filter((x) => x !== k)].slice(0, 6); break;
    case 'card': tapCard(Number(t.dataset.i)); break;
    case 'cancel': if (D.mode === 'sell' && D.at && Object.keys(l?.sell || {}).length > 1) Object.assign(D, fresh(), { mode: 'sell' }); else Object.assign(D, fresh()); break;
    case 'build': send('build', { card: card(), works: D.w || kindsAt(D.at), at: D.at, src: D.src }); return true;
    case 'link': send('link', { card: card(), ways: D.ways, src: D.src }); return true;
    case 'develop': send('develop', { card: card(), works: D.dev, src: D.src }); return true;
    case 'sell': send('sell', { card: card(), at: D.at, stall: D.stall, src: drinks(l.sell[D.at], live(st)) }); return true;
    case 'loan': case 'rest': send(g, { card: card() }); return true;
    case 'scout': send('scout', { cards: D.cards.map((i) => live(st).hand[i]) }); return true;
    case 'favour': send('favour', { works: D.dev[0] }); return true;
    case 'nofavour': send('favour', { works: null }); return true;
    case 'liquidate': send('liquidate', { at: D.at }); return true;
    case 'undo': case 'done': send(g); return true;
    case 'house': ctx.send({ t: 'house', house: st.room.picks?.[st.me] === k ? null : k }); return true;
    case 'bots': ctx.send({ t: 'settings', settings: { robots: clamp(st.room.settings.robots + Number(t.dataset.d), 0, 4 - st.players.length) } }); return true;
    case 'takeover': { const p = row(t.dataset.p); if (confirm(`Run ${R.HOUSES[p.house][0]} for the rest of the game?`)) ctx.send({ t: 'takeover', seat: p.id }); return true; }
    case 'claim': ctx.send({ t: 'claim', seat: st.room.save?.claims[t.dataset.p] === st.me ? null : t.dataset.p }); return true;
    case 'dropsave': ctx.send({ t: 'dropsave' }); return true;
    case 'load': $('#so-file').click(); return true;
    case 'save': ctx.send({ t: 'save' }); return true;
    case 'back': ctx.send({ t: 'back' }); return true;
    case 'auto': storage.set('felt.soot.auto', t.checked); return true;
    case 'reset-scores': if (confirm('Reset everyone\'s wins to zero?')) ctx.send({ t: 'reset' }); return true;
    default: return false;
  }
  repaint();
  return true;
}

export function onKey(e) {
  const st = D?.st;
  const m = st && live(st);
  if (!m || e.metaKey || e.ctrlKey || e.altKey) return false;
  const k = e.key.toLowerCase();
  if (k === 'escape') {
    if (D.mode || D.look || D.peek) { Object.assign(D, fresh(), { peek: null }); repaint(); return true; }
    return false;
  }
  if (k === 'enter') { const b = $('#so-tray .btn.primary:not(:disabled)'); if (b && !b.closest('.hidden')) { b.click(); return true; } return false; }
  if (/^[1-8]$/.test(k) && m.hand?.[k - 1]) { tapCard(k - 1); repaint(); return true; }
  const l = st.legal;
  if (!l) return false;
  if (k === 'u' && l.undo) { send('undo'); return true; }
  if (k === 'e' && l.kind === 'act' && !l.left) { send('done'); return true; }
  const act = ACTS.find((a) => a[2].toLowerCase() === k);
  if (act && l.kind === 'act' && l.left) { setMode(act[0]); repaint(); return true; }
  return false;
}

export function tick(now) {
  const st = D?.st;
  const el = $('#so-timer');
  if (!st || !el) return;
  const m = live(st);
  const p = m?.turn && row(m.turn);
  const on = m?.deadline && st.room.status === 'playing' && !st.room.paused && p && !p.bot && !p.gone;
  const left = on ? Math.max(0, Math.ceil((m.deadline - now) / 1000)) : null;
  el.textContent = st.room.paused ? 'Paused' : st.room.idle ? 'Frozen' : left != null ? (left >= 60 ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : `${left}s`) : '';
  el.classList.toggle('hurry', left != null && left <= 15 && !!st.legal);
}

// ===================================================================== layout
export function layout(quiet = false) {
  if (!D) return;
  const wrap = $('#so-wrap');
  const [W, H] = [wrap.clientWidth, wrap.clientHeight];
  if (!W || !H) return;
  const mode = !D.st || !live() ? 'tabs' : W >= 900 && H >= 430 ? 'all' : 'tabs';
  D.mode_ = mode;
  if (wrap.dataset.mode !== mode) wrap.dataset.mode = mode;
  D.lens.layout();
  if (!quiet) syncFx();
}

// ===================================================================== saves
function downloadSave(file, name) {
  try {
    const url = URL.createObjectURL(new Blob([JSON.stringify(file)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = name || 'soot-save.json';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    ctx.toast('Saved. Load the file in any Soot lobby to carry on', 'ok');
  } catch { ctx.toast('Couldn\'t save the file on this device', 'err'); }
}

async function onFile(input) {
  const file = input.files?.[0];
  input.value = '';
  if (!file || !D) return;
  const bad = () => ctx?.toast('That isn\'t a Soot save file', 'err');
  if (file.size > 1e6) { bad(); return; }
  let bytes;
  let gz = false;
  try {
    const text = await file.text();
    if (JSON.parse(text)?.format !== 'felt-soot-save') { bad(); return; }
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
    const now = m ? `<h3>If the age ended now</h3><table><thead><tr><th></th><th>So far</th><th>On the board</th><th></th></tr></thead><tbody>${[...m.players].sort((a, b) => b.points + b.now - a.points - a.now).map((p) => `<tr><td><i class="so-dot" style="${tint(p.house)}"></i>${esc(who(p.id))}</td><td>${p.points}</td><td>${p.now}</td><td><b>${p.points + p.now}</b></td></tr>`).join('')}</tbody></table>` : '';
    const sign = (i, t) => `<dt>${i}</dt><dd>${t}</dd>`;
    const table = Object.entries(R.TILES).map(([k, rows]) => `<h4>${I[k]}${workName(k)}</h4><table class="tiles"><thead><tr><th></th><th>have</th><th>cost</th><th>${TRADES.includes(k) ? 'beer' : 'holds'}</th><th>${I.star}</th><th>${I.income}</th><th>${I.link}</th></tr></thead><tbody>${rows.map((t, i) => `<tr><td>${ROMAN[i]}${t.era ? `<small>${t.era === 'c' ? 'canals only' : 'railways only'}</small>` : ''}${t.skip ? '' : I.noskip}</td><td>${t.n}</td><td>${cost(t)}</td><td>${TRADES.includes(k) ? t.beer : t.holds}</td><td>${t.points}</td><td>+${t.income}</td><td>${t.link}</td></tr>`).join('')}</tbody></table>`).join('');
    return `<div class="so-guide">${now}
      <h3>Your turn</h3><p>Take <b>two actions</b>. Each one costs a card from your hand (in the very first round, you get just one). Then draw back up to ${R.HAND}.</p>
      <ul><li><b>Build.</b> A town's card builds anything there's room for in that town. A works card builds that works anywhere in your network. Always your lowest level first.</li><li><b>Canal or railway.</b> Join two places up, next to your network. Canals are £${R.CANAL}. Railways are £${R.RAIL} and 1 coal, or £${R.RAIL_PAIR}, 2 coal and 1 beer for two.</li><li><b>Sell.</b> Send what your mills, toolworks and glassworks have made to a market that wants it. It usually takes a beer. Sell as much as you like on one card.</li><li><b>Develop.</b> Give up one or two of your lowest works, for 1 iron each, to reach better ones.</li><li><b>Borrow</b> £${R.LOAN}, and lose £${R.LOAN_COST} of income every round.</li><li><b>Scout.</b> Three cards for two wild ones.</li></ul>
      <h3>Coal, iron and beer</h3><ul><li><b>Coal</b> has to be joined up to whatever burns it. It comes from the nearest colliery that has some, whoever owns it, for nothing. If there is none, you buy it, as long as a market is joined up.</li><li><b>Iron</b> comes from any ironworks anywhere, or from the market.</li><li><b>Beer</b> comes from your own breweries anywhere, from other people's if they're joined up, or from the buyers when you sell to them. Theirs comes with something extra.</li></ul>
      <p>When a colliery, ironworks or brewery is empty, or goods are sold, that works is <b>finished</b>: its owner's income goes up, and it will score.</p>
      <h3>Rounds and ages</h3><p>Whoever <b>spent least</b> goes first next round, and everybody collects their income. When the cards run out the age ends. Each link scores for the finished works at both ends of it, and each finished works scores its points. Then the canals are filled in, level I works come down, and you do it all again with railways.</p>
      <p>In the canal age you can have only one works in each town.</p>
      <h3>What the pictures mean</h3><dl>${sign(I.coal, 'coal')}${sign(I.iron, 'iron')}${sign(I.beer, 'beer')}${sign(I.cloth, 'cloth, from mills')}${sign(I.tools, 'tools, from toolworks')}${sign(I.glass, 'glass, from glassworks')}${sign(I.any, 'a buyer who takes anything')}${sign(I.star, 'points')}${sign(I.income, 'income')}${sign(I.link, 'points for each link beside it')}${sign(I.noskip, 'can\'t be skipped by developing')}</dl>
      <h3>Every works</h3>${table}
      <p class="hint">Keys: 1 to 8 pick a card, B build, L link, S sell, D develop, O borrow, C scout, P pass, Enter confirms, U takes something back, E ends your turn, Esc closes.</p></div>`;
  },
};
export function prefsHTML() {
  return `<label class="check"><input type="checkbox" data-g="auto" ${storage.get('felt.soot.auto', false) ? 'checked' : ''}> End my turn by itself after my last action</label>`;
}

export function playerRow(p, st) {
  const r = live(st)?.players.find((x) => x.id === p.id);
  return { status: [r ? `${R.HOUSES[r.house][0]}, ${plural(r.points + r.now, 'point')}` : p.spectating ? 'watching' : p.house ? R.HOUSES[p.house][0] : ''], nums: `<div class="zero">${winsText(p)}</div>` };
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
  const head = [['Links', I.link], ['Works', I.build], ['Buyers', I.sell], ['Debts', I.loan]];
  const rows = m.table.map((r, i) => {
    const p = row(r.id, st);
    return `<tr class="${r.id === m.winner ? 'first' : ''}"><td><i class="so-dot" style="${tint(p.house)}"></i>${m.winner ? `${i + 1}. ` : ''}${esc(who(r.id))}${r.id === st.me ? ' <small class="me">(you)</small>' : ''}</td>${['links', 'works', 'buyers', 'debts'].map((k) => `<td>${r[k]}</td>`).join('')}<td>${pounds(r.income)}</td><td><b>${r.points}</b></td></tr>`;
  }).join('');
  const win = m.winner && row(m.winner, st);
  return {
    key: `${st.room.code}-soot-${st.room.game_no}`,
    html: `${win ? `<div class="so-crown" style="${tint(win.house)}">${face(win.house)}</div>` : ''}<h2>${m.winner ? (m.winner === st.me ? 'The valley is yours' : `${esc(who(m.winner))} owns the valley`) : 'The works fall silent'}</h2>
      <p class="sub">${win ? `${esc(R.HOUSES[win.house][0])}, with ${plural(m.table[0].points, 'point')}` : 'Nobody gets the win'}</p>
      <div class="so-scroll"><table class="standings"><thead><tr><th>House</th>${head.map(([t, i]) => `<th title="${t}"><i aria-hidden="true">${i}</i><span>${t}</span></th>`).join('')}<th title="Income, which settles ties"><i aria-hidden="true">${I.income}</i><span>Income</span></th><th>Total</th></tr></thead><tbody>${rows}</tbody></table></div>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  const p = live(st) && st.room.status === 'playing' && mine(st);
  return p && !p.gone ? 'Leave the game? A robot takes over your house. If you come back, you can take over from it.' : 'Leave the room?';
}
