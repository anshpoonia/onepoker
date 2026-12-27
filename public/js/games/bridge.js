// Bridge table UI. Mounted by the shell (app.js) while the room plays bridge.
// You always sit at the bottom; your partner is opposite, opponents left and right.
import { $, esc, hue, initials, setHTML, cardHTML, fmt } from '../util.js';
import { setRing } from '../table.js';
import { sfx } from '../sound.js';
import { leanTable } from '../lens.js';
import { simple } from '../look.js';
import { open3D } from '../stage.js';
import { verifyCommitment } from '../fair.js';
import { matchHostButtons, plural } from '../match.js';

const SEAT = ['North', 'East', 'South', 'West'];
const S1 = 'NESW';
const SYM = { C: '♣', D: '♦', H: '♥', S: '♠', N: 'NT' };
const NAME = { C: 'clubs', D: 'diamonds', H: 'hearts', S: 'spades', N: 'no-trump' };
const SUITS = ['S', 'H', 'D', 'C'];
const SUIT_OF = { s: 'S', h: 'H', d: 'D', c: 'C' };
const RANK = '23456789TJQKA';
const HCPV = { A: 4, K: 3, Q: 2, J: 1 };
const REL = ['bottom', 'left', 'top', 'right'];
const isBot = (id) => typeof id === 'string' && id.startsWith('bot:');
const sideOf = (s) => s % 2;
const red = (st) => st === 'H' || st === 'D';

export const meta = {
  id: 'bridge',
  title: 'Bridge',
  icon: '♠♥',
  blurb: 'The great partnership card game: bid a contract, then make it. Robots fill empty seats; built-in coach for beginners.',
  players: '1–4 players + robots',
  minPlayers: 1,
  startLabel: 'Start game',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Changes apply from the next game. Pause between deals to study the hands.',
  fields: [
    { key: 'deals', label: 'Deals per game', type: 'select', def: 4, options: [[1, '1 deal'], [4, '4 deals (Chicago)'], [8, '8 deals'], [12, '12 deals'], [16, '16 deals']] },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 90, options: [[45, '45 sec'], [90, '90 sec'], [120, '2 min'], [300, '5 min'], [0, 'No limit']] },
    { key: 'teach', label: 'Coach mode — explain every bid, suggest bids and cards, show point counts', short: 'Coach mode', type: 'check', def: true },
  ],
  validate() { return null; },
};

const TABLE_HTML = `
  <div class="table-wrap br-wrap" id="table-wrap">
    <div class="table br-table" id="table">
      <div class="rail"></div>
      <div class="felt"></div>
      <div class="br-center" id="br-center"></div>
      <div id="br-trick" class="br-trick"></div>
      <div id="br-hands"></div>
      <div id="seats"></div>
    </div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner br-dock">
    <div class="dock-status" id="br-status"></div>
    <div class="br-hint hidden" id="br-hint"></div>
    <div class="br-box hidden" id="br-box"></div>
    <div class="br-myhand" id="br-myhand"></div>
    <div class="actions" id="br-actions"></div>
  </div>`;

const PILLS_HTML = `
  <span class="pill" id="br-pill-score"></span>
  <span class="pill subtle" id="br-pill-deal"></span>
  <button class="pill learn" data-g="learn" title="How to play bridge">📖<span class="txt"> How to play</span></button>`;

let ctx = null;
let D = null;

function fresh() {
  return { st: null, plates: new Map(), level: 0, sentFor: null, turnKey: null, verified: {}, seen: {}, centerKey: '', hurried: null };
}

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#table-wrap'), 'mirror', { table: 'rect', watch: true, mood: 'study', sides: true, cards: { '#br-trick .card, .br-dummy .card': 'flat' } });
  document.body.classList.toggle('four-color', !!c.storage.get('felt.fourColor', false));
}

export function unmount() {
  document.body.classList.remove('four-color');
  D?.fx.close();
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  const st = D?.st;
  if (!st) return null;
  const seat = seatsOf(st).indexOf(pid);
  return seat >= 0 ? D.plates.get(seat) : null;
}

export function title(st) {
  return st.legal ? '● Your turn' : null;
}

