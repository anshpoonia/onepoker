// Getaway: a heist crew shares one alarm. Each room, everyone still inside
// secretly picks Sneak (1 share, 1 noise), Grab (2 shares, 2 noise) or Run
// (bank your bag). Too much noise and everyone who stayed is caught.
import { $, esc, hue, initials, setHTML } from '../util.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { verifyCommitment } from '../fair.js';
import { matchHostButtons, plural } from '../match.js';

const EXTRA = {
  dog: { icon: '🐕', name: 'Guard dog', text: '+3 noise if anyone stays — but it guards 50% more cash' },
  coffee: { icon: '☕', name: 'Coffee break', text: 'The guard dozes off: the meter drops by 4 first' },
  diamond: { icon: '💎', name: 'Diamond', text: 'Worth $15,000 — but only if exactly one person grabs' },
};
const PICK = {
  sneak: { icon: '🤫', name: 'Sneak', sub: '1 share · 1 noise' },
  grab: { icon: '💰', name: 'Grab', sub: '2 shares · 2 noise' },
  run: { icon: '🏃', name: 'Run', sub: 'bank your bag' },
};

export const meta = {
  id: 'getaway',
  wide: true, // the house wants the room
  title: 'Getaway',
  icon: '🚨',
  blurb: 'A heist where everyone moves at once. Sneak, grab or run — one shared alarm, and everybody\'s greed sets it off.',
  players: '2–12 players',
  minPlayers: 2,
  startLabel: 'Start the heist',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Heist count applies from the next game; the timer from the next room.',
  fields: [
    { key: 'heists', label: 'Heists per game', type: 'select', def: 5, options: [[3, '3 heists (quick)'], [5, '5 heists'], [7, '7 heists'], [10, '10 heists']] },
    { key: 'choose_seconds', label: 'Time to decide', type: 'select', def: 20, options: [[10, '10 sec'], [15, '15 sec'], [20, '20 sec'], [30, '30 sec'], [45, '45 sec']] },
  ],
  validate() { return null; },
};

const TABLE_HTML = `
  <div class="ga-wrap" id="ga-wrap">
    <div class="ga-flash" id="ga-flash"></div>
    <div class="ga-top" id="ga-top"></div>
    <div class="ga-panel">
      <div class="ga-scene" id="ga-scene"></div>
      <div class="ga-meter" id="ga-meter"></div>
      <div class="ga-room" id="ga-room"></div>
    </div>
    <div class="ga-crew" id="ga-crew"></div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner ga-dock">
    <div class="dock-status" id="ga-status"></div>
    <div class="ga-picks hidden" id="ga-picks"></div>
    <div class="actions" id="ga-actions"></div>
  </div>`;

const PILLS_HTML = '<span class="pill" id="ga-pill"></span>';

let ctx = null;
let D = null;

function fresh() {
  return { st: null, roundSeen: null, sent: null, seen: {}, verified: {}, ticked: null, flashT: null };
}

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#ga-scene'), 'heist');
}

export function unmount() {
  if (D) { clearTimeout(D.flashT); D.fx.close(); }
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  return document.querySelector(`.ga-mate[data-id="${pid}"] .ga-av`);
}

export function title(st) {
  return st.legal && !st.match?.mine ? '● Sneak, grab or run?' : null;
}

