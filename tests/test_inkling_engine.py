import json
import random
import unittest

from games.inkling.engine import (
    COLORS, H, MAX_POINTS, SIZES, W, Game, InklingError, check_ops, distance, judge, mask_of, normalize,
    parse_custom,
)
from games.inkling.words import BANK

IDS = [f"{i:08x}" for i in range(1, 13)]


def game(n=3, seed=1, **kw):
    g = Game.start(IDS[:n], rng=random.Random(seed), **kw)
    return g


def pick(g, word="giraffe", level="medium"):
    g.options[0] = {"word": word, "level": level}
    g.pick(g.artist, 0)


class Words(unittest.TestCase):
    def test_normalize_and_judge(self):
        self.assertEqual(normalize("  The Eiffel-Tower!! "), "eiffeltower")
        self.assertEqual(normalize("Crème brûlée"), "cremebrulee")
        self.assertEqual(normalize("a"), "a")
        self.assertEqual(judge("GIRAFFE", "giraffe"), "exact")
        self.assertEqual(judge("a giraffe", "giraffe"), "exact")
        self.assertEqual(judge("girafe", "giraffe"), "close")
        self.assertEqual(judge("giraffes", "giraffe"), "close")
        self.assertEqual(judge("horse", "giraffe"), "wrong")
        self.assertEqual(judge("cap", "cat"), "wrong", "short words get no 'close'")
        self.assertEqual(judge("ice cream", "ice-cream"), "exact")
        self.assertEqual(judge("", "cat"), "wrong")
        self.assertEqual(distance("kitten", "sitting"), 3)
        self.assertEqual(distance("abc", "abc"), 0)

    def test_mask(self):
        self.assertEqual(mask_of("ice-cream", []), list("___-_____"))
        self.assertEqual(mask_of("hot dog", [4]), list("___ d__"))

    def test_bank_and_custom(self):
        for level, words in BANK.items():
            self.assertGreater(len(words), 100, level)
            self.assertEqual(len({normalize(w) for w in words}), len(words), f"duplicates in {level}")
        self.assertIn("traffic jam", BANK["hard"])
        self.assertEqual(parse_custom("Sam dancing, chai break,sam  DANCING,\n,  , pizza"),
                         ["Sam dancing", "chai break", "pizza"])
        self.assertEqual(len(parse_custom(",".join(f"w{i}" for i in range(500)))), 300)

    def test_ops_validation(self):
        ops, pts = check_ops([[0, 1, 2, 0, 0, W, H], [1, 5, 5], [2, COLORS - 1, 10, 10], [3], [4]])
        self.assertEqual(pts, 4)
        for bad in (
            [], "x", [[9]], [[0, COLORS, 0, 1, 1]], [[0, 0, SIZES, 1, 1]], [[0, 0, 0, 1]], [[1, W + 1, 0]],
            [[1, -1, 0]], [[1, 1.5, 2]], [[2, 0, 1]], [[3, 1]], [[True, 1, 1]], [[1, True, 1]], [[1] * 50] * 0 or [[0]],
            [[1, 1, 1]] * 81, [[1] + [5] * 1202],
        ):
            with self.assertRaises(InklingError, msg=repr(bad)[:60]):
                check_ops(bad)


