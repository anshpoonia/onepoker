// Liar's Dice table UI. Mounted by the shell (app.js) while the room plays dice.
import { $, fmt, esc, hue, initials, setHTML, clamp, dieHTML, miniBid } from '../util.js';
import { seatPoint, orderedPlayers, fitTable, setRing, POD_HTML } from '../table.js';
import { sfx } from '../sound.js';
import { verifyCommitment } from '../fair.js';

const WORD = { 1: 'ones', 2: 'twos', 3: 'threes', 4: 'fours', 5: 'fives', 6: 'sixes' };
const COUNT_START = 700; // ms after the cups lift before counting starts
const COUNT_STEP = 170; // ms per counted die

export const meta = {
  id: 'dice',
  title: "Liar's Dice",
  icon: '🎲',
  blurb: 'Hide your dice, bid on everyone\'s, and call out the liars. Last cup standing wins.',
  players: '2–10 players',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Dice and rule changes apply from the next game.',
  fields: [
    { key: 'start_dice', label: 'Dice each', type: 'select', def: 5, options: [[1, '1'], [2, '2'], [3, '3'], [4, '4'], [5, '5 (classic)'], [6, '6'], [7, '7'], [8, '8']] },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 45, options: [[20, '20 sec'], [30, '30 sec'], [45, '45 sec'], [60, '60 sec'], [90, '90 sec'], [0, 'No limit']] },
    { key: 'wild_ones', label: '1s are wild — they count as every face (bids on 1s halve the quantity)', short: '1s are wild', type: 'check', def: true },
    { key: 'spot_on', label: '"Spot on" calls — say a bid is exactly right to win a die back', short: 'Spot-on calls', type: 'check', def: true },
    { key: 'odds', label: 'Odds helper — show how likely a bid is, given your own dice', short: 'Odds helper', type: 'check', def: true, more: true },
  ],
  validate() { return null; },
};

const TABLE_HTML = `
  <div class="table-wrap" id="table-wrap">
    <div class="table dice-table" id="table">
      <div class="rail"></div>
      <div class="felt">
        <div class="felt-mark">LIAR'S DICE</div>
        <div class="center dz-center" id="dz-center"></div>
      </div>
      <div id="seats"></div>
    </div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner">
    <div class="dock-status" id="dz-status"></div>
    <div class="bidder hidden" id="dz-bidder">
      <div class="faces" id="dz-faces"></div>
      <div class="qty">
        <button class="btn qty-btn" data-g="q-" aria-label="Fewer">−</button>
        <div class="qty-val"><b id="dz-q">1</b><small id="dz-odds"></small></div>
        <button class="btn qty-btn" data-g="q+" aria-label="More">+</button>
      </div>
    </div>
    <div class="actions" id="dz-actions"></div>
  </div>`;

const PILLS_HTML = `
  <span class="pill" id="dz-pill-game"></span>
  <span class="pill subtle" id="dz-pill-rules"></span>
  <span class="pill fair hidden" id="dz-pill-fair" title="Dice commitment">🔒</span>`;

let ctx = null;
let D = null;

function fresh() {
  return {
    st: null, seatEls: new Map(), portrait: false,
    pick: { face: 0, q: 0, key: null }, sentFor: null,
    commitments: {}, verified: {}, reveal: null, centerKey: '', hurried: null,
  };
}

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  $('#dz-pill-fair').addEventListener('click', () => {
    const m = D.st?.match;
    if (m) ctx.toast(`Round ${m.round} dice commitment: ${m.commitment.slice(0, 20)}…`);
  });
}

export function unmount() {
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  return D?.seatEls.get(pid);
}

export function title(st) {
  return st.legal ? '● Your turn' : null;
}

// ===================================================================== maths
function choose(n, k) {
  if (k < 0 || k > n) return 0;
  k = Math.min(k, n - k);
  let r = 1;
  for (let i = 1; i <= k; i++) r = (r * (n - k + i)) / i;
  return r;
}

// P(at least `need` successes in `n` unknown dice), success chance p each.
function tail(n, need, p) {
  if (need <= 0) return 1;
  if (need > n) return 0;
  let s = 0;
  for (let k = need; k <= n; k++) s += choose(n, k) * p ** k * (1 - p) ** (n - k);
  return Math.min(1, s);
}

function matches(dice, face, wild) {
  return (dice || []).filter((d) => d === face || (wild && face !== 1 && d === 1)).length;
}