// ===================================================================== helpers
const $$money = (n) => `$${Number(n || 0).toLocaleString('en-US')}`;
function live(st) {
  return st.match && st.room.status !== 'lobby' ? st.match : null;
}
function nm(pid) {
  return ctx.nameOf(pid, D.st);
}
function row(m, pid) {
  return m.players.find((p) => p.id === pid);
}
function pct(x) {
  return `${Math.round((x || 0) * 100)}%`;
}

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  if (!m) { D.roundSeen = null; return; }
  const gn = st.room.game_no;
  const key = `${gn}:${m.heist}`;
  if (m.phase === 'choose' && !D.seen[key]) D.seen[key] = m.seal;
  if (D.roundSeen !== m.round) {
    const first = D.roundSeen == null || prev?.game !== 'getaway';
    D.roundSeen = m.round;
    D.sent = null;
    if (!first) phaseEffects(st);
  }
  if ((m.phase === 'summary' || m.phase === 'over') && m.proof && !D.verified[key]) {
    D.verified[key] = true;
    const before = D.seen[key];
    verifyCommitment(m.proof, before, m.proof.hashes.length).then((res) => {
      if (!D) return;
      if (res.ok === true) ctx.addLocalLog(`🔒 Heist ${m.heist}: the alarm (${m.proof.revealed[0].value.split(':')[1]}) and all ${m.proof.hashes.length - 1} rooms match the seal from before room 1`, 'fair');
      else if (res.ok === false) ctx.addLocalLog(`⚠️ Heist ${m.heist}: seal check FAILED — ${res.reason}`, 'warn');
    });
  }
}

function phaseEffects(st) {
  const m = st.match;
  if (m.phase === 'choose') {
    if (m.room_no === 1) sfx.deal(2);
    if (m.inside.includes(st.me)) sfx.tally();
  } else if (m.phase === 'reveal' && m.last) {
    if (m.last.caught) { alarmFlash(); sfx.alarm(); }
    else if (m.last.vault_done) sfx.win();
    else if (m.last.gains && m.last.gains[st.me]) sfx.gain();
    else sfx.chip();
  } else if (m.phase === 'over') {
    (m.winners?.includes(st.me) ? sfx.win : sfx.lose)();
  }
}

function alarmFlash() {
  const el = $('#ga-flash');
  if (!el) return;
  el.classList.remove('on');
  void el.offsetWidth;
  el.classList.add('on');
  clearTimeout(D.flashT);
  D.flashT = setTimeout(() => el?.classList.remove('on'), 2600);
}

export function onError() {
  if (D) D.sent = null;
}

function pick(choice) {
  const l = D.st?.legal;
  if (!l) return;
  if (D.st.match?.mine === choice) return;
  ctx.send({ t: 'pick', choice, round: l.round });
  sfx.clack();
}

// ===================================================================== render
export function render(st) {
  D.st = st;
  const m = live(st);
  $('#ga-pill').textContent = m && m.phase !== 'over' ? `Heist ${m.heist} of ${m.heists}` : `${plural(st.room.settings.heists, 'heist')}`;
  renderTop(st);
  renderScene(st);
  renderMeter(st);
  renderRoom(st);
  renderCrew(st);
  renderDock(st);
}

function renderTop(st) {
  const m = live(st);
  let html = '';
  if (m && m.phase !== 'over') {
    const doors = [];
    for (let i = 1; i <= m.rooms; i++) {
      const vault = i === m.rooms;
      const cls = i < m.room_no ? 'done' : i === m.room_no ? 'now' : '';
      doors.push(`<span class="ga-door ${cls}${vault ? ' vault' : ''}" title="${vault ? 'The vault' : `Room ${i}`}">${vault ? '🏦' : i}</span>`);
    }
    html = `<div class="ga-heist">Heist <b>${m.heist}</b><small>/${m.heists}</small></div><div class="ga-doors">${doors.join('<i></i>')}</div>
      <div class="ga-clock" id="ga-clock"></div>`;
  } else {
    html = '<div class="ga-heist">🚨 <b>Getaway</b></div>';
  }
  setHTML($('#ga-top'), html);
  ctx.tick();
}

