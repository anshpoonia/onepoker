// Blackjack table UI. Mounted by the shell (app.js) while the room plays blackjack.
import { $, fmt, esc, hue, initials, setHTML, cardHTML, clamp } from '../util.js';
import { fitTable, setRing, POD_HTML } from '../table.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { sha256hex } from '../fair.js';
import { chipNums, departedChipRow, giveActions, submitGive, standingsTable } from '../chips.js';

const RANKS = '23456789TJQKA';
const pts = (c) => (c[0] === 'A' ? 1 : 'TJQK'.includes(c[0]) ? 10 : Number(c[0]));
const upValue = (c) => (c[0] === 'A' ? 11 : pts(c));
const CHIP_COLORS = ['var(--felt1)', '#56667c', '#5d6f63', '#3a3230', '#7d5a48', 'var(--gold2)'];

export const meta = {
  id: 'blackjack',
  title: 'Blackjack',
  icon: '21',
  blurb: 'Everyone vs. the house. Pick 1–8 decks, count cards if you dare. Blackjack pays 3:2.',
  players: '1–7 players',
  minPlayers: 1,
  startLabel: 'Open the table',
  endConfirm: 'Close the table? A round in progress is cancelled and everyone gets their bets back.',
  resetConfirm: 'Start a new game? Everyone goes back to the starting chips.',
  hostHint: 'Shoe changes take effect with a fresh shuffle at the next round.',
  fields: [
    { key: 'decks', label: 'Decks in the shoe', short: 'Decks', type: 'select', def: 6, options: [[1, '1 deck'], [2, '2 decks'], [4, '4 decks'], [6, '6 decks'], [8, '8 decks']] },
    { key: 'starting_stack', label: 'Starting chips', short: 'Buy-in / rebuy', type: 'number', min: 1, def: 1000 },
    { key: 'min_bet', label: 'Minimum bet', type: 'number', min: 1, def: 10 },
    { key: 'max_bet', label: 'Maximum bet (0 = none)', short: 'Maximum bet', type: 'number', min: 0, def: 500 },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 20, options: [[10, '10 sec'], [20, '20 sec'], [30, '30 sec'], [60, '60 sec'], [0, 'No limit']] },
    { key: 'penetration', label: 'Shoe penetration (cut card)', short: 'Cut card at', type: 'select', def: 75, more: true, options: [[50, '50%'], [65, '65%'], [75, '75%'], [85, '85%'], [90, '90% (counters love it)']] },
    { key: 'h17', label: 'Dealer hits soft 17 (H17) — slightly worse for players', short: 'Dealer hits soft 17', type: 'check', def: false, more: true },
    { key: 'surrender', label: 'Late surrender — give up half your bet on your first two cards', short: 'Late surrender', type: 'check', def: false, more: true },
    { key: 'allow_rebuy', label: 'Allow rebuys when someone runs out of chips', short: 'Allow rebuys', type: 'check', def: true, more: true },
    { key: 'odds_help', label: 'Hints — basic strategy, bust odds and dealer bust odds', short: 'Strategy & odds hints', type: 'check', def: true, more: true },
    { key: 'count_help', label: 'Count helper — show the Hi-Lo running and true count (no skill required!)', short: 'Count helper', type: 'check', def: false, more: true },
  ],
  validate(s) {
    if (!(s.starting_stack > 0 && s.min_bet > 0)) return 'Chips and bets must be positive whole numbers';
    if (s.max_bet && s.max_bet < s.min_bet) return "The maximum bet can't be below the minimum";
    if (s.min_bet > s.starting_stack) return "The minimum bet can't be more than the starting chips";
    return null;
  },
};

const TABLE_HTML = `
  <div class="table-wrap" id="table-wrap">
    <div class="table bj-table" id="table">
      <div class="rail"></div>
      <div class="felt">
        <svg class="bj-arc" viewBox="0 0 800 170" aria-hidden="true">
          <defs>
            <path id="bj-arc1" d="M 40 40 Q 400 150 760 40"/>
            <path id="bj-arc2" d="M 90 82 Q 400 178 710 82"/>
          </defs>
          <text class="arc-big"><textPath href="#bj-arc1" startOffset="50%" text-anchor="middle">Blackjack pays 3 to 2</textPath></text>
          <text class="arc-small"><textPath href="#bj-arc2" startOffset="50%" text-anchor="middle" id="bj-arc-rules">Dealer must stand on soft 17 · insurance pays 2 to 1</textPath></text>
        </svg>
      </div>
      <div class="bj-tray" id="bj-tray"></div>
      <div class="bj-shoe" id="bj-shoe"></div>
      <div class="bj-dealer" id="bj-dealer"></div>
      <div class="bj-msg" id="bj-msg"></div>
      <div id="seats"></div>
    </div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner bj-dock">
    <div class="dock-status" id="bj-status"></div>
    <div class="bj-hint hidden" id="bj-hint"></div>
    <div class="bj-bet hidden" id="bj-betbox">
      <div class="chips" id="bj-chips"></div>
      <div class="bet-row">
        <button class="btn small ghost" data-g="clear">Clear</button>
        <div class="bet-amt"><small>Bet</small><b id="bj-draft">0</b></div>
        <button class="btn small ghost" data-g="double-bet">×2</button>
        <button class="btn small ghost" data-g="last-bet" id="bj-last">Last</button>
      </div>
      <label class="check rebet"><input type="checkbox" id="bj-rebet"><span>Same bet every round</span></label>
    </div>
    <div class="actions" id="bj-actions"></div>
  </div>`;

