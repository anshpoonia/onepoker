// Kabom table UI. Mounted by the shell (app.js) while the room plays Kabom.
//
// One rule covers every control: tap a card, then press what to do with it, or
// press first and tap the card after. Whichever comes second sends the move.
import { $, esc, hue, initials, setHTML } from '../util.js';
import { orderedPlayers, setRing, POD_HTML } from '../table.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { verifyCommitment } from '../fair.js';
import { matchHostButtons, idleDock, plural } from '../match.js';

const MEDAL = (i) => ['🥇', '🥈', '🥉'][i] || `${i + 1}.`;
const POWER = { peek: 'Peek', swap: 'Swap', look: 'Peek & Swap' };
const SIZES = [54, 48, 42, 36, 32, 28, 24, 20, 17, 15]; // how wide a rival's cards may be
const SHOW_MS = 3200; // how long a wrong MATCH lies face up, and how long moves stay marked
const READY = ['give', 'target', 'swap']; // when the table asks for a card, a tap on one is the answer: no button needed
const num = (v) => String(v).replace('-', '−');

export const meta = {
  id: 'kabom',
  title: 'Kabom',
  icon: '💥',
  blurb: 'Four face-down cards, and you only ever saw two. Swap your way down to the lowest total, shout MATCH and MINE on anybody\'s turn, and call KABOM when you think you\'ve got it.',
  players: '2–10 players',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Changes to rounds and penalty apply from the next game.',
  fields: [
    { key: 'rounds', label: 'Rounds per game', type: 'select', def: 3, options: [[1, '1'], [2, '2'], [3, '3'], [5, '5'], [7, '7'], [10, '10']] },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 45, options: [[20, '20 sec'], [30, '30 sec'], [45, '45 sec'], [60, '60 sec'], [90, '90 sec'], [0, 'No limit']] },
    { key: 'penalty', label: 'Penalty for calling KABOM without the lowest cards', short: 'Penalty for a wrong call', type: 'select', def: 10, options: [[0, 'None'], [5, '5 points'], [10, '10 points'], [20, '20 points']], more: true },
  ],
  validate() { return null; },
};

const EYE = '<path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="2.800"/>';
const ARROWS = '<path d="M4 9h14l-4-4M20 15H6l4 4"/>';
const glyph = (body) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.700" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;

function faceHTML(v, cls = '', attrs = '') {
  if (POWER[v]) {
    const art = v === 'peek' ? glyph(EYE) : v === 'swap' ? glyph(ARROWS) : glyph(EYE) + glyph(ARROWS);
    return `<div class="kc power ${cls}" ${attrs} aria-label="${POWER[v]}"><span class="art">${art}</span><span class="cap">${POWER[v]}</span></div>`;
  }
  const n = Number(v);
  const band = n <= 0 ? 'best' : n <= 3 ? 'low' : n <= 6 ? 'mid' : 'high';
  return `<div class="kc ${band}${num(v).length > 1 ? ' two' : ''} ${cls}" ${attrs} aria-label="${num(v)}"><span class="corner">${num(v)}</span><span class="n">${num(v)}</span></div>`;
}
const backHTML = (cls = '', attrs = '') => `<div class="kc back ${cls}" ${attrs}></div>`;

const TABLE_HTML = `
  <div class="table-wrap" id="table-wrap">
    <div class="table kabom-table" id="table">
      <div class="rail"></div>
      <div class="felt">
        <div class="center kb-center" id="kb-center"></div>
      </div>
      <div id="seats"></div>
    </div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner kb-dock">
    <div class="dock-status" id="kb-status"></div>
    <div class="kb-cards"><div id="kb-drawn"></div><div class="kb-grid mine" id="kb-mine"></div></div>
    <div class="kb-buttons"><div class="actions" id="kb-actions"></div><div class="actions kb-shouts" id="kb-shouts"></div></div>
  </div>`;

const PILLS_HTML = `
  <span class="pill" id="kb-pill-game"></span>
  <span class="pill subtle" id="kb-pill-info"></span>
  <span class="pill fair hidden" id="kb-pill-fair">🔒</span>`;

let ctx = null;
let D = null;

function fresh() {
  return {
    st: null, seatEls: new Map(),
    mine: null, // the slot of mine I tapped
    rival: null, // {owner, slot} of somebody else's
    last: null, // 'mine' | 'rival': which I tapped last (MATCH uses that one)
    armed: null, // an action waiting for a card
    turnKey: null, sent: null, eventN: null, marks: new Map(), shouts: new Map(),
    roots: new Set(), checked: new Set(), ok: null, centerKey: '', hurried: null, timers: new Set(),
  };
}

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#table-wrap'), 'mirror', { table: 'rect', watch: true });
  $('#kb-pill-fair').addEventListener('click', () => ctx.toast('Every shuffle is locked in before anyone draws from it, and checked when the cards flip'));
}

