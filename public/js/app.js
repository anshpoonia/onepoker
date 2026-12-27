// The Felt shell: home page, rooms, connection, drawer (log/chat/players/host),
// modals and toasts. Each game is a module in ./games that renders the table
// and the action dock; the shell mounts whichever game the room is playing
// and swaps it live when the host switches games.
import { Net } from './net.js';
import { sfx, unlock, isMuted, setMuted } from './sound.js';
import { $, $$, esc, hue, initials, storage, setHTML, miniCard, miniBid } from './util.js';
import { fieldsHTML, readFields, writeFields } from './forms.js';
import { GAMES, byId } from './games/index.js';
import { ICONS } from './icons.js';
import { applyLook, onLook, setLook, setSimple, simple, swatchesHTML } from './look.js';
import { open3D } from './stage.js';

// ===================================================================== state
const S = {
  session: storage.sget('felt.session'),
  st: null,
  offset: 0,
  intent: null,
  unread: 0,
  lastLogId: 0,
  logRoom: null,
  modal: null,
  dismissedOver: null,
  settingsDirty: false,
  settingsGame: null,
  giveOpen: null,
  connTimer: null,
  mod: null,
  modId: null,
  pick: null,
  chatCh: null,
};

const ctx = {
  get root() { return $('#game-root'); },
  get dock() { return $('#dock'); },
  get pills() { return $('#pills'); },
  storage,
  send,
  // for games that talk many times a second: these fail quietly while the line is down
  post: (msg) => net.send(msg),
  fast: (text) => net.sendFast(text),
  toast,
  ask,
  addLocalLog,
  nameOf,
  isHost,
  me,
  lobbyBox,
  tick,
  // Re-render the log from scratch (e.g. when private messages become visible).
  rebuildLog() {
    $('#log').innerHTML = '';
    S.lastLogId = 0;
  },
  yourTurn() {
    sfx.turn();
    try { if (navigator.userActivation?.hasBeenActive) navigator.vibrate?.(60); } catch {}
  },
  // Bring up one of the side panel's tabs (opening the panel on small screens).
  openTab(tab) {
    selectTab(tab);
    showDrawer(true, false);
    $('#drawer').classList.add('open');
  },
  setGiveOpen(id) {
    S.giveOpen = id;
    if (S.st) renderPlayers(S.st);
    if (id) setTimeout(() => $('.give-form input')?.select(), 0);
  },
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
  onFast: (text) => S.mod?.onFast?.(text),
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
      else S.mod?.onEvent?.(m);
      break;
    case 'pong':
      if (m.now) S.offset = m.now - Date.now();
      break;
    case 'kicked':
      forgetSeat(S.session?.room);
      showLanding('The host removed you from the room.');
      break;
    case 'left':
      forgetSeat(S.session?.room);
      showLanding('You left the room. Thanks for playing!');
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
  S.mod?.onError?.(m);
  if (m.for === 'create' || m.for === 'join') {
    setFormsBusy(false);
    const form = m.for === 'create' ? $('#host-form') : $('#join-form');
    $('[data-error]', form).textContent = m.msg;
    S.intent = null;
    return;
  }
  if (m.for === 'resume' && (m.code === 'no_room' || m.code === 'no_seat')) {
    forgetSeat(S.session?.room);
    showLanding(m.code === 'no_room' ? 'That room has closed.' : 'Your seat in that room is gone.');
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
  S.st = null;
  storage.sset('felt.session', null);
  closeModal();
  unmountGame();
  $('#conn').classList.add('hidden');
  $('#game').classList.add('hidden');
  $('#landing').classList.remove('hidden');
  document.title = 'Felt · Game night with friends';
  $('#log').innerHTML = '';
  S.lastLogId = 0;
  S.logRoom = null;
  const url = new URL(location.href);
  url.search = '';
  history.replaceState(null, '', url);
  prefillLanding('');
  showHero();
  if (message) toast(message);
}

// Choose a game: from the strip, the arrows, or by turning the table.
function pickGame(id) {
  if (!byId[id] || id === S.pick) return;
  S.pick = id;
  storage.set('felt.lastGame', id);
  renderPicker();
}
const spin = (d) => pickGame(GAMES[(GAMES.findIndex((g) => g.meta.id === S.pick) + d + GAMES.length) % GAMES.length].meta.id);

// The turntable on the front page, once the page itself is up.
function showHero() {
  clearTimeout(S.heroT);
  S.heroT = setTimeout(() => {
    if (!S.hero && !$('#landing').classList.contains('hidden')) { S.hero = open3D($('#hero'), 'shelf', { order: GAMES.map((g) => g.meta.id), pick: pickGame }); S.hero.sync({ game: S.pick }); }
  }, 60);
}

function showGame() {
  clearTimeout(S.heroT);
  S.hero?.close();
  S.hero = null;
  $('#landing').classList.add('hidden');
  $('#game').classList.remove('hidden');
  layout();
}

function mountGame(id) {
  unmountGame();
  const mod = byId[id];
  if (!mod) return;
  S.mod = mod;
  S.modId = id;
  document.body.dataset.game = id;
  useStyles(id);
  showDrawer(drawerFirst(), false);
  mod.mount(ctx);
  holdBar(true);
  barWatch.disconnect();
  if ($('#dock').firstElementChild) barWatch.observe($('#dock').firstElementChild);
  // Some games add a tab of their own to the side panel (Poker's hand rankings).
  $('#tab-game').textContent = mod.extraTab?.label || '';
  $('#tab-game').classList.toggle('hidden', !mod.extraTab);
  if (!mod.extraTab && currentTab() === 'game') selectTab('log');
  S.settingsDirty = false;
  S.giveOpen = null;
  layout();
}

function unmountGame() {
  if (S.mod) S.mod.unmount();
  S.mod = null;
  S.modId = null;
  delete document.body.dataset.game;
  useStyles(null);
  for (const sel of ['#game-root', '#dock', '#pills', '#pane-game']) { const el = $(sel); if (el) { el.innerHTML = ''; el._html = null; } }
}

// Only the stylesheet of the game on screen applies, so one game's class names
// can never change how another game looks.
function useStyles(id) {
  for (const link of $$('link[data-css]')) link.media = link.dataset.css === id ? 'all' : 'not all';
}

// --------------------------------------------------------------- landing
function renderPicker() {
  const games = GAMES.map((g) => g.meta);
  if (!S.pick || !byId[S.pick]) S.pick = games[0].id;
  setHTML($('#game-picker'), games.map((g) => `
    <button type="button" class="game-card${g.id === S.pick ? ' on' : ''}" data-pick="${g.id}" aria-pressed="${g.id === S.pick}">
      <span class="gc-icon">${ICONS[g.id]}</span>
      <span class="gc-title">${esc(g.title)}</span>
    </button>`).join(''));
  const meta = byId[S.pick].meta;
  if ($('#game-title').textContent !== meta.title) { // the words come in afresh with each game
    for (const [id, text] of [['#game-title', meta.title], ['#game-who', meta.players], ['#game-blurb', meta.blurb]]) { const el = $(id); el.textContent = text; el.style.animation = 'none'; void el.offsetWidth; el.style.animation = ''; }
    $('.game-card.on')?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' });
  }
  S.hero?.sync({ game: S.pick });
  setHTML($('#hero-flat'), ICONS[S.pick]);
  const box = $('#host-fields');
  if (box.dataset.game !== meta.id) {
    box.dataset.game = meta.id;
    box.innerHTML = fieldsHTML(meta.fields, savedSettings(meta.id), { mode: 'create' });
    meta.bindForm?.($('#host-form'));
  }
  $('#host-submit').textContent = `Create ${meta.title} room`;
}

function savedSettings(id) {
  const saved = storage.get(`felt.settings.${id}`, null) || (id === 'poker' ? storage.get('felt.hostSettings', null) : null);
  const out = {};
  for (const f of byId[id].meta.fields) out[f.key] = saved && f.key in saved ? saved[f.key] : f.def;
  return out;
}

function prefillLanding(roomCode) {
  const name = storage.get('felt.name', '');
  $$('input[name=name]').forEach((i) => { if (!i.value) i.value = name; });
  const param = new URLSearchParams(location.search).get('game');
  S.pick = byId[param] ? param : storage.get('felt.lastGame', S.pick);
  renderPicker();
  if (roomCode) $('#join-form').elements.room.value = roomCode;
  updateRejoin();
}

function updateRejoin() {
  const typed = $('#join-form').elements.room.value.trim().toUpperCase();
  const seats = storage.get('felt.seats', {});
  const recent = Object.entries(seats)
    .filter(([, v]) => Date.now() - v.at < 2 * 86400e3)
    .sort((a, b) => (b[0] === typed) - (a[0] === typed) || b[1].at - a[1].at)
    .slice(0, 3);
  const box = $('#rejoin');
  if (!recent.length) { box.classList.add('hidden'); return; }
  box.innerHTML = recent.map(([code, v]) => `<button class="btn${code === typed ? ' primary' : ''}" type="button" data-act="rejoin" data-code="${esc(code)}">Rejoin ${esc(code)} as ${esc(v.name)}</button>`).join('');
  box.classList.remove('hidden');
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
  S.st = st;
  S.offset = st.now - Date.now();
  if (S.modId !== st.game) {
    mountGame(st.game);
    if (prev && prev.game !== st.game) toast(`Now playing ${byId[st.game]?.meta.title || st.game}`, 'ok');
  }
  if (!S.mod) return;
  S.mod.onState(st, prev && prev.game === st.game ? prev : null);
  render();
}

// ===================================================================== helpers for modules
function send(msg) {
  if (net.send(msg)) return true;
  toast('Not connected — hang on…', 'err');
  return false;
}

function me(st = S.st) {
  return st?.players.find((p) => p.id === st.me);
}
function isHost(st = S.st) {
  return !!st && st.room.host === st.me;
}
function nameOf(pid, st = S.st) {
  return st?.players.find((p) => p.id === pid)?.name || st?.standings.find((r) => r.id === pid)?.name || 'Someone';
}

function lobbyBox(st) {
  const r = st.room;
  const n = st.players.length;
  const host = isHost(st);
  const min = S.mod?.meta.minPlayers ?? 2;
  const sub = n < min ? (min - n === 1 ? 'Waiting for at least one more player…' : `Waiting for more players — ${min - n} more to start`) : host ? `${n} ${n === 1 ? 'player' : 'players'} here — start when everyone's in` : 'Waiting for the host to start the game';
  return `<div class="lobby-box">
    <div class="sub">Invite friends with this code</div>
    <div class="lobby-code">${esc(r.code)}</div>
    <div class="lobby-actions">
      <button class="btn small" data-act="copy">Copy invite link</button>
      ${host ? `<button class="btn primary small" data-act="start" ${n < min ? 'disabled' : ''}>${esc(S.mod?.meta.startLabel || 'Start game')}</button>` : ''}
    </div>
    <div class="sub">${esc(sub)}</div></div>`;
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
  const msg = S.mod?.leaveText?.(st) || 'Leave the room?';
  ask(msg, 'Leave').then((ok) => {
    if (ok && !net.send({ t: 'leave' })) { forgetSeat(S.session?.room); showLanding(); }
  });
}

function switchGame(id) {
  const meta = byId[id]?.meta;
  if (!meta || !S.st) return;
  ask(`Switch the room to ${meta.title}? Everyone stays seated; the current game's scores reset.`, 'Switch').then((ok) => {
    if (!ok) return;
    S.dismissedOver = null;
    closeModal();
    send({ t: 'switch', game: id, settings: savedSettings(id) });
  });
}

// ===================================================================== rendering
function render() {
  const st = S.st;
  if (!st || !S.mod) return;
  renderTop(st);
  S.mod.render(st);
  const stage = S.mod.barKey?.(st); // a game with quite different bars at different times starts afresh for each
  if (stage !== S.barKey) { S.barKey = stage; holdBar(true); }
  renderDrawer(st);
  renderModal(st);
  const t = S.mod.title?.(st);
  document.title = t ? `${t} · Felt` : `Felt · ${st.room.code}`;
}

function renderTop(st) {
  $('#room-code').textContent = st.room.code;
  $('#game-name').textContent = byId[st.game]?.meta.title || '';
  setHTML($('#btn-sound'), isMuted()
    ? '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M23 9l-6 6M17 9l6 6"/></svg>'
    : '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/></svg>');
}

// ----------------------------------------------------------------- drawer
// The log follows new lines unless you scroll up. It has to keep following when the box itself changes
// height (a taller row of buttons at the start of a game, say), so remember what the reader did last.
let following = true;
const follow = () => { const list = $('#log'); if (following && list.clientHeight) list.scrollTop = list.scrollHeight; };
$('#log').addEventListener('scroll', (e) => {
  const list = e.currentTarget;
  if (list.clientHeight) following = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
}, { passive: true });
new ResizeObserver(follow).observe($('#log'));

function renderDrawer(st) {
  const list = $('#log');
  if (S.logRoom !== st.room.code) { list.innerHTML = ''; S.lastLogId = 0; S.logRoom = st.room.code; following = true; }
  let added = 0;
  const fresh = S.lastLogId > 0;
  for (const e of st.log) {
    if (e.id <= S.lastLogId) continue;
    S.lastLogId = e.id;
    list.insertAdjacentHTML('beforeend', logEntryHTML(e, st));
    added++;
    if (e.kind === 'chat' && e.pid !== st.me && fresh) {
      if (!drawerVisible() || currentTab() !== 'log') S.unread++;
    }
  }
  while (list.children.length > 400) list.firstElementChild.remove();
  if (added) follow();
  updateUnread();

  const rx = $('#reactions');
  if (!rx.childElementCount) rx.innerHTML = st.room.reactions.map((e) => `<button type="button" data-emoji="${e}" title="React">${e}</button>`).join('');

  renderPlayers(st);
  if (S.mod.extraTab) setHTML($('#pane-game'), S.mod.extraTab.html(st));
  renderHost(st);
  renderChatBox(st);
}

// Palette and graphics choices, kept on this device.
function renderLook() {
  setHTML($('#landing-looks'), swatchesHTML());
  setHTML($('#prefs-look'), `${swatchesHTML()}
    <label class="check"><input type="checkbox" data-pref="3d" ${simple() ? '' : 'checked'}><span>3D scenes behind the game</span></label>`);
}

// Games with private channels (Mafia) describe where you can talk right now.
function renderChatBox(st) {
  const spec = S.mod?.chatSpec?.(st) || null;
  const input = $('#chat-input');
  const bar = $('#chat-channels');
  const send = $('#chat-form button');
  let place = 'Say something…';
  let closed = false;
  let barHTML = '';
  if (spec) {
    const chans = spec.channels || [];
    if (!chans.length) {
      closed = true;
      place = spec.closed || 'Chat is closed right now';
      S.chatCh = null;
    } else {
      if (!chans.some((c) => c.id === S.chatCh)) S.chatCh = chans[0].id;
      const cur = chans.find((c) => c.id === S.chatCh);
      place = cur.placeholder || place;
      if (chans.length > 1) {
        barHTML = chans.map((c) => `<button type="button" class="chch ch-${esc(c.id)}${c.id === S.chatCh ? ' on' : ''}" data-act="chat-ch" data-ch="${esc(c.id)}">${esc(c.label)}</button>`).join('');
      }
    }
  } else {
    S.chatCh = null;
  }
  setHTML(bar, barHTML);
  bar.classList.toggle('hidden', !barHTML);
  input.placeholder = place;
  input.disabled = closed;
  send.disabled = closed;
  $('#chat-form').dataset.ch = S.chatCh || '';
}

function logEntryHTML(e, st) {
  let extra = e.cards ? ' ' + e.cards.map(miniCard).join('') : '';
  if (e.bid) extra += ' ' + miniBid(e.bid[0], e.bid[1]);
  if (e.claim) extra += ` <span class="mini-claim">${Number(e.claim[0])} × ${esc(e.claim[1] === 'T' ? '10' : e.claim[1])}</span>`;
  if (e.kind === 'chat') {
    const ch = e.ch ? `<span class="chl">${esc(S.mod?.channelLabel?.(e.ch) || e.ch)}</span>` : '';
    return `<li class="chat${e.pid === st.me ? ' mine' : ''}${e.ch ? ` ch-${esc(e.ch)}` : ''}">${ch}<span class="who">${esc(e.name || '')}</span> ${esc(e.text)}</li>`;
  }
  let text = esc(e.text);
  if (e.name && e.text.startsWith(e.name)) text = `<span class="who">${esc(e.name)}</span>${esc(e.text.slice(e.name.length))}`;
  return `<li class="k-${esc(e.kind)}">${text}${extra}</li>`; // prefixed: a "card" or "hand" line must not look like one
}

function addLocalLog(text, kind) {
  $('#log').insertAdjacentHTML('beforeend', `<li class="k-${kind}">${esc(text)}</li>`);
  follow();
}

function renderPlayers(st) {
  const box = $('#players-list');
  if (box.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return;
  const host = isHost(st);
  const mod = S.mod;
  const rows = st.players.map((p) => {
    const row = mod.playerRow(p, st);
    const status = [p.host ? 'host' : '', !p.connected ? 'offline' : '', ...row.status].filter(Boolean).join(' · ');
    let actions = '';
    if (host) {
      const extra = mod.hostRowActions?.(p, st, S.giveOpen) || {};
      if (extra.replace) {
        actions = extra.replace;
      } else {
        const btns = [extra.html || ''];
        if (p.id !== st.me) {
          btns.push(`<button class="btn small" data-act="make-host" data-id="${p.id}">Make host</button>`);
          btns.push(`<button class="btn small danger" data-act="kick" data-id="${p.id}">Remove</button>`);
        }
        const html = btns.join('');
        if (html) actions = `<div class="prow-actions">${html}</div>`;
      }
    }
    return `<div class="prow">
      <div class="prow-top">
        <div class="avatar" style="--h:${hue(p.name)}"><span>${esc(initials(p.name))}</span></div>
        <div class="prow-name">${esc(p.name)}${p.id === st.me ? ' <small>(you)</small>' : ''}<br><small>${esc(status) || '&nbsp;'}</small></div>
        <div class="prow-nums">${row.nums}</div>
      </div>${actions}</div>`;
  });
  const gone = st.standings.filter((r) => r.left);
  if (gone.length) {
    rows.push('<div class="hint" style="margin-top:6px">Left the room</div>');
    for (const r of gone) {
      const row = mod.departedRow(r, st);
      rows.push(`<div class="prow"><div class="prow-top"><div class="avatar" style="--h:${hue(r.name)}"><span>${esc(initials(r.name))}</span></div><div class="prow-name">${esc(r.name)}<br><small>${esc(row.status)}</small></div><div class="prow-nums">${row.nums}</div></div></div>`);
    }
  }
  setHTML(box, rows.join(''));
  setHTML($('#prefs-extra'), mod.prefsHTML?.() || '');
}

function renderHost(st) {
  const host = isHost(st);
  $('#tab-host').classList.toggle('hidden', !host);
  if (!host) {
    if (currentTab() === 'host') selectTab('log');
    return;
  }
  const r = st.room;
  setHTML($('#host-controls'), `${S.mod.hostButtons(st)}<button class="btn ghost small" data-act="copy">Copy invite link</button>`);

  const others = GAMES.map((g) => g.meta).filter((g) => g.id !== st.game);
  const playing = r.status === 'playing';
  setHTML($('#switch-box'), `<h3>Game</h3>
    <p class="current">${ICONS[st.game] || ''}${esc(byId[st.game]?.meta.title || st.game)}</p>
    <div class="switch-row">${others.map((g) => `<button class="btn small" data-act="switch" data-game="${g.id}" title="Switch to ${esc(g.title)}" ${playing ? 'disabled' : ''}>${ICONS[g.id]}${esc(g.title)}</button>`).join('')}</div>
    ${playing ? '<p class="hint">End the current game to switch.</p>' : '<p class="hint">Pick another game. Everyone stays seated and the chat carries over.</p>'}`);

  const form = $('#settings-form');
  const meta = S.mod.meta;
  if (S.settingsGame !== st.game) {
    S.settingsGame = st.game;
    S.settingsDirty = false;
    $('#settings-fields').innerHTML = fieldsHTML(meta.fields, r.settings, { mode: 'host' });
    $('#settings-hint').textContent = meta.hostHint || '';
    meta.bindForm?.(form);
  } else if (!S.settingsDirty && !form.contains(document.activeElement)) {
    writeFields(form, meta.fields, r.settings);
  }
}

// ----------------------------------------------------------------- modal
/** A handful of paper thrown over the final result. The stylesheet makes it fall. */
function confetti() {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return '';
  const r = (a, b) => (a + Math.random() * (b - a)).toFixed(2);
  const bits = Array.from({ length: 70 }, (_, i) => `<i style="--x:${r(0, 100)}vw;--w:${r(-14, 14)}vw;--r:${r(-900, 900)}deg;--t:${r(2.6, 5.2)}s;--d:${r(0, 1.1)}s;--c:var(${['--gold', '--felt1', '--good', '--info', '--bright'][i % 5]})"></i>`);
  return `<div class="confetti" aria-hidden="true">${bits.join('')}</div>`;
}
function renderModal(st) {
  const over = st.room.status === 'over';
  const o = over ? S.mod.overModal(st) : null;
  if (o && S.dismissedOver !== o.key && S.modal !== 'over') {
    const host = isHost(st);
    const switches = host ? GAMES.map((g) => g.meta).filter((g) => g.id !== st.game)
      .map((g) => `<button class="btn small" data-act="switch" data-game="${g.id}">${ICONS[g.id]}${esc(g.title)}</button>`).join('') : '';
    openModal('over', `${o.html}
      <div class="modal-actions">
        ${host ? o.again : ''}
        <button class="btn" data-act="dismiss-over" data-key="${esc(o.key)}">View table</button>
        <button class="btn ghost" data-act="leave">Leave</button>
      </div>
      ${switches ? `<div class="modal-switch"><p class="hint">Or play something else</p><div class="switch-row">${switches}</div></div>` : ''}`);
    $('.confetti')?.remove();
    $('#modal').insertAdjacentHTML('beforeend', confetti());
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

// "Are you sure?", in our own words and on our own page. Resolves to true or false.
let answer = () => {};
function ask(text, yes = 'Yes') {
  answer(false); // one question at a time
  const box = $('#ask');
  const from = document.activeElement;
  box.innerHTML = `<div class="modal-card ask-card" role="alertdialog" aria-modal="true" aria-label="${esc(text)}"><p>${esc(text)}</p>
    <div class="modal-actions"><button class="btn" data-act="no">Cancel</button><button class="btn primary" data-act="yes">${esc(yes)}</button></div></div>`;
  box.classList.remove('hidden');
  $('[data-act=yes]', box).focus({ preventScroll: true });
  return new Promise((done) => {
    answer = (ok) => { answer = () => {}; box.classList.add('hidden'); box.innerHTML = ''; from?.focus?.({ preventScroll: true }); done(ok); };
  });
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
  const seat = S.mod?.seatEl(pid);
  if (!seat) return;
  const el = document.createElement('div');
  el.className = 'reaction';
  el.textContent = emoji;
  seat.appendChild(el);
  setTimeout(() => el.remove(), 2500);
}

/** Games with a whole country to look at start with the side panel tucked away, unless the screen is huge. */
const drawerKey = () => (S.mod?.meta.wide ? 'felt.drawer.wide' : 'felt.drawer');
const drawerFirst = () => storage.get(drawerKey(), innerWidth >= (S.mod?.meta.wide ? 1800 : 1360));
/** On small screens, and always in House of Karts, the side panel slides in over the game instead. */
const slides = () => innerWidth < 1100 || S.modId === 'karts';
/** The side panel, on screens wide enough to keep it beside the game. */
function showDrawer(on, remember = true) {
  $('#game').classList.toggle('no-drawer', !on);
  if (remember) storage.set(drawerKey(), on);
  if (on) { S.unread = 0; $('#unread')?.classList.add('hidden'); }
  setTimeout(layout, 320); // once it has finished sliding
  layout();
}

function drawerVisible() {
  return slides() ? $('#drawer').classList.contains('open') : !$('#game').classList.contains('no-drawer');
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
    following = true;
    follow();
  }
}
function updateUnread() {
  const badge = $('#unread');
  badge.textContent = S.unread > 9 ? '9+' : String(S.unread);
  badge.classList.toggle('hidden', S.unread === 0);
  $('#tab-dot').classList.toggle('hidden', S.unread === 0 || currentTab() === 'log');
}

// The bar at the bottom keeps the tallest it has been in this game, so the table above it doesn't
// hop about every time a button comes or goes. (On a small screen it gives the room back instead.)
let hold = 0;
const barWatch = new ResizeObserver(() => holdBar());
function holdBar(reset = false) {
  const dock = $('#dock');
  const inner = dock.firstElementChild;
  if (reset || !inner) { hold = 0; dock.style.minHeight = ''; }
  if (!inner) return;
  const c = getComputedStyle(dock);
  const h = inner.offsetHeight ? Math.ceil(inner.offsetHeight + parseFloat(c.paddingTop) + parseFloat(c.paddingBottom)) : 0;
  if (h <= hold || innerHeight < 680 || innerWidth < 900) return;
  hold = h;
  dock.style.minHeight = `${h}px`;
}

function layout() {
  if ($('#game').classList.contains('hidden')) return;
  S.mod?.layout();
}

function tick() {
  const st = S.st;
  if (!st) return;
  const now = Date.now() + S.offset;
  S.mod?.tick(now);
  $$('[data-until]').forEach((el) => {
    const left = Math.max(0, Math.ceil((Number(el.dataset.until) - now) / 1000));
    el.textContent = `${left}s`;
  });
}

// ===================================================================== events
function onClick(e) {
  unlock();
  const t = e.target.closest('[data-a],[data-act],[data-raise],[data-pre],[data-emoji],[data-tab],[data-g],[data-face],[data-card],[data-rank],[data-chip],[data-level],[data-call],[data-pick],button[data-look]');
  if (!t || t.disabled) return;
  if (t.dataset.look) { setLook(t.dataset.look); return; }
  if (t.dataset.pick) {
    pickGame(t.dataset.pick);
    return;
  }
  if (S.mod && !$('#game').classList.contains('hidden') && S.mod.onClick?.(t, e)) return;
  if (t.dataset.emoji) { send({ t: 'react', emoji: t.dataset.emoji }); return; }
  if (t.dataset.tab) { selectTab(t.dataset.tab); return; }

  const meta = S.mod?.meta;
  switch (t.dataset.act) {
    case 'copy': copyInvite(); break;
    case 'spin': spin(Number(t.dataset.d)); break;
    case 'start': S.dismissedOver = null; closeModal(); send({ t: 'start' }); break;
    case 'pause': send({ t: 'pause', value: true }); break;
    case 'resume': send({ t: 'pause', value: false }); break;
    case 'end': ask(meta?.endConfirm || 'End the game now?', 'End it').then((ok) => ok && send({ t: 'end' })); break;
    case 'reset':
      (meta?.resetConfirm ? ask(meta.resetConfirm) : Promise.resolve(true)).then((ok) => { if (ok) { S.dismissedOver = null; closeModal(); send({ t: 'reset' }); } });
      break;
    case 'switch': switchGame(t.dataset.game); break;
    case 'leave': confirmLeave(); break;
    case 'give-cancel': ctx.setGiveOpen(null); break;
    case 'make-host': ask(`Make ${nameOf(t.dataset.id)} the host?`, 'Make host').then((ok) => ok && send({ t: 'host', target: t.dataset.id })); break;
    case 'kick': ask(`Remove ${nameOf(t.dataset.id)} from the room?`, 'Remove').then((ok) => ok && send({ t: 'kick', target: t.dataset.id })); break;
    case 'dismiss-over': S.dismissedOver = t.dataset.key; closeModal(); break;
    case 'chat-ch': S.chatCh = t.dataset.ch; if (S.st) renderChatBox(S.st); $('#chat-input').focus(); break;
    case 'yes': case 'no': answer(t.dataset.act === 'yes'); break;
    case 'take-back': closeModal(); if (S.session) net.send({ t: 'resume', room: S.session.room, token: S.session.token }); break;
    case 'rejoin': {
      const code = t.dataset.code;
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
  if (!$('#ask').classList.contains('hidden')) { if (e.key === 'Escape') answer(false); return; }
  if (!$('#landing').classList.contains('hidden')) { // the front page: left and right turn the table
    if (!/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) { e.preventDefault(); spin(e.key === 'ArrowLeft' ? -1 : 1); }
    return;
  }
  if (!S.st || !S.mod || $('#game').classList.contains('hidden')) return;
  const tag = e.target.tagName;
  const typing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (typing && e.target.id !== 'raise-input') return;
  e.typing = typing;
  S.mod.onKey?.(e);
}

function bindUI() {
  document.addEventListener('click', onClick);
  document.addEventListener('keydown', onKey);
  document.addEventListener('pointerdown', unlock, { once: true });
  document.addEventListener('change', (e) => {
    const pref = e.target.dataset?.pref;
    if (pref === '3d') setSimple(!e.target.checked);
    else if (pref) S.mod?.onPref?.(pref, e.target.checked);
  });
  onLook(() => { renderLook(); S.mod?.onLook?.(); });
  $('#game-picker').addEventListener('wheel', (e) => { // an ordinary mouse wheel moves the strip sideways
    const el = e.currentTarget;
    if (el.scrollWidth <= el.clientWidth || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    e.preventDefault();
    el.scrollLeft += e.deltaY;
  }, { passive: false });

  // Landing: host
  const hf = $('#host-form');
  hf.addEventListener('submit', (e) => {
    e.preventDefault();
    const meta = byId[S.pick].meta;
    const name = hf.elements.name.value.trim();
    const settings = readFields(hf, meta.fields);
    const err = $('[data-error]', hf);
    err.textContent = '';
    if (!name) { err.textContent = 'Pick a name'; return; }
    const problem = meta.validate(settings);
    if (problem) { err.textContent = problem; return; }
    storage.set('felt.name', name);
    storage.set(`felt.settings.${meta.id}`, settings);
    storage.set('felt.lastGame', meta.id);
    startIntent({ t: 'create', game: meta.id, name, settings });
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
    if (room.length !== 4) { err.textContent = 'Room codes are 4 characters'; return; }
    if (!name) { err.textContent = 'Pick a name'; return; }
    storage.set('felt.name', name);
    startIntent({ t: 'join', room, name });
  });

  // Room chrome
  $('#code-chip').addEventListener('click', copyInvite);
  $('#btn-leave-top').addEventListener('click', confirmLeave);
  $('#btn-leave').addEventListener('click', confirmLeave);
  $('#btn-sound').addEventListener('click', () => { setMuted(!isMuted()); unlock(); if (S.st) renderTop(S.st); if (!isMuted()) sfx.chip(); });
  $('#btn-drawer').addEventListener('click', () => {
    if (!slides()) { showDrawer($('#game').classList.contains('no-drawer')); return; }
    $('#drawer').classList.add('open');
    if (currentTab() === 'log') { S.unread = 0; updateUnread(); }
  });
  $('#btn-drawer-close').addEventListener('click', () => { if (!slides()) showDrawer(false); else $('#drawer').classList.remove('open'); });
  showDrawer(drawerFirst(), false);

  $('#chat-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const input = $('#chat-input');
    const text = input.value.trim();
    if (!text) return;
    send(S.chatCh ? { t: 'chat', text, ch: S.chatCh } : { t: 'chat', text });
    input.value = '';
  });

  $('#players-list').addEventListener('submit', (e) => {
    if (S.mod?.onSubmit?.(e)) document.activeElement?.blur();
  });

  const sf = $('#settings-form');
  sf.addEventListener('input', () => { S.settingsDirty = true; });
  sf.addEventListener('submit', (e) => {
    e.preventDefault();
    const meta = S.mod?.meta;
    if (!meta) return;
    const settings = readFields(sf, meta.fields);
    const problem = meta.validate(settings);
    if (problem) { toast(problem, 'err'); return; }
    storage.set(`felt.settings.${meta.id}`, settings);
    send({ t: 'settings', settings });
    S.settingsDirty = false;
    document.activeElement?.blur();
    toast('Settings saved', 'ok');
  });

  for (const link of $$('link[data-css]')) link.addEventListener('load', () => layout());
  new ResizeObserver(() => layout()).observe($('#game-root'));
  window.addEventListener('resize', () => { holdBar(true); layout(); });
  setInterval(tick, 200);
}

// ===================================================================== boot
applyLook();
bindUI();
renderLook();
const roomParam = (new URLSearchParams(location.search).get('room') || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 4);
if (S.session && (!roomParam || S.session.room === roomParam)) {
  showGame();
} else {
  S.session = null;
  storage.sset('felt.session', null);
  prefillLanding(roomParam);
  showHero();
  if (roomParam) setTimeout(() => $('#join-form').elements.name.focus(), 50);
}
net.connect();