// Chance a bid is true from my point of view (I know my own dice).
function odds(m, myDice, q, face) {
  if (!myDice) return null;
  const wild = m.wild_ones && face !== 1;
  const unknown = m.total - myDice.length;
  return tail(unknown, q - matches(myDice, face, m.wild_ones), wild ? 1 / 3 : 1 / 6);
}

const pct = (x) => (x >= 0.995 && x < 1 ? '99%' : x > 0 && x < 0.01 ? '<1%' : `${Math.round(x * 100)}%`);

function myCup(st) {
  return st.match?.players.find((p) => p.id === st.me);
}

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = st.match;
  const pm = prev?.game === 'dice' ? prev.match : null;
  if (!m) return;

  if (m.phase === 'bidding' && !D.commitments[m.round]) D.commitments[m.round] = m.commitment;

  // sounds & transitions
  if (pm) {
    if (m.round !== pm.round && m.phase === 'bidding') sfx.rattle();
    else if (m.bids.length > pm.bids.length && m.round === pm.round) {
      const last = m.bids[m.bids.length - 1];
      if (last.pid !== st.me) sfx.clack();
    }
    if (m.phase === 'reveal' && pm.phase !== 'reveal') { sfx.liar(); setTimeout(() => sfx.slam(), 260); }
    if (m.phase === 'over' && pm.phase !== 'over' && m.winner === st.me) sfx.win();
  } else if (m.phase === 'bidding' && !prev) {
    // first snapshot after (re)connecting — no sound
  }

  if (m.phase === 'reveal' && m.result) {
    const key = `${m.round}`;
    if (!D.reveal || D.reveal.key !== key) D.reveal = buildReveal(st, key);
  } else if (m.phase === 'bidding') {
    D.reveal = null;
  }

  // a fresh turn for me: reset the picker
  if (st.legal) {
    const key = `${st.legal.round}:${st.legal.seq}`;
    if (D.pick.key !== key) {
      D.pick = defaultPick(st, key);
      D.sentFor = null;
      if (!(prev?.game === 'dice' && prev.legal)) ctx.yourTurn();
    }
  }

  // fairness
  if (m.fairness && (m.phase === 'reveal' || m.phase === 'over') && !D.verified[m.round]) {
    D.verified[m.round] = 'pending';
    const seen = D.commitments[m.round];
    const D0 = D;
    const n = m.fairness.revealed.length;
    verifyCommitment(m.fairness, seen).then((res) => {
      if (D !== D0) return;
      D.verified[m.round] = res;
      if (res.ok === true) {
        ctx.addLocalLog(`🔒 Round ${m.round}: all ${n} cups match the roll locked in ${seen ? 'before bidding' : '(joined mid-round)'}`, 'fair');
      } else if (res.ok === false) {
        ctx.addLocalLog(`⚠️ Round ${m.round}: dice check FAILED — ${res.reason}`, 'warn');
      }
      if (D.st) renderPills(D.st);
    });
  }
}

export function onError() {
  if (D) D.sentFor = null;
}

function defaultPick(st, key) {
  const m = st.match;
  const l = st.legal;
  const mine = myCup(st)?.dice || [];
  const legalFaces = [1, 2, 3, 4, 5, 6].filter((f) => l.min[f] != null);
  let face = 0;
  if (m.bid && l.min[m.bid.face] != null) face = m.bid.face;
  if (!face && legalFaces.length) {
    face = legalFaces.slice().sort((a, b) => (matches(mine, b, m.wild_ones) - matches(mine, a, m.wild_ones)) || b - a)[0];
  }
  return { face, q: face ? l.min[face] : 0, key };
}

function buildReveal(st, key) {
  const m = st.match;
  const r = m.result;
  const face = r.bid[1];
  const hits = [];
  for (const p of orderedPlayers(st)) {
    const cup = m.players.find((c) => c.id === p.id);
    (cup?.dice || r.dice[p.id] || []).forEach((d, i) => {
      if (d === face || (r.wild && d === 1)) hits.push(`${p.id}:${i}`);
    });
  }
  return { key, start: Date.now(), hits, order: new Map(hits.map((h, i) => [h, i])), shown: -1, verdictPlayed: false };
}

