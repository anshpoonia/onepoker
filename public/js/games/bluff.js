// Bluff table UI. Mounted by the shell (app.js) while the room plays Bluff.
import { $, esc, hue, initials, setHTML, cardHTML, miniCard } from '../util.js';
import { seatPoint, orderedPlayers, fitTable, setRing, POD_HTML } from '../table.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { verifyCommitment } from '../fair.js';
import { matchHostButtons, idleDock, plural } from '../match.js';

const RANKS = '23456789TJQKA';
const LABEL = (r) => (r === 'T' ? '10' : r);
const PLURAL = { 2: 'twos', 3: 'threes', 4: 'fours', 5: 'fives', 6: 'sixes', 7: 'sevens', 8: 'eights', 9: 'nines', T: 'tens', J: 'jacks', Q: 'queens', K: 'kings', A: 'aces' };
const SINGLE = { 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine', T: 'ten', J: 'jack', Q: 'queen', K: 'king', A: 'ace' };
const ORD = (n) => ({ 1: '1st', 2: '2nd', 3: '3rd' }[n] || `${n}th`);
const MEDAL = (n) => ({ 1: '🥇', 2: '🥈', 3: '🥉' }[n] || '');
const claim = (n, r) => (n === 1 ? `one ${SINGLE[r]}` : `${n} ${PLURAL[r]}`);
const FLIP_START = 500; // ms before the challenged cards start turning over
const FLIP_STEP = 260; // ms between cards

export const meta = {
  id: 'bluff',
  title: 'Bluff',
  icon: '🃏',
  blurb: 'Deal the whole deck, put cards down face-down, say what they are. Lie. Call out the liars. Empty your hand to win.',
  players: '2–10 players',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Mode changes apply from the next game.',
  fields: [
    { key: 'play_to_last', label: 'Keep playing until one player is left (finishing order = placings)', short: 'Play until one is left', type: 'check', def: true },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 60, options: [[30, '30 sec'], [45, '45 sec'], [60, '60 sec'], [90, '90 sec'], [120, '2 min'], [0, 'No limit']] },
    { key: 'hints', label: 'Claim counter — show how many of the rank have been claimed vs. the 4 that exist', short: 'Claim counter', type: 'check', def: true, more: true },
  ],
  validate() { return null; },
};

const TABLE_HTML = `
  <div class="table-wrap" id="table-wrap">
    <div class="table bluff-table" id="table">
      <div class="rail"></div>
      <div class="felt">
        <div class="felt-mark">Bluff</div>
        <div class="center bz-center" id="bz-center"></div>
      </div>
      <div id="seats"></div>
    </div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner bz-dock">
    <div class="dock-status" id="bz-status"></div>
    <div class="rank-picker hidden" id="bz-ranks"></div>
    <div class="hand" id="bz-hand"></div>
    <div class="actions" id="bz-actions"></div>
  </div>`;

const PILLS_HTML = `
  <span class="pill" id="bz-pill-game"></span>
  <span class="pill subtle" id="bz-pill-info"></span>
  <span class="pill fair hidden" id="bz-pill-fair" title="Deal commitment">🔒</span>`;

let ctx = null;
let D = null;

function fresh() {
  return {
    st: null, seatEls: new Map(), portrait: false,
    sel: new Set(), claim: null, turnKey: null, sentFor: null, mine: { key: null, cards: [] },
    seen: {}, verified: {}, reveal: null, centerKey: '', hurried: null,
  };
}

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#table-wrap'), 'mirror', { table: 'oval', watch: true, pile: '.pile-cards', seats: '#seats .seat', cards: { '.table .card:not(.mini, .pile-cards *, .seat *)': 'flat' } });
  document.body.classList.toggle('four-color', !!c.storage.get('felt.fourColor', false));
  $('#bz-pill-fair').addEventListener('click', () => {
    const m = D.st?.match;
    if (m) ctx.toast(`Deal commitment: ${m.commitment.slice(0, 20)}… — every card is checked when the game ends`);
  });
  $('#bz-hand').addEventListener('dblclick', (e) => {
    const card = e.target.closest('[data-card]');
    if (!card) return;
    const rank = card.dataset.card[0];
    const mine = myCards(D.st);
    const all = mine.filter((c) => c[0] === rank);
    const allOn = all.every((c) => D.sel.has(c));
    for (const c of all) allOn ? D.sel.delete(c) : D.sel.add(c);
    renderDock(D.st);
  });
}