// ===================================================================== helpers
function seatsOf(st) {
  if (st.match && st.room.status === 'playing') return st.match.seats.map((s) => s.id);
  return st.room.seats || [null, null, null, null];
}
function mySeat(st) {
  const i = seatsOf(st).indexOf(st.me);
  return i >= 0 ? i : null;
}
function viewSeat(st) {
  const s = mySeat(st);
  return s == null ? 2 : s;
}
function rel(st, seat) {
  return (seat - viewSeat(st) + 4) % 4;
}
function nameAt(st, seat) {
  const id = seatsOf(st)[seat];
  if (!id) return null;
  if (isBot(id)) return `Robot ${SEAT[seat]}`;
  return st.room.seat_names?.[id] || ctx.nameOf(id, st);
}
function suitOf(card) { return SUIT_OF[card[1]]; }
function hcp(cards) { return cards.reduce((a, c) => a + (HCPV[c[0]] || 0), 0); }
function shape(cards) { return SUITS.map((s) => cards.filter((c) => suitOf(c) === s).length).join('-'); }
function callHTML(call) {
  if (call === 'P') return '<span class="cl pass">Pass</span>';
  if (call === 'X') return '<span class="cl dbl">X</span>';
  if (call === 'XX') return '<span class="cl rdbl">XX</span>';
  const st = call[1];
  return `<span class="cl${red(st) ? ' red' : ''}">${call[0]}${SYM[st]}</span>`;
}
function callWords(call) {
  if (call === 'P') return 'Pass';
  if (call === 'X') return 'Double';
  if (call === 'XX') return 'Redouble';
  return `${call[0]} ${NAME[call[1]]}`;
}
function contractHTML(k) {
  if (!k) return '';
  const dbl = ['', '<b class="dbl">X</b>', '<b class="rdbl">XX</b>'][k.doubled];
  return `<span class="${red(k.strain) ? 'red' : ''}">${k.level}${SYM[k.strain]}</span>${dbl}`;
}
function byRank(a, b) { return RANK.indexOf(b[0]) - RANK.indexOf(a[0]); }

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = st.match;
  const pm = prev?.game === 'bridge' ? prev.match : null;
  if (!m) return;
  const d = m.deal;
  if (m.phase !== 'between' && m.phase !== 'over') D.seen[`${m.round}`] = d.commitment;

  if (pm && pm.round === m.round) {
    const pd = pm.deal;
    if (d.calls.length > pd.calls.length) {
      const c = d.calls[d.calls.length - 1];
      if (seatsOf(st)[c.seat] !== st.me) (c.call === 'P' ? sfx.check : sfx.clack)();
    }
    const played = (x) => x.tricks_played * 4 + x.trick.length;
    if (played(d) > played(pd)) sfx.card();
    if (d.tricks_played > pd.tricks_played && d.last_trick) {
      const me = mySeat(st);
      if (me != null && sideOf(d.last_trick.winner) === sideOf(me)) setTimeout(() => sfx.tally(), 120);
    }
    if (m.phase === 'between' && pm.phase !== 'between' && d.result && !d.result.passed) {
      const me = mySeat(st);
      if (me != null) (d.result.score[sideOf(me)] > 0 ? sfx.win : sfx.lose)();
    }
  } else if (prev && m.phase === 'auction') {
    sfx.deal(4);
  }

  if (st.legal) {
    const key = `${st.legal.round}:${st.legal.seq}`;
    if (D.turnKey !== key) {
      const had = prev?.game === 'bridge' && prev.legal;
      D.turnKey = key;
      D.sentFor = null;
      if (st.legal.kind === 'call') {
        const first = st.legal.calls.find((c) => c.length === 2 && c !== 'XX');
        D.level = first ? Number(first[0]) : 0;
      }
      if (!had) ctx.yourTurn();
    }
  }

  if ((m.phase === 'between' || m.phase === 'over') && d.fairness && !D.verified[m.round]) {
    D.verified[m.round] = 'pending';
    const D0 = D;
    const seenRoot = D.seen[`${m.round}`];
    verifyCommitment(d.fairness, seenRoot, 52).then((res) => {
      if (D !== D0) return;
      D.verified[m.round] = res;
      if (res.ok === true) ctx.addLocalLog(`🔒 Deal ${d.number}: all 52 cards match the shuffle locked in ${seenRoot ? 'before the deal' : '(joined mid-deal)'}`, 'fair');
      else if (res.ok === false) ctx.addLocalLog(`⚠️ Deal ${d.number}: shuffle check FAILED — ${res.reason}`, 'warn');
    });
  }
}

export function onError() {
  if (D) D.sentFor = null;
}

function send(t, extra) {
  const l = D.st?.legal;
  if (!l) return;
  const key = `${l.round}:${l.seq}`;
  if (D.sentFor === key) return;
  D.sentFor = key;
  if (!ctx.send({ t, seq: l.seq, round: l.round, ...extra })) { D.sentFor = null; return; }
  if (t === 'play') sfx.card(); else if (extra.call === 'P') sfx.check(); else sfx.clack();
  renderDock(D.st);
}

// ===================================================================== render
export function render(st) {
  D.st = st;
  renderPills(st);
  renderPlates(st);
  renderHands(st);
  renderCenter(st);
  renderTrick(st);
  renderDock(st);
}

function renderPills(st) {
  const m = st.match;
  const me = mySeat(st);
  const t = m ? m.totals : [0, 0];
  const us = me == null ? null : sideOf(me);
  const ns = `NS ${fmt(t[0])}`;
  const ew = `EW ${fmt(t[1])}`;
  setHTML($('#br-pill-score'), us == null ? `${ns} · ${ew}` : `<b>Us ${fmt(t[us])}</b> · Them ${fmt(t[1 - us])}`);
  $('#br-pill-deal').textContent = m && st.room.status === 'playing' ? `Deal ${m.deal_no} of ${m.deals}` : `${st.room.settings.deals} deals`;
}

