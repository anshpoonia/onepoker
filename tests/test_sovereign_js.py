"""The browser works out the future sky by itself, so its rules must match the server's exactly.

Runs public/js/games/sovereign/sky.js on random games in the JavaScript engine
that ships with macOS, and compares every answer with Python's. Skipped on
machines without it.
"""
import json
import random
import subprocess
import tempfile
import unittest
from pathlib import Path

from games.sovereign import ai, sky
from games.sovereign.engine import Game
from games.sovereign.rules import COMMANDS, HOUSE_IDS, ORBITS, client_rules

JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")
SKY_JS = Path(__file__).resolve().parent.parent / "public/js/games/sovereign/sky.js"

HARNESS = """
import * as S from %s;
const cases = JSON.parse(read(%s)), rules = JSON.parse(read(%s));
print(JSON.stringify(cases.map(({ view, seat, shift, orders }) => {
  const G = S.read(view, rules), h = G.houses[seat];
  const links = S.linksFor(G, seat), reaped = orders.find((c) => c.c === 'harvest')?.worlds;
  const alone = S.rehearse(G, seat, orders);
  return {
    lines: [1, 2, 5].map((k) => S.linesAt(G, k, shift).map((l) => l.worlds)),
    points: [1, 3].map((k) => S.pointsAt(G, k, { shift }).total),
    links: Object.fromEntries([...links].map(([k, v]) => [k, [...v].sort((a, b) => a - b)])),
    guards: G.worlds.map((w) => S.guard(G, w)),
    income: S.income(G, seat, reaped),
    cost: S.costOf(G, seat, orders),
    reach: Object.fromEntries(Object.entries(S.reach).map(([k, f]) => [k, f(G, h)])),
    after: alone.worlds.map((w) => [w.owner, w.ships, w.structure]),
    scored: S.pointsAt(G, 1, { shift: alone.shift, worlds: alone.worlds }).total,
  };
})));
"""


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class BrowserSkyMatchesServer(unittest.TestCase):
    def cases(self):
        rng = random.Random(11)
        for k in range(36):
            n = 2 + k % 5
            rounds = (8, 12, 16)[k % 3]
            g = Game.start([{"pid": f"p{i}", "name": f"P{i}", "house": h, "ai": True, "level": 0}
                            for i, h in enumerate(rng.sample(HOUSE_IDS, n))], rng=rng, rounds=rounds)
            for _ in range(rng.randrange(2 * rounds - 1)):
                g.resolve(rng)
            if g.phase == "over":
                continue
            yield g, rng.randrange(n), rng

    def test_every_answer_matches(self):
        cases, want = [], []
        for g, seat, rng in self.cases():
            shift = [rng.choice((-1, 0, 1)) for _ in range(ORBITS)]
            moved = [t + s for t, s in zip(g.turned, shift)]
            nxt = g.round_no if g.phase == "plan" else g.round_no + 1
            lines = {k: sky.lines(g.worlds, moved, g.spokes, max(g.burned, sky.burned_by(g.rounds, nxt + k - 2)), k)
                     if nxt + k - 1 <= g.rounds else [] for k in (1, 2, 3, 5)}
            orders = ai.plan(g, seat, rng) if g.phase == "plan" else []
            totals = []
            for k in (1, 3):
                mult = 2 if nxt + k - 1 == g.rounds else 1
                t = [0] * len(g.houses)
                for ln in lines[k]:
                    for s, p in g.line_points(ln, mult).items():
                        t[s] += p
                totals.append(t)
            spend = g.check_plan(seat, orders)
            alone = g.rehearse({s: orders if s == seat else [] for s in range(len(g.houses))}) if orders else None
            view = json.loads(json.dumps(g.view(g.houses[seat]["pid"])))
            hidden = any(w[6] == -1 for w in view["worlds"])
            cases.append({"view": view, "seat": seat, "shift": shift, "orders": orders})
            links = g.links_for(seat)
            want.append({
                "lines": [lines[k] for k in (1, 2, 5)], "points": totals,
                "links": {str(k): sorted(v) for k, v in links.items()},
                "guards": [g.guard(w) for w in g.worlds], "income": g.income(seat, orders), "cost": spend,
                "reach": {"harvest": g.harvest_reach(seat), "forge": g.houses[seat]["charge"]["forge"] + 1,
                          "sail": g.sail_reach(seat), "raise": 2 if g.houses[seat]["charge"]["raise"] >= 3 else 1,
                          "turn": g.turn_reach(seat)},
                "alone": alone, "hidden": hidden, "before": g,
            })
        with tempfile.TemporaryDirectory() as d:
            paths = {k: Path(d) / k for k in ("cases.json", "rules.json", "run.mjs")}
            paths["cases.json"].write_text(json.dumps(cases))
            paths["rules.json"].write_text(json.dumps(client_rules()))
            paths["run.mjs"].write_text(HARNESS % (json.dumps(str(SKY_JS)), json.dumps(str(paths["cases.json"])),
                                                   json.dumps(str(paths["rules.json"]))))
            run = subprocess.run([str(JSC), "-m", str(paths["run.mjs"])], capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout[:500])
        got = json.loads(run.stdout)
        self.assertGreater(len(got), 25)
        for i, (g, w) in enumerate(zip(got, want)):
            for key in ("lines", "points", "links", "guards", "income", "cost", "reach"):
                with self.subTest(case=i, what=key):
                    self.assertEqual(g[key], w[key])
            if w["alone"] is None or w["hidden"]:
                continue
            with self.subTest(case=i, what="rehearsal"):  # the preview of my own plan, if nobody else moves
                burned = w["before"].burned
                after = [[x["owner"], x["ships"], x["structure"]] for x in w["alone"].worlds]
                same = [k for k, x in enumerate(w["alone"].worlds) if x["orbit"] >= w["alone"].burned >= burned]
                if w["alone"].burned == burned:
                    self.assertEqual([g["after"][k] for k in same], [after[k] for k in same])
        self.assertEqual(sorted(COMMANDS), sorted(got[0]["reach"]))