const PILLS_HTML = `
  <span class="pill" id="bj-pill-limits"></span>
  <span class="pill subtle" id="bj-pill-round"></span>
  <span class="pill fair hidden" id="bj-pill-fair" title="Shoe commitment">🔒</span>`;

let ctx = null;
let D = null;

function fresh() {
  return {
    st: null, spotEls: new Map(), portrait: false, draft: 0, draftKey: null, sentFor: null,
    roots: {}, seen: {}, verified: {}, centerKey: '', hurried: null, lastTurnKey: null,
  };
}

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#table-wrap'), 'mirror', { table: 'moon', watch: true, chips: { '.bj-circle .chip-ico': 'inner' } });
  document.body.classList.toggle('four-color', !!c.storage.get('felt.fourColor', false));
  $('#bj-rebet').addEventListener('change', (e) => ctx.send({ t: 'rebet', value: e.target.checked }));
  $('#bj-pill-fair').addEventListener('click', () => {
    const sh = D.st?.room.shoe;
    if (sh) ctx.toast(`Shoe #${sh.number} commitment: ${sh.root.slice(0, 20)}… — checked when the shoe is retired`);
  });
}

export function unmount() {
  document.body.classList.remove('four-color');
  D?.fx.close();
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  return D?.spotEls.get(pid);
}

export function title(st) {
  if (st.legal) return '● Your turn';
  if (st.room.phase === 'betting' && !myPlayer(st)?.bet && !myPlayer(st)?.skipped && !myPlayer(st)?.busted) return '● Place your bet';
  return null;
}

function myPlayer(st) {
  return st?.players.find((p) => p.id === st.me);
}
function mySpot(st) {
  return st?.round?.spots.find((s) => s.id === st.me);
}
function value(cards) {
  let t = cards.reduce((a, c) => a + pts(c), 0);
  const soft = cards.some((c) => c[0] === 'A') && t + 10 <= 21;
  if (soft) t += 10;
  return [t, soft];
}
function chipValues(st) {
  const s = st.room.settings;
  const base = s.min_bet;
  const cap = s.max_bet || Infinity;
  return [1, 5, 10, 25, 100].map((m) => base * m).filter((v) => v <= cap).slice(0, 5);
}

// ===================================================================== maths
function probs(st) {
  const unseen = st.room.shoe?.unseen;
  const out = {};
  let total = 0;
  for (const r of RANKS) { const n = unseen ? Math.max(0, unseen[r] || 0) : 4; out[r] = n; total += n; }
  for (const r of RANKS) out[r] = total ? out[r] / total : 1 / 13;
  return out;
}

function bustIfHit(cards, p) {
  const [t, soft] = value(cards);
  if (soft) return 0;
  let bust = 0;
  for (const r of RANKS) if (t + pts(r + 's') > 21) bust += p[r];
  return bust;
}

function dealerBust(up, p, h17) {
  const memo = new Map();
  function f(total, soft) {
    if (total > 21) return soft ? f(total - 10, false) : 1;
    if (total >= 18 || (total === 17 && !(soft && h17))) return 0;
    const key = `${total}${soft}`;
    if (memo.has(key)) return memo.get(key);
    let out = 0;
    for (const r of RANKS) {
      let t = total + pts(r + 's');
      let s = soft;
      if (r === 'A' && !soft && t + 10 <= 21) { t += 10; s = true; }
      if (t > 21 && s) { t -= 10; s = false; }
      out += p[r] * f(t, s);
    }
    memo.set(key, out);
    return out;
  }
  return up[0] === 'A' ? f(11, true) : f(pts(up), false);
}

// Multi-deck basic strategy (double after split allowed).
function book(cards, up, legal, h17) {
  const u = upValue(up);
  const [t, soft] = value(cards);
  const dbl = (fallback) => (legal.double ? 'Double' : fallback);
  if (legal.surrender && !soft && ((t === 16 && u >= 9) || (t === 15 && u === 10))) {
    if (!(legal.split && pts(cards[0]) === 8)) return 'Surrender';
  }
  if (legal.split) {
    const v = cards[0][0] === 'A' ? 11 : pts(cards[0]);
    if (v === 11 || v === 8) return 'Split';
    if (v === 9 && ![7, 10, 11].includes(u)) return 'Split';
    if (v === 7 && u <= 7) return 'Split';
    if (v === 6 && u <= 6) return 'Split';
    if (v === 4 && (u === 5 || u === 6)) return 'Split';
    if ((v === 2 || v === 3) && u <= 7) return 'Split';
  }
  if (soft) {
    if (t >= 20) return 'Stand';
    if (t === 19) return h17 && u === 6 ? dbl('Stand') : 'Stand';
    if (t === 18) {
      if ((u >= 3 && u <= 6) || (h17 && u === 2)) return dbl('Stand');
      return u <= 8 ? 'Stand' : 'Hit';
    }
    if (t === 17) return u >= 3 && u <= 6 ? dbl('Hit') : 'Hit';
    if (t >= 15) return u >= 4 && u <= 6 ? dbl('Hit') : 'Hit';
    if (t >= 13) return u >= 5 && u <= 6 ? dbl('Hit') : 'Hit';
    return 'Hit';
  }
  if (t >= 17) return 'Stand';
  if (t >= 13) return u <= 6 ? 'Stand' : 'Hit';
  if (t === 12) return u >= 4 && u <= 6 ? 'Stand' : 'Hit';
  if (t === 11) return u <= 10 || h17 ? dbl('Hit') : 'Hit';
  if (t === 10) return u <= 9 ? dbl('Hit') : 'Hit';
  if (t === 9) return u >= 3 && u <= 6 ? dbl('Hit') : 'Hit';
  return 'Hit';
}