// The corridor. It repeats what the rest of the page says, for the eye.
function renderScene(st) {
  const m = live(st);
  const idle = !m || m.phase === 'over';
  $('#ga-scene').classList.toggle('off', idle);
  if (idle) { // before and after a game: the crew waits in the hall
    D.fx.sync({ rooms: m?.rooms || 7, room: 1, cash: 50000, diamond: false, danger: 0, alarm: false, cracked: false, crew: st.players.map((p) => ({ id: p.id, text: initials(p.name), color: `hsl(${hue(p.name)}, 70%, 55%)`, state: 'in' })) });
    return;
  }
  const L = m.phase === 'reveal' ? m.last : null;
  const meter = L ? L.meter : m.meter;
  const state = (p) => (L ? (!L.picks?.[p.id] || L.picks[p.id] === 'run' ? 'ran' : L.caught ? 'caught' : 'in') : p.inside ? 'in' : 'ran');
  D.fx.sync({
    rooms: m.rooms,
    room: m.room_no,
    cash: m.phase === 'choose' ? m.card?.cash : L?.caught ? L.card.cash : 0,
    diamond: m.phase === 'choose' && m.card?.extra === 'diamond',
    danger: meter < m.lo ? (0.5 * meter) / m.lo : 0.5 + (0.5 * (meter - m.lo)) / Math.max(1, m.hi - m.lo),
    alarm: !!L?.caught,
    cracked: m.phase !== 'choose' && !!m.last?.vault_done,
    crew: m.players.map((p) => ({ id: p.id, text: initials(nm(p.id)), color: `hsl(${hue(nm(p.id))}, 70%, 55%)`, state: state(p) })),
  });
}

function renderMeter(st) {
  const m = live(st);
  const el = $('#ga-meter');
  if (!m) { setHTML(el, ''); el.classList.add('hidden'); return; }
  el.classList.remove('hidden');
  const top = m.hi + 2;
  const at = (x) => `${Math.min(100, (x / top) * 100)}%`;
  const last = m.last;
  const shown = last ? last.meter : m.meter;
  const alarm = m.outcome?.alarm;
  const tripped = last?.caught;
  const odds = m.odds;
  {
    const zone = `<div class="ga-zone" style="left:${at(m.lo)};width:calc(${at(m.hi + 1)} - ${at(m.lo)})"></div>`;
    const safe = m.safe ? `<div class="ga-safe" style="left:${at(m.safe)}" title="The alarm is above this — it held"></div>` : '';
    const fill = `<div class="ga-fill${tripped ? ' tripped' : ''}" style="width:${at(shown)}"></div>`;
    const before = last && last.before !== last.meter ? `<div class="ga-prev" style="left:${at(last.before)}"></div>` : '';
    const alarmMark = alarm ? `<div class="ga-alarm-mark" style="left:${at(alarm)}" title="The alarm was set at ${alarm}"></div>` : '';
    const ticks = [0, m.lo, m.hi].map((v) => `<span style="left:${at(v)}">${v}</span>`).join('');
    const label = m.phase === 'summary' || m.phase === 'over'
      ? `The alarm was set at <b>${alarm}</b>${tripped ? ' — and it went off' : ''}`
      : `Alarm trips somewhere between <b>${m.lo}</b> and <b>${m.hi}</b> · noise <b>${shown}</b>`;
    const oddsLine = odds && m.phase === 'choose' && m.inside.length
      ? `<div class="ga-odds"><span class="zero">Chance of the alarm:</span><span>all sneak <b class="${odds.sneak > 0.4 ? 'hot' : odds.sneak > 0.15 ? 'warm' : 'cool'}">${pct(odds.sneak)}</b></span><span>all grab <b class="${odds.grab > 0.4 ? 'hot' : odds.grab > 0.15 ? 'warm' : 'cool'}">${pct(odds.grab)}</b></span></div>`
      : '';
    setHTML(el, `<div class="ga-mlabel">${label}</div><div class="ga-bar">${zone}${fill}${before}${safe}${alarmMark}<div class="ga-ticks">${ticks}</div></div>${oddsLine}`);
  }
}

function roomCardHTML(m) {
  const c = m.card;
  if (!c) return '';
  const vault = c.kind === 'vault';
  const x = c.extra ? EXTRA[c.extra] : null;
  return `<div class="ga-card${vault ? ' vault' : ''}${c.extra ? ` x-${c.extra}` : ''}">
    <div class="ga-kicker">${vault ? '🏦 The vault' : `Room ${m.room_no}`}</div>
    <div class="ga-cash">${$$money(c.cash)}</div>
    <div class="ga-split">split by shares among whoever stays</div>
    ${x ? `<div class="ga-extra"><span>${x.icon}</span><div><b>${x.name}</b><small>${x.text}</small></div></div>` : ''}
    ${vault ? '<div class="ga-extra"><span>🏁</span><div><b>Last room</b><small>Get through it and everyone inside walks out with their bag</small></div></div>' : ''}
  </div>`;
}