class Turns(unittest.TestCase):
    def test_choose_options(self):
        g = game()
        self.assertEqual(g.phase, "choose")
        self.assertEqual(g.artist, IDS[0])
        self.assertEqual([o["level"] for o in g.options], ["easy", "medium", "hard"])
        g2 = game(custom=["Sam dancing", "chai break"])
        self.assertEqual([o["level"] for o in g2.options], ["easy", "medium", "hard", "custom"])
        g3 = game(custom=["a1", "b2", "c3", "d4"], custom_only=True)
        self.assertEqual({o["level"] for o in g3.options}, {"custom"})
        with self.assertRaises(InklingError):
            game(custom=["only one"], custom_only=True)
        with self.assertRaises(InklingError):
            Game.start(IDS[:1], rng=random.Random(1))
        with self.assertRaises(InklingError):
            g.pick(IDS[1], 0)
        with self.assertRaises(InklingError):
            g.pick(g.artist, 9)

    def test_scoring(self):
        g = game(4)
        pick(g, "giraffe", "hard")
        self.assertEqual(g.hints_total, 2)
        a, b, c = g.guessers()
        with self.assertRaises(InklingError):
            g.guess(g.artist, "giraffe", 1)
        self.assertEqual(g.guess(a, "girafe", 0.9), "close")
        self.assertEqual(g.guess(a, "zebra", 0.9), "wrong")
        self.assertEqual(g.guess(a, "Giraffe", 1.0), "correct")  # (50 + 250 + 50) * 1.5
        self.assertEqual(g.scores[a], 525)
        self.assertEqual(g.guess(b, "giraffe", 0.5), "correct")  # (50 + 125 + 25) * 1.5
        self.assertEqual(g.scores[b], 300)
        with self.assertRaises(InklingError):
            g.guess(a, "giraffe", 0.5)
        self.assertFalse(g.all_in(set(g.ids)))
        self.assertTrue(g.all_in({g.artist, a, b}), "someone who isn't here doesn't hold the turn up")
        g.resolve(random.Random(0), set(g.ids))
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(g.ended_by, "time")
        self.assertEqual(g.scores[g.artist], 300)  # 300 * 1.5 * 2/3
        self.assertEqual(g.gained, {a: 525, b: 300, g.artist: 300})
        self.assertEqual(g.history[-1]["solvers"], [a, b])

    def test_nobody_gets_it(self):
        g = game(3)
        pick(g, "kite", "easy")
        g.resolve(random.Random(0))
        self.assertEqual(g.gained, {g.artist: 0})
        self.assertEqual(sum(g.scores.values()), 0)

    def test_everyone_solves_ends_early(self):
        g = game(3)
        pick(g)
        for p in g.guessers():
            g.guess(p, "giraffe", 0.7)
        self.assertTrue(g.all_in(set(g.ids)))
        g.resolve(random.Random(0), set(g.ids))
        self.assertEqual(g.ended_by, "solved")

    def test_rotation_laps_and_finish(self):
        g = game(3, laps=2)
        artists = []
        rng = random.Random(3)
        while g.phase != "over":
            artists.append(g.artist)
            g.resolve(rng)  # auto-pick
            self.assertEqual(g.phase, "draw")
            if g.artist == IDS[1]:
                g.guess(IDS[2], g.word, 0.5)
            g.resolve(rng)
            g.resolve(rng)
        self.assertEqual(artists, IDS[:3] * 2)
        self.assertEqual(g.winners, [IDS[2]])
        self.assertEqual(g.placings()[0], IDS[2])
        self.assertEqual(len({h["word"] for h in g.history}), 6, "no word twice in a game")

    def test_hints(self):
        g = game()
        pick(g, "giraffe")
        rng = random.Random(1)
        self.assertTrue(g.reveal_hint(rng))
        self.assertTrue(g.reveal_hint(rng))
        self.assertFalse(g.reveal_hint(rng), "only two for a long word")
        v = g.view(IDS[1])
        self.assertEqual(sum(ch != "_" for ch in v["mask"]), 2)
        g2 = game()
        pick(g2, "cat", "easy")
        self.assertEqual(g2.hints_total, 0)
        g3 = game(hints=False)
        pick(g3, "giraffe")
        self.assertFalse(g3.reveal_hint(rng))

    def test_word_secrecy(self):
        g = game(3)
        pick(g, "giraffe")
        a, b = g.guessers()
        for viewer in (a, b, None, "zzzzzzzz"):
            dump = json.dumps(g.view(viewer))
            self.assertNotIn("giraffe", dump, viewer)
            self.assertIsNone(g.legal_for(viewer) and g.legal_for(viewer).get("options"))
        self.assertEqual(g.view(g.artist)["word"], "giraffe")
        g.guess(a, "giraffe", 0.5)
        self.assertEqual(g.view(a)["word"], "giraffe")
        self.assertNotIn("giraffe", json.dumps(g.view(b)))
        g.resolve(random.Random(0))
        self.assertEqual(g.view(b)["word"], "giraffe", "revealed at the end of the turn")
        g.resolve(random.Random(0))
        self.assertNotIn("options", json.dumps(g.view(g.guessers()[0])), "the next artist's choices are theirs")
        self.assertEqual(g.legal_for(g.artist)["kind"], "pick")

    def test_word_in(self):
        g = game()
        pick(g, "ice-cream")
        self.assertTrue(g.word_in("it's I C E cream lol"))
        self.assertFalse(g.word_in("cold and sweet"))


class Drawing(unittest.TestCase):
    def test_add_ops(self):
        g = game()
        with self.assertRaises(InklingError):
            g.add_ops(g.artist, [[3]])  # still choosing
        pick(g)
        self.assertEqual(g.add_ops(g.artist, [[0, 0, 0, 1, 1]])[0], 0)
        self.assertEqual(g.add_ops(g.artist, [[1, 2, 2], [3]])[0], 1)
        self.assertEqual(len(g.ops), 3)
        with self.assertRaises(InklingError):
            g.add_ops(g.guessers()[0], [[4]])
        g.points = MAX_POINTS
        with self.assertRaises(InklingError):
            g.add_ops(g.artist, [[1, 2, 2]])
        self.assertEqual(g.view(None)["sketch"], {"turn": g.turn, "n": 3})


