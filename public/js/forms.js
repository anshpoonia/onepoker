// Settings forms generated from each game's field list, used both on the
// home page (create a room) and in the host panel (change settings live).
import { esc } from './util.js';

// field: {key, label, type: 'number'|'select'|'check'|'text', def, min, max, options: [[value, label]],
//         more: bool (tucked under "More options" on the home page), short: label in host panel,
//         hostOnly / createOnly}
export function fieldsHTML(fields, values = {}, { mode = 'create' } = {}) {
  const shown = fields.filter((f) => (mode === 'create' ? !f.hostOnly : !f.createOnly));
  const main = shown.filter((f) => mode !== 'create' || !f.more);
  const more = mode === 'create' ? shown.filter((f) => f.more) : [];
  const block = (list) => {
    let html = '';
    let pair = [];
    const flush = () => {
      if (pair.length) html += pair.length === 2 ? `<div class="row2">${pair.join('')}</div>` : pair[0];
      pair = [];
    };
    for (const f of list) {
      if (f.type === 'check' || f.type === 'text') { flush(); html += fieldHTML(f, values, mode); continue; }
      pair.push(fieldHTML(f, values, mode));
      if (pair.length === 2) flush();
    }
    flush();
    return html;
  };
  let html = block(main);
  if (more.length) html += `<details class="more"><summary>More options</summary>${block(more)}</details>`;
  return html;
}

function fieldHTML(f, values, mode) {
  const v = values[f.key] ?? f.def;
  const label = mode === 'create' ? f.label : (f.short || f.label);
  if (f.type === 'check') {
    return `<label class="check"><input name="${f.key}" type="checkbox" ${v ? 'checked' : ''}><span>${esc(label)}</span></label>`;
  }
  if (f.type === 'text') {
    return `<label class="field wide"><span>${esc(label)}</span><textarea name="${f.key}" rows="${f.rows || 3}" maxlength="${f.max || 2000}" placeholder="${esc(f.placeholder || '')}">${esc(v)}</textarea>${f.help ? `<small class="field-help">${esc(f.help)}</small>` : ''}</label>`;
  }
  if (f.type === 'select') {
    const opts = f.options.map(([val, text]) => `<option value="${val}" ${String(val) === String(v) ? 'selected' : ''}>${esc(text)}</option>`).join('');
    return `<label class="field"><span>${esc(label)}</span><select name="${f.key}">${opts}</select></label>`;
  }
  const attrs = [`min="${f.min ?? 0}"`, f.max != null ? `max="${f.max}"` : ''].join(' ');
  return `<label class="field"><span>${esc(label)}</span><input name="${f.key}" type="number" inputmode="numeric" ${attrs} value="${esc(v)}" required></label>`;
}

export function readFields(form, fields) {
  const out = {};
  for (const f of fields) {
    const el = form.elements[f.key];
    if (!el) continue;
    out[f.key] = f.type === 'check' ? el.checked : f.type === 'text' ? el.value : Number(el.value || 0);
  }
  return out;
}

export function writeFields(form, fields, values) {
  for (const f of fields) {
    const el = form.elements[f.key];
    if (!el || !(f.key in values)) continue;
    if (f.type === 'check') el.checked = !!values[f.key];
    else el.value = String(values[f.key]);
  }
}
