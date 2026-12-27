// Inkling: one player draws a secret word, everyone else races to guess it.
// The artist's strokes are streamed to the server in small batches and replayed
// smoothly on everyone else's canvas; the server never sends the word to anyone
// who hasn't guessed it. Guesses go through the normal chat.
import { $, esc, hue, initials, setHTML } from '../util.js';
import { sfx } from '../sound.js';
import { open3D } from '../stage.js';
import { matchHostButtons, plural } from '../match.js';

const W = 1000;
const H = 750;
// Keep in step with games/inkling/engine.py (COLORS = 22, SIZES = 5).
const PALETTE = [
  '#ffffff', '#c1c7cf', '#7a828c', '#3b4048', '#000000',
  '#f2d0b5', '#c68642', '#7b4a23',
  '#ff4d4f', '#a3141d', '#ff8a3d', '#ffc83d', '#fff27a',
  '#7ed957', '#1f8a3e', '#2ec4c9', '#1b9cfc', '#1e3a8a',
  '#9b5de5', '#4c1d95', '#ff70b8', '#ffc4de',
];
const SIZES = [3, 7, 14, 26, 48];
const SEND_EVERY = 110; // ms between ink batches (the server allows ~12 messages a second)
const LEVEL = { easy: 'Easy', medium: 'Medium', hard: 'Hard', custom: 'Yours' };

export const meta = {
  id: 'inkling',
  title: 'Inkling',
  icon: '✏️',
  blurb: 'One person draws, everyone races to guess. Pick hard words for big points. Add your own words for inside jokes.',
  players: '2–12 players',
  minPlayers: 2,
  startLabel: 'Start drawing',
  endConfirm: 'End this game now? Nobody gets the win.',
  resetConfirm: null,
  hostHint: 'Word and round changes apply from the next game; drawing time from the next turn.',
  fields: [
    { key: 'rounds', label: 'Rounds', type: 'select', def: 3, options: [[1, '1 round'], [2, '2 rounds'], [3, '3 rounds'], [4, '4 rounds'], [5, '5 rounds'], [6, '6 rounds']] },
    { key: 'draw_seconds', label: 'Drawing time', type: 'select', def: 80, options: [[45, '45 sec'], [60, '1 min'], [80, '80 sec'], [100, '100 sec'], [120, '2 min'], [180, '3 min']] },
    { key: 'hints', label: 'Hint letters — reveal a letter or two as time runs out', short: 'Hint letters', type: 'check', def: true },
    { key: 'custom_words', label: 'Your own words (optional)', type: 'text', def: '', rows: 3, max: 4000, more: true, placeholder: 'e.g. Sam dancing, chai break, the office printer', help: 'Separate with commas. One of yours is offered every turn alongside easy, medium and hard.' },
    { key: 'custom_only', label: 'Only use our own words', type: 'check', def: false, more: true },
  ],
  validate(s) {
    if (s.custom_only) {
      const n = String(s.custom_words || '').split(/[,\n;]+/).map((w) => w.trim()).filter(Boolean).length;
      if (n < 3) return 'Add at least 3 words of your own, or untick "Only use our own words"';
    }
    return null;
  },
};

const TABLE_HTML = `
  <div class="ik-wrap" id="ik-wrap">
    <aside class="ik-players" id="ik-players"></aside>
    <section class="ik-stage" id="ik-stage">
      <div class="ik-bar" id="ik-bar"></div>
      <div class="ik-boardwrap" id="ik-boardwrap">
        <div class="ik-board" id="ik-board">
          <canvas id="ik-canvas" width="${W}" height="${H}"></canvas>
          <div class="ik-overlay hidden" id="ik-overlay"></div>
          <ol class="ik-feed" id="ik-feed"></ol>
        </div>
      </div>
    </section>
  </div>`;

const DOCK_HTML = `
  <div class="dock-inner ik-dock">
    <div class="ik-tools hidden" id="ik-tools"></div>
    <form class="ik-guess hidden" id="ik-guess" autocomplete="off">
      <input id="ik-guess-input" maxlength="120" enterkeyhint="send" autocapitalize="off" autocorrect="off" spellcheck="false">
      <button class="btn primary" type="submit">Guess</button>
    </form>
    <div class="dock-status" id="ik-status"></div>
    <div class="actions" id="ik-actions"></div>
  </div>`;

const PILLS_HTML = '<span class="pill" id="ik-pill"></span>';

let ctx = null;
let D = null;

function fresh() {
  return {
    st: null, cx: null, turn: null, ops: [], actions: [], prog: { a: 0, p: 0 }, full: true,
    tool: 'brush', color: 4, size: 1, stroke: false, pending: [], lastPt: null,
    sendTimer: null, raf: null, lastInk: 0, askedAt: 0, roundSeen: null, phaseSeen: null,
    gallery: {}, lastLogId: null, hurried: null, solvedSeen: 0, hintsSeen: 0,
  };
}

