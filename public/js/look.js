// How Felt looks on this device: the colour palette and whether to draw in 3D.
// The colours themselves live at the top of style.css, one block per palette.
import { storage } from './util.js';

export const LOOKS = [['burgundy', 'Burgundy'], ['moss', 'Moss'], ['taupe', 'Taupe']];

const listeners = new Set();
export function onLook(fn) { listeners.add(fn); return () => listeners.delete(fn); }
function changed() { for (const fn of [...listeners]) fn(); }

export function look() {
  const id = storage.get('felt.look', 'burgundy');
  return LOOKS.some(([k]) => k === id) ? id : 'burgundy';
}

export function setLook(id) {
  storage.set('felt.look', id);
  applyLook();
  changed();
}

export function applyLook() {
  document.documentElement.dataset.look = look();
  const meta = document.querySelector('meta[name=theme-color]');
  if (meta) meta.content = cssColor('--bg');
}

export function cssColor(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

// How much of a show to put on. "Auto" starts well and eases off if this device can't keep up.
export const GRAPHICS = [['auto', 'Auto'], ['best', 'Best'], ['light', 'Light'], ['flat', 'Flat, no 3D']];
export function graphics() {
  const g = storage.get('felt.graphics', null);
  if (GRAPHICS.some(([k]) => k === g)) return g;
  return storage.get('felt.simple', storage.get('felt.sv.simple', false)) ? 'flat' : 'auto'; // what an older version of this setting was called
}
export function setGraphics(g) { storage.set('felt.graphics', g); storage.set('felt.gfx', null); changed(); }
export function simple() { return graphics() === 'flat'; }
/** 3: everything. 2: glow but no contact shadows. 1: just the scene, drawn straight to the screen. */
export function level() {
  const g = graphics();
  if (g === 'best') return 3;
  if (g === 'light') return 1;
  return storage.get('felt.gfx', null) || (matchMedia('(pointer: coarse)').matches ? 2 : 3);
}
/** Auto only: this device was too slow for what it was given. */
export function easeOff() {
  if (graphics() !== 'auto' || level() < 2) return false;
  storage.set('felt.gfx', level() - 1);
  return true;
}

export function swatchesHTML() {
  const now = look();
  return `<div class="swatches" role="group" aria-label="Colours">${LOOKS.map(([id, name]) => `
    <button type="button" class="swatch sw-${id}${id === now ? ' on' : ''}" data-look="${id}" aria-pressed="${id === now}" title="${name}"><i></i><span>${name}</span></button>`).join('')}</div>`;
}