const PLATE_HTML = `
  <div class="pod">
    <div class="avatar"><span></span><svg class="ring" viewBox="0 0 44 44"><circle cx="22" cy="22" r="20"/></svg></div>
    <div class="meta"><div class="nm"></div><div class="st"></div></div>
  </div>
  <div class="br-badges"></div>
  <div class="tag hidden"></div>`;

function renderPlates(st) {
  const m = st.match;
  const d = m?.deal;
  const seats = seatsOf(st);
  const box = $('#seats');
  const live = m && st.room.status === 'playing';
  for (let seat = 0; seat < 4; seat++) {
    let el = D.plates.get(seat);
    if (!el) {
      el = document.createElement('div');
      el.className = 'seat br-plate';
      el.innerHTML = PLATE_HTML;
      box.appendChild(el);
      D.plates.set(seat, el);
    }
    el.dataset.rel = REL[rel(st, seat)];
    const id = seats[seat];
    const name = nameAt(st, seat);
    const isMe = id === st.me;
    const onTurn = live && d && (m.phase === 'auction' || m.phase === 'play') && d.turn === seat;
    el.classList.toggle('me', isMe);
    el.classList.toggle('turn', !!onTurn);
    el.classList.toggle('empty', !id);
    el.classList.toggle('robot', isBot(id) || !id);
    const p = id && !isBot(id) ? st.players.find((x) => x.id === id) : null;
    el.classList.toggle('offline', !!p && !p.connected);
    el.dataset.seat = seat;
    const av = $('.avatar', el);
    av.style.setProperty('--h', name ? hue(name) : 200);
    $('.avatar > span', av).textContent = id ? (isBot(id) ? '🤖' : initials(name)) : '·';
    const icons = [p?.host ? '<span title="Host">👑</span>' : '', p && !p.connected ? '<span title="Disconnected">📵</span>' : ''].join('');
    setHTML($('.nm', el), `<span>${esc(name || 'Empty seat')}</span>${icons ? `<span class="icons">${icons}</span>` : ''}`);
    const vul = d && live ? d.vul[sideOf(seat)] : false;
    let sub = `<span class="compass${vul ? ' vul' : ''}" title="${vul ? 'Vulnerable: bigger bonuses, bigger penalties' : 'Not vulnerable'}">${SEAT[seat]}</span>`;
    if (!live && !isMe && (!id || isBot(id)) && st.room.status !== 'playing') sub += ' <button class="btn small sit" data-g="sit" data-seat="' + seat + '">Sit here</button>';
    else if (live && m.phase === 'between' && isBot(id) && mySeat(st) == null) sub += ' <button class="btn small sit" data-g="sit" data-seat="' + seat + '">Sit here</button>';
    setHTML($('.st', el), sub);
    const badges = [];
    if (d && live && d.dealer === seat && m.phase === 'auction') badges.push('<span class="bdg dealer" title="Dealer">D</span>');
    if (d && live && d.declarer === seat && m.phase !== 'auction') badges.push('<span class="bdg decl" title="Declarer">Declarer</span>');
    if (d && live && d.dummy === seat && m.phase !== 'auction') badges.push('<span class="bdg dummy" title="Dummy">Dummy</span>');
    setHTML($('.br-badges', el), badges.join(''));
    // tag: last call in the auction / tricks for the declaring side
    const tag = $('.tag', el);
    let t = '';
    let cls = '';
    if (d && live && m.phase === 'auction') {
      const last = [...d.calls].reverse().find((c) => c.seat === seat);
      if (last) { t = callHTML(last.call); cls = last.call === 'P' ? 'fold' : 'bid current'; }
    }
    tag.className = `tag ${cls}${t ? '' : ' hidden'}`;
    setHTML(tag, t);
  }
}

// Face-up hands on the table: the dummy during play, everyone after the deal.
function renderHands(st) {
  const m = st.match;
  const box = $('#br-hands');
  if (!m || st.room.status !== 'playing' && st.room.status !== 'over') { setHTML(box, ''); return; }
  const d = m.deal;
  const legal = st.legal;
  const hint = st.hint;
  const me = viewSeat(st);
  const showAll = m.phase === 'between' || m.phase === 'over';
  let html = '';
  for (let seat = 0; seat < 4; seat++) {
    const r = rel(st, seat);
    const h = d.hands[seat];
    if (r === 0 && !showAll) continue; // my own hand is in the dock
    if (h.cards && (showAll || seat === d.dummy)) {
      const playable = legal && legal.kind === 'play' && legal.seat === seat ? new Set(legal.cards) : null;
      const cols = SUITS.map((s) => {
        const cards = h.cards.filter((c) => suitOf(c) === s).sort(byRank);
        const cells = cards.map((c) => {
          const can = playable?.has(c);
          const cls = [playable ? (can ? 'can' : 'cant') : '', hint?.card === c && can ? 'hinted' : ''].join(' ');
          return cardHTML(c, cls).replace('<div class="card', `<div ${can ? `data-card="${c}"` : ''} class="card`);
        }).join('');
        return `<div class="dcol">${cells || '<div class="void">—</div>'}</div>`;
      }).join('');
      const label = showAll ? `<div class="dlabel">${SEAT[seat]} · ${hcp(h.cards)} HCP</div>` : `<div class="dlabel">Dummy · ${hcp(h.cards)} HCP</div>`;
      html += `<div class="br-dummy at-${REL[r]}${playable ? ' active' : ''}">${label}<div class="dcols">${cols}</div></div>`;
    } else if (!showAll && r !== 0 && h.count) {
      const n = Math.min(h.count, 13);
      html += `<div class="br-backs at-${REL[r]}">${'<div class="card back"></div>'.repeat(Math.min(n, 7))}<span class="cnt">${h.count}</span></div>`;
    }
  }
  void me;
  setHTML(box, html);
}

