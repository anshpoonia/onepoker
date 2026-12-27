// Tycoon: roll, buy, build, bankrupt your friends. Classic rules by default: whole properties,
// full sets, mortgages. With company rules every property is 10 shares: rent is paid out to
// shareholders, states get a Chair (over half the shares), and anything can be auctioned.
import { $, esc, hue, initials, setHTML, dieHTML } from '../util.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { leanSquare, leanTable } from '../lens.js';
import { simple } from '../look.js';
import { matchHostButtons, plural } from '../match.js';

const COLORS = ['#cf7068', '#7ba3c4', '#8ab07f', '#dcb65f', '#a78abf', '#d3925d', '#69aba2', '#cb8aa0'];
const ICON = { go: '💵', card: '❔', metro: '🚉', utility: '⚡', exchange: '📈', audit: '🔍', market: '🛍️', tax: '🧾', busted: '🚨' };
const UTIL_ICON = { 'Power Grid': '⚡', 'Jal Board': '🚰' };
const CARD_ICON = { headline: '📰', fortune: '🔮' };
const $m = (n) => `${n < 0 ? '-' : ''}₹${Math.abs(Number(n || 0)).toLocaleString('en-IN')}`;

export const meta = {
  id: 'tycoon',
  wide: true, // the board wants the room
  title: 'Tycoon',
  icon: '🏙️',
  blurb: 'India edition: roll the dice, buy Mumbai, Bengaluru and Kolkata, collect whole states, build, mortgage, trade, and bankrupt your friends. Classic rules, or turn every city into a company with shares.',
  players: '2–8 players',
  minPlayers: 2,
  startLabel: 'Open the city',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Changes apply from the next game (the turn timer right away).',
  fields: [
    { key: 'rules', label: 'Rules', type: 'select', def: 0, options: [[0, 'Classic'], [1, 'Company shares']] },
    { key: 'rounds', label: 'Game length', type: 'select', def: 0, options: [[0, 'Until one tycoon is left'], [15, '15 rounds (≈45 min)'], [20, '20 rounds'], [30, '30 rounds (≈1½ h)'], [45, '45 rounds'], [60, '60 rounds']] },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 60, options: [[30, '30 sec'], [60, '1 min'], [90, '90 sec'], [120, '2 min'], [0, 'No limit']] },
    { key: 'start_cash', label: 'Starting cash', type: 'select', def: 1500, more: true, options: [[1000, '₹1,000'], [1500, '₹1,500'], [2000, '₹2,000'], [3000, '₹3,000']] },
  ],
  validate() { return null; },
};

const ROOT_HTML = `
  <div class="ty-wrap" id="ty-wrap">
    <div class="ty-boardbox" id="ty-boardbox"><div class="ty-board" id="ty-board"></div></div>
    <aside class="ty-side" id="ty-side">
      <div class="ty-players" id="ty-players"></div>
      <nav class="ty-tabs" id="ty-tabs"></nav>
      <div class="ty-pane" id="ty-pane"></div>
    </aside>
    <div class="ty-overlay hidden" id="ty-overlay"></div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner ty-dock">
    <div class="dock-status" id="ty-status"></div>
    <div class="ty-bid hidden" id="ty-bid"></div>
    <div class="actions" id="ty-actions"></div>
  </div>`;

const PILLS_HTML = '<span class="pill" id="ty-pill"></span><span class="pill subtle" id="ty-pill2"></span>';

let ctx = null;
let D = null;

function fresh() {
  return {
    st: null, tab: 'portfolio', sel: null, trade: null, built: false, bidFor: null,
    dice: null, card: null, cardShow: null, auctionSeen: null, flash: null, lastPos: {}, k: {},
  };
}

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = ROOT_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#ty-boardbox'), 'tycoon', { watch: true, dice: '.ty-dice .die', tokens: '.ty-cell .tok', track: '#ty-c', laps: 40 });
  c.root.querySelector('.ty-wrap').addEventListener('scroll', () => syncFx(), { passive: true }); // on a phone the page scrolls, and the board with it
  $('#ty-overlay').addEventListener('input', onOverlayInput);
  $('#ty-overlay').addEventListener('click', (e) => { if (e.target.id === 'ty-overlay') closeOverlay(); });
}

export function unmount() {
  D?.fx.close();
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  return document.querySelector(`.ty-prow[data-id="${pid}"] .ty-chip`);
}

export function title(st) {
  const l = st.legal;
  if (!l) return null;
  return l.kind === 'bid' ? '● Auction!' : '● Your turn';
}

// ===================================================================== helpers
function live(st) {
  return st.match && st.room.status !== 'lobby' ? st.match : null;
}
function nm(pid) {
  return pid === 'bank' ? 'Bank' : ctx.nameOf(pid, D.st);
}
function colorOf(pid) {
  const m = D.st?.match;
  if (pid === 'bank') return '#7a7069';
  const i = m ? m.order.indexOf(pid) : D.st.players.findIndex((p) => p.id === pid);
  return COLORS[(i < 0 ? 0 : i) % COLORS.length];
}
function board() {
  return D.st.match?.board || D.st.room.board;
}
function space(i) {
  return board().spaces[i];
}
function prop(i) {
  return D.st.match.props[String(i)] || null;
}
function me(st = D.st) {
  return st.match?.players.find((p) => p.id === st.me);
}
function myTurn(st = D.st) {
  const l = st.legal;
  return !!l && l.kind === 'turn';
}
function held(pid, i) {
  return prop(i)?.shares[pid] || 0;
}
/** Whole properties, full sets and mortgages, or ten shares each? */
function classic(st = D.st) {
  return st.match ? !!st.match.classic : !st.room.settings.rules;
}
function ownerOf(i) {
  const pr = prop(i);
  return pr ? Object.keys(pr.shares)[0] : null;
}
function groupLots(g) {
  return board().spaces.map((s, i) => (s.g === g ? i : -1)).filter((i) => i >= 0);
}
function cellPos(i) {
  if (i <= 10) return [0, i];
  if (i <= 20) return [i - 10, 10];
  if (i <= 30) return [10, 10 - (i - 20)];
  return [10 - (i - 30), 0];
}
function sideOf(i) {
  if (i % 10 === 0) return 'corner';
  if (i < 10) return 'top';
  if (i < 20) return 'right';
  if (i < 30) return 'bottom';
  return 'left';
}
function shareBar(pr, big = false) {
  if (!pr) return '';
  const entries = Object.entries(pr.shares).sort((a, b) => (a[0] === 'bank') - (b[0] === 'bank') || b[1] - a[1]);
  return `<div class="ty-bar${big ? ' big' : ''}">${entries.map(([h, n]) => `<i style="flex:${n};--c:${colorOf(h)}" title="${esc(nm(h))}: ${n}/10"></i>`).join('')}</div>`;
}
function pending(st) {
  const m = st.match;
  return m && m.pending_buy != null ? m.pending_buy : null;
}