export function unmount() {
  for (const t of D?.timers || []) clearTimeout(t);
  D?.fx.close();
  D = null;
  ctx = null;
}

export function seatEl(pid) { return D?.seatEls.get(pid); }
export function title(st) { return st.legal?.do ? '● Your turn' : null; }

const seatOf = (st, pid) => st?.match?.players.find((p) => p.id === pid);
const mySeat = (st) => seatOf(st, st?.me);
const playing = (seat) => !!seat && !seat.left;
const isLive = (st) => !!st.match && st.room.status === 'playing';
const isOpen = (m) => !!m && (m.phase === 'reveal' || m.phase === 'over');
const has = (seat, slot) => !!seat?.slots[slot];

// ===================================================================== state
function later(fn, ms) {
  const D0 = D;
  const t = setTimeout(() => { D0.timers.delete(t); if (D === D0) fn(); }, ms);
  D.timers.add(t);
}

/** Leave a mark on a card for a few seconds: 'moved', 'eyed', or a face everyone just saw. */
function mark(owner, slot, kind, v = null) {
  const key = `${owner}:${slot}`;
  const m = { kind, v };
  D.marks.set(key, m);
  later(() => { if (D.marks.get(key) === m) { D.marks.delete(key); if (D.st) render(D.st); } }, SHOW_MS);
}

/** A comic burst over whoever shouted, or in the middle of the table. It never gets in the way of a tap. */
function burst(text, cls, pid = null) {
  const table = $('#table');
  const seat = pid && D.seatEls.get(pid)?.offsetWidth && D.seatEls.get(pid);
  const el = document.createElement('div');
  el.className = `kb-burst ${cls}`;
  el.innerHTML = `<span>${text}</span>`;
  let [x, y] = [table.clientWidth / 2, table.clientHeight / 2];
  if (seat) {
    const [a, b] = [seat.getBoundingClientRect(), table.getBoundingClientRect()];
    [x, y] = [Math.min(Math.max(a.left + a.width / 2 - b.left, 84), b.width - 84), a.top + a.height / 2 - b.top];
  }
  el.style.left = `${x}px`;
  el.style.top = `${y}px`;
  table.append(el);
  later(() => el.remove(), cls === 'boom' ? 1700 : 1150);
}

function shout(pid, text, cls) {
  const s = { text, cls };
  D.shouts.set(pid, s);
  later(() => { if (D.shouts.get(pid) === s) { D.shouts.delete(pid); if (D.st) renderSeats(D.st); } }, SHOW_MS);
}

function happen(e, st) {
  const mine = e.pid === st.me;
  switch (e.kind) {
    case 'draw': if (!mine) sfx.card(); break;
    case 'keep': mark(e.pid, e.slot, 'moved'); sfx.card(); break;
    case 'discard': sfx.card(); break;
    case 'use': shout(e.pid, POWER[e.v], 'raise'); sfx.pick(); break;
    case 'peek': mark(e.owner, e.slot, 'eyed'); break;
    case 'swap': mark(e.pid, e.slot, 'moved'); mark(e.owner, e.oslot, 'moved'); sfx.whoosh(); break;
    case 'match': shout(e.pid, 'MATCH!', 'win'); burst('MATCH!', 'good', e.pid); D.marks.delete(`${e.owner}:${e.slot}`); (mine ? sfx.gain : sfx.slam)(); break;
    case 'miss':
      shout(e.pid, 'Wrong!', 'all-in');
      burst('Wrong!', 'bad', e.pid);
      mark(e.owner, e.slot, 'shown', e.v);
      if (e.at != null) mark(e.pid, e.at, 'moved');
      (mine ? sfx.lose : sfx.liar)();
      break;
    case 'give': mark(e.owner, e.oslot, 'moved'); sfx.card(); break;
    case 'mine': shout(e.pid, 'MINE!', 'raise'); burst('MINE!', 'take', e.pid); mark(e.pid, e.slot, 'moved'); (mine ? sfx.gain : sfx.chip)(); break;
    case 'kabom': burst('KABOM!', 'boom bad'); sfx.allin(); sfx.slam(); break;
    case 'shuffle': sfx.deal(4); break;
    case 'reveal': sfx.reveal(); break;
    default:
  }
}

