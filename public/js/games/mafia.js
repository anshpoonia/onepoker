// Mafia UI. The server is the narrator: this module draws the village (every
// player around a town square, you at the bottom), the sky in the middle
// (phase, clock, news, votes) and the dock with your secret role and your move.
import { $, esc, hue, initials, setHTML } from '../util.js';
import { seatPoint } from '../table.js';
import { sfx, isMuted } from '../sound.js';
import { open3D } from '../stage.js';
import { verifyCommitment } from '../fair.js';
import { matchHostButtons, plural } from '../match.js';

const GUIDE_URL = 'https://github.com/anshpoonia/onepoker/blob/main/docs/mafia.md';

const ROLE = {
  mafia: {
    icon: '🔪', name: 'Mafia', article: 'Mafia', team: 'mafia',
    blurb: 'Every night you and your partners choose someone to kill. By day, act innocent and steer the vote toward someone else.',
    goal: 'Win when the Mafia are as many as everyone else.',
  },
  doctor: {
    icon: '🩺', name: 'Doctor', article: 'the Doctor', team: 'town',
    blurb: 'Every night, pick one person to protect. If the Mafia attack them, they survive. You may protect yourself, but never the same person two nights in a row.',
    goal: 'Win with the Town when every Mafia member is gone.',
  },
  detective: {
    icon: '🔍', name: 'Detective', article: 'the Detective', team: 'town',
    blurb: 'Every night, investigate one person. At dawn you learn if they are Mafia. Reveal what you know carefully — the Mafia will come for you.',
    goal: 'Win with the Town when every Mafia member is gone.',
  },
  villager: {
    icon: '🌾', name: 'Villager', article: 'a Villager', team: 'town',
    blurb: 'No night power — your weapon is your vote. Listen, ask questions, watch who defends whom, and catch the liars.',
    goal: 'Win with the Town when every Mafia member is gone.',
  },
};

const PROMPT = {
  kill: { icon: '🔪', text: 'Choose who the Mafia kill tonight', done: 'Your target' },
  protect: { icon: '🩺', text: 'Choose who to protect tonight', done: 'Protecting' },
  check: { icon: '🔍', text: 'Choose who to investigate', done: 'Investigating' },
  suspect: { icon: '🤔', text: 'Who do you suspect?', done: 'Your hunch' },
};

const CHANNEL = { mafia: '🔪 Mafia', dead: '👻 Ghosts', town: 'Town' };

export const meta = {
  id: 'mafia',
  title: 'Mafia',
  icon: '🔪',
  blurb: 'Secret roles, night kills and a town vote. Find the killers before they take over the village.',
  players: '4–16 players',
  minPlayers: 4,
  startLabel: 'Deal the roles',
  endConfirm: 'End this game now? Every role will be revealed and nobody wins.',
  resetConfirm: null,
  hostHint: 'Role changes apply from the next game. Timer changes apply from the next phase.',
  fields: [
    { key: 'mafia', label: 'Mafia members', type: 'select', def: 0, options: [[0, 'Auto (about 1 in 4)'], [1, '1'], [2, '2'], [3, '3'], [4, '4']] },
    { key: 'day_seconds', label: 'Discussion time', type: 'select', def: 150, options: [[60, '1 min'], [90, '90 sec'], [150, '2½ min'], [240, '4 min'], [420, '7 min'], [900, '15 min']] },
    { key: 'doctor', label: 'Doctor — protects one person each night', short: 'Doctor', type: 'check', def: true },
    { key: 'detective', label: 'Detective — investigates one person each night', short: 'Detective', type: 'check', def: true },
    { key: 'night_seconds', label: 'Night time', type: 'select', def: 45, more: true, options: [[30, '30 sec'], [45, '45 sec'], [60, '1 min'], [90, '90 sec']] },
    { key: 'vote_seconds', label: 'Voting time', type: 'select', def: 60, more: true, options: [[30, '30 sec'], [60, '1 min'], [90, '90 sec'], [120, '2 min']] },
  ],
  validate() { return null; },
};

const TABLE_HTML = `
  <div class="mf-wrap" id="mf-wrap">
    <div class="mf-square" id="mf-square">
      <div class="mf-ground"></div>
      <div class="mf-center" id="mf-center"></div>
      <div class="mf-toks" id="mf-toks"></div>
    </div>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner mf-dock">
    <div class="mf-top" id="mf-top"></div>
    <div class="mf-info hidden" id="mf-info"></div>
    <div class="actions" id="mf-actions"></div>
  </div>`;

const PILLS_HTML = `
  <span class="pill" id="mf-pill-phase"></span>
  <span class="pill subtle" id="mf-pill-alive"></span>`;

const TOK_HTML = `
  <div class="mf-av"><span class="ini"></span><span class="mf-mark"></span></div>
  <div class="mf-nm"></div>
  <div class="mf-sub"></div>
  <div class="mf-badge hidden"></div>
  <div class="mf-bubble hidden"></div>`;

const RING_C = 2 * Math.PI * 46;

let ctx = null;
let D = null;

function fresh() {
  return {
    st: null, toks: new Map(), lastChat: null, seesAll: null, roundSeen: null,
    seen: {}, myRole: {}, verified: {}, sent: null, hurried: null, bubbles: new Map(),
  };
}

