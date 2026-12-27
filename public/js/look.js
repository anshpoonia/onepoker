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
  if (id === look() || !LOOKS.some(([k]) => k === id)) return; // nothing to change, so nothing is drawn again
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

// In 3D, or flat for a device that can't do it (or somebody who'd rather not).
export function simple() { return storage.get('felt.flat', storage.get('felt.graphics', null) === 'flat' || storage.get('felt.simple', false)); }
export function setSimple(on) { if (!!on === simple()) return; storage.set('felt.flat', !!on); changed(); }

export function swatchesHTML() {
  const now = look();
  return `<div class="swatches" role="group" aria-label="Colours">${LOOKS.map(([id, name]) => `
    <button type="button" class="swatch sw-${id}${id === now ? ' on' : ''}" data-look="${id}" aria-pressed="${id === now}" title="${name}"><i></i><span>${name}</span></button>`).join('')}</div>`;
}