const pct = (x) => (x > 0 && x < 0.01 ? '<1%' : `${Math.round(x * 100)}%`);

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const r = st.round;
  const pr = prev?.game === 'blackjack' ? prev.round : null;
  const sh = st.room.shoe;
  if (sh && !D.roots[sh.number]) D.roots[sh.number] = sh.root;
  if (r) for (const [no, pos, card] of r.dealt) (D.seen[no] ||= {})[pos] = card;

  // betting draft resets for each new betting window
  if (st.room.phase === 'betting') {
    const key = `${st.room.round_no}`;
    if (D.draftKey !== key) {
      D.draftKey = key;
      const me = myPlayer(st);
      const fallback = me && me.last_bet && me.last_bet <= me.stack ? me.last_bet : st.room.settings.min_bet;
      D.draft = me?.bet || Math.min(fallback, me?.stack || 0);
    }
  }

  // sounds
  if (r && (!pr || pr.number !== r.number)) {
    if (prev) sfx.deal(Math.min(6, r.dealt.length));
  } else if (r && pr) {
    if (r.dealt.length > pr.dealt.length) sfx.card();
    if (r.phase === 'done' && pr.phase !== 'done') {
      const me = mySpot(st);
      if (me) {
        const bj = me.hands.some((h) => h.result === 'blackjack');
        if (bj || me.net > 0) sfx.win(); else if (me.net < 0) sfx.lose(); else sfx.check();
      }
    }
  }
  if (prev?.game === 'blackjack' && st.room.phase === 'betting') {
    const before = Object.values(Object.fromEntries(prev.players.map((p) => [p.id, p.bet || 0])));
    const after = st.players.map((p) => p.bet || 0);
    if (after.reduce((a, b) => a + b, 0) > before.reduce((a, b) => a + b, 0)) sfx.chip();
  }

  if (st.legal) {
    const key = `${st.legal.round}:${st.legal.seq}:${st.legal.insurance != null}`;
    if (D.lastTurnKey !== key) {
      const had = prev?.game === 'blackjack' && prev.legal;
      D.lastTurnKey = key;
      D.sentFor = null;
      if (!had) ctx.yourTurn();
    }
  }
}

export function onError() {
  if (D) D.sentFor = null;
}

export function onEvent(m) {
  if (m.type !== 'shoe' || !D) return;
  const D0 = D;
  const n = m.number;
  verifyShoe(m, D.roots[n], D.seen[n] || {}).then((res) => {
    if (D !== D0) return;
    D.verified[n] = res;
    if (res.ok) ctx.addLocalLog(`🔒 Shoe #${n} verified: ${res.checked ? `all ${res.checked} cards you saw dealt` : 'the deal'} match the order locked in before the first bet`, 'fair');
    else ctx.addLocalLog(`⚠️ Shoe #${n} check FAILED — ${res.reason}`, 'warn');
  });
}

async function verifyShoe(ev, rootSeen, seen) {
  if (!globalThis.crypto?.subtle) return { ok: null, reason: 'unsupported' };
  if (rootSeen && rootSeen !== ev.root) return { ok: false, reason: 'commitment changed' };
  const hashes = await Promise.all(ev.cards.map((c, i) => sha256hex(`${ev.salts[i]}:${c}`)));
  if ((await sha256hex(hashes.join(''))) !== ev.root) return { ok: false, reason: 'cards don\'t match the commitment' };
  let checked = 0;
  for (const [pos, card] of Object.entries(seen)) {
    if (ev.cards[Number(pos)] !== card) return { ok: false, reason: `card #${pos} doesn't match` };
    checked++;
  }
  return { ok: true, checked };
}

// ===================================================================== actions
function act(t, extra = {}) {
  const l = D.st?.legal;
  if (!l) return;
  const key = `${l.round}:${l.seq}:${t}`;
  if (D.sentFor === `${l.round}:${l.seq}`) return;
  D.sentFor = `${l.round}:${l.seq}`;
  if (!ctx.send({ t, seq: l.seq, round: l.round, ...extra })) { D.sentFor = null; return; }
  if (t === 'double' || t === 'split') sfx.chip();
  renderDock(D.st);
  return key;
}

function placeBet(amount) {
  if (!ctx.send({ t: 'bet', amount })) return;
  sfx.chip();
}