function auctionGrid(st) {
  const d = st.match.deal;
  const order = [3, 0, 1, 2]; // W N E S columns, as in bridge books
  const head = order.map((s) => `<th class="${d.vul[sideOf(s)] ? 'vul' : ''}${mySeat(st) === s ? ' you' : ''}" title="${mySeat(st) === s ? 'You' : ''}">${SEAT[s]}</th>`).join('');
  const cells = [];
  const start = order.indexOf(d.dealer);
  for (let i = 0; i < start; i++) cells.push('<td></td>');
  d.calls.forEach((c, i) => cells.push(`<td title="${esc(c.why)}" class="${i === d.calls.length - 1 ? 'last' : ''}">${callHTML(c.call)}</td>`));
  if (st.match.phase === 'auction') cells.push('<td class="next">?</td>');
  const rows = [];
  for (let i = 0; i < cells.length; i += 4) rows.push(`<tr>${cells.slice(i, i + 4).join('')}${'<td></td>'.repeat(Math.max(0, 4 - cells.slice(i, i + 4).length))}</tr>`);
  return `<table class="auction"><thead><tr>${head}</tr></thead><tbody>${rows.join('')}</tbody></table>`;
}

function renderCenter(st) {
  const m = st.match;
  const room = st.room;
  let html = '';
  if (room.status === 'lobby' || !m) {
    html = `${ctx.lobbyBox(st)}<div class="sub br-lobby-note">Empty seats are played by robots. You sit at the bottom; your partner sits opposite.</div>`;
  } else if (m.phase === 'over' || room.status === 'over') {
    const t = m.totals;
    const w = m.winner_side;
    const host = ctx.isHost(st);
    const early = m.history.length < m.deals;
    const head = early ? `Game ended after ${plural(m.history.length, 'deal')}` : w == null ? 'Game over — a tie' : `${w === 0 ? 'North–South' : 'East–West'} win`;
    html = `<div class="br-panel"><div class="big">${head}</div>
      <div class="sub">NS ${fmt(t[0])} · EW ${fmt(t[1])}</div>
      ${host ? '<button class="btn primary small" data-act="start">Play again</button>' : '<div class="sub">Waiting for the host</div>'}</div>`;
  } else if (m.phase === 'auction') {
    const d = m.deal;
    const last = d.calls[d.calls.length - 1];
    const what = last && last.call === 'P' ? 'passes' : last ? `${callWords(last.call)}: ${esc(last.why)}` : '';
    const explain = last ? `<div class="why"><b>${esc(nameAt(st, last.seat))}</b> — ${what}</div>` : `<div class="why">${esc(nameAt(st, d.dealer))} deals and bids first. Tap any call to see what it means.</div>`;
    html = `<div class="br-panel auction-panel">${auctionGrid(st)}${room.settings.teach ? explain : ''}</div>`;
  } else if (m.phase === 'between' && $('#table')?.classList.contains('portrait')) {
    html = ''; // on narrow screens the result goes in the dock so all four hands stay visible
  } else if (m.phase === 'between') {
    const d = m.deal;
    const r = d.result;
    if (r?.passed) {
      html = `<div class="br-panel"><div class="big">Passed out</div><div class="sub">Nobody wanted to bid — the same dealer deals again</div></div>`;
    } else if (r && d.contract) {
      const k = d.contract;
      const diff = r.diff;
      const verdict = diff === 0 ? 'made it exactly' : diff > 0 ? `made it with ${plural(diff, 'overtrick')}` : `went down ${-diff}`;
      const pts = r.score[0] ? `North–South +${fmt(r.score[0])}` : `East–West +${fmt(r.score[1])}`;
      html = `<div class="br-panel result"><div class="big">${contractHTML(k)} by ${SEAT[k.declarer]}</div>
        <div class="sub">${r.tricks} tricks · ${verdict}</div><div class="score-line ${diff >= 0 ? 'good' : 'bad'}">${pts}</div>
        ${room.paused ? '<div class="sub">⏸ Paused — take your time with the hands</div>' : room.next_round_at ? `<div class="sub">Next deal in <span data-until="${room.next_round_at}">…</span></div>` : ''}</div>`;
    }
  } else if (m.phase === 'play') {
    const d = m.deal;
    const k = d.contract;
    const decl = sideOf(k.declarer);
    const need = k.level + 6;
    const got = d.won[decl];
    html = `<div class="br-contract"><div class="ck">${contractHTML(k)}</div><div class="cby">by ${SEAT[k.declarer]}</div>
      <div class="ctr">${got}/${need} tricks${got >= need ? ' ✓' : ''}</div><div class="cdef">Defence ${d.won[1 - decl]}</div></div>`;
  }
  if (html !== D.centerKey) {
    D.centerKey = html;
    $('#br-center').innerHTML = html;
    $('#br-center').className = `br-center${m && m.phase === 'play' && room.status === 'playing' ? ' corner' : ''}`;
    ctx.tick();
  }
}