// ===================================================================== actions
function sendMove(msg) {
  const l = D.st?.legal;
  if (!l) return;
  const key = `${l.round}:${l.seq}`;
  if (D.sentFor === key) return;
  D.sentFor = key;
  if (!ctx.send({ ...msg, seq: l.seq, round: l.round })) { D.sentFor = null; return; }
  if (msg.t === 'bid') sfx.clack();
  renderDock(D.st);
}

function bid() {
  const l = D.st?.legal;
  if (!l || !D.pick.face) return;
  const min = l.min[D.pick.face];
  if (min == null || D.pick.q < min || D.pick.q > l.max) { ctx.toast('That bid isn\'t high enough', 'err'); return; }
  sendMove({ t: 'bid', q: D.pick.q, face: D.pick.face });
}

function pickFace(face) {
  const l = D.st?.legal;
  if (!l || l.min[face] == null) return;
  D.pick.face = face;
  D.pick.q = D.pick.q >= l.min[face] && D.pick.q <= l.max ? D.pick.q : l.min[face];
  renderDock(D.st);
}

function bump(delta) {
  const l = D.st?.legal;
  if (!l || !D.pick.face) return;
  D.pick.q = clamp(D.pick.q + delta, l.min[D.pick.face], l.max);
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
  const s = st.room.settings;
  const live = m && st.room.status === 'playing';
  $('#dz-pill-game').textContent = live ? `Game ${st.room.game_no} · Round ${m.round}` : st.room.game_no ? `Game ${st.room.game_no}` : 'Lobby';
  const wild = live ? m.wild_ones : s.wild_ones;
  $('#dz-pill-rules').textContent = live ? `${m.total} dice in play${wild ? ' · 1s wild' : ''}` : `${s.start_dice} dice each${wild ? ' · 1s wild' : ''}`;
  const fair = $('#dz-pill-fair');
  if (live || (m && st.room.status === 'over')) {
    fair.classList.remove('hidden');
    const v = D.verified[m.round];
    fair.textContent = v && v.ok === true ? '🔒 ✓' : v && v.ok === false ? '⚠️' : '🔒';
    fair.title = `Round ${m.round} dice commitment\n${m.commitment}\n` +
      (v && v.ok === true ? `Verified: every cup matches.` : 'Every cup was locked in before bidding; the roll is verified when the cups lift.');
  } else {
    fair.classList.add('hidden');
  }
}

