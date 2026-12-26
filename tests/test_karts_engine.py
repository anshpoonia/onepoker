"""House of Karts referee: gates and laps, cards, darts and shields, chips, points, and browsers that lie."""
import json
import random
import unittest

from games.karts.engine import Game, number
from games.karts.rules import (
    ARENAS, BONUS, BOOST, BOX_AGAIN, CHIPS_OUT, CIRCUITS, COLOURS, JACKPOT, JACKPOT_EVERY, MAX_KARTS, MAX_TRAPS, POINTS, SAFE, SHIELD, SHOT_LIFE,
)

ANY = lambda k: True  # noqa: E731
GAP = CIRCUITS["cardroom"]["length"] / 12 / 40  # an honest time between gates


def game(n=2, programme=("cardroom",), fill=0, laps=1, secs=90, cards=True, seed=3):
    rng = random.Random(seed)
    g = Game.start([{"pid": f"p{i}", "car": "roadster", "color": i + 1} for i in range(n)], programme=list(programme), laps=laps, fill=fill,
                   secs=secs, cards=cards, rng=rng)
    g.resolve(rng)
    g.resolve(rng)
    assert g.phase == "race"
    g.rng = rng
    return g


def say(g, t, *item, owns=ANY):
    g.events = []
    g.claim(list(item), t, g.rng, owns)
    return g.events


def pose(g, k, suit, t, aims=()):
    return say(g, t, "p", k, suit, 0.0, 0.0, 0.0, 10.0, t, list(aims))


def drive(g, k, gates, t=0.0, gap=GAP):
    for _ in range(gates):
        t += gap
        say(g, t, "g", k, g.karts[k]["gates"] + 1, t)
    return t


class LiningUp(unittest.TestCase):
    def test_robots_fill_the_grid(self):
        for n, fill, want in ((1, 6, 6), (3, 6, 6), (4, 2, 4), (1, 0, 1), (10, 10, 10), (2, 99, MAX_KARTS)):
            g = game(n, fill=fill)
            self.assertEqual(len(g.karts), want)
            self.assertEqual(sorted(g.grid), list(range(want)))
            colours = [g.entrant(k)["color"] for k in range(want)]
            self.assertEqual(len(set(colours)), want)
            self.assertTrue(all(1 <= c <= COLOURS for c in colours))
            names = [g.entrant(k)["name"] for k in range(n, want)]
            self.assertEqual(len(set(names)), len(names))

    def test_the_leader_starts_the_next_heat_at_the_back(self):
        g = game(3, ("cardroom", "study"))
        drive(g, 1, 12)
        g.resolve(g.rng)
        g.resolve(g.rng)
        self.assertEqual(g.entrant(g.grid[-1])["pid"], "p1")

    def test_people_join_and_leave_between_heats(self):
        g = game(2, ("cardroom", "study"), fill=4)
        g.add("late", "buggy", 9)
        g.add("late", "buggy", 9)
        self.assertIsNone(g.kart_of("late"))
        self.assertTrue(g.remove("p0", g.rng))
        self.assertTrue(g.karts[0]["away"])
        self.assertEqual(g.people(), ["p1"])
        g.resolve(g.rng)
        g.resolve(g.rng)
        ids = [c["id"] for c in g.karts]
        self.assertIn("late", ids)
        self.assertNotIn("p0", ids)
        self.assertEqual(len(ids), 4)

    def test_no_cards_means_no_boxes(self):
        g = game(cards=False)
        self.assertEqual(g.boxes, [])
        self.assertEqual(say(g, 5, "c", 0, 3), [])


