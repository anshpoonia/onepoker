// Sâm table UI. Mounted by the shell (app.js) while the room plays Sâm.
import { $, esc, hue, initials, setHTML, cardHTML, miniCard } from '../util.js';
import { seatPoint, orderedPlayers, fitTable, setRing, POD_HTML } from '../table.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { verifyCommitment } from '../fair.js';
import { matchHostButtons, idleDock, plural } from '../match.js';

const ORDER = '3456789TJQKA2';
const LABEL = (r) => (r === 'T' ? '10' : r);
const PLURAL = { 2: 'twos', 3: 'threes', 4: 'fours', 5: 'fives', 6: 'sixes', 7: 'sevens', 8: 'eights', 9: 'nines', T: 'tens', J: 'jacks', Q: 'queens', K: 'kings', A: 'aces' };
const MEDAL = (i) => ['🥇', '🥈', '🥉'][i] || `${i + 1}.`;
const signed = (n) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : '0');
const tone = (n) => (n > 0 ? 'up' : n < 0 ? 'down' : '');

export const meta = {
  id: 'sam',
  title: 'Sâm',
  icon: '🪷',
  blurb: 'Vietnam\'s ten-card race. Beat the table with something higher or pass, chop a 2 with four of a kind, and if your hand is good enough, declare Sâm and dare anyone to stop you.',
  players: '2–5 players',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Rule changes apply from the next game.',
  fields: [
    { key: 'hands', label: 'Hands per game', type: 'select', def: 10, options: [[3, '3'], [5, '5'], [10, '10'], [20, '20'], [30, '30']] },
    { key: 'turn_seconds', label: 'Turn timer', type: 'select', def: 45, options: [[20, '20 sec'], [30, '30 sec'], [45, '45 sec'], [60, '60 sec'], [90, '90 sec'], [0, 'No limit']] },
    { key: 'hints', label: 'Hint button — steps through the plays you can make', short: 'Hint button', type: 'check', def: true },
    { key: 'strict_two', label: 'You can\'t go out on a 2', type: 'check', def: true, more: true },
    { key: 'block_rule', label: 'Block a player on their last card if you can, or pay for the whole table', short: 'Block the last card or pay', type: 'check', def: true, more: true },
    { key: 'instant', label: 'Instant wins — ten-card run, four 2s, one colour, three triples, five pairs', short: 'Instant wins', type: 'check', def: true, more: true },
    { key: 'low_run', label: 'Allow low runs with a 2 in them (A-2-3, 2-3-4…)', short: 'Low runs (A-2-3)', type: 'check', def: false, more: true },
  ],
  validate() { return null; },
};

const TABLE_HTML = `
  <div class="table-wrap" id="table-wrap">
    <div class="table sam-table" id="table">
      <div class="rail"></div>
      <div class="felt">
        <div class="center sm-center" id="sm-center"></div>
      </div>
      <div id="seats"></div>
    </div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner sm-dock">
    <div class="dock-status" id="sm-status"></div>
    <div class="hand" id="sm-hand"></div>
    <div class="actions" id="sm-actions"></div>
  </div>`;

const PILLS_HTML = `
  <span class="pill" id="sm-pill-game"></span>
  <span class="pill subtle" id="sm-pill-info"></span>
  <span class="pill fair hidden" id="sm-pill-fair">🔒</span>`;

let ctx = null;
let D = null;

function fresh() {
  return {
    st: null, seatEls: new Map(), portrait: false, sel: new Set(), hint: -1,
    turnKey: null, sentFor: null, seen: {}, verified: {}, centerKey: '', hurried: null,
  };
}

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#table-wrap'), 'mirror', { table: 'oval', watch: true });
  document.body.classList.toggle('four-color', !!c.storage.get('felt.fourColor', false));
  $('#sm-pill-fair').addEventListener('click', () => {
    const m = D.st?.match;
    if (m) ctx.toast(`Deal commitment: ${m.commitment.slice(0, 20)}… — every card is checked when the hand ends`);
  });
}

export function unmount() {
  document.body.classList.remove('four-color');
  D?.fx.close();
  D = null;
  ctx = null;
}

export function seatEl(pid) { return D?.seatEls.get(pid); }
export function title(st) { return st.legal ? '● Your turn' : null; }

