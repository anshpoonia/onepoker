// Texas Hold'em table UI. Mounted by the shell (app.js) while the room plays poker.
import { $, $$, fmt, esc, hue, initials, setHTML, cardHTML, miniCard } from '../util.js';
import { seatPoint, orderedPlayers, fitTable, setRing, POD_HTML } from '../table.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { verifyHand } from '../fair.js';
import { chipNums, departedChipRow, giveActions, submitGive, standingsTable } from '../chips.js';

const ACTION_LABEL = { fold: 'Fold', check: 'Check', call: 'Call', bet: 'Bet', raise: 'Raise', 'all-in': 'All-in', SB: 'SB', BB: 'BB' };

export const meta = {
  id: 'poker',
  title: "Texas Hold'em",
  icon: '♠',
  blurb: 'No-limit poker with play chips. Blinds, side pots, all-ins — the real rules.',
  players: '2–10 players',
  endConfirm: 'End the game now? Any hand in progress is cancelled and everyone gets their bets back.',
  resetConfirm: 'Start a new game? Everyone goes back to the starting stack.',
  hostHint: 'Blind changes apply from the next hand.',
  fields: [
    { key: 'starting_stack', label: 'Starting chips', short: 'Buy-in / rebuy', type: 'number', min: 1, def: 1000 },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 30, options: [[15, '15 sec'], [30, '30 sec'], [45, '45 sec'], [60, '60 sec'], [120, '2 min'], [0, 'No limit']] },
    { key: 'small_blind', label: 'Small blind (big blind is double)', short: 'Small blind (BB = 2×)', type: 'number', min: 1, def: 5 },
    { key: 'ante', label: 'Ante', type: 'number', min: 0, def: 0, more: true },
    { key: 'blind_up_minutes', label: 'Blinds double every', short: 'Blinds double', type: 'select', def: 0, more: true, options: [[0, 'Never'], [10, '10 min'], [15, '15 min'], [20, '20 min'], [30, '30 min'], [45, '45 min']] },
    { key: 'allow_rebuy', label: 'Allow rebuys — busted players can buy back in for the starting stack', short: 'Allow rebuys', type: 'check', def: false, more: true },
    { key: 'auto_deal', label: 'Deal the next hand automatically (otherwise the table waits until everyone taps Ready)', short: 'Auto-deal next hand', type: 'check', def: false, more: true },
  ],
  validate(s) {
    if (!(s.starting_stack > 0 && s.small_blind > 0 && Number.isInteger(s.small_blind))) return 'Chips and blinds must be positive whole numbers';
    return null;
  },
};

const TABLE_HTML = `
  <div class="table-wrap" id="table-wrap">
    <div class="table" id="table">
      <div class="rail"></div>
      <div class="felt">
        <div class="felt-mark">Felt</div>
        <div class="center">
          <div class="pot" id="pot"></div>
          <div class="board" id="board"></div>
          <div class="center-msg" id="center-msg"></div>
        </div>
      </div>
      <div id="bets"></div>
      <div id="seats"></div>
      <div class="dealer-btn hidden" id="dealer-btn">D</div>
    </div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner">
    <div class="dock-status" id="dock-status"></div>
    <div class="raise-panel hidden" id="raise-panel">
      <div class="raise-hint" id="raise-hint"></div>
      <div class="presets" id="presets"></div>
      <div class="raise-row">
        <input type="range" id="raise-slider" aria-label="Raise amount">
        <input type="number" id="raise-input" inputmode="numeric" aria-label="Raise to">
      </div>
    </div>
    <div class="actions" id="actions"></div>
  </div>`;

const PILLS_HTML = `
  <span class="pill" id="pill-blinds">Blinds —</span>
  <span class="pill subtle" id="pill-hand"></span>
  <span class="pill warn hidden" id="pill-blindup"></span>
  <span class="pill fair hidden" id="pill-fair" title="Shuffle commitment">🔒</span>`;

let ctx = null;
let P = null;

function fresh() {
  return {
    st: null, raiseOpen: false, raiseTo: 0, raiseKey: null, pre: null, sentFor: null,
    commitments: {}, verified: {}, centerHTML: '', hurried: null,
    seatEls: new Map(), betEls: new Map(), portrait: false,
  };
}

export function mount(c) {
  ctx = c;
  P = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  P.fx = open3D($('#table-wrap'), 'mirror', { table: 'oval', watch: true, chips: '.chip-ico', puck: '#dealer-btn', seats: '#seats .seat', cards: { '#board .card': 'flat', '.seat-cards .card': 'seat' } });
  document.body.classList.toggle('four-color', !!c.storage.get('felt.fourColor', false));
  document.body.classList.toggle('pk-keep', !!c.storage.get('felt.keepFolded', true));
  const slider = $('#raise-slider');
  slider.addEventListener('input', () => setRaise(slider.value));
  $('#raise-input').addEventListener('input', (e) => {
    const v = Number(e.target.value);
    if (P.st?.legal?.raise && v >= P.st.legal.raise.min && v <= P.st.legal.raise.max) setRaise(v, true);
  });
  // Once the typing is done, snap the box to the amount that will really be sent (never below the minimum).
  $('#raise-input').addEventListener('change', (e) => { setRaise(e.target.value, true); e.target.value = P.raiseTo; });
  $('#pill-fair').addEventListener('click', () => {
    const h = P.st?.hand;
    if (h) ctx.toast(`Shuffle commitment for hand #${h.number}: ${h.commitment.slice(0, 20)}…`);
  });
}