export function onState(st, prev) {
  D.st = st;
  const m = st.match;
  const pm = prev?.game === 'kabom' ? prev.match : null;
  D.sent = null;
  if (!m) return;
  if (!m.fairness) for (const r of m.commitments) D.roots.add(r);
  if (pm && pm.round !== m.round) { D.marks.clear(); D.shouts.clear(); }
  if (prev && m.phase === 'memorize' && pm?.phase !== 'memorize') sfx.deal(4);
  // happenings since the last snapshot (none on the first one: that's history)
  const newest = m.events.length ? m.events[m.events.length - 1].n : D.eventN ?? 0;
  if (D.eventN !== null) for (const e of m.events) if (e.n > D.eventN) happen(e, st);
  D.eventN = newest;

  // forget a tapped card that's no longer there
  if (D.mine !== null && !has(mySeat(st), D.mine)) D.mine = null;
  if (D.rival && (!has(seatOf(st, D.rival.owner), D.rival.slot) || m.caller === D.rival.owner)) D.rival = null;
  if (isOpen(m) || m.phase === 'memorize') clearPick();

  const acting = st.legal?.do;
  const key = acting ? `${m.round}:${m.seq}:${acting[0]}` : null;
  if (key !== D.turnKey) {
    D.turnKey = key;
    if (D.armed && !['match', 'mine'].includes(D.armed)) D.armed = null;
    if (!D.armed && READY.includes(acting?.[0])) { D.armed = acting[0]; D.mine = D.rival = null; }
    if (key && !prev?.legal?.do) ctx.yourTurn();
  }
  if (D.armed === 'match' && !st.legal?.match) D.armed = null;
  if (D.armed === 'mine' && !st.legal?.mine) D.armed = null;

  if (m.fairness && !D.checked.has(m.fairness[0].root)) check(m);
}

async function check(m) {
  D.checked.add(m.fairness[0].root);
  const D0 = D;
  const seen = m.fairness.every((f) => D.roots.has(f.root));
  const res = await Promise.all(m.fairness.map((f) => verifyCommitment(f, D.roots.has(f.root) ? f.root : null)));
  if (D !== D0) return;
  const bad = res.find((r) => r.ok === false);
  D.ok = bad ? false : res.every((r) => r.ok) ? true : null;
  if (bad) ctx.addLocalLog(`⚠️ Shuffle check FAILED — ${bad.reason}`, 'warn');
  else if (D.ok) ctx.addLocalLog(`🔒 Round ${m.round} verified: every card matches the shuffle locked in ${seen ? 'before play' : '(you joined mid-round)'}`, 'fair');
  if (D.st) renderPills(D.st);
}

export function onError() { if (D) { D.sent = null; if (D.st) renderDock(D.st); } }

// ===================================================================== picking and acting
function clearPick() { D.mine = null; D.rival = null; D.last = null; D.armed = null; }

/** The message for an action with the cards tapped so far, or null if it still needs one. */
function payload(act) {
  const st = D.st;
  const { me, match: m } = st;
  const mine = D.mine !== null ? { slot: D.mine } : null;
  switch (act) {
    case 'keep': case 'give': return mine;
    case 'mine': return mine && { ...mine, top: st.legal.top };
    case 'target': case 'match': {
      const at = D.last === 'rival' && D.rival ? D.rival : mine ? { owner: me, slot: D.mine } : D.rival;
      return at && (act === 'match' ? { ...at, top: st.legal.top } : { ...at });
    }
    case 'swap': {
      let own = D.mine;
      let them = D.rival;
      if (m.phase === 'peeked') {
        if (m.looked.owner === me) own = m.looked.slot; else them = m.looked;
      }
      return own !== null && them ? { slot: own, owner: them.owner, oslot: them.slot } : null;
    }
    default: return {};
  }
}

function act(name) {
  const st = D.st;
  const l = st?.legal;
  const allowed = name === 'ready' || (name === 'match' || name === 'mine' ? l?.[name] : l?.do?.includes(name));
  if (!allowed || D.sent) return;
  const p = payload(name);
  if (!p) {
    D.armed = D.armed === name && !READY.includes(name) ? null : name;
    sfx.clack();
    render(st);
    return;
  }
  D.sent = name;
  if (!ctx.send({ t: name, seq: st.match.seq, round: st.match.round, ...p })) { D.sent = null; return; }
  clearPick();
  render(st);
}

function tap(owner, slot) {
  const st = D.st;
  if (!st?.legal) return;
  if (owner === st.me) {
    D.mine = D.mine === slot && !D.armed ? null : slot;
    D.last = 'mine';
  } else {
    if (st.match.caller === owner) { ctx.toast('Those cards are frozen'); return; }
    const same = D.rival?.owner === owner && D.rival.slot === slot;
    D.rival = same && !D.armed ? null : { owner, slot };
    D.last = 'rival';
  }
  sfx.clack();
  if (D.armed && payload(D.armed)) act(D.armed);
  else render(st);
}