const mySeat = (st) => st?.match?.players.find((p) => p.id === st.me);
const myCards = (st) => mySeat(st)?.cards || [];
const playing = (seat) => !!seat && !seat.left;
const isLive = (st) => !!st.match && st.room.status === 'playing';

// Two plays are the same play if their ranks are: suits never matter in Sâm.
const sig = (cards) => cards.map((c) => c[0]).sort((a, b) => ORDER.indexOf(a) - ORDER.indexOf(b)).join('');

function playName(cards) {
  const s = sig(cards);
  const n = s.length;
  if (new Set(s).size === 1) return n === 1 ? LABEL(s) : `${{ 2: 'pair of', 3: 'three', 4: 'four' }[n]} ${PLURAL[s[0]]}`;
  const low = s.endsWith('2') ? (s.includes('A') ? 'A' : '2') : s[0];
  const top = s.endsWith('2') ? s.replace(/[A2]/g, '').slice(-1) : s[n - 1];
  return `run ${LABEL(low)}–${LABEL(top)}`;
}

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = st.match;
  const pm = prev?.game === 'sam' ? prev.match : null;
  if (!m) return;
  if (!m.fairness) D.seen[m.commitment] = true;

  if (pm && pm.commitment === m.commitment) {
    if (m.round === pm.round && m.actions.length > pm.actions.length) {
      const a = m.actions[m.actions.length - 1];
      if (m.chop && m.chop.n !== pm.chop?.n) sfx.slam();
      else if (a.pid !== st.me) (a.act === 'pass' ? sfx.check : sfx.card)();
    }
    if (m.declarer && !pm.declarer) sfx.liar();
    if (m.phase === 'result' && pm.phase !== 'result') outcome(st, m);
  } else if (prev && !prev.match?.fairness !== !m.fairness) {
    sfx.deal(5);
    if (m.phase === 'result') outcome(st, m);
  }

  const mine = new Set(myCards(st));
  for (const c of [...D.sel]) if (!mine.has(c)) D.sel.delete(c);
  if (m.phase === 'result' || m.phase === 'over') D.sel.clear();

  if (st.legal) {
    const key = `${st.legal.round}:${st.legal.seq}`;
    if (D.turnKey !== key) {
      D.turnKey = key;
      D.sentFor = null;
      D.hint = -1;
      if (!(prev?.game === 'sam' && prev.legal)) ctx.yourTurn();
    }
  } else if (m.phase === 'declare' && D.turnKey !== `d${m.round}`) {
    D.turnKey = `d${m.round}`;
    D.sentFor = null;
  }

  if (m.fairness && !D.verified[m.commitment]) {
    D.verified[m.commitment] = 'pending';
    const seen = D.seen[m.commitment] ? m.commitment : null;
    const D0 = D;
    verifyCommitment(m.fairness, seen, 52).then((res) => {
      if (D !== D0) return;
      D.verified[m.commitment] = res;
      if (res.ok === false) ctx.addLocalLog(`⚠️ Deal check FAILED — ${res.reason}`, 'warn');
      else if (res.ok) ctx.addLocalLog(`🔒 Hand ${m.hand} verified: all 52 cards match the shuffle locked in ${seen ? 'before dealing' : '(you joined mid-hand)'}`, 'fair');
      if (D.st) renderPills(D.st);
    });
  }
}

function outcome(st, m) {
  const d = mySeat(st)?.delta || 0;
  if (d > 0) sfx.win(); else if (d < 0) sfx.lose(); else sfx.fold();
}

export function onError() { if (D) { D.sentFor = null; if (D.st) renderDock(D.st); } }

// ===================================================================== actions
function send(t, extra = {}) {
  const m = D.st?.match;
  if (!m) return;
  const key = `${t === 'play' || t === 'pass' ? 'turn' : t}:${m.round}:${m.seq}`;
  if (D.sentFor === key) return;
  D.sentFor = key;
  if (!ctx.send({ t, seq: m.seq, round: m.round, ...extra })) { D.sentFor = null; return; }
  if (t === 'play') sfx.deal(Math.min(4, extra.cards.length));
  if (t === 'pass') sfx.check();
  renderDock(D.st);
}

function selected(st) { return myCards(st).filter((c) => D.sel.has(c)); }
function legalPlay(st) {
  const cards = selected(st);
  return cards.length && st.legal?.plays.some((p) => sig(p) === sig(cards)) ? cards : null;
}