function onPeekDown(e) { if (e.target.closest?.('[data-peek]')) document.body.classList.add('mf-peek'); }
function onPeekUp() { document.body.classList.remove('mf-peek'); }

export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#mf-wrap'), 'village');
  document.body.classList.toggle('mf-hide', !!c.storage.get('felt.mafia.hide', false));
  document.addEventListener('pointerdown', onPeekDown);
  document.addEventListener('pointerup', onPeekUp);
  document.addEventListener('pointercancel', onPeekUp);
}

export function unmount() {
  document.removeEventListener('pointerdown', onPeekDown);
  document.removeEventListener('pointerup', onPeekUp);
  document.removeEventListener('pointercancel', onPeekUp);
  document.body.classList.remove('mf-hide', 'mf-peek');
  delete document.body.dataset.mfTime;
  D?.fx.close();
  for (const t of D?.bubbles.values() || []) clearTimeout(t);
  try { window.speechSynthesis?.cancel(); } catch {}
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  return D?.toks.get(pid) || null;
}

export function title(st) {
  return needsMe(st) ? '● Your move' : null;
}

// ===================================================================== helpers
function live(st) {
  return st.match && st.room.status !== 'lobby' ? st.match : null;
}
function rowOf(st, pid) {
  return st.match?.players.find((r) => r.id === pid) || null;
}
function nm(pid) {
  return ctx.nameOf(pid, D.st);
}
function alive(st) {
  return !!live(st)?.me?.alive;
}
function needsMe(st) {
  const l = st.legal;
  if (!l || st.room.status !== 'playing') return false;
  if (l.kind === 'ready') return !l.ready && st.match.phase === 'roles';
  return !l.current;
}
function clockText(ms) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return s >= 60 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` : `${s}`;
}
function roleBadge(role, cls = '') {
  const r = ROLE[role];
  return r ? `<span class="mf-rb role-${role} ${cls}">${r.icon} ${r.name}</span>` : '';
}
function avatarHTML(pid, extra = '') {
  const name = nm(pid);
  return `<span class="mf-mini" style="--h:${hue(name)}" ${extra}>${esc(initials(name))}</span>`;
}
function deathWords(d) {
  if (!d) return '';
  if (d.how === 'night') return `killed on night ${d.n}`;
  if (d.how === 'vote') return `voted out on day ${d.n}`;
  return d.n ? `left on ${d.phase === 'night' ? 'night' : 'day'} ${d.n}` : 'left';
}
function timeOfDay(st) {
  const m = live(st);
  if (!m) return 'dusk';
  if (m.phase === 'over') return m.winner_side === 'mafia' ? 'blood' : m.winner_side === 'town' ? 'day' : 'dusk';
  return { roles: 'night', night: 'night', dawn: 'dawn', day: 'day', vote: 'day', verdict: 'dusk' }[m.phase] || 'dusk';
}
function verdictReason(v) {
  if (v.why === 'tie') return `the vote was tied between ${v.leaders.map((p) => esc(nm(p))).join(' and ')}`;
  if (v.why === 'skip') return 'the town chose to skip';
  return 'nobody voted';
}

// ===================================================================== narration
function narration(st) {
  const m = live(st);
  if (!m) return '';
  switch (m.phase) {
    case 'roles': return 'Look at your role — and keep it secret.';
    case 'night': return 'The village sleeps. Some of its people do not.';
    case 'dawn': {
      const nws = m.news;
      if (!nws || !nws.killed) return 'Nobody died last night.';
      return `${nm(nws.killed)} was killed in the night. ${nm(nws.killed)} was ${ROLE[nws.role].article}.`;
    }
    case 'day': return 'Discuss. Who among you is lying?';
    case 'vote': return 'Time to vote. Most votes is out — a tie means nobody.';
    case 'verdict': {
      const v = m.verdict;
      if (!v) return '';
      if (v.out) return `The town has voted out ${nm(v.out)}. ${nm(v.out)} was ${ROLE[v.role].article}.`;
      return `Nobody is voted out — ${verdictReason(v).replace(/<[^>]+>/g, '')}.`;
    }
    case 'over':
      if (m.winner_side === 'town') return 'Every Mafia member is gone. The Town wins!';
      if (m.winner_side === 'mafia') return 'The Mafia now control the village. The Mafia win!';
      return 'The game has ended.';
    default: return '';
  }
}

function speak(text) {
  if (!text || !ctx.storage.get('felt.mafia.voice', false) || isMuted()) return;
  try {
    const synth = window.speechSynthesis;
    if (!synth) return;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text.replace(/[^\p{L}\p{N}\s.,!?'’—-]/gu, ''));
    u.rate = 0.95;
    u.pitch = 0.85;
    synth.speak(u);
  } catch {}
}

// ===================================================================== state
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  const sameGame = prev?.game === 'mafia';
  const seesAll = !!m?.sees_all;
  if (D.seesAll === false && seesAll) ctx.rebuildLog(); // the whispers just became readable
  D.seesAll = seesAll;
  document.body.dataset.mfTime = timeOfDay(st);

  const chats = st.log.filter((e) => e.kind === 'chat' && e.pid);
  const newest = chats.length ? chats[chats.length - 1].id : 0;
  if (D.lastChat == null || !sameGame) D.lastChat = newest;
  for (const e of chats) {
    if (e.id <= D.lastChat) continue;
    if (m && st.room.status === 'playing') bubble(e);
  }
  D.lastChat = Math.max(D.lastChat, newest);

  if (!m) { D.roundSeen = null; return; }
  const gn = st.room.game_no;
  if (m.phase !== 'over') {
    if (!D.seen[gn]) D.seen[gn] = m.commitment;
    if (m.me && !D.myRole[gn]) D.myRole[gn] = m.me.role;
  }
  if (D.roundSeen !== m.round) {
    const first = D.roundSeen == null || !sameGame;
    D.roundSeen = m.round;
    D.sent = null;
    if (!first) phaseEffects(st, prev);
  }
  if (m.phase === 'over' && m.fairness && !D.verified[gn]) verifyRoles(st, gn);
}

function phaseEffects(st, prev) {
  const m = st.match;
  const pm = prev?.match;
  if (pm && pm.phase === m.phase && m.phase !== 'over') return;
  switch (m.phase) {
    case 'roles': sfx.deal(3); break;
    case 'night': sfx.night(); break;
    case 'dawn': (m.news?.killed ? sfx.death : sfx.dawn)(); break;
    case 'vote': ctx.yourTurn(); break;
    case 'verdict': sfx.gavel(); if (m.verdict?.out) setTimeout(() => sfx.death(), 350); break;
    case 'over': {
      const mine = m.me ? ROLE[m.me.role].team : null;
      if (mine && m.winner_side) (mine === m.winner_side ? sfx.win : sfx.lose)();
      break;
    }
    default: break;
  }
  speak(narration(st));
}

function bubble(e) {
  const el = D.toks.get(e.pid);
  if (!el) return;
  const b = $('.mf-bubble', el);
  b.textContent = e.text.length > 70 ? `${e.text.slice(0, 68)}…` : e.text;
  b.className = `mf-bubble${e.ch ? ` ch-${e.ch}` : ''}`;
  clearTimeout(D.bubbles.get(e.pid));
  D.bubbles.set(e.pid, setTimeout(() => { b.classList.add('hidden'); }, 4500));
}

function verifyRoles(st, gn) {
  const m = st.match;
  D.verified[gn] = 'pending';
  const D0 = D;
  const seenRoot = D.seen[gn];
  const mine = D.myRole[gn];
  verifyCommitment(m.fairness, seenRoot, m.players.length).then((res) => {
    if (D !== D0) return;
    D.verified[gn] = res;
    const myReveal = m.fairness.revealed.find((r) => r.value.startsWith(`${st.me}:`));
    const myOk = !mine || !myReveal || myReveal.value === `${st.me}:${mine}`;
    if (res.ok === true && myOk) ctx.addLocalLog(`🔒 Roles check out: all ${m.players.length} match the seal made ${seenRoot ? 'before night 1' : 'at the start (you joined later)'}`, 'fair');
    else if (res.ok === false || !myOk) ctx.addLocalLog(`⚠️ Role check FAILED — ${myOk ? res.reason : 'your role changed during the game'}`, 'warn');
  });
}

export function onError() {
  if (D) D.sent = null;
}

function send(t, extra) {
  const l = D.st?.legal;
  if (!l) return;
  const key = `${t}:${l.round}:${extra.target ?? extra.value}`;
  if (D.sent === key) return;
  D.sent = key;
  if (!ctx.send({ t, round: l.round, ...extra })) { D.sent = null; return; }
  sfx.pick();
}

// ===================================================================== render
export function render(st) {
  D.st = st;
  renderPills(st);
  renderToks(st);
  renderVillage(st);
  renderCenter(st);
  renderDock(st);
}

function renderPills(st) {
  const m = live(st);
  const phase = $('#mf-pill-phase');
  const alivePill = $('#mf-pill-alive');
  if (!m) {
    phase.textContent = `${st.players.length} in the village`;
    alivePill.textContent = st.room.mix;
    return;
  }
  const label = { roles: 'Roles dealt', night: `🌙 Night ${m.n}`, dawn: `☀️ Day ${m.n}`, day: `☀️ Day ${m.n}`, vote: `⚖️ Day ${m.n} vote`, verdict: `⚖️ Day ${m.n}`, over: 'Game over' }[m.phase];
  phase.textContent = st.room.paused && m.phase !== 'over' ? `⏸ ${label}` : label;
  const mafiaLeft = m.mix.mafia - m.players.filter((r) => !r.alive && r.role === 'mafia').length;
  alivePill.textContent = `${m.alive} alive · ${mafiaLeft} Mafia left`;
}

// ----------------------------------------------------------------- the village
// The scenery only knows what everybody knows: who is alive, and the time of day.
function renderVillage(st) {
  D.fx.sync({
    time: timeOfDay(st),
    people: [...D.toks.values()].map((el) => ({ x: parseFloat(el.style.left), y: parseFloat(el.style.top), alive: !el.classList.contains('dead') })),
  });
}

function renderToks(st) {
  const m = live(st);
  const box = $('#mf-toks');
  const ids = m ? m.players.map((r) => r.id) : st.players.map((p) => p.id);
  const i = ids.indexOf(st.me);
  const order = i >= 0 ? ids.slice(i).concat(ids.slice(0, i)) : ids;
  const n = order.length;
  for (const [pid, el] of D.toks) {
    if (!order.includes(pid)) { el.remove(); D.toks.delete(pid); }
  }
  const legal = st.legal;
  const targets = legal && (legal.kind === 'act' || legal.kind === 'vote') ? new Set(legal.targets) : null;
  const me = m?.me;
  const picks = me?.picks || {};
  const pickCount = {};
  for (const t of Object.values(picks)) if (t) pickCount[t] = (pickCount[t] || 0) + 1;
  const moves = m?.night_moves || {};
  const voteCount = {};
  for (const t of Object.values(m?.votes || {})) voteCount[t] = (voteCount[t] || 0) + 1;
  const checks = new Map();
  for (const c of (m?.sees_all ? m.checks : me?.checks) || []) checks.set(c.target, c.mafia);

  order.forEach((pid, k) => {
    let el = D.toks.get(pid);
    if (!el) {
      el = document.createElement('div');
      el.className = 'mf-tok';
      el.innerHTML = TOK_HTML;
      box.appendChild(el);
      D.toks.set(pid, el);
    }
    const pt = seatPoint(k, n, 1, 0);
    el.style.left = `${pt.x}%`;
    el.style.top = `${pt.y}%`;
    el.dataset.vy = pt.y < 25 ? 'top' : 'mid'; // speech bubbles drop below tokens on the top edge…
    el.dataset.hx = pt.x < 20 ? 'left' : pt.x > 80 ? 'right' : 'mid'; // …and lean inward at the sides
    const p = st.players.find((x) => x.id === pid);
    const row = m ? rowOf(st, pid) : null;
    const name = p?.name || nm(pid);
    const isMe = pid === st.me;
    const dead = row && !row.alive;
    const role = row?.role || null;
    const can = !!targets?.has(pid);
    const current = legal?.current === pid;
    el.classList.toggle('me', isMe);
    el.classList.toggle('dead', !!dead);
    el.classList.toggle('offline', !!p && !p.connected);
    el.classList.toggle('gone', !p);
    el.classList.toggle('can', can);
    el.classList.toggle('picked', current);
    el.classList.toggle('mate', !!m && me?.role === 'mafia' && role === 'mafia' && !isMe);
    el.classList.toggle('ready', !!m && (m.phase === 'day' || m.phase === 'roles') && m.ready.includes(pid));
    el.classList.toggle('voted', !!m && m.phase === 'vote' && pid in m.votes);
    el.classList.toggle('found-mafia', checks.get(pid) === true && !dead);
    el.classList.toggle('found-clear', checks.get(pid) === false && !dead);
    el.classList.toggle('vote-target', !!m && m.phase === 'vote' && (voteCount[pid] || 0) > 0);
    el.dataset.power = legal?.power || legal?.kind || '';
    if (can) { el.dataset.g = 'pick'; el.dataset.id = pid; } else { delete el.dataset.g; delete el.dataset.id; }
    const av = $('.mf-av', el);
    av.style.setProperty('--h', hue(name));
    $('.ini', av).textContent = dead ? '💀' : initials(name);
    const markBits = [];
    if (role && (dead || m?.sees_all || isMe || (me?.role === 'mafia' && role === 'mafia'))) markBits.push(ROLE[role].icon);
    setHTML($('.mf-mark', el), markBits.join(''));
    $('.mf-mark', el).classList.toggle('mf-secret', !dead && !m?.sees_all);
    const icons = [p?.host ? '👑' : '', p && !p.connected ? '📵' : ''].filter(Boolean).join('');
    setHTML($('.mf-nm', el), `${esc(name)}${icons ? ` <span class="icons">${icons}</span>` : ''}`);
    let sub = '';
    if (dead) sub = `<span class="dead-role role-${role}">${ROLE[role]?.name || ''}</span>`;
    else if (isMe && m) sub = '<span class="you">you</span>';
    else if (p?.spectating) sub = '<span class="you">watching</span>';
    else if (!m && isMe) sub = '<span class="you">you</span>';
    setHTML($('.mf-sub', el), sub);
    el.title = dead ? `${name} — ${ROLE[role]?.name || ''}, ${deathWords(row.death)}` : name;
    // badges: votes by day; picks at night (for the Mafia and the ghosts)
    const badge = $('.mf-badge', el);
    let bHTML = '';
    let bCls = '';
    if (m && m.phase === 'vote' && voteCount[pid]) {
      bHTML = `${voteCount[pid]}`;
      bCls = 'votes';
    } else if (m && m.phase === 'night' && !m.sees_all && pickCount[pid]) {
      bHTML = `🔪${pickCount[pid] > 1 ? pickCount[pid] : ''}`;
      bCls = 'kill mf-secret';
    } else if (m && m.phase === 'night' && m.sees_all) {
      const bits = [];
      for (const [who, t] of Object.entries(moves)) {
        if (t !== pid) continue;
        const r = rowOf(st, who)?.role;
        if (r && r !== 'villager') bits.push(ROLE[r].icon);
      }
      if (bits.length) { bHTML = bits.join(''); bCls = 'ghost'; }
    }
    badge.className = `mf-badge ${bCls}${bHTML ? '' : ' hidden'}`;
    setHTML(badge, bHTML);
  });
  const sq = $('#mf-square');
  sq.classList.toggle('crowded', n > 10);
  sq.classList.toggle('picking', !!targets);
}

// ----------------------------------------------------------------- the sky
function orbHTML(glyph) {
  return `<div class="mf-orb"><svg viewBox="0 0 100 100"><circle class="trk" cx="50" cy="50" r="46"/><circle class="arc" id="mf-arc" cx="50" cy="50" r="46"/></svg><span class="glyph">${glyph}</span></div>`;
}

function roleCardHTML(st) {
  const me = st.match.me;
  if (!me) return '<div class="mf-say">The roles are being dealt. You\'re watching this game.</div>';
  const r = ROLE[me.role];
  const mates = me.mates?.length
    ? `<div class="rc-mates">Your partner${me.mates.length > 1 ? 's' : ''}: ${me.mates.map((p) => `<b>${esc(nm(p))}</b>`).join(', ')}</div>` : '';
  return `<div class="mf-card role-${me.role} mf-secret">
    <div class="rc-icon">${r.icon}</div><div class="rc-kicker">You are</div><div class="rc-name">${r.article}</div>
    <div class="rc-blurb">${esc(r.blurb)}</div>${mates}<div class="rc-goal">${esc(r.goal)}</div></div>`;
}

function revealHTML(pid, role, line) {
  const r = ROLE[role];
  return `<div class="mf-death"><div class="who">${avatarHTML(pid)}<span><b>${esc(nm(pid))}</b> ${line}</span></div>
    <div class="mf-reveal role-${role}">was ${r.article} ${r.icon}</div></div>`;
}

function tallyHTML(st) {
  const m = st.match;
  const counts = {};
  for (const [voter, t] of Object.entries(m.votes)) (counts[t] ||= []).push(voter);
  const rows = Object.entries(counts).sort((a, b) => b[1].length - a[1].length || (a[0] === 'skip') - (b[0] === 'skip'));
  const voted = Object.keys(m.votes).length;
  if (!rows.length) return `<div class="mf-tally empty">No votes yet</div><div class="mf-n">0 of ${m.alive} voted</div>`;
  const max = rows[0][1].length;
  const html = rows.map(([t, vs]) => `<div class="tr${t === 'skip' ? ' skip' : ''}${vs.length === max ? ' lead' : ''}">
      <span class="tn">${t === 'skip' ? 'Skip' : esc(nm(t))}</span>
      <span class="tv">${vs.map((v) => avatarHTML(v, `title="${esc(nm(v))}"`)).join('')}</span><b>${vs.length}</b></div>`).join('');
  return `<div class="mf-tally">${html}</div><div class="mf-n">${voted} of ${m.alive} voted</div>`;
}

function renderCenter(st) {
  const m = live(st);
  const room = st.room;
  let html;
  if (!m) {
    html = `${ctx.lobbyBox(st)}<div class="mf-mix">${st.players.length >= 4 ? `${st.players.length} players: ` : ''}${esc(room.mix)}</div>
      <a class="mf-guide" href="${GUIDE_URL}" target="_blank" rel="noopener">New to Mafia? Read the guide ↗</a>`;
  } else {
    const ph = m.phase;
    const glyph = { roles: '🃏', night: '🌙', dawn: '🌅', day: '☀️', vote: '⚖️', verdict: '⚖️', over: m.winner_side === 'mafia' ? '🔪' : m.winner_side === 'town' ? '🏆' : '🏁' }[ph];
    const head = { roles: 'Your role', night: `Night ${m.n}`, dawn: `Day ${m.n}`, day: `Day ${m.n}`, vote: 'The vote', verdict: 'The verdict', over: '' }[ph];
    let body = '';
    if (ph === 'roles') body = roleCardHTML(st);
    else if (ph === 'night') {
      body = `<div class="mf-say">${esc(narration(st))}</div>`;
      if (m.sees_all) body += '<div class="mf-n">👻 You can see every move tonight</div>';
    } else if (ph === 'dawn') {
      body = m.news?.killed ? revealHTML(m.news.killed, m.news.role, 'was killed in the night') : '<div class="mf-say big">Nobody died last night.</div><div class="mf-n">The Doctor may have made a save.</div>';
    } else if (ph === 'day') {
      const left = m.ready.length;
      body = `<div class="mf-say">${esc(narration(st))}</div><div class="mf-n">${left ? `${left} of ${m.alive} ready to vote` : 'Ready when you are'}</div>`;
    } else if (ph === 'vote') {
      body = tallyHTML(st);
    } else if (ph === 'verdict') {
      const v = m.verdict;
      body = v?.out ? revealHTML(v.out, v.role, `is voted out (${plural(v.tally[0].voters.length, 'vote')})`)
        : `<div class="mf-say big">Nobody is voted out</div><div class="mf-n">${v ? verdictReason(v) : ''}</div>`;
    } else if (ph === 'over') {
      const w = m.winner_side;
      const t = w === 'town' ? 'The Town wins!' : w === 'mafia' ? 'The Mafia win!' : 'Game ended';
      const mine = m.me ? ROLE[m.me.role].team : null;
      const sub = w && mine ? (mine === w ? 'Your side won 🎉' : 'Your side lost') : w ? '' : 'The host ended the game';
      body = `<div class="mf-big ${w || ''}">${t}</div>${sub ? `<div class="mf-n">${sub}</div>` : ''}
        ${ctx.isHost(st) ? '<button class="btn primary small" data-act="start">Play again</button>' : '<div class="mf-n">Waiting for the host</div>'}`;
    }
    const clock = ph !== 'over' ? `<div class="mf-clock" id="mf-clock">${room.paused ? '⏸' : ''}</div>` : '';
    html = `<div class="mf-sky ph-${ph}">${ph === 'roles' && m.me ? '' : orbHTML(glyph)}${head ? `<div class="mf-ttl">${head}</div>` : ''}${clock}${body}</div>`;
  }
  const el = $('#mf-center');
  if (el._html !== html) {
    setHTML(el, html);
    ctx.tick();
  }
}

// ----------------------------------------------------------------- the dock
function renderDock(st) {
  const m = live(st);
  const top = $('#mf-top');
  const info = $('#mf-info');
  const actions = $('#mf-actions');
  const l = st.legal;
  const me = m?.me;
  let topHTML = '';
  let infoHTML = '';
  let btns = '';

  const roleChip = me ? `<div class="mf-role role-${me.role}${me.alive ? '' : ' ghost'}">
      <span class="mf-secret ic">${ROLE[me.role].icon}</span><span class="mf-secret rt"><small>${me.alive ? 'Your role' : 'You were'}</small><b>${ROLE[me.role].name}</b></span>
      <button class="peek" data-peek title="Hold to see your role">👁</button></div>` : '';

  if (!m) {
    const host = ctx.isHost(st);
    topHTML = `<div class="mf-line"><span>${host ? 'Start when everyone is here — roles are dealt at random' : 'Waiting for the host to deal the roles'}</span></div>`;
    if (host) btns = `<button class="btn primary" data-act="start" ${st.players.length < 4 ? 'disabled' : ''}>Deal the roles</button>`;
  } else if (m.phase === 'over') {
    topHTML = `${roleChip}<div class="mf-line"><span>${esc(narration(st))}</span></div>`;
    if (ctx.isHost(st)) btns = '<button class="btn primary" data-act="start">Play again</button>';
  } else if (!me) {
    topHTML = '<div class="mf-line"><span>👀 You\'re watching this game — you\'ll get a role in the next one</span></div>';
  } else if (!me.alive) {
    topHTML = `${roleChip}<div class="mf-line"><span>👻 <b>You're dead.</b> You can see every role now — don't give anything away to the living.</span></div>`;
    infoHTML = '<span>Talk with the other ghosts in the chat.</span>';
  } else {
    const timer = '<span class="timer-text" id="mf-dock-timer"></span>';
    if (m.phase === 'roles') {
      topHTML = `${roleChip}<div class="mf-line"><span>${l?.ready ? 'Waiting for everyone to read their role…' : 'Read your role card'}</span>${timer}</div>`;
      btns = l?.ready ? `<button class="btn" data-g="ready" data-v="0">✓ Ready — ${m.ready.length}/${m.alive}</button>` : '<button class="btn primary" data-g="ready" data-v="1">Got it</button>';
    } else if (m.phase === 'night' && l?.kind === 'act') {
      const pr = PROMPT[l.power];
      const cur = l.current ? `<b class="mf-secret">${pr.done}: ${esc(nm(l.current))}</b> <span class="zero">— tap someone else to change</span>` : `<b class="mf-secret">${pr.icon} ${pr.text}</b> <span class="zero">— tap a player</span>`;
      topHTML = `${roleChip}<div class="mf-line"><span>${cur}</span>${timer}</div>`;
      infoHTML = nightInfo(st, l);
    } else if (m.phase === 'dawn') {
      topHTML = `${roleChip}<div class="mf-line"><span>☀️ The sun rises…</span>${timer}</div>`;
      infoHTML = myNotes(st);
    } else if (m.phase === 'day' && l?.kind === 'ready') {
      topHTML = `${roleChip}<div class="mf-line"><span><b>Discuss</b> — who is lying?</span>${timer}</div>`;
      btns = l.ready ? `<button class="btn act-check" data-g="ready" data-v="0">✓ Ready to vote · ${m.ready.length}/${m.alive}</button>` : `<button class="btn" data-g="ready" data-v="1">Ready to vote · ${m.ready.length}/${m.alive}</button>`;
      infoHTML = myNotes(st);
    } else if (m.phase === 'vote' && l?.kind === 'vote') {
      const cur = l.current ? `Your vote: <b>${l.current === 'skip' ? 'Skip' : esc(nm(l.current))}</b> <span class="zero">— tap to change</span>` : '<b>Tap a player to vote them out</b>';
      topHTML = `${roleChip}<div class="mf-line"><span>${cur}</span>${timer}</div>`;
      btns = `<button class="btn${l.current === 'skip' ? ' act-check' : ''}" data-g="skip">${l.current === 'skip' ? '✓ Skipping' : 'Skip vote'}</button>`;
      infoHTML = myNotes(st);
    } else if (m.phase === 'verdict') {
      topHTML = `${roleChip}<div class="mf-line"><span>⚖️ The town has spoken</span>${timer}</div>`;
    } else {
      topHTML = `${roleChip}<div class="mf-line"><span>…</span>${timer}</div>`;
    }
  }
  setHTML(top, topHTML);
  info.classList.toggle('hidden', !infoHTML);
  setHTML(info, infoHTML);
  setHTML(actions, btns);
}

function nightInfo(st, l) {
  const m = st.match;
  const me = m.me;
  if (l.power === 'kill') {
    const mates = me.mates.filter((p) => rowOf(st, p)?.alive);
    if (!mates.length) return '<span class="mf-secret">You\'re the last of the Mafia — the choice is yours alone.</span>';
    const bits = mates.map((p) => `${esc(nm(p))}: <b>${me.picks?.[p] ? esc(nm(me.picks[p])) : '…'}</b>`);
    return `<span class="mf-secret">🔪 ${bits.join(' · ')} <span class="zero">— most picks wins; whisper in the Mafia chat to agree</span></span>`;
  }
  if (l.power === 'protect') {
    return me.last_protect && rowOf(st, me.last_protect)?.alive
      ? `<span class="mf-secret">You protected <b>${esc(nm(me.last_protect))}</b> last night, so you can't pick them again tonight.</span>`
      : '<span class="mf-secret">You can protect yourself.</span>';
  }
  if (l.power === 'check') return myNotes(st) || '<span class="mf-secret">You\'ll learn the answer at dawn.</span>';
  return '<span class="mf-secret">Everyone taps someone at night, so nobody can tell who has a secret power.</span>';
}