export function unmount() {
  document.body.classList.remove('four-color');
  D?.fx.close();
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  return D?.seatEls.get(pid);
}

export function title(st) {
  return st.legal ? '● Your turn' : null;
}

function myCards(st) {
  return st?.match?.players.find((p) => p.id === st.me)?.cards || [];
}
function mySeat(st) {
  return st?.match?.players.find((p) => p.id === st.me);
}
function inGame(seat) {
  return seat && seat.place == null && !seat.left;
}

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = st.match;
  const pm = prev?.game === 'bluff' ? prev.match : null;
  if (!m) return;
  if (m.phase !== 'over') D.seen[m.commitment] = true;

  // sounds
  if (pm && pm.commitment === m.commitment) {
    if (m.round === pm.round && m.actions.length > pm.actions.length) {
      const a = m.actions[m.actions.length - 1];
      if (a.pid !== st.me) (a.act === 'pass' ? sfx.check : sfx.card)();
    }
    if (m.phase === 'reveal' && pm.phase !== 'reveal') { sfx.liar(); setTimeout(() => sfx.slam(), 260); }
    if (m.phase === 'play' && pm.phase === 'play' && m.round > pm.round && pm.pile > 0) sfx.fold();
    if (m.places.length > pm.places.length) {
      const newest = m.places[m.places.length - 1];
      if (newest === st.me) sfx.win(); else sfx.chip();
    }
  } else if (prev && m.phase === 'play') {
    sfx.deal(4);
  }

  if (m.phase === 'reveal' && m.reveal) {
    const key = `${m.commitment}:${m.round}`;
    if (!D.reveal || D.reveal.key !== key) D.reveal = { key, start: Date.now(), flipped: 0, verdict: false };
  } else {
    D.reveal = null;
  }

  // keep the selection to cards I still hold
  const mine = new Set(myCards(st));
  for (const c of [...D.sel]) if (!mine.has(c)) D.sel.delete(c);

  if (st.legal) {
    const key = `${st.legal.round}:${st.legal.seq}`;
    if (D.turnKey !== key) {
      const wasMine = !!(prev?.game === 'bluff' && prev.legal);
      D.turnKey = key;
      D.sentFor = null;
      if (st.legal.lead) D.claim = null;
      if (!wasMine) ctx.yourTurn();
    }
  }

  if (m.phase === 'over' && m.fairness && !D.verified[m.commitment]) {
    D.verified[m.commitment] = 'pending';
    const seen = D.seen[m.commitment] ? m.commitment : null;
    const D0 = D;
    verifyCommitment(m.fairness, seen, 52).then((res) => {
      if (D !== D0) return;
      D.verified[m.commitment] = res;
      const hidden = (m.hidden || []).length ? ` · hidden cards were ${m.hidden.map(prettyCard).join(' ')}` : '';
      if (res.ok === true) ctx.addLocalLog(`🔒 Deal verified: all 52 cards match the shuffle locked in ${seen ? 'before dealing' : '(you joined mid-game)'}${hidden}`, 'fair');
      else if (res.ok === false) ctx.addLocalLog(`⚠️ Deal check FAILED — ${res.reason}`, 'warn');
      if (D.st) renderPills(D.st);
    });
  }
}

function prettyCard(c) {
  return `${LABEL(c[0])}${{ s: '♠', h: '♥', d: '♦', c: '♣' }[c[1]]}`;
}

export function onError() {
  if (D) D.sentFor = null;
}

// ===================================================================== actions
function chosenRank(st) {
  const l = st.legal;
  if (!l) return null;
  if (!l.lead) return l.rank;
  if (D.claim) return D.claim;
  const first = [...D.sel][0];
  return first ? first[0] : null;
}