function play() {
  const st = D.st;
  if (!st?.legal) return;
  const cards = legalPlay(st);
  if (cards) send('play', { cards });
  else ctx.toast(D.sel.size ? 'That can\'t be played right now' : 'Tap the cards you want to play', 'err');
}

function hint() {
  const plays = D.st?.legal?.plays || [];
  if (!plays.length) { ctx.toast('Nothing you hold beats this — pass'); return; }
  D.hint = (D.hint + 1) % plays.length;
  D.sel = new Set(plays[D.hint]);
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
  $('#sm-pill-game').textContent = isLive(st) ? `Hand ${m.hand} of ${m.hands}` : st.room.game_no ? `Game ${st.room.game_no}` : 'Lobby';
  const mine = mySeat(st);
  const info = $('#sm-pill-info');
  info.textContent = isLive(st) && mine ? `You ${signed(mine.points)}` : plural(st.room.settings.hands, 'hand');
  const fair = $('#sm-pill-fair');
  fair.classList.toggle('hidden', !m || st.room.status === 'lobby');
  if (m) {
    const v = D.verified[m.commitment];
    fair.textContent = v?.ok === true ? '🔒 ✓' : v?.ok === false ? '⚠️' : '🔒';
    fair.title = `Deal commitment\n${m.commitment}\n${v?.ok === true ? 'Verified: all 52 cards match.' : 'The shuffled deck was locked in before dealing; every card is checked when the hand ends.'}`;
  }
}

function renderSeats(st) {
  const m = st.match;
  const live = isLive(st);
  const ordered = orderedPlayers(st);
  const seen = new Set();
  const acts = new Map((m?.actions || []).map((a) => [a.pid, a]));
  ordered.forEach((p, k) => {
    seen.add(p.id);
    let el = D.seatEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'seat sseat';
      el.dataset.id = p.id;
      el.innerHTML = `<div class="fan"></div>${POD_HTML}<div class="tag hidden"></div>`;
      $('#seats').appendChild(el);
      D.seatEls.set(p.id, el);
    }
    const pos = seatPoint(k, ordered.length);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;
    const seat = m?.players.find((x) => x.id === p.id);
    const isMe = p.id === st.me;
    const inPlay = live && m.phase === 'play';
    el.classList.toggle('me', isMe);
    el.classList.toggle('turn', inPlay && m.turn === p.id);
    el.classList.toggle('passed', inPlay && m.passed.includes(p.id));
    el.classList.toggle('offline', !p.connected);
    el.classList.toggle('out', !!(m && st.room.status !== 'lobby' && !playing(seat)));
    el.classList.toggle('lastcard', !!(inPlay && seat?.count === 1));
    el.classList.toggle('winner', !!(m && (m.phase === 'over' ? m.winners.includes(p.id) : m.result?.winner === p.id)));

    const av = $('.avatar', el);
    av.style.setProperty('--h', hue(p.name));
    $('.avatar > span', av).textContent = initials(p.name);
    const icons = [p.host ? '<span title="Host">👑</span>' : '', !p.connected ? '<span title="Disconnected">📵</span>' : '', p.away && p.connected ? '<span title="Away — auto-playing">💤</span>' : ''].join('');
    setHTML($('.nm', el), `<span>${esc(p.name)}</span>${icons ? `<span class="icons">${icons}</span>` : ''}`);
    let text;
    if (seat && st.room.status !== 'lobby') {
      text = seat.left ? 'Left' : `<b class="${tone(seat.points)}">${signed(seat.points)}</b>${inPlay ? ` · ${plural(seat.count, 'card')}` : ''}`;
    } else text = live ? 'Watching' : p.wins ? plural(p.wins, 'win') : 'Ready';
    setHTML($('.st', el), text);

    const count = seat && !isMe && live && m.phase !== 'result' ? seat.count : 0;
    const show = Math.min(count, 6);
    setHTML($('.fan', el), Array.from({ length: show }, (_, i) => `<div class="card back" style="transform:rotate(${((i - (show - 1) / 2) * 7).toFixed(1)}deg)"></div>`).join(''));

    let html = '';
    let cls = '';
    const a = acts.get(p.id);
    if (live && m.phase === 'result' && seat && !seat.left) {
      html = signed(seat.delta);
      cls = seat.delta > 0 ? 'win' : seat.delta < 0 ? 'all-in' : 'fold';
    } else if (live && m.phase === 'declare' && seat?.decided) { html = '✓'; cls = 'check'; }
    else if (inPlay && seat?.count === 1) { html = 'Last card!'; cls = 'all-in'; }
    else if (inPlay && m.declarer === p.id) { html = 'SÂM'; cls = 'win'; }
    else if (inPlay && a) { html = a.act === 'pass' ? 'Pass' : esc(playName(a.cards)); cls = a.act === 'pass' ? 'fold' : 'raise'; }
    else if (p.away && playing(seat) && live) { html = 'Away'; cls = 'fold'; }
    const tag = $('.tag', el);
    tag.className = `tag ${cls}${html ? '' : ' hidden'}`;
    setHTML(tag, html);
  });
  for (const [id, el] of D.seatEls) if (!seen.has(id)) { el.remove(); D.seatEls.delete(id); }
}