function myNotes(st) {
  const me = st.match.me;
  if (!me?.checks?.length) return '';
  const rows = me.checks.map((c) => `<span class="chk ${c.mafia ? 'bad' : 'good'}">N${c.n} · ${esc(nm(c.target))}: <b>${c.mafia ? 'MAFIA' : 'not Mafia'}</b></span>`);
  return `<span class="mf-secret notes">🔍 ${rows.join('')}</span>`;
}

// ----------------------------------------------------------------- timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = live(st);
  const on = m && st.room.status === 'playing' && m.deadline && !st.room.paused;
  const left = on ? m.deadline - now : 0;
  const clock = $('#mf-clock');
  if (clock) {
    if (on) clock.textContent = clockText(left);
    clock.classList.toggle('hurry', on && left < 10000 && (m.phase === 'vote' || m.phase === 'night' || m.phase === 'day'));
  }
  const dt = $('#mf-dock-timer');
  if (dt) dt.textContent = on ? clockText(left) : st.room.paused ? 'paused' : '';
  const arc = $('#mf-arc');
  if (arc) {
    arc.style.strokeDasharray = `${RING_C}`;
    if (on && m.turn_started) {
      const total = Math.max(1, m.deadline - m.turn_started);
      arc.style.strokeDashoffset = `${RING_C * (1 - Math.max(0, left) / total)}`;
    } else arc.style.strokeDashoffset = '0';
  }
  if (on && left < 10000 && left > 0 && needsMe(st) && (m.phase === 'vote' || m.phase === 'night')) {
    const key = `${m.round}`;
    if (D.hurried !== key) { D.hurried = key; sfx.hurry(); }
  }
}