// ===================================================================== state & events
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  if (!m) return;
  const pm = prev?.game === 'tycoon' ? prev.match : null;
  if (pm) {
    if (m.dice_n !== pm.dice_n) { sfx.rattle(); D.dice = Date.now(); }
    if (m.card && (!pm.card || m.card.n !== pm.card.n)) { sfx.card(); D.cardShow = m.card.n; }
    if (m.auction && (!pm.auction || pm.auction.id !== m.auction.id)) { sfx.slam(); }
    if (m.auction && pm.auction && m.auction.id === pm.auction.id && JSON.stringify(m.auction.high) !== JSON.stringify(pm.auction.high)) sfx.tally();
    if (m.last_auction && (!pm.last_auction || pm.last_auction.id !== m.last_auction.id)) {
      (m.last_auction.winner === st.me ? sfx.gain : sfx.chip)();
      D.flash = { at: Date.now(), result: m.last_auction };
    }
    const mine = me(st);
    const before = pm.players.find((p) => p.id === st.me);
    if (mine && before && mine.cash > before.cash + 5 && m.turn !== st.me) sfx.chip();
    if (m.phase === 'over' && pm.phase !== 'over') (m.winners.includes(st.me) ? sfx.win : sfx.lose)();
    if (st.legal?.kind === 'turn' && !(prev.legal?.kind === 'turn')) ctx.yourTurn();
  } else {
    D.cardShow = m.card?.n ?? null;
  }
  for (const p of m.players) {
    if (D.lastPos[p.id] !== undefined && D.lastPos[p.id] !== p.pos) D.landed = { i: p.pos, at: Date.now() };
    D.lastPos[p.id] = p.pos;
  }
}

export function onEvent(e) {
  if (!D) return;
  if (e.type === 'offer') {
    sfx.turn();
    ctx.toast(`📨 New offer from ${nm(e.from)} — see Deals`, 'ok');
    D.tab = 'deals';
  }
}

export function onError() {}

function send(t, extra = {}) {
  ctx.send({ t, ...extra });
}

// ===================================================================== render
export function render(st) {
  D.st = st;
  const m = live(st);
  renderPills(st);
  if (!D.built) buildBoard();
  renderBoard(st);
  renderCenter(st);
  syncFx();
  renderPlayers(st);
  renderTabs(st);
  renderPane(st);
  renderDock(st);
  renderOverlay(st);
  void m;
}

function renderPills(st) {
  const m = live(st);
  $('#ty-pill').textContent = m ? (m.rounds ? `Round ${m.round_no} of ${m.rounds}` : `Round ${m.round_no}`) : `${st.room.settings.rounds ? `${st.room.settings.rounds} rounds` : 'Last one standing'}`;
  const mine = m && me(st);
  $('#ty-pill2').textContent = mine ? `${$m(mine.cash)} · worth ${$m(mine.worth)}` : `${$m(st.room.settings.start_cash)} to start`;
}

// longest word in a space name, so long names shrink to fit their cell
const nameLen = (n) => Math.max(6, ...n.split(/\s+/).map((w) => w.length));

function buildBoard() {
  const el = $('#ty-board');
  let html = '';
  for (let i = 0; i < 40; i++) {
    const [r, c] = cellPos(i);
    html += `<div class="ty-cell s-${sideOf(i)}" id="ty-c${i}" data-g="cell" data-i="${i}" style="grid-row:${r + 1};grid-column:${c + 1}"></div>`;
  }
  html += '<div class="ty-center" id="ty-center"></div>';
  el.innerHTML = html;
  D.built = true;
}

function cellHTML(st, i) {
  const m = st.match;
  if (!m?.board) return '';
  const s = space(i);
  const pr = prop(i);
  const gcol = s.g != null ? board().groups[s.g].color : null;
  const icon = s.k === 'utility' ? (UTIL_ICON[s.n] || '⚡') : s.k === 'card' ? CARD_ICON[s.d] : ICON[s.k] || '';
  const sub = pr ? (pr.mortgaged ? '<span class="cp mort">mortgaged</span>' : shareBar(pr)) : s.p ? `<span class="cp">${$m(s.p)}</span>` : '';
  const lvl = pr && pr.level ? `<span class="lvl">${pr.level === 5 ? '🏙️' : '🏠'.repeat(pr.level)}</span>` : '';
  const toks = m.players.filter((p) => p.pos === i && !p.bankrupt).map((p) => `<span class="tok${p.id === m.turn ? ' on' : ''}${p.audit && i === board().audit ? ' held' : ''}" data-fx="tok:${esc(p.id)}" data-i="${i}" style="--c:${colorOf(p.id)}" title="${esc(nm(p.id))}">${esc(initials(nm(p.id))[0])}</span>`).join('');
  const band = gcol ? `<div class="band" style="--gc:${gcol}"></div>` : '';
  const chair = s.g != null && m.chairs[String(s.g)] ? `<span class="crown" title="${m.classic ? `${esc(nm(m.chairs[String(s.g)]))} owns the whole state` : 'This state has a Chair'}">♛</span>` : '';
  return `${band}<div class="cin">${icon ? `<span class="ci">${icon}</span>` : ''}<span class="cn" style="--len:${nameLen(s.n)}">${esc(s.n)}</span>${chair}${lvl}${sub}</div><div class="toks">${toks}</div>`;
}

function renderBoard(st) {
  const m = live(st);
  for (let i = 0; i < 40; i++) {
    const el = $(`#ty-c${i}`);
    if (!el) continue;
    if (!m) {
      const B = st.room.board;
      const s = B?.spaces[i];
      const band = s && s.g != null ? `<div class="band" style="--gc:${B.groups[s.g].color}"></div>` : '';
      const icon = s ? (s.k === 'utility' ? (UTIL_ICON[s.n] || '⚡') : s.k === 'card' ? CARD_ICON[s.d] : ICON[s.k] || '') : '';
      setHTML(el, s ? `${band}<div class="cin">${icon ? `<span class="ci">${icon}</span>` : ''}<span class="cn" style="--len:${nameLen(s.n)}">${esc(s.n)}</span>${s.p ? `<span class="cp">${$m(s.p)}</span>` : ''}</div>` : '');
      el.className = `ty-cell s-${sideOf(i)} lobby`;
      continue;
    }
    setHTML(el, cellHTML(st, i));
    const s = space(i);
    el.className = `ty-cell s-${sideOf(i)} k-${s.k}${D.sel === i ? ' sel' : ''}${m.pending_buy === i ? ' for-sale' : ''}${m.auction?.prop === i ? ' auctioned' : ''}${D.landed && D.landed.i === i && Date.now() - D.landed.at < 1500 ? ' landed' : ''}`;
  }
}

/** What the model city needs to know: the squares, and what has been built where, by whom. */
function syncFx() {
  if (!D?.fx || !D.st) return;
  const B = board();
  const m = live(D.st);
  if (!B?.spaces) return;
  const lots = {};
  if (m) for (const [i, pr] of Object.entries(m.props)) lots[i] = { level: pr.level, mort: !!pr.mortgaged, own: Object.entries(pr.shares).filter(([h, n]) => h !== 'bank' && n).sort((a, b) => b[1] - a[1]).map(([h]) => colorOf(h)) };
  D.fx.sync({ spaces: B.spaces.map((s) => ({ k: s.k, d: s.d, g: s.g != null ? B.groups[s.g].color : null })), lots });
}