// On a narrow screen the seats would cover the bill, so it goes where the hand was. That depends on the screen alone:
// going by the table's shape, moving the bill would change the shape, and so on for ever.
const narrow = () => innerWidth < 720;

function resultParts(st, m) {
  const r = m.result;
  const name = (pid) => esc(ctx.nameOf(pid, st));
  const head = {
    out: () => `<b>${name(r.winner)}</b> wins the hand`,
    sam: () => `<b>${name(r.winner)}</b> makes Sâm!`,
    broken: () => (r.winner ? `<b>${name(r.winner)}</b> breaks ${name(r.declarer)}'s Sâm!` : `${name(r.declarer)}'s Sâm fails, stuck on a 2`),
    instant: () => `<b>${name(r.winner)}</b> is dealt ${esc(r.label)}!`,
    void: () => 'This hand doesn\'t count',
  }[r.kind]();
  const rows = m.players.filter((p) => !p.left).sort((a, b) => b.delta - a.delta).map((p) => {
    const bill = r.rows.find((x) => x.pid === p.id);
    const why = [];
    if (r.kind === 'out' && bill) {
      why.push(bill.frozen ? 'never played' : `${bill.cards} left`);
      if (bill.twos) why.push(bill.twos > 1 ? `${bill.twos} twos` : 'a 2');
      if (bill.fours) why.push('a four');
      if (r.blamed && r.blamed !== p.id) why.push('paid for');
    }
    if (r.blamed === p.id) why.push('didn\'t block');
    const cards = p.cards?.length ? `<span class="sm-left">${p.cards.map(miniCard).join('')}</span>` : '';
    return `<div class="sm-row"><span class="who">${name(p.id)}</span><span class="why">${why.join(' · ')}</span><b class="${tone(p.delta)}">${signed(p.delta)}</b>${cards}</div>`;
  }).join('');
  const next = st.room.paused ? '⏸ Paused by the host' : st.room.next_round_at ? `${m.hand >= m.hands ? 'Final scores' : 'Next hand'} in <span data-until="${st.room.next_round_at}">…</span>` : '';
  return { head: `<div class="big">${head}</div>`, rows, next: `<div class="sub">${next}</div>` };
}