class Gates(unittest.TestCase):
    def test_a_lap(self):
        g = game(2, laps=2)
        t = drive(g, 0, 12)
        self.assertEqual(g.events, [["g", 0, 12, round(t, 3), True]])
        self.assertEqual(g.fastest, {"k": 0, "secs": round(t, 3)})
        t2 = drive(g, 0, 12, t, GAP * 1.1)
        self.assertAlmostEqual(g.karts[0]["done"], t2, places=2)
        self.assertEqual(g.events[1][:2], ["f", 0])
        self.assertEqual(g.karts[0]["place"], 1)
        self.assertAlmostEqual(g.karts[0]["best"], t, places=2)
        self.assertEqual(say(g, t2 + 5, "g", 0, 25, t2 + 5), [])

    def test_a_photo_finish_goes_by_the_drivers_clocks_not_the_post(self):
        g = game(2)
        t = drive(g, 0, 11)
        drive(g, 1, 11)
        say(g, t + GAP + 0.10, "g", 1, 12, t + GAP + 0.05)  # arrives first…
        say(g, t + GAP + 0.14, "g", 0, 12, t + GAP + 0.02)  # …but this one crossed first
        self.assertEqual([c["place"] for c in g.karts], [1, 2])
        self.assertEqual([e[:2] + e[3:] for e in g.events if e[0] == "f"], [["f", 0, 1], ["f", 1, 2]])

    def test_skipping_teleporting_and_time_travel(self):
        g = game()
        self.assertEqual(say(g, 5, "g", 0, 2, 5), [["!", 0, 0, ""]])  # skipped one
        self.assertEqual(say(g, 0.4, "g", 0, 1, 0.4), [["!", 0, 0, ""]])  # nobody is that fast
        self.assertEqual(say(g, 5, "g", 0, 1, 50), [["!", 0, 0, ""]])  # from the future
        for bad in (None, "1", 1.0, True, -1, 10 ** 400, float("nan"), [1]):
            self.assertEqual(say(g, 5, "g", 0, bad, 5), [], bad)
            self.assertEqual(say(g, 5, "g", 0, 1, bad if bad not in (1.0,) else "x"), [], bad)
        self.assertEqual(g.karts[0]["gates"], 0)
        say(g, 5, "g", 0, 1, 0.0)  # claiming to have been there all along gets the fastest time possible, no better
        self.assertGreater(g.karts[0]["gate_at"], 1.0)

    def test_a_whole_race_cannot_be_claimed_at_once(self):
        g = game()
        for n in range(1, 13):
            g.claim(["g", 0, n, 60.0], 60.0, g.rng, ANY)
        self.assertGreater(g.karts[0]["gate_at"], 0)
        # every gate is still at least a sprint apart on the clock
        self.assertGreaterEqual(g.karts[0]["gate_at"], g.karts[0]["gates"] * CIRCUITS["cardroom"]["length"] / 12 / 58 - 0.01)

    def test_only_your_own_kart(self):
        g = game()
        self.assertEqual(say(g, 5, "g", 1, 1, 5, owns=lambda k: k == 0), [])
        self.assertEqual(g.karts[1]["gates"], 0)