function renderCenter(st) {
  const m = live(st);
  const el = $('#ty-center');
  let html = '';
  if (!m) {
    html = `<div class="ty-logo">Tycoon <span>India</span></div>${ctx.lobbyBox(st)}
      <ul class="ty-how">${classic(st) ? `
        <li><b>Buy what you land on</b>, or pass and let everyone bid for it.</li>
        <li><b>Own every city in a state</b> and its rent doubles. Then build, evenly, up to a tower.</li>
        <li><b>Short of cash?</b> Sell buildings, mortgage, or make a deal. The last tycoon standing wins.</li>` : `
        <li><b>Every property is 10 shares.</b> Rent is paid out to everyone who holds them.</li>
        <li><b>Own over half a state's shares</b> and you're its Chair — only the Chair builds.</li>
        <li><b>Pass on a property</b> and it goes to auction — open or blind, your call. Float your own shares any time on your turn.</li>`}
      </ul>`;
  } else {
    const turnName = nm(m.turn);
    const dice = `<div class="ty-dice${D.dice && Date.now() - D.dice < 700 ? ' rolling' : ''}">${m.dice.map((d, i) => dieHTML(d).replace('<span ', `<span data-fx="die${i}:${m.dice_n}" `)).join('')}</div>`;
    let body = '';
    if (m.auction) body = auctionHTML(st);
    else if (m.phase === 'over') {
      const w = m.winners;
      body = `<div class="ty-big">${w.length ? `🏆 ${esc(w.map(nm).join(' & '))}${w.length > 1 ? ' tie!' : ' wins!'}` : 'Game over'}</div>
        ${ctx.isHost(st) ? '<button class="btn primary small" data-act="start">Play again</button>' : ''}`;
    } else {
      const flash = D.flash && Date.now() - D.flash.at < 5000 ? D.flash.result : null;
      if (flash) body += resultHTML(flash);
      if (m.card && D.cardShow === m.card.n) {
        body += `<div class="ty-card d-${m.card.deck}"><div class="ck">${CARD_ICON[m.card.deck]} ${(board().decks || {})[m.card.deck] || ''} · ${esc(nm(m.card.pid))}</div><div class="ct">${esc(m.card.text)}</div></div>`;
      }
      if (m.phase === 'buy' && m.pending_buy != null) {
        const s = space(m.pending_buy);
        body += `<div class="ty-offer"><b>${esc(turnName)}</b> landed on <b>${esc(s.n)}</b> — buy for ${$m(s.p)} or send it to auction?</div>`;
      } else if (m.phase === 'debt' && m.debt) {
        body += `<div class="ty-offer warn"><b>${esc(turnName)}</b> owes ${$m(m.debt.amount)} for ${esc(m.debt.reason)}</div>`;
      }
    }
    const turnLine = m.phase === 'over' || m.auction ? '' : `<div class="ty-turn"><span class="tok" style="--c:${colorOf(m.turn)}"></span><span>${m.turn === st.me ? '<b>Your turn</b>' : `<b>${esc(turnName)}</b>'s turn`}${m.again ? ' · rolled doubles' : ''}</span><span class="timer-text" id="ty-timer"></span></div>`;
    html = `<div class="ty-logo">Tycoon <span>India</span></div>${turnLine}${dice}<div class="ty-feed">${body}</div>`;
  }
  setHTML(el, html);
  ctx.tick();
}

function auctionHTML(st) {
  const m = st.match;
  const a = m.auction;
  const s = space(a.prop);
  const whole = a.seller == null && a.shares === 10;
  const what = whole ? s.n : `${a.shares} share${a.shares > 1 ? 's' : ''} of ${s.n}`;
  const by = a.seller ? `${nm(a.seller)} is selling` : m.estate ? `The bank is selling, ${m.estate} more to come` : 'The bank is selling';
  const worth = s.sp * a.shares;
  let state = '';
  if (a.mode === 'open') {
    state = a.high ? `<div class="ty-high"><span class="tok" style="--c:${colorOf(a.high.pid)}"></span><b>${esc(nm(a.high.pid))}</b> ${$m(a.high.amount)}</div>` : '<div class="ty-high zero">No bids yet</div>';
    if (a.out.length) state += `<div class="ty-sub">Out: ${a.out.map((p) => esc(nm(p))).join(', ')}</div>`;
  } else {
    state = `<div class="ty-high">🔒 ${a.submitted.length} of ${a.eligible.length} sealed bids in</div>${a.mine != null ? `<div class="ty-sub">Your sealed bid: <b>${$m(a.mine)}</b></div>` : ''}`;
  }
  return `<div class="ty-auction m-${a.mode}">
    <div class="ak">${a.mode === 'open' ? '🔨 Open auction' : '🔒 Blind auction'} · ${esc(by)}</div>
    <div class="aw" style="--gc:${s.g != null ? board().groups[s.g].color : '#7a7069'}">${esc(what)}</div>
    <div class="ty-sub">${m.classic ? 'List price' : 'Face value'} ${$m(m.classic ? s.p : worth)}${prop(a.prop) ? ` · ${shareBar(prop(a.prop))}` : ''}</div>
    ${state}<div class="ty-clock" id="ty-aclock"></div></div>`;
}

function resultHTML(r) {
  const s = space(r.prop);
  const what = r.seller == null && r.shares === 10 ? s.n : `${r.shares} share${r.shares > 1 ? 's' : ''} of ${s.n}`;
  const bids = r.bids ? Object.entries(r.bids).filter(([, b]) => b > 0).sort((a, b) => b[1] - a[1]).map(([p, b]) => `${esc(nm(p))} ${$m(b)}`).join(' · ') : '';
  return `<div class="ty-result">${r.winner ? `🔨 <b>${esc(nm(r.winner))}</b> wins ${esc(what)} for ${$m(r.price)}` : `🔨 No bids for ${esc(what)}`}${bids ? `<div class="ty-sub">Sealed bids: ${bids}</div>` : ''}</div>`;
}

// ----------------------------------------------------------------- side panel
function renderPlayers(st) {
  const m = live(st);
  const list = m ? m.players : st.players.map((p) => ({ id: p.id, cash: st.room.settings.start_cash, worth: st.room.settings.start_cash }));
  setHTML($('#ty-players'), list.map((p) => {
    const pl = st.players.find((x) => x.id === p.id);
    const turn = m && m.turn === p.id && m.phase !== 'over';
    const tags = [p.audit ? '<span title="Under Audit">🔍</span>' : '', p.passes ? `<span title="Audit passes">🎫${p.passes > 1 ? p.passes : ''}</span>` : '', pl && !pl.connected ? '📵' : ''].join('');
    return `<div class="ty-prow${turn ? ' turn' : ''}${p.bankrupt ? ' out' : ''}${p.id === st.me ? ' me' : ''}" data-id="${p.id}">
      <span class="ty-chip" style="--c:${colorOf(p.id)}">${esc(initials(nm(p.id)))}</span>
      <span class="pn">${esc(nm(p.id))}${pl?.host ? ' <small>👑</small>' : ''} ${tags}</span>
      <span class="pc">${p.bankrupt ? '<span class="neg">bankrupt</span>' : $m(p.cash)}</span>
      <span class="pw" title="Net worth: cash + the value of what they own">${m && !p.bankrupt ? `≈ ${$m(p.worth)}` : ''}</span>
      ${m && p.id !== st.me && !p.bankrupt && !me(st)?.bankrupt && me(st) && m.phase !== 'over' ? `<button class="ty-deal" data-g="deal" data-to="${p.id}" title="Make ${esc(nm(p.id))} an offer">🤝</button>` : '<span></span>'}
    </div>`;
  }).join(''));
}

function renderTabs(st) {
  const m = live(st);
  if (!m) { setHTML($('#ty-tabs'), ''); return; }
  const incoming = m.trades.filter((t) => t.to === st.me).length;
  const bank = Object.values(m.props).filter((pr) => pr.shares.bank).length;
  const tabs = [['portfolio', m.classic ? 'Properties' : 'Portfolio'], ['market', m.classic ? 'Bank' : `Bank market${bank ? ` · ${bank}` : ''}`], ['deals', `Deals${incoming ? ` <b class="dot">${incoming}</b>` : ''}`]];
  setHTML($('#ty-tabs'), tabs.map(([k, t]) => `<button class="${D.tab === k ? 'on' : ''}" data-g="tab" data-k="${k}">${t}</button>`).join(''));
}