function renderCenter(st) {
  const r = st.room;
  const m = st.match;
  $('#table').classList.toggle('billed', isLive(st) && m.phase === 'result' && (narrow() || innerHeight < 820));
  let html;
  if (r.status === 'lobby' || !m) {
    html = `${ctx.lobbyBox(st)}<div class="sub sm-rules">3 is low, 2 is high · suits don't matter · first out wins</div>`;
  } else if (m.phase === 'over' || r.status === 'over') {
    const w = m.winners.map((x) => esc(ctx.nameOf(x, st))).join(' & ');
    html = `<div class="dz-over">${w ? `<div class="trophy-sm">🏆</div><div class="big"><b>${w}</b> ${m.winners.length > 1 ? 'share' : 'wins'} game ${r.game_no}!</div>` : '<div class="big">Game ended</div>'}
      ${ctx.isHost(st) ? '<button class="btn primary small" data-act="start">Play again</button>' : '<div class="sub">Waiting for the host to start the next game</div>'}</div>`;
  } else if (m.phase === 'result') {
    const { head, rows, next } = resultParts(st, m);
    html = narrow() ? head + next : `<div class="sm-result">${head}${rows}${next}</div>`;
  } else if (m.phase === 'declare') {
    const n = m.players.filter((p) => !p.left && !p.decided).length;
    html = `<div class="big">Anyone for Sâm?</div>
      <div class="sub long">Play all ten without being beaten once: +20 from everyone. Get stopped: −20 to everyone.</div>
      <div class="sub">${r.paused ? '⏸ Paused by the host' : `Waiting for ${n} · <span data-until="${r.next_round_at}">…</span>`}</div>`;
  } else {
    const lead = esc(ctx.nameOf(m.turn, st));
    const banner = m.declarer ? `<div class="stamp sam">Sâm!</div><div class="sub">Beat <b>${esc(ctx.nameOf(m.declarer, st))}</b> once and the hand is over</div>` : '';
    if (!m.table) html = `${banner}<div class="big">${lead} leads</div><div class="sub">Anything goes</div>`;
    else {
      const t = m.table;
      html = `${banner}${m.chop ? `<div class="stamp chop">Chop! ${m.chop.n}</div>` : ''}
        <div class="table-cards n${t.n}" data-seq="${t.pid}${t.cards[0]}">${t.cards.map((c) => cardHTML(c, 'deal')).join('')}</div>
        <div class="sub"><b>${esc(ctx.nameOf(t.pid, st))}</b> · ${esc(playName(t.cards))}</div>`;
    }
    if (r.paused) html += '<div class="sub">⏸ Paused — no turn timer</div>';
  }
  if (html !== D.centerKey) {
    D.centerKey = html;
    $('#sm-center').innerHTML = html;
    ctx.tick();
  }
}

function renderDock(st) {
  const m = st.match;
  const l = st.legal;
  const p = ctx.me(st);
  const seat = mySeat(st);
  const live = isLive(st);
  const bits = [];
  let btns = '';
  const sentTurn = m && D.sentFor === `turn:${m.round}:${m.seq}`;
  if (l) {
    const cards = legalPlay(st);
    const none = !l.plays.length;
    bits.push(l.lead ? '<span><b>Your lead</b> — play anything</span>'
      : none ? '<span><b>Your turn</b> — nothing you hold beats this</span>'
        : `<span><b>Your turn</b> — beat the ${esc(playName(m.table.cards))} or pass</span>`);
    bits.push('<span class="timer-text" id="my-timer"></span>');
    if (l.block) bits.push(`<span class="warn-text">${esc(ctx.nameOf(l.block.pid, st))} has one card left. If you play a single, make it your ${LABEL(l.block.rank)}${l.lead ? '' : ', and don\'t pass'}, or you may pay for everyone</span>`);
    const label = cards ? `Play ${playName(cards)}` : D.sel.size ? 'Not a legal play' : 'Select cards';
    if (!none) btns += `<button class="btn act-raise" data-g="play" ${cards && !sentTurn ? '' : 'disabled'}>${esc(label)}<kbd>↵</kbd></button>`;
    if (l.pass) btns += `<button class="btn ${none ? 'act-raise' : 'act-check'}" data-g="pass" ${sentTurn ? 'disabled' : ''}>Pass<kbd>P</kbd></button>`;
    if (st.room.settings.hints && !none) btns += '<button class="btn ghost sm-hint" data-g="hint">Hint<kbd>H</kbd></button>';
  } else if (live && playing(seat) && m.phase === 'declare' && !seat.decided) {
    const off = D.sentFor === `declare:${m.round}:${m.seq}` ? 'disabled' : '';
    bits.push(`<span><b>Declare Sâm?</b> ${m.lead === st.me ? 'You lead either way' : 'You\'d take the lead'}</span>`);
    btns = `<button class="btn act-check" data-g="nosam" ${off}>No, play normally<kbd>N</kbd></button><button class="btn act-raise" data-g="sam" ${off}>Sâm!<kbd>S</kbd></button>`;
  } else {
    if (live && playing(seat)) {
      if (m.phase === 'declare') bits.push(`<span>You said <b>${seat.said === 'sam' ? 'Sâm!' : 'no'}</b>. Waiting for the others</span>`);
      else if (m.phase === 'play') bits.push(`<span>Waiting for <b>${esc(ctx.nameOf(m.turn, st))}</b></span>`);
      else if (m.phase === 'result') {
        const done = m.ready.includes(st.me);
        bits.push(`<span>${m.ready.length ? `${m.ready.length} ready` : 'Next hand starts when everyone\'s ready'}</span>`);
        btns = `<button class="btn primary" data-g="ready" ${done ? 'disabled' : ''}>${done ? 'Waiting for the others' : m.hand >= m.hands ? 'See final scores' : 'I\'m ready'}<kbd>↵</kbd></button>`;
      }
    }
    const [more, extra] = idleDock(st, p, playing(seat), 'You\'re out of this game');
    bits.push(...more);
    btns = extra.join('') || btns;
  }
  setHTML($('#sm-actions'), btns);
  setHTML($('#sm-status'), bits.join('<span class="zero">·</span>'));
  renderHand(st);
  ctx.tick();
}

