// Shared client bits for chip games (poker, blackjack): player rows with
// stack and net, the host's "+ Chips" form, and the final standings table.
import { $, fmt, esc } from './util.js';

const signed = (n) => `${n > 0 ? '+' : ''}${fmt(n)}`;
const tone = (n) => (n > 0 ? 'pos' : n < 0 ? 'neg' : 'zero');

export function chipNums(p) {
  return `<div>${fmt(p.stack)}</div><div class="${tone(p.net)}">${signed(p.net)}</div>`;
}

export function departedChipRow(r) {
  return { status: `cashed out ${fmt(r.final)}`, nums: `<div class="${tone(r.net)}">${signed(r.net)}</div>` };
}

export function giveActions(p, st, giveOpen) {
  if (giveOpen === p.id) {
    return { replace: `<form class="give-form" data-give="${p.id}"><input type="number" min="1" inputmode="numeric" placeholder="Chips" value="${st.room.settings.starting_stack}"><button class="btn small primary" type="submit">Add</button><button class="btn small ghost" type="button" data-act="give-cancel">✕</button></form>` };
  }
  return { html: `<button class="btn small" data-g="give" data-id="${p.id}">+ Chips</button>` };
}

export function submitGive(e, ctx) {
  const form = e.target.closest('[data-give]');
  if (!form) return false;
  e.preventDefault();
  const amount = Number($('input', form).value);
  if (!(amount > 0)) { ctx.toast('Enter a positive number of chips', 'err'); return true; }
  ctx.send({ t: 'give', target: form.dataset.give, amount: Math.round(amount) });
  ctx.setGiveOpen(null);
  return true;
}

export function standingsTable(rows, house = null) {
  const body = rows.map((r, i) => `<tr class="${i === 0 && r.net > 0 ? 'first' : ''}"><td>${i === 0 && r.net > 0 ? '🥇 ' : ''}${esc(r.name)}${r.left ? ' <small class="zero">(left)</small>' : ''}</td><td>${fmt(r.buy_in)}</td><td>${fmt(r.final)}</td><td class="${tone(r.net)}">${signed(r.net)}</td></tr>`).join('');
  const houseRow = house == null ? '' : `<tr class="house"><td>🏦 The house</td><td></td><td></td><td class="${tone(house)}">${signed(house)}</td></tr>`;
  return `<table class="standings"><thead><tr><th>Player</th><th>Bought in</th><th>Final</th><th>Net</th></tr></thead><tbody>${body}${houseRow}</tbody></table>`;
}