function renderPane(st) {
  const m = live(st);
  const el = $('#ty-pane');
  if (!m) {
    setHTML(el, '<div class="ty-empty">Your portfolio shows up here once the game starts.</div>');
    return;
  }
  if (D.tab === 'market') setHTML(el, marketHTML(st));
  else if (D.tab === 'deals') setHTML(el, dealsHTML(st));
  else setHTML(el, portfolioHTML(st));
}

function propLine(st, i, extra = '') {
  const s = space(i);
  const pr = prop(i);
  const gcol = s.g != null ? board().groups[s.g].color : '#7a7069';
  const chair = s.g != null ? st.match.chairs[String(s.g)] : null;
  const tag = st.match.classic ? 'whole state' : '♛ Chair';
  return `<div class="ty-line${pr?.mortgaged ? ' mort' : ''}" data-g="cell" data-i="${i}">
    <span class="sw" style="--gc:${gcol}"></span>
    <span class="ln">${esc(s.n)}${pr?.level ? ` <small>${pr.level === 5 ? '🏙️' : `🏠${pr.level}`}</small>` : ''}${chair === st.me ? ` <small class="chairtag">${tag}</small>` : ''}</span>
    ${extra}</div>`;
}

function portfolioHTML(st) {
  const m = st.match;
  const mine = Object.keys(m.props).map(Number).filter((i) => held(st.me, i)).sort((a, b) => a - b);
  if (!mine.length) return `<div class="ty-empty">You don't own any${m.classic ? 'thing' : ' shares'} yet. Land on something and buy it, or win it at auction.</div>`;
  if (m.classic) {
    const whole = Object.entries(m.chairs).filter(([, c]) => c === st.me).map(([g]) => board().groups[g].name);
    const lines = mine.map((i) => propLine(st, i, `<span class="lh">${prop(i).mortgaged ? 'mortgaged' : prop(i).rent != null ? `rent ${$m(prop(i).rent)}` : 'rent × dice'}</span><span class="lval">${$m(space(i).p)}</span>`)).join('');
    return `<div class="ty-note">${whole.length ? `You own all of <b>${whole.map(esc).join(', ')}</b>. Tap a city there to build.` : 'Own every city in a state to double its rent and build there.'}</div>
      <div class="ty-lines">${lines}</div><div class="ty-note zero">Tap a property to build, sell or mortgage.</div>`;
  }
  const rows = mine.map((i) => {
    const s = space(i);
    const n = held(st.me, i);
    const pr = prop(i);
    const val = Math.floor((s.p + (s.b || 0) * (pr.level || 0)) * n / 10);
    return propLine(st, i, `<span class="lh">${n}/10</span><span class="lval">${$m(val)}</span>`);
  }).join('');
  const chairs = Object.entries(m.chairs).filter(([, c]) => c === st.me).map(([g]) => board().groups[g].name);
  return `${chairs.length ? `<div class="ty-note">♛ You chair <b>${chairs.map(esc).join(', ')}</b> — tap a city there to build.</div>` : '<div class="ty-note">Hold over half of a state\'s shares to become its Chair and build.</div>'}
    <div class="ty-lines">${rows}</div><div class="ty-note zero">Tap a property for details, building, selling and floating shares.</div>`;
}

function bankHTML(st) {
  const m = st.match;
  const free = board().spaces.map((s, i) => i).filter((i) => space(i).p && !prop(i));
  return `<div class="ty-note"><b>${m.stock[0]}</b> of 32 houses and <b>${m.stock[1]}</b> of 12 towers left. When they're gone, nobody can build until somebody sells.</div>
    <div class="ty-note zero">${free.length ? `Still for sale: ${free.length} propert${free.length === 1 ? 'y' : 'ies'}` : 'Every property has an owner.'}</div>
    <div class="ty-lines">${free.map((i) => propLine(st, i, `<span></span><span class="lval">${$m(space(i).p)}</span>`)).join('')}</div>`;
}

function marketHTML(st) {
  const m = st.match;
  if (m.classic) return bankHTML(st);
  const avail = Object.keys(m.props).map(Number).filter((i) => prop(i).shares.bank).sort((a, b) => a - b);
  const canBuy = myTurn(st) && (m.phase === 'roll' || m.phase === 'manage');
  const half = m.market && m.turn === st.me;
  if (!avail.length) return '<div class="ty-empty">The bank holds no shares right now. When someone sells shares to the bank (or goes bankrupt), they show up here for anyone to buy.</div>';
  const rows = avail.map((i) => {
    const s = space(i);
    const each = half ? Math.ceil(s.sp / 2) : s.sp;
    const n = prop(i).shares.bank;
    const btn = canBuy ? `<button class="btn small" data-g="buybank" data-i="${i}" data-n="1" ${me(st).cash < each ? 'disabled' : ''}>Buy 1 · ${$m(each)}</button>${n > 1 ? `<button class="btn small ghost" data-g="buybank" data-i="${i}" data-n="${n}" ${me(st).cash < each * n ? 'disabled' : ''}>All ${n}</button>` : ''}` : '';
    return propLine(st, i, `<span class="lh">${n} for sale</span><span class="lb">${btn}</span>`);
  }).join('');
  return `<div class="ty-note">${half ? '🛍️ <b>Sunday Bazaar:</b> bank shares are half price for you this turn.' : 'Shares the bank holds — buy them on your turn at face value (half price after landing on Sunday Bazaar).'}</div><div class="ty-lines">${rows}</div>`;
}

function sideText(side) {
  const bits = [];
  for (const [k, n] of Object.entries(side.shares || {})) bits.push(`${n === 10 ? '' : `${n}/10 of `}${esc(space(Number(k)).n)}`);
  if (side.passes) bits.push(`${side.passes} Audit pass${side.passes > 1 ? 'es' : ''}`);
  if (side.cash) bits.push($m(side.cash));
  return bits.join(' + ') || 'nothing';
}

function dealsHTML(st) {
  const m = st.match;
  const inc = m.trades.filter((t) => t.to === st.me);
  const out = m.trades.filter((t) => t.from === st.me);
  const card = (t, incoming) => `<div class="ty-deal-card${incoming ? ' in' : ''}">
    <div class="dh">${incoming ? `<b>${esc(nm(t.from))}</b> offers you` : `You offered <b>${esc(nm(t.to))}</b>`}</div>
    <div class="dr"><span class="zero">${incoming ? 'You get' : 'You give'}</span> ${sideText(t.give)}</div>
    <div class="dr"><span class="zero">${incoming ? 'You give' : 'You get'}</span> ${sideText(t.get)}</div>
    <div class="da">${incoming ? `<button class="btn small primary" data-g="accept" data-id="${t.id}" ${m.auction ? 'disabled' : ''}>Accept</button><button class="btn small" data-g="counter" data-id="${t.id}">Counter</button><button class="btn small ghost" data-g="reject" data-id="${t.id}">Decline</button>` : `<button class="btn small ghost" data-g="withdraw" data-id="${t.id}">Withdraw</button>`}</div></div>`;
  const others = m.players.filter((p) => p.id !== st.me && !p.bankrupt);
  return `<div class="ty-newdeal">${others.map((p) => `<button class="btn small" data-g="deal" data-to="${p.id}"><span class="tok" style="--c:${colorOf(p.id)}"></span>Deal with ${esc(nm(p.id))}</button>`).join('')}</div>
    ${inc.length ? inc.map((t) => card(t, true)).join('') : ''}${out.length ? out.map((t) => card(t, false)).join('') : ''}
    ${!inc.length && !out.length ? `<div class="ty-empty">No offers on the table. Trade ${m.classic ? 'properties' : 'shares, whole properties'}, cash and Audit passes any time, even off your turn.</div>` : ''}`;
}