// ===================================================================== mount
export function mount(c) {
  ctx = c;
  D = fresh();
  c.root.innerHTML = TABLE_HTML;
  c.dock.innerHTML = DOCK_HTML;
  c.pills.innerHTML = PILLS_HTML;
  D.fx = open3D($('#ik-boardwrap'), 'pencil');
  D.desk = open3D($('#ik-boardwrap'), 'desk', { ready: () => queueMicrotask(layout) });
  const canvas = $('#ik-canvas');
  D.cx = canvas.getContext('2d', { willReadFrequently: true });
  clearCanvas();
  canvas.addEventListener('pointerdown', onDown);
  canvas.addEventListener('pointermove', onMove);
  canvas.addEventListener('pointerup', onUp);
  canvas.addEventListener('pointercancel', onUp);
  canvas.addEventListener('lostpointercapture', onUp);
  $('#ik-guess').addEventListener('submit', onGuess);
  D.sendTimer = setInterval(flush, SEND_EVERY);
  const loop = () => { if (!D) return; playback(); D.raf = requestAnimationFrame(loop); };
  D.raf = requestAnimationFrame(loop);
}

export function unmount() {
  if (D) {
    clearInterval(D.sendTimer);
    cancelAnimationFrame(D.raf);
    D.fx.close();
    D.desk.close();
  }
  D = null;
  ctx = null;
}

export function seatEl(pid) {
  return document.querySelector(`.ik-p[data-id="${pid}"] .ik-av`);
}

export function title(st) {
  const k = st.legal?.kind;
  return k === 'pick' ? '● Pick a word' : k === 'draw' ? '● You\'re drawing' : null;
}

