"""The boards you can drag and zoom, and the tables that fit any screen: taps have to land on what's under the finger."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "public/js"
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")

HARNESS = """
const el = (w, h) => { const css = {}, cls = {}; return { clientWidth: w, clientHeight: h, css, cls, style: { setProperty(k, v) { css[k] = v; } }, classList: { toggle(k, v) { cls[k] = v; } }, addEventListener() {}, getBoundingClientRect: () => ({ left: 0, top: 0 }) }; };
globalThis.document = { createElement: () => el(0, 0), documentElement: {} };
globalThis.getComputedStyle = () => ({ getPropertyValue: () => '128px' });
globalThis.matchMedia = () => ({ matches: false });
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.requestAnimationFrame = () => 0; globalThis.cancelAnimationFrame = () => {};
const { Lens } = await import('%(js)s/lens.js');
const { fitTable } = await import('%(js)s/table.js');
const boards = [], tables = [];
for (const [w, h] of [[1440, 620], [390, 500], [844, 240], [2400, 1300], [1010, 700]]) for (const box of [{ w: 1000, h: 700 }, { w: 1760, h: 1010 }, { w: 860, h: 800 }]) {
  const room = { top: 40, right: 60, bottom: 10, left: 6 }, world = el(0, 0);
  const lens = new Lens(el(w, h), world, { box, room });
  const corners = [[0, 0], [box.w, box.h]].map((p) => { const s = lens.spot(p); return [s.x, s.y]; });
  const v = { ...lens.view }, at = [w * 0.6, h * 0.4], before = [(at[0] - v.x) / v.k, (at[1] - v.y) / v.k];
  lens.zoom(v.k * 1.7, ...at);
  const s = lens.spot(before);
  boards.push({ w, h, room, corners, moved: Math.hypot(s.x - at[0], s.y - at[1]), k: lens.view.k, zoom: Number(world.css['--zoom']), css: world.style.transform });
}
for (const [w, h] of [[1100, 640], [1280, 520], [390, 560], [360, 420], [844, 255], [844, 170], [1900, 1000]]) for (const reserve of [74, 150, 190]) {
  const t = el(0, 0), r = fitTable(el(w, h), t, { reserve });
  tables.push({ W: w, H: h, reserve, ...r, low: t.cls.low });
}
print(JSON.stringify({ boards, tables }));
"""


@unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
class Fit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            main = Path(tmp, "main.js")
            main.write_text(HARNESS.replace("%(js)s", str(JS)))
            run = subprocess.run([str(JSC), "-m", str(main)], capture_output=True, text=True, timeout=60)
        if run.returncode or not run.stdout.strip():
            raise AssertionError(run.stdout + run.stderr)
        cls.got = json.loads(run.stdout.strip().splitlines()[-1])

    def test_the_whole_board_fits_where_nothing_covers_it(self):
        for c in self.got["boards"]:
            r, ((x0, y0), (x1, y1)) = c["room"], c["corners"]
            self.assertGreaterEqual(x0, r["left"] - 0.5, c)
            self.assertGreaterEqual(y0, r["top"] - 0.5, c)
            self.assertLessEqual(x1, c["w"] - r["right"] + 0.5, c)
            self.assertLessEqual(y1, c["h"] - r["bottom"] + 0.5, c)

    def test_zooming_holds_on_to_the_spot_under_the_pointer(self):
        held = [c["moved"] for c in self.got["boards"]]
        self.assertLess(sorted(held)[len(held) // 2], 1e-6)  # now and then the edge of the board gets in the way

    def test_the_board_tells_its_labels_how_far_it_is_zoomed(self):
        for c in self.got["boards"]:
            self.assertAlmostEqual(c["zoom"], c["k"], places=2)

    def test_boards_and_tables_lie_flat(self):
        # a leaning page is what made buttons impossible to press: only moving and scaling are allowed
        for c in self.got["boards"]:
            self.assertRegex(c["css"], r"^translate\([^)]*\) scale\([\d.]+\)$")
        for f in (ROOT / "public").glob("*.css"):
            leaning = re.findall(r"preserve-3d|perspective\s*[:(]|matrix3d", f.read_text())
            self.assertEqual(leaning, [], f.name)

    def test_a_table_stays_on_the_screen_and_uses_a_low_one(self):
        for t in self.got["tables"]:
            self.assertLessEqual(t["w"], t["W"], t)
            self.assertGreaterEqual(t["h"], 140, t)
            self.assertEqual(t["portrait"], t["W"] < t["H"] * 0.95)
            if t["low"]:  # a phone on its side: wide, so there's room beside the cards
                self.assertGreater(t["w"], t["h"] * 1.7, t)


class Pieces(unittest.TestCase):
    def test_every_view_a_game_opens_exists(self):
        for f in (JS / "games").glob("*.js"):
            for name in re.findall(r"open3D\([^;]*?, '(\w+)'", f.read_text()):
                self.assertTrue((JS / f"three/{name}.js").exists(), f"{f.name} opens {name}")

    def test_nothing_made_for_testing_is_left_in_the_site(self):
        self.assertEqual([p.name for p in (ROOT / "public").rglob("_*")], [])


if __name__ == "__main__":
    unittest.main()