function renderSeats(st) {
  const m = st.match;
  const live = m && st.room.status === 'playing';
  const reveal = m && m.result && (m.phase === 'reveal' || m.phase === 'over') ? m.result : null;
  const ordered = orderedPlayers(st);
  const n = ordered.length;
  const seen = new Set();
  const container = $('#seats');
  const lastBidBy = new Map();
  if (m) for (const b of m.bids) lastBidBy.set(b.pid, b);

  ordered.forEach((p, k) => {
    seen.add(p.id);
    let el = D.seatEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'seat dseat';
      el.dataset.id = p.id;
      el.innerHTML = `<div class="cup"></div>${POD_HTML}<div class="tag hidden"></div>`;
      container.appendChild(el);
      D.seatEls.set(p.id, el);
    }
    const pos = seatPoint(k, n);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;

    const cup = m?.players.find((c) => c.id === p.id);
    const inGame = live && cup && !cup.out;
    el.classList.toggle('me', p.id === st.me);
    el.classList.toggle('turn', !!(live && m.phase === 'bidding' && m.turn === p.id));
    el.classList.toggle('offline', !p.connected);
    el.classList.toggle('out', !!(m && st.room.status !== 'lobby' && (!cup || cup.out)));
    el.classList.toggle('winner', !!(m && m.winner === p.id && m.phase === 'over'));
    el.classList.toggle('bidder-now', !!(m && m.bid && m.bid.pid === p.id && m.phase === 'bidding'));

    const av = $('.avatar', el);
    av.style.setProperty('--h', hue(p.name));
    $('.avatar > span', av).textContent = initials(p.name);
    const icons = [p.host ? '<span title="Host">👑</span>' : '', !p.connected ? '<span title="Disconnected">📵</span>' : '', p.away && p.connected ? '<span title="Away — auto-playing">💤</span>' : ''].join('');
    setHTML($('.nm', el), `<span>${esc(p.name)}</span>${icons ? `<span class="icons">${icons}</span>` : ''}`);
    let stText = '';
    const shownCount = reveal && m.phase === 'reveal' && reveal.dice[p.id] ? reveal.dice[p.id].length : cup?.count;
    if (cup && reveal && m.phase === 'reveal' && reveal.dice[p.id]) stText = `${shownCount} ${shownCount === 1 ? 'die' : 'dice'}`;
    else if (cup && st.room.status !== 'lobby') stText = cup.out ? 'Out' : `${cup.count} ${cup.count === 1 ? 'die' : 'dice'}`;
    else if (st.room.status === 'playing') stText = 'Watching';
    else stText = p.wins ? `${p.wins} ${p.wins === 1 ? 'win' : 'wins'}` : 'Ready';
    $('.st', el).textContent = stText;

    // cup: hidden dice, my dice, or the reveal
    let key = 'none';
    let html = '';
    if (cup && !cup.out && m.phase === 'bidding' && live) {
      const mine = cup.dice;
      key = `b|${m.round}|${mine ? mine.join('') : cup.count}`;
      html = mine
        ? mine.map((d, i) => dieHTML(d, 'roll', `animation-delay:${(i * 0.05).toFixed(2)}s`)).join('')
        : Array.from({ length: cup.count }, (_, i) => dieHTML(0, 'roll', `animation-delay:${(k * 0.04 + i * 0.03).toFixed(2)}s`)).join('');
    } else if (reveal && reveal.dice[p.id]) {
      const dice = reveal.dice[p.id];
      const face = reveal.bid[1];
      key = `r|${m.round}|${dice.join('')}|${D.reveal?.key}`;
      html = dice.map((d, i) => {
        const idx = D.reveal?.order.get(`${p.id}:${i}`);
        if (idx == null) return dieHTML(d, 'flip miss');
        const delay = ((COUNT_START + idx * COUNT_STEP) / 1000).toFixed(2);
        return dieHTML(d, `flip hit${d !== face ? ' wild' : ''}`, `animation-delay:0s,${delay}s`);
      }).join('');
    }
    const cupEl = $('.cup', el);
    if (cupEl.dataset.key !== key) { cupEl.dataset.key = key; cupEl.innerHTML = html; }
    cupEl.classList.toggle('many', ((cup?.count || 0) > 5) || ((reveal?.dice[p.id]?.length || 0) > 5));

    // tag: latest bid this round, or what happened at the reveal
    const tag = $('.tag', el);
    let tagHTML = '';
    let tagCls = '';
    let tagDelay = '';
    if (reveal && reveal.pid === p.id && m.phase === 'reveal') {
      if (reveal.delta < 0) { tagHTML = reveal.out ? 'Out!' : '−1 die'; tagCls = 'all-in late-tag'; }
      else { tagHTML = reveal.delta > 0 ? '+1 die' : 'Spot on!'; tagCls = 'win late-tag'; }
      tagDelay = `${verdictDelay()}s`;
    } else if (m && m.phase === 'over' && m.winner === p.id && st.room.status !== 'lobby') {
      tagHTML = 'Winner'; tagCls = 'win';
    } else if (live && m.phase === 'bidding' && lastBidBy.has(p.id)) {
      const b = lastBidBy.get(p.id);
      tagHTML = miniBid(b.q, b.face);
      tagCls = m.bid && m.bid.pid === p.id ? 'bid current' : 'bid';
    } else if (live && reveal && reveal.caller === p.id) {
      tagHTML = reveal.kind === 'spot' ? 'Spot on?' : 'Liar!';
      tagCls = 'raise';
    } else if (p.away && inGame) {
      tagHTML = 'Away'; tagCls = 'fold';
    }
    tag.className = `tag ${tagCls}${tagHTML ? '' : ' hidden'}`;
    const tagKey = tagDelay ? String(D.reveal?.key) : '';
    if (tag.dataset.rk !== tagKey) { tag.dataset.rk = tagKey; tag.style.animationDelay = tagDelay; }
    setHTML(tag, tagHTML);
  });
  for (const [id, el] of D.seatEls) {
    if (!seen.has(id)) { el.remove(); D.seatEls.delete(id); }
  }
}

// Seconds after the cups lift when the verdict lands (count-up finished).
function verdictDelay() {
  const rv = D.reveal;
  if (!rv) return '0';
  const total = COUNT_START + rv.hits.length * COUNT_STEP + 250;
  return (Math.max(0, total - (Date.now() - rv.start)) / 1000).toFixed(2);
}