// ===================================================================== render
export function render(st) {
  D.st = st;
  renderPills(st);
  renderShoe(st);
  renderDealer(st);
  renderSpots(st);
  renderMsg(st);
  renderDock(st);
}

function renderPills(st) {
  const s = st.room.settings;
  $('#bj-pill-limits').textContent = s.max_bet ? `Bets ${fmt(s.min_bet)}–${fmt(s.max_bet)}` : `Min bet ${fmt(s.min_bet)}`;
  const sh = st.room.shoe;
  $('#bj-pill-round').textContent = st.room.round_no ? `Round ${st.room.round_no} · ${sh ? sh.decks : s.decks} decks` : `${s.decks}-deck shoe`;
  const fair = $('#bj-pill-fair');
  fair.classList.toggle('hidden', !sh);
  const rules = `Dealer ${s.h17 ? 'hits' : 'must stand on'} soft 17 · insurance pays 2 to 1`;
  const arc = $('#bj-arc-rules');
  if (arc.textContent !== rules) arc.textContent = rules;
}

function renderShoe(st) {
  const sh = st.room.shoe;
  const shoeEl = $('#bj-shoe');
  const tray = $('#bj-tray');
  if (!sh || st.room.status === 'lobby') { setHTML(shoeEl, ''); setHTML(tray, ''); return; }
  const left = sh.remaining / sh.size;
  const cut = 1 - sh.cut / sh.size;
  const decksLeft = (sh.remaining / 52).toFixed(sh.remaining < 520 ? 1 : 0);
  const count = sh.running != null ? `<div class="count"><span title="Hi-Lo running count">RC <b>${sh.running > 0 ? '+' : ''}${sh.running}</b></span><span title="Running count ÷ decks left">TC <b>${sh.true > 0 ? '+' : ''}${sh.true}</b></span></div>` : '';
  setHTML(shoeEl, `
    <div class="shoe-box" title="Shoe #${sh.number}: ${sh.remaining} of ${sh.size} cards left · cut card at ${sh.penetration}%">
      <div class="shoe-cards"><div class="card back"></div><div class="card back"></div></div>
      <div class="shoe-bar"><i style="width:${(left * 100).toFixed(1)}%"></i><span class="cut" style="left:${(cut * 100).toFixed(1)}%"></span></div>
      <div class="shoe-txt">${decksLeft} ${decksLeft === '1' ? 'deck' : 'decks'} left</div>
    </div>${count}`);
  setHTML(tray, sh.pos ? `<div class="tray-stack">${'<div class="card back"></div>'.repeat(Math.min(4, Math.ceil(sh.pos / 40)))}</div><div class="shoe-txt">${fmt(sh.pos)} dealt</div>` : '');
}

function handHTML(cards, { cls = '', label = '', badge = '', newFrom = 99 } = {}) {
  const html = cards.map((c, i) => {
    const anim = i >= newFrom ? ' deal' : '';
    return cardHTML(c, anim).replace('class="card', `style="--i:${i}" class="card`);
  }).join('');
  return `<div class="bj-hand ${cls}">${label ? `<div class="hand-total">${label}</div>` : ''}<div class="hand-cards">${html}</div>${badge}</div>`;
}

function totalLabel(cards, natural) {
  const known = cards.filter(Boolean);
  if (!known.length) return '';
  const [t, soft] = value(known);
  if (natural) return '<span class="bj-badge bj">BLACKJACK</span>';
  if (t > 21) return `<span class="bj-badge bust">BUST ${t}</span>`;
  return `<span class="bj-badge">${soft && t !== 21 ? `${t - 10}/${t}` : t}</span>`;
}

function renderDealer(st) {
  const r = st.round;
  const el = $('#bj-dealer');
  if (!r) {
    if (el.dataset.key !== 'empty') { el.dataset.key = 'empty'; el.innerHTML = '<div class="dealer-label">Dealer</div>'; }
    return;
  }
  const d = r.dealer;
  const key = `${r.number}|${d.cards.map((c) => c || 'x').join(',')}`;
  if (el.dataset.key === key) return;
  const prevKey = el.dataset.key || '';
  const [prevNo, prevCards = ''] = prevKey.split('|');
  const before = prevNo === String(r.number) ? prevCards.split(',').filter(Boolean).length : 0;
  el.dataset.key = key;
  const cards = d.cards.map((c, i) => {
    const anim = i >= before || (prevCards.split(',')[i] === 'x' && c) ? ' deal' : '';
    return cardHTML(c, anim).replace('class="card', `style="--i:${i}" class="card`);
  }).join('');
  const label = d.blackjack ? '<span class="bj-badge bj">BLACKJACK</span>' : totalLabel(d.cards, false);
  el.innerHTML = `<div class="dealer-label">Dealer ${label}</div><div class="hand-cards dealer-cards">${cards}</div>`;
}

