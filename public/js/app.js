import { Net } from './net.js';
import { sfx, unlock, isMuted, setMuted } from './sound.js';
import { verifyHand } from './fair.js';

// ===================================================================== utils
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const fmt = (n) => Number(n || 0).toLocaleString('en-US');
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const SUIT = { s: '♠', h: '♥', d: '♦', c: '♣' };
const ACTION_LABEL = { fold: 'Fold', check: 'Check', call: 'Call', bet: 'Bet', raise: 'Raise', 'all-in': 'All-in', SB: 'SB', BB: 'BB' };

const storage = {
  get(k, fb = null) { try { const v = localStorage.getItem(k); return v == null ? fb : JSON.parse(v); } catch { return fb; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
  sget(k) { try { const v = sessionStorage.getItem(k); return v == null ? null : JSON.parse(v); } catch { return null; } },
  sset(k, v) { try { v == null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, JSON.stringify(v)); } catch {} },
};

function hue(str) {
  let h = 0;
  for (const ch of String(str)) h = (h * 31 + ch.codePointAt(0)) % 360;
  return h;
}
function initials(name) {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  const s = parts.length > 1 ? parts[0][0] + parts[1][0] : String(name).slice(0, 2);
  return s.toUpperCase();
}
function cardHTML(code, cls = '') {
  if (!code) return `<div class="card back ${cls}"></div>`;
  const r = code[0] === 'T' ? '10' : code[0];
  const s = code[1];
  return `<div class="card ${s} ${cls}"><span class="rk">${r}</span><span class="su">${SUIT[s]}</span><span class="pip">${SUIT[s]}</span></div>`;
}
function miniCard(code) {
  const r = code[0] === 'T' ? '10' : code[0];
  return `<span class="card mini ${code[1]}"><span class="rk">${r}${SUIT[code[1]]}</span></span>`;
}

// ===================================================================== state
const S = {
  session: storage.sget('felt.session'),
  st: null,
  prev: null,
  offset: 0,
  intent: null,
  raiseOpen: false,
  raiseTo: 0,
  raiseKey: null,
  pre: null,
  sentFor: null,
  unread: 0,
  lastLogId: 0,
  logRoom: null,
  commitments: {},
  verified: {},
  modal: null,
  dismissedOver: null,
  settingsDirty: false,
  giveOpen: null,
  centerHTML: '',
  hurried: null,
  seatEls: new Map(),
  betEls: new Map(),
  portrait: false,
};

function wsURL() {
  const cfg = String(window.FELT_SERVER || '').trim();
  if (cfg) return cfg;
  return (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws';
}

const net = new Net(wsURL(), {
  onOpen() {
    if (S.session) net.send({ t: 'resume', room: S.session.room, token: S.session.token });
    else if (S.intent) net.send(S.intent);
  },
  onMessage: handleMessage,
  onStatus(status) {
    clearTimeout(S.connTimer);
    if (status === 'open') { $('#conn').classList.add('hidden'); return; }
    if (!S.session && !S.intent) return;
    S.connTimer = setTimeout(() => {
      $('#conn-text').textContent = status === 'connecting' ? 'Connecting…' : 'Reconnecting…';
      $('#conn').classList.remove('hidden');
    }, status === 'connecting' ? 600 : 900);
  },
});

// ===================================================================== messages
function handleMessage(m) {
  switch (m.t) {
    case 'joined': {
      S.session = { room: m.room, pid: m.pid, token: m.token, name: m.name };
      storage.sset('felt.session', S.session);
      const seats = storage.get('felt.seats', {});
      seats[m.room] = { token: m.token, name: m.name, at: Date.now() };
      for (const [code, v] of Object.entries(seats)) if (Date.now() - v.at > 2 * 86400e3) delete seats[code];
      storage.set('felt.seats', seats);
      S.intent = null;
      const url = new URL(location.href);
      url.search = `?room=${m.room}`;
      history.replaceState(null, '', url);
      setFormsBusy(false);
      showGame();
      break;
    }
    case 'state':
      onState(m);
      break;
    case 'error':
      onError(m);
      break;
    case 'event':
      if (m.type === 'react') showReaction(m.pid, m.emoji);
      break;
    case 'pong':
      if (m.now) S.offset = m.now - Date.now();
      break;
    case 'kicked':
      forgetSeat(S.session?.room);
      showLanding('The host removed you from the table.');
      break;
    case 'left':
      forgetSeat(S.session?.room);
      showLanding('You left the table. Thanks for playing!');
      break;
    case 'replaced':
      openModal('replaced', `
        <h2>Seat opened elsewhere</h2>
        <p class="sub">You're playing this seat in another tab or device.</p>
        <div class="modal-actions"><button class="btn primary" data-act="take-back">Play here instead</button></div>`);
      break;
  }
}

function onError(m) {
  S.sentFor = null;
  if (m.for === 'create' || m.for === 'join') {
    setFormsBusy(false);
    const form = m.for === 'create' ? $('#host-form') : $('#join-form');
    $('[data-error]', form).textContent = m.msg;
    S.intent = null;
    return;
  }
  if (m.for === 'resume' && (m.code === 'no_room' || m.code === 'no_seat')) {
    forgetSeat(S.session?.room);
    showLanding(m.code === 'no_room' ? 'That table has closed.' : 'Your seat at that table is gone.');
    return;
  }
  if (m.code === 'no_seat') {
    forgetSeat(S.session?.room);
    showLanding(m.msg);
    return;
  }
  toast(m.msg, m.code === 'stale' ? '' : 'err');
  if (S.st) render();
}

function forgetSeat(room) {
  if (!room) return;
  const seats = storage.get('felt.seats', {});
  delete seats[room];
  storage.set('felt.seats', seats);
}

// ===================================================================== screens
function showLanding(message) {
  S.session = null;
  S.st = S.prev = null;
  storage.sset('felt.session', null);
  closeModal();
  $('#conn').classList.add('hidden');
  $('#game').classList.add('hidden');
  $('#landing').classList.remove('hidden');
  document.title = "Felt · Hold'em with friends";
  for (const el of S.seatEls.values()) el.remove();
  S.seatEls.clear();
  for (const el of S.betEls.values()) el.remove();
  S.betEls.clear();
  $('#log').innerHTML = '';
  S.lastLogId = 0;
  const url = new URL(location.href);
  url.search = '';
  history.replaceState(null, '', url);
  prefillLanding('');
  if (message) toast(message);
}

function showGame() {
  $('#landing').classList.add('hidden');
  $('#game').classList.remove('hidden');
  layout();
}

function prefillLanding(roomCode) {
  const name = storage.get('felt.name', '');
  $$('input[name=name]').forEach((i) => { if (!i.value) i.value = name; });
  const hs = storage.get('felt.hostSettings', null);
  if (hs) {
    const f = $('#host-form');
    for (const [k, v] of Object.entries(hs)) {
      const el = f.elements[k];
      if (!el) continue;
      if (el.type === 'checkbox') el.checked = !!v; else el.value = v;
    }
  }
  if (roomCode) $('#join-form').elements.room.value = roomCode;
  updateRejoin();
}

function updateRejoin() {
  const code = $('#join-form').elements.room.value.trim().toUpperCase();
  const seats = storage.get('felt.seats', {});
  const box = $('#rejoin');
  const entry = seats[code];
  if (code.length === 4 && entry) {
    box.innerHTML = `<button class="btn" type="button" data-act="rejoin">Rejoin ${esc(code)} as ${esc(entry.name)}</button>`;
    box.classList.remove('hidden');
  } else {
    box.classList.add('hidden');
  }
}

function setFormsBusy(busy) {
  $$('#landing button[type=submit]').forEach((b) => { b.disabled = busy; });
}

function startIntent(intent) {
  S.intent = intent;
  setFormsBusy(true);
  if (net.open) net.send(intent); else net.kick();
}

// ===================================================================== state handling
function onState(st) {
  const prev = S.st;
  if (prev && prev.room.code !== st.room.code) S.lastLogId = 0;
  S.prev = prev;
  S.st = st;
  S.offset = st.now - Date.now();
  const h = st.hand;
  const ph = prev?.hand;

  if (h && !S.commitments[h.number] && h.phase !== 'complete') S.commitments[h.number] = h.commitment;

  // --- sounds & transitions
  if (h && (!ph || ph.number !== h.number)) {
    S.pre = null;
    S.raiseOpen = false;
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
    if (ph.street !== h.street && S.pre && S.pre.kind !== 'callany') S.pre = null;
  }
  if (S.pre && h && (S.pre.hand !== h.number || ((S.pre.kind === 'check' || S.pre.kind === 'call') && h.current_bet !== S.pre.bet))) {
    S.pre = null;
  }

  const myTurn = !!st.legal;
  const wasMyTurn = !!prev?.legal;
  if (myTurn) {
    const key = `${st.legal.hand}:${st.legal.seq}`;
    if (S.raiseKey !== key) {
      S.raiseKey = key;
      S.raiseOpen = false;
      S.raiseTo = st.legal.raise ? st.legal.raise.min : 0;
      S.sentFor = null;
    }
    if (!wasMyTurn) {
      if (!tryPreAction(st)) {
        sfx.turn();
        try { if (navigator.userActivation?.hasBeenActive) navigator.vibrate?.(60); } catch {}
      }
    }
  }

  // fairness
  if (h && h.phase === 'complete' && h.fairness && !S.verified[h.number]) {
    S.verified[h.number] = 'pending';
    const seen = S.commitments[h.number];
    verifyHand(h.fairness, seen).then((res) => {
      S.verified[h.number] = res;
      if (res.ok === true) {
        addLocalLog(`🔒 Hand #${h.number}: ${res.count} revealed cards match the shuffle committed ${seen ? 'before the deal' : '(joined mid-hand)'}`, 'fair');
      } else if (res.ok === false) {
        addLocalLog(`⚠️ Hand #${h.number}: shuffle check FAILED — ${res.reason}`, 'warn');
      }
      renderTop(S.st);
    });
  }

  render();
}

function tryPreAction(st) {
  const pre = S.pre;
  const l = st.legal;
  if (!pre || !l) return false;
  let action = null;
  if (pre.kind === 'checkfold') action = l.check ? 'check' : 'fold';
  else if (pre.kind === 'check') action = l.check ? 'check' : null;
  else if (pre.kind === 'call') action = l.call > 0 ? 'call' : l.check ? 'check' : null;
  else if (pre.kind === 'callany') action = l.call > 0 ? 'call' : 'check';
  S.pre = null;
  if (!action) return false;
  setTimeout(() => {
    if (S.st && S.st.legal && S.st.legal.seq === l.seq && S.st.legal.hand === l.hand) sendAct(action);
  }, 350);
  return true;
}

// ===================================================================== actions
function sendAct(action, amount) {
  const l = S.st?.legal;
  if (!l) return;
  const key = `${l.hand}:${l.seq}`;
  if (S.sentFor === key) return;
  S.sentFor = key;
  const msg = { t: 'act', action, seq: l.seq, hand: l.hand };
  if (amount != null) msg.amount = amount;
  if (!net.send(msg)) {
    S.sentFor = null;
    toast('Not connected — hang on…', 'err');
    return;
  }
  S.raiseOpen = false;
  renderDock(S.st);
}

function send(msg) {
  if (!net.send(msg)) toast('Not connected — hang on…', 'err');
}

function me(st = S.st) {
  return st?.players.find((p) => p.id === st.me);
}
function isHost(st = S.st) {
  return st && st.room.host === st.me;
}
function nameOf(pid, st = S.st) {
  return st?.players.find((p) => p.id === pid)?.name || st?.standings.find((r) => r.id === pid)?.name || 'Someone';
}

async function copyInvite() {
  const url = new URL(location.href);
  url.search = `?room=${S.st?.room.code || S.session?.room}`;
  url.hash = '';
  const link = url.toString();
  try {
    await navigator.clipboard.writeText(link);
    toast('Invite link copied — send it to your friends', 'ok');
  } catch {
    window.prompt('Copy this invite link:', link);
  }
}

function confirmLeave() {
  const st = S.st;
  const inHand = me(st)?.in_hand;
  const msg = inHand ? 'Leave the table? Your hand will be folded and you\'ll cash out after it.' : 'Leave the table and cash out your chips?';
  if (window.confirm(msg)) {
    if (!net.send({ t: 'leave' })) { forgetSeat(S.session?.room); showLanding(); }
  }
}

// ===================================================================== rendering
function render() {
  const st = S.st;
  if (!st) return;
  renderTop(st);
  renderTable(st);
  renderDock(st);
  renderDrawer(st);
  renderModal(st);
  const myTurn = !!st.legal;
  document.title = myTurn ? '● Your turn · Felt' : `Felt · ${st.room.code}`;
}

function renderTop(st) {
  $('#room-code').textContent = st.room.code;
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
    const v = S.verified[h.number];
    fair.textContent = v && v.ok === true ? '🔒 ✓' : v && v.ok === false ? '⚠️' : '🔒';
    fair.title = `Hand #${h.number} shuffle commitment\n${h.commitment}\n` +
      (v && v.ok === true ? `Verified: ${v.count} revealed cards match.` : 'The deck was locked in before the deal; shown cards are verified when the hand ends.');
  } else {
    fair.classList.add('hidden');
  }
  $('#btn-sound').innerHTML = isMuted()
    ? '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M23 9l-6 6M17 9l6 6"/></svg>'
    : '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/></svg>';
}

// Seat geometry: points on a superellipse that hugs the stadium-shaped rail.
function seatPoint(k, n, scale = 1, angleOffset = 0) {
  const th = Math.PI / 2 + (2 * Math.PI * k) / n + angleOffset;
  const c = Math.cos(th);
  const s = Math.sin(th);
  const p = 2.8;
  const x = Math.sign(c) * Math.abs(c) ** (2 / p);
  const y = Math.sign(s) * Math.abs(s) ** (2 / p);
  return { x: 50 + 50 * x * scale, y: 50 + 50 * y * scale };
}

function orderedPlayers(st) {
  const ps = st.players;
  const i = ps.findIndex((p) => p.id === st.me);
  return i >= 0 ? ps.slice(i).concat(ps.slice(0, i)) : ps;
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
    let el = S.seatEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'seat';
      el.dataset.id = p.id;
      el.innerHTML = `
        <div class="seat-cards"></div>
        <div class="pod">
          <div class="avatar"><span></span><svg class="ring" viewBox="0 0 44 44"><circle cx="22" cy="22" r="20"/></svg></div>
          <div class="meta"><div class="nm"></div><div class="st"></div></div>
        </div>
        <div class="tag hidden"></div>
        <div class="hand-name hidden"></div>`;
      container.appendChild(el);
      S.seatEls.set(p.id, el);
    }
    const pos = seatPoint(k, n);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;
    el.dataset.k = k;

    const x = hp.get(p.id);
    const isMe = p.id === st.me;
    el.classList.toggle('me', isMe);
    el.classList.toggle('turn', !!h && h.to_act === p.id);
    el.classList.toggle('folded', !!x && x.folded);
    el.classList.toggle('offline', !p.connected);
    el.classList.toggle('out', !x && (p.sitting_out || p.busted));
    el.classList.toggle('winner', winners.has(p.id));

    const av = $('.avatar', el);
    av.style.setProperty('--h', hue(p.name));
    $('.avatar > span', av).textContent = initials(p.name);
    const icons = [p.host ? '<span title="Host">👑</span>' : '', !p.connected ? '<span title="Disconnected">📵</span>' : ''].join('');
    $('.nm', el).innerHTML = `<span>${esc(p.name)}</span>${icons ? `<span class="icons">${icons}</span>` : ''}`;
    $('.st', el).textContent = p.busted && !x ? 'Busted' : fmt(p.stack);

    // cards
    let cards = [];
    let cardKey = '';
    if (x) {
      const faceUp = x.cards;
      cards = faceUp ? faceUp : [null, null];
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

    // action / status tag
    const tag = $('.tag', el);
    let tagText = '';
    let tagCls = '';
    if (x && complete && winners.has(p.id)) {
      tagText = `Win +${fmt(x.won)}`;
      tagCls = 'win';
    } else if (x && x.last_action) {
      tagText = ACTION_LABEL[x.last_action] || x.last_action;
      tagCls = x.last_action.toLowerCase();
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
  for (const [id, el] of S.seatEls) {
    if (!seen.has(id)) { el.remove(); S.seatEls.delete(id); }
  }

  renderBets(st, ordered, hp, complete);
  renderDealer(st, ordered);
  renderBoard(st, winningCards);
  renderPot(st);
  renderCenter(st);
}

function renderBets(st, ordered, hp, complete) {
  const n = ordered.length;
  const seen = new Set();
  const box = $('#bets');
  const scale = S.portrait ? 0.5 : 0.58;
  ordered.forEach((p, k) => {
    const x = hp.get(p.id);
    if (!x) return;
    const amount = complete ? x.won : x.bet;
    if (!amount) return;
    seen.add(p.id);
    let el = S.betEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'bet';
      box.appendChild(el);
      S.betEls.set(p.id, el);
    }
    const pos = seatPoint(k, n, scale);
    el.style.left = `${pos.x}%`;
    el.style.top = `${pos.y}%`;
    el.classList.toggle('won', complete);
    const color = complete ? '#f4c45a' : amount >= st.room.settings.big_blind * 10 ? '#2c2c2c' : amount >= st.room.settings.big_blind * 3 ? '#2f6fd6' : '#d6453d';
    const html = `<span class="chip-ico" style="--c:${color}"></span>${complete ? '+' : ''}${fmt(amount)}`;
    if (el.innerHTML !== html) el.innerHTML = html;
  });
  for (const [id, el] of S.betEls) {
    if (!seen.has(id)) { el.remove(); S.betEls.delete(id); }
  }
}

function renderDealer(st, ordered) {
  const btn = $('#dealer-btn');
  const h = st.hand;
  if (!h) { btn.classList.add('hidden'); return; }
  const k = ordered.findIndex((p) => p.id === h.button);
  if (k < 0) { btn.classList.add('hidden'); return; }
  const pos = S.portrait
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
  const el = $('#pot');
  let html = '';
  if (h && h.phase !== 'complete' && h.total_pot > 0) {
    html = `<span class="pot-chip"><span class="chip-ico" style="--c:#f4c45a"></span><small>POT</small>${fmt(h.total_pot)}</span>`;
    if (h.pots.length > 1) {
      html += h.pots.map((p, i) => `<span class="pot-chip side">${i === 0 ? 'Main' : `Side ${i}`} ${fmt(p.amount)}</span>`).join('');
    }
  }
  if (el.innerHTML !== html) el.innerHTML = html;
}

function renderCenter(st) {
  const r = st.room;
  const h = st.hand;
  let html = '';
  if (r.status === 'lobby') {
    const n = st.players.length;
    const host = isHost(st);
    const sub = n < 2 ? 'Waiting for at least one more player…' : host ? `${n} players seated — start when everyone's in` : 'Waiting for the host to start the game';
    html = `<div class="lobby-box">
      <div class="sub">Invite friends with this code</div>
      <div class="lobby-code">${esc(r.code)}</div>
      <div class="lobby-actions">
        <button class="btn small" data-act="copy">Copy invite link</button>
        ${host ? `<button class="btn primary small" data-act="start" ${n < 2 ? 'disabled' : ''}>Start game</button>` : ''}
      </div>
      <div class="sub">${esc(sub)}</div></div>`;
  } else if (r.status === 'over') {
    html = `<div class="big">Game over</div>${host() ? '<button class="btn primary small" data-act="reset">New game</button>' : '<div class="sub">Waiting for the host</div>'}`;
  } else if (h && h.phase === 'complete') {
    const lines = h.results.map((res) => {
      const names = res.winners.map((w) => esc(nameOf(w, st))).join(' & ');
      const verb = res.winners.length > 1 ? 'split' : 'wins';
      const label = h.results.length > 1 ? `<span class="sub">${esc(res.name)}:</span> ` : '';
      const hand = res.hand ? ` — ${esc(res.hand)}` : '';
      return `<div>${label}<b>${names}</b> ${verb} ${fmt(res.amount)}${hand}</div>`;
    }).join('');
    const nextLine = r.paused ? '<div class="sub">⏸ Paused by the host</div>'
      : r.next_hand_at ? `<div class="sub">Next hand in <span data-until="${r.next_hand_at}">…</span></div>` : '';
    html = `<div class="result">${lines}</div>${nextLine}`;
  } else if (r.paused) {
    html = '<div class="big">⏸ Paused</div><div class="sub">No turn timer while paused</div>';
  } else if (h && h.phase === 'runout') {
    html = '<div class="sub">All in — running it out…</div>';
  } else if (!h || r.waiting) {
    const host = isHost(st);
    const showEnd = host && r.waiting && r.waiting.includes('rebuy');
    html = r.waiting ? `<div class="sub">${esc(r.waiting)}</div>${showEnd ? '<button class="btn small" data-act="end">End game</button>' : ''}` : '';
    if (!r.waiting && r.next_hand_at) html = `<div class="sub">Next hand in <span data-until="${r.next_hand_at}">…</span></div>`;
  }
  if (html !== S.centerHTML) {
    S.centerHTML = html;
    $('#center-msg').innerHTML = html;
    tick();
  }
  function host() { return isHost(st); }
}

// ----------------------------------------------------------------- dock
function renderDock(st) {
  const status = $('#dock-status');
  const actions = $('#actions');
  const panel = $('#raise-panel');
  const p = me(st);
  const h = st.hand;
  const x = h?.players.find((q) => q.id === st.me);
  const l = st.legal;
  const bits = [];
  if (st.my_hand && x && x.cards) bits.push(`<span class="my-hand">${esc(st.my_hand)}</span>`);
  if (l) bits.push(`<span class="timer-text" id="my-timer"></span>`);

  if (l) {
    const pending = S.sentFor === `${l.hand}:${l.seq}`;
    const r = l.raise;
    const allInCall = l.call > 0 && x && l.call >= x.stack;
    let html = '';
    if (l.to_call > 0) html += `<button class="btn act-fold" data-a="fold" ${pending ? 'disabled' : ''}>Fold<kbd>F</kbd></button>`;
    if (l.check) html += `<button class="btn act-check" data-a="check" ${pending ? 'disabled' : ''}>Check<kbd>C</kbd></button>`;
    else html += `<button class="btn act-call" data-a="call" ${pending ? 'disabled' : ''}>${allInCall ? 'All-in' : 'Call'} ${fmt(l.call)}<kbd>C</kbd></button>`;
    if (r) {
      const verb = l.bet_or_raise === 'bet' ? 'Bet' : 'Raise';
      if (r.min === r.max) {
        html += `<button class="btn act-raise" data-a="allin" ${pending ? 'disabled' : ''}>All-in ${fmt(r.max)}<kbd>R</kbd></button>`;
      } else if (S.raiseOpen) {
        const allIn = S.raiseTo >= r.max;
        html += `<button class="btn act-raise open" data-a="confirm-raise" ${pending ? 'disabled' : ''}>${allIn ? 'All-in' : verb + (verb === 'Raise' ? ' to' : '')} ${fmt(S.raiseTo)}<kbd>↵</kbd></button>`;
      } else {
        html += `<button class="btn act-raise" data-a="open-raise" ${pending ? 'disabled' : ''}>${verb}…<kbd>R</kbd></button>`;
      }
    }
    setHTML(actions, html);
    if (S.raiseOpen && r && r.min !== r.max) {
      panel.classList.remove('hidden');
      renderRaisePanel(st);
    } else {
      panel.classList.add('hidden');
    }
  } else {
    panel.classList.add('hidden');
    S.raiseOpen = false;
    let html = '';
    const inBetting = h && h.phase === 'betting' && x && !x.folded && !x.all_in;
    if (inBetting) {
      const toCall = Math.max(0, Math.min(h.current_bet - x.bet, x.stack));
      const opts = [['checkfold', toCall > 0 ? 'Fold' : 'Check/Fold']];
      if (toCall === 0) opts.push(['check', 'Check']);
      else opts.push(['call', `Call ${fmt(toCall)}`]);
      opts.push(['callany', 'Call any']);
      html = `<div class="pre">${opts.map(([k, label]) => `<label class="${S.pre?.kind === k ? 'on' : ''}" data-pre="${k}">${label}</label>`).join('')}</div>`;
      if (h.to_act) bits.push(`<span>Waiting for <b>${esc(nameOf(h.to_act, st))}</b></span>`);
    } else if (p) {
      const btns = [];
      if (st.room.status === 'lobby' && isHost(st)) {
        btns.push(`<button class="btn primary" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start game</button>`);
      }
      if (h && h.phase === 'complete' && x && !x.shown) btns.push('<button class="btn" data-act="show">Show cards</button>');
      if (p.busted && st.room.status !== 'over') {
        if (st.room.settings.allow_rebuy) btns.push(`<button class="btn primary" data-act="rebuy">Rebuy ${fmt(st.room.settings.starting_stack)}</button>`);
        else bits.push('<span>Out of chips — the host can add more</span>');
      }
      if (st.room.status === 'playing' && !p.busted) {
        btns.push(p.sitting_out
          ? '<button class="btn primary" data-act="sitin">I\'m back</button>'
          : '<button class="btn ghost" data-act="sitout">Sit out</button>');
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
  tick();
}

function setHTML(el, html) {
  if (el._html !== html) { el._html = html; el.innerHTML = html; }
}

function raiseBounds(st) {
  const l = st.legal;
  const h = st.hand;
  const x = h.players.find((q) => q.id === st.me);
  return { min: l.raise.min, max: l.raise.max, pot: h.total_pot, toCall: l.to_call, current: h.current_bet, bb: h.bb, myBet: x?.bet || 0 };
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
  const slider = $('#raise-slider');
  const input = $('#raise-input');
  slider.min = b.min;
  slider.max = b.max;
  slider.step = 1;
  if (document.activeElement !== slider) slider.value = S.raiseTo;
  if (document.activeElement !== input) input.value = S.raiseTo;
  input.min = b.min;
  input.max = b.max;
}

function setRaise(v, fromInput = false) {
  const st = S.st;
  if (!st?.legal?.raise) return;
  const b = raiseBounds(st);
  let val = Math.round(Number(v) || 0);
  if (!fromInput) {
    // Snap slider values to the small blind so they're easy to read.
    const step = Math.max(1, st.room.settings.small_blind);
    if (val < b.max && val > b.min) val = Math.round(val / step) * step;
  }
  val = Math.max(b.min, Math.min(b.max, val));
  S.raiseTo = val;
  if (!fromInput) $('#raise-input').value = val;
  $('#raise-slider').value = val;
  renderDock(st);
}

// ----------------------------------------------------------------- drawer
function renderDrawer(st) {
  // log
  const list = $('#log');
  if (S.logRoom !== st.room.code) { list.innerHTML = ''; S.lastLogId = 0; S.logRoom = st.room.code; }
  const nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
  let added = 0;
  for (const e of st.log) {
    if (e.id <= S.lastLogId) continue;
    S.lastLogId = e.id;
    list.insertAdjacentHTML('beforeend', logEntryHTML(e, st));
    added++;
    if (e.kind === 'chat' && e.pid !== st.me && S.prev) {
      if (!drawerVisible() || currentTab() !== 'log') S.unread++;
    }
  }
  while (list.children.length > 400) list.firstElementChild.remove();
  if (added && nearBottom) list.scrollTop = list.scrollHeight;
  updateUnread();

  // reactions
  const rx = $('#reactions');
  if (!rx.childElementCount) rx.innerHTML = st.room.reactions.map((e) => `<button type="button" data-emoji="${e}" title="React">${e}</button>`).join('');

  renderPlayers(st);
  renderHost(st);
}

function logEntryHTML(e, st) {
  const cards = e.cards ? ' ' + e.cards.map(miniCard).join('') : '';
  if (e.kind === 'chat') {
    return `<li class="chat${e.pid === st.me ? ' mine' : ''}"><span class="who">${esc(e.name || '')}</span> ${esc(e.text)}</li>`;
  }
  let text = esc(e.text);
  if (e.name && e.text.startsWith(e.name)) text = `<span class="who">${esc(e.name)}</span>${esc(e.text.slice(e.name.length))}`;
  return `<li class="${esc(e.kind)}">${text}${cards}</li>`;
}

function addLocalLog(text, kind) {
  const list = $('#log');
  const nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
  list.insertAdjacentHTML('beforeend', `<li class="${kind}">${esc(text)}</li>`);
  if (nearBottom) list.scrollTop = list.scrollHeight;
}

function renderPlayers(st) {
  const box = $('#players-list');
  if (box.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return;
  const host = isHost(st);
  const rows = st.players.map((p) => {
    const net = p.net;
    const netCls = net > 0 ? 'pos' : net < 0 ? 'neg' : 'zero';
    const status = [
      p.host ? 'host' : '',
      !p.connected ? 'offline' : '',
      p.sitting_out ? (p.away === 'disconnected' ? 'away' : 'sitting out') : '',
      p.busted ? 'busted' : '',
      p.leaving ? 'leaving' : '',
      p.pending_chips ? `+${fmt(p.pending_chips)} next hand` : '',
    ].filter(Boolean).join(' · ');
    let actions = '';
    if (host && p.id !== st.me) {
      actions = S.giveOpen === p.id
        ? `<form class="give-form" data-give="${p.id}"><input type="number" min="1" inputmode="numeric" placeholder="Chips" value="${st.room.settings.starting_stack}"><button class="btn small primary" type="submit">Add</button><button class="btn small ghost" type="button" data-act="give-cancel">✕</button></form>`
        : `<div class="prow-actions"><button class="btn small" data-act="give" data-id="${p.id}">+ Chips</button><button class="btn small" data-act="make-host" data-id="${p.id}">Make host</button><button class="btn small danger" data-act="kick" data-id="${p.id}">Remove</button></div>`;
    } else if (host && p.id === st.me) {
      actions = S.giveOpen === p.id
        ? `<form class="give-form" data-give="${p.id}"><input type="number" min="1" inputmode="numeric" placeholder="Chips" value="${st.room.settings.starting_stack}"><button class="btn small primary" type="submit">Add</button><button class="btn small ghost" type="button" data-act="give-cancel">✕</button></form>`
        : `<div class="prow-actions"><button class="btn small" data-act="give" data-id="${p.id}">+ Chips</button></div>`;
    }
    return `<div class="prow">
      <div class="prow-top">
        <div class="avatar" style="--h:${hue(p.name)}"><span>${esc(initials(p.name))}</span></div>
        <div class="prow-name">${esc(p.name)}${p.id === st.me ? ' <small>(you)</small>' : ''}<br><small>${esc(status) || '&nbsp;'}</small></div>
        <div class="prow-nums"><div>${fmt(p.stack)}</div><div class="${netCls}">${net > 0 ? '+' : ''}${fmt(net)}</div></div>
      </div>${actions}</div>`;
  });
  const gone = st.standings.filter((r) => r.left);
  if (gone.length) {
    rows.push(`<div class="hint" style="margin-top:6px">Left the table</div>`);
    for (const r of gone) {
      const cls = r.net > 0 ? 'pos' : r.net < 0 ? 'neg' : 'zero';
      rows.push(`<div class="prow"><div class="prow-top"><div class="avatar" style="--h:${hue(r.name)}"><span>${esc(initials(r.name))}</span></div><div class="prow-name">${esc(r.name)}<br><small>cashed out ${fmt(r.final)}</small></div><div class="prow-nums"><div class="${cls}">${r.net > 0 ? '+' : ''}${fmt(r.net)}</div></div></div></div>`);
    }
  }
  setHTML(box, rows.join(''));
}

function renderHost(st) {
  const host = isHost(st);
  $('#tab-host').classList.toggle('hidden', !host);
  if (!host) {
    if (currentTab() === 'host') selectTab('log');
    return;
  }
  const r = st.room;
  const btns = [];
  if (r.status === 'lobby') btns.push(`<button class="btn primary small" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start game</button>`);
  if (r.status === 'playing') {
    btns.push(r.paused ? '<button class="btn primary small" data-act="resume">Resume</button>' : '<button class="btn small" data-act="pause">Pause</button>');
    btns.push('<button class="btn danger small" data-act="end">End game</button>');
  }
  if (r.status === 'over') btns.push('<button class="btn primary small" data-act="reset">New game</button>');
  btns.push('<button class="btn ghost small" data-act="copy">Copy invite link</button>');
  setHTML($('#host-controls'), btns.join(''));

  const form = $('#settings-form');
  if (!S.settingsDirty && !form.contains(document.activeElement)) {
    for (const [k, v] of Object.entries(r.settings)) {
      const el = form.elements[k];
      if (!el) continue;
      if (el.type === 'checkbox') el.checked = !!v;
      else el.value = String(v);
    }
  }
}

// ----------------------------------------------------------------- modal
function renderModal(st) {
  const over = st.room.status === 'over';
  const key = `${st.room.code}-${st.room.hand_no}-${st.room.winner}`;
  if (over && S.dismissedOver !== key && S.modal !== 'over') {
    const rows = st.standings;
    const winner = st.players.find((p) => p.id === st.room.winner);
    const sole = winner && st.players.filter((p) => p.stack > 0).length === 1;
    const title = sole ? `${esc(winner.name)} takes it all!` : 'Game over';
    const table = `<table class="standings"><thead><tr><th>Player</th><th>Bought in</th><th>Final</th><th>Net</th></tr></thead><tbody>${rows.map((r, i) => {
      const cls = r.net > 0 ? 'pos' : r.net < 0 ? 'neg' : 'zero';
      return `<tr class="${i === 0 && r.net > 0 ? 'first' : ''}"><td>${i === 0 && r.net > 0 ? '🥇 ' : ''}${esc(r.name)}${r.left ? ' <small class="zero">(left)</small>' : ''}</td><td>${fmt(r.buy_in)}</td><td>${fmt(r.final)}</td><td class="${cls}">${r.net > 0 ? '+' : ''}${fmt(r.net)}</td></tr>`;
    }).join('')}</tbody></table>`;
    openModal('over', `
      <div class="trophy">🏆</div>
      <h2>${title}</h2>
      <p class="sub">${fmt(st.room.hand_no)} hands played</p>
      ${table}
      <div class="modal-actions">
        ${isHost(st) ? '<button class="btn primary" data-act="reset">New game</button>' : ''}
        <button class="btn" data-act="dismiss-over" data-key="${key}">View table</button>
        <button class="btn ghost" data-act="leave">Leave</button>
      </div>`);
  } else if (!over && S.modal === 'over') {
    closeModal();
  }
}

function openModal(kind, html) {
  S.modal = kind;
  const m = $('#modal');
  m.innerHTML = `<div class="modal-card">${html}</div>`;
  m.classList.remove('hidden');
}
function closeModal() {
  S.modal = null;
  $('#modal').classList.add('hidden');
  $('#modal').innerHTML = '';
}

// ----------------------------------------------------------------- misc UI
function toast(text, kind = '') {
  if (!text) return;
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.textContent = text;
  $('#toasts').appendChild(el);
  setTimeout(() => { el.style.transition = 'opacity .3s'; el.style.opacity = '0'; }, 3200);
  setTimeout(() => el.remove(), 3600);
}

function showReaction(pid, emoji) {
  const seat = S.seatEls.get(pid);
  if (!seat) return;
  const el = document.createElement('div');
  el.className = 'reaction';
  el.textContent = emoji;
  seat.appendChild(el);
  setTimeout(() => el.remove(), 2500);
}

function drawerVisible() {
  return window.innerWidth >= 1100 || $('#drawer').classList.contains('open');
}
function currentTab() {
  return $('.tab.active')?.dataset.tab;
}
function selectTab(tab) {
  $$('.tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === tab));
  $$('.pane').forEach((p) => p.classList.toggle('active', p.dataset.pane === tab));
  if (tab === 'log') {
    S.unread = 0;
    updateUnread();
    const list = $('#log');
    list.scrollTop = list.scrollHeight;
  }
}
function updateUnread() {
  const badge = $('#unread');
  badge.textContent = S.unread > 9 ? '9+' : String(S.unread);
  badge.classList.toggle('hidden', S.unread === 0);
  $('#tab-dot').classList.toggle('hidden', S.unread === 0 || currentTab() === 'log');
}

// Table sizing: fit a stadium-shaped table into whatever space is left.
function layout() {
  const wrap = $('#table-wrap');
  const table = $('#table');
  if (!wrap || $('#game').classList.contains('hidden')) return;
  const W = wrap.clientWidth;
  const H = wrap.clientHeight;
  const seatW = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--seat-w')) || 128;
  const portrait = W < H * 0.95;
  let w;
  let h;
  if (portrait) {
    const ratio = 0.6;
    w = Math.min(W - seatW - 8, (H - 150) * ratio);
    h = w / ratio;
  } else {
    const ratio = 2.0;
    w = Math.min(W - seatW - 24, (H - 150) * ratio);
    h = w / ratio;
  }
  w = Math.max(w, 180);
  h = Math.max(h, 150);
  table.style.width = `${w}px`;
  table.style.height = `${h}px`;
  table.classList.toggle('portrait', portrait);
  // Board cards must fit inside the felt's centre box (felt = table minus the 14px rail).
  const inner = (w - 28) * (portrait ? 0.94 : 0.5);
  const cw = Math.max(26, Math.min(66, (inner - 24) / 5));
  table.style.setProperty('--cw-board', `${cw}px`);
  if (portrait !== S.portrait) {
    S.portrait = portrait;
    if (S.st) renderTable(S.st);
  }
}

// Timers: ring progress, countdowns.
function tick() {
  const st = S.st;
  if (!st) return;
  const now = Date.now() + S.offset;
  const h = st.hand;
  for (const [id, el] of S.seatEls) {
    const circle = $('.ring circle', el);
    const C = 2 * Math.PI * 20;
    if (h && h.to_act === id && h.deadline && h.turn_started) {
      const total = Math.max(1, h.deadline - h.turn_started);
      const left = Math.max(0, h.deadline - now);
      const frac = left / total;
      circle.style.strokeDasharray = `${C}`;
      circle.style.strokeDashoffset = `${C * (1 - frac)}`;
      el.classList.toggle('hurry', left < 6000);
    } else {
      circle.style.strokeDasharray = `${C}`;
      circle.style.strokeDashoffset = '0';
      el.classList.remove('hurry');
    }
  }
  const mt = $('#my-timer');
  if (mt) {
    if (h && h.deadline && st.legal) {
      const left = Math.max(0, Math.ceil((h.deadline - now) / 1000));
      mt.textContent = `${left}s`;
      mt.classList.toggle('hurry', left <= 5);
      const key = `${h.number}:${h.action_seq}`;
      if (left <= 5 && left > 0 && S.hurried !== key) { S.hurried = key; sfx.hurry(); }
    } else {
      mt.textContent = '';
    }
  }
  $$('[data-until]').forEach((el) => {
    const left = Math.max(0, Math.ceil((Number(el.dataset.until) - now) / 1000));
    el.textContent = `${left}s`;
  });
  const bu = $('#pill-blindup');
  if (st.room.blind_up_at) {
    const left = Math.max(0, Math.round((st.room.blind_up_at - now) / 1000));
    const mm = Math.floor(left / 60);
    const ss = String(left % 60).padStart(2, '0');
    bu.textContent = left > 0 ? `Blinds up in ${mm}:${ss}` : 'Blinds up next hand';
    bu.classList.remove('hidden');
  } else {
    bu.classList.add('hidden');
  }
}

// ===================================================================== events
function onClick(e) {
  unlock();
  const t = e.target.closest('[data-a],[data-act],[data-raise],[data-pre],[data-emoji],[data-tab]');
  if (!t || t.disabled) return;
  const st = S.st;

  if (t.dataset.a) {
    const a = t.dataset.a;
    if (a === 'open-raise') {
      S.raiseOpen = true;
      if (st?.legal?.raise) S.raiseTo = Math.max(S.raiseTo, st.legal.raise.min);
      renderDock(st);
      setTimeout(() => $('#raise-input')?.focus({ preventScroll: true }), 0);
    } else if (a === 'confirm-raise') {
      sendAct('raise', S.raiseTo);
    } else {
      sendAct(a);
    }
    return;
  }
  if (t.dataset.raise) { setRaise(t.dataset.raise, true); return; }
  if (t.dataset.pre) {
    const kind = t.dataset.pre;
    const h = st?.hand;
    S.pre = S.pre?.kind === kind ? null : { kind, hand: h?.number, bet: h?.current_bet };
    renderDock(st);
    return;
  }
  if (t.dataset.emoji) { send({ t: 'react', emoji: t.dataset.emoji }); return; }
  if (t.dataset.tab) { selectTab(t.dataset.tab); return; }

  switch (t.dataset.act) {
    case 'copy': copyInvite(); break;
    case 'start': send({ t: 'start' }); break;
    case 'pause': send({ t: 'pause', value: true }); break;
    case 'resume': send({ t: 'pause', value: false }); break;
    case 'end': if (confirm('End the game now? Any hand in progress is cancelled and everyone gets their bets back.')) send({ t: 'end' }); break;
    case 'reset': if (confirm('Start a new game? Everyone goes back to the starting stack.')) { S.dismissedOver = null; send({ t: 'reset' }); } break;
    case 'show': send({ t: 'show' }); break;
    case 'rebuy': send({ t: 'rebuy' }); break;
    case 'sitout': send({ t: 'sitout', value: true }); break;
    case 'sitin': send({ t: 'sitout', value: false }); break;
    case 'leave': confirmLeave(); break;
    case 'give': S.giveOpen = t.dataset.id; renderPlayers(st); setTimeout(() => $('.give-form input')?.select(), 0); break;
    case 'give-cancel': S.giveOpen = null; renderPlayers(st); break;
    case 'make-host': if (confirm(`Make ${nameOf(t.dataset.id)} the host?`)) send({ t: 'host', target: t.dataset.id }); break;
    case 'kick': if (confirm(`Remove ${nameOf(t.dataset.id)} from the table? They'll be cashed out.`)) send({ t: 'kick', target: t.dataset.id }); break;
    case 'dismiss-over': S.dismissedOver = t.dataset.key; closeModal(); break;
    case 'take-back': closeModal(); if (S.session) net.send({ t: 'resume', room: S.session.room, token: S.session.token }); break;
    case 'rejoin': {
      const code = $('#join-form').elements.room.value.trim().toUpperCase();
      const entry = storage.get('felt.seats', {})[code];
      if (entry) {
        S.session = { room: code, token: entry.token, name: entry.name };
        if (net.open) net.send({ t: 'resume', room: code, token: entry.token }); else net.kick();
      }
      break;
    }
  }
}

function onKey(e) {
  const tag = e.target.tagName;
  const typing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
  const st = S.st;
  if (!st || $('#game').classList.contains('hidden')) return;
  const l = st.legal;
  if (e.target.id === 'raise-input') {
    if (e.key === 'Enter') { e.preventDefault(); setRaise(e.target.value, true); sendAct('raise', S.raiseTo); }
    if (e.key === 'Escape') { S.raiseOpen = false; e.target.blur(); renderDock(st); }
    return;
  }
  if (typing || e.metaKey || e.ctrlKey || e.altKey) return;
  if (!l) return;
  const k = e.key.toLowerCase();
  if (k === 'f' && l.to_call > 0) sendAct('fold');
  else if (k === 'c' || k === 'k') sendAct(l.check ? 'check' : 'call');
  else if (k === 'r' && l.raise) {
    if (l.raise.min === l.raise.max) sendAct('allin');
    else { S.raiseOpen = !S.raiseOpen; renderDock(st); if (S.raiseOpen) setTimeout(() => $('#raise-input')?.focus(), 0); }
  } else if (k === 'enter' && S.raiseOpen) sendAct('raise', S.raiseTo);
  else if (k === 'escape' && S.raiseOpen) { S.raiseOpen = false; renderDock(st); }
  else if ((k === 'arrowup' || k === 'arrowdown') && S.raiseOpen) {
    e.preventDefault();
    setRaise(S.raiseTo + (k === 'arrowup' ? 1 : -1) * st.hand.bb, true);
  }
}

function hostFormSettings(form) {
  const f = form.elements;
  return {
    starting_stack: Number(f.starting_stack.value),
    small_blind: Number(f.small_blind.value),
    big_blind: Number(f.big_blind.value),
    ante: Number(f.ante.value || 0),
    turn_seconds: Number(f.turn_seconds.value),
    blind_up_minutes: Number(f.blind_up_minutes.value),
    allow_rebuy: f.allow_rebuy.checked,
  };
}

function bindUI() {
  document.addEventListener('click', onClick);
  document.addEventListener('keydown', onKey);
  document.addEventListener('pointerdown', unlock, { once: true });

  // Landing: host
  const hf = $('#host-form');
  let bbTouched = false;
  hf.elements.big_blind.addEventListener('input', () => { bbTouched = true; });
  hf.elements.small_blind.addEventListener('input', () => {
    if (!bbTouched) hf.elements.big_blind.value = Math.max(1, Number(hf.elements.small_blind.value) * 2 || 0);
  });
  hf.addEventListener('submit', (e) => {
    e.preventDefault();
    const name = hf.elements.name.value.trim();
    const settings = hostFormSettings(hf);
    const err = $('[data-error]', hf);
    err.textContent = '';
    if (!name) { err.textContent = 'Pick a name'; return; }
    if (!(settings.starting_stack > 0 && settings.small_blind > 0 && settings.big_blind > 0)) { err.textContent = 'Chips and blinds must be positive whole numbers'; return; }
    if (settings.big_blind < settings.small_blind) { err.textContent = "The big blind can't be smaller than the small blind"; return; }
    storage.set('felt.name', name);
    storage.set('felt.hostSettings', settings);
    startIntent({ t: 'create', name, settings });
  });

  // Landing: join
  const jf = $('#join-form');
  jf.elements.room.addEventListener('input', (e) => {
    e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '');
    updateRejoin();
  });
  jf.addEventListener('submit', (e) => {
    e.preventDefault();
    const room = jf.elements.room.value.trim().toUpperCase();
    const name = jf.elements.name.value.trim();
    const err = $('[data-error]', jf);
    err.textContent = '';
    if (room.length !== 4) { err.textContent = 'Table codes are 4 characters'; return; }
    if (!name) { err.textContent = 'Pick a name'; return; }
    storage.set('felt.name', name);
    startIntent({ t: 'join', room, name });
  });

  // Game chrome
  $('#code-chip').addEventListener('click', copyInvite);
  $('#btn-leave-top').addEventListener('click', confirmLeave);
  $('#btn-leave').addEventListener('click', confirmLeave);
  $('#btn-sound').addEventListener('click', () => { setMuted(!isMuted()); unlock(); if (S.st) renderTop(S.st); if (!isMuted()) sfx.chip(); });
  $('#btn-drawer').addEventListener('click', () => {
    $('#drawer').classList.add('open');
    if (currentTab() === 'log') { S.unread = 0; updateUnread(); }
  });
  $('#btn-drawer-close').addEventListener('click', () => $('#drawer').classList.remove('open'));
  $('#pill-fair').addEventListener('click', () => {
    const h = S.st?.hand;
    if (h) toast(`Shuffle commitment for hand #${h.number}: ${h.commitment.slice(0, 20)}…`);
  });

  const four = $('#pref-4color');
  four.checked = storage.get('felt.fourColor', false);
  document.body.classList.toggle('four-color', four.checked);
  four.addEventListener('change', () => {
    storage.set('felt.fourColor', four.checked);
    document.body.classList.toggle('four-color', four.checked);
  });

  $('#chat-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const input = $('#chat-input');
    const text = input.value.trim();
    if (!text) return;
    send({ t: 'chat', text });
    input.value = '';
  });

  $('#players-list').addEventListener('submit', (e) => {
    const form = e.target.closest('[data-give]');
    if (!form) return;
    e.preventDefault();
    const amount = Number($('input', form).value);
    if (!(amount > 0)) { toast('Enter a positive number of chips', 'err'); return; }
    send({ t: 'give', target: form.dataset.give, amount: Math.round(amount) });
    S.giveOpen = null;
    document.activeElement?.blur();
    if (S.st) renderPlayers(S.st);
  });

  const sf = $('#settings-form');
  sf.addEventListener('input', () => { S.settingsDirty = true; });
  sf.addEventListener('submit', (e) => {
    e.preventDefault();
    send({ t: 'settings', settings: hostFormSettings(sf) });
    S.settingsDirty = false;
    document.activeElement?.blur();
    toast('Settings saved', 'ok');
  });

  const slider = $('#raise-slider');
  slider.addEventListener('input', () => setRaise(slider.value));
  $('#raise-input').addEventListener('input', (e) => {
    const v = Number(e.target.value);
    if (S.st?.legal?.raise && v >= S.st.legal.raise.min && v <= S.st.legal.raise.max) setRaise(v, true);
  });
  $('#raise-input').addEventListener('change', (e) => setRaise(e.target.value, true));

  new ResizeObserver(() => layout()).observe($('#table-wrap'));
  window.addEventListener('resize', layout);
  setInterval(tick, 200);
}

// ===================================================================== boot
bindUI();
const roomParam = (new URLSearchParams(location.search).get('room') || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 4);
if (S.session && (!roomParam || S.session.room === roomParam)) {
  showGame();
} else {
  S.session = null;
  storage.sset('felt.session', null);
  prefillLanding(roomParam);
  if (roomParam) setTimeout(() => $('#join-form').elements.name.focus(), 50);
}
net.connect();