// ----------------------------------------------------------------- dock
function renderDock(st) {
  const m = live(st);
  const status = $('#ty-status');
  const actions = $('#ty-actions');
  const bid = $('#ty-bid');
  const l = st.legal;
  let bits = '';
  let btns = '';
  if (!m) {
    bits = ctx.isHost(st) ? '<span>Everyone in? Open the city.</span>' : '<span>Waiting for the host to start</span>';
    if (ctx.isHost(st)) btns = `<button class="btn primary" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Open the city</button>`;
  } else if (m.auction) {
    const a = m.auction;
    if (l?.kind === 'bid') {
      renderBid(st);
      bits = a.mode === 'open' ? '<span><b>Open auction</b> — bid or fold</span>' : '<span><b>Blind auction</b> — seal one bid; highest wins, ties drawn at random</span>';
    } else {
      bits = `<span>${a.seller === st.me ? 'Your shares are on the block — watch the bids' : 'Auction in progress'}</span>`;
    }
  } else if (l?.kind === 'turn') {
    const p = me(st);
    const ph = m.phase;
    if (ph === 'roll') {
      if (p.audit) {
        bits = `<span>🔍 <b>Under Audit</b> (try ${p.tries + 1}/3) — roll doubles, pay ${$m(board().fine)}, or use a pass</span>`;
        btns = `<button class="btn primary" data-g="roll">Roll for doubles</button><button class="btn" data-g="fine" ${p.cash < board().fine ? 'disabled' : ''}>Pay ${$m(board().fine)}</button>${p.passes ? '<button class="btn" data-g="usepass">Use pass</button>' : ''}`;
      } else {
        bits = '<span><b>Your turn.</b> Build, trade or sell first — then roll</span>';
        btns = '<button class="btn primary" data-g="roll">🎲 Roll</button>';
      }
    } else if (ph === 'buy') {
      const s = space(m.pending_buy);
      bits = `<span><b>${esc(s.n)}</b> is for sale</span>`;
      btns = `<button class="btn primary" data-g="buy" ${p.cash < s.p ? 'disabled' : ''}>Buy ${$m(s.p)}</button>${m.classic ? '<button class="btn" data-g="decline" data-mode="open">🔨 Pass: auction it</button>' : '<button class="btn" data-g="decline" data-mode="open">🔨 Open auction</button><button class="btn" data-g="decline" data-mode="blind">🔒 Blind auction</button>'}`;
    } else if (ph === 'manage') {
      bits = m.again ? '<span><b>Doubles!</b> Roll again</span>' : '<span>Build, trade, sell — or end your turn</span>';
      btns = m.again ? '<button class="btn primary" data-g="roll">🎲 Roll again</button>' : '<button class="btn primary" data-g="endturn">End turn</button>';
    } else if (ph === 'debt') {
      const short = m.debt.amount - p.cash;
      bits = `<span class="neg">You owe <b>${$m(m.debt.amount)}</b>${short > 0 ? ` — ${$m(short)} short. ${m.classic ? 'Sell buildings, mortgage' : 'Sell or float shares, sell buildings'}, or make a deal` : ''}</span>`;
      btns = `<button class="btn primary" data-g="paydebt" ${short > 0 ? 'disabled' : ''}>Pay ${$m(m.debt.amount)}</button><button class="btn danger" data-g="bankrupt">Go bankrupt</button>`;
    }
    bits += '<span class="timer-text" id="ty-dtimer"></span>';
  } else if (m.phase === 'over') {
    bits = '<span>Game over</span>';
    if (ctx.isHost(st)) btns = '<button class="btn primary" data-act="start">Play again</button>';
  } else if (me(st)?.bankrupt) {
    bits = '<span>You\'re out — watch the tycoons fight it out</span>';
  } else if (!me(st)) {
    bits = '<span>You\'re watching this game</span>';
  } else {
    const what = { roll: 'is about to roll', buy: 'is deciding whether to buy', manage: 'is making moves', debt: 'is scrambling to pay a debt' }[m.phase] || '';
    bits = `<span><b>${esc(nm(m.turn))}</b> ${what}</span><span class="zero">· you can still make deals</span>`;
  }
  if (!(m?.auction && l?.kind === 'bid')) { bid.classList.add('hidden'); D.bidFor = null; }
  setHTML(status, bits);
  setHTML(actions, btns);
  ctx.tick();
}

function renderBid(st) {
  const a = st.match.auction;
  const box = $('#ty-bid');
  box.classList.remove('hidden');
  const cash = me(st).cash;
  if (D.bidFor !== a.id) {
    D.bidFor = a.id;
    const start = a.mode === 'open' ? (a.high ? a.high.amount + 10 : Math.max(1, st.match.classic ? 10 : Math.floor(space(a.prop).sp * a.shares / 2))) : '';
    box.innerHTML = a.mode === 'open'
      ? `<div class="ty-quick" id="ty-quick"></div><div class="ty-bidrow"><span class="cur">₹</span><input id="ty-bidin" type="number" inputmode="numeric" min="1" value="${start}"><button class="btn primary" data-g="bid">Bid</button><button class="btn ghost" data-g="fold">Fold</button></div>`
      : `<div class="ty-bidrow"><span class="cur">₹</span><input id="ty-bidin" type="number" inputmode="numeric" min="0" placeholder="Your sealed bid"><button class="btn primary" data-g="bid">Seal bid</button><button class="btn ghost" data-g="fold">Pass</button></div>`;
  }
  if (a.mode === 'open') {
    const base = a.high ? a.high.amount : 0;
    const leading = a.high?.pid === st.me;
    const q = [10, 50, 100].map((d) => base + d).filter((v) => v <= cash);
    setHTML($('#ty-quick'), leading ? '<span class="ok">You\'re the top bidder</span>' : q.map((v) => `<button class="btn small" data-g="quick" data-v="${v}">${$m(v)}</button>`).join('') + `<span class="zero">you have ${$m(cash)}</span>`);
  }
}

// ----------------------------------------------------------------- overlays: property & trade
function openProp(i) {
  D.sel = i;
  D.k[i] = D.k[i] || 1;
  D.overlay = 'prop';
  renderOverlay(D.st);
}

function closeOverlay() {
  D.overlay = null;
  D.sel = null;
  D.trade = null;
  const o = $('#ty-overlay');
  o.classList.add('hidden');
  o.innerHTML = '';
  o._html = null;
  if (D.st) renderBoard(D.st);
}

function renderOverlay(st) {
  const o = $('#ty-overlay');
  if (!D.overlay || !live(st)) { if (!o.classList.contains('hidden')) { o.classList.add('hidden'); o.innerHTML = ''; o._html = null; } return; }
  o.classList.remove('hidden');
  const typing = o.contains(document.activeElement) && document.activeElement.tagName === 'INPUT';
  if (typing) return; // don't redraw under someone's fingers; values live in D.trade
  if (D.overlay === 'prop') setHTML(o, `<div class="ty-sheet">${propDetailHTML(st, D.sel)}</div>`);
  else if (D.overlay === 'trade') setHTML(o, `<div class="ty-sheet wide">${tradeHTML(st)}</div>`);
}