// Spots along the curved edge of the table, first base (first to act) on the right.
function spotPoint(k, n, portrait) {
  let a0;
  let a1;
  if (portrait) {
    [a0, a1] = n >= 4 ? [0.04, 0.96] : [0.2, 0.8];
  } else {
    [a0, a1] = n >= 5 ? [0.12, 0.88] : [0.22, 0.78];
  }
  const t = n === 1 ? 0.5 : k / (n - 1);
  const th = Math.PI * (a0 + (a1 - a0) * t);
  if (portrait) return { x: 50 + 44 * Math.cos(th), y: n >= 4 ? 94 - 44 * Math.abs(Math.cos(th)) ** 3.6 : 56 + 38 * Math.sin(th) };
  return { x: 50 + 47 * Math.cos(th), y: 6 + 89 * Math.sin(th) };
}

// Play goes round from right to left, as at a real table; you're always in the middle, with the most room.
function inOrder(st) {
  const ps = st.players;
  const i = ps.findIndex((p) => p.id === st.me);
  if (i < 0) return ps;
  const from = (i - Math.floor(ps.length / 2) + ps.length) % ps.length;
  return ps.slice(from).concat(ps.slice(0, from));
}

function renderSpots(st) {
  const r = st.round;
  const spots = new Map((r?.spots || []).map((s) => [s.id, s]));
  const players = inOrder(st);
  const n = players.length;
  const seen = new Set();
  const box = $('#seats');
  const done = r?.phase === 'done';
  const betting = st.room.phase === 'betting';
  players.forEach((p, k) => {
    seen.add(p.id);
    let el = D.spotEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'seat bj-spot';
      el.dataset.id = p.id;
      el.innerHTML = `<div class="bj-hands"></div><div class="bj-circle"></div>${POD_HTML}<div class="tag hidden"></div>`;
      box.appendChild(el);
      D.spotEls.set(p.id, el);
    }
    const pos = spotPoint(k, n, D.portrait);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;
    const s = spots.get(p.id);
    const isMe = p.id === st.me;
    const onTurn = r?.turn?.pid === p.id;
    el.classList.toggle('me', isMe);
    el.classList.toggle('turn', !!onTurn);
    el.classList.toggle('offline', !p.connected);
    el.classList.toggle('out', !s && !!r && st.room.status === 'playing' && !betting);
    el.classList.toggle('winner', !!(done && s && s.net > 0));

    const av = $('.avatar', el);
    av.style.setProperty('--h', hue(p.name));
    $('.avatar > span', av).textContent = initials(p.name);
    const icons = [p.host ? '<span title="Host">👑</span>' : '', !p.connected ? '<span title="Disconnected">📵</span>' : '', p.auto_rebet ? '<span title="Same bet every round">🔁</span>' : ''].join('');
    setHTML($('.nm', el), `<span>${esc(p.name)}</span>${icons ? `<span class="icons">${icons}</span>` : ''}`);
    $('.st', el).textContent = p.busted && !s ? 'Out of chips' : fmt(p.stack);

    // hands
    const hands = $('.bj-hands', el);
    let html = '';
    if (s) {
      const many = s.hands.length > 1;
      html = s.hands.map((h, i) => {
        const active = onTurn && r.turn.hand === i;
        let badge = '';
        if (h.result) {
          const txt = { blackjack: 'Blackjack!', win: 'Win', push: 'Push', lose: 'Lose', bust: 'Bust', surrender: 'Surrender' }[h.result];
          badge = `<div class="hand-result ${h.result}">${txt}</div>`;
        } else if (h.doubled) badge = '<div class="hand-result dbl">Double</div>';
        const cls = [active ? 'active' : '', many ? 'small' : '', h.result || ''].join(' ');
        return handHTML(h.cards, { cls, label: totalLabel(h.cards, h.natural), badge });
      }).join('');
    }
    const handsKey = `${r?.number}|${html}`;
    if (hands.dataset.key !== handsKey) {
      const prevNo = (hands.dataset.key || '').split('|')[0];
      hands.dataset.key = handsKey;
      hands.innerHTML = html;
      if (prevNo !== String(r?.number)) hands.querySelectorAll('.card').forEach((c) => c.classList.add('deal'));
    }

    // betting circle
    const circle = $('.bj-circle', el);
    let amount = 0;
    let draft = false;
    if (s) amount = s.hands.reduce((a, h) => a + h.bet, 0) + (s.insurance || 0);
    else if (betting) {
      if (p.bet) amount = p.bet;
      else if (isMe && D.draft && !p.skipped) { amount = D.draft; draft = true; }
    }
    circle.classList.toggle('draft', draft);
    circle.classList.toggle('empty', !amount);
    const color = CHIP_COLORS[Math.min(CHIP_COLORS.length - 1, Math.floor(Math.log10(Math.max(1, amount / st.room.settings.min_bet)) * 1.6))];
    setHTML(circle, amount ? `<span class="chip-ico" data-fx="bet:${esc(p.id)}" data-n="${amount}" data-u="${st.room.settings.min_bet}" style="--c:${color}"></span>${fmt(amount)}` : (betting && p.skipped ? '<small>sitting out</small>' : ''));

    // tag: result of the round, insurance, or betting status
    const tag = $('.tag', el);
    let t = '';
    let cls = '';
    if (done && s) {
      const net = s.net;
      t = net > 0 ? `+${fmt(net)}` : net < 0 ? `−${fmt(-net)}` : 'Push';
      cls = net > 0 ? 'win' : net < 0 ? 'all-in' : 'check';
    } else if (s && r.phase === 'insurance') {
      t = s.insured === null ? 'Insurance?' : s.insured ? 'Insured' : 'No insurance';
      cls = s.insured ? 'call' : 'fold';
    } else if (betting && p.bet) { t = 'Bet'; cls = 'call'; }
    else if (p.leaving) { t = 'Leaving'; cls = 'fold'; }
    tag.className = `tag ${cls}${t ? '' : ' hidden'}`;
    if (tag.textContent !== t) tag.textContent = t;
  });
  for (const [id, el] of D.spotEls) {
    if (!seen.has(id)) { el.remove(); D.spotEls.delete(id); }
  }
}