// ===================================================================== helpers
function live(st) {
  return st.match && st.room.status !== 'lobby' ? st.match : null;
}
function nm(pid) {
  return ctx.nameOf(pid, D.st);
}
function isArtist(st) {
  const m = live(st);
  return !!m && m.artist === st.me && (m.phase === 'choose' || m.phase === 'draw');
}
function mySolved(st) {
  return !!live(st)?.players.find((p) => p.id === st.me)?.solved;
}
function clockText(ms) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return s >= 60 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` : `${s}`;
}

// ===================================================================== canvas model
function clearCanvas() {
  D.cx.fillStyle = '#ffffff';
  D.cx.fillRect(0, 0, W, H);
}

function resetDrawing() {
  D.ops = [];
  D.actions = [];
  D.prog = { a: 0, p: 0 };
  D.full = true;
  D.stroke = false;
  D.pending = [];
}

// Add ops to the model. Rendering catches up in playback().
function applyOps(ops) {
  for (const op of ops) {
    D.ops.push(op);
    switch (op[0]) {
      case 0: D.actions.push({ t: 's', c: op[1], s: op[2], pts: op.slice(3) }); break;
      case 1: {
        const last = D.actions[D.actions.length - 1];
        if (last && last.t === 's') last.pts.push(...op.slice(1));
        break;
      }
      case 2: D.actions.push({ t: 'f', c: op[1], x: op[2], y: op[3] }); break;
      case 3: D.actions.pop(); D.full = true; break;
      case 4: D.actions.push({ t: 'c' }); break;
      default: break;
    }
  }
}

function strokeStyle(a) {
  const cx = D.cx;
  cx.strokeStyle = PALETTE[a.c] || '#000';
  cx.fillStyle = PALETTE[a.c] || '#000';
  cx.lineWidth = SIZES[a.s] || 7;
  cx.lineCap = 'round';
  cx.lineJoin = 'round';
}

// Draw points [from, to) of stroke action a (points are x,y pairs).
function drawStroke(a, from, to) {
  const cx = D.cx;
  strokeStyle(a);
  const pts = a.pts;
  for (let i = from; i < to; i++) {
    const x = pts[i * 2];
    const y = pts[i * 2 + 1];
    if (i === 0) {
      cx.beginPath();
      cx.arc(x, y, (SIZES[a.s] || 7) / 2, 0, Math.PI * 2);
      cx.fill();
    } else {
      cx.beginPath();
      cx.moveTo(pts[i * 2 - 2], pts[i * 2 - 1]);
      cx.lineTo(x, y);
      cx.stroke();
    }
  }
}

function drawAction(a) {
  if (a.t === 's') drawStroke(a, 0, a.pts.length / 2);
  else if (a.t === 'f') floodFill(a.x, a.y, PALETTE[a.c] || '#000');
  else if (a.t === 'c') clearCanvas();
}

// Render what's new. Artists see everything at once; viewers get a smooth replay.
function playback(instant = false) {
  if (!D?.cx) return;
  if (D.full) {
    D.full = false;
    clearCanvas();
    for (const a of D.actions) drawAction(a);
    D.prog = { a: D.actions.length, p: 0 };
    const last = D.actions[D.actions.length - 1];
    if (last && last.t === 's') D.prog = { a: D.actions.length - 1, p: last.pts.length / 2 };
    return;
  }
  let budget = instant ? Infinity : Math.max(6, Math.ceil(backlog() / 7));
  let tip = null; // where the ink got to, for the 3D pencil on everyone else's screen
  while (budget > 0 && D.prog.a < D.actions.length) {
    const a = D.actions[D.prog.a];
    if (a.t === 's') {
      const n = a.pts.length / 2;
      const to = Math.min(n, D.prog.p + budget);
      if (to > D.prog.p) {
        drawStroke(a, D.prog.p, to);
        budget -= to - D.prog.p;
        D.prog.p = to;
        tip = { x: a.pts[to * 2 - 2] / W, y: a.pts[to * 2 - 1] / H, color: PALETTE[a.c] || '#000' };
      }
      if (D.prog.p < n) break;
      if (D.prog.a === D.actions.length - 1) break; // the stroke may still grow
      D.prog = { a: D.prog.a + 1, p: 0 };
    } else {
      drawAction(a);
      budget -= 20;
      D.prog = { a: D.prog.a + 1, p: 0 };
    }
  }
  if (tip && !instant) D.fx.sync(tip);
}

function backlog() {
  let n = 0;
  for (let i = D.prog.a; i < D.actions.length; i++) {
    const a = D.actions[i];
    n += a.t === 's' ? a.pts.length / 2 - (i === D.prog.a ? D.prog.p : 0) : 20;
  }
  return n;
}

// Scanline flood fill with a little tolerance for anti-aliased edges.
function floodFill(x0, y0, color) {
  const cx = D.cx;
  x0 = Math.max(0, Math.min(W - 1, Math.round(x0)));
  y0 = Math.max(0, Math.min(H - 1, Math.round(y0)));
  const img = cx.getImageData(0, 0, W, H);
  const data = new Uint32Array(img.data.buffer);
  const target = data[y0 * W + x0];
  const tmp = document.createElement('canvas').getContext('2d');
  tmp.fillStyle = color;
  tmp.fillRect(0, 0, 1, 1);
  const rgba = tmp.getImageData(0, 0, 1, 1).data;
  const fill = new Uint32Array(new Uint8ClampedArray([rgba[0], rgba[1], rgba[2], 255]).buffer)[0];
  if (target === fill) return;
  const tr = target & 255;
  const tg = (target >> 8) & 255;
  const tb = (target >> 16) & 255;
  const TOL = 48;
  const seen = new Uint8Array(W * H);
  const same = (i) => {
    if (seen[i]) return false;
    const v = data[i];
    return Math.abs((v & 255) - tr) <= TOL && Math.abs(((v >> 8) & 255) - tg) <= TOL && Math.abs(((v >> 16) & 255) - tb) <= TOL;
  };
  const stack = [x0, y0];
  while (stack.length) {
    const y = stack.pop();
    let x = stack.pop();
    let i = y * W + x;
    while (x > 0 && same(i - 1)) { x--; i--; }
    let up = false;
    let down = false;
    while (x < W && same(i)) {
      data[i] = fill;
      seen[i] = 1;
      if (y > 0) {
        const u = same(i - W);
        if (u && !up) { stack.push(x, y - 1); up = true; } else if (!u) up = false;
      }
      if (y < H - 1) {
        const d = same(i + W);
        if (d && !down) { stack.push(x, y + 1); down = true; } else if (!d) down = false;
      }
      x++;
      i++;
    }
  }
  cx.putImageData(img, 0, 0);
}

// ===================================================================== drawing input (artist)
function canDraw() {
  return D?.st?.legal?.kind === 'draw';
}

function point(e) {
  const r = $('#ik-canvas').getBoundingClientRect();
  const x = Math.round(((e.clientX - r.left) / r.width) * W);
  const y = Math.round(((e.clientY - r.top) / r.height) * H);
  return [Math.max(0, Math.min(W, x)), Math.max(0, Math.min(H, y))];
}

function emit(op) {
  D.pending.push(op);
  applyOps([op]);
  playback(true);
}

function onDown(e) {
  if (!canDraw() || e.button > 0) return;
  e.preventDefault();
  const [x, y] = point(e);
  if (D.tool === 'fill') {
    emit([2, D.color, x, y]);
    sfx.clack();
    return;
  }
  $('#ik-canvas').setPointerCapture?.(e.pointerId);
  D.stroke = true;
  D.lastPt = [x, y];
  emit([0, D.tool === 'eraser' ? 0 : D.color, D.size, x, y]);
}

function onMove(e) {
  if (!D?.stroke || !canDraw()) return;
  const events = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
  const pts = [];
  for (const ev of events.length ? events : [e]) {
    const [x, y] = point(ev);
    const [lx, ly] = D.lastPt;
    if ((x - lx) ** 2 + (y - ly) ** 2 < 6) continue;
    D.lastPt = [x, y];
    pts.push(x, y);
  }
  if (!pts.length) return;
  // Grow the op that's waiting to be sent (it's the same array that sits in D.ops), or start a new one.
  const last = D.pending[D.pending.length - 1];
  const a = D.actions[D.actions.length - 1];
  if (last && (last[0] === 0 || last[0] === 1) && last.length < 400) last.push(...pts);
  else {
    const op = [1, ...pts];
    D.pending.push(op);
    D.ops.push(op);
  }
  if (a && a.t === 's') a.pts.push(...pts);
  playback(true);
}

function onUp() {
  if (!D) return;
  D.stroke = false;
}

function flush() {
  if (!D || !D.pending.length) return;
  const st = D.st;
  if (!canDraw()) { D.pending = []; return; }
  // pending ops were already applied locally; record them as sent ops
  const ops = D.pending;
  D.pending = [];
  const batches = [];
  let cur = [];
  let pts = 0;
  for (const op of ops) {
    const n = op[0] === 0 ? (op.length - 3) / 2 : op[0] === 1 ? (op.length - 1) / 2 : 1;
    if (cur.length && (pts + n > 500 || cur.length >= 60)) { batches.push(cur); cur = []; pts = 0; }
    cur.push(op);
    pts += n;
  }
  if (cur.length) batches.push(cur);
  for (const b of batches) ctx.send({ t: 'draw', turn: st.legal.turn, ops: b });
}

function tool(op) {
  if (!canDraw()) return;
  emit(op);
  sfx.check();
}

// ===================================================================== guessing
function onGuess(e) {
  e.preventDefault();
  const input = $('#ik-guess-input');
  const text = input.value.trim();
  if (!text) return;
  ctx.send({ t: 'chat', text });
  input.value = '';
}

// ===================================================================== state & events
export function onState(st, prev) {
  D.st = st;
  const m = live(st);
  const same = prev?.game === 'inkling';
  if (D.lastLogId == null || !same) D.lastLogId = st.log.length ? st.log[st.log.length - 1].id : 0;
  for (const e of st.log) {
    if (e.id <= D.lastLogId) continue;
    if (e.kind === 'close') sfx.check();
    else if (e.kind === 'win' && /You got it/.test(e.text)) sfx.gain();
    else if (e.kind === 'win' && e.pid && e.pid !== st.me) sfx.tally();
  }
  if (st.log.length) D.lastLogId = Math.max(D.lastLogId, st.log[st.log.length - 1].id);
  if (!m) return;

  // a new drawing: wipe, and fetch what's there if we arrived mid-way
  const sk = m.sketch;
  if (sk.turn !== D.turn) {
    D.turn = sk.turn;
    resetDrawing();
    if (sk.n > 0) askSketch(true);
  } else if (sk.n > D.ops.length + D.pending.length && Date.now() - D.lastInk > 1500 && !isArtist(st)) {
    askSketch();
  }

  if (D.roundSeen !== m.round) {
    const first = D.roundSeen == null || !same;
    D.roundSeen = m.round;
    if (!first) phaseEffects(st, prev);
  }
  const hints = m.hints?.[0] || 0;
  if (same && hints > D.hintsSeen && m.phase === 'draw') sfx.chip();
  D.hintsSeen = hints;
}

function phaseEffects(st, prev) {
  const m = st.match;
  if (m.phase === 'choose' && m.artist === st.me) ctx.yourTurn();
  else if (m.phase === 'draw' && prev?.match?.phase === 'choose') sfx.deal(1);
  else if (m.phase === 'reveal') { sfx.reveal(); saveThumb(st); }
  else if (m.phase === 'over') {
    const won = m.winners?.includes(st.me);
    (won ? sfx.win : sfx.lose)();
  }
}

function askSketch(force = false) {
  if (!force && Date.now() - D.askedAt < 2000) return;
  D.askedAt = Date.now();
  ctx.send({ t: 'sketch' });
}

export function onEvent(e) {
  if (!D) return;
  if (e.type === 'ink') {
    if (e.turn !== D.turn) return;
    D.lastInk = Date.now();
    const have = D.ops.length;
    if (e.from > have) { askSketch(); return; }
    const fresh = e.ops.slice(have - e.from);
    if (fresh.length) applyOps(fresh);
  } else if (e.type === 'sketch') {
    if (e.turn !== D.turn) return;
    const keep = D.pending;
    resetDrawing();
    applyOps(e.ops);
    if (isArtist(D.st)) { D.pending = keep; applyOps(keep); }
    D.full = true;
    if (D.st) renderOverlay(D.st);
  }
}

function saveThumb(st) {
  const m = st.match;
  try {
    playback(true);
    if (!D.actions.length) return;
    const c = document.createElement('canvas');
    c.width = 320;
    c.height = 240;
    c.getContext('2d').drawImage($('#ik-canvas'), 0, 0, 320, 240);
    const last = m.history[m.history.length - 1];
    const list = (D.gallery[st.room.game_no] ||= []);
    if (list.some((g) => g.turn === last?.turn)) return;
    list.push({ turn: last?.turn, word: last?.word || m.word, artist: last?.artist || m.artist, img: c.toDataURL('image/jpeg', 0.8) });
  } catch {}
}

export function onError() {}

// ===================================================================== render
export function render(st) {
  D.st = st;
  renderPill(st);
  renderPlayers(st);
  renderBar(st);
  renderOverlay(st);
  renderFeed(st);
  renderDock(st);
  $('#ik-board').classList.toggle('drawing', canDraw());
  $('#ik-board').dataset.tool = D.tool;
}

function renderPill(st) {
  const m = live(st);
  $('#ik-pill').textContent = m && m.phase !== 'over' ? `Round ${m.lap} of ${m.laps}` : `${plural(st.room.settings.rounds, 'round')} · ${st.room.settings.draw_seconds}s`;
}

function renderPlayers(st) {
  const m = live(st);
  const rows = m
    ? m.players.map((p) => ({ ...p, name: nm(p.id) }))
    : st.players.map((p) => ({ id: p.id, name: p.name, score: 0 }));
  const ranked = [...rows].sort((a, b) => b.score - a.score);
  const rank = new Map(ranked.map((p, i) => [p.id, i + 1]));
  const html = rows.map((p) => {
    const pl = st.players.find((x) => x.id === p.id);
    const artist = m && p.id === m.artist && m.phase !== 'over';
    const cls = ['ik-p', p.id === st.me ? 'me' : '', artist ? 'artist' : '', p.solved ? 'solved' : '', pl && !pl.connected ? 'offline' : ''].join(' ');
    const badge = artist ? '<span class="ik-tag draw">✏️</span>' : p.solved ? '<span class="ik-tag ok">✓</span>' : '';
    const gain = p.gained != null && m?.phase === 'reveal' ? `<span class="ik-gain${p.gained ? '' : ' zero'}">+${p.gained}</span>` : '';
    return `<div class="${cls}" data-id="${p.id}">
      <span class="ik-rank">${m ? `#${rank.get(p.id)}` : ''}</span>
      <span class="ik-av" style="--h:${hue(p.name)}">${esc(initials(p.name))}${badge}</span>
      <span class="ik-nm">${esc(p.name)}${pl?.host ? ' <span class="icons">👑</span>' : ''}</span>
      <span class="ik-sc">${m ? p.score.toLocaleString('en-US') : ''}${gain}</span>
    </div>`;
  }).join('');
  setHTML($('#ik-players'), html);
}

function renderBar(st) {
  const m = live(st);
  let left = '';
  let mid = '';
  let right = '';
  if (!m) {
    mid = '<span class="ik-hello">✏️ Inkling</span>';
  } else if (m.phase === 'over') {
    mid = '<span class="ik-hello">Game over</span>';
  } else {
    left = `<span class="ik-round"><span class="w">Round </span>${m.lap}<small>/${m.laps}</small></span>`;
    if (m.phase === 'choose') {
      mid = `<span class="ik-sub">${m.artist === st.me ? 'Pick a word to draw' : `${esc(nm(m.artist))} is picking a word…`}</span>`;
    } else if (m.word) {
      const lvl = m.level ? `<span class="ik-lvl ${m.level}">${LEVEL[m.level]} ×${m.mult}</span>` : '';
      mid = `<span class="ik-word">${esc(m.word)}</span>${lvl}`;
    } else if (m.mask) {
      const parts = m.mask.join('').split(' ');
      const letters = m.mask.map((ch) => (ch === ' ' ? '<i class="sp"></i>' : `<b class="${ch === '_' ? 'blank' : 'hint'}">${ch === '_' ? '' : esc(ch)}</b>`)).join('');
      const counts = parts.map((w) => w.length).join(' ');
      mid = `<span class="ik-mask">${letters}</span><span class="ik-count">${counts}</span>`;
    }
    right = st.room.paused ? '<span class="ik-clock paused">⏸</span>' : '<span class="ik-clock" id="ik-clock"></span>';
  }
  setHTML($('#ik-bar'), `<div class="l">${left}</div><div class="m">${mid}</div><div class="r">${right}</div>`);
  ctx.tick();
}

function renderOverlay(st) {
  const m = live(st);
  const el = $('#ik-overlay');
  let html = '';
  let cls = '';
  if (!m) {
    const own = st.room.custom_count;
    html = `${ctx.lobbyBox(st)}
      <ul class="ik-how"><li><b>Take turns drawing</b> a secret word — no letters or numbers allowed.</li>
      <li><b>Everyone else types guesses.</b> Faster guesses score more; the artist scores when people get it.</li>
      <li><b>Pick a hard word</b> for ×1.5 points — if you can pull it off.</li></ul>
      ${own ? `<div class="ik-sub">${own} words of your own in the mix</div>` : '<div class="ik-sub">Tip: the host can add your own words under Settings</div>'}`;
    cls = 'lobby';
  } else if (m.phase === 'choose') {
    if (st.legal?.kind === 'pick') {
      const cards = st.legal.options.map((o, i) => `<button class="ik-pick ${o.level}" data-g="pick" data-i="${i}">
          <span class="ik-lv">${LEVEL[o.level]} · ×${o.mult}</span><span class="ik-w">${esc(o.word)}</span></button>`).join('');
      html = `<div class="ik-card"><div class="ik-h">Your turn to draw!</div><div class="ik-picks">${cards}</div>
        <div class="ik-sub">Harder words score more for everyone — if they get it.</div></div>`;
    } else {
      html = `<div class="ik-card"><div class="ik-big">✏️</div><div class="ik-h">${esc(nm(m.artist))} is picking a word…</div><div class="ik-sub">Get ready to guess</div></div>`;
    }
    cls = 'dim';
  } else if (m.phase === 'reveal') {
    const why = { solved: 'Everyone got it!', time: 'Time\'s up!', artist_left: 'The artist left', artist_away: 'The artist went missing' }[m.ended_by] || '';
    const gains = m.players.filter((p) => p.gained != null).sort((a, b) => b.gained - a.gained)
      .map((p) => `<li class="${p.id === m.artist ? 'art' : ''}"><span>${p.id === m.artist ? '✏️ ' : ''}${esc(nm(p.id))}</span><b class="${p.gained ? '' : 'zero'}">+${p.gained}</b></li>`).join('');
    html = `<div class="ik-card reveal"><div class="ik-sub">${why}</div><div class="ik-h">The word was</div><div class="ik-reveal">${esc(m.word || '')}</div>
      ${gains ? `<ul class="ik-gains">${gains}</ul>` : ''}</div>`;
    cls = 'soft';
  } else if (m.phase === 'over') {
    const top = [...m.players].sort((a, b) => b.score - a.score).slice(0, 3);
    const medals = ['🥇', '🥈', '🥉'];
    html = `<div class="ik-card"><div class="ik-big">🏆</div><div class="ik-h">${esc(m.winners.map(nm).join(' & ') || 'Game over')}${m.winners.length ? (m.winners.length > 1 ? ' tie!' : ' wins!') : ''}</div>
      <ul class="ik-gains">${top.map((p, i) => `<li><span>${medals[i]} ${esc(nm(p.id))}</span><b>${p.score.toLocaleString('en-US')}</b></li>`).join('')}</ul>
      ${ctx.isHost(st) ? '<button class="btn primary small" data-act="start">Play again</button>' : '<div class="ik-sub">Waiting for the host</div>'}</div>`;
    cls = 'dim';
  } else if (m.phase === 'draw' && !D.actions.length && m.artist === st.me) {
    html = `<div class="ik-hint-card">Draw <b>${esc(m.word || '')}</b> — no letters!</div>`;
    cls = 'ghost';
  }
  el.className = `ik-overlay ${cls}${html ? '' : ' hidden'}`;
  setHTML(el, html);
}

function renderFeed(st) {
  const m = live(st);
  const from = st.log.map((e) => e.kind === 'system' && e.text.startsWith(`Game ${st.room.game_no} ·`)).lastIndexOf(true) + 1; // not the last game's news
  const items = !m || m.phase === 'over' ? [] : st.log.slice(from).filter((e) => e.kind === 'chat' || e.kind === 'win' || e.kind === 'close').slice(-5);
  const html = items.map((e) => {
    if (e.kind === 'chat') return `<li class="${e.ch ? `ch-${esc(e.ch)}` : ''}"><b>${esc(e.name || '')}</b> ${esc(e.text)}</li>`;
    return `<li class="${esc(e.kind)}">${esc(e.text)}</li>`;
  }).join('');
  setHTML($('#ik-feed'), html);
}

function renderDock(st) {
  const m = live(st);
  const l = st.legal;
  const tools = $('#ik-tools');
  const form = $('#ik-guess');
  const input = $('#ik-guess-input');
  const status = $('#ik-status');
  const actions = $('#ik-actions');
  let bits = '';
  let btns = '';
  const drawing = l?.kind === 'draw';
  tools.classList.toggle('hidden', !drawing);
  if (drawing) {
    const sw = PALETTE.map((c, i) => `<button class="sw${D.color === i && D.tool !== 'eraser' ? ' on' : ''}" style="--c:${c}" data-g="color" data-i="${i}" aria-label="Colour ${i + 1}"></button>`).join('');
    const sz = SIZES.map((s, i) => `<button class="sz${D.size === i ? ' on' : ''}" data-g="size" data-i="${i}" aria-label="Size ${i + 1}"><i style="--d:${Math.max(4, Math.min(26, s * 0.55 + 3))}px"></i></button>`).join('');
    const tl = [['brush', '🖌️', 'Brush (B)'], ['fill', '🪣', 'Fill (F)'], ['eraser', '🩹', 'Eraser (E)']]
      .map(([k, ic, t]) => `<button class="tl${D.tool === k ? ' on' : ''}" data-g="tool" data-k="${k}" title="${t}">${ic}</button>`).join('');
    setHTML(tools, `<div class="ik-pal">${sw}</div><div class="ik-row">${sz}<span class="sep"></span>${tl}<span class="sep"></span>
      <button class="tl" data-g="undo" title="Undo (Z)">↶</button><button class="tl danger" data-g="clear" title="Clear">🗑</button></div>`);
  }
  const guessing = !!m && m.phase === 'draw' && m.artist !== st.me && m.players.some((p) => p.id === st.me);
  form.classList.toggle('hidden', !guessing);
  if (guessing) {
    const solved = mySolved(st);
    input.placeholder = solved ? 'You got it! Chat with the others who did…' : 'Type your guess…';
    form.classList.toggle('solved', solved);
    $('button', form).textContent = solved ? 'Send' : 'Guess';
  }
  if (!m) {
    bits = ctx.isHost(st) ? '<span>Everyone in? Start when ready.</span>' : '<span>Waiting for the host to start</span>';
    if (ctx.isHost(st)) btns = `<button class="btn primary" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start drawing</button>`;
  } else if (m.phase === 'choose') {
    bits = l?.kind === 'pick' ? '<span><b>Pick a word</b> on the board</span><span class="timer-text" id="ik-dock-timer"></span>' : `<span>${esc(nm(m.artist))} is picking a word</span>`;
  } else if (m.phase === 'draw') {
    if (drawing) bits = `<span>Drawing <b>${esc(m.word || '')}</b> · ${m.solved}/${m.guessers} got it</span><span class="timer-text" id="ik-dock-timer"></span>`;
    else bits = `<span>${m.solved}/${m.guessers} got it</span>${m.hints[1] ? `<span class="zero">· hints ${m.hints[0]}/${m.hints[1]}</span>` : ''}`;
  } else if (m.phase === 'reveal') {
    bits = '<span>Next artist coming up…</span>';
  } else if (m.phase === 'over') {
    if (ctx.isHost(st)) btns = '<button class="btn primary" data-act="start">Play again</button>';
    bits = '<span>Game over — the gallery is in the results</span>';
  }
  setHTML(status, bits);
  setHTML(actions, btns);
}

// ===================================================================== timers & layout
export function tick(now) {
  const st = D?.st;
  if (!st) return;
  const m = live(st);
  const on = m && st.room.status === 'playing' && m.deadline && !st.room.paused && m.phase !== 'over';
  const left = on ? m.deadline - now : 0;
  for (const id of ['#ik-clock', '#ik-dock-timer']) {
    const el = $(id);
    if (!el) continue;
    el.textContent = on ? clockText(left) : '';
    el.classList.toggle('hurry', on && m.phase === 'draw' && left < 10000);
  }
  if (on && m.phase === 'draw' && left < 10000 && left > 0) {
    const key = `${m.turn}`;
    if (D.hurried !== key) { D.hurried = key; sfx.hurry(); }
  }
}

export function layout() {
  const wrap = $('#ik-boardwrap');
  const board = $('#ik-board');
  if (!wrap || !board) return;
  const Wd = wrap.clientWidth;
  let Hd = wrap.clientHeight;
  const desk = D.desk?.live && Wd > 640 && Hd > 380; // leave some of the desk to be seen
  if (desk) Hd -= 64;
  let w = Math.min(Wd - (desk ? 90 : 0), (Hd * 4) / 3);
  let h = (w * 3) / 4;
  if (h > Hd) { h = Hd; w = (h * 4) / 3; }
  board.style.width = `${Math.max(200, Math.floor(w))}px`;
  board.style.height = `${Math.max(150, Math.floor(h))}px`;
  D.desk?.sync();
}

// ===================================================================== input
export function onClick(t) {
  const st = D.st;
  switch (t.dataset.g) {
    case 'pick':
      if (st.legal?.kind === 'pick') ctx.send({ t: 'pick', index: Number(t.dataset.i), round: st.legal.round });
      return true;
    case 'color':
      D.color = Number(t.dataset.i);
      if (D.tool === 'eraser') D.tool = 'brush';
      renderDock(st);
      return true;
    case 'size':
      D.size = Number(t.dataset.i);
      renderDock(st);
      return true;
    case 'tool':
      D.tool = t.dataset.k;
      render(st);
      return true;
    case 'undo':
      tool([3]);
      return true;
    case 'clear':
      tool([4]);
      return true;
    case 'reset-scores':
      ctx.ask('Reset everyone\'s wins to zero?').then((ok) => ok && ctx.send({ t: 'reset' }));
      return true;
    default:
      return false;
  }
}

export function onKey(e) {
  if (e.typing || !canDraw()) return false;
  const k = e.key.toLowerCase();
  if (k === 'b') D.tool = 'brush';
  else if (k === 'f') D.tool = 'fill';
  else if (k === 'e') D.tool = 'eraser';
  else if (k === 'z') { tool([3]); return true; }
  else if (k >= '1' && k <= '5') D.size = Number(k) - 1;
  else if (k === '[') D.size = Math.max(0, D.size - 1);
  else if (k === ']') D.size = Math.min(SIZES.length - 1, D.size + 1);
  else return false;
  render(D.st);
  return true;
}

// ----------------------------------------------------------------- chat hooks
export function chatSpec(st) {
  const m = live(st);
  if (!m || m.phase !== 'draw') return null;
  let placeholder = 'Type your guess…';
  if (m.artist === st.me) placeholder = 'Chat — but don\'t give it away!';
  else if (mySolved(st)) placeholder = 'Only people who got it see this…';
  return { channels: [{ id: 'room', label: 'Chat', placeholder }], closed: null };
}

export function channelLabel(ch) {
  return ch === 'solved' ? '✓ Solved' : ch;
}

// ----------------------------------------------------------------- drawer & modal hooks
export function playerRow(p, st) {
  const m = live(st);
  const pts = m ? (m.players.find((x) => x.id === p.id)?.score ?? 0) : null;
  return { status: [pts != null ? `${pts.toLocaleString('en-US')} pts` : ''], nums: `<div class="zero">${plural(p.wins || 0, 'win')}</div>` };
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
  const ranked = [...m.players].sort((a, b) => b.score - a.score);
  const rows = ranked.map((p, i) => `<tr class="${m.winners.includes(p.id) ? 'first' : ''}"><td>${['🥇', '🥈', '🥉'][i] || `#${i + 1}`} ${esc(nm(p.id))}${p.id === st.me ? ' <small>(you)</small>' : ''}</td><td>${p.score.toLocaleString('en-US')}</td></tr>`).join('');
  const won = m.winners.includes(st.me);
  const titleText = !m.winners.length ? 'Game ended' : won ? (m.winners.length > 1 ? 'You tied for the win!' : 'You win!') : `${m.winners.map(nm).join(' & ')} ${m.winners.length > 1 ? 'tie' : 'wins'}!`;
  const gallery = (D.gallery[st.room.game_no] || []).map((g) => `<figure class="ik-gal"><img src="${g.img}" alt="${esc(g.word)}">
      <figcaption><b>${esc(g.word)}</b><span>by ${esc(nm(g.artist))}</span><a href="${g.img}" download="inkling-${esc(String(g.word).replace(/[^a-z0-9]+/gi, '-'))}.jpg" title="Save">⤓</a></figcaption></figure>`).join('');
  return {
    key: `${st.room.code}-inkling-${st.room.game_no}`,
    html: `<div class="trophy">${won ? '🏆' : '🎨'}</div><h2>${esc(titleText)}</h2><p class="sub">Game ${st.room.game_no} · ${plural(m.history.length, 'drawing')}</p>
      <table class="standings"><thead><tr><th>Player</th><th>Points</th></tr></thead><tbody>${rows}</tbody></table>
      ${gallery ? `<h3 class="ik-h3">The gallery</h3><div class="ik-gallery">${gallery}</div>` : ''}`,
    again: '<button class="btn primary" data-act="start">Play again</button>',
  };
}

export function leaveText(st) {
  return st.room.status === 'playing' ? 'Leave the game? Your points go with you.' : 'Leave the room?';
}