function send(t, extra = {}) {
  const l = D.st?.legal;
  if (!l) return;
  const key = `${l.round}:${l.seq}`;
  if (D.sentFor === key) return;
  D.sentFor = key;
  if (!ctx.send({ t, seq: l.seq, round: l.round, ...extra })) { D.sentFor = null; return; }
  if (t === 'play') {
    sfx.deal(Math.min(4, extra.cards.length));
    // Remember what I really put down this round, so the claim counter can use it.
    const key = `${D.st.match.commitment}:${l.round}`;
    if (D.mine.key !== key) D.mine = { key, cards: [] };
    D.mine.cards.push(...extra.cards);
  }
  if (t === 'pass') sfx.check();
  renderDock(D.st);
}

function play() {
  const st = D.st;
  const l = st?.legal;
  if (!l) return;
  const cards = myCards(st).filter((c) => D.sel.has(c));
  if (!cards.length) { ctx.toast('Tap the cards you want to put down', 'err'); return; }
  const rank = chosenRank(st);
  if (l.play === false) { ctx.toast('You passed this round — call bluff or pass', 'err'); return; }
  if (l.lead && !rank) { ctx.toast('Pick the rank you\'re claiming', 'err'); return; }
  send('play', { cards, rank: l.lead ? rank : null });
}

function toggleCard(code) {
  if (D.sel.has(code)) D.sel.delete(code); else D.sel.add(code);
  sfx.clack();
  renderDock(D.st);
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
  const live = m && st.room.status === 'playing';
  $('#bz-pill-game').textContent = live ? `Game ${st.room.game_no} · Round ${m.round}` : st.room.game_no ? `Game ${st.room.game_no}` : 'Lobby';
  const mode = (live ? m.play_to_last : st.room.settings.play_to_last) ? 'play to the last' : 'first out wins';
  $('#bz-pill-info').textContent = live ? `${m.burned} discarded · ${mode}` : mode;
  const fair = $('#bz-pill-fair');
  if (m && st.room.status !== 'lobby') {
    fair.classList.remove('hidden');
    const v = D.verified[m.commitment];
    fair.textContent = v && v.ok === true ? '🔒 ✓' : v && v.ok === false ? '⚠️' : '🔒';
    fair.title = `Deal commitment\n${m.commitment}\n` + (v && v.ok === true ? 'Verified: all 52 cards match.' : 'The shuffled deck was locked in before dealing; every card is checked when the game ends.');
  } else {
    fair.classList.add('hidden');
  }
}

function lastActions(m) {
  const out = new Map();
  for (const a of m?.actions || []) out.set(a.pid, a);
  return out;
}