class Cards(unittest.TestCase):
    def test_drawing(self):
        g = game(3)
        e = say(g, 5, "c", 0, 4)
        self.assertEqual(e[0][:4], ["c", 0, 4, 5 + BOX_AGAIN])
        self.assertEqual(e[0][4], g.karts[0]["hand"])
        self.assertEqual(say(g, 6, "c", 1, 4)[0][0], "!")  # already taken
        self.assertEqual(say(g, 5.1, "c", 0, 5)[0][0], "!")  # too greedy
        self.assertEqual(say(g, 5 + BOX_AGAIN, "c", 1, 4)[0][0], "c")
        for bad in (-1, 20, None, "4", 4.0, True, 10 ** 30):
            self.assertEqual(say(g, 9, "c", 0, bad), [], bad)
        t = 10
        for b in range(8, 14):
            t += 1
            say(g, t, "c", 0, b)
        self.assertEqual(len(g.karts[0]["hand"]), 3)

    def test_the_back_of_the_pack_draws_better(self):
        def drawn(k):
            out = ""
            for seed in range(400):
                g = game(6, seed=seed)
                for j in range(6):
                    drive(g, j, 6 - j)
                say(g, 30, "c", k, 0)
                out += g.karts[k]["hand"]
            return out
        front, back = drawn(0), drawn(5)
        self.assertEqual(len(front), 400)
        self.assertEqual(len(back), 800)  # two at a time
        share = lambda s, c: s.count(c) / len(s)  # noqa: E731
        self.assertGreater(share(back, "S"), share(front, "S") * 2.5)
        self.assertGreater(share(front, "H"), share(back, "H") * 2)

    def test_playing_what_you_do_not_hold(self):
        g = game()
        for suit in ("S", "", "DD", None, 3, ["S"], "X"):
            self.assertEqual(pose(g, 0, suit, 5), [["!", 0, 0, ""]], suit)
        g.karts[0]["hand"] = "SSD"
        self.assertEqual(say(g, 5, "p", 0, "S"), [["!", 0, 0, "SSD"]])
        self.assertEqual(say(g, 5, "p", 0, "S", 1e9, 0, 0, 0, 5, [])[0][0], "!")
        self.assertEqual(say(g, 5, "p", 0, "S", float("nan"), 0, 0, 0, 5, [])[0][0], "!")
        self.assertEqual(g.karts[0]["hand"], "SSD")

    def test_a_suit_is_played_all_at_once(self):
        g = game(4)
        g.karts[0]["hand"] = "SDS"
        e = pose(g, 0, "S", 5, [2])[0]
        self.assertEqual(e[:5], ["p", 0, "S", 2, "D"])
        self.assertEqual([(s[1], s[10]) for s in e[5]], [("homer", 2)])
        g.karts[0]["hand"] = "SSS"
        e = pose(g, 0, "S", 6, [2, 2, 0, 99, "x", None])[0]  # chasing the same kart twice, itself, and nobody
        self.assertEqual([(s[1], s[10]) for s in e[5]], [("homer", 2), ("dart", "back"), ("dart", None)])
        g.karts[0]["hand"] = "D"
        self.assertEqual(pose(g, 0, "D", 7)[0][5], [])

    def test_boosts(self):
        g = game()
        g.karts[0]["hand"] = "DDD"
        e = pose(g, 0, "D", 5)[0]
        self.assertEqual(e[5][0][1], "ram")
        self.assertAlmostEqual(g.karts[0]["solid"], 5 + BOOST[2])
        ram = e[5][0][0]
        self.assertEqual(say(g, 6, "h", 1, ram, 0, 0)[0][3], "hit")
        self.assertEqual(say(g, 6.1, "h", 1, ram, 0, 0), [])  # once each

    def test_traps_pile_up_only_so_far(self):
        g = game()
        for i in range(4):
            g.karts[0]["hand"] = "CCC"
            pose(g, 0, "C", 5 + i)
        self.assertEqual(len(g.shots), MAX_TRAPS)
        self.assertEqual(sum(e[0] == "x" for e in g.events), 6)
        mine = next(iter(g.shots))
        self.assertEqual(say(g, 9, "h", 0, mine, 0, 0)[0][3], "hit")  # your own will get you too
        self.assertEqual(g.karts[0]["hits"], 0)

    def test_heartache_reaches_everyone_ahead(self):
        g = game(4)
        for k in range(4):
            drive(g, k, 5 - k)
        g.karts[3]["hand"] = "HHH"
        g.karts[1]["shield"] = 99.0
        g.karts[2]["solid"] = 99.0
        s = pose(g, 3, "H", 30)[0][5][0]
        self.assertEqual((s[1], s[10]), ("ache", [0]))
        self.assertEqual(g.karts[1]["shield"], 0.0)
        self.assertEqual(g.shots, {})
        self.assertAlmostEqual(g.karts[3]["shield"], 30 + SHIELD[2])


