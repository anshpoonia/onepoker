"""Checks on the web client that don't need a browser.

Each game has its own stylesheet, and only the one on screen may apply: a class
name shared by two games once hid a poker player's chips. These tests keep the
stylesheets apart, and catch colours, animations and scripts that don't exist.
"""
import re
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from games import GAMES
from games.poker.evaluator import describe, score5

PUBLIC = Path(__file__).resolve().parent.parent / "public"
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")


def css(name):
    return re.sub(r"/\*.*?\*/", "", (PUBLIC / name).read_text(), flags=re.S)


def scripts():
    return [p for p in sorted((PUBLIC / "js").rglob("*.js")) if "vendor" not in p.parts]


class Stylesheets(unittest.TestCase):
    def setUp(self):
        self.links = re.findall(r'<link rel="stylesheet" href="([^"]+)"([^>]*)>', (PUBLIC / "index.html").read_text())

    def test_a_game_stylesheet_is_off_until_its_game_is_on_screen(self):
        self.assertEqual(self.links[0][0], "style.css")
        for href, attrs in self.links[1:]:
            game = href.removesuffix(".css")
            self.assertIn(game, GAMES)
            self.assertIn(f'data-css="{game}"', attrs)
            self.assertIn('media="not all"', attrs)

    def test_every_stylesheet_is_linked(self):
        self.assertEqual(sorted(p.name for p in PUBLIC.glob("*.css")), sorted(href for href, _ in self.links))

    def test_animations_are_defined_where_they_are_used(self):
        def defined(text):
            return set(re.findall(r"@keyframes\s+([\w-]+)", text))

        everywhere = set().union(*(defined(css(href)) for href, _ in self.links))
        for href, _ in self.links:
            text = css(href)
            words = {w for v in re.findall(r"animation(?:-name)?:([^;}]+)", text) for w in re.findall(r"[A-Za-z][\w-]*", v)}
            missing = (words & everywhere) - defined(text) - defined(css("style.css"))
            self.assertFalse(missing, f"{href} uses animations that only another game defines")

    def test_every_colour_variable_exists(self):
        js = "\n".join(p.read_text() for p in scripts())
        shared = css("style.css")
        for href, _ in self.links:
            text = css(href)
            known = set(re.findall(r"(--[\w-]+)\s*:", shared + text + js)) | set(re.findall(r"setProperty\('(--[\w-]+)'", js))
            used = set(re.findall(r"var\((--[\w-]+)\)", text))
            self.assertFalse(used - known, f"{href} uses variables nobody defines")

    def test_each_palette_sets_the_same_colours(self):
        blocks = {name: set(re.findall(r"(--[\w-]+)\s*:", body))
                  for name, body in re.findall(r"\[data-look=(\w+)\]\s*\{([^}]*)\}", css("style.css"))}
        self.assertGreaterEqual(set(blocks), {"moss", "taupe"})
        self.assertEqual(blocks["moss"], blocks["taupe"])


class Scripts(unittest.TestCase):
    @unittest.skipUnless(JSC.exists(), "needs the JavaScript engine that ships with macOS")
    def test_every_script_parses(self):
        def check(path):
            run = subprocess.run([str(JSC), "-m", str(path)], capture_output=True, text=True, timeout=30)
            return path.name, run.stdout + run.stderr

        with ThreadPoolExecutor(4) as pool:
            for name, said in pool.map(check, scripts()):
                self.assertNotIn("SyntaxError", said, name)

    def test_3d_views_do_not_replace_the_stage_by_accident(self):
        """A helper called `frame` once replaced the method that draws each frame."""
        def methods(name):
            text = (PUBLIC / "js/three" / name).read_text()
            body = text[text.index(" extends Stage {" if name != "stage.js" else "export class Stage {"):]
            return dict(re.findall(r"\n  (\w+)\([^\n]*\) \{(.*?)(?=\n  \}|\}\n)", body, flags=re.S))

        stage = set(methods("stage.js"))
        self.assertIn("frame", stage)
        for path in (PUBLIC / "js/three").glob("*.js"):
            if " extends Stage {" not in path.read_text():
                continue
            for name, body in methods(path.name).items():
                if name in stage:
                    self.assertIn(f"super{'' if name == 'constructor' else '.' + name}(", body, f"{path.name}: {name}()")


class HandRankings(unittest.TestCase):
    def test_the_hands_tab_agrees_with_the_dealer(self):
        """The examples in Poker's Hands tab, judged by the code that decides who wins."""
        source = (PUBLIC / "js/games/poker.js").read_text()
        table = source[source.index("const RANKINGS = ["):]
        rows = re.findall(r"\['([^']+)', '[^']+', '([^']+)', \d\]", table[:table.index("];")])
        self.assertEqual(len(rows), 10)
        scores = []
        for name, cards in rows:
            score = score5(cards.split())
            self.assertTrue(describe(score).startswith(name), f"{cards}: {describe(score)} is not {name}")
            scores.append(score)
        self.assertEqual(scores, sorted(scores, reverse=True))


if __name__ == "__main__":
    unittest.main()