function renderHand(st) {
  const box = $('#sm-hand');
  if (narrow() && isLive(st) && st.match.phase === 'result') {
    box.classList.remove('hidden');
    setHTML(box, `<div class="sm-result">${resultParts(st, st.match).rows}</div>`);
    return;
  }
  const cards = isLive(st) && st.match.phase !== 'result' ? myCards(st) : [];
  box.classList.toggle('hidden', !cards.length);
  const cw = parseFloat(getComputedStyle(box).getPropertyValue('--cw-hand')) || 58;
  const W = Math.max(200, box.clientWidth || 600);
  const n = cards.length;
  const step = n > 1 ? Math.min(cw + 6, (W - cw - 4) / (n - 1)) : cw;
  const usable = st.legal && new Set(st.legal.plays.flat().map((c) => c[0]));
  setHTML(box, cards.map((c, i) => {
    const cls = [D.sel.has(c) ? 'sel' : '', usable && !usable.has(c[0]) ? 'dim' : ''].join(' ');
    return cardHTML(c, cls).replace('<div class="card', `<div data-card="${c}" style="margin-left:${i ? (step - cw).toFixed(1) : 0}px" class="card`);
  }).join(''));
}

// ----------------------------------------------------------------- timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = st.match;
  const live = isLive(st) && m.phase === 'play';
  for (const [id, el] of D.seatEls) {
    const on = live && m.turn === id && m.deadline && m.turn_started;
    setRing(el, on ? m.deadline : null, on ? m.turn_started : null, now);
  }
  const mt = $('#my-timer');
  if (!mt) return;
  if (!live || !m.deadline || !st.legal) { mt.textContent = ''; return; }
  const left = Math.max(0, Math.ceil((m.deadline - now) / 1000));
  mt.textContent = `${left}s`;
  mt.classList.toggle('hurry', left <= 5);
  const key = `${m.round}:${m.seq}`;
  if (left <= 5 && left > 0 && D.hurried !== key) { D.hurried = key; sfx.hurry(); }
}

let lastW = 0;
export function layout() {
  const wrap = $('#table-wrap');
  const table = $('#table');
  if (!wrap || !table) return;
  const { portrait } = fitTable(wrap, table, { reserve: 170 });
  const w = $('#sm-hand')?.clientWidth || 0;
  if (portrait !== D.portrait || Math.abs(w - lastW) > 8) {
    D.portrait = portrait;
    lastW = w;
    if (D.st) { renderSeats(D.st); renderCenter(D.st); renderHand(D.st); }
  }
}

// ----------------------------------------------------------------- input
export function onClick(t) {
  if (t.dataset.card) {
    const c = t.dataset.card;
    if (D.sel.has(c)) D.sel.delete(c); else D.sel.add(c);
    D.hint = -1;
    sfx.clack();
    renderDock(D.st);
    return true;
  }
  switch (t.dataset.g) {
    case 'play': play(); return true;
    case 'pass': send('pass'); return true;
    case 'hint': hint(); return true;
    case 'sam': send('declare', { sam: true }); return true;
    case 'nosam': send('declare', { sam: false }); return true;
    case 'ready': send('ready'); return true;
    case 'back': ctx.send({ t: 'back' }); return true;
    case 'reset-scores':
      ctx.ask('Reset everyone\'s wins to zero?').then((ok) => ok && ctx.send({ t: 'reset' }));
      return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.typing || !D.st?.match) return false;
  const st = D.st;
  const m = st.match;
  const k = e.key.toLowerCase();
  if (k === 'escape' && D.sel.size) { D.sel.clear(); renderDock(st); return true; }
  if (st.legal) {
    if (k === 'enter') play();
    else if (k === 'p' && st.legal.pass) send('pass');
    else if (k === 'h' && st.room.settings.hints) hint();
    else return false;
    return true;
  }
  if (!isLive(st) || !playing(mySeat(st))) return false;
  if (m.phase === 'declare' && !mySeat(st).decided && (k === 's' || k === 'n')) { send('declare', { sam: k === 's' }); return true; }
  if (m.phase === 'result' && k === 'enter' && !m.ready.includes(st.me)) { send('ready'); return true; }
  return false;
}