function renderRoom(st) {
  const m = live(st);
  const el = $('#ga-room');
  let html = '';
  if (!m) {
    html = `${ctx.lobbyBox(st)}<ul class="ga-how">
      <li><b>Every room</b>, everyone still inside secretly picks: <b>🤫 Sneak</b> (1 share), <b>💰 Grab</b> (2 shares, twice the noise) or <b>🏃 Run</b> (bank your bag).</li>
      <li><b>All the noise adds up</b> on one alarm. Nobody knows exactly where it trips.</li>
      <li><b>If it goes off</b>, everyone who stayed loses this heist's bag. Most money after the last heist wins.</li></ul>`;
  } else if (m.phase === 'choose') {
    html = roomCardHTML(m);
  } else if (m.phase === 'reveal' && m.last) {
    const L = m.last;
    const cash = L.card.cash;
    let head;
    let cls = '';
    if (L.caught) { head = '<div class="ga-big alarm">🚨 ALARM!</div><div class="ga-sub">Everyone who stayed is caught and loses their bag</div>'; cls = 'alarm'; }
    else if (L.vault_done) { head = '<div class="ga-big win">🏁 Vault cracked!</div><div class="ga-sub">Everyone still inside got away clean</div>'; cls = 'win'; }
    else if (!Object.keys(L.gains || {}).length) { head = '<div class="ga-big">🏃 Everyone ran</div>'; }
    else { head = `<div class="ga-big">💰 ${$$money(cash)} split</div><div class="ga-sub">Noise +${L.noise} → ${L.meter}${L.card.extra === 'coffee' ? ' (after the coffee break)' : ''}</div>`; }
    const dia = L.card.extra === 'diamond' ? `<div class="ga-sub">${L.diamond ? `💎 ${esc(nm(L.diamond))} grabbed the diamond alone!` : '💎 The diamond was dropped'}</div>` : '';
    html = `<div class="ga-result ${cls}">${head}${dia}</div>`;
  } else if (m.phase === 'summary' && m.outcome) {
    const o = m.outcome;
    const rows = [...m.players].sort((a, b) => b.banked - a.banked).map((p) => `<li><span>${esc(nm(p.id))}</span><b>${$$money(p.banked)}</b></li>`).join('');
    html = `<div class="ga-result ${o.caught ? 'alarm' : 'win'}"><div class="ga-big">Heist ${o.heist} over</div>
      <div class="ga-sub">${o.caught ? `Caught in ${o.rooms === m.rooms ? 'the vault' : `room ${o.rooms}`}` : 'Nobody got caught'} · the alarm was set at ${o.alarm}</div>
      <ul class="ga-board">${rows}</ul>${m.heist < m.heists ? `<div class="ga-sub">Heist ${m.heist + 1} in <span id="ga-next">…</span></div>` : ''}</div>`;
  } else if (m.phase === 'over') {
    const top = [...m.players].sort((a, b) => b.banked - a.banked);
    const w = m.winners || [];
    html = `<div class="ga-result win"><div class="ga-big">${w.length ? `🏆 ${esc(w.map(nm).join(' & '))}${w.length > 1 ? ' tie!' : ' wins!'}` : 'Game ended'}</div>
      <ul class="ga-board">${top.map((p, i) => `<li><span>${['🥇', '🥈', '🥉'][i] || ''} ${esc(nm(p.id))}</span><b>${$$money(p.banked)}</b></li>`).join('')}</ul>
      ${ctx.isHost(st) ? '<button class="btn primary small" data-act="start">Play again</button>' : ''}</div>`;
  }
  setHTML(el, html);
}