function propDetailHTML(st, i) {
  const m = st.match;
  const s = space(i);
  const pr = prop(i);
  const B = board();
  const gcol = s.g != null ? B.groups[s.g].color : '#7a7069';
  const head = `<div class="ty-sh" style="--gc:${gcol}"><div><div class="k">${s.g != null ? esc(B.groups[s.g].name) : { metro: 'Railway station', utility: 'Utility' }[s.k] || ''}</div><div class="n">${esc(s.n)}</div></div><button class="icon-btn" data-g="close">✕</button></div>`;
  if (!s.p) {
    const what = {
      go: `Collect ${$m(B.salary)} every time you pass or land here.`,
      card: s.d === 'headline' ? 'Draw a Breaking News card: budgets, markets and the nation — money moves around the whole table.' : 'Draw a Kismat card: your own luck, good or bad.',
      exchange: m.classic ? `Dalal Street takes its cut: pay ${$m(B.brokerage)} brokerage.` : `Dalal Street pays a dividend: collect ${$m(2)} for every share you hold.`,
      tax: `GST Office: pay 10% of your cash (at least ${$m(20)}${m.classic ? `, at most ${$m(B.gst)}` : ''}).`,
      market: m.classic ? 'Sunday Bazaar: a day off. Nothing to pay, nothing to collect.' : 'Sunday Bazaar: bank-held shares are half price for you this turn.',
      audit: `Just visiting — unless you're under Audit. To leave: roll doubles, pay ${$m(B.fine)}, or use a pass. After three failed rolls you pay and go.`,
      busted: 'Income Tax Raid! Go straight to Audit (no salary).',
    }[s.k] || '';
    return `${head}<p class="ty-p">${what}</p>`;
  }
  // ownership
  let own = '<p class="ty-p">Nobody owns this yet. Land on it to buy it — or pass and it goes to auction.</p>';
  if (pr && m.classic) {
    const o = ownerOf(i);
    own = `<ul class="ty-holders"><li><span class="tok" style="--c:${colorOf(o)}"></span><span>${o === st.me ? 'Yours' : `Owned by <b>${esc(nm(o))}</b>`}${pr.mortgaged ? ' · mortgaged, so it collects no rent' : ''}</span></li></ul>`;
  } else if (pr) {
    const rows = Object.entries(pr.shares).sort((a, b) => b[1] - a[1]).map(([h, n]) => `<li><span class="tok" style="--c:${colorOf(h)}"></span><span>${esc(nm(h))}${h === pr.ctrl ? ' <small title="Controls this property">★</small>' : ''}</span><b>${n}/10</b><span class="zero">${n * 10}%</span></li>`).join('');
    own = `${shareBar(pr, true)}<ul class="ty-holders">${rows}</ul>`;
  }
  // rent
  let rent = '';
  if (s.k === 'lot') {
    const lvl = pr ? pr.level : -1;
    const chair = m.chairs[String(s.g)];
    const labels = ['Base rent', m.classic ? 'Whole state owned' : 'State has a Chair', '1 house', '2 houses', '3 houses', '4 houses', 'Tower'];
    const cur = pr ? (lvl > 0 ? lvl + 1 : chair ? 1 : 0) : -1;
    rent = `<table class="ty-rent">${s.r.map((v, k) => `<tr class="${k === cur ? 'cur' : ''}"><td>${labels[k]}</td><td>${$m(v)}</td></tr>`).join('')}</table><div class="ty-note zero">Each building costs ${$m(s.b)} (sells back for ${$m(s.b / 2)}).${m.classic ? ' Build and sell evenly across the state.' : ''}</div>`;
    if (m.classic) {
      const who = groupLots(s.g).map((j) => `${esc(space(j).n)}: ${prop(j) ? esc(nm(ownerOf(j))) : 'for sale'}`).join(' · ');
      rent += `<div class="ty-district"><b>${esc(B.groups[s.g].name)}</b>${chair ? `, all ${chair === st.me ? 'yours' : esc(nm(chair)) + '\'s'}` : ''}<div class="zero">${who}</div></div>`;
    } else {
    const lots = groupLots(s.g);
    const totals = {};
    for (const j of lots) for (const [h, n] of Object.entries(prop(j)?.shares || {})) if (h !== 'bank') totals[h] = (totals[h] || 0) + n;
    const need = lots.length * 5 + 1;
    const allOwned = lots.every((j) => prop(j));
    const stake = Object.entries(totals).sort((a, b) => b[1] - a[1]).map(([h, n]) => `${esc(nm(h))} ${n}/${lots.length * 10}`).join(' · ');
    rent += `<div class="ty-district"><b>${esc(B.groups[s.g].name)}</b> — ${chair ? `♛ Chair: <b>${esc(nm(chair))}</b>` : allOwned ? `no Chair yet: someone needs ${need} of ${lots.length * 10} shares` : 'not every city is owned yet'}${stake ? `<div class="zero">${stake}</div>` : ''}</div>`;
    }
  } else if (s.k === 'metro') {
    rent = `<table class="ty-rent">${B.metro.map((v, k) => `<tr><td>${m.classic ? 'Owner' : 'Controller'} holds ${k + 1} station${k ? 's' : ''}</td><td>${$m(v)}</td></tr>`).join('')}</table>`;
  } else {
    rent = `<table class="ty-rent"><tr><td>Dice total ×</td><td>${B.utility[0]}</td></tr><tr><td>…if one player ${m.classic ? 'owns' : 'controls'} Power Grid and Jal Board</td><td>× ${B.utility[1]}</td></tr></table>`;
  }
  // actions
  const acts = [];
  const mine = held(st.me, i);
  const turn = myTurn(st) && ['roll', 'buy', 'manage', 'debt'].includes(m.phase) && !m.auction;
  const k = Math.min(D.k[i] || 1, Math.max(1, mine));
  if (pr && turn) {
    if (s.k === 'lot' && m.chairs[String(s.g)] === st.me) {
      if (pr.level < 5) acts.push(`<button class="btn primary small" data-g="build" data-i="${i}" ${me(st).cash < s.b ? 'disabled' : ''}>Build ${pr.level === 4 ? 'a tower' : 'a house'} · ${$m(s.b)}</button>`);
      if (pr.level > 0) acts.push(`<button class="btn small" data-g="demolish" data-i="${i}">Sell a building · +${$m(s.b / 2)}</button>`);
    }
    if (mine && m.classic) {
      const built = s.g != null && groupLots(s.g).some((j) => prop(j)?.level);
      if (pr.mortgaged) acts.push(`<button class="btn small" data-g="redeem" data-i="${i}" ${me(st).cash < s.m + s.mi ? 'disabled' : ''}>Pay off mortgage · ${$m(s.m + s.mi)}</button>`);
      else acts.push(`<button class="btn small ghost" data-g="mortgage" data-i="${i}" ${built ? 'disabled' : ''}>Mortgage · +${$m(s.m)}</button>${built ? '<span class="zero">sell the buildings in this state first</span>' : ''}`);
    } else if (mine) {
      acts.push(`<div class="ty-kpick"><span>Shares:</span><button class="btn small ghost" data-g="k" data-i="${i}" data-d="-1">−</button><b>${k}</b><button class="btn small ghost" data-g="k" data-i="${i}" data-d="1">+</button><span class="zero">of your ${mine}</span></div>`);
      acts.push(`<button class="btn small" data-g="float" data-i="${i}" data-mode="open">🔨 Float ${k} · open</button><button class="btn small" data-g="float" data-i="${i}" data-mode="blind">🔒 Float ${k} · blind</button><button class="btn small ghost" data-g="sellbank" data-i="${i}">Sell ${k} to bank · +${$m(s.bb * k)}</button>`);
    }
    if (pr.shares.bank && (m.phase === 'roll' || m.phase === 'manage')) {
      const each = m.market ? Math.ceil(s.sp / 2) : s.sp;
      acts.push(`<button class="btn small" data-g="buybank" data-i="${i}" data-n="1" ${me(st).cash < each ? 'disabled' : ''}>Buy 1 bank share · ${$m(each)}</button>`);
    }
  }
  const holders = pr ? Object.keys(pr.shares).filter((h) => h !== st.me && h !== 'bank' && m.players.find((p) => p.id === h && !p.bankrupt)) : [];
  if (holders.length && me(st) && !me(st).bankrupt) acts.push(...holders.map((h) => `<button class="btn small ghost" data-g="deal" data-to="${h}" data-want="${i}">🤝 Offer ${esc(nm(h))} a deal</button>`));
  if (pr && !turn && mine) acts.push(`<div class="ty-note zero">Building${m.classic ? ', selling and mortgaging' : ', selling and floating'} happen on your turn. Deals work any time.</div>`);
  return `${head}<div class="ty-price">Price ${$m(s.p)} · ${m.classic ? `mortgage ${$m(s.m)}` : `one share ${$m(s.sp)}`}</div>${own}${rent}${acts.length ? `<div class="ty-acts">${acts.join('')}</div>` : ''}`;
}