function renderTrick(st) {
  const m = st.match;
  const el = $('#br-trick');
  if (!m || m.phase !== 'play' || st.room.status !== 'playing') { setHTML(el, ''); return; }
  const d = m.deal;
  let cards = d.trick;
  let winner = null;
  if (!cards.length && d.last_trick) { cards = d.last_trick.cards; winner = d.last_trick.winner; }
  const html = cards.map((p) => cardHTML(p.card, `at-${REL[rel(st, p.seat)]}${winner === p.seat ? ' won' : ''}${winner != null ? ' old' : ''}`)).join('');
  setHTML(el, html);
}

// ----------------------------------------------------------------- dock
function renderDock(st) {
  const m = st.match;
  const status = $('#br-status');
  const hintEl = $('#br-hint');
  const box = $('#br-box');
  const actions = $('#br-actions');
  const l = st.legal;
  const me = mySeat(st);
  const bits = [];
  let btns = '';
  let boxHTML = '';
  let hintHTML = '';
  const teach = st.room.settings.teach;

  if (st.room.status === 'lobby') {
    if (me == null) bits.push('<span>You\'re watching — tap <b>Sit here</b> on an empty seat to play</span>');
    else bits.push(`<span>You sit <b>${SEAT[me]}</b>. Your partner sits ${SEAT[(me + 2) % 4]}.</span>`);
    if (ctx.isHost(st)) btns = '<button class="btn primary" data-act="start">Start game</button>';
    if (me != null) btns += '<button class="btn ghost" data-g="stand">Watch instead</button>';
  } else if (m && st.room.status === 'playing') {
    const d = m.deal;
    if (l && l.kind === 'call') {
      bits.push('<span><b>Your call</b></span><span class="timer-text" id="my-timer"></span>');
      const legal = new Set(l.calls);
      const levels = [1, 2, 3, 4, 5, 6, 7].map((n) => {
        const any = l.calls.some((c) => c.length === 2 && c[0] === String(n));
        return `<button class="lv${D.level === n ? ' on' : ''}" data-level="${n}" ${any ? '' : 'disabled'}>${n}</button>`;
      }).join('');
      const strains = ['C', 'D', 'H', 'S', 'N'].map((s) => {
        const c = `${D.level}${s}`;
        return `<button class="br-suit${red(s) ? ' red' : ''}${st.hint?.call === c ? ' hinted' : ''}" data-call="${c}" ${legal.has(c) ? '' : 'disabled'}>${SYM[s]}</button>`;
      }).join('');
      boxHTML = `<div class="levels">${levels}</div><div class="strains">${strains}</div>
        <div class="others"><button class="btn act-call${st.hint?.call === 'P' ? ' hinted' : ''}" data-call="P">Pass</button>
        <button class="btn act-fold${st.hint?.call === 'X' ? ' hinted' : ''}" data-call="X" ${legal.has('X') ? '' : 'disabled'}>Double</button>
        <button class="btn act-check${st.hint?.call === 'XX' ? ' hinted' : ''}" data-call="XX" ${legal.has('XX') ? '' : 'disabled'}>Redouble</button></div>`;
      if (teach && st.hint?.call) hintHTML = `💡 Coach suggests <b data-call="${st.hint.call}" class="use">${callHTML(st.hint.call)}</b> — ${esc(st.hint.why)}`;
    } else if (l && l.kind === 'play') {
      const forDummy = l.seat !== me;
      bits.push(forDummy ? '<span><b>Play from dummy</b> — tap a card on the table</span>' : `<span><b>${d.trick.length ? 'Your play' : 'Your lead'}</b></span>`);
      bits.push('<span class="timer-text" id="my-timer"></span>');
      if (teach && st.hint?.card) hintHTML = `💡 Coach suggests <b class="use" data-card="${st.hint.card}">${cardWord(st.hint.card)}</b>`;
    } else if (m.phase === 'auction' || m.phase === 'play') {
      const who = d.turn != null ? nameAt(st, m.phase === 'play' && d.turn === d.dummy ? d.declarer : d.turn) : '';
      if (me != null && m.phase === 'play' && d.dummy === me) bits.push('<span>You\'re <b>dummy</b> — your partner plays your cards</span>');
      else bits.push(`<span>Waiting for <b>${esc(who)}</b>${m.phase === 'play' && d.turn === d.dummy ? ' (playing from dummy)' : ''}</span>`);
    } else if (m.phase === 'between') {
      const r = d.result;
      if ($('#table')?.classList.contains('portrait') && r) {
        if (r.passed) bits.push('<span><b>Passed out</b> — the same dealer deals again</span>');
        else {
          const diff = r.diff;
          const verdict = diff === 0 ? 'made exactly' : diff > 0 ? `+${diff}` : `down ${-diff}`;
          const pts = r.score[0] ? `NS +${fmt(r.score[0])}` : `EW +${fmt(r.score[1])}`;
          bits.push(`<span><b>${contractHTML(d.contract)} ${S1[d.contract.declarer]}</b> · ${r.tricks} tricks, ${verdict} · <b class="${diff >= 0 ? 'pos' : 'neg'}">${pts}</b></span>`);
        }
        if (st.room.next_round_at && !st.room.paused) bits.push(`<span>next deal in <span data-until="${st.room.next_round_at}">…</span></span>`);
      } else {
        bits.push('<span>All four hands are face up — see who held what</span>');
      }
    }
    if (me == null) bits.push('<span class="zero">watching</span>');
    const p = st.players.find((x) => x.id === st.me);
    if (p?.away && me != null) btns += '<button class="btn primary" data-g="back">I\'m back</button>';
  }
  hintEl.classList.toggle('hidden', !hintHTML);
  setHTML(hintEl, hintHTML);
  box.classList.toggle('hidden', !boxHTML);
  setHTML(box, boxHTML);
  setHTML(actions, btns);
  setHTML(status, bits.join('<span class="zero">·</span>'));
  renderMyHand(st);
  ctx.tick();
}