function renderSeats(st) {
  const m = st.match;
  const live = m && st.room.status === 'playing';
  const rv = m?.phase === 'reveal' ? m.reveal : null;
  const ordered = orderedPlayers(st);
  const n = ordered.length;
  const seen = new Set();
  const container = $('#seats');
  const acts = lastActions(m);
  const flipDone = rv ? ((FLIP_START + rv.cards.length * FLIP_STEP + 300) / 1000).toFixed(2) : 0;

  ordered.forEach((p, k) => {
    seen.add(p.id);
    let el = D.seatEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'seat bseat';
      el.dataset.id = p.id;
      el.innerHTML = `<div class="fan"></div>${POD_HTML}<div class="tag hidden"></div>`;
      container.appendChild(el);
      D.seatEls.set(p.id, el);
    }
    const pos = seatPoint(k, n);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;

    const seat = m?.players.find((x) => x.id === p.id);
    const isMe = p.id === st.me;
    el.classList.toggle('me', isMe);
    el.classList.toggle('turn', !!(live && m.phase === 'play' && m.turn === p.id));
    el.classList.toggle('passed', !!(live && m.phase === 'play' && (m.passed || []).includes(p.id)));
    el.classList.toggle('offline', !p.connected);
    el.classList.toggle('out', !!(m && st.room.status !== 'lobby' && (!seat || !inGame(seat))));
    el.classList.toggle('winner', !!(m && m.winner === p.id && m.phase === 'over'));

    const av = $('.avatar', el);
    av.style.setProperty('--h', hue(p.name));
    $('.avatar > span', av).textContent = initials(p.name);
    const icons = [p.host ? '<span title="Host">👑</span>' : '', !p.connected ? '<span title="Disconnected">📵</span>' : '', p.away && p.connected ? '<span title="Away — auto-playing">💤</span>' : ''].join('');
    setHTML($('.nm', el), `<span>${esc(p.name)}</span>${icons ? `<span class="icons">${icons}</span>` : ''}`);
    let stText;
    if (seat && st.room.status !== 'lobby') {
      if (seat.place) stText = `${MEDAL(seat.place)} ${ORD(seat.place)}`.trim();
      else if (seat.left) stText = 'Left';
      else stText = plural(seat.count, 'card');
    } else if (st.room.status === 'playing') stText = 'Watching';
    else stText = p.wins ? plural(p.wins, 'win') : 'Ready';
    $('.st', el).textContent = stText;

    // a little fan of card backs for everyone else's hand
    const fan = $('.fan', el);
    const count = seat && !isMe && st.room.status !== 'lobby' ? seat.count : 0;
    const show = Math.min(count, 6);
    const fanKey = `${show}|${m?.commitment}`;
    if (fan.dataset.key !== fanKey) {
      fan.dataset.key = fanKey;
      fan.innerHTML = Array.from({ length: show }, (_, i) => {
        const rot = (i - (show - 1) / 2) * 7;
        return `<div class="card back" style="transform:rotate(${rot.toFixed(1)}deg)"></div>`;
      }).join('');
    }

    // tag: what they did this round, or what happened at the reveal
    const tag = $('.tag', el);
    let html = '';
    let cls = '';
    let delay = '';
    const a = acts.get(p.id);
    if (rv && rv.taker === p.id) { html = `+${rv.count} cards`; cls = 'all-in late-tag'; delay = `${flipDone}s`; }
    else if (rv && rv.caller === p.id) { html = 'Bluff!'; cls = 'raise'; }
    else if (seat?.place && st.room.status !== 'lobby') { html = ORD(seat.place); cls = 'win'; }
    else if (live && m.phase === 'play' && a) {
      if (a.act === 'pass') { html = 'Pass'; cls = 'fold'; }
      else { html = `<span class="mini-claim">${a.n} × ${LABEL(a.rank)}</span>`; cls = m.last === p.id ? 'bid current' : 'bid'; }
    } else if (p.away && seat && inGame(seat) && live) { html = 'Away'; cls = 'fold'; }
    tag.className = `tag ${cls}${html ? '' : ' hidden'}`;
    const tagKey = delay ? `${D.reveal?.key}` : '';
    if (tag.dataset.rk !== tagKey) { tag.dataset.rk = tagKey; tag.style.animationDelay = delay; }
    setHTML(tag, html);
  });
  for (const [id, el] of D.seatEls) {
    if (!seen.has(id)) { el.remove(); D.seatEls.delete(id); }
  }
}

function rankBadge(r, cls = '') {
  return `<span class="rank-card ${cls}">${LABEL(r)}</span>`;
}

// Which way the last cards came from (an angle), so the 3D pile can catch them.
function pileSide() {
  const st = D.st;
  const last = st.match?.actions.filter((a) => a.act === 'play').pop();
  const k = orderedPlayers(st).findIndex((p) => p.id === last?.pid);
  return k < 0 ? -Math.PI / 2 : -Math.PI / 2 - (2 * Math.PI * k) / st.players.length;
}

function pileHTML(count) {
  const show = Math.min(count, 5);
  const backs = Array.from({ length: show }, (_, i) => `<div class="card back" style="transform:translate(${i * 2}px,${-i * 2}px) rotate(${(i % 2 ? 4 : -3) + i}deg)"></div>`).join('');
  return `<div class="pile" title="${plural(count, 'card')} face down"><div class="pile-cards" data-fx="pile" data-n="${count}" data-from="${pileSide().toFixed(2)}">${backs}</div><span class="pile-count">${count}</span></div>`;
}

