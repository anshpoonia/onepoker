// Shared table geometry: a stadium-shaped table that fits whatever space is
// left, with seats on a superellipse hugging the rail. Used by every game.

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
// `reserve`: how much height the seats need above and below the table, `side`: how much width beside it. `ratio`: how long it may be for its height.
export function fitTable(wrap, table, { reserve = 150, ratio = 2, side = null } = {}) {
  const W = wrap.clientWidth;
  const H = wrap.clientHeight;
  const seatW = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--seat-w')) || 128;
  const portrait = W < H * 0.95;
  const low = !portrait && H < 340; // a phone on its side: use the width
  let w;
  let h;
  if (portrait) {
    w = Math.min(W - seatW - 8, (H - reserve) * 0.6);
    h = Math.min(w / 0.6, H - reserve);
  } else {
    h = Math.max(140, H - reserve * (low ? 0.8 : 1));
    w = Math.min(W - (side ?? seatW + 24), h * (low ? 3.4 : ratio));
    h = Math.min(h, w / 1.75);
  }
  w = Math.max(w, 180);
  h = Math.max(h, 140);
  table.style.width = `${Math.round(w)}px`;
  table.style.height = `${Math.round(h)}px`;
  table.classList.toggle('portrait', portrait);
  table.classList.toggle('low', low);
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