function cardWord(c) {
  const s = suitOf(c);
  return `<span class="${red(s) ? 'red' : ''}">${c[0] === 'T' ? '10' : c[0]}${SYM[s]}</span>`;
}

function renderMyHand(st) {
  const box = $('#br-myhand');
  const m = st.match;
  const me = mySeat(st);
  if (!m || me == null || st.room.status !== 'playing') { setHTML(box, ''); return; }
  const h = m.deal.hands[me];
  if (!h.cards || m.phase === 'between' || m.phase === 'over') { setHTML(box, ''); return; }
  const l = st.legal;
  const playable = l && l.kind === 'play' && l.seat === me ? new Set(l.cards) : null;
  const teach = st.room.settings.teach;
  const sorted = SUITS.flatMap((s) => h.cards.filter((c) => suitOf(c) === s).sort(byRank));
  const cards = sorted.map((c) => {
    const can = playable?.has(c);
    const cls = [playable ? (can ? 'can' : 'cant') : '', st.hint?.card === c && can && teach ? 'hinted' : ''].join(' ');
    return cardHTML(c, cls).replace('<div class="card', `<div ${can ? `data-card="${c}"` : ''} class="card`);
  }).join('');
  const info = teach && m.phase === 'auction' ? `<div class="hand-info">${hcp(h.cards)} HCP · ${shape(h.cards)} <span class="zero">(♠-♥-♦-♣)</span></div>` : '';
  setHTML(box, `${info}<div class="hand-row">${cards}</div>`);
}

// ----------------------------------------------------------------- timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = st.match;
  const d = m?.deal;
  const live = m && (m.phase === 'auction' || m.phase === 'play') && st.room.status === 'playing';
  for (const [seat, el] of D.plates) {
    const ctrl = live && m.phase === 'play' && d.turn === d.dummy ? d.declarer : d?.turn;
    const on = live && ctrl === seat && m.deadline && m.turn_started;
    setRing(el, on ? m.deadline : null, on ? m.turn_started : null, now);
  }
  const mt = $('#my-timer');
  if (mt) {
    if (live && m.deadline && st.legal) {
      const left = Math.max(0, Math.ceil((m.deadline - now) / 1000));
      mt.textContent = `${left}s`;
      mt.classList.toggle('hurry', left <= 10);
      const key = `${m.round}:${m.seq}`;
      if (left <= 10 && left > 0 && D.hurried !== key) { D.hurried = key; sfx.hurry(); }
    } else mt.textContent = '';
  }
}

export function layout() {
  const wrap = $('#table-wrap');
  const table = $('#table');
  if (!wrap || !table) return;
  const W = wrap.clientWidth;
  const H = wrap.clientHeight;
  const portrait = W < H * 0.95;
  let w;
  let h;
  if (portrait) { w = W - 8; h = Math.min(H - 8, w * 1.25); }
  else { h = H - 12; w = Math.min(W - 12, h * 1.7); h = Math.min(h, w / 1.25); }
  if (!simple() && !portrait) { w = Math.min(W * 0.8, h * 1.62); h = Math.min((H - 96) / Math.cos(0.54), w / 1.36); } // leaning back makes it look shallower
  table.style.width = `${Math.max(260, w)}px`;
  table.style.height = `${Math.max(260, h)}px`;
  table.classList.toggle('portrait', portrait);
  leanTable(wrap, table, portrait ? 16 : 31);
}