// The trade builder
function openTrade(to, want = null, base = null) {
  D.overlay = 'trade';
  D.trade = base || { to, give: { cash: 0, shares: {}, passes: 0 }, get: { cash: 0, shares: {}, passes: 0 } };
  if (want != null) D.trade.get.shares[String(want)] = held(to, want);
  renderOverlay(D.st);
}

function sideEditor(st, who, side, key) {
  const m = st.match;
  const p = m.players.find((x) => x.id === who);
  const holdings = Object.keys(m.props).map(Number).filter((i) => held(who, i)).sort((a, b) => a - b);
  const rows = holdings.map((i) => {
    const s = space(i);
    const n = side.shares[String(i)] || 0;
    if (m.classic) {
      const built = s.g != null && groupLots(s.g).some((j) => prop(j)?.level);
      return `<div class="ty-tl whole${n ? ' on' : ''}"><span class="sw" style="--gc:${s.g != null ? board().groups[s.g].color : '#7a7069'}"></span><span class="ln">${esc(s.n)}${prop(i).mortgaged ? ' <small>mortgaged</small>' : ''}</span>
        <button class="btn small${n ? ' primary' : ' ghost'}" data-g="tk" data-side="${key}" data-i="${i}" data-d="${n ? -10 : 'all'}" ${built ? 'disabled title="Sell the buildings in this state first"' : ''}>${n ? 'In the deal' : 'Add'}</button></div>`;
    }
    return `<div class="ty-tl${n ? ' on' : ''}"><span class="sw" style="--gc:${s.g != null ? board().groups[s.g].color : '#7a7069'}"></span><span class="ln">${esc(s.n)}</span>
      <button class="btn small ghost" data-g="tk" data-side="${key}" data-i="${i}" data-d="-1" ${n ? '' : 'disabled'}>−</button><b>${n}</b><span class="zero">/${held(who, i)}</span>
      <button class="btn small ghost" data-g="tk" data-side="${key}" data-i="${i}" data-d="1" ${n < held(who, i) ? '' : 'disabled'}>+</button>
      <button class="btn small ghost" data-g="tk" data-side="${key}" data-i="${i}" data-d="all" ${n < held(who, i) ? '' : 'disabled'}>all</button></div>`;
  }).join('') || `<div class="zero">${m.classic ? 'No properties' : 'No shares'}</div>`;
  const passes = p.passes ? `<label class="ty-cashin">Audit passes <input type="number" min="0" max="${p.passes}" data-side="${key}" data-f="passes" value="${side.passes || 0}"></label>` : '';
  return `<div class="ty-tcol"><div class="th">${key === 'give' ? 'You give' : `${esc(nm(who))} gives`}</div>
    <label class="ty-cashin">Cash <span>₹</span><input type="number" min="0" max="${p.cash}" data-side="${key}" data-f="cash" value="${side.cash || ''}" placeholder="0"><small class="zero">of ${$m(p.cash)}</small></label>
    ${passes}<div class="ty-tlist">${rows}</div></div>`;
}

function tradeHTML(st) {
  const m = st.match;
  const t = D.trade;
  const partner = m.players.find((p) => p.id === t.to);
  if (!partner || partner.bankrupt) return '<p>That player is out of the game.</p><button class="btn" data-g="close">Close</button>';
  return `<div class="ty-sh"><div><div class="k">New deal</div><div class="n">You ⇄ ${esc(nm(t.to))}</div></div><button class="icon-btn" data-g="close">✕</button></div>
    <div class="ty-tcols">${sideEditor(st, st.me, t.give, 'give')}${sideEditor(st, t.to, t.get, 'get')}</div>
    <div class="ty-tsum" id="ty-tsum">${tradeSummary()}</div>
    <div class="ty-acts"><button class="btn primary" data-g="sendtrade">Send offer</button><button class="btn ghost" data-g="close">Cancel</button></div>`;
}

function tradeSummary() {
  const t = D.trade;
  return `You give <b>${sideText(t.give)}</b> · you get <b>${sideText(t.get)}</b>`;
}

function onOverlayInput(e) {
  const f = e.target.dataset.f;
  if (!f || !D.trade) return;
  const side = D.trade[e.target.dataset.side];
  side[f] = Math.max(0, Math.floor(Number(e.target.value) || 0));
  const sum = $('#ty-tsum');
  if (sum) sum.innerHTML = tradeSummary();
}

// ===================================================================== timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = live(st);
  const t = $('#ty-timer');
  const dt = $('#ty-dtimer');
  const on = m && st.room.status === 'playing' && m.deadline && !st.room.paused && !m.auction;
  const left = on ? Math.max(0, Math.ceil((m.deadline - now) / 1000)) : null;
  if (t) t.textContent = left != null ? ` ${left}s` : '';
  if (dt) { dt.textContent = left != null ? `${left}s` : ''; dt.classList.toggle('hurry', left != null && left <= 10); }
  const ac = $('#ty-aclock');
  if (ac) {
    const d = st.room.auction_deadline;
    const al = d ? Math.max(0, Math.ceil((d - now) / 1000)) : null;
    ac.textContent = st.room.paused ? '⏸ paused' : al != null ? `${al}s` : '';
    ac.classList.toggle('hurry', al != null && al <= 3);
  }
}

export function layout() {
  const box = $('#ty-boardbox');
  const b = $('#ty-board');
  if (!box || !b) return;
  // leaning back makes it look shallower, so it can be bigger
  const lean = simple() ? 0 : innerWidth < 900 ? 24 : 38;
  const fit = lean ? leanSquare(box, lean, 22) : { size: Math.floor(Math.min(box.clientWidth, box.clientHeight)), up: 0 };
  const size = Math.max(280, fit.size);
  b.style.width = `${size}px`;
  b.style.height = `${size}px`;
  b.classList.toggle('small', size < 620);
  b.classList.toggle('tiny', size < 460);
  leanTable(box, b, lean, fit.up);
  syncFx();
}