class People(unittest.TestCase):
    def test_artist_leaves(self):
        g = game(3)
        pick(g)
        a, b = g.guessers()
        g.guess(a, "giraffe", 0.5)
        artist = g.artist
        self.assertTrue(g.remove(artist, random.Random(0)))
        self.assertEqual((g.phase, g.ended_by), ("reveal", "artist_left"))
        self.assertNotIn(artist, g.gained)
        self.assertEqual(g.scores[a], 280)  # (50 + 125 + 50) * 1.25
        g.resolve(random.Random(0))
        self.assertEqual(g.artist, a)

    def test_artist_leaves_while_choosing_and_too_few(self):
        g = game(3)
        self.assertTrue(g.remove(IDS[0], random.Random(0)))
        self.assertEqual((g.phase, g.artist), ("choose", IDS[1]))
        self.assertTrue(g.remove(IDS[2], random.Random(0)))
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, [IDS[1]])
        self.assertFalse(g.remove(IDS[1]))

    def test_late_joiner_draws_this_lap(self):
        g = game(2, laps=1)
        g.add(IDS[5])
        g.add(IDS[5])
        rng = random.Random(1)
        artists = []
        while g.phase != "over":
            artists.append(g.artist)
            g.resolve(rng)
            g.resolve(rng)
            g.resolve(rng)
        self.assertEqual(artists, [IDS[0], IDS[1], IDS[5]])

    def test_absent_artist_is_skipped(self):
        g = game(3)
        g.resolve(random.Random(0), present={IDS[1], IDS[2]})
        self.assertEqual((g.phase, g.artist), ("choose", IDS[1]))
        self.assertTrue(any("skipping" in e["text"] for e in g.log))
        g.resolve(random.Random(0), present=set(IDS[:3]))
        g.resolve(random.Random(0), present={IDS[0], IDS[2]})
        self.assertEqual(g.ended_by, "artist_away")


class Persistence(unittest.TestCase):
    def test_round_trip(self):
        g = game(3, custom=["chai break"])
        pick(g)
        g.add_ops(g.artist, [[0, 1, 1, 5, 5, 6, 6]])
        g.guess(g.guessers()[0], "giraffe", 0.3)
        g2 = Game.from_dict(json.loads(json.dumps(g.to_dict())))
        for v in (None, g.artist, g.guessers()[1]):
            self.assertEqual(g2.view(v), g.view(v))
        self.assertEqual(g2.ops, g.ops)


class RandomGames(unittest.TestCase):
    def test_random_games(self):
        rng = random.Random(4)
        for trial in range(150):
            n = rng.randint(2, 8)
            g = Game.start(IDS[:n], laps=rng.randint(1, 3), rng=rng, custom=["one", "two", "three"] if trial % 3 == 0 else [])
            spare = list(IDS[n:])
            for _ in range(500):
                if g.phase == "over":
                    break
                r = rng.random()
                if r < 0.03 and spare:
                    g.add(spare.pop())
                elif r < 0.05:
                    g.remove(rng.choice(g.ids), rng)
                elif g.phase == "choose" and r < 0.5:
                    g.pick(g.artist, rng.randrange(len(g.options)))
                elif g.phase == "draw" and r < 0.7:
                    who = rng.choice(g.ids)
                    if who == g.artist:
                        g.add_ops(who, [[0, rng.randrange(COLORS), rng.randrange(SIZES), rng.randint(0, W), rng.randint(0, H)]])
                    elif who not in g.solved:
                        g.guess(who, g.word if rng.random() < 0.4 else "nope", rng.random())
                else:
                    g.resolve(rng, set(g.ids) if rng.random() < 0.9 else set())
                self.assertGreaterEqual(min(g.scores.values()), 0)
                if g.phase in ("choose", "draw"):
                    self.assertIn(g.artist, g.ids)
                    for v in g.guessers():
                        if v not in g.solved and g.word:
                            self.assertIsNone(g.view(v)["word"])
            self.assertEqual(g.phase, "over", trial)
            if g.ids:
                self.assertEqual(g.scores[g.winners[0]], max(g.scores[p] for p in g.ids))


if __name__ == "__main__":
    unittest.main()