// ===================================================================== render
export function render(st) {
  D.st = st;
  renderPills(st);
  renderSeats(st);
  renderCenter(st);
  renderDock(st);
}

function renderPills(st) {
  const m = st.match;
  $('#kb-pill-game').textContent = isLive(st) ? `Round ${m.round} of ${m.rounds}` : st.room.game_no ? `Game ${st.room.game_no}` : 'Lobby';
  $('#kb-pill-info').textContent = 'lowest score wins';
  const fair = $('#kb-pill-fair');
  fair.classList.toggle('hidden', !m || st.room.status === 'lobby');
  fair.textContent = !m?.fairness ? '🔒' : D.ok === true ? '🔒 ✓' : D.ok === false ? '⚠️' : '🔒';
}

/** One player's cards in their grid: columns of two, penalty cards on the right. */
function gridHTML(st, seat, big) {
  const m = st.match;
  const me = seat.id === st.me;
  const canTap = !!st.legal && m.caller !== seat.id;
  return seat.slots.map((there, i) => {
    const col = i < 4 ? (i % 2) + 1 : 3 + ((i - 4) >> 1);
    const row = i < 4 ? (i >> 1) + 1 : (i % 2) + 1;
    const pos = `style="grid-column:${col};grid-row:${row}"`;
    if (!there) return `<div class="kc gap" ${pos}></div>`;
    const mk = D.marks.get(`${seat.id}:${i}`);
    const shown = m.shown.find((s) => s.owner === seat.id && s.slot === i);
    const v = seat.cards ? seat.cards[i] : shown ? shown.v : mk?.kind === 'shown' ? mk.v : null;
    const sel = me ? D.mine === i : D.rival?.owner === seat.id && D.rival.slot === i;
    const looked = m.looked && !m.looked.gone && m.looked.owner === seat.id && m.looked.slot === i;
    const cls = [sel ? 'sel' : '', mk ? mk.kind : '', looked ? 'eyed' : '', m.caller === seat.id && !seat.cards ? 'frozen' : '', canTap ? 'tap' : '',
      shown && !big ? 'zoom' : ''].join(' ');
    const attrs = `${pos} ${canTap ? `role="button" data-owner="${seat.id}" data-card="${i}"` : ''}`;
    return v !== null && v !== undefined ? faceHTML(v, cls, attrs) : backHTML(cls, attrs);
  }).join('');
}

function renderSeats(st) {
  const m = st.match;
  const live = isLive(st);
  const ordered = orderedPlayers(st);
  const seen = new Set();
  const clock = m?.giving?.pid || m?.turn;
  ordered.forEach((p, k) => {
    seen.add(p.id);
    let el = D.seatEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'seat kseat';
      el.dataset.id = p.id;
      el.innerHTML = `<div class="kb-grid"></div>${POD_HTML}<div class="tag hidden"></div>`;
      $('#seats').appendChild(el);
      D.seatEls.set(p.id, el);
    }
    el.style.order = k;
    const seat = seatOf(st, p.id);
    const isMe = p.id === st.me;
    el.classList.toggle('me', isMe);
    el.classList.toggle('turn', !!(live && clock === p.id));
    el.classList.toggle('offline', !p.connected);
    el.classList.toggle('out', !!(m && st.room.status !== 'lobby' && !playing(seat)));
    el.classList.toggle('winner', !!(m && (m.phase === 'over' ? m.winners.includes(p.id) : m.phase === 'reveal' && m.result.winners.includes(p.id))));

    const av = $('.avatar', el);
    av.style.setProperty('--h', hue(p.name));
    $('.avatar > span', av).textContent = initials(p.name);
    const icons = [p.host ? '<span title="Host">👑</span>' : '', !p.connected ? '<span title="Disconnected">📵</span>' : '', p.away && p.connected ? '<span title="Away — auto-playing">💤</span>' : ''].join('');
    setHTML($('.nm', el), `<span>${esc(p.name)}</span>${icons ? `<span class="icons">${icons}</span>` : ''}`);
    $('.st', el).textContent = seat && st.room.status !== 'lobby' ? (seat.left ? 'Left' : `${plural(seat.score, 'pt')}`)
      : live ? 'Watching' : p.wins ? plural(p.wins, 'win') : 'Ready';
    setHTML($('.kb-grid', el), live && seat && !isMe && !seat.left ? gridHTML(st, seat, false) : '');

    let html = '';
    let cls = '';
    const s = D.shouts.get(p.id);
    const res = m?.phase === 'reveal' ? m.result.rows[p.id] : null;
    if (live && res) { html = res.penalty ? `${num(res.total)} + ${res.penalty}` : num(res.total); cls = m.result.winners.includes(p.id) ? 'win' : res.penalty ? 'all-in' : 'check'; }
    else if (live && s) { html = s.text; cls = s.cls; }
    else if (live && m.caller === p.id) { html = 'KABOM!'; cls = 'win'; }
    else if (live && m.phase === 'memorize' && m.ready.includes(p.id)) { html = '✓'; cls = 'check'; }
    else if (live && m.caller && m.turn === p.id) { html = 'Last turn'; cls = 'raise'; }
    else if (live && p.away && playing(seat)) { html = 'Away'; cls = 'fold'; }
    const tag = $('.tag', el);
    tag.className = `tag ${cls}${html ? '' : ' hidden'}`;
    setHTML(tag, html);
  });
  for (const [id, el] of D.seatEls) if (!seen.has(id)) { el.remove(); D.seatEls.delete(id); }
  arrange();
}

