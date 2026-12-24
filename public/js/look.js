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

// Simple graphics: no 3D, for old phones or to save battery.
export function simple() { return !!storage.get('felt.simple', storage.get('felt.sv.simple', false)); }
export function setSimple(on) { storage.set('felt.simple', !!on); changed(); }

export function swatchesHTML() {
  const now = look();
  return `<div class="swatches" role="group" aria-label="Colours">${LOOKS.map(([id, name]) => `
    <button type="button" class="swatch sw-${id}${id === now ? ' on' : ''}" data-look="${id}" aria-pressed="${id === now}" title="${name}"><i></i><span>${name}</span></button>`).join('')}</div>`;
}