export function unmount() {
  document.body.classList.remove('four-color', 'pk-keep');
  P?.fx.close();
  P = null;
  ctx = null;
}

export function seatEl(pid) {
  return P?.seatEls.get(pid);
}

export function title(st) {
  return st.legal ? '● Your turn' : null;
}

// ===================================================================== state
export function onState(st, prev) {
  P.st = st;
  const h = st.hand;
  const ph = prev?.game === 'poker' ? prev.hand : null;

  if (h && !P.commitments[h.number] && h.phase !== 'complete') P.commitments[h.number] = h.commitment;

  if (h && (!ph || ph.number !== h.number)) {
    P.pre = null;
    P.raiseOpen = false;
    if (prev) sfx.deal(2);
  } else if (h && ph) {
    if (h.board.length > ph.board.length) sfx.card();
    const changed = h.players.find((p) => {
      const q = ph.players.find((x) => x.id === p.id);
      return q && p.last_action && p.last_action !== q.last_action && !['SB', 'BB'].includes(p.last_action);
    });
    if (changed) {
      const a = changed.last_action;
      if (a === 'check') sfx.check();
      else if (a === 'fold') sfx.fold();
      else if (a === 'all-in') sfx.allin();
      else sfx.chip();
    }
    if (h.phase === 'complete' && ph.phase !== 'complete') {
      const iWon = h.results.some((r) => r.winners.includes(st.me));
      if (iWon) sfx.win(); else setTimeout(() => sfx.chip(), 150);
    }
    if (ph.street !== h.street && P.pre && P.pre.kind !== 'callany') P.pre = null;
  }
  if (P.pre && h && (P.pre.hand !== h.number || ((P.pre.kind === 'check' || P.pre.kind === 'call') && h.current_bet !== P.pre.bet))) {
    P.pre = null;
  }

  const myTurn = !!st.legal;
  const wasMyTurn = !!(prev?.game === 'poker' && prev.legal);
  if (myTurn) {
    const key = `${st.legal.hand}:${st.legal.seq}`;
    if (P.raiseKey !== key) {
      P.raiseKey = key;
      P.raiseOpen = false;
      P.raiseTo = st.legal.raise ? st.legal.raise.min : 0;
      P.sentFor = null;
    }
    if (!wasMyTurn && !tryPreAction(st)) ctx.yourTurn();
  }

  if (h && h.phase === 'complete' && h.fairness && !P.verified[h.number]) {
    P.verified[h.number] = 'pending';
    const seen = P.commitments[h.number];
    const P0 = P;
    verifyHand(h.fairness, seen).then((res) => {
      if (P !== P0) return;
      P.verified[h.number] = res;
      if (res.ok === true) {
        ctx.addLocalLog(`🔒 Hand #${h.number}: ${res.count} revealed cards match the shuffle committed ${seen ? 'before the deal' : '(joined mid-hand)'}`, 'fair');
      } else if (res.ok === false) {
        ctx.addLocalLog(`⚠️ Hand #${h.number}: shuffle check FAILED — ${res.reason}`, 'warn');
      }
      if (P.st) renderPills(P.st);
    });
  }
}

export function onError() {
  if (P) P.sentFor = null;
}

function tryPreAction(st) {
  const pre = P.pre;
  const l = st.legal;
  if (!pre || !l) return false;
  let action = null;
  if (pre.kind === 'checkfold') action = l.check ? 'check' : 'fold';
  else if (pre.kind === 'check') action = l.check ? 'check' : null;
  else if (pre.kind === 'call') action = l.call > 0 ? 'call' : l.check ? 'check' : null;
  else if (pre.kind === 'callany') action = l.call > 0 ? 'call' : 'check';
  P.pre = null;
  if (!action) return false;
  setTimeout(() => {
    if (P?.st?.legal && P.st.legal.seq === l.seq && P.st.legal.hand === l.hand) sendAct(action);
  }, 350);
  return true;
}

function sendAct(action, amount) {
  const l = P.st?.legal;
  if (!l) return;
  const key = `${l.hand}:${l.seq}`;
  if (P.sentFor === key) return;
  P.sentFor = key;
  const msg = { t: 'act', action, seq: l.seq, hand: l.hand };
  if (amount != null) msg.amount = amount;
  if (!ctx.send(msg)) {
    P.sentFor = null;
    return;
  }
  P.raiseOpen = false;
  renderDock(P.st);
}

// ===================================================================== render
export function render(st) {
  P.st = st;
  renderPills(st);
  renderTable(st);
  renderDock(st);
}