// ----------------------------------------------------------------- input
export function onClick(t) {
  const st = D.st;
  if (t.dataset.level) { D.level = Number(t.dataset.level); renderDock(st); return true; }
  if (t.dataset.call) { if (st?.legal?.kind === 'call') send('call', { call: t.dataset.call }); return true; }
  if (t.dataset.card) { if (st?.legal?.kind === 'play') send('play', { card: t.dataset.card }); return true; }
  switch (t.dataset.g) {
    case 'sit': ctx.send({ t: 'sit', seat: Number(t.dataset.seat) }); return true;
    case 'stand': ctx.send({ t: 'stand' }); return true;
    case 'back': ctx.send({ t: 'back' }); return true;
    case 'learn': openGuide(); return true;
    case 'reset-scores': if (confirm('Reset everyone\'s wins to zero?')) ctx.send({ t: 'reset' }); return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.typing) return false;
  const l = D.st?.legal;
  if (!l) return false;
  const k = e.key.toLowerCase();
  if (l.kind === 'call') {
    if (k >= '1' && k <= '7') { D.level = Number(k); renderDock(D.st); return true; }
    const map = { c: 'C', d: 'D', h: 'H', s: 'S', n: 'N' };
    if (map[k]) { const c = `${D.level}${map[k]}`; if (l.calls.includes(c)) send('call', { call: c }); return true; }
    if (k === 'p') { send('call', { call: 'P' }); return true; }
    if (k === 'x') { if (l.calls.includes('XX')) send('call', { call: 'XX' }); else if (l.calls.includes('X')) send('call', { call: 'X' }); return true; }
  }
  if (k === 'enter' && D.st.hint) {
    if (l.kind === 'call' && D.st.hint.call) send('call', { call: D.st.hint.call });
    if (l.kind === 'play' && D.st.hint.card) send('play', { card: D.st.hint.card });
    return true;
  }
  return false;
}

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p) {
  const seat = p.compass;
  const status = [seat != null ? SEAT[seat] : 'watching', p.away ? 'away · robot playing' : ''];
  return { status, nums: `<div class="zero">${plural(p.wins || 0, 'win')}</div>` };
}

export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${plural(r.wins || 0, 'win')}</div>` };
}

export function hostButtons(st) {
  return matchHostButtons(st);
}

export function prefsHTML() {
  return `<label class="check"><input type="checkbox" data-pref="fourColor" ${ctx.storage.get('felt.fourColor', false) ? 'checked' : ''}><span>Four-colour deck</span></label>`;
}

export function onPref(name, v) {
  if (name !== 'fourColor') return;
  ctx.storage.set('felt.fourColor', v);
  document.body.classList.toggle('four-color', v);
}

export function overModal(st) {
  const m = st.match;
  if (!m || !m.history.length) return null;
  const rows = m.history.map((h) => {
    const k = h.contract;
    const need = k.level + 6;
    const diff = h.tricks - need;
    return `<tr><td>${h.deal}</td><td>${contractHTML(k)} ${S1[k.declarer]}</td><td>${diff === 0 ? '=' : diff > 0 ? `+${diff}` : diff}</td><td>${h.score[0] ? fmt(h.score[0]) : ''}</td><td>${h.score[1] ? fmt(h.score[1]) : ''}</td></tr>`;
  }).join('');
  const t = m.totals;
  const w = m.winner_side;
  const me = mySeat(st);
  const won = me != null && w != null && sideOf(me) === w;
  const early = m.history.length < m.deals;
  const lead = t[0] === t[1] ? 'level' : `${t[0] > t[1] ? 'North–South' : 'East–West'} were ahead`;
  const title = early ? `Game ended — ${lead}` : w == null ? 'A tie!' : won ? 'You and your partner win!' : `${w === 0 ? 'North–South' : 'East–West'} win`;
  return {
    key: `${st.room.code}-bridge-${st.room.game_no}`,
    html: `<div class="trophy">${early ? '🃏' : w == null ? '🤝' : won ? '🏆' : '🃏'}</div><h2>${title}</h2><p class="sub">Game ${st.room.game_no} · ${m.history.length} deals</p>
      <table class="standings br-sheet"><thead><tr><th>#</th><th>Contract</th><th>Result</th><th>NS</th><th>EW</th></tr></thead>
      <tbody>${rows}<tr class="first"><td></td><td>Total</td><td></td><td>${fmt(t[0])}</td><td>${fmt(t[1])}</td></tr></tbody></table>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return mySeat(st) != null && st.room.status === 'playing' ? 'Leave the table? A robot will take your seat.' : 'Leave the room?';
}

// ===================================================================== the guide
function openGuide() {
  const m = $('#modal');
  m.innerHTML = `<div class="modal-card guide">${GUIDE}<div class="modal-actions"><button class="btn primary" data-g="close-guide">Got it</button></div></div>`;
  m.classList.remove('hidden');
  m.onclick = (e) => {
    if (e.target === m || e.target.closest('[data-g=close-guide]')) { m.classList.add('hidden'); m.innerHTML = ''; m.onclick = null; }
  };
}