function renderMsg(st) {
  const r = st.round;
  const room = st.room;
  let html = '';
  if (room.status === 'lobby') {
    html = ctx.lobbyBox(st);
  } else if (room.status === 'over') {
    const host = ctx.isHost(st);
    html = `<div class="big">Table closed</div>${host ? '<button class="btn primary small" data-act="reset">New game</button>' : '<div class="sub">Waiting for the host</div>'}`;
  } else if (room.paused && room.phase !== 'round') {
    html = '<div class="big">⏸ Paused</div><div class="sub">No new rounds until the host resumes</div>';
  } else if (room.phase === 'betting') {
    const n = st.players.filter((p) => p.bet).length;
    html = `<div class="big">Place your bets</div>${room.deal_at ? `<div class="sub">${n} in · dealing in <span data-until="${room.deal_at}">…</span></div>` : '<div class="sub">Dealing starts once someone bets</div>'}`;
    if (room.waiting) html += `<div class="sub">${esc(room.waiting)}</div>`;
  } else if (r && r.phase === 'insurance') {
    html = `<div class="big">Insurance?</div><div class="sub">Dealer shows an ace · closes in <span data-until="${r.deadline}">…</span></div>`;
  } else if (r && r.phase === 'dealer') {
    html = '<div class="sub">Dealer\'s turn</div>';
  } else if (r && r.phase === 'done') {
    const d = r.dealer;
    const line = d.blackjack ? 'Dealer has blackjack' : d.bust ? `Dealer busts with ${d.total}!` : `Dealer stands on ${d.total}`;
    html = `<div class="big">${line}</div>${room.next_at ? `<div class="sub">Next round in <span data-until="${room.next_at}">…</span></div>` : room.paused ? '<div class="sub">⏸ Paused</div>' : ''}`;
  }
  if (html !== D.centerKey) {
    D.centerKey = html;
    $('#bj-msg').innerHTML = html;
    ctx.tick();
  }
}