// ===================================================================== input
export function onClick(t) {
  const st = D.st;
  const m = live(st);
  const g = t.dataset.g;
  const i = t.dataset.i != null ? Number(t.dataset.i) : null;
  switch (g) {
    case 'cell': if (m) openProp(i); return true;
    case 'close': closeOverlay(); return true;
    case 'tab': D.tab = t.dataset.k; renderTabs(st); renderPane(st); return true;
    case 'roll': send('roll'); return true;
    case 'buy': send('buy'); sfx.chip(); return true;
    case 'decline': send('decline', { mode: t.dataset.mode }); return true;
    case 'endturn': send('endturn'); return true;
    case 'fine': send('fine'); return true;
    case 'usepass': send('usepass'); return true;
    case 'paydebt': send('paydebt'); return true;
    case 'bankrupt': if (confirm('Declare bankruptcy? You\'re out, and everything you own goes to whoever you owe.')) send('bankrupt'); return true;
    case 'mortgage': case 'redeem': send(g, { space: i }); sfx.chip(); return true;
    case 'build': send('build', { space: i }); sfx.clack(); return true;
    case 'demolish': send('demolish', { space: i }); return true;
    case 'k': {
      const max = held(st.me, i) || 1;
      D.k[i] = Math.min(max, Math.max(1, (D.k[i] || 1) + Number(t.dataset.d)));
      renderOverlay(st);
      return true;
    }
    case 'float': send('float', { space: i, count: Math.min(D.k[i] || 1, held(st.me, i)), mode: t.dataset.mode }); closeOverlay(); return true;
    case 'sellbank': {
      const k = Math.min(D.k[i] || 1, held(st.me, i));
      if (confirm(`Sell ${k} share${k > 1 ? 's' : ''} of ${space(i).n} to the bank for ${$m(space(i).bb * k)}? Anyone can then buy them from the bank at full price.`)) send('sellbank', { space: i, count: k });
      return true;
    }
    case 'buybank': send('buybank', { space: i, count: Number(t.dataset.n) || 1 }); return true;
    case 'quick': { const inp = $('#ty-bidin'); if (inp) inp.value = t.dataset.v; send('bid', { amount: Number(t.dataset.v), auction: m.auction?.id }); return true; }
    case 'bid': {
      const v = Math.floor(Number($('#ty-bidin')?.value));
      if (!(v >= 0)) { ctx.toast('Enter a bid', 'err'); return true; }
      send('bid', { amount: v, auction: m.auction?.id });
      return true;
    }
    case 'fold': send('fold'); return true;
    case 'deal': openTrade(t.dataset.to, t.dataset.want != null ? Number(t.dataset.want) : null); return true;
    case 'tk': {
      const side = D.trade[t.dataset.side];
      const who = t.dataset.side === 'give' ? st.me : D.trade.to;
      const key = String(i);
      const max = held(who, i);
      const cur = side.shares[key] || 0;
      const next = t.dataset.d === 'all' ? max : Math.min(max, Math.max(0, cur + Number(t.dataset.d)));
      if (next) side.shares[key] = next; else delete side.shares[key];
      renderOverlay(st);
      return true;
    }
    case 'sendtrade': {
      const tr = D.trade;
      send('offer', { to: tr.to, give: tr.give, get: tr.get });
      closeOverlay();
      D.tab = 'deals';
      renderTabs(st);
      renderPane(st);
      return true;
    }
    case 'accept': send('respond', { id: Number(t.dataset.id), accept: true }); return true;
    case 'reject': send('respond', { id: Number(t.dataset.id), accept: false }); return true;
    case 'withdraw': send('withdraw', { id: Number(t.dataset.id) }); return true;
    case 'counter': {
      const tr = m.trades.find((x) => x.id === Number(t.dataset.id));
      if (tr) {
        send('respond', { id: tr.id, accept: false });
        openTrade(tr.from, null, { to: tr.from, give: structuredClone(tr.get), get: structuredClone(tr.give) });
      }
      return true;
    }
    case 'reset-scores':
      if (confirm('Reset everyone\'s wins to zero?')) ctx.send({ t: 'reset' });
      return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.typing) {
    if (e.key === 'Enter' && e.target.id === 'ty-bidin') { $('[data-g=bid]')?.click(); return true; }
    return false;
  }
  if (e.key === 'Escape' && D.overlay) { closeOverlay(); return true; }
  const st = D.st;
  const l = st?.legal;
  if (!l || l.kind !== 'turn') return false;
  const k = e.key.toLowerCase();
  const m = st.match;
  if ((k === 'r' || k === ' ') && (m.phase === 'roll' || (m.phase === 'manage' && m.again))) { send('roll'); return true; }
  if (k === 'e' && m.phase === 'manage' && !m.again) { send('endturn'); return true; }
  if (k === 'b' && m.phase === 'buy') { send('buy'); return true; }
  return false;
}

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p, st) {
  const m = live(st);
  const r = m?.players.find((x) => x.id === p.id);
  return { status: [r ? (r.bankrupt ? 'bankrupt' : `${$m(r.cash)} · worth ${$m(r.worth)}`) : ''], nums: `<div class="zero">${plural(p.wins || 0, 'win')}</div>` };
}

export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${plural(r.wins || 0, 'win')}</div>` };
}

export function hostButtons(st) {
  return matchHostButtons(st);
}

export function overModal(st) {
  const m = st.match;
  if (!m || m.phase !== 'over') return null;
  const ranked = [...m.players].sort((a, b) => (a.bankrupt - b.bankrupt) || b.worth - a.worth);
  const won = m.winners.includes(st.me);
  const titleText = !m.winners.length ? 'Game ended' : won ? 'You run this city!' : `${m.winners.map(nm).join(' & ')} ${m.winners.length > 1 ? 'tie' : 'wins'}!`;
  const chairsOf = (pid) => Object.entries(m.chairs).filter(([, c]) => c === pid).length;
  const rows = ranked.map((p, i) => `<tr class="${m.winners.includes(p.id) ? 'first' : ''}"><td>${['🥇', '🥈', '🥉'][i] || `#${i + 1}`} ${esc(nm(p.id))}${p.id === st.me ? ' <small>(you)</small>' : ''}</td><td>${p.bankrupt ? '<span class="neg">bankrupt</span>' : $m(p.worth)}</td><td>${p.bankrupt ? '' : $m(p.cash)}</td><td>${m.classic ? p.shares / 10 : p.shares}</td><td>${chairsOf(p.id) || ''}</td></tr>`).join('');
  return {
    key: `${st.room.code}-tycoon-${st.room.game_no}`,
    html: `<div class="trophy">${won ? '🏆' : '🏙️'}</div><h2>${esc(titleText)}</h2><p class="sub">Game ${st.room.game_no} · ${plural(m.round_no, 'round')}</p>
      <table class="standings"><thead><tr><th>Tycoon</th><th>Net worth</th><th>Cash</th><th>${m.classic ? 'Properties' : 'Shares'}</th><th>${m.classic ? 'States' : 'Chairs'}</th></tr></thead><tbody>${rows}</tbody></table>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return live(st) && st.room.status === 'playing' ? 'Leave the city? Everything you own goes back to the bank.' : 'Leave the room?';
}
