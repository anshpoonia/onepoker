// Small shared helpers for the shell and every game module.

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const fmt = (n) => Number(n || 0).toLocaleString('en-US');
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

export const storage = {
  get(k, fb = null) { try { const v = localStorage.getItem(k); return v == null ? fb : JSON.parse(v); } catch { return fb; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
  sget(k) { try { const v = sessionStorage.getItem(k); return v == null ? null : JSON.parse(v); } catch { return null; } },
  sset(k, v) { try { v == null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, JSON.stringify(v)); } catch {} },
};

export function hue(str) {
  let h = 0;
  for (const ch of String(str)) h = (h * 31 + ch.codePointAt(0)) % 360;
  return h;
}

export function initials(name) {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  const s = parts.length > 1 ? parts[0][0] + parts[1][0] : String(name).slice(0, 2);
  return s.toUpperCase();
}

export function setHTML(el, html) {
  if (el && el._html !== html) { el._html = html; el.innerHTML = html; }
}

// ------------------------------------------------------------------ cards
export const SUIT = { s: '♠', h: '♥', d: '♦', c: '♣' };

export function cardHTML(code, cls = '') {
  if (!code) return `<div class="card back ${cls}"></div>`;
  const r = code[0] === 'T' ? '10' : code[0];
  const s = code[1];
  return `<div class="card ${s} ${cls}"><span class="rk">${r}</span><span class="su">${SUIT[s]}</span><span class="pip">${SUIT[s]}</span></div>`;
}

export function miniCard(code) {
  const r = code[0] === 'T' ? '10' : code[0];
  return `<span class="card mini ${code[1]}"><span class="rk">${r}${SUIT[code[1]]}</span></span>`;
}

// ------------------------------------------------------------------ dice
// Pip positions on a 3×3 grid (1 = top-left … 9 = bottom-right).
const PIPS = { 1: [5], 2: [3, 7], 3: [3, 5, 7], 4: [1, 3, 7, 9], 5: [1, 3, 5, 7, 9], 6: [1, 3, 4, 6, 7, 9] };

export function dieHTML(face, cls = '', style = '') {
  if (!face) return `<span class="die blank ${cls}"${style ? ` style="${style}"` : ''}></span>`;
  const on = new Set(PIPS[face]);
  let pips = '';
  for (let i = 1; i <= 9; i++) pips += on.has(i) ? '<i class="on"></i>' : '<i></i>';
  return `<span class="die f${face} ${cls}"${style ? ` style="${style}"` : ''} aria-label="${face}">${pips}</span>`;
}

export function miniBid(q, face) {
  return `<span class="mini-bid"><b>${q}</b>×${dieHTML(face, 'xs')}</span>`;
}