function renderPills(st) {
  const h = st.hand;
  const s = st.room.settings;
  const live = h && h.phase !== 'complete';
  const sb = live ? h.sb : s.small_blind;
  const bb = live ? h.bb : s.big_blind;
  const ante = live ? h.ante : s.ante;
  $('#pill-blinds').textContent = `Blinds ${fmt(sb)}/${fmt(bb)}${ante ? ` · ante ${fmt(ante)}` : ''}`;
  $('#pill-hand').textContent = st.room.hand_no ? `Hand #${st.room.hand_no}` : 'Lobby';
  const fair = $('#pill-fair');
  if (h) {
    fair.classList.remove('hidden');
    const v = P.verified[h.number];
    fair.textContent = v && v.ok === true ? '🔒 ✓' : v && v.ok === false ? '⚠️' : '🔒';
    fair.title = `Hand #${h.number} shuffle commitment\n${h.commitment}\n` +
      (v && v.ok === true ? `Verified: ${v.count} revealed cards match.` : 'The deck was locked in before the deal; shown cards are verified when the hand ends.');
  } else {
    fair.classList.add('hidden');
  }
}

function renderTable(st) {
  const h = st.hand;
  const hp = new Map((h?.players || []).map((p) => [p.id, p]));
  const complete = h?.phase === 'complete';
  const winners = new Set();
  if (complete) h.results.forEach((r) => r.winners.forEach((w) => winners.add(w)));
  const winningCards = new Set();
  if (complete && h.showdown) for (const id of winners) (hp.get(id)?.best5 || []).forEach((c) => winningCards.add(c));

  const ordered = orderedPlayers(st);
  const n = ordered.length;
  const seen = new Set();
  const container = $('#seats');

  ordered.forEach((p, k) => {
    seen.add(p.id);
    let el = P.seatEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'seat';
      el.dataset.id = p.id;
      el.innerHTML = `<div class="seat-cards"></div>${POD_HTML}<div class="tag hidden"></div><div class="hand-name hidden"></div>`;
      container.appendChild(el);
      P.seatEls.set(p.id, el);
    }
    const pos = seatPoint(k, n);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;

    const x = hp.get(p.id);
    el.classList.toggle('me', p.id === st.me);
    el.classList.toggle('turn', !!h && h.to_act === p.id);
    el.classList.toggle('folded', !!x && x.folded);
    el.classList.toggle('offline', !p.connected);
    el.classList.toggle('out', !x && (p.sitting_out || p.busted));
    el.classList.toggle('winner', winners.has(p.id));
    el.classList.toggle('ready', !!st.room.deal_wait && (st.room.ready || []).includes(p.id));

    const av = $('.avatar', el);
    av.style.setProperty('--h', hue(p.name));
    $('.avatar > span', av).textContent = initials(p.name);
    const icons = [p.host ? '<span title="Host">👑</span>' : '', !p.connected ? '<span title="Disconnected">📵</span>' : ''].join('');
    setHTML($('.nm', el), `<span>${esc(p.name)}</span>${icons ? `<span class="icons">${icons}</span>` : ''}`);
    $('.st', el).textContent = p.busted && !x ? 'Busted' : fmt(p.stack);

    let cards = [];
    let cardKey = '';
    if (x) {
      cards = x.cards ? x.cards : [null, null];
      const hl = complete && h.showdown && winners.has(p.id);
      cardKey = `${h.number}|${cards.join(',')}|${hl}|${[...winningCards].join(',')}`;
    }
    const cardsEl = $('.seat-cards', el);
    if (cardsEl.dataset.key !== cardKey) {
      const newHand = cardsEl.dataset.hand !== String(h?.number);
      cardsEl.dataset.key = cardKey;
      cardsEl.dataset.hand = String(h?.number ?? '');
      cardsEl.innerHTML = cards.map((c, i) => {
        let cls = newHand ? 'deal' : '';
        if (c && complete && h.showdown && winners.has(p.id)) cls += winningCards.has(c) ? ' hl' : ' dim';
        return cardHTML(c, cls).replace('class="card', `style="animation-delay:${newHand ? (k * 0.05 + i * 0.12).toFixed(2) : 0}s" class="card`);
      }).join('');
    }

    const tag = $('.tag', el);
    let tagText = '';
    let tagCls = '';
    if (x && complete && winners.has(p.id)) {
      tagText = `Win +${fmt(x.won)}`;
      tagCls = 'win';
    } else if (x && x.last_action) {
      tagText = ACTION_LABEL[x.last_action] || x.last_action;
      tagCls = x.last_action === 'SB' || x.last_action === 'BB' ? 'blind' : x.last_action.toLowerCase();
    } else if (!x) {
      if (p.leaving) tagText = 'Leaving';
      else if (p.busted) tagText = 'Out';
      else if (p.sitting_out) tagText = p.away === 'disconnected' ? 'Away' : 'Sitting out';
      tagCls = 'fold';
    }
    tag.className = `tag ${tagCls}${tagText ? '' : ' hidden'}`;
    if (tag.textContent !== tagText) tag.textContent = tagText;

    const hn = $('.hand-name', el);
    const showName = x && x.hand_name && x.shown && complete;
    hn.classList.toggle('hidden', !showName);
    if (showName) hn.textContent = x.hand_name;
  });
  for (const [id, el] of P.seatEls) {
    if (!seen.has(id)) { el.remove(); P.seatEls.delete(id); }
  }

  renderBoard(st, winningCards);
  renderPot(st);
  renderCenter(st);
  renderBets(st, ordered, hp, complete); // after the middle: bets keep clear of it
  renderDealer(st, ordered);
}

