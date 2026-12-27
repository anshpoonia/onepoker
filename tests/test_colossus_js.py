"""What the browser draws of Colossus (the map, the pictures, the pieces) must fit the server's own tables."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from games.colossus import export
from games.colossus import rules as R
from games.colossus import world as W

ROOT = Path(__file__).resolve().parent.parent
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")

HARNESS = """
import * as M from %s;
import * as A from %s;
const near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 1;
const places = JSON.parse(read(%s));
const bad = (s) => /undefined|NaN|null|\\[object/.test(s);
const crowds = [];
for (let big = 0; big <= 5; big++) for (const workers of [0, 1, 8]) for (const goods of [false, true]) {
  const s = M.standing(Array(big).fill(0), workers, goods);
  crowds.push([big, workers, s.big.length, !!s.workers, [...s.big, ...(s.workers ? [s.workers] : [])]]);
}
print(JSON.stringify({
  touching: places.map((h) => [h, places.filter((o) => o !== h && M.sideOf(h, o).length === 2).sort()]),
  streams: M.STREAMS.map((run) => run.length - 1),
  gaps: M.STREAMS.some((run) => run.some((p, i) => i && Math.abs(Math.hypot(p[0] - run[i - 1][0], p[1] - run[i - 1][1]) - M.S) > 0.01)),
  inside: places.every((h) => M.corners(M.at(h)).every(([x, y]) => x > M.BOX.x - 9 && y > M.BOX.y - 9 && x < M.BOX.x + M.BOX.w + 9 && y < M.BOX.y + M.BOX.h + 9)),
  names: M.IDS.map((h) => [h, M.kindOf(h), M.nameOf(h)]),
  steady: near([M.seeded('a1')(), 0], [M.seeded('a1')(), 0]) && M.seeded('a1')() !== M.seeded('a2')(),
  crowds,
  motifs: A.MOTIFS,
  scenes: A.MOTIFS.map((m) => { const all = Array.from({ length: 30 }, (_, i) => A.scene(m, i)); return [m, all[0].length, all.some(bad), all[7] === A.scene(m, 7)]; }),
  beasts: Object.fromEntries(places.beasts.map((p) => [p, [A.beast(p).length, bad(A.beast(p)), A.COLOUR[p]]])),
  icons: Object.entries(A.I).map(([k, v]) => [k, bad(v), v.includes('width="24"')]),
}));
"""


class Tables(unittest.TestCase):
    def test_the_browsers_tables_are_up_to_date(self):
        self.assertEqual(export.TARGET.read_text(encoding="utf-8"), export.text(), "run: python3 -m games.colossus.export")


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class Drawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            data, main = Path(tmp, "q.json"), Path(tmp, "main.js")
            data.write_text(json.dumps([*W.HEXES, *W.HOMES]))
            js = HARNESS.replace("places.beasts", json.dumps(list(R.PEOPLES)))
            main.write_text(js % (json.dumps(str(ROOT / "public/js/colossus/map.js")), json.dumps(str(ROOT / "public/js/colossus/art.js")),
                                  json.dumps(str(data))))
            run = subprocess.run([str(JSC), "-m", str(main)], capture_output=True, text=True, timeout=60)
        if run.returncode or not run.stdout.strip():
            raise AssertionError(run.stdout + run.stderr)
        cls.got = json.loads(run.stdout.strip().splitlines()[-1])

    def test_territories_touch_where_the_server_says(self):
        for h, touching in self.got["touching"]:
            on_map = [o for o in touching if o in W.HEXES]
            if h in W.HEXES:
                self.assertEqual(on_map, sorted(o for o in W.NEXT[h] if o in W.HEXES), h)
                self.assertEqual([h, W.HEXES[h], W.NAMES[h]], next(n for n in self.got["names"] if n[0] == h))
            else:
                self.assertTrue(set(W.DOORS[h]) <= set(on_map), h)  # a home is drawn against its own doors
        self.assertTrue(self.got["inside"])
        self.assertTrue(self.got["steady"])

    def test_every_river_is_drawn_once_and_unbroken(self):
        self.assertEqual(sum(self.got["streams"]), len(W.RIVERS))
        self.assertFalse(self.got["gaps"])

    def test_there_is_a_picture_for_everything(self):
        self.assertEqual({e[1] for e in R.ENCOUNTERS.values()} - set(self.got["motifs"]), set())
        for motif, size, broken, steady in self.got["scenes"]:
            self.assertTrue(size > 300 and not broken and steady, motif)
        for people, (size, broken, colour) in self.got["beasts"].items():
            self.assertTrue(size > 200 and not broken and colour, people)
        self.assertEqual(len({c for _, _, c in self.got["beasts"].values()}), len(R.PEOPLES))
        icons = {k for k, _, _ in self.got["icons"]}
        self.assertTrue({*R.GOODS, *R.TOPS, *R.BOTTOMS, *R.BUILDINGS, *R.GIFTS, "workers", "any", "star", "cog", "leader"} <= icons)
        for name, broken, sized in self.got["icons"]:
            self.assertFalse(broken, name)
            # without a size of its own, an icon inside another drawing fills the whole map
            self.assertTrue(sized, name)

    def test_a_crowd_stays_on_its_territory(self):
        for big, workers, drawn, crowd, spots in self.got["crowds"]:
            self.assertEqual((drawn, crowd), (big, workers > 0))
            for x, y in spots:
                self.assertTrue(abs(x) <= 48 and abs(y) <= 30, (big, workers, x, y))
            self.assertEqual(len({(round(x), round(y)) for x, y in spots}), len(spots), "two pieces on one spot")


if __name__ == "__main__":
    unittest.main()