function renderCrew(st) {
  const m = live(st);
  const box = $('#ga-crew');
  if (!m) {
    setHTML(box, st.players.map((p) => `<div class="ga-mate" data-id="${p.id}"><div class="ga-av" style="--h:${hue(p.name)}">${esc(initials(p.name))}</div><div class="ga-nm">${esc(p.name)}${p.id === st.me ? ' <small>(you)</small>' : ''}</div></div>`).join(''));
    return;
  }
  const L = m.phase === 'reveal' || m.phase === 'summary' ? m.last : null;
  const html = m.players.map((p) => {
    const pl = st.players.find((x) => x.id === p.id);
    const name = nm(p.id);
    let status = '';
    let cls = '';
    const choice = L?.picks?.[p.id];
    if (m.phase === 'choose') {
      if (p.inside) { status = p.ready ? '<span class="ok">✓ decided</span>' : '<span class="zero">thinking…</span>'; cls = 'in'; }
      else status = '<span class="zero">outside</span>';
      if (p.id === st.me && m.mine) status = `<span class="ok">${PICK[m.mine].icon} ${PICK[m.mine].name}</span>`;
    } else if (choice) {
      const caught = L.caught && choice !== 'run';
      cls = caught ? 'caught' : choice;
      const gain = L.gains?.[p.id];
      status = `<span class="ga-pick p-${choice}">${PICK[choice].icon} ${PICK[choice].name}</span>${caught ? `<span class="neg">−${$$money(L.lost?.[p.id])}</span>` : gain ? `<span class="pos">+${$$money(gain)}</span>` : ''}`;
    } else if (m.phase !== 'over') {
      status = p.inside ? '' : '<span class="zero">outside</span>';
    }
    const offline = pl && !pl.connected ? ' offline' : '';
    return `<div class="ga-mate ${cls}${p.id === st.me ? ' me' : ''}${offline}" data-id="${p.id}">
      <div class="ga-av" style="--h:${hue(name)}">${esc(initials(name))}</div>
      <div class="ga-nm">${esc(name)}${pl?.host ? ' <span class="icons">👑</span>' : ''}</div>
      <div class="ga-money">${p.inside || (L && L.picks?.[p.id] && L.picks[p.id] !== 'run') ? `<span title="In the bag this heist">👜 ${$$money(p.bag)}</span>` : ''}<span title="Banked">🏦 ${$$money(p.banked)}</span></div>
      <div class="ga-st">${status}</div></div>`;
  }).join('');
  setHTML(box, html);
}

function renderDock(st) {
  const m = live(st);
  const l = st.legal;
  const picks = $('#ga-picks');
  const bits = [];
  let btns = '';
  picks.classList.toggle('hidden', !l);
  if (l) {
    const me = row(m, st.me);
    const cur = m.mine;
    setHTML(picks, ['sneak', 'grab', 'run'].map((k) => {
      const sub = k === 'run' ? `bank ${$$money(me?.bag)}` : PICK[k].sub;
      return `<button class="ga-btn b-${k}${cur === k ? ' on' : ''}" data-g="pick" data-k="${k}"><span class="ic">${PICK[k].icon}</span><span class="nm">${PICK[k].name}</span><small>${sub}</small></button>`;
    }).join(''));
    bits.push(cur ? `<span>You picked <b>${PICK[cur].name}</b> — change it until everyone's decided</span>` : '<span><b>Sneak, grab or run?</b> Nobody sees your pick until everyone has chosen</span>');
    bits.push('<span class="timer-text" id="ga-dock-timer"></span>');
  } else if (!m) {
    if (ctx.isHost(st)) btns = `<button class="btn primary" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start the heist</button>`;
    else bits.push('<span>Waiting for the host to start the heist</span>');
  } else if (m.phase === 'choose') {
    const me = row(m, st.me);
    if (!me) bits.push('<span>You join the crew from the next heist</span>');
    else bits.push(`<span>You're out of this heist — banked <b>${$$money(me.banked)}</b>. Watch them sweat.</span>`);
  } else if (m.phase === 'reveal') {
    const ending = m.last && (m.last.caught || m.last.vault_done || !m.inside.length);
    bits.push(`<span>${ending ? 'Heist over — results' : 'Next room'} in <span id="ga-dock-next">…</span></span>`);
  } else if (m.phase === 'summary') {
    bits.push(m.heist < m.heists ? `<span>Next heist in <span id="ga-dock-next">…</span></span>` : '<span>Final results coming up…</span>');
  } else if (m.phase === 'over' && ctx.isHost(st)) {
    btns = '<button class="btn primary" data-act="start">Play again</button>';
  }
  setHTML($('#ga-status'), bits.join(''));
  setHTML($('#ga-actions'), btns);
  ctx.tick();
}

