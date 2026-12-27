"""The tilted boards: the page and the 3D camera have to agree about where everything is, or taps land on the wrong thing."""
import json
import math
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "public/js"
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")

HARNESS = """
const el = (w, h) => ({ clientWidth: w, clientHeight: h, style: { setProperty() {} }, classList: { toggle() {} }, addEventListener() {}, replaceWith() {}, append() {}, getBoundingClientRect: () => ({ left: 0, top: 0 }) });
globalThis.document = { createElement: () => el(0, 0), documentElement: {} };
globalThis.matchMedia = () => ({ matches: false });
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.requestAnimationFrame = () => 0; globalThis.cancelAnimationFrame = () => {};
const { Lens, distanceFor, leanSquare, leanTable } = await import('%(js)s/lens.js');
const out = [];
for (const [w, h] of [[1440, 620], [390, 500], [844, 240], [2400, 1300], [1010, 700]]) for (const tilt of [32, 38, 40]) for (const box of [{ w: 1000, h: 700 }, { w: 1760, h: 1010 }, { w: 860, h: 800 }]) {
  const room = { top: 40, right: 60, bottom: 10, left: 6 };
  const lens = new Lens(el(w, h), el(0, 0), { box, tilt, room });
  const v = { ...lens.view };
  const there = [[0, 0], [w, h], [w * 0.3, h * 0.8]].map(([x, y]) => { const p = lens.seen(x, y); const q = lens.under(p.x, p.y); return Math.hypot(q.x - x, q.y - y); });
  const corners = [[0, 0], [box.w, 0], [box.w, box.h], [0, box.h]].map((p) => { const s = lens.spot(p); return [s.x, s.y]; });
  const on = lens.under(w * 0.6, h * 0.4); const before = [(on.x - v.x) / v.k, (on.y - v.y) / v.k];
  lens.zoom(v.k * 1.7, w * 0.6, h * 0.4);
  const s = lens.spot(before);
  out.push({ w, h, tilt, room, d: lens.distance, there, corners, moved: Math.hypot(s.x - w * 0.6, s.y - h * 0.4), point: [w * 0.2, h * 0.9, ...Object.values(lens.seen(w * 0.2, h * 0.9))] });
}
const squares = [[950, 690], [370, 370], [1300, 900], [700, 240]].map(([w, h]) => ({ w, h, d: distanceFor(w, h), ...leanSquare(el(w, h), 38, 20) }));
const table = el(500, 500); leanTable(el(900, 700), table, 38, 12);
print(JSON.stringify({ out, squares, lean: table.lean, css: table.style.transform }));
"""


def seen(x, y, w, h, tilt, d):
    """Where a point of the leaned floor lands on the screen, through a camera built the way three/stage.js builds it."""
    wx, wy = x - w / 2, h / 2 - y  # world: y goes up
    # the camera stands at (0, −sin·d, cos·d) and is turned by the tilt about x
    cx, cy, cz = wx, wy + math.sin(tilt) * d, -math.cos(tilt) * d
    vy = cy * math.cos(tilt) + cz * math.sin(tilt)
    vz = -cy * math.sin(tilt) + cz * math.cos(tilt)
    return w / 2 + cx * d / -vz, h / 2 - vy * d / -vz


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class Tilt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp, "main.js")
            main.write_text(HARNESS.replace("%(js)s", str(JS)))
            run = subprocess.run([str(JSC), "-m", str(main)], capture_output=True, text=True, timeout=60)
        if run.returncode or not run.stdout.strip():
            raise AssertionError(run.stdout + run.stderr)
        cls.got = json.loads(run.stdout.strip().splitlines()[-1])

    def test_there_and_back_again(self):
        for c in self.got["out"]:
            self.assertLess(max(c["there"]), 1e-6)

    def test_the_page_and_the_camera_see_the_same_spot(self):
        for c in self.got["out"]:
            x, y, sx, sy, _ = c["point"]
            cx, cy = seen(x, y, c["w"], c["h"], math.radians(c["tilt"]), c["d"])
            self.assertAlmostEqual(sx, cx, places=5)
            self.assertAlmostEqual(sy, cy, places=5)

    def test_the_whole_board_fits_where_nothing_covers_it(self):
        for c in self.got["out"]:
            r = c["room"]
            for x, y in c["corners"]:
                self.assertGreaterEqual(x, r["left"] - 3, c)
                self.assertLessEqual(x, c["w"] - r["right"] + 3, c)
                self.assertGreaterEqual(y, r["top"] - 3, c)
                self.assertLessEqual(y, c["h"] - r["bottom"] + 3, c)

    def test_zooming_holds_on_to_the_spot_under_the_pointer(self):
        held = [c["moved"] for c in self.got["out"]]
        self.assertLess(sorted(held)[len(held) // 2], 1e-6)  # now and then the edge of the board gets in the way

    def test_a_square_board_sits_in_the_middle_of_its_box(self):
        for q in self.got["squares"]:
            half, t = q["size"] / 2, math.radians(38)
            far = seen(q["w"] / 2, q["h"] / 2 - half - q["up"], q["w"], q["h"], t, q["d"])[1]
            near = seen(q["w"] / 2 + half, q["h"] / 2 + half - q["up"], q["w"], q["h"], t, q["d"])
            self.assertAlmostEqual(far, q["h"] - near[1], delta=0.06 * q["h"])
            self.assertGreaterEqual(far, 17)
            self.assertLessEqual(near[0], q["w"] - 17)
        self.assertIn("translateY(-12px)", self.got["css"])
        self.assertEqual(self.got["lean"]["up"], 12)


class Pieces(unittest.TestCase):
    def test_every_view_a_game_opens_exists(self):
        for f in (JS / "games").glob("*.js"):
            for name in re.findall(r"open3D\([^;]*?, '(\w+)'", f.read_text()):
                self.assertTrue((JS / f"three/{name}.js").exists(), f"{f.name} opens {name}")

    def test_the_box_round_a_leaning_table_stays_out_of_the_way(self):
        # if the host were part of the 3D scene, its own flat box would catch every tap meant for the far half of the table
        for f in (ROOT / "public").glob("*.css"):
            for rule in re.findall(r"([^{}]+)\{[^{}]*preserve-3d", f.read_text()):
                self.assertNotIn(".leaning", [s.strip() for s in rule.split(",")], f.name)

    def test_nothing_made_for_testing_is_left_in_the_site(self):
        self.assertEqual([p.name for p in (ROOT / "public").rglob("_*")], [])


if __name__ == "__main__":
    unittest.main()