// ----------------------------------------------------------------- drawer & modal hooks
export const extraTab = {
  label: 'Rules',
  html(st) {
    const s = st.room.settings;
    return `<div class="sm-guide">
      <h3>The aim</h3><p>Ten cards each. Be first to get rid of yours.</p>
      <h3>Card order</h3><p>3 is lowest, then up to K, A, and <b>2 is the highest</b>. Suits don't matter, so equal ranks tie and a tie doesn't beat anything.</p>
      <h3>What you can play</h3><p>A single, a pair, a triple, four of a kind, or a run of three or more in a row.${s.low_run ? ' A 2 can only sit at the low end of a run (A-2-3, 2-3-4).' : ' A 2 can\'t be in a run.'}</p>
      <h3>Beating the table</h3><p>Same kind, same number of cards, higher. Pass and you're out until the table clears. When everyone else has passed, the last to play leads anything.</p>
      <h3>Chops</h3><p>Four of a kind beats a single 2 and takes 10 points off its owner. A higher four can chop that, and then the bill moves on and grows by 10.</p>
      <h3>Declaring Sâm</h3><p>Before the first card, say you'll play all ten without being beaten once. You lead. Make it: +20 from each player. One card on top of yours: −20 to each.</p>
      ${s.block_rule ? '<h3>The last card</h3><p>If the next player has one card left, play your highest single or something that isn\'t a single. If you could have stopped them and didn\'t, you pay for the whole table.</p>' : ''}
      ${s.strict_two ? '<h3>Going out</h3><p>You can\'t go out on a 2. Get rid of it before the end.</p>' : ''}
      ${s.instant ? '<h3>Instant wins</h3><p>A ten-card run, four 2s, ten cards of one colour, three triples or five pairs win at the deal: +20 from each player.</p>' : ''}
      <h3>Paying up</h3><p>1 point per card left, or 20 if you never played one. Plus 10 for each 2 and 10 for each four of a kind still in your hand.</p>
    </div>`;
  },
};

export function playerRow(p) {
  const status = [p.away ? 'away · auto-playing' : '', p.spectating ? 'watching' : ''];
  const pts = p.points != null ? `<span class="${tone(p.points)}">${signed(p.points)}</span>` : '&nbsp;';
  return { status, nums: `<div>${pts}</div><div class="zero">${plural(p.wins || 0, 'win')}</div>` };
}

export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${plural(r.wins || 0, 'win')}</div>` };
}

export function hostButtons(st) { return matchHostButtons(st); }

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
  const w = m.winners.map((x) => esc(ctx.nameOf(x, st))).join(' & ');
  const rows = (m.placings || []).map((pid, i) => {
    const seat = m.players.find((x) => x.id === pid);
    return `<tr class="${m.winners.includes(pid) ? 'first' : ''}"><td>${MEDAL(i)} ${esc(ctx.nameOf(pid, st))}</td><td>${seat.left ? 'left' : seat.won}</td><td>${signed(seat.points)}</td></tr>`;
  }).join('');
  return {
    key: `${st.room.code}-sam-${st.room.game_no}`,
    html: `<div class="trophy">${w ? '🏆' : '🃏'}</div><h2>${w ? `${w} ${m.winners.length > 1 ? 'share it' : 'wins'}!` : 'Game ended'}</h2>
      <p class="sub">Game ${st.room.game_no} · ${plural(m.hand, 'hand')}</p>
      <table class="standings"><thead><tr><th>Player</th><th>Hands won</th><th>Points</th></tr></thead><tbody>${rows}</tbody></table>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return isLive(st) && playing(mySeat(st)) ? 'Leave the room? Your cards leave the hand.' : 'Leave the room?';
}
