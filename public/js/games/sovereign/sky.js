// The sky, worked out in the browser: where every world will be, what lines
// up, what's linked and what a plan would do. Mirrors games/sovereign/sky.py
// and the matching parts of engine.py so nothing here needs the server;
// tests/test_sovereign_js.py checks the two against each other.

export const tri = (n) => (n * (n + 1)) / 2;
const mod = (a, n) => ((a % n) + n) % n;

/** Turn the server's compact match view into something pleasant to work with. */
export function read(m, rules) {
  const worlds = m.worlds.map(([id, name, kind, orbit, mark, owner, ships, structure]) => ({ id, name, kind, orbit, mark, owner, ships, structure }));
  return {
    m, rules, worlds, spokes: m.spokes, turned: m.turned, burned: m.burned, rounds: m.rounds, swallow: m.swallow,
    houses: m.houses, me: m.me,
    next: m.phase === 'plan' ? m.round_no : m.round_no + 1, // the round whose sky comes next
  };
}

export function markAt(G, w, ahead = 0, shift = null) {
  return mod(w.mark + G.turned[w.orbit] + G.rules.drift[w.orbit] * ahead + (shift ? shift[w.orbit] : 0), G.spokes);
}

export function gap(a, b, spokes) {
  const d = mod(a - b, spokes);
  return Math.min(d, spokes - d);
}

/** Orbits already swallowed when round `t` is scored. */
export const burnedAt = (G, t) => Math.max(G.burned, G.swallow.filter((r) => r < t).length);

/** Conjunctions `ahead` rounds from now (1 = the end of this round), inner world first. */
export function linesAt(G, ahead, shift = null) {
  const t = G.next + ahead - 1;
  if (t > G.rounds) return [];
  const burned = burnedAt(G, t);
  const by = new Map();
  for (const w of G.worlds) {
    if (w.orbit < burned) continue;
    const k = markAt(G, w, ahead, shift);
    if (!by.has(k)) by.set(k, []);
    by.get(k).push(w);
  }
  return [...by.entries()].filter(([, ws]) => ws.length >= G.rules.line).sort((a, b) => a[0] - b[0])
    .map(([mark, ws]) => ({ mark, worlds: ws.sort((a, b) => a.orbit - b.orbit).map((w) => w.id) }));
}

/** Map of world id -> Set of ids this House's fleets can reach right now. */
export function linksFor(G, seat) {
  const reach = G.houses[seat]?.house === 'thessal' ? 2 : 1;
  const alive = G.worlds.filter((w) => w.orbit >= G.burned);
  const out = new Map(alive.map((w) => [w.id, new Set()]));
  const join = (a, b) => { out.get(a).add(b); out.get(b).add(a); };
  for (let o = G.burned; o < G.rules.orbits; o++) {
    const ring = alive.filter((w) => w.orbit === o).sort((a, b) => markAt(G, a) - markAt(G, b));
    ring.forEach((w, i) => {
      const n = ring[(i + 1) % ring.length];
      if (n !== w) join(w.id, n.id);
      for (const v of alive) if (v.orbit === o + 1 && gap(markAt(G, w), markAt(G, v), G.spokes) <= reach) join(w.id, v.id);
    });
  }
  const mine = alive.filter((w) => w.owner === seat);
  for (const g of mine) if (g.structure === 'gate') for (const w of mine) if (w !== g) join(g.id, w.id);
  return out;
}

/** Strength a world defends with on top of its ships. */
export function guard(G, w) {
  if (w.owner == null) return 0;
  const r = G.rules;
  return r.militia + (w.structure === 'bastion' ? r.bastion : 0) + (w.kind === 'throne' ? r.throne_militia : 0)
    + (G.houses[w.owner].house === 'ismere' ? 1 : 0);
}

export const scarcest = (stock, order) => order.reduce((a, b) => (stock[b] < stock[a] ? b : a));

/** [resource, amount] one harvest of a world pays. */
export function yieldOf(G, w, stock) {
  return [w.kind === 'throne' ? scarcest(stock, G.rules.resources) : w.kind, w.orbit === G.burned ? 2 : 1];
}