function renderCenter(st) {
  const r = st.room;
  const m = st.match;
  const el = $('#dz-center');
  let html = '';
  let key = '';
  if (r.status === 'lobby' || !m) {
    const s = r.settings;
    const rules = `${s.start_dice} dice each · ${s.wild_ones ? '1s are wild' : 'no wilds'}${s.spot_on ? ' · spot-on calls' : ''}`;
    html = `${ctx.lobbyBox(st)}<div class="sub dz-rules">${esc(rules)}</div>`;
    key = `lobby|${html}`;
  } else if (m.phase === 'over' || r.status === 'over') {
    const w = m.winner ? ctx.nameOf(m.winner, st) : null;
    const host = ctx.isHost(st);
    html = `<div class="dz-over">${w ? `<div class="trophy-sm">🏆</div><div class="big"><b>${esc(w)}</b> wins game ${r.game_no}!</div>` : '<div class="big">Game ended</div>'}
      ${host ? '<button class="btn primary small" data-act="start">Play again</button>' : '<div class="sub">Waiting for the host to start the next game</div>'}</div>`;
    key = `over|${html}`;
  } else if (m.phase === 'reveal' && m.result) {
    const res = m.result;
    const [q, face] = res.bid;
    const caller = ctx.nameOf(res.caller, st);
    const loser = res.pid ? ctx.nameOf(res.pid, st) : '';
    let verdict = '';
    if (res.delta < 0) verdict = `<b>${esc(loser)}</b> ${res.out ? 'is out!' : 'loses a die'}`;
    else if (res.delta > 0) verdict = `<b>${esc(loser)}</b> nailed it — wins a die back!`;
    else verdict = `<b>${esc(loser)}</b> nailed it!`;
    const delay = verdictDelay();
    const next = r.paused ? '<div class="sub">⏸ Paused by the host</div>'
      : r.next_round_at ? `<div class="sub late" style="animation-delay:${delay}s">Next round in <span data-until="${r.next_round_at}">…</span></div>` : '';
    html = `<div class="stamp ${res.kind}">${res.kind === 'spot' ? 'Spot on?' : 'Liar!'}</div>
      <div class="sub"><b>${esc(caller)}</b> calls ${res.kind === 'spot' ? 'it exact' : `<b>${esc(ctx.nameOf(res.bidder, st))}</b>`} on ${miniBid(q, face)}</div>
      <div class="tally"><span id="dz-count">0</span><span class="x">×</span>${dieHTML(face, 'lg')}${res.wild ? '<small>incl. wild 1s</small>' : ''}</div>
      <div class="verdict late ${res.delta < 0 ? 'bad' : 'good'}" style="animation-delay:${delay}s">${verdict}</div>${next}`;
    key = `reveal|${m.round}|${r.paused}|${r.next_round_at}`;
  } else {
    const turnName = ctx.nameOf(m.turn, st);
    const me = myCup(st);
    if (m.bid) {
      const who = ctx.nameOf(m.bid.pid, st);
      let oddsLine = '';
      if (r.settings.odds && me && !me.out && me.dice) {
        const o = odds(m, me.dice, m.bid.q, m.bid.face);
        oddsLine = `<div class="odds-line">From your cup: <b>${pct(o)}</b> it's true</div>`;
      }
      html = `<div class="bid-big" data-seq="${m.seq}"><span class="q">${m.bid.q}</span><span class="x">×</span>${dieHTML(m.bid.face, 'lg')}</div>
        <div class="sub">${esc(who)} bids ${m.bid.q === 1 ? `a single ${m.bid.face}` : `${m.bid.q} ${WORD[m.bid.face]}`}${m.wild_ones && m.bid.face !== 1 ? ' <span class="zero">(1s count)</span>' : ''}</div>
        ${oddsLine}`;
    } else {
      html = `<div class="big">Round ${m.round}</div><div class="sub"><b>${esc(turnName)}</b> opens the bidding</div>`;
    }
    const history = m.bids.slice(-7, -1);
    if (history.length) html += `<div class="bid-trail">${history.map((b) => `<span title="${esc(ctx.nameOf(b.pid, st))}">${miniBid(b.q, b.face)}</span>`).join('<span class="arrow">›</span>')}</div>`;
    if (r.paused) html += '<div class="sub">⏸ Paused — no turn timer</div>';
    key = `bid|${html}`;
  }
  if (key !== D.centerKey) {
    D.centerKey = key;
    el.innerHTML = html;
    ctx.tick();
  }
}