/** Rivals fill rows from the top; the piles go in the middle of whatever is left, so no hand ever covers them. */
function arrange() {
  const table = $('#table');
  const seats = $('#seats');
  if (!table?.clientHeight) return;
  const rivals = [...seats.children].filter((el) => !el.classList.contains('me'));
  const free = () => Math.max(0, ...rivals.map((el) => el.offsetTop + el.offsetHeight)) + seats.offsetTop;
  const center = $('#kb-center');
  center.style.left = center.style.width = '';
  // the biggest cards that leave room for the piles: nobody should have to squint at a table of three
  let top = 0;
  const low = table.classList.contains('low'); // a phone on its side: the piles stand beside everyone, not below
  for (const kc of SIZES) {
    if (kc > (innerWidth < 720 ? 36 : 54)) continue;
    seats.style.setProperty('--kc', `${kc}px`);
    seats.classList.toggle('crowd', kc < 28);
    top = free();
    if ((low ? top + 8 : top + center.offsetHeight + 34) <= table.clientHeight) break; // a tag hangs from each name
  }
  if (low && !center.querySelector('.lobby-box')) {
    center.style.top = '50%';
    center.style.left = `${table.clientWidth - 128}px`;
    center.style.width = '224px';
    return;
  }
  center.style.top = `${Math.max((top + 12 + table.clientHeight) / 2 - 10, top + center.offsetHeight / 2 + 20)}px`;
  // on a phone my own name could end up on the draw pile: then everything in the middle moves over
  const me = [...seats.children].find((el) => el.classList.contains('me'));
  const piles = center.firstElementChild;
  if (!me || !piles || center.querySelector('.lobby-box')) return;
  const [a, b, t] = [me.getBoundingClientRect(), piles.getBoundingClientRect(), table.getBoundingClientRect()];
  if (b.left < a.right + 8 && center.getBoundingClientRect().bottom > a.top - 6) {
    const [l, r] = [a.right + 8 - t.left, table.clientWidth - 6];
    center.style.width = `${r - l}px`;
    center.style.left = `${(l + r) / 2}px`;
  }
}

/** A line about what the player on the clock is up to. */
function doing(st) {
  const m = st.match;
  if ((m.giving?.pid || m.turn) === st.me) return ''; // the line above my buttons says it
  const who = `<b>${esc(ctx.nameOf(m.giving?.pid || m.turn, st))}</b>`;
  if (m.giving) return `${who} owes <b>${esc(ctx.nameOf(m.giving.to, st))}</b> a card`;
  if (m.phase === 'drawn') return `${who} is thinking about the card they drew`;
  if (m.phase === 'power') return `${who} is using ${POWER[m.power]}`;
  if (m.phase === 'peeked') return `${who} is looking at ${m.looked.owner === m.turn ? 'their own card' : `one of <b>${esc(ctx.nameOf(m.looked.owner, st))}</b>'s cards`}`;
  return `${who}'s ${m.caller ? 'last ' : ''}turn`;
}

