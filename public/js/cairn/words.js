// What the things in Cairn do, as little pictures for the cards and as sentences for people.
// Both are made from the same steps the server follows, so a card can't promise one thing and do another.
import { CAMPS, CARDS, CREW, PLURAL, RELICS, STARTERS, SYMBOLS, TILES, WARDENS } from './data.js';
import { I } from './art.js';

export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const good = (k, n) => `${n} ${n === 1 ? k : PLURAL[k]}`;
export const list = (xs, and = 'and') => (xs.length > 1 ? `${xs.slice(0, -1).join(', ')} ${and} ${xs[xs.length - 1]}` : xs[0] || '');
export const goods = (d) => list(Object.entries(d).filter(([, n]) => n).map(([k, n]) => good(k, n))) || 'nothing';
export const travel = (s) => list([...new Set(s)].map((k) => { const n = s.split(k).length - 1; return n > 1 ? (k === 'f' ? `${n} pairs of boots` : `${n} ${SYMBOLS[k]}s`) : k === 'f' ? 'boots' : `a ${SYMBOLS[k]}`; }));

const num = (n) => (n > 1 ? `<b>${n}</b>` : '');
/** {"coin": 2} as icons, with a number when there's more than one. */
export const bag = (d, short = {}) => Object.entries(d).filter(([, n]) => n).map(([k, n]) => `<span class="g${short[k] ? ' no' : ''}">${num(n)}${I[k]}</span>`).join('');
/** Travel symbols, one icon each. */
export const signs = (s) => [...s].map((k) => `<i class="tr ${k}">${I[k]}</i>`).join('');
const less = (n) => (n >= 9 ? '' : `<b>−${n}</b>`);

export function glyph(st) {
  const [op, a, b, z] = st;
  switch (op) {
    case 'gain': return bag(a);
    case 'draw': return `<span class="g">${num(a)}${I.card}</span>`;
    case 'chill': return `<span class="g bad">${num(a)}${I.chill}</span>`;
    case 'banish': return `<span class="g">${num(a)}${b === 'chill' ? I.chill : ''}${I.banish}</span>`;
    case 'trade': return `<span class="g">${bag(a)}<em>→</em>${bag(b)}</span>`;
    case 'either': return `${glyphs(a)}<em>or</em>${glyphs(b)}`;
    case 'trek': return `<span class="g">${I.scout}${signs(a)}${b ? `${less(b)}${I.league}` : ''}</span>`;
    case 'again': return `<span class="g">${I.again}${a === 'camp' ? I.sun : I.scout}</span>`;
    case 'home': return `<span class="g">${I.home}</span>`;
    case 'settle': return `<span class="g">${I.warden}${less(a)}</span>`;
    case 'buy': return `<span class="g">${I[a]}${less(b)}</span>`;
    case 'study': return `<span class="g">${a === 'any' ? I.lamp + I.log : I[a]}${less(b)}</span>`;
    case 'ready': return `<span class="g">${a > 1 ? '' : ''}${I.ready}</span>`;
    case 'recruit': return `<span class="g">${I.recruit}</span>`;
    case 'train': return `<span class="g">${I.train}</span>`;
    case 'cycle': return `<span class="g">${num(a)}${I.cycle}</span>`;
    case 'borrow': return `<span class="g">${I.borrow}</span>`;
    case 'credit': return `<span class="g free">${signs(a)}</span>`;
    case 'perk': return `<span class="g">${a === 'settle' ? I.warden : a === 'study' ? I.lamp : I[a]}${less(b)}</span>`;
    case 'per': return `<span class="g">${bag(b)}<em>each</em>${I[a]}</span>`;
    case 'extra': return `<span class="g">${I.extra}</span>`;
    default: return '';
  }
}
export const glyphs = (steps) => steps.map(glyph).join('');

export function tell(st) {
  const [op, a, b, z] = st;
  const off = (n) => (n ? ` for ${n} less` : '');
  switch (op) {
    case 'gain': return `take ${goods(a)}`;
    case 'draw': return `draw ${plural(a, 'card')}`;
    case 'chill': return `catch ${plural(a, 'chill')}`;
    case 'banish': return b === 'chill' ? 'get rid of a chill for good' : `get rid of ${a > 1 ? `up to ${a} cards` : 'a card'} for good, from your hand or the ones you've used today`;
    case 'trade': return `you may swap ${goods(a)} for ${goods(b)}`;
    case 'either': return `either ${sentence(a)}, or ${sentence(b)}`;
    case 'trek': return `send a scout out with ${travel(a)} already paid${b ? `, and ${good('league', b)} less if it's a find` : ''}`;
    case 'again': return a === 'camp' ? 'use any camp as if you had a scout there' : 'use a place where one of your scouts stands once more';
    case 'home': return 'bring a scout home. They can go out again today, and won\'t catch a chill';
    case 'settle': return `settle a warden beside one of your scouts${off(a)}`;
    case 'buy': return `buy ${a === 'gear' ? 'gear' : 'a relic'}${off(b)}`;
    case 'study': return `carry your ${a === 'any' ? 'lamp or log' : a} a step down the stair${off(b)}`;
    case 'ready': return a > 1 ? 'wake all your crew' : 'wake one of your crew who has already worked today';
    case 'recruit': return 'take on one of the crew';
    case 'train': return 'make one of your crew an old hand, and wake them';
    case 'cycle': return `put a card down and draw ${a === 1 ? 'another' : a}`;
    case 'borrow': return 'use the effect of any gear card on the wagon';
    case 'credit': return `${travel(a)} to travel with, this turn`;
    case 'perk': return `${a === 'settle' ? 'settling a warden' : a === 'study' ? 'a step on the stair' : a === 'gear' ? 'gear' : 'a relic'} costs ${b} less this turn`;
    case 'per': return `take ${goods(b)} for each ${a === 'mask' ? 'mask you own' : a === 'warden' ? 'warden you\'ve settled' : 'chill in your hand or used today'} (at most ${z})`;
    case 'extra': return 'take one more action this turn';
    default: return '';
  }
}
export const sentence = (steps) => steps.map(tell).join('. Then ').replace(/\. Then (take|draw)/g, ', and $1');
export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
export const say = (steps) => (steps.length ? `${cap(sentence(steps))}.` : '');

export const cardName = (k) => CARDS[k]?.[0] || '?';
export const kindOf = (k) => (k === 'chill' ? 'chill' : k in RELICS ? 'relic' : k in CARDS && !(k in STARTERS) ? 'gear' : 'start');
export const siteName = (id, m) => (CAMPS[id] ? CAMPS[id][0] : TILES[m?.spots[id]?.tile]?.[0]) || (id[0] === 'd' ? 'Somewhere in the gorge' : 'An unfound ledge');
export const crewName = (k) => CREW[k][0].split(',')[0].replace('Dr. ', 'Dr ');
export const wardenName = (k) => WARDENS[k][0];