class Hits(unittest.TestCase):
    def dart(self, g, t=5.0):
        g.karts[0]["hand"] = "S"
        return pose(g, 0, "S", t)[0][5][0][0]

    def test_a_dart_hits_once(self):
        g = game(3)
        d = self.dart(g)
        self.assertEqual(say(g, 5.5, "h", 0, d, 0, 0), [])  # not the one who fired it
        self.assertEqual(say(g, 5.5, "h", 1, d, 0, 0), [["h", d, 1, "hit", 0, None, 0]])
        self.assertEqual(say(g, 5.6, "h", 2, d, 0, 0), [])
        self.assertEqual((g.karts[0]["hits"], g.karts[1]["taken"]), (1, 1))
        d = self.dart(g, 6)
        self.assertEqual(say(g, 6.2, "h", 1, d, 0, 0)[0][3], "miss")  # still spinning from the last one
        d = self.dart(g, 5.5 + SAFE + 0.1)
        self.assertEqual(say(g, 5.5 + SAFE + 0.2, "h", 1, d, 0, 0)[0][3], "hit")

    def test_a_shield_takes_one(self):
        g = game()
        g.karts[1]["hand"] = "H"
        pose(g, 1, "H", 4)
        self.assertEqual(say(g, 5.2, "h", 1, self.dart(g), 0, 0)[0][3], "block")
        self.assertEqual(say(g, 5.4, "h", 1, self.dart(g), 0, 0)[0][3], "hit")

    def test_stale_and_made_up_hits(self):
        g = game()
        d = self.dart(g)
        for bad in (d + 50, None, "1", True, 10 ** 300, [d], {"a": 1}):
            self.assertEqual(say(g, 5.5, "h", 1, bad, 0, 0), [], bad)
        self.assertEqual(say(g, 5 + SHOT_LIFE["dart"] + 2, "h", 1, d, 0, 0), [])
        g.tick(5 + SHOT_LIFE["dart"] + 2, g.rng)
        self.assertEqual(g.shots, {})


