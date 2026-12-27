"""What the browser shows of Soot (the valley, the works, the cards) must fit the server's own tables."""
import itertools
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from games.soot import export
from games.soot import rules as R
from games.soot import world as W

ROOT = Path(__file__).resolve().parent.parent
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")

HARNESS = """
import * as M from '%(js)s/soot/map.js';
import * as A from '%(js)s/soot/art.js';
import * as D from '%(js)s/soot/data.js';
const bad = (s) => typeof s !== 'string' || !s.startsWith('<svg') || /undefined|NaN|null|\\[object/.test(s);
const works = Object.keys(D.WORKS);
print(JSON.stringify({
  covers: Object.fromEntries(Object.keys(M.PLACES).map((p) => [p, M.covers(p)])), spots: M.SPOT, box: M.BOX, plots: M.PLOTS,
  kinds: Object.fromEntries(Object.keys(M.PLOTS).map((p) => [p, M.kindsAt(p)])), lines: M.LINES, middle: M.MIDDLE,
  steady: M.seeded('a')() === M.seeded('a')() && M.seeded('a')() !== M.seeded('b')(), income: D.INCOME,
  bad: [
    ...Object.entries(A.I).filter(([, v]) => bad(v) || !v.includes('width="24"')).map(([k]) => `icon ${k}`),
    ...works.flatMap((k) => [true, false].filter((lit) => bad(A.works(k, '#123456', lit))).map(() => `works ${k}`)),
    ...works.filter((k) => !A.I[k] || !(A.GOODS[k] || A.HOLDS[k])).map((k) => `nothing for ${k}`),
    ...Object.keys(D.HOUSES).filter((h) => bad(A.face(h)) || bad(A.crest[h]) || !A.COLOUR[h] || !A.INK[h]).map((h) => `house ${h}`),
    ...Object.keys(D.COPIES).filter((c) => bad(D.TOWNS[c] ? A.townPic(D.TOWNS[c][0], D.TOWNS[c][3].length) : A.worksPic(c))).map((c) => `card ${c}`),
    ...[true, false].filter((t) => bad(A.wildPic(t))).map(() => 'wild'),
  ],
}));
"""


class Tables(unittest.TestCase):
    def test_the_browsers_tables_are_up_to_date(self):
        self.assertEqual(export.TARGET.read_text(encoding="utf-8"), export.text(), "run: python3 -m games.soot.export")


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class Drawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp, "main.js")
            main.write_text(HARNESS.replace("%(js)s", str(ROOT / "public/js")))
            run = subprocess.run([str(JSC), "-m", str(main)], capture_output=True, text=True, timeout=60)
        if run.returncode or not run.stdout.strip():
            raise AssertionError(run.stdout + run.stderr)
        cls.got = json.loads(run.stdout.strip().splitlines()[-1])

    def test_there_is_a_picture_for_everything(self):
        self.assertEqual(self.got["bad"], [])

    def test_every_place_has_room_of_its_own(self):
        covers, box = self.got["covers"], self.got["box"]
        self.assertEqual(set(covers), set(W.PLACES))
        for p, (l, t, r, b) in covers.items():
            self.assertTrue(l >= -8 and r <= box["w"] + 8 and t >= -5 and b <= box["h"], p)
        for (p, a), (q, b) in itertools.combinations(covers.items(), 2):
            self.assertTrue(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], f"{p} covers {q}")

    def test_plots_match_the_servers(self):
        self.assertEqual(self.got["kinds"], W.PLOTS)
        self.assertEqual(set(self.got["plots"]), set(W.PLOTS))

    def test_every_way_goes_where_it_says(self):
        lines, spots, middle = self.got["lines"], self.got["spots"], self.got["middle"]
        self.assertEqual(set(lines), set(W.WAYS))
        for w, (ends, _) in W.WAYS.items():
            points = [tuple(p) for p in lines[w]]
            for p in ends:
                x, y = spots[p]
                self.assertTrue(any(abs(a - x) < 1 and abs(b - y) < 8 for a, b in points), (w, p))
            x, y = middle[w]
            for p, (l, t, r, b) in self.got["covers"].items():
                self.assertFalse(l < x < r and t < y < b, f"the button for {w} is behind {p}")
        for (a, p), (b, q) in itertools.combinations(middle.items(), 2):
            self.assertGreater(((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5, 26, f"the buttons for {a} and {b} are on top of each other")

    def test_the_sums(self):
        self.assertEqual(self.got["income"], [R.income(s) for s in range(R.TOP_INCOME + 1)])
        self.assertTrue(self.got["steady"])

    def test_the_3d_valley_has_every_works(self):
        src = (ROOT / "public/js/three/soot.js").read_text()
        works = src[src.index("const WORKS = {"):src.index("const plinth")]
        for k in W.WORKS:
            self.assertRegex(works, rf"\n  {k}\(h, R, n, lit\)", k)

    def test_every_request_the_screen_makes_is_one_the_room_knows(self):
        import re
        from games.soot.room import Room
        src = (ROOT / "public/js/games/soot.js").read_text()
        asked = set(re.findall(r"send\('(\w+)'", src)) | set(re.findall(r"\bt: '(\w+)'", src))
        self.assertGreater(len(asked), 14)
        for t in asked:
            self.assertTrue(hasattr(Room, f"cmd_{t}"), t)


if __name__ == "__main__":
    unittest.main()