const GUIDE = `
<h2>How to play Bridge</h2>
<p class="sub">Four players, two partnerships: you and the player opposite you against the other two.
It's a game of tricks, like many card games — but first you <b>bid</b> for how many tricks your side will take.</p>

<h3>1 · The deal and the goal</h3>
<p>Each player gets 13 cards. A <b>trick</b> is one card from each player; the highest card of the suit that was
led wins it — unless someone plays a <b>trump</b>. There are 13 tricks in a deal. Your side wants to take enough
tricks to make its <b>contract</b>, or to stop the other side from making theirs.</p>

<h3>2 · How strong is my hand?</h3>
<p>Count <b>high-card points (HCP)</b>: Ace 4 · King 3 · Queen 2 · Jack 1. There are 40 in the deck, so an average hand
has 10. Roughly: <b>12+</b> to open the bidding, and your side needs about <b>25</b> together for a <b>game</b>
(3NT, 4♥/4♠, 5♣/5♦) and <b>33</b> for a slam. Long suits help too. Coach mode shows your count.</p>

<h3>3 · The auction (bidding)</h3>
<p>Starting with the dealer, everyone in turn makes a <b>call</b>: a bid, Pass, Double or Redouble.</p>
<ul>
  <li>A bid is a number and a suit: <b>2♥</b> means "with hearts as trumps, we'll take 6 + 2 = 8 tricks".
  <b>NT</b> (no-trump) means no trumps at all.</li>
  <li>Each bid must be higher: a higher number, or the same number in a higher suit. Order: ♣ &lt; ♦ &lt; ♥ &lt; ♠ &lt; NT.</li>
  <li><b>Double</b> an opponent's bid to raise the stakes (or, early on, to ask partner to pick a suit). <b>Redouble</b> raises them again.</li>
  <li>The auction ends after three passes in a row. The last bid is the <b>contract</b>.</li>
</ul>
<p>Bids are also how you talk to your partner — "I have 12+ points and five hearts". You can't see your partner's
cards, so you build a picture together. Tap any call in the auction to read what it means.</p>

<h3>4 · The play</h3>
<ul>
  <li>The <b>declarer</b> is whoever on the winning side first named the contract's suit. Their partner is the <b>dummy</b>.</li>
  <li>The player to the declarer's left makes the <b>opening lead</b>. Then the dummy's cards go face up on the table,
  and the declarer plays both hands. The dummy just watches.</li>
  <li>You must <b>follow suit</b> if you can. If you can't, you may play a trump (and win, unless a higher trump comes) or throw away any card.</li>
  <li>Whoever wins a trick leads the next one.</li>
</ul>

<h3>5 · Scoring (the short version)</h3>
<ul>
  <li>Make your contract: each trick you bid (beyond 6) scores ♣♦ 20 · ♥♠ 30 · NT 40 then 30.</li>
  <li><b>Game</b> (100+ of those points: 3NT, 4♥, 4♠, 5♣, 5♦) earns a big bonus: 300, or 500 when <b>vulnerable</b>. Smaller contracts get 50.</li>
  <li><b>Slam</b> bonuses: small slam (12 tricks) 500/750, grand slam (13 tricks) 1000/1500.</li>
  <li>Fall short and the defenders score 50 per trick (100 vulnerable) — far more if you were doubled.</li>
  <li>We play <b>Chicago</b>: 4 deals, vulnerability rotates (red seat labels = vulnerable). Highest total wins.</li>
</ul>

<h3>6 · Our bidding system (what the robots — and the coach — use)</h3>
<table class="sys">
  <tr><td>Open 1♣ / 1♦</td><td>12–21 HCP, your longest minor</td></tr>
  <tr><td>Open 1♥ / 1♠</td><td>12–21 HCP, 5+ cards</td></tr>
  <tr><td>Open 1NT</td><td>15–17 HCP, balanced (no singletons)</td></tr>
  <tr><td>Open 2NT</td><td>20–21 HCP, balanced</td></tr>
  <tr><td>Open 2 of a suit</td><td>Weak: 5–10 HCP and a good 6-card suit</td></tr>
  <tr><td>Raise partner's major</td><td>3+ cards: 6–9 → 2, 10–12 → 3, 13+ → game</td></tr>
  <tr><td>New suit as responder</td><td>4+ cards; 6+ HCP at the 1 level, 10+ at the 2 level. Partner must bid again.</td></tr>
  <tr><td>1NT / 2NT / 3NT reply</td><td>6–9 / 11–12 / 13–15 HCP, no fit</td></tr>
  <tr><td>Over partner's 1NT</td><td>2♦/2♥/2♠ = weak, play there · 2NT invite · 3NT game · 3♥/3♠ 5+ cards, choose a game</td></tr>
  <tr><td>Overcall</td><td>8–16 HCP and a good 5-card suit</td></tr>
  <tr><td>Takeout double</td><td>12+ HCP, short in their suit — partner picks a suit</td></tr>
</table>

<h3>7 · Tips that win tricks</h3>
<ul>
  <li><b>Declarer:</b> count your sure winners before playing to trick one. In a suit contract, draw the opponents' trumps early.</li>
  <li><b>Opening lead:</b> lead the top of a sequence (K from K-Q-J), or the 4th card down from your longest suit against NT.</li>
  <li><b>Defence:</b> second hand plays low, third hand plays high. Return your partner's suit.</li>
  <li>After every deal all four hands are shown — look at what everyone held. It's the fastest way to learn.</li>
</ul>
<p class="sub">Keys: 1–7 pick a level, C/D/H/S/N bid, P pass, X double · Enter plays the coach's suggestion.</p>`;