export function layout() {
  const wrap = $('#mf-wrap');
  const sq = $('#mf-square');
  if (!wrap || !sq) return;
  const W = wrap.clientWidth;
  const H = wrap.clientHeight;
  const portrait = W < H * 0.95;
  let w;
  let h;
  if (portrait) { w = W - 12; h = Math.min(H - 12, w * 1.45); }
  else { h = H - 16; w = Math.min(W - 16, h * 1.75); }
  sq.style.width = `${Math.max(280, w)}px`;
  sq.style.height = `${Math.max(300, h)}px`;
  sq.classList.toggle('portrait', portrait);
  sq.classList.toggle('small', Math.min(w, h) < 430);
}

// ----------------------------------------------------------------- input
export function onClick(t) {
  const st = D.st;
  const l = st?.legal;
  switch (t.dataset.g) {
    case 'pick':
      if (l?.kind === 'act') send('act', { target: t.dataset.id });
      else if (l?.kind === 'vote') send('vote', { target: t.dataset.id });
      return true;
    case 'skip':
      if (l?.kind === 'vote') send('vote', { target: 'skip' });
      return true;
    case 'ready':
      if (l?.kind === 'ready') send('ready', { value: t.dataset.v === '1' });
      return true;
    case 'reset-scores':
      ctx.ask('Reset everyone\'s wins to zero?').then((ok) => ok && ctx.send({ t: 'reset' }));
      return true;
    default:
      return !!t.closest?.('[data-peek]');
  }
}