function renderDock(st) {
  const status = $('#dz-status');
  const actions = $('#dz-actions');
  const bidder = $('#dz-bidder');
  const m = st.match;
  const l = st.legal;
  const p = ctx.me(st);
  const bits = [];
  if (l && m) {
    const pending = D.sentFor === `${l.round}:${l.seq}`;
    const dis = pending ? 'disabled' : '';
    bits.push(`<span><b>Your turn</b> — ${m.bid ? 'raise the bid or call it' : 'open the bidding'}</span>`);
    bits.push('<span class="timer-text" id="my-timer"></span>');
    bidder.classList.remove('hidden');
    const me = myCup(st);
    const faces = [1, 2, 3, 4, 5, 6].map((f) => {
      const min = l.min[f];
      const on = D.pick.face === f ? ' on' : '';
      const have = me?.dice ? matches(me.dice, f, m.wild_ones) : 0;
      return `<button class="face-btn${on}" data-face="${f}" ${min == null ? 'disabled' : ''} title="${min == null ? 'Not allowed now' : `At least ${min}`}">
        ${dieHTML(f)}<small>${min == null ? '—' : `≥${min}`}</small>${have ? `<i class="have">${have}</i>` : ''}</button>`;
    }).join('');
    setHTML($('#dz-faces'), faces);
    $('#dz-q').textContent = D.pick.face ? D.pick.q : '–';
    const oddsEl = $('#dz-odds');
    if (st.room.settings.odds && D.pick.face && me?.dice) {
      oddsEl.textContent = `${pct(odds(m, me.dice, D.pick.q, D.pick.face))} true`;
    } else {
      oddsEl.textContent = '';
    }
    const canBid = D.pick.face && l.min[D.pick.face] != null;
    let html = `<button class="btn act-raise" data-g="bid" ${!canBid || pending ? 'disabled' : ''}>Bid ${canBid ? `${D.pick.q} × ${dieHTML(D.pick.face, 'xs')}` : ''}<kbd>↵</kbd></button>`;
    if (l.liar) html += `<button class="btn act-fold" data-g="liar" ${dis}>Liar!<kbd>L</kbd></button>`;
    if (l.spot) html += `<button class="btn act-check" data-g="spot" ${dis}>Spot on<kbd>S</kbd></button>`;
    setHTML(actions, html);
  } else {
    bidder.classList.add('hidden');
    const btns = [];
    const cup = m && myCup(st);
    const live = m && st.room.status === 'playing';
    if (st.room.status === 'lobby' && ctx.isHost(st)) {
      btns.push(`<button class="btn primary" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start game</button>`);
    }
    if (live && p?.away && cup && !cup.out) {
      bits.push('<span>You\'re away — the table is playing for you</span>');
      btns.push('<button class="btn primary" data-g="back">I\'m back</button>');
    } else if (live && m.phase === 'bidding' && cup && !cup.out) {
      bits.push(`<span>Waiting for <b>${esc(ctx.nameOf(m.turn, st))}</b></span>`);
    } else if (live && cup && cup.out) {
      bits.push('<span>You\'re out — enjoy the show</span>');
    } else if (live && !cup) {
      bits.push('<span>You\'re watching — you\'ll play from the next game</span>');
    } else if (st.room.status === 'lobby' && !ctx.isHost(st)) {
      bits.push('<span>Waiting for the host to start</span>');
    }
    setHTML(actions, btns.join(''));
  }
  setHTML(status, bits.join('<span class="zero">·</span>'));
  ctx.tick();
}

// ----------------------------------------------------------------- timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = st.match;
  const live = m && st.room.status === 'playing' && m.phase === 'bidding';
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
  // reveal count-up
  const rv = D.reveal;
  const counter = $('#dz-count');
  if (rv && counter) {
    const elapsed = Date.now() - rv.start;
    const shown = clamp(Math.floor((elapsed - COUNT_START) / COUNT_STEP) + 1, 0, rv.hits.length);
    if (shown !== rv.shown) {
      if (shown > rv.shown && rv.shown >= 0 && shown > 0) sfx.tally();
      rv.shown = shown;
      counter.textContent = String(shown);
    }
    if (!rv.verdictPlayed && elapsed > COUNT_START + rv.hits.length * COUNT_STEP + 250) {
      rv.verdictPlayed = true;
      const res = st.match?.result;
      if (res && res.pid === st.me) (res.delta < 0 ? sfx.lose : sfx.gain)();
      else sfx.slam();
    }
  }
}

