"""What the browser shows of Cairn (the city, the stair, the cards, the words) must fit the server's own tables."""
import itertools
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from games.cairn import export
from games.cairn import rules as R
from games.cairn import world as W
from games.cairn.engine import hire, short

ROOT = Path(__file__).resolve().parent.parent
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")

HARNESS = """
import * as M from %(js)s/cairn/map.js';
import * as A from %(js)s/cairn/art.js';
import * as T from %(js)s/cairn/words.js';
const q = JSON.parse(read(%(data)s));
const bad = (s) => /undefined|NaN|null|\\[object/.test(s);
const plain = (h) => h.replace(/<[^>]*>/g, '');
print(JSON.stringify({
  short: q.travel.map(([n, h]) => M.short(n, h)), hire: q.travel.map(([n]) => M.hire(n)),
  spots: M.SPOT, box: M.BOX, levels: M.SITES.map((s) => [s, M.levelOf(s)]), mist: M.MIST, well: M.WELL,
  stairs: Object.fromEntries(q.stairs.map((s) => [s, [M.landings(s), M.waysOf(s)]])),
  steady: M.seeded('a')() === M.seeded('a')() && M.seeded('a')() !== M.seeded('b')(),
  cards: q.cards.map((c) => [c, A.DRAWN.includes(c), bad(A.picture(c, T.kindOf(c))), T.kindOf(c)]),
  wardens: q.wardens.map((c) => [c, A.WARDEN_ART.includes(c) && !bad(A.beast(c)) && !bad(A.beastOnly(c))]),
  crew: q.crew.map((c) => [c, A.FACE_ART.includes(c) && !bad(A.face(c)), T.crewName(c)]),
  buildings: q.buildings.map((c) => [c, A.BUILDINGS.includes(c) && !bad(A.building(c))]),
  banners: q.banners.map((b) => [A.COLOUR[b], A.INK[b]]), panes: q.panes.map((k) => !bad(A.paneIcon(k))),
  icons: Object.entries(A.I).map(([k, v]) => [k, bad(v), v.includes('width="24"')]),
  effects: q.effects.map(([where, steps]) => [where, T.say(steps), T.glyphs(steps), bad(T.say(steps)) || bad(T.glyphs(steps))]),
  travelling: ['f', 'ff', 'r', 'rr', 'rb', 'B', 'bf'].map(T.travel),
}));
"""