function renderCenter(st) {
  const r = st.room;
  const m = st.match;
  let html;
  const name = (pid) => esc(ctx.nameOf(pid, st));
  if (r.status === 'lobby' || !m) {
    html = `${ctx.lobbyBox(st)}<div class="sub kb-rules">4 cards face down · see 2, once · lowest total wins</div>`;
  } else if (m.phase === 'over' || r.status === 'over') {
    const w = m.winners.map(name).join(' & ');
    html = `<div class="dz-over">${w ? `<div class="trophy-sm">🏆</div><div class="big"><b>${w}</b> ${m.winners.length > 1 ? 'share' : 'wins'} game ${r.game_no}!</div>` : '<div class="big">Game ended</div>'}
      ${ctx.isHost(st) ? '<button class="btn primary small" data-act="start">Play again</button>' : '<div class="sub">Waiting for the host to start the next game</div>'}</div>`;
  } else if (m.phase === 'memorize') {
    html = `<div class="big">Look at your bottom two</div><div class="sub">You won't see them again</div>
      <div class="sub">${r.paused ? '⏸ Paused by the host' : `<span data-until="${r.next_round_at}">…</span>`}</div>`;
  } else if (m.phase === 'reveal') {
    const res = m.result;
    const w = res.winners.map(name).join(' & ');
    const call = !res.caller ? '' : res.good ? `<div class="sub"><b>${name(res.caller)}</b> called it right</div>`
      : `<div class="sub"><b>${name(res.caller)}</b> called it wrong${res.rows[res.caller].penalty ? `: +${res.rows[res.caller].penalty}` : ''}</div>`;
    html = `<div class="big"><b>${w}</b> ${res.winners.length > 1 ? 'tie for' : 'wins'} round ${m.round}</div>${call}
      <div class="sub">${r.paused ? '⏸ Paused by the host' : r.next_round_at ? `${m.round >= m.rounds ? 'Final scores' : 'Next round'} in <span data-until="${r.next_round_at}">…</span>` : ''}</div>`;
  } else {
    const canDraw = st.legal?.do?.includes('draw');
    const stock = m.stock || m.pile > 1 ? backHTML(canDraw ? 'tap go' : '', canDraw ? 'role="button" data-g="draw" aria-label="Draw a card"' : '') : '<div class="kc gap"></div>';
    const top = m.top ? faceHTML(m.top.v, m.top.open ? 'open' : 'shut', `data-n="${m.top.n}"`) : '<div class="kc gap"></div>';
    const note = !m.top ? 'empty' : m.top.open ? 'can be matched' : 'already matched';
    html = `<div class="kb-piles"><div class="kb-pile">${stock}<small>${plural(m.stock, 'card')}</small></div><div class="kb-pile">${top}<small>${note}</small></div></div>
      <div class="sub">${m.phase === 'lastcall' && !m.giving ? `Last call! Cards flip in <span data-until="${r.next_round_at}">…</span>` : doing(st)}</div>
      ${r.paused ? '<div class="sub">⏸ Paused — no turn timer</div>' : ''}`;
  }
  if (html !== D.centerKey) {
    D.centerKey = html;
    $('#kb-center').innerHTML = html;
    arrange();
    ctx.tick();
  }
}

const LABELS = {
  draw: ['Draw', 'D'], kabom: ['KABOM!', 'K'], keep: ['Swap it in', 'S'], discard: ['Discard', 'X'], use: ['Use it', 'U'],
  target: ['Look', 'L'], swap: ['Swap', 'S'], done: ['Skip', 'E'], give: ['Hand it over', 'G'], match: ['MATCH!', 'M'], mine: ['MINE!', 'N'],
};
const NEEDS = {
  keep: 'Tap the card it replaces', give: 'Tap the card to hand over', mine: 'Tap the card you\'ll trade for it',
  match: 'Tap the matching card: yours or anyone\'s', target: 'Tap any card to look at',
};

function prompt(st) {
  const m = st.match;
  const acts = st.legal.do;
  if (D.armed === 'swap' || (acts?.includes('swap') && !D.armed)) {
    if (m.phase === 'peeked') return m.looked.owner === st.me ? 'Swap it for a rival\'s card? Tap one, or leave it' : 'Swap it for one of yours? Tap yours, or leave it';
    return D.mine === null ? (D.rival ? 'Now tap one of yours' : 'Tap one of yours and one of theirs') : D.rival ? 'Ready to swap' : 'Now tap a rival\'s card';
  }
  if (D.armed) return NEEDS[D.armed];
  if (!acts) return null;
  if (acts[0] === 'give') return `You matched ${esc(ctx.nameOf(m.giving.to, st))}'s card. Hand them one of yours`;
  if (m.phase === 'turn') return m.caller ? 'Your last turn' : 'Your turn';
  if (m.phase === 'drawn') return acts.includes('use') ? `You drew ${POWER[m.drawn]}: use it now, or lose the chance` : `You drew ${num(m.drawn)}`;
  if (m.phase === 'power') return NEEDS.target;
  return 'Remember it';
}