// ----------------------------------------------------------------- dock
function renderDock(st) {
  const status = $('#bj-status');
  const actions = $('#bj-actions');
  const betbox = $('#bj-betbox');
  const hint = $('#bj-hint');
  const p = myPlayer(st);
  const r = st.round;
  const l = st.legal;
  const s = st.room.settings;
  const bits = [];
  let btns = '';
  let showBet = false;
  let hintHTML = '';

  if (!p) { setHTML(actions, ''); setHTML(status, ''); return; }

  if (st.room.status === 'lobby') {
    if (ctx.isHost(st)) btns = '<button class="btn primary" data-act="start">Open the table</button>';
    else bits.push('<span>Waiting for the host to open the table</span>');
  } else if (st.room.status === 'over') {
    bits.push(`<span>Table closed · you finished at <b>${fmt(p.stack)}</b> (${p.net >= 0 ? '+' : ''}${fmt(p.net)})</span>`);
  } else if (l && l.insurance != null) {
    bits.push(`<span>Dealer shows an ace — ${l.even_money ? '<b>even money</b> on your blackjack?' : `insure for <b>${fmt(l.insurance)}</b>? Pays 2:1 if the dealer has blackjack`}</span>`);
    bits.push('<span class="timer-text" id="my-timer"></span>');
    const pending = D.sentFor === `${l.round}:${l.seq}`;
    btns = `<button class="btn act-call" data-g="insure-yes" ${pending ? 'disabled' : ''}>${l.even_money ? 'Even money' : `Insure ${fmt(l.insurance)}`}<kbd>Y</kbd></button>
      <button class="btn act-check" data-g="insure-no" ${pending ? 'disabled' : ''}>No thanks<kbd>N</kbd></button>`;
  } else if (l) {
    const spot = mySpot(st);
    const hand = spot.hands[l.hand];
    const [t, soft] = value(hand.cards);
    const of = spot.hands.length > 1 ? ` (hand ${l.hand + 1} of ${spot.hands.length})` : '';
    bits.push(`<span><b>Your turn</b>${of} — ${soft ? 'soft ' : ''}${t} vs dealer ${r.dealer.cards[0][0] === 'T' ? '10' : r.dealer.cards[0][0]}</span>`);
    bits.push('<span class="timer-text" id="my-timer"></span>');
    const pending = D.sentFor === `${l.round}:${l.seq}` ? 'disabled' : '';
    btns = `<button class="btn act-call" data-g="hit" ${pending}>Hit<kbd>H</kbd></button>
      <button class="btn act-raise" data-g="stand" ${pending}>Stand<kbd>S</kbd></button>`;
    if (l.double) btns += `<button class="btn" data-g="double" ${pending}>Double <small>+${fmt(l.cost)}</small><kbd>D</kbd></button>`;
    if (l.split) btns += `<button class="btn" data-g="split" ${pending}>Split <small>+${fmt(l.cost)}</small><kbd>P</kbd></button>`;
    if (l.surrender) btns += `<button class="btn act-fold" data-g="surrender" ${pending}>Surrender<kbd>R</kbd></button>`;
    if (s.odds_help) {
      const pr = probs(st);
      const move = book(hand.cards, r.dealer.cards[0], l, s.h17);
      const bust = bustIfHit(hand.cards, pr);
      const dealer = dealerBust(r.dealer.cards[0], pr, s.h17);
      hintHTML = `<span>Basic strategy: <b>${move}</b></span><span>Bust if you hit: <b>${pct(bust)}</b></span><span>Dealer busts: <b>${pct(dealer)}</b></span>`;
    }
  } else if (st.room.phase === 'betting') {
    if (p.busted) {
      bits.push('<span>You\'re out of chips</span>');
      if (s.allow_rebuy) btns = `<button class="btn primary" data-g="rebuy">Rebuy ${fmt(s.starting_stack)}</button>`;
      else bits.push('<span class="zero">ask the host for chips</span>');
    } else {
      showBet = true;
      const max = Math.min(p.stack, s.max_bet || Infinity);
      D.draft = clamp(D.draft, 0, max);
      const committed = p.bet;
      if (committed) bits.push(`<span>✓ <b>${fmt(committed)}</b> on the table${st.room.deal_at ? ' · dealing soon' : ''}</span>`);
      else if (p.skipped) bits.push('<span>Sitting this round out</span>');
      else bits.push('<span>Place your bet</span>');
      const valid = D.draft >= s.min_bet && D.draft <= max;
      const label = committed && committed === D.draft ? `Bet ${fmt(D.draft)} ✓` : committed ? `Change to ${fmt(D.draft)}` : `Bet ${fmt(D.draft)}`;
      btns = `<button class="btn act-raise" data-g="bet" ${!valid || (committed && committed === D.draft) ? 'disabled' : ''}>${label}<kbd>↵</kbd></button>`;
      btns += p.skipped ? '' : '<button class="btn ghost" data-g="skip">Sit out</button>';
    }
  } else if (r) {
    const spot = mySpot(st);
    if (r.phase === 'done' && spot) {
      const net = spot.net;
      const bj = spot.hands.some((h) => h.result === 'blackjack');
      bits.push(net > 0 ? `<span>${bj ? '🂡 Blackjack! ' : ''}You win <b class="pos">+${fmt(net)}</b></span>` : net < 0 ? `<span>You lose <b class="neg">${fmt(-net)}</b></span>` : '<span>Push — your bet comes back</span>');
    } else if (r.phase === 'done') {
      bits.push('<span>You sat this one out</span>');
    } else if (r.turn) {
      bits.push(`<span>Waiting for <b>${esc(ctx.nameOf(r.turn.pid, st))}</b></span>`);
    } else if (r.phase === 'dealer') {
      bits.push('<span>Dealer\'s turn</span>');
    } else if (r.phase === 'insurance') {
      bits.push('<span>Waiting for insurance decisions</span>');
    }
    if (!spot && r.phase !== 'done') bits.push('<span class="zero">you\'re in from the next round</span>');
  }

  betbox.classList.toggle('hidden', !showBet);
  if (showBet) renderBetBox(st, p);
  hint.classList.toggle('hidden', !hintHTML);
  setHTML(hint, hintHTML);
  setHTML(actions, btns);
  setHTML(status, bits.join('<span class="zero">·</span>'));
  ctx.tick();
}

function renderBetBox(st, p) {
  const s = st.room.settings;
  const max = Math.min(p.stack, s.max_bet || Infinity);
  setHTML($('#bj-chips'), chipValues(st).map((v, i) => `<button class="bet-chip" data-chip="${v}" style="--c:${CHIP_COLORS[i]}" ${D.draft + v > max ? 'disabled' : ''}><span>${v >= 1000 ? `${v / 1000}k` : v}</span></button>`).join(''));
  $('#bj-draft').textContent = fmt(D.draft);
  const last = $('#bj-last');
  last.disabled = !(p.last_bet && p.last_bet <= max);
  last.textContent = p.last_bet ? `Last ${fmt(p.last_bet)}` : 'Last';
  const rebet = $('#bj-rebet');
  if (document.activeElement !== rebet) rebet.checked = !!p.auto_rebet;
}

// ----------------------------------------------------------------- timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const r = st.round;
  for (const [id, el] of D.spotEls) {
    const on = r && r.turn?.pid === id && r.deadline && r.turn_started;
    setRing(el, on ? r.deadline : null, on ? r.turn_started : null, now);
  }
  const mt = $('#my-timer');
  if (mt) {
    if (r && r.deadline && st.legal) {
      const left = Math.max(0, Math.ceil((r.deadline - now) / 1000));
      mt.textContent = `${left}s`;
      mt.classList.toggle('hurry', left <= 5);
      const key = `${r.number}:${r.seq}`;
      if (left <= 5 && left > 0 && D.hurried !== key) { D.hurried = key; sfx.hurry(); }
    } else {
      mt.textContent = '';
    }
  }
}