class TheWheel(unittest.TestCase):
    def test_chips_change_hands(self):
        g = game(3, ("wheel",))
        self.assertEqual(len(g.chips), CHIPS_OUT)
        for t, cid in enumerate(list(g.chips)[:9]):
            say(g, 2 + t, "$", 0, cid)
        self.assertEqual(g.karts[0]["purse"], 9)
        self.assertEqual(say(g, 12, "$", 1, cid), [])
        for bad in (None, "3", True, 10 ** 200, []):
            self.assertEqual(say(g, 12, "$", 1, bad), [], bad)
        g.karts[1]["hand"] = "S"
        d = pose(g, 1, "S", 12)[0][5][0][0]
        e = say(g, 12.5, "h", 0, d, 63.9, float("nan"))
        self.assertEqual(g.karts[0]["purse"], 6)
        spilt = next(x for x in e if x[0] == "+")[1]
        self.assertEqual(sum(c[3] for c in spilt), 3)
        self.assertEqual(next(x for x in e if x[0] == "h")[5], 6)

    def test_every_chip_can_be_reached(self):
        import math
        a = ARENAS["wheel"]
        g = game(2, ("wheel",))
        for i in range(3000):
            _, x, z, _ = g._put_chip(g.rng.uniform(-90, 90), g.rng.uniform(-90, 90), 1)
            r = math.hypot(x, z)
            self.assertTrue(a["hub"] + 1.5 < r < a["radius"] - 1.5, (x, z))
            for p in range(a["posts"]):
                t = 2 * math.pi * p / a["posts"]
                self.assertGreater(math.hypot(x - a["posts_at"] * math.sin(t), z - a["posts_at"] * math.cos(t)), a["post_r"] + 1)

    def test_the_table_is_topped_up_and_the_jackpot_drops(self):
        g = game(2, ("wheel",), secs=60)
        for cid in list(g.chips)[:5]:
            say(g, 3, "$", 0, cid)
        g.events = []
        g.tick(4, g.rng)
        self.assertEqual(len(g.chips), CHIPS_OUT - 5)
        g.tick(6, g.rng)
        self.assertEqual(len(g.chips), CHIPS_OUT)
        g.events = []
        jackpots = 0
        for t in range(6, 60):
            g.tick(t, g.rng)
        jackpots = [e for e in g.events if e[0] == "+" and e[2]]
        self.assertEqual(len(jackpots), int((60 - 4 - 0.1) // JACKPOT_EVERY))
        self.assertEqual(jackpots[0][1][0][3], JACKPOT)


class Points(unittest.TestCase):
    def test_places_and_bonuses(self):
        g = game(4, laps=1)
        t = {k: drive(g, k, 12 if k < 2 else 9 - k, gap=GAP * (1.2 - k * 0.1)) for k in range(4)}
        g.karts[3]["hits"] = 4
        g.resolve(g.rng)
        self.assertEqual(g.phase, "results")
        rows = g.results
        self.assertEqual([r["id"] for r in rows], ["p1", "p0", "p2", "p3"])
        self.assertLess(t[1], t[0])
        self.assertEqual([r["gained"] for r in rows], [POINTS[0] + BONUS, POINTS[1], POINTS[2], POINTS[3] + BONUS])
        self.assertEqual([r["bonus"] for r in rows], [["lap"], [], [], ["hits"]])
        g.resolve(g.rng)
        self.assertEqual((g.phase, g.winners), ("over", ["p1"]))

    def test_a_tie_and_an_abandoned_grand_prix(self):
        g = game(2, ("cardroom", "study"))
        drive(g, 0, 12)
        for _ in range(4):
            g.resolve(g.rng)
        self.assertEqual((g.heat, g.phase), (2, "race"))
        for e in g.entrants:
            e.update(points=0, wins=0)
        g.karts[0]["hits"] = g.karts[1]["hits"] = 0
        g.abort()
        self.assertEqual(g.winners, [])

    def test_a_robot_can_win(self):
        g = game(1, fill=3)
        drive(g, 2, 12)
        g.resolve(g.rng)
        g.resolve(g.rng)
        self.assertTrue(g.winner.startswith("bot:"))


class Lies(unittest.TestCase):
    """Whatever a browser sends, the referee neither falls over nor lets it leak into the scores."""

    def test_numbers(self):
        for bad in (float("nan"), float("inf"), -float("inf"), 10 ** 400, -10 ** 400, True, "1", None, [], 5.01):
            self.assertIsNone(number(bad, 0, 5), bad)
        self.assertEqual(number(5, 0, 5), 5.0)

    def test_noise(self):
        rng = random.Random(9)
        junk = [None, True, False, -1, 0, 1, 2, 3, 7, 1.5, float("nan"), float("inf"), 10 ** 400, "", "S", "D", "C", "H", "x" * 50, [], [1], [[]], {}, {"a": 1}]
        for programme in ("cardroom", "wheel"):
            g = game(4, (programme,), fill=6, laps=3)
            t = 0.0
            for i in range(20000):
                t += rng.uniform(0, 0.02)
                if rng.random() < 0.02:
                    k = rng.randrange(6)
                    g.karts[k]["hand"] = "".join(rng.choices("DSCH", k=rng.randrange(4)))
                item = [rng.choice(["g", "c", "p", "h", "$", "!", "o", "f", None, 3, "gg"]), rng.choice([0, 1, 2, 3, 5, *junk]), *rng.choices(junk, k=rng.randrange(10))]
                g.claim(rng.choice([item, item, item, rng.choice(junk)]), t, g.rng, lambda k: k < 4)
                if i % 60 == 0:
                    g.tick(t, g.rng)
            for k, c in enumerate(g.karts):
                self.assertLessEqual(len(c["hand"]), 3)
                self.assertGreaterEqual(c["purse"], 0)
                if programme == "cardroom":
                    self.assertLessEqual(c["gates"], t / (CIRCUITS["cardroom"]["length"] / 12 / 58) + 1)
            self.assertLessEqual(len(g.shots), 6 * MAX_TRAPS + 60)
            json.dumps(g.view("p0"), allow_nan=False)
            json.dumps(g.events, allow_nan=False)

    def test_saving(self):
        g = game(3, ("cardroom", "wheel"), fill=5)
        drive(g, 0, 4)
        d = json.loads(json.dumps(g.to_dict(), allow_nan=False))
        h = Game.from_dict(d)
        h.restart_heat(random.Random(1))
        self.assertEqual((h.phase, h.heat, len(h.karts)), ("load", 1, 5))
        self.assertTrue(all(c["gates"] == 0 for c in h.karts))
        self.assertEqual([e["id"] for e in h.entrants], [e["id"] for e in g.entrants])


if __name__ == "__main__":
    unittest.main()