function renderDock(st) {
  const m = st.match;
  const l = st.legal;
  const seat = mySeat(st);
  const live = isLive(st);
  const bits = [];
  const button = (name, cls, off = false) => {
    let [text, key] = LABELS[name];
    if (name === 'done' && m.phase === 'peeked') text = m.power === 'look' && l.do.includes('swap') ? 'Leave it' : 'Got it';
    return `<button class="btn ${cls}${D.armed === name ? ' armed' : ''}" data-g="${name}" ${off || D.sent ? 'disabled' : ''}>${text}<kbd>${key}</kbd></button>`;
  };
  let btns = '';
  let shouts = '';
  if (l) {
    const say = prompt(st);
    if (say) bits.push(`<span><b>${say}</b></span>`);
    else if (m.caller === st.me) bits.push('<span>You called <b>KABOM</b>. Your cards are frozen. Fingers crossed</span>');
    else bits.push('<span>Not your turn, but you can still shout</span>');
    if (l.do) {
      bits.push('<span class="timer-text" id="my-timer"></span>');
      const main = { turn: 'draw', drawn: l.do.includes('use') ? 'use' : 'keep', power: l.do[0], peeked: l.do.includes('swap') ? 'swap' : 'done' }[m.phase];
      btns = l.do.map((a) => button(a, a === 'give' || a === main ? 'act-raise' : a === 'kabom' ? 'act-fold' : 'act-check')).join('');
    }
    if (m.caller !== st.me) shouts = button('match', 'kb-match', !l.match) + button('mine', 'kb-take', !l.mine);
  } else if (live && playing(seat)) {
    const done = m.ready.includes(st.me);
    if (m.phase === 'memorize') {
      bits.push(`<span>${done ? 'Waiting for the others' : '<b>Remember these two.</b> Low is good'}</span>`);
      btns = done ? '' : '<button class="btn primary" data-g="ready">Got them<kbd>↵</kbd></button>';
    } else if (m.phase === 'reveal') {
      const row = m.result.rows[st.me];
      if (row) bits.push(`<span>You had <b>${num(row.total)}</b>${row.penalty ? ` plus a ${row.penalty}-point penalty` : ''} · ${plural(row.score, 'point')} so far</span>`);
      btns = `<button class="btn primary" data-g="ready" ${done ? 'disabled' : ''}>${done ? 'Waiting for the others' : m.round >= m.rounds ? 'See final scores' : 'I\'m ready'}<kbd>↵</kbd></button>`;
    }
  }
  const [more, extra] = idleDock(st, ctx.me(st), playing(seat), 'You\'re out of this game');
  bits.push(...more);
  btns = extra.join('') || btns;
  setHTML($('#kb-actions'), btns);
  setHTML($('#kb-shouts'), shouts);
  setHTML($('#kb-status'), bits.join('<span class="zero">·</span>'));
  const showCards = live && playing(seat);
  setHTML($('#kb-mine'), showCards ? gridHTML(st, seat, true) : '');
  setHTML($('#kb-drawn'), showCards && m.drawn != null ? `<div class="kb-new">${faceHTML(m.drawn, 'fresh')}<small>you drew</small></div>` : '');
  $('.kb-cards').classList.toggle('hidden', !showCards);
  ctx.tick();
}

// ----------------------------------------------------------------- timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = st.match;
  const live = isLive(st);
  const clock = live ? m.giving?.pid || m.turn : null;
  for (const [id, el] of D.seatEls) {
    const on = clock === id && m.deadline && m.turn_started;
    setRing(el, on ? m.deadline : null, on ? m.turn_started : null, now);
  }
  const mt = $('#my-timer');
  if (!mt) return;
  if (!live || !m.deadline || !st.legal?.do) { mt.textContent = ''; return; }
  const left = Math.max(0, Math.ceil((m.deadline - now) / 1000));
  mt.textContent = `${left}s`;
  mt.classList.toggle('hurry', left <= 5);
  const key = `${m.round}:${m.seq}`;
  if (left <= 5 && left > 0 && D.hurried !== key) { D.hurried = key; sfx.hurry(); }
}

export function layout() {
  const wrap = $('#table-wrap');
  const table = $('#table');
  if (!wrap || !table) return;
  // the rim stands outside the table, so it needs some room of its own
  const low = wrap.clientHeight < 300 && wrap.clientWidth > 560;
  const rim = low ? 26 : wrap.clientWidth < 720 ? 40 : 62;
  table.style.width = `${Math.min(1080, wrap.clientWidth - rim)}px`;
  table.style.height = `${Math.min(620, wrap.clientHeight - rim)}px`;
  table.classList.toggle('low', low);
  arrange();
}

