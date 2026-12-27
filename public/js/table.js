// Shared table geometry: a stadium-shaped table that fits whatever space is
// left, with seats on a superellipse hugging the rail. Used by every game.
import { leanTable } from './lens.js';
import { simple } from './look.js';

export function seatPoint(k, n, scale = 1, angleOffset = 0) {
  const th = Math.PI / 2 + (2 * Math.PI * k) / n + angleOffset;
  const c = Math.cos(th);
  const s = Math.sin(th);
  const p = 2.8;
  const x = Math.sign(c) * Math.abs(c) ** (2 / p);
  const y = Math.sign(s) * Math.abs(s) ** (2 / p);
  return { x: 50 + 50 * x * scale, y: 50 + 50 * y * scale };
}

// Rotate the player list so that "me" sits at the bottom.
export function orderedPlayers(st) {
  const ps = st.players;
  const i = ps.findIndex((p) => p.id === st.me);
  return i >= 0 ? ps.slice(i).concat(ps.slice(0, i)) : ps;
}

// Size the table element to the wrap. Returns {w, h, portrait}.
export function fitTable(wrap, table, { reserve = 150, tilt = 38 } = {}) {
  const W = wrap.clientWidth;
  const H = wrap.clientHeight;
  const seatW = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--seat-w')) || 128;
  const portrait = W < H * 0.95;
  const low = !portrait && H < 340; // a phone on its side: lean less, and use the width
  if (low) tilt = Math.min(tilt, 24);
  let w;
  let h;
  if (portrait) {
    const ratio = 0.6;
    w = Math.min(W - seatW - 8, (H - reserve) * ratio);
    h = w / ratio;
  } else {
    const ratio = low ? 2.7 : simple() ? 2.0 : 1.82; // leaning back makes it look shallower
    const room = simple() ? H - reserve * (low ? 0.6 : 1) : (H - reserve * (low ? 0.56 : 0.72)) / Math.cos((tilt * Math.PI) / 180);
    w = Math.min((W - seatW - 24) * (simple() ? 1 : 0.9), room * ratio);
    h = w / ratio;
  }
  w = Math.max(w, 180);
  h = Math.max(h, 150);
  table.style.width = `${w}px`;
  table.style.height = `${h}px`;
  table.classList.toggle('portrait', portrait);
  leanTable(wrap, table, portrait ? tilt * 0.66 : tilt);
  return { w, h, portrait };
}

// The countdown ring around a seat's avatar.
const C = 2 * Math.PI * 20;
export function setRing(seatEl, deadline, started, now) {
  const circle = seatEl.querySelector('.ring circle');
  if (!circle) return;
  circle.style.strokeDasharray = `${C}`;
  if (deadline && started) {
    const total = Math.max(1, deadline - started);
    const left = Math.max(0, deadline - now);
    circle.style.strokeDashoffset = `${C * (1 - left / total)}`;
    seatEl.classList.toggle('hurry', left < 6000);
  } else {
    circle.style.strokeDashoffset = '0';
    seatEl.classList.remove('hurry');
  }
}

export const POD_HTML = `
  <div class="pod">
    <div class="avatar"><span></span><svg class="ring" viewBox="0 0 44 44"><circle cx="22" cy="22" r="20"/></svg></div>
    <div class="meta"><div class="nm"></div><div class="st"></div></div>
  </div>`;