export function layout() {
  const wrap = $('#table-wrap');
  const table = $('#table');
  if (!wrap || !table) return;
  const { portrait } = fitTable(wrap, table, { reserve: 170 });
  if (portrait !== D.portrait) {
    D.portrait = portrait;
    if (D.st) renderSeats(D.st);
  }
}

// ----------------------------------------------------------------- input
export function onClick(t) {
  if (t.dataset.face) { pickFace(Number(t.dataset.face)); return true; }
  switch (t.dataset.g) {
    case 'bid': bid(); return true;
    case 'liar': sendMove({ t: 'liar' }); return true;
    case 'spot': sendMove({ t: 'spot' }); return true;
    case 'q+': bump(1); return true;
    case 'q-': bump(-1); return true;
    case 'back': ctx.send({ t: 'back' }); return true;
    case 'reset-scores':
      if (confirm('Reset everyone\'s win count to zero?')) ctx.send({ t: 'reset' });
      return true;
    default: return false;
  }
}

export function onKey(e) {
  const l = D.st?.legal;
  if (!l || e.typing) return false;
  const k = e.key.toLowerCase();
  if (k >= '1' && k <= '6') pickFace(Number(k));
  else if (k === 'arrowup' || k === '+' || k === '=') { e.preventDefault(); bump(1); }
  else if (k === 'arrowdown' || k === '-') { e.preventDefault(); bump(-1); }
  else if (k === 'enter') bid();
  else if (k === 'l' && l.liar) sendMove({ t: 'liar' });
  else if (k === 's' && l.spot) sendMove({ t: 'spot' });
  else return false;
  return true;
}

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p) {
  const status = [
    p.away ? 'away · auto-playing' : '',
    p.spectating ? 'watching' : '',
    p.out ? 'out' : '',
  ];
  const dice = p.dice != null ? `🎲 ${p.dice}` : '';
  return { status, nums: `<div>${dice || '&nbsp;'}</div><div class="zero">${p.wins} ${p.wins === 1 ? 'win' : 'wins'}</div>` };
}

export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${r.wins} ${r.wins === 1 ? 'win' : 'wins'}</div>` };
}

export function hostButtons(st) {
  const r = st.room;
  const btns = [];
  if (r.status === 'lobby') btns.push(`<button class="btn primary small" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start game</button>`);
  if (r.status === 'playing') {
    btns.push(r.paused ? '<button class="btn primary small" data-act="resume">Resume</button>' : '<button class="btn small" data-act="pause">Pause</button>');
    btns.push('<button class="btn danger small" data-act="end">End game</button>');
  }
  if (r.status === 'over') btns.push('<button class="btn primary small" data-act="start">Play again</button>');
  if (r.status !== 'playing' && r.game_no) btns.push('<button class="btn ghost small" data-g="reset-scores">Reset scores</button>');
  return btns.join('');
}

export function overModal(st) {
  const m = st.match;
  if (!m) return null;
  const w = m.winner ? ctx.nameOf(m.winner, st) : null;
  const placings = (m.placings || []).map((pid, i) => {
    const cup = m.players.find((c) => c.id === pid);
    const medal = w ? (['🥇', '🥈', '🥉'][i] || `${i + 1}.`) : '';
    const left = cup && !cup.out ? `${cup.count} ${cup.count === 1 ? 'die' : 'dice'} left` : '';
    return `<tr class="${i === 0 && w ? 'first' : ''}"><td>${medal} ${esc(ctx.nameOf(pid, st))}</td><td>${left}</td><td>${fmt(st.standings.find((r) => r.id === pid)?.wins ?? 0)}</td></tr>`;
  }).join('');
  return {
    key: `${st.room.code}-dice-${st.room.game_no}-${m.winner}`,
    html: `<div class="trophy">${w ? '🏆' : '🎲'}</div><h2>${w ? `${esc(w)} wins!` : 'Game ended'}</h2>
      <p class="sub">Game ${st.room.game_no} · ${m.round} rounds</p>
      <table class="standings"><thead><tr><th>Player</th><th></th><th>Total wins</th></tr></thead><tbody>${placings}</tbody></table>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  const cup = myCup(st);
  return st.room.status === 'playing' && cup && !cup.out
    ? 'Leave the room? Your dice leave the game and this round gets re-rolled.'
    : 'Leave the room?';
}