// Where each bet lies. On a phone the table is too narrow for bets beside the
// pot and the board, so those slide down below the cards, one under another.
function betSpots(n, amounts, seated) {
  const lean = $('#table').lean?.tilt; // seen from a chair, cards lie further in, and your own stand in front of you
  const spots = amounts.map((_, k) => seatPoint(k, n, P.portrait ? 0.5 : !lean ? 0.58 : k === 0 && seated ? 0.34 : 0.46));
  if (!P.portrait) return spots;
  const box = $('#table').getBoundingClientRect();
  const pc = (px) => (px / box.height) * 100;
  const top = pc($('#pot').getBoundingClientRect().top - box.top);
  const end = pc($('#board').getBoundingClientRect().bottom - box.top);
  const half = pc(13);
  for (const left of [true, false]) {
    let floor = end + half + pc(4);
    spots.filter((p, k) => amounts[k] && (p.x < 49.9) === left && p.y + half > top)
      .sort((a, b) => a.y - b.y)
      .forEach((p) => { p.y = Math.max(p.y, floor); floor = p.y + half * 2; });
  }
  return spots;
}

function renderBets(st, ordered, hp, complete) {
  const n = ordered.length;
  const seen = new Set();
  const box = $('#bets');
  const spots = betSpots(n, ordered.map((p) => (complete ? hp.get(p.id)?.won : hp.get(p.id)?.bet) || 0), ordered[0]?.id === st.me);
  ordered.forEach((p, k) => {
    const x = hp.get(p.id);
    if (!x) return;
    const amount = complete ? x.won : x.bet;
    if (!amount) return;
    seen.add(p.id);
    let el = P.betEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'bet';
      box.appendChild(el);
      P.betEls.set(p.id, el);
    }
    const pos = spots[k];
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;
    el.classList.toggle('won', complete);
    const sb = st.hand?.sb || st.room.settings.small_blind;
    const color = complete || amount >= sb * 20 ? 'var(--gold2)' : amount >= sb * 6 ? 'var(--card-black)' : 'var(--felt1)';
    setHTML(el, `<span class="chip-ico" data-fx="bet:${esc(p.id)}" data-n="${amount}" data-u="${sb}" style="--c:${color}"></span>${complete ? '+' : ''}${fmt(amount)}`);
  });
  for (const [id, el] of P.betEls) {
    if (!seen.has(id)) { el.remove(); P.betEls.delete(id); }
  }
}

function renderDealer(st, ordered) {
  const btn = $('#dealer-btn');
  const h = st.hand;
  if (!h) { btn.classList.add('hidden'); return; }
  const k = ordered.findIndex((p) => p.id === h.button);
  if (k < 0) { btn.classList.add('hidden'); return; }
  const pos = P.portrait
    ? seatPoint(k, ordered.length, 0.84, ordered.length > 2 ? 0.42 : 0.62)
    : seatPoint(k, ordered.length, 0.76, ordered.length > 2 ? 0.32 : 0.55);
  btn.style.left = `${pos.x}%`;
  btn.style.top = `${pos.y}%`;
  btn.classList.remove('hidden');
}

function renderBoard(st, winningCards) {
  const h = st.hand;
  const board = h ? h.board : [];
  const el = $('#board');
  const complete = h?.phase === 'complete' && h.showdown;
  const key = `${h?.number}|${board.join(',')}|${complete ? [...winningCards].join(',') : ''}`;
  if (el.dataset.key === key) return;
  const prevKey = el.dataset.key || '';
  const [prevHand, prevBoard = ''] = prevKey.split('|');
  const before = prevHand === String(h?.number) ? prevBoard.split(',').filter(Boolean).length : 0;
  el.dataset.key = key;
  let html = '';
  for (let i = 0; i < 5; i++) {
    const c = board[i];
    if (!c) { html += '<div class="slot"></div>'; continue; }
    let cls = i >= before ? 'deal' : '';
    if (complete) cls += winningCards.has(c) ? ' hl' : ' dim';
    const delay = i >= before ? ((i - before) * 0.12).toFixed(2) : 0;
    html += cardHTML(c, cls).replace('class="card', `style="animation-delay:${delay}s" class="card`);
  }
  el.innerHTML = html;
}

function renderPot(st) {
  const h = st.hand;
  let html = '';
  if (h && h.phase !== 'complete' && h.total_pot > 0) {
    html = `<span class="pot-chip"><span class="chip-ico" data-fx="pot" data-n="${h.total_pot}" data-u="${h.sb}" style="--c:var(--gold2)"></span><small>Pot</small>${fmt(h.total_pot)}</span>`;
    if (h.pots.length > 1) {
      html += h.pots.map((p, i) => `<span class="pot-chip side">${i === 0 ? 'Main' : `Side ${i}`} ${fmt(p.amount)}</span>`).join('');
    }
  }
  setHTML($('#pot'), html);
}