// No keyboard shortcuts on purpose: a stray Enter shouldn't end someone's discussion.
export function onKey() {
  return false;
}

// ----------------------------------------------------------------- chat hooks
export function chatSpec(st) {
  const c = st.chat;
  if (!c || (c.channels.length === 1 && c.channels[0] === 'room')) return null;
  const place = { town: 'Talk to the town…', mafia: 'Whisper to the Mafia…', dead: 'Talk to the other ghosts…' };
  return {
    channels: c.channels.map((id) => ({ id, label: CHANNEL[id] || id, placeholder: place[id] })),
    closed: c.closed,
  };
}

export function channelLabel(ch) {
  return CHANNEL[ch] || ch;
}

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p, st) {
  const m = live(st);
  const row = m ? rowOf(st, p.id) : null;
  let state = '';
  if (row) state = row.alive ? 'alive' : `💀 ${ROLE[row.role]?.name || ''}`;
  else if (m && st.room.status === 'playing') state = 'watching';
  const record = [p.town_wins ? `${p.town_wins} as Town` : '', p.mafia_wins ? `${p.mafia_wins} as Mafia` : ''].filter(Boolean).join(' · ');
  return { status: [state, record], nums: `<div class="zero">${plural(p.wins || 0, 'win')}</div>` };
}