function hintHTML(st) {
  const m = st.match;
  if (!st.room.settings.hints || !m.rank) return '';
  const word = PLURAL[m.rank];
  const inHand = myCards(st).filter((c) => c[0] === m.rank).length;
  const played = D.mine.key === `${m.commitment}:${m.round}` ? D.mine.cards : [];
  const known = inHand + played.filter((c) => c[0] === m.rank).length; // real ones I can account for
  const others = Math.max(0, m.pile - played.length); // claimed by everyone else
  const lies = others + known - 4;
  if (lies > 0) {
    const why = known ? `${others} ${word} claimed by others + ${known} you can account for` : `${others} ${word} claimed`;
    return `<div class="hint-line bad">${why}, only 4 exist — <b>at least ${lies} ${lies === 1 ? 'is a lie' : 'are lies'}</b></div>`;
  }
  const knownTxt = known ? ` · you know where ${known} ${known === 1 ? 'is' : 'are'}` : '';
  return `<div class="hint-line">${m.pile} ${word} claimed · 4 exist${knownTxt}</div>`;
}

function renderCenter(st) {
  const r = st.room;
  const m = st.match;
  const el = $('#bz-center');
  let html = '';
  let key = '';
  if (r.status === 'lobby' || !m) {
    const mode = r.settings.play_to_last ? 'play until one is left' : 'first one out wins';
    html = `${ctx.lobbyBox(st)}<div class="sub bz-rules">Whole deck dealt · A♠ leads · ${esc(mode)}</div>`;
    key = `lobby|${html}`;
  } else if (m.phase === 'over' || r.status === 'over') {
    const w = m.winner ? ctx.nameOf(m.winner, st) : null;
    const host = ctx.isHost(st);
    const hidden = (m.hidden || []).length ? `<div class="sub">Hidden all game: ${m.hidden.map(miniCard).join('')}</div>` : '';
    html = `<div class="dz-over">${w ? `<div class="trophy-sm">🏆</div><div class="big"><b>${esc(w)}</b> wins game ${r.game_no}!</div>` : '<div class="big">Game ended</div>'}
      ${hidden}
      ${host ? '<button class="btn primary small" data-act="start">Play again</button>' : '<div class="sub">Waiting for the host to start the next game</div>'}</div>`;
    key = `over|${html}`;
  } else if (m.phase === 'reveal' && m.reveal) {
    const rv = m.reveal;
    const caller = esc(ctx.nameOf(rv.caller, st));
    const accused = esc(ctx.nameOf(rv.player, st));
    const taker = esc(ctx.nameOf(rv.taker, st));
    const done = (FLIP_START + rv.cards.length * FLIP_STEP + 300) / 1000;
    const cards = rv.cards.map((c, i) => {
      const ok = c[0] === rv.rank;
      const d = ((FLIP_START + i * FLIP_STEP) / 1000).toFixed(2);
      return cardHTML(c, `flipin ${ok ? 'truth' : 'lie'}`).replace('class="card', `style="animation-delay:${d}s,${(Number(d) + 0.35).toFixed(2)}s" class="card`);
    }).join('');
    const verdict = rv.truthful
      ? `<b>${accused}</b> told the truth — <b>${taker}</b> picks up ${plural(rv.count, 'card')}`
      : `<b>${accused}</b> was bluffing! Picks up ${plural(rv.count, 'card')}`;
    const next = r.paused ? '<div class="sub">⏸ Paused by the host</div>'
      : r.next_round_at ? `<div class="sub late" style="animation-delay:${done.toFixed(2)}s">Next round in <span data-until="${r.next_round_at}">…</span></div>` : '';
    html = `<div class="stamp bluff">Bluff!</div>
      <div class="sub"><b>${caller}</b> calls it on <b>${accused}</b>'s ${esc(claim(rv.cards.length, rv.rank))}</div>
      <div class="reveal-cards">${cards}</div>
      <div class="verdict late ${rv.truthful ? 'good' : 'bad'}" style="animation-delay:${done.toFixed(2)}s">${verdict}</div>${next}`;
    key = `reveal|${m.commitment}|${m.round}|${r.paused}|${r.next_round_at}`;
  } else if (!m.rank) {
    const lead = esc(ctx.nameOf(m.turn, st));
    const ace = m.round === 1 && m.ace_led && m.turn === m.first ? ' <span class="zero">(holds the A♠)</span>' : '';
    const drawn = m.round === 1 && !m.ace_led ? '<div class="sub zero">The A♠ is hidden — the leader was drawn at random</div>' : '';
    html = `<div class="big">Round ${m.round}</div><div class="sub"><b>${lead}</b>${ace} leads — any rank</div>${drawn}`;
    if (r.paused) html += '<div class="sub">⏸ Paused — no turn timer</div>';
    key = `lead|${html}`;
  } else {
    const trail = m.actions.slice(-6).map((a) => {
      const who = esc(ctx.nameOf(a.pid, st));
      return a.act === 'pass' ? `<span class="trail-pass">${who} passed</span>` : `<span class="trail-play"><b>${who}</b> ${a.n}</span>`;
    }).join('<span class="arrow">›</span>');
    html = `<div class="round-rank">${rankBadge(m.rank)}<div><div class="rank-name">${PLURAL[m.rank]}</div><div class="sub">${plural(m.pile, 'card')} in the pile</div></div>${pileHTML(m.pile)}</div>
      <div class="claim-trail">${trail}</div>${hintHTML(st)}`;
    if (r.paused) html += '<div class="sub">⏸ Paused — no turn timer</div>';
    key = `round|${html}`;
  }
  if (key !== D.centerKey) {
    D.centerKey = key;
    el.innerHTML = html;
    ctx.tick();
  }
}