function renderCenter(st) {
  const r = st.room;
  const h = st.hand;
  const host = ctx.isHost(st);
  let html = '';
  if (r.status === 'lobby') {
    html = ctx.lobbyBox(st);
  } else if (r.status === 'over') {
    html = `<div class="big">Game over</div>${host ? '<button class="btn primary small" data-act="reset">New game</button>' : '<div class="sub">Waiting for the host</div>'}`;
  } else if (h && h.phase === 'complete') {
    const lines = h.results.map((res) => {
      const names = res.winners.map((w) => esc(ctx.nameOf(w, st))).join(' & ');
      const verb = res.winners.length > 1 ? 'split' : 'wins';
      const label = h.results.length > 1 ? `<span class="sub">${esc(res.name)}:</span> ` : '';
      const hand = res.hand ? ` — ${esc(res.hand)}` : '';
      return `<div>${label}<b>${names}</b> ${verb} ${fmt(res.amount)}${hand}</div>`;
    }).join('');
    const nextLine = r.paused ? '<div class="sub">⏸ Paused by the host</div>' : readyLine(st);
    html = `<div class="result">${lines}</div>${nextLine}`;
  } else if (r.paused) {
    html = '<div class="big">⏸ Paused</div><div class="sub">No turn timer while paused</div>';
  } else if (h && h.phase === 'runout') {
    html = '<div class="sub">All in — running it out…</div>';
  } else if (!h && r.deal_wait) {
    html = readyLine(st);
  } else if (!h || r.waiting) {
    const showEnd = host && r.waiting && r.waiting.includes('rebuy');
    html = r.waiting ? `<div class="sub">${esc(r.waiting)}</div>${showEnd ? '<button class="btn small" data-act="end">End game</button>' : ''}` : '';
    if (!r.waiting && r.next_hand_at) html = `<div class="sub">Next hand in <span data-until="${r.next_hand_at}">…</span></div>`;
  }
  if (html !== P.centerHTML) {
    P.centerHTML = html;
    $('#center-msg').innerHTML = html;
    ctx.tick();
  }
}

function readyLine(st) {
  const r = st.room;
  if (r.deal_wait) {
    const need = r.ready_needed || [];
    const done = need.filter((id) => (r.ready || []).includes(id)).length;
    return `<div class="sub">Talk it over — next hand when everyone's ready <b>${done}/${need.length}</b></div>`;
  }
  if (r.next_hand_at) return `<div class="sub">Next hand in <span data-until="${r.next_hand_at}">…</span></div>`;
  return '';
}