export function layout() {
  const wrap = $('#table-wrap');
  const table = $('#table');
  if (!wrap || !table) return;
  const { portrait } = fitTable(wrap, table, { reserve: 74, ratio: 1.95, side: 64 });
  if (portrait !== D.portrait) {
    D.portrait = portrait;
    if (D.st) renderSpots(D.st);
  }
}

// ----------------------------------------------------------------- input
export function onClick(t) {
  const st = D.st;
  if (t.dataset.chip) {
    const p = myPlayer(st);
    const max = Math.min(p?.stack || 0, st.room.settings.max_bet || Infinity);
    D.draft = Math.min(max, D.draft + Number(t.dataset.chip));
    sfx.chip();
    renderDock(st);
    renderSpots(st);
    return true;
  }
  switch (t.dataset.g) {
    case 'hit': case 'stand': case 'double': case 'split': case 'surrender': act(t.dataset.g); return true;
    case 'insure-yes': act('insure', { value: true }); return true;
    case 'insure-no': act('insure', { value: false }); return true;
    case 'bet': placeBet(D.draft); return true;
    case 'skip': placeBet(0); return true;
    case 'clear': D.draft = 0; renderDock(st); renderSpots(st); return true;
    case 'double-bet': {
      const p = myPlayer(st);
      D.draft = Math.min(Math.min(p.stack, st.room.settings.max_bet || Infinity), D.draft * 2 || st.room.settings.min_bet);
      renderDock(st); renderSpots(st); return true;
    }
    case 'last-bet': D.draft = myPlayer(st)?.last_bet || D.draft; renderDock(st); renderSpots(st); return true;
    case 'rebuy': ctx.send({ t: 'rebuy' }); return true;
    case 'give': ctx.setGiveOpen(t.dataset.id); return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.typing) return false;
  const st = D.st;
  const l = st?.legal;
  const k = e.key.toLowerCase();
  if (l && l.insurance != null) {
    if (k === 'y') act('insure', { value: true });
    else if (k === 'n') act('insure', { value: false });
    else return false;
    return true;
  }
  if (l) {
    if (k === 'h') act('hit');
    else if (k === 's') act('stand');
    else if (k === 'd' && l.double) act('double');
    else if (k === 'p' && l.split) act('split');
    else if (k === 'r' && l.surrender) act('surrender');
    else return false;
    return true;
  }
  if (st?.room.phase === 'betting' && k === 'enter') {
    const p = myPlayer(st);
    if (p && !p.busted && D.draft >= st.room.settings.min_bet && D.draft !== p.bet) placeBet(D.draft);
    return true;
  }
  return false;
}

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p) {
  const status = [p.busted ? 'out of chips' : '', p.leaving ? 'leaving' : '', p.pending_chips ? `+${fmt(p.pending_chips)} next round` : '', p.auto_rebet ? 'auto-rebet' : ''];
  return { status, nums: chipNums(p) };
}

export function departedRow(r) {
  return departedChipRow(r);
}

export function hostRowActions(p, st, giveOpen) {
  return giveActions(p, st, giveOpen);
}

export function onSubmit(e) {
  return submitGive(e, ctx);
}

export function prefsHTML() {
  return `<label class="check"><input type="checkbox" data-pref="fourColor" ${ctx.storage.get('felt.fourColor', false) ? 'checked' : ''}><span>Four-colour deck</span></label>`;
}

export function onPref(name, v) {
  if (name !== 'fourColor') return;
  ctx.storage.set('felt.fourColor', v);
  document.body.classList.toggle('four-color', v);
}

export function hostButtons(st) {
  const r = st.room;
  const btns = [];
  if (r.status === 'lobby') btns.push('<button class="btn primary small" data-act="start">Open the table</button>');
  if (r.status === 'playing') {
    btns.push(r.paused ? '<button class="btn primary small" data-act="resume">Resume</button>' : '<button class="btn small" data-act="pause">Pause</button>');
    btns.push('<button class="btn danger small" data-act="end">Close the table</button>');
  }
  if (r.status === 'over') btns.push('<button class="btn primary small" data-act="reset">New game</button>');
  return btns.join('');
}

export function overModal(st) {
  const rows = st.standings;
  const house = st.room.house;
  const best = rows[0];
  const titleText = best && best.net > 0 ? `${esc(best.name)} beat the house!` : 'The house wins';
  return {
    key: `${st.room.code}-blackjack-${st.room.round_no}`,
    html: `<div class="trophy">${best && best.net > 0 ? '🏆' : '🏦'}</div><h2>${titleText}</h2><p class="sub">${fmt(st.room.round_no)} rounds played</p>${standingsTable(rows, house)}`,
    again: '<button class="btn primary" data-act="reset">New game</button>',
  };
}

export function leaveText(st) {
  return mySpot(st) && st.round && !['done', 'void'].includes(st.round.phase)
    ? "Leave the table? Your hands stand as they are and you'll cash out after this round."
    : 'Leave the table and cash out your chips?';
}