// ----------------------------------------------------------------- dock
function renderDock(st) {
  const m = st.match;
  const l = st.legal;
  const status = $('#bz-status');
  const actions = $('#bz-actions');
  const ranks = $('#bz-ranks');
  const p = ctx.me(st);
  const seat = mySeat(st);
  const cards = myCards(st);
  const bits = [];
  let btns = '';

  if (l && m) {
    const pending = D.sentFor === `${l.round}:${l.seq}`;
    const dis = pending ? 'disabled' : '';
    const n = cards.filter((c) => D.sel.has(c)).length;
    const rank = chosenRank(st);
    const canPlay = l.play !== false;
    if (!canPlay) bits.push('<span><b>You passed this round</b> — you can\'t add cards now, but you can still call bluff</span>');
    else bits.push(l.lead ? '<span><b>Your lead</b> — pick cards, say what they are</span>' : `<span><b>Your turn</b> — more ${PLURAL[l.rank]}, pass, or call bluff</span>`);
    bits.push('<span class="timer-text" id="my-timer"></span>');
    const label = n ? `Play ${rank ? claim(n, rank) : `${n}…`}` : 'Select cards';
    if (canPlay) btns += `<button class="btn act-raise" data-g="play" ${!n || !rank || pending ? 'disabled' : ''}>${esc(label)}<kbd>↵</kbd></button>`;
    if (l.pass) btns += `<button class="btn act-check" data-g="pass" ${dis}>Pass<kbd>P</kbd></button>`;
    if (l.call) btns += `<button class="btn act-fold" data-g="call" ${dis}>Bluff!<kbd>B</kbd></button>`;
    if (l.lead) {
      ranks.classList.remove('hidden');
      const counts = {};
      for (const c of cards) counts[c[0]] = (counts[c[0]] || 0) + 1;
      setHTML(ranks, `<span class="rp-label">Say:</span>${[...RANKS].map((r) => `<button class="rank-btn${rank === r ? ' on' : ''}" data-rank="${r}" title="Claim ${PLURAL[r]}">${LABEL(r)}${counts[r] ? `<i class="have">${counts[r]}</i>` : ''}</button>`).join('')}`);
    } else {
      ranks.classList.add('hidden');
    }
  } else {
    ranks.classList.add('hidden');
    if (m && st.room.status === 'playing' && seat?.place) {
      bits.push(`<span>You finished <b>${ORD(seat.place)}</b> ${MEDAL(seat.place)} — enjoy the show</span>`);
    } else if (m && st.room.status === 'playing' && inGame(seat) && m.phase === 'play') {
      bits.push(`<span>Waiting for <b>${esc(ctx.nameOf(m.turn, st))}</b></span>`);
      if (cards.length) bits.push('<span class="zero">tap cards to get ready</span>');
    }
    const [more, extra] = idleDock(st, p, inGame(seat), 'You\'re out of this game');
    bits.push(...more);
    btns = extra.join('');
  }
  setHTML(actions, btns);
  setHTML(status, bits.join('<span class="zero">·</span>'));
  renderHand(st, cards);
  ctx.tick();
}