// ----------------------------------------------------------------- dock
function renderDock(st) {
  const status = $('#dock-status');
  const actions = $('#actions');
  const panel = $('#raise-panel');
  const p = ctx.me(st);
  const h = st.hand;
  const x = h?.players.find((q) => q.id === st.me);
  const l = st.legal;
  const bits = [];
  const keep = ctx.storage.get('felt.keepFolded', true);
  if (st.my_hand && x && x.cards && (!x.folded || keep)) bits.push(`<button type="button" class="my-hand${x.folded ? ' folded' : ''}" data-g="rankings" title="See how hands rank">${x.folded ? 'You had ' : ''}${esc(st.my_hand)}</button>`);
  if (l) bits.push('<span class="timer-text" id="my-timer"></span>');

  if (l) {
    const pending = P.sentFor === `${l.hand}:${l.seq}`;
    const r = l.raise;
    const allInCall = l.call > 0 && x && l.call >= x.stack;
    const dis = pending ? 'disabled' : '';
    let html = '';
    if (l.to_call > 0) html += `<button class="btn act-fold" data-a="fold" ${dis}>Fold<kbd>F</kbd></button>`;
    if (l.check) html += `<button class="btn act-check" data-a="check" ${dis}>Check<kbd>C</kbd></button>`;
    else html += `<button class="btn act-call" data-a="call" ${dis}>${allInCall ? 'All-in' : 'Call'} ${fmt(l.call)}<kbd>C</kbd></button>`;
    if (r) {
      const verb = l.bet_or_raise === 'bet' ? 'Bet' : 'Raise';
      if (r.min === r.max) {
        html += `<button class="btn act-raise" data-a="allin" ${dis}>All-in ${fmt(r.max)}<kbd>R</kbd></button>`;
      } else if (P.raiseOpen) {
        const allIn = P.raiseTo >= r.max;
        html += `<button class="btn act-raise open" data-a="confirm-raise" ${dis}>${allIn ? 'All-in' : verb + (verb === 'Raise' ? ' to' : '')} ${fmt(P.raiseTo)}<kbd>↵</kbd></button>`;
      } else {
        html += `<button class="btn act-raise" data-a="open-raise" ${dis}>${verb}…<kbd>R</kbd></button>`;
      }
    }
    setHTML(actions, html);
    if (P.raiseOpen && r && r.min !== r.max) {
      panel.classList.remove('hidden');
      renderRaisePanel(st);
    } else {
      panel.classList.add('hidden');
    }
  } else {
    panel.classList.add('hidden');
    P.raiseOpen = false;
    let html = '';
    const inBetting = h && h.phase === 'betting' && x && !x.folded && !x.all_in;
    if (inBetting) {
      const toCall = Math.max(0, Math.min(h.current_bet - x.bet, x.stack));
      const opts = [['checkfold', toCall > 0 ? 'Fold' : 'Check/Fold']];
      if (toCall === 0) opts.push(['check', 'Check']);
      else opts.push(['call', `Call ${fmt(toCall)}`]);
      opts.push(['callany', 'Call any']);
      html = `<div class="pre">${opts.map(([k, label]) => `<label class="${P.pre?.kind === k ? 'on' : ''}" data-pre="${k}">${label}</label>`).join('')}</div>`;
      if (h.to_act) bits.push(`<span>Waiting for <b>${esc(ctx.nameOf(h.to_act, st))}</b></span>`);
    } else if (p) {
      const btns = [];
      if (st.room.status === 'lobby' && ctx.isHost(st)) {
        btns.push(`<button class="btn primary" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start game</button>`);
      }
      const between = st.room.status === 'playing' && !(h && h.phase !== 'complete') && !st.room.settings.auto_deal;
      if (between && !p.busted && !p.sitting_out) {
        const mine = (st.room.ready || []).includes(st.me);
        const need = st.room.ready_needed || [];
        const done = need.filter((id) => (st.room.ready || []).includes(id)).length;
        const count = need.length ? ` · ${done}/${need.length}` : '';
        btns.push(mine
          ? `<button class="btn act-check" data-g="unready">✓ Ready${count}</button>`
          : `<button class="btn primary" data-g="ready" title="Ready for the next hand">I'm ready${count}</button>`);
      }
      if (between && ctx.isHost(st) && !st.room.paused) btns.push('<button class="btn ghost" data-g="deal">Deal now</button>');
      if (h && h.phase === 'complete' && x && !x.shown && x.cards) btns.push('<button class="btn" data-g="show">Show my cards</button>');
      if (p.busted && st.room.status !== 'over') {
        if (st.room.settings.allow_rebuy) btns.push(`<button class="btn primary" data-g="rebuy">Rebuy ${fmt(st.room.settings.starting_stack)}</button>`);
        else bits.push('<span>Out of chips — the host can add more</span>');
      }
      if (st.room.status === 'playing' && !p.busted) {
        btns.push(p.sitting_out
          ? '<button class="btn primary" data-g="sitin">I\'m back</button>'
          : '<button class="btn ghost" data-g="sitout">Sit out</button>');
      }
      if (x && x.folded && h.phase !== 'complete') bits.push('<span>Folded</span>');
      else if (x && x.all_in && h.phase !== 'complete') bits.push('<span>You\'re all in</span>');
      else if (p.sitting_out && st.room.status === 'playing') bits.push('<span>You\'re sitting out</span>');
      else if (!x && st.room.status === 'playing' && h && h.phase !== 'complete' && !p.busted) bits.push('<span>You\'ll be dealt in next hand</span>');
      html = btns.join('');
    }
    setHTML(actions, html);
  }
  setHTML(status, bits.join('<span class="zero">·</span>'));
  ctx.tick();
}

function raiseBounds(st) {
  const l = st.legal;
  const h = st.hand;
  const x = h.players.find((q) => q.id === st.me);
  return { min: l.raise.min, max: l.raise.max, pot: h.total_pot, toCall: l.to_call, current: h.current_bet, bb: h.bb, myBet: x?.bet || 0, lastRaise: h.min_raise };
}

function renderRaisePanel(st) {
  const b = raiseBounds(st);
  const potSized = (f) => Math.round(b.current + f * (b.pot + b.toCall));
  const presets = [
    ['Min', b.min],
    ['½ pot', potSized(0.5)],
    ['¾ pot', potSized(0.75)],
    ['Pot', potSized(1)],
    ['All-in', b.max],
  ].filter(([label, v]) => label === 'Min' || label === 'All-in' || (v > b.min && v < b.max));
  setHTML($('#presets'), presets.map(([label, v]) => `<button class="btn small" data-raise="${v}">${label}</button>`).join(''));
  const word = st.legal.bet_or_raise === 'bet' ? 'bet' : 'raise to';
  const why = st.legal.bet_or_raise === 'bet' ? 'the big blind' : `the last raise was ${fmt(b.lastRaise)}`;
  setHTML($('#raise-hint'), `Minimum ${word} <b>${fmt(b.min)}</b>${b.min < b.max ? ` (${why})` : ''} · all-in ${fmt(b.max)}`);
  const slider = $('#raise-slider');
  const input = $('#raise-input');
  slider.min = b.min;
  slider.max = b.max;
  slider.step = 1;
  if (document.activeElement !== slider) slider.value = P.raiseTo;
  if (document.activeElement !== input) input.value = P.raiseTo;
  input.min = b.min;
  input.max = b.max;
}

function setRaise(v, fromInput = false) {
  const st = P?.st;
  if (!st?.legal?.raise) return;
  const b = raiseBounds(st);
  let val = Math.round(Number(v) || 0);
  if (!fromInput) {
    const step = Math.max(1, st.room.settings.small_blind);
    if (val < b.max && val > b.min) val = Math.round(val / step) * step;
  }
  val = Math.max(b.min, Math.min(b.max, val));
  P.raiseTo = val;
  if (!fromInput) $('#raise-input').value = val;
  $('#raise-slider').value = val;
  renderDock(st);
}

