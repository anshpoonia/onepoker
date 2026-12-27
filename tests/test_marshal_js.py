"""What the browser works out by itself (shapes, odds, card sets, where armies can march) must match the server."""
import json
import random
import subprocess
import tempfile
import unittest
from pathlib import Path

from games.marshal import atlas, bot
from games.marshal.engine import Game, WILDS, find_sets, fixed_value, is_set, kind_of
from games.marshal.world import CONTINENTS, IDS, NEIGHBOURS, bonus, continent, name

ROOT = Path(__file__).resolve().parent.parent
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")

HARNESS = """
import * as B from %s;
const q = JSON.parse(read(%s));
print(JSON.stringify({
  world: B.IDS.map((r) => [r, B.nameOf(r), B.contOf(r), [...B.near(r)].sort()]),
  continents: Object.fromEntries(Object.entries(B.CONTINENTS).map(([k, v]) => [k, v])),
  odds: q.odds.map(([a, d]) => B.odds(a, d)),
  sets: q.hands.map((h) => [B.isSet(h.slice(0, 3)), h.length > 2 && B.isSet(h.slice(0, 3)) ? B.fixedValue(h.slice(0, 3)) : null, B.bestSet(h, () => false, B.fixedValue)]),
  reach: q.maps.map(([owner, from, linked]) => [...B.reach(from, (r) => owner[r], linked)].sort()),
  progress: q.missions.map(([m, map]) => B.missionProgress(m, 'p0', map)),
  words: q.missions.map(([m]) => B.missionText(m, (p) => `<${p}>`)),
  shapes: B.IDS.map((r) => [B.rings(r).length, B.boxOf(r).every((v) => v > 0), B.shapeOf(r).includes('NaN') || B.shapeOf(r).includes('undefined')]),
  borders: (B.borders(true).match(/M/g).length + B.borders(false).match(/M/g).length),
}));
"""


def exact(a, d):
    win = {}
    for x in range(1, a + 1):
        for y in range(d + 1):
            if y == 0 or x == 1:
                win[x, y] = float(y == 0)
            else:
                p, q = min(3, x - 1), min(2, y)
                at_stake = min(p, q)
                win[x, y] = sum(c * win[x - k, y - (at_stake - k)] for k, c in enumerate(bot._roll(p, q)))
    return win[a, d]


class Drawing(unittest.TestCase):
    def test_the_drawn_map_is_up_to_date(self):
        made = (ROOT / "public/js/marshal/map.js").read_text()
        self.assertEqual(made, atlas.source(), "run: python3 -m games.marshal.atlas")


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class BrowserMatchesServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = random.Random(3)
        cls.odds = [(a, d) for a in range(1, 25) for d in range(1, 16)] + [(80, 60), (61, 60), (200, 200), (120, 150), (250, 30), (900, 900)]
        cards = [*IDS, *WILDS]
        cls.hands = [rng.sample(cards, rng.randint(3, 7)) for _ in range(300)]
        cls.maps = []
        for _ in range(60):
            owner = {r: f"p{rng.randrange(3)}" for r in IDS}
            cls.maps.append((owner, rng.choice(IDS), rng.random() < 0.5))
        cls.games = []
        for k in range(24):
            g = Game.start(["p0", "p1", "p2", "p3"], rng=random.Random(k), setup="quick", goal="missions")
            for r in IDS:
                if rng.random() < 0.4:
                    g.owner[r] = "p0"
            cls.games.append(g)
        q = {"odds": cls.odds, "hands": [[[c, kind_of(c)] for c in h] for h in cls.hands], "maps": cls.maps,
             "missions": [(g.mission_text("p0"), g.view("p0")["map"]) for g in cls.games]}
        with tempfile.TemporaryDirectory() as tmp:
            data, main = Path(tmp, "q.json"), Path(tmp, "main.js")
            data.write_text(json.dumps(q))
            main.write_text(HARNESS % (json.dumps(str(ROOT / "public/js/marshal/board.js")), json.dumps(str(data))))
            run = subprocess.run([str(JSC), "-m", str(main)], capture_output=True, text=True, timeout=60)
        if run.returncode or not run.stdout.strip():
            raise AssertionError(run.stdout + run.stderr)
        cls.got = json.loads(run.stdout.strip().splitlines()[-1])

    def test_world(self):
        self.assertEqual(self.got["world"], [[r, name(r), continent(r), sorted(NEIGHBOURS[r])] for r in IDS])
        self.assertEqual(self.got["continents"], {c: [CONTINENTS[c][0], bonus(c)] for c in CONTINENTS})
        self.assertEqual(self.got["borders"], 51)
        self.assertTrue(all(n >= 1 and ok and not broken for n, ok, broken in self.got["shapes"]))

    def test_odds(self):
        for (a, d), p in zip(self.odds, self.got["odds"]):
            k = max(1, a / 250, d / 250)
            self.assertAlmostEqual(p, exact(round(a / k), round(d / k)), places=6, msg=f"{a} v {d}")
            if max(a, d) <= bot.CAP:
                self.assertAlmostEqual(p, bot.odds(a, d), places=6, msg=f"{a} v {d}")

    def test_sets(self):
        for h, (ok, worth, best) in zip(self.hands, self.got["sets"]):
            self.assertEqual(ok, is_set(h[:3]))
            if ok:
                self.assertEqual(worth, fixed_value(h[:3]))
            sets = find_sets(h)
            self.assertEqual(best is None, not sets)
            if best:
                self.assertTrue(is_set(best))
                self.assertEqual(fixed_value(best), max(map(fixed_value, sets)))

    def test_marching(self):
        g = self.games[0]
        for (owner, a, linked), got in zip(self.maps, self.got["reach"]):
            g.owner, g.linked = dict(owner), linked
            self.assertEqual(got, sorted(g.fortify_targets(a)))

    def test_missions(self):
        for g, bars, words in zip(self.games, self.got["progress"], self.got["words"]):
            m = g.mission_text("p0")
            self.assertTrue(words)
            self.assertNotIn("undefined", words)
            if m["kind"] == "hold" and "*" not in m["continents"] or m["kind"] == "wide":
                self.assertEqual(all(have >= need for _, have, need in bars), g.mission_done("p0"))


if __name__ == "__main__":
    unittest.main()
