// What's written over the race: place, lap, standings, map, your cards, and
// the countdown. Text is refreshed a dozen times a second, never every frame.
import { esc, setHTML } from '../util.js';
import { paintOf } from './kart.js';
import { TRACKS } from './tracks.js';
import { HAND } from './race.js';

export const SUIT = { S: '♠', H: '♥', D: '♦', C: '♣' };
export const PLAYS = {
  D: ['Boost', 'Boost and ram', 'Unstoppable'],
  S: ['Dart', 'Homing dart', 'Three homing darts'],
  C: ['Trap', 'Three traps', 'Six traps'],
  H: ['Shield', 'Shield and shockwave', 'Shield and slow everyone ahead'],
};
export const suitHTML = (s) => `<i class="kt-s ${s}">${SUIT[s]}\uFE0E</i>`;
export const ordinal = (n) => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th'}`;
export const clock = (secs) => {
  if (secs == null || !Number.isFinite(secs)) return '–';
  const s = Math.max(0, secs);
  return `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;
};
const seconds = (secs) => `${Math.floor(secs / 60)}:${String(Math.floor(secs % 60)).padStart(2, '0')}`;

export const HUD_HTML = `
  <div class="kt-hud hidden" id="kt-hud">
    <div class="kt-rush" id="kt-rush"></div>
    <div class="kt-tl">
      <div class="kt-place" id="kt-place"></div>
      <ol class="kt-board" id="kt-board"></ol>
    </div>
    <div class="kt-tr">
      <div class="kt-facts" id="kt-facts"></div>
      <canvas class="kt-map" id="kt-map" width="10" height="10" aria-hidden="true"></canvas>
    </div>
    <div class="kt-feed" id="kt-feed" aria-live="polite"></div>
    <div class="kt-mid">
      <div class="kt-count" id="kt-count" aria-live="assertive"></div>
      <div class="kt-banner" id="kt-banner" aria-live="polite"></div>
    </div>
    <div class="kt-warn hidden" id="kt-warn"></div>
    <div class="kt-hand" id="kt-hand"></div>
    <div class="kt-tip" id="kt-tip"></div>
  </div>`;

export class Hud {
  constructor(root) {
    this.root = root;
    this.el = Object.fromEntries(['hud', 'rush', 'place', 'board', 'facts', 'map', 'feed', 'count', 'banner', 'warn', 'hand', 'tip'].map((k) => [k, root.querySelector(`#kt-${k}`)]));
    this.clear();
  }

  clear() {
    clearTimeout(this.bannerT);
    this.counted = null;
    this.placed = null;
    this.held = '';
    this.el.place.classList.remove('up', 'down');
    this.el.count.innerHTML = '';
    this.el.banner.className = 'kt-banner';
    this.el.banner.textContent = '';
    this.el.feed.innerHTML = '';
    setHTML(this.el.hand, '');
  }

  load(race) {
    this.clear();
    this.race = race;
    this.el.board.innerHTML = '';
    this.rows = race.karts.map((kart) => {
      const li = document.createElement('li');
      li.innerHTML = `<b></b><i class="kt-dot" style="--c:${paintOf(kart.color)}"></i><span class="nm">${esc(kart.name)}</span><span class="cards"></span><span class="gap num"></span>`;
      if (kart.pid) li.dataset.pid = kart.pid;
      li.classList.toggle('me', kart === race.mine);
      this.el.board.append(li);
      return { li, pos: li.children[0], cards: li.children[3], gap: li.children[4] };
    });
    this.drawTrack(race.world);
  }

  show(on) { this.el.hud.classList.toggle('hidden', !on); }

  /** The big line in the middle of the screen. */
  banner(text, kind = '', ms = 1600) {
    const b = this.el.banner;
    b.textContent = text;
    b.className = `kt-banner ${kind}`;
    void b.offsetWidth; // start the animation again
    b.classList.add('on');
    clearTimeout(this.bannerT);
    this.bannerT = setTimeout(() => b.classList.remove('on'), ms);
  }

  feed(html) {
    const line = document.createElement('div');
    line.innerHTML = html;
    this.el.feed.append(line);
    while (this.el.feed.children.length > 4) this.el.feed.firstElementChild.remove();
    setTimeout(() => line.classList.add('out'), 3600);
    setTimeout(() => line.remove(), 4200);
  }

  who(kart) { return kart ? `<i class="kt-dot" style="--c:${paintOf(kart.color)}"></i>${esc(kart === this.race.mine ? 'You' : kart.name)}` : ''; }

  /** 3, 2, 1: playing cards turned over one by one. Returns the number when it changes. */
  count(t) {
    const n = t < -3 || t > 0.9 ? null : t >= 0 ? 0 : Math.ceil(-t);
    if (n === this.counted) return null;
    this.counted = n;
    this.el.count.innerHTML = n === null ? '' : n === 0 ? '<span class="go">Go!</span>' : `<span class="flip ${n % 2 ? 'dark' : 'red'}"><b>${n}</b><i>${['', '♠', '♦', '♣'][n]}\uFE0E</i></span>`;
    return n;
  }

  update(race, target, { spectating, touch }) {
    const { el } = this;
    const arena = race.mode === 'arena';
    const live = race.phase === 'race' && race.time >= 0;
    const place = race.rank(target);
    const html = target ? `<b>${place}</b><sup>${ordinal(place).slice(-2)}</sup><small>of ${race.karts.length}</small>` : '';
    setHTML(el.place, html);
    if (live && this.placed && place !== this.placed) { el.place.classList.remove('up', 'down'); void el.place.offsetWidth; el.place.classList.add(place < this.placed ? 'up' : 'down'); }
    this.placed = place;

    // the facts
    const facts = [];
    if (arena) {
      facts.push([target ? String(target.purse) : '–', target?.purse === 1 ? 'chip' : 'chips']);
      facts.push([seconds(Math.max(0, Math.ceil(race.limit - Math.max(0, race.time)))), 'left']);
    } else if (target) {
      const lap = Math.min(race.laps, Math.floor(target.gates / race.world.gates) + 1);
      facts.push([`${lap}<small>/${race.laps}</small>`, 'lap']);
      facts.push([clock(target.done ?? Math.max(0, race.time)), 'time']);
      if (race.ends && target.done == null) facts.push([String(Math.max(0, Math.ceil(race.ends - race.time))), 'sec to finish']);
    }
    setHTML(el.facts, facts.map(([v, k]) => `<div><b class="num">${v}</b><span>${k}</span></div>`).join(''));

    // standings: the rows slide past each other
    const small = el.hud.clientWidth < 700 || el.hud.clientHeight < 460;
    const show = small ? 4 : Math.min(race.karts.length, Math.max(4, Math.floor((el.hud.clientHeight - 330) / 26)));
    const from = Math.max(0, Math.min(race.karts.length - show, place - 1 - Math.floor(show / 2)));
    const lead = race.places[0];
    race.places.forEach((kart, i) => {
      const r = this.rows[kart.k];
      const at = i - from;
      const on = at >= 0 && at < show;
      r.li.style.transform = `translateY(${Math.max(-1, Math.min(show, at)) * 26}px)`;
      r.li.classList.toggle('off', !on);
      r.li.classList.toggle('watch', kart === target);
      if (!on) return;
      r.pos.textContent = i + 1;
      setHTML(r.cards, kart.hand.map(suitHTML).join(''));
      r.gap.textContent = arena ? kart.purse : kart.done != null ? clock(kart.done) : i === 0 || !live ? '' : `+${(((lead.done != null ? race.laps : lead.prog) - kart.prog) * race.world.length / 27).toFixed(1)}`;
    });
    el.board.style.height = `${show * 26}px`;

    this.hand(race, target, spectating, touch);
    this.map(race, target);
    el.rush.classList.toggle('on', !!target && target.boost > 0);
    this.warn(race, target);
  }

  hand(race, kart, spectating, touch) {
    const cards = kart ? kart.hand : [];
    if (race.cards === false || !kart) { setHTML(this.el.hand, ''); return; }
    const first = cards[0];
    const n = cards.filter((s) => s === first).length;
    const slots = Array.from({ length: HAND }, (_, i) => {
      const s = cards[i];
      if (!s) return '<span class="kt-card empty"></span>';
      return `<button type="button" class="kt-card ${s}${s === first ? ' next' : ''}" data-g="play" data-s="${s}" ${spectating ? 'disabled' : ''} aria-label="${PLAYS[s][0]}">${SUIT[s]}\uFE0E${touch ? '' : `<kbd>${i + 1}</kbd>`}</button>`;
    }).join('');
    const label = spectating ? `Watching <b>${esc(kart.name)}</b>` : first ? `${touch ? '' : '<kbd>Space</kbd> '}${PLAYS[first][n - 1]}` : '';
    setHTML(this.el.hand, `<div class="kt-cards">${slots}</div><div class="kt-does">${label}</div>`);
    const key = cards.join('');
    if (key.length > this.held.length) { this.el.hand.classList.remove('drew'); void this.el.hand.offsetWidth; this.el.hand.classList.add('drew'); }
    this.held = key;
  }

  /** Something is chasing you. */
  warn(race, target) {
    let near = Infinity;
    for (const s of race.shots.values()) if (s.kind === 'homer' && target && s.target === target.k) near = Math.min(near, Math.hypot(s.x - target.x, s.z - target.z));
    this.el.warn.classList.toggle('hidden', near === Infinity);
    if (near < Infinity) { this.el.warn.style.setProperty('--near', Math.max(0, 1 - near / 70).toFixed(2)); setHTML(this.el.warn, `${SUIT.S}\uFE0E`); }
    this.hunted = near;
  }

  // ---------------------------------------------------------------- the map
  drawTrack(w) {
    const c = this.el.map;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    const size = c.clientWidth || 150;
    const arena = w.kind === 'arena';
    let [x0, x1, z0, z1] = [-w.radius, w.radius, -w.radius, w.radius];
    if (!arena) { x0 = Math.min(...w.x); x1 = Math.max(...w.x); z0 = Math.min(...w.z); z1 = Math.max(...w.z); }
    const pad = 9;
    const s = (size - pad * 2) / Math.max(x1 - x0, z1 - z0);
    const tall = Math.round((z1 - z0) * s + pad * 2);
    c.width = size * dpr;
    c.height = tall * dpr;
    c.style.height = `${tall}px`;
    const at = (x, z) => [pad + (x - x0) * s + (size - pad * 2 - (x1 - x0) * s) / 2, pad + (z - z0) * s];
    this.mapAt = at;
    this.mapDpr = dpr;
    const base = document.createElement('canvas');
    base.width = c.width; base.height = c.height;
    const g = base.getContext('2d');
    g.scale(dpr, dpr);
    g.lineCap = g.lineJoin = 'round';
    if (arena) {
      g.beginPath(); g.arc(...at(0, 0), w.radius * s, 0, 7); g.fillStyle = 'rgba(20,14,14,.5)'; g.fill(); g.strokeStyle = 'rgba(255,248,235,.75)'; g.lineWidth = 2; g.stroke();
      g.beginPath(); g.arc(...at(0, 0), w.def.disc * s, 0, 7); g.lineWidth = 1; g.stroke();
      g.fillStyle = 'rgba(255,248,235,.6)';
      for (const p of w.posts) { g.beginPath(); g.arc(...at(p.x, p.z), p.r * s, 0, 7); g.fill(); }
    } else {
      const line = (color, width) => { g.strokeStyle = color; g.lineWidth = width; g.beginPath(); for (let i = 0; i <= w.n; i += 2) { const p = at(w.x[i % w.n], w.z[i % w.n]); if (i) g.lineTo(...p); else g.moveTo(...p); } g.closePath(); g.stroke(); };
      line('rgba(15,10,10,.55)', 8);
      line('rgba(255,248,235,.85)', 3.4);
      const p = w.place(0);
      const [mx, my] = at(p.x, p.z);
      g.save(); g.translate(mx, my); g.rotate(-p.h); g.fillStyle = '#cfab6c'; g.fillRect(-5, -1.300, 10, 2.600); g.restore();
    }
    this.mapBase = base;
  }

  map(race, target) {
    const c = this.el.map;
    const g = c.getContext('2d');
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, c.width, c.height);
    g.drawImage(this.mapBase, 0, 0);
    g.scale(this.mapDpr, this.mapDpr);
    for (const ch of race.chips.values()) { g.fillStyle = ch.v >= 5 ? '#ffc65c' : 'rgba(224,120,134,.9)'; const [x, y] = this.mapAt(ch.x, ch.z); g.fillRect(x - 1, y - 1, ch.v >= 5 ? 3.5 : 2, ch.v >= 5 ? 3.5 : 2); }
    for (const kart of [...race.places].reverse()) {
      if (kart === target) continue;
      const [x, y] = this.mapAt(kart.x, kart.z);
      g.beginPath(); g.arc(x, y, 3.4, 0, 7); g.fillStyle = paintOf(kart.color); g.fill(); g.strokeStyle = 'rgba(255,250,240,.8)'; g.lineWidth = 1; g.stroke();
    }
    if (target) {
      const [x, y] = this.mapAt(target.x, target.z);
      g.save(); g.translate(x, y); g.rotate(-target.h);
      g.beginPath(); g.moveTo(0, 7.5); g.lineTo(-5, -5); g.lineTo(0, -2.500); g.lineTo(5, -5); g.closePath();
      g.fillStyle = paintOf(target.color); g.fill(); g.strokeStyle = '#fffaf0'; g.lineWidth = 1.6; g.stroke();
      g.restore();
    }
  }
}

export const trackName = (id) => TRACKS[id]?.name || id;