// ----------------------------------------------------------------- timers & layout
export function tick(now) {
  const st = P?.st;
  if (!st) return;
  const h = st.hand;
  for (const [id, el] of P.seatEls) {
    const on = h && h.to_act === id && h.deadline && h.turn_started;
    setRing(el, on ? h.deadline : null, on ? h.turn_started : null, now);
  }
  const mt = $('#my-timer');
  if (mt) {
    if (h && h.deadline && st.legal) {
      const left = Math.max(0, Math.ceil((h.deadline - now) / 1000));
      mt.textContent = `${left}s`;
      mt.classList.toggle('hurry', left <= 5);
      const key = `${h.number}:${h.action_seq}`;
      if (left <= 5 && left > 0 && P.hurried !== key) { P.hurried = key; sfx.hurry(); }
    } else {
      mt.textContent = '';
    }
  }
  const bu = $('#pill-blindup');
  if (bu && st.room.blind_up_at) {
    const left = Math.max(0, Math.round((st.room.blind_up_at - now) / 1000));
    const mm = Math.floor(left / 60);
    const ss = String(left % 60).padStart(2, '0');
    bu.textContent = left > 0 ? `Blinds up in ${mm}:${ss}` : 'Blinds up next hand';
    bu.classList.remove('hidden');
  } else if (bu) {
    bu.classList.add('hidden');
  }
}

export function layout() {
  const wrap = $('#table-wrap');
  const table = $('#table');
  if (!wrap || !table) return;
  const { w, portrait } = fitTable(wrap, table);
  const inner = (w - 28) * (portrait ? 0.94 : 0.5);
  const cw = Math.max(26, Math.min(66, (inner - 24) / 5));
  table.style.setProperty('--cw-board', `${cw}px`);
  if (portrait !== P.portrait) {
    P.portrait = portrait;
    if (P.st) renderTable(P.st);
  }
}

// ----------------------------------------------------------------- input
export function onClick(t) {
  const st = P.st;
  if (t.dataset.a) {
    const a = t.dataset.a;
    if (a === 'open-raise') {
      P.raiseOpen = true;
      if (st?.legal?.raise) P.raiseTo = Math.max(P.raiseTo, st.legal.raise.min);
      renderDock(st);
      setTimeout(() => $('#raise-input')?.focus({ preventScroll: true }), 0);
    } else if (a === 'confirm-raise') {
      sendAct('raise', P.raiseTo);
    } else {
      sendAct(a);
    }
    return true;
  }
  if (t.dataset.raise) { setRaise(t.dataset.raise, true); return true; }
  if (t.dataset.pre) {
    const kind = t.dataset.pre;
    const h = st?.hand;
    P.pre = P.pre?.kind === kind ? null : { kind, hand: h?.number, bet: h?.current_bet };
    renderDock(st);
    return true;
  }
  switch (t.dataset.g) {
    case 'rankings': ctx.openTab('game'); return true;
    case 'show': ctx.send({ t: 'show' }); return true;
    case 'ready': ctx.send({ t: 'ready', value: true }); return true;
    case 'unready': ctx.send({ t: 'ready', value: false }); return true;
    case 'deal': ctx.send({ t: 'deal' }); return true;
    case 'rebuy': ctx.send({ t: 'rebuy' }); return true;
    case 'sitout': ctx.send({ t: 'sitout', value: true }); return true;
    case 'sitin': ctx.send({ t: 'sitout', value: false }); return true;
    case 'give': ctx.setGiveOpen(t.dataset.id); return true;
    default: return false;
  }
}

export function onKey(e) {
  const st = P.st;
  const l = st?.legal;
  if (e.target.id === 'raise-input') {
    if (e.key === 'Enter') { e.preventDefault(); setRaise(e.target.value, true); e.target.value = P.raiseTo; sendAct('raise', P.raiseTo); }
    if (e.key === 'Escape') { P.raiseOpen = false; e.target.blur(); renderDock(st); }
    return true;
  }
  if (!l || e.typing) return false;
  const k = e.key.toLowerCase();
  if (k === 'f' && l.to_call > 0) sendAct('fold');
  else if (k === 'c' || k === 'k') sendAct(l.check ? 'check' : 'call');
  else if (k === 'r' && l.raise) {
    if (l.raise.min === l.raise.max) sendAct('allin');
    else { P.raiseOpen = !P.raiseOpen; renderDock(st); if (P.raiseOpen) setTimeout(() => $('#raise-input')?.focus(), 0); }
  } else if (k === 'enter' && P.raiseOpen) sendAct('raise', P.raiseTo);
  else if (k === 'escape' && P.raiseOpen) { P.raiseOpen = false; renderDock(st); }
  else if ((k === 'arrowup' || k === 'arrowdown') && P.raiseOpen) {
    e.preventDefault();
    setRaise(P.raiseTo + (k === 'arrowup' ? 1 : -1) * st.hand.bb, true);
  } else return false;
  return true;
}