function renderHand(st, cards) {
  const box = $('#bz-hand');
  const live = st.room.status !== 'lobby' && cards.length > 0;
  box.classList.toggle('hidden', !live);
  if (!live) { setHTML(box, ''); return; }
  const cw = parseFloat(getComputedStyle(box).getPropertyValue('--cw-hand')) || 52;
  const W = Math.max(200, box.clientWidth || 600);
  const n = cards.length;
  const min = cw * 0.42;
  const rows = n > 1 && (n - 1) * min + cw > W ? 2 : 1;
  const perRow = Math.ceil(n / rows);
  const step = perRow > 1 ? Math.max(cw * 0.3, Math.min(cw + 6, (W - cw) / (perRow - 1))) : cw;
  const overlap = (step - cw).toFixed(1);
  const groups = rows === 1 ? [cards] : [cards.slice(0, perRow), cards.slice(perRow)];
  const rank = st.legal?.lead ? chosenRank(st) : st.legal?.rank;
  const html = groups.map((g) => `<div class="hand-row">${g.map((c, i) => {
    const cls = [D.sel.has(c) ? 'sel' : '', rank && c[0] === rank ? 'match' : ''].join(' ');
    return cardHTML(c, cls).replace('<div class="card', `<div data-card="${c}" style="margin-left:${i ? overlap : 0}px" class="card`);
  }).join('')}</div>`).join('');
  setHTML(box, html);
}

// ----------------------------------------------------------------- timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = st.match;
  const live = m && st.room.status === 'playing' && m.phase === 'play';
  for (const [id, el] of D.seatEls) {
    const on = live && m.turn === id && m.deadline && m.turn_started;
    setRing(el, on ? m.deadline : null, on ? m.turn_started : null, now);
  }
  const mt = $('#my-timer');
  if (mt) {
    if (live && m.deadline && st.legal) {
      const left = Math.max(0, Math.ceil((m.deadline - now) / 1000));
      mt.textContent = `${left}s`;
      mt.classList.toggle('hurry', left <= 5);
      const key = `${m.round}:${m.seq}`;
      if (left <= 5 && left > 0 && D.hurried !== key) { D.hurried = key; sfx.hurry(); }
    } else {
      mt.textContent = '';
    }
  }
  const rv = D.reveal;
  const res = st.match?.reveal;
  if (rv && res) {
    const elapsed = Date.now() - rv.start;
    const flipped = Math.max(0, Math.min(res.cards.length, Math.floor((elapsed - FLIP_START) / FLIP_STEP) + 1));
    if (flipped > rv.flipped) { rv.flipped = flipped; sfx.card(); }
    if (!rv.verdict && elapsed > FLIP_START + res.cards.length * FLIP_STEP + 300) {
      rv.verdict = true;
      if (res.taker === st.me) sfx.lose();
      else if ((res.truthful && res.player === st.me) || (!res.truthful && res.caller === st.me)) sfx.gain();
      else sfx.slam();
    }
  }
}

let lastW = 0;
export function layout() {
  const wrap = $('#table-wrap');
  const table = $('#table');
  if (!wrap || !table) return;
  const { portrait } = fitTable(wrap, table, { reserve: 170 });
  const w = $('#bz-hand')?.clientWidth || 0;
  if (portrait !== D.portrait || Math.abs(w - lastW) > 8) {
    D.portrait = portrait;
    lastW = w;
    if (D.st) { renderSeats(D.st); renderHand(D.st, myCards(D.st)); }
  }
}

// ----------------------------------------------------------------- input
export function onClick(t) {
  if (t.dataset.card) { toggleCard(t.dataset.card); return true; }
  if (t.dataset.rank) { D.claim = t.dataset.rank; renderDock(D.st); return true; }
  switch (t.dataset.g) {
    case 'play': play(); return true;
    case 'pass': send('pass'); return true;
    case 'call': send('call'); return true;
    case 'back': ctx.send({ t: 'back' }); return true;
    case 'reset-scores':
      if (confirm('Reset everyone\'s wins to zero?')) ctx.send({ t: 'reset' });
      return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.typing) return false;
  const l = D.st?.legal;
  const k = e.key.toLowerCase();
  if (k === 'escape' && D.sel.size) { D.sel.clear(); renderDock(D.st); return true; }
  if (!l) return false;
  if (k === 'enter') play();
  else if (k === 'p' && l.pass) send('pass');
  else if (k === 'b' && l.call) send('call');
  else if (l.lead && (RANKS.toLowerCase().includes(k) || k === '0')) {
    D.claim = k === '0' ? 'T' : k.toUpperCase();
    renderDock(D.st);
  } else return false;
  return true;
}

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p) {
  const status = [
    p.away ? 'away · auto-playing' : '',
    p.spectating ? 'watching' : '',
    p.place ? `finished ${ORD(p.place)}` : '',
  ];
  const cards = p.cards != null && !p.place ? `🂠 ${p.cards}` : '';
  const score = `${plural(p.wins || 0, 'win')}${p.lasts ? ` · ${p.lasts} last` : ''}`;
  return { status, nums: `<div>${cards || '&nbsp;'}</div><div class="zero">${score}</div>` };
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

export function onPref(name, value) {
  if (name !== 'fourColor') return;
  ctx.storage.set('felt.fourColor', value);
  document.body.classList.toggle('four-color', value);
}

export function overModal(st) {
  const m = st.match;
  if (!m) return null;
  const w = m.winner ? ctx.nameOf(m.winner, st) : null;
  const rows = (m.placings || []).map((pid, i) => {
    const seat = m.players.find((x) => x.id === pid);
    const row = st.standings.find((r) => r.id === pid);
    let note = '';
    if (seat?.left) note = 'left';
    else if (seat?.place && seat.cards?.length) note = `stuck with ${plural(seat.cards.length, 'card')}`;
    else if (!seat?.place) note = plural(seat?.count ?? 0, 'card');
    const place = seat?.place ? `${MEDAL(seat.place) || `${seat.place}.`}` : `${i + 1}.`;
    return `<tr class="${i === 0 && w ? 'first' : ''}"><td>${place} ${esc(ctx.nameOf(pid, st))}</td><td>${esc(note)}</td><td>${row?.wins ?? 0}</td></tr>`;
  }).join('');
  const hidden = (m.hidden || []).length ? `<p class="sub">Hidden all game: ${m.hidden.map(miniCard).join('')}</p>` : '';
  return {
    key: `${st.room.code}-bluff-${st.room.game_no}-${m.winner}`,
    html: `<div class="trophy">${w ? '🏆' : '🃏'}</div><h2>${w ? `${esc(w)} wins!` : 'Game ended'}</h2>
      <p class="sub">Game ${st.room.game_no} · ${m.round} rounds</p>
      <table class="standings"><thead><tr><th>Player</th><th></th><th>Total wins</th></tr></thead><tbody>${rows}</tbody></table>${hidden}`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  const seat = mySeat(st);
  return st.room.status === 'playing' && inGame(seat)
    ? 'Leave the room? Your cards leave the game.'
    : 'Leave the room?';
}