export const reach = {
  harvest: (G, h) => h.charge.harvest + G.rules.harvest_extra,
  forge: (G, h) => h.charge.forge + G.rules.forge_extra,
  sail: (G, h) => h.charge.sail + (h.house === 'thessal' ? 1 : 0),
  raise: (G, h) => (h.charge.raise >= G.rules.double_at ? 2 : 1),
  turn: (G, h) => (h.charge.turn >= G.rules.double_at ? 2 : 1),
};

export const structureCost = (G, h, kind) => (kind === 'lens' && h.house === 'halcyon' ? { ice: 1 } : G.rules.structures[kind].cost);

/** What a House can spend this round: its stock, siphons and its own harvest. */
export function income(G, seat, harvest = null) {
  const cap = G.rules.stock_cap;
  const have = { ...G.houses[seat].stock };
  const add = (r, n) => { have[r] = Math.min(cap, have[r] + n); };
  for (const w of G.worlds) if (w.owner === seat && w.orbit >= G.burned && w.structure === 'siphon') add(yieldOf(G, w, have)[0], 1);
  if (harvest?.length) {
    for (const id of harvest) { const [r, n] = yieldOf(G, G.worlds[id], have); add(r, n); }
    if (G.houses[seat].house === 'orsa') for (let i = 0; i < G.rules.broker_bonus; i++) add(scarcest(have, G.rules.resources), 1);
  }
  return have;
}

export function costOf(G, seat, orders) {
  const h = G.houses[seat];
  const out = Object.fromEntries(G.rules.resources.map((r) => [r, 0]));
  const add = (cost, k = 1) => { for (const [r, n] of Object.entries(cost)) out[r] += n * k; };
  for (const c of orders) {
    if (c.c === 'forge') add(G.rules.ship_cost, c.ships.reduce((s, [, n]) => s + n, 0));
    if (c.c === 'raise') for (const [, kind] of c.builds) add(structureCost(G, h, kind));
    if (c.c === 'turn' && h.house !== 'vael') add(G.rules.turn_cost, c.orbits.length);
  }
  return out;
}

export function strength(worlds, line, seat) {
  return line.reduce((s, id) => s + (worlds[id].owner === seat ? 1 + (worlds[id].structure === 'lens' ? 1 : 0) : 0), 0);
}

/** Points every House would score from the sky `ahead` rounds away if nothing changed hands. */
export function pointsAt(G, ahead, { shift = null, worlds = G.worlds } = {}) {
  const mult = G.next + ahead - 1 === G.rounds ? G.rules.final_mult : 1;
  const total = G.houses.map(() => 0);
  const lines = linesAt(G, ahead, shift).map((l) => {
    const pts = G.houses.map((h) => tri(strength(worlds, l.worlds, h.seat)) * mult);
    pts.forEach((p, s) => { total[s] += p; });
    return { ...l, points: pts };
  });
  return { lines, total };
}

/** The table as it would stand if this plan went through and nobody else moved. */
export function rehearse(G, seat, orders) {
  const worlds = G.worlds.map((w) => ({ ...w }));
  const shift = G.rules.drift.map(() => 0);
  const by = Object.fromEntries(orders.map((c) => [c.c, c]));
  for (const [id, n] of by.forge?.ships || []) worlds[id].ships += n;
  for (const [id, kind] of by.raise?.builds || []) worlds[id].structure = kind;
  const land = new Map();
  for (const [a, b, n] of by.sail?.moves || []) { worlds[a].ships -= n; land.set(b, (land.get(b) || 0) + n); }
  for (const [id, n] of land) {
    const w = worlds[id];
    if (w.owner === seat) { w.ships += n; continue; }
    const known = Math.max(0, w.ships);
    const wall = w.owner == null ? 0 : known + guard(G, w);
    const mine = n + (w.owner != null && G.houses[seat].house === 'korrin' ? 1 : 0);
    if (mine > wall) { w.owner = seat; w.ships = Math.max(0, n - Math.max(0, wall - (mine - n))); }
  }
  for (const [o, way] of by.turn?.orbits || []) shift[o] = way;
  return { worlds, shift };
}