// ----------------------------------------------------------------- hand rankings
// Best first. The number is how many of the five cards make the hand; the rest are faded.
const RANKINGS = [
  ['Royal Flush', 'Ten to Ace, one suit', 'As Ks Qs Js Ts', 5],
  ['Straight Flush', 'Five in a row, one suit', '9h 8h 7h 6h 5h', 5],
  ['Four of a Kind', 'Four of one rank', 'Qs Qh Qd Qc 7s', 4],
  ['Full House', 'Three plus a pair', 'Js Jh Jd 4c 4h', 5],
  ['Flush', 'Five of one suit', 'Kd Jd 9d 6d 3d', 5],
  ['Straight', 'Five in a row', 'Ts 9h 8d 7c 6s', 5],
  ['Three of a Kind', 'Three of one rank', '8s 8h 8d Kc 2s', 3],
  ['Two Pair', 'Two different pairs', 'As Ah 6d 6c 9s', 4],
  ['Pair', 'Two of one rank', 'Ts Th Kd 7c 4s', 2],
  ['High Card', 'Your best single card', 'Ah Jd 8c 5s 2h', 1],
];

// "Pair of Eights" is a Pair; "Flush, King high" is a Flush.
function handKind(name) {
  if (!name) return null;
  return name.startsWith('Pair of') ? 'Pair' : name.split(',')[0];
}

export const extraTab = {
  label: 'Hands',
  html(st) {
    const x = st.hand?.players.find((p) => p.id === st.me);
    const mine = x?.cards ? handKind(st.my_hand) : null;
    const rows = RANKINGS.map(([name, text, cards, n], i) => {
      const eg = cards.split(' ').map((c, k) => `<span class="${k < n ? '' : 'off'}">${miniCard(c)}</span>`).join('');
      return `<tr class="${name === mine ? 'mine' : ''}"><td class="no">${i + 1}</td>
        <td><b>${name}</b><small>${text}</small>${name === mine ? '<em>You have this now</em>' : ''}</td>
        <td class="eg">${eg}</td></tr>`;
    }).join('');
    return `<div class="pk-hands">
      <h3>Best hand first</h3>
      <table><tbody>${rows}</tbody></table>
      <ul>
        <li>You play the best five cards from your two and the five on the table.</li>
        <li>Same kind of hand? The higher cards win, then the best leftover card.</li>
        <li>Suits never break a tie. If all five cards match, the pot is split.</li>
      </ul>
    </div>`;
  },
};

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p) {
  const status = [
    p.sitting_out ? (p.away === 'disconnected' ? 'away' : 'sitting out') : '',
    p.busted ? 'busted' : '',
    p.leaving ? 'leaving' : '',
    p.pending_chips ? `+${fmt(p.pending_chips)} next hand` : '',
  ];
  return { status, nums: chipNums(p) };
}

export function departedRow(r) {
  return departedChipRow(r);
}

// Extra host buttons on a player row (chips).
export function hostRowActions(p, st, giveOpen) {
  return giveActions(p, st, giveOpen);
}

export function onSubmit(e) {
  return submitGive(e, ctx);
}

export function prefsHTML() {
  return `<label class="check"><input type="checkbox" data-pref="fourColor" ${ctx.storage.get('felt.fourColor', false) ? 'checked' : ''}><span>Four-colour deck</span></label>
    <label class="check"><input type="checkbox" data-pref="keepFolded" ${ctx.storage.get('felt.keepFolded', true) ? 'checked' : ''}><span>Keep my cards visible after I fold</span></label>`;
}

export function onPref(name, value) {
  if (name === 'fourColor') {
    ctx.storage.set('felt.fourColor', value);
    document.body.classList.toggle('four-color', value);
  } else if (name === 'keepFolded') {
    ctx.storage.set('felt.keepFolded', value);
    document.body.classList.toggle('pk-keep', value);
    if (P?.st) render(P.st);
  }
}

export function hostButtons(st) {
  const r = st.room;
  const btns = [];
  if (r.status === 'lobby') btns.push(`<button class="btn primary small" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start game</button>`);
  if (r.status === 'playing') {
    btns.push(r.paused ? '<button class="btn primary small" data-act="resume">Resume</button>' : '<button class="btn small" data-act="pause">Pause</button>');
    btns.push('<button class="btn danger small" data-act="end">End game</button>');
  }
  if (r.status === 'over') btns.push('<button class="btn primary small" data-act="reset">New game</button>');
  return btns.join('');
}

export function overModal(st) {
  const rows = st.standings;
  const winner = st.players.find((p) => p.id === st.room.winner);
  const sole = winner && st.players.filter((p) => p.stack > 0).length === 1;
  const titleText = sole ? `${esc(winner.name)} takes it all!` : 'Game over';
  const table = standingsTable(rows);
  return {
    key: `${st.room.code}-poker-${st.room.hand_no}-${st.room.winner}`,
    html: `<div class="trophy">🏆</div><h2>${titleText}</h2><p class="sub">${fmt(st.room.hand_no)} hands played</p>${table}`,
    again: '<button class="btn primary" data-act="reset">New game</button>',
  };
}

export function leaveText(st) {
  return ctx.me(st)?.in_hand
    ? "Leave the table? Your hand will be folded and you'll cash out after it."
    : 'Leave the table and cash out your chips?';
}