export function departedRow(r) {
  return { status: `left · played ${r.played}`, nums: `<div class="zero">${plural(r.wins || 0, 'win')}</div>` };
}

export function hostButtons(st) {
  return matchHostButtons(st);
}

export function prefsHTML() {
  return `<label class="check"><input type="checkbox" data-pref="voice" ${ctx.storage.get('felt.mafia.voice', false) ? 'checked' : ''}><span>Narrator voice (reads each phase aloud)</span></label>
    <label class="check"><input type="checkbox" data-pref="hide" ${ctx.storage.get('felt.mafia.hide', false) ? 'checked' : ''}><span>Hide my role on screen (hold 👁 to peek) — for playing in the same room</span></label>`;
}

export function onPref(name, v) {
  if (name === 'voice') {
    ctx.storage.set('felt.mafia.voice', v);
    if (v) speak('The narrator is on.');
    else try { window.speechSynthesis?.cancel(); } catch {}
  }
  if (name === 'hide') {
    ctx.storage.set('felt.mafia.hide', v);
    document.body.classList.toggle('mf-hide', v);
  }
}

function storyHTML(st) {
  const m = st.match;
  const out = [];
  const who = (p) => `<b>${esc(nm(p))}</b>`;
  const roleOf = (p) => rowOf(st, p)?.role;
  for (const s of m.story || []) {
    if (s.kind === 'night') {
      const bits = [];
      if (!s.target) bits.push('🔪 The Mafia didn\'t pick anyone');
      else if (s.saved) bits.push(`🔪 The Mafia went for ${who(s.target)} — 🩺 the Doctor saved them!`);
      else bits.push(`🔪 The Mafia killed ${who(s.target)} (${ROLE[roleOf(s.target)]?.name})`);
      if (s.protect && !s.saved) bits.push(`🩺 The Doctor protected ${who(s.protect)}`);
      if (s.check) bits.push(`🔍 The Detective checked ${who(s.check.target)}: ${s.check.mafia ? '<b class="neg">Mafia!</b>' : 'not Mafia'}`);
      if (s.hunch) bits.push(`🤔 The villagers' hunch: ${who(s.hunch[0])} ×${s.hunch[1]}${roleOf(s.hunch[0]) === 'mafia' ? ' <b class="neg">(right!)</b>' : ''}`);
      out.push(`<li><span class="when">🌙 Night ${s.n}</span><span>${bits.join('<br>')}</span></li>`);
    } else if (s.kind === 'day') {
      const text = s.out ? `⚖️ The town voted out ${who(s.out)} (${ROLE[s.role]?.name}) with ${plural(s.tally[0].voters.length, 'vote')}`
        : `⚖️ Nobody was voted out — ${s.why === 'tie' ? 'a tie' : s.why === 'skip' ? 'the town skipped' : 'nobody voted'}`;
      out.push(`<li><span class="when">☀️ Day ${s.n}</span><span>${text}</span></li>`);
    } else if (s.kind === 'left') {
      out.push(`<li><span class="when">🚪</span><span>${who(s.pid)} left the game (${ROLE[s.role]?.name})</span></li>`);
    }
  }
  return out.join('');
}