// ----------------------------------------------------------------- input
export function onClick(t) {
  if (t.dataset.owner) { tap(t.dataset.owner, Number(t.dataset.card)); return true; }
  const g = t.dataset.g;
  if (g === 'back') { ctx.send({ t: 'back' }); return true; }
  if (g === 'reset-scores') { ctx.ask('Reset everyone\'s wins to zero?').then((ok) => ok && ctx.send({ t: 'reset' })); return true; }
  if (LABELS[g] || g === 'ready') { act(g); return true; }
  return false;
}

export function onKey(e) {
  const st = D.st;
  if (e.typing || !st?.match) return false;
  const k = e.key.toLowerCase();
  if (k === 'escape') { clearPick(); render(st); return true; }
  if (k === 'enter' && ['memorize', 'reveal'].includes(st.match.phase) && playing(mySeat(st)) && !st.match.ready.includes(st.me)) { act('ready'); return true; }
  if (!st.legal) return false;
  if (/^[1-9]$/.test(k) && has(mySeat(st), Number(k) - 1)) { tap(st.me, Number(k) - 1); return true; }
  const name = ['match', 'mine', ...(st.legal.do || [])].find((a) => LABELS[a][1].toLowerCase() === k);
  if (!name) return false;
  act(name);
  return true;
}

// ----------------------------------------------------------------- drawer & modal hooks
export const extraTab = {
  label: 'Rules',
  html(st) {
    const pen = st.room.settings.penalty;
    return `<div class="kb-guide">
      <h3>The aim</h3><p>End with the lowest total in front of you. Everyone has four face-down cards and sees only the bottom two, once, at the start.</p>
      <h3>Your turn</h3><p>Draw a card. Swap it for one of yours, and the old one goes face up on the pile. Or just discard it.</p>
      <h3>Any time, on anyone's turn</h3>
      <p><b>MATCH!</b> If a card has the same face as the top of the pile, throw it on top. It can be yours, or somebody else's if you remember where it is, and then you hand them one of yours. Wrong? The card is shown to everyone and you take a penalty card. A matched card can't be matched again.</p>
      <p><b>MINE!</b> Take the top of the pile in place of one of your cards. Not a card you put there yourself.</p>
      <p>First shout wins. Being too slow costs nothing.</p>
      <h3>Action cards</h3>
      <p>They only work on the turn you draw them. <b>Peek:</b> look at any one card. <b>Swap:</b> trade one of yours for a rival's, both blind. <b>Peek &amp; Swap:</b> look at any card, then swap it if you like.</p>
      <h3>Calling KABOM</h3><p>At the start of your turn, instead of drawing. Your cards freeze: nobody can touch them and you can't shout. Everyone else gets one more turn, then all cards flip.${pen ? ` If you aren't lowest, you add ${pen} points. If you tie for lowest, you win.` : ' If you tie for lowest, you win.'}</p>
      <h3>What cards are worth</h3><p>Numbers count their value. There are two 0s and two −1s. Action cards count 11, so don't get stuck with one.</p>
      <h3>Controls</h3><p>Tap a card then press a button, or press the button first and tap the card after.</p>
    </div>`;
  },
};

export function playerRow(p) {
  const status = [p.away ? 'away · auto-playing' : '', p.spectating ? 'watching' : ''];
  return { status, nums: `<div>${p.score != null ? plural(p.score, 'pt') : '&nbsp;'}</div><div class="zero">${plural(p.wins || 0, 'win')}</div>` };
}

export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${plural(r.wins || 0, 'win')}</div>` };
}

export function hostButtons(st) { return matchHostButtons(st); }

export function overModal(st) {
  const m = st.match;
  if (!m) return null;
  const w = m.winners.map((x) => esc(ctx.nameOf(x, st))).join(' & ');
  const rows = (m.placings || []).map((pid, i) => {
    const seat = seatOf(st, pid);
    const by = m.history.map((h) => (h[pid] != null ? num(h[pid]) : '–')).join(' · ');
    return `<tr class="${m.winners.includes(pid) ? 'first' : ''}"><td>${MEDAL(i)} ${esc(ctx.nameOf(pid, st))}</td><td>${seat.left ? 'left' : by}</td><td>${num(seat.score)}</td></tr>`;
  }).join('');
  return {
    key: `${st.room.code}-kabom-${st.room.game_no}`,
    html: `<div class="trophy">${w ? '🏆' : '💥'}</div><h2>${w ? `${w} ${m.winners.length > 1 ? 'share it' : 'wins'}!` : 'Game ended'}</h2>
      <p class="sub">Game ${st.room.game_no} · lowest score wins</p>
      <table class="standings"><thead><tr><th>Player</th><th>By round</th><th>Total</th></tr></thead><tbody>${rows}</tbody></table>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return isLive(st) && playing(mySeat(st)) ? 'Leave the room? Your cards leave the game.' : 'Leave the room?';
}