class Tables(unittest.TestCase):
    def test_the_browsers_tables_are_up_to_date(self):
        self.assertEqual(export.TARGET.read_text(encoding="utf-8"), export.text(), "run: python3 -m games.cairn.export")


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class Drawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.travel = [("".join(n), "".join(h)) for k in range(3) for n in itertools.combinations_with_replacement("frbB", k)
                      for j in range(4) for h in itertools.combinations_with_replacement("frbB", j)]
        cls.effects = [[w, s] for w, s in R.every_effect()]
        query = {"travel": cls.travel, "stairs": list(W.STAIRS), "cards": list(R.CARDS), "wardens": list(R.WARDENS), "crew": list(R.CREW), "banners": list(R.BANNERS), "panes": list(W.PANES),
                 "buildings": [*W.CAMPS, *W.LEDGE_TILES, *W.GORGE_TILES, "?"], "effects": cls.effects}
        with tempfile.TemporaryDirectory() as tmp:
            data, main = Path(tmp, "q.json"), Path(tmp, "main.js")
            data.write_text(json.dumps(query))
            main.write_text(HARNESS.replace("%(js)s", "'" + str(ROOT / "public/js")).replace("%(data)s", json.dumps(str(data))).replace("\\\\", "\\"))
            run = subprocess.run([str(JSC), "-m", str(main)], capture_output=True, text=True, timeout=60)
        if run.returncode or not run.stdout.strip():
            raise AssertionError(run.stdout + run.stderr)
        cls.got = json.loads(run.stdout.strip().splitlines()[-1])

    def test_travel_sums_match_the_servers(self):
        for (need, have), left, cost in zip(self.travel, self.got["short"], self.got["hire"], strict=True):
            self.assertEqual((left, cost), (short(need, have), hire(need)), (need, have))
        self.assertEqual(self.got["travelling"], ["boots", "2 pairs of boots", "a rope", "2 ropes", "a rope and a mule", "a balloon", "a mule and boots"])

    def test_every_place_has_room_of_its_own(self):
        spots, box = self.got["spots"], self.got["box"]
        self.assertEqual(set(spots), set(W.SITES))
        for h, (x, y) in spots.items():
            half = 84 if h in W.GORGE else 67
            self.assertTrue(x - half >= -2 and x + half <= box["w"] + 2 and y - 88 >= 0 and y + 78 <= box["h"] + 2, h)
            for k, (u, v) in spots.items():
                if k != h:
                    self.assertTrue(abs(x - u) >= 134 or abs(y - v) >= 160, (h, k))
        self.assertEqual({h: z for h, z in self.got["levels"]}, {h: 84 if h in W.CAMPS else 0 if h in W.GORGE else 42 for h in W.SITES})
        self.assertEqual((len(self.got["mist"]), self.got["mist"]), (W.DAYS, sorted(self.got["mist"], reverse=True)))
        self.assertTrue(self.got["steady"])

    def test_the_stairs(self):
        for k, (land, ways) in self.got["stairs"].items():
            want = {(a, b) for a in W.STAIRS[k]["ways"] for b in W.ways(k, a)}
            self.assertEqual({tuple(w) for w in ways}, want)
            self.assertEqual(set(land), {"", *W.STAIRS[k]["landings"]})
            for a, b in want:
                self.assertLess(land[a][1], land[b][1])  # always further down
            spots = [tuple(p) for p in land.values()]
            self.assertTrue(all(abs(x - u) >= 60 or abs(y - v) >= 45 for (x, y), (u, v) in itertools.combinations(spots, 2)))
            self.assertTrue(all(90 <= x <= self.got["well"]["w"] - 90 for x, _ in spots))

    def test_there_is_a_picture_for_everything(self):
        for c, drawn, broken, kind in self.got["cards"]:
            self.assertTrue(drawn and not broken, c)
            self.assertEqual(kind, "chill" if c == "chill" else "gear" if c in R.GEAR else "relic" if c in R.RELICS else "start")
        for what in ("wardens", "crew", "buildings"):
            for row in self.got[what]:
                self.assertTrue(row[1], (what, row))
        self.assertEqual(len({c for c, _ in self.got["banners"]}), len(R.BANNERS))
        self.assertTrue(all(self.got["panes"]))
        icons = {k for k, _, _ in self.got["icons"]}
        self.assertTrue({*R.GOODS, *W.SYMBOLS} <= icons)
        for k, broken, sized in self.got["icons"]:
            self.assertTrue(sized and not broken, k)

    def test_every_effect_is_described(self):
        said = {}
        for (where, steps), (w, text, pictures, broken) in zip(self.effects, self.got["effects"], strict=True):
            self.assertEqual(where, w)
            self.assertFalse(broken, (where, text))
            self.assertEqual(bool(steps), bool(text and pictures), where)
            for s in steps:
                if s[0] == "gain":
                    for k, n in s[1].items():
                        self.assertRegex(text.lower(), rf"{n} {k}", where)
            said.setdefault(text, set()).add(json.dumps(steps))
        self.assertTrue(all(len(v) == 1 for k, v in said.items() if k), "two different effects read the same")

    def test_the_3d_city_has_everything_too(self):
        src = (ROOT / "public/js/three/cairn.js").read_text()
        places = src[src.index("const PLACES = {"):src.index("function lost(")]
        wardens = src[src.index("const WARDENS = {"):src.index("function scout(")]
        for k in (*W.CAMPS, *W.LEDGE_TILES, *W.GORGE_TILES):
            self.assertRegex(places, rf"\n  {k}\(h", k)
        for k in R.WARDENS:
            self.assertRegex(wardens, rf"\n  {k}\(h", k)


if __name__ == "__main__":
    unittest.main()