export function overModal(st) {
  const m = st.match;
  if (!m || m.phase !== 'over') return null;
  const w = m.winner_side;
  const mine = m.me ? ROLE[m.me.role].team : null;
  const titleText = w === 'town' ? 'The Town wins!' : w === 'mafia' ? 'The Mafia win!' : 'Game ended';
  const sub = w && mine ? (mine === w ? 'Your side won' : 'Your side lost') : w ? `Game ${st.room.game_no}` : 'The host ended the game — here\'s who was who';
  const rows = m.players.map((r) => {
    const fate = r.alive ? '<span class="pos">survived</span>' : deathWords(r.death);
    const won = w && ROLE[r.role].team === w;
    return `<tr class="${won ? 'first' : ''}"><td>${esc(nm(r.id))}${r.id === st.me ? ' <small>(you)</small>' : ''}</td><td>${roleBadge(r.role)}</td><td>${fate}</td></tr>`;
  }).join('');
  return {
    key: `${st.room.code}-mafia-${st.room.game_no}`,
    html: `<div class="trophy">${w === 'mafia' ? '🔪' : w === 'town' ? '🏆' : '🏁'}</div><h2>${titleText}</h2><p class="sub">${sub}</p>
      <table class="standings mf-roles"><thead><tr><th>Player</th><th>Role</th><th>Fate</th></tr></thead><tbody>${rows}</tbody></table>
      ${m.story?.length ? `<h3 class="mf-h3">What really happened</h3><ol class="mf-story">${storyHTML(st)}</ol>` : ''}
      <p class="hint mf-foot">The Mafia's secret chat is now in the log — scroll back to read it.</p>`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return alive(st) && st.room.status === 'playing' ? 'Leave the village? You\'ll die and your role will be revealed to everyone.' : 'Leave the room?';
}