// ===================================================================== timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = live(st);
  const on = m && st.room.status === 'playing' && m.deadline && !st.room.paused && m.phase !== 'over';
  const left = on ? Math.max(0, m.deadline - now) : 0;
  const secs = Math.ceil(left / 1000);
  const c = $('#ga-clock');
  if (c) {
    c.textContent = st.room.paused ? '⏸' : on && m.phase === 'choose' ? `${secs}` : '';
    c.classList.toggle('hurry', on && m.phase === 'choose' && secs <= 5);
  }
  for (const id of ['#ga-dock-timer', '#ga-dock-next', '#ga-next']) {
    const el = $(id);
    if (el) el.textContent = on ? `${secs}s` : '';
  }
  if (on && m.phase === 'choose' && st.legal && !m.mine && secs <= 5 && secs > 0) {
    const key = `${m.round}:${secs}`;
    if (D.ticked !== key) { D.ticked = key; sfx.hurry(); }
  }
}

export function layout() {}

// ===================================================================== input
export function onClick(t) {
  switch (t.dataset.g) {
    case 'pick': pick(t.dataset.k); return true;
    case 'reset-scores':
      ctx.ask('Reset everyone\'s wins to zero?').then((ok) => ok && ctx.send({ t: 'reset' }));
      return true;
    default: return false;
  }
}

export function onKey(e) {
  if (e.typing || !D.st?.legal) return false;
  const k = e.key.toLowerCase();
  const map = { s: 'sneak', '1': 'sneak', g: 'grab', '2': 'grab', r: 'run', '3': 'run' };
  if (!map[k]) return false;
  pick(map[k]);
  return true;
}

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p, st) {
  const m = live(st);
  const r = m ? row(m, p.id) : null;
  return { status: [r ? `banked ${$$money(r.banked)}` : ''], nums: `<div class="zero">${plural(p.wins || 0, 'win')}</div>` };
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
  const ranked = [...m.players].sort((a, b) => b.banked - a.banked);
  const won = m.winners.includes(st.me);
  const titleText = !m.winners.length ? 'Game ended' : won ? (m.winners.length > 1 ? 'You tied for the win!' : 'You got away with it!') : `${m.winners.map(nm).join(' & ')} ${m.winners.length > 1 ? 'tie' : 'wins'}!`;
  const rows = ranked.map((p, i) => `<tr class="${m.winners.includes(p.id) ? 'first' : ''}"><td>${['🥇', '🥈', '🥉'][i] || `#${i + 1}`} ${esc(nm(p.id))}${p.id === st.me ? ' <small>(you)</small>' : ''}</td><td>${$$money(p.banked)}</td></tr>`).join('');
  const heists = m.history.map((h) => `<li><span class="when">Heist ${h.heist}</span><span>${h.caught ? `🚨 Alarm in ${h.rooms === m.rooms ? 'the vault' : `room ${h.rooms}`}` : h.rooms === m.rooms ? '🏁 Vault cracked' : '🏃 Everyone got out'} · alarm set at ${h.alarm} (range ${h.lo}–${h.hi})</span></li>`).join('');
  return {
    key: `${st.room.code}-getaway-${st.room.game_no}`,
    html: `<div class="trophy">${won ? '💰' : '🚨'}</div><h2>${esc(titleText)}</h2><p class="sub">Game ${st.room.game_no} · ${plural(m.history.length, 'heist')}</p>
      <table class="standings"><thead><tr><th>Crew</th><th>Banked</th></tr></thead><tbody>${rows}</tbody></table>
      ${heists ? `<ol class="ga-hist">${heists}</ol>` : ''}`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return st.room.status === 'playing' ? 'Leave the crew? Your banked cash goes with you.' : 'Leave the room?';
}
