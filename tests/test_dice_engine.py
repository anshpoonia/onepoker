import json
import random
import unittest

from felt import fairness
from games.dice.engine import DiceError, Match


def rig(m: Match, *hands):
    """Overwrite this round's dice (tests only — breaks the fairness commitment)."""
    for cup, dice in zip(m.players, hands):
        cup.dice = list(dice)
        cup.count = len(dice)


def new(n=3, dice=5, wild=True, spot=True, seed=1, first=0):
    return Match.start([(f"p{i}", i) for i in range(n)], dice, wild, spot, rng=random.Random(seed), first=first)


class Bidding(unittest.TestCase):
    def test_first_player_opens_and_turn_passes_clockwise(self):
        m = new(3, first=1)
        self.assertEqual(m.turn, 1)
        m.bid_on("p1", 2, 3)
        self.assertEqual(m.turn, 2)
        m.bid_on("p2", 2, 4)
        self.assertEqual(m.turn, 0)
        with self.assertRaises(DiceError):
            m.bid_on("p1", 5, 5)  # not your turn

    def test_raise_rules_without_wilds(self):
        m = new(2, wild=False)
        m.bid_on("p0", 3, 4)
        self.assertEqual(m.min_quantity(5), 3)
        self.assertEqual(m.min_quantity(4), 4)
        self.assertEqual(m.min_quantity(2), 4)
        self.assertEqual(m.min_quantity(1), 4)
        with self.assertRaises(DiceError):
            m.bid_on("p1", 3, 3)
        with self.assertRaises(DiceError):
            m.bid_on("p1", 3, 4)
        m.bid_on("p1", 3, 6)

    def test_wild_ones_bidding(self):
        m = new(3, wild=True)
        self.assertIsNone(m.min_quantity(1), "can't open on wild 1s")
        with self.assertRaises(DiceError):
            m.bid_on("p0", 2, 1)
        m.bid_on("p0", 7, 4)
        self.assertEqual(m.min_quantity(1), 4)  # ceil(7 / 2)
        m.bid_on("p1", 4, 1)
        self.assertEqual(m.min_quantity(1), 5)
        self.assertEqual(m.min_quantity(6), 9)  # 2 * 4 + 1
        self.assertEqual(m.min_quantity(2), 9)
        with self.assertRaises(DiceError):
            m.bid_on("p2", 8, 6)
        m.bid_on("p2", 9, 2)

    def test_quantity_capped_at_dice_on_table(self):
        m = new(2, dice=2)  # 4 dice in play
        with self.assertRaises(DiceError):
            m.bid_on("p0", 5, 3)
        m.bid_on("p0", 4, 6)
        self.assertIsNone(m.min_quantity(6))
        self.assertEqual(m.min_quantity(1), 2)
        legal = m.legal(m.turn)
        self.assertIsNone(legal["min"]["5"])
        self.assertTrue(legal["liar"])

    def test_bad_inputs(self):
        m = new(2)
        for q, f in ((0, 3), (2, 0), (2, 7), ("2", 3), (2, None), (True, 3), (2.0, 3)):
            with self.assertRaises(DiceError):
                m.bid_on("p0", q, f)
        with self.assertRaises(DiceError):
            m.challenge("p0")  # nothing to challenge yet
        with self.assertRaises(DiceError):
            m.call_spot_on("p0")


class Resolution(unittest.TestCase):
    def test_liar_when_bid_holds_caller_loses(self):
        m = new(2, wild=True)
        rig(m, [4, 4, 1, 2, 3], [4, 6, 6, 5, 2])
        m.bid_on("p0", 4, 4)  # 4,4,1(wild),4 = 4 -> true
        r = m.challenge("p1")
        self.assertEqual(r["actual"], 4)
        self.assertFalse(r["success"])
        self.assertEqual(r["pid"], "p1")
        self.assertEqual([p.count for p in m.players], [5, 4])
        self.assertEqual(m.phase, "reveal")
        m.next_round(random.Random(0))
        self.assertEqual(m.players[m.turn].id, "p1", "loser opens the next round")
        self.assertEqual(m.total_dice(), 9)

    def test_liar_when_bid_fails_bidder_loses(self):
        m = new(2, wild=False)
        rig(m, [4, 4, 1, 2, 3], [4, 6, 6, 5, 2])
        m.bid_on("p0", 4, 4)  # no wilds: three 4s -> false
        r = m.challenge("p1")
        self.assertEqual(r["actual"], 3)
        self.assertTrue(r["success"])
        self.assertEqual(r["pid"], "p0")
        self.assertEqual([p.count for p in m.players], [4, 5])

    def test_ones_bid_counts_only_ones(self):
        m = new(2, wild=True)
        rig(m, [1, 1, 5, 5, 5], [1, 5, 5, 6, 6])
        m.bid_on("p0", 2, 5)
        m.bid_on("p1", 3, 1)
        r = m.challenge("p0")
        self.assertEqual(r["actual"], 3)
        self.assertFalse(r["wild"])
        self.assertEqual(r["pid"], "p0")

    def test_spot_on_exact_wins_a_die_but_not_above_start(self):
        m = new(2, wild=False)
        rig(m, [3, 3, 2, 2], [3, 6, 6, 6, 6])
        m.bid_on("p0", 3, 3)
        r = m.call_spot_on("p1")
        self.assertTrue(r["success"])
        self.assertEqual(r["delta"], 0, "already at five dice")
        m2 = new(2, wild=False, first=1)
        rig(m2, [3, 3, 2, 2, 5], [3, 6, 6, 6])
        m2.bid_on("p1", 3, 3)
        r = m2.call_spot_on("p0")
        self.assertEqual((r["pid"], r["delta"]), ("p0", 0))
        m3 = new(2, wild=False, first=1)
        rig(m3, [3, 3, 2, 2], [3, 6, 6, 6, 1])
        m3.bid_on("p1", 3, 3)
        r = m3.call_spot_on("p0")
        self.assertEqual((r["pid"], r["delta"]), ("p0", 1))
        self.assertEqual(m3.players[0].count, 5)

    def test_spot_on_miss_costs_the_caller(self):
        m = new(2, wild=False)
        rig(m, [3, 3, 3, 2, 2], [3, 6, 6, 6, 6])
        m.bid_on("p0", 3, 3)
        r = m.call_spot_on("p1")
        self.assertFalse(r["success"])
        self.assertEqual((r["pid"], r["delta"]), ("p1", -1))

    def test_spot_on_can_be_disabled(self):
        m = new(2, spot=False)
        m.bid_on("p0", 1, 3)
        self.assertFalse(m.legal(m.turn)["spot"])
        with self.assertRaises(DiceError):
            m.call_spot_on("p1")

    def test_elimination_and_winner(self):
        m = new(3, dice=1, wild=False, first=0)
        rig(m, [2], [3], [4])
        m.bid_on("p0", 1, 5)
        r = m.challenge("p1")  # no 5s -> p0 loses their only die
        self.assertTrue(r["out"])
        m.next_round(random.Random(1))
        self.assertEqual(m.players[m.turn].id, "p1", "next live player opens after a knockout")
        rig(m, [], [3], [4])
        m.players[0].out = True
        m.bid_on("p1", 1, 6)
        m.challenge("p2")  # p1 out
        self.assertEqual(m.winner, "p2")
        m.next_round(random.Random(2))
        self.assertEqual(m.phase, "over")
        self.assertEqual(m.placings(), ["p2", "p1", "p0"])


class LeavingAndViews(unittest.TestCase):
    def test_leaving_mid_round_voids_and_rerolls(self):
        m = new(3, first=0)
        m.bid_on("p0", 2, 3)
        rnd = m.round
        self.assertTrue(m.remove("p1", random.Random(3)))
        self.assertEqual(m.round, rnd + 1)
        self.assertIsNone(m.bid)
        self.assertEqual(m.total_dice(), 10)
        self.assertEqual(m.players[m.turn].id, "p2", "the player whose turn it was keeps the lead")
        self.assertTrue(m.remove("p2", random.Random(3)))
        self.assertEqual((m.phase, m.winner), ("over", "p0"))
        self.assertFalse(m.remove("p0", random.Random(3)))

    def test_view_hides_other_cups_until_reveal(self):
        m = new(3)
        for viewer in ("p0", "p1", "p2", None):
            v = m.view(viewer)
            for p in v["players"]:
                if p["id"] == viewer:
                    self.assertEqual(len(p["dice"]), 5)
                else:
                    self.assertIsNone(p["dice"])
            self.assertNotIn("fairness", v)
        m.bid_on("p0", 1, 2)
        m.challenge("p1")
        v = m.view("p2")
        self.assertTrue(all(len(p["dice"]) == 5 for p in v["players"]))
        f = v["fairness"]
        self.assertTrue(fairness.verify(f["root"], f["hashes"], f["revealed"]))
        self.assertEqual(len(f["revealed"]), 3)
        self.assertEqual(f["root"], v["commitment"])

    def test_tampered_reveal_fails_verification(self):
        m = new(2)
        m.bid_on("p0", 1, 2)
        m.challenge("p1")
        f = m.fairness_reveal()
        bad = [dict(r) for r in f["revealed"]]
        bad[0]["value"] = bad[0]["value"][:-1] + ("1" if bad[0]["value"][-1] != "1" else "2")
        self.assertFalse(fairness.verify(f["root"], f["hashes"], bad))

    def test_serialization_round_trip(self):
        m = new(4)
        m.bid_on("p0", 2, 5)
        m.bid_on("p1", 3, 5)
        blob = json.dumps(m.to_dict())
        m2 = Match.from_dict(json.loads(blob))
        self.assertEqual(m2.view("p2"), m.view("p2"))
        m2.challenge("p2")
        self.assertEqual(m2.phase, "reveal")


class Fuzz(unittest.TestCase):
    def test_random_games(self):
        rng = random.Random(1234)
        for g in range(400):
            n = rng.randint(2, 7)
            start = rng.randint(1, 6)
            m = Match.start([(f"p{i}", i * 2) for i in range(n)], start, rng.random() < 0.6, rng.random() < 0.6,
                            rng=rng)
            rounds = 0
            while m.phase != "over":
                rounds += 1
                self.assertLess(rounds, n * start * 3 + 10, "game must terminate")
                if rng.random() < 0.3:  # save/restore mid-game
                    m = Match.from_dict(json.loads(json.dumps(m.to_dict())))
                if rng.random() < 0.02 and len(m.live()) > 2:
                    m.remove(rng.choice(m.live()).id, rng)
                    continue
                self.assertEqual(m.phase, "bidding")
                before = m.total_dice()
                live_before = len(m.live())
                for p in m.players:
                    self.assertEqual(len(p.dice), 0 if p.out else p.count)
                    self.assertTrue(0 <= p.count <= start)
                last = None
                steps = 0
                while m.phase == "bidding":
                    steps += 1
                    self.assertLess(steps, 500)
                    actor = m.players[m.turn]
                    self.assertFalse(actor.out)
                    # Illegal moves never change anything.
                    snap = json.dumps(m.to_dict())
                    other = next(p for p in m.players if p is not actor)
                    for bad in (lambda: m.bid_on(other.id, 1, 2), lambda: m.bid_on(actor.id, 0, 2),
                                lambda: m.bid_on(actor.id, m.total_dice() + 1, 6)):
                        with self.assertRaises(DiceError):
                            bad()
                        self.assertEqual(json.dumps(m.to_dict()), snap)
                    roll = rng.random()
                    if m.bid is not None and roll < 0.25:
                        m.challenge(actor.id)
                    elif m.bid is not None and m.spot_on and roll < 0.3:
                        m.call_spot_on(actor.id)
                    elif roll < 0.4:
                        m.auto_move()
                    else:
                        options = [(f, m.min_quantity(f)) for f in range(1, 7) if m.min_quantity(f) is not None]
                        if not options:
                            m.challenge(actor.id)
                            continue
                        face, mq = rng.choice(options)
                        q = rng.randint(mq, min(m.total_dice(), mq + 2))
                        m.bid_on(actor.id, q, face)
                        if last is not None:
                            self.assertNotEqual((q, face), last)
                        last = (q, face)
                r = m.result
                self.assertEqual(m.phase, "reveal")
                self.assertEqual(r["actual"], sum(m.matching(d, r["bid"][1]) for d in r["dice"].values()))
                after = m.total_dice()
                self.assertEqual(after - before, r["delta"])
                self.assertIn(r["delta"], (-1, 0, 1))
                if r["kind"] == "liar":
                    self.assertEqual(r["delta"], -1)
                    loser = r["caller"] if r["actual"] >= r["bid"][0] else r["bidder"]
                    self.assertEqual(r["pid"], loser)
                self.assertEqual(len(m.live()), live_before - (1 if r["out"] else 0))
                f = m.fairness_reveal()
                self.assertTrue(fairness.verify(f["root"], f["hashes"], f["revealed"]))
                m.next_round(rng)
            self.assertIsNotNone(m.winner)
            self.assertEqual(len(m.live()), 1)
            self.assertEqual(m.live()[0].id, m.winner)
            self.assertEqual(sorted(m.placings()), sorted(p.id for p in m.players))
            self.assertEqual(m.placings()[0], m.winner)

    def test_auto_move_always_progresses(self):
        rng = random.Random(9)
        for _ in range(300):
            m = Match.start([(f"p{i}", i) for i in range(rng.randint(2, 8))], rng.randint(1, 5),
                            rng.random() < 0.5, True, rng=rng)
            for _ in range(10_000):
                if m.phase == "over":
                    break
                if m.phase == "reveal":
                    m.next_round(rng)
                    continue
                seq = m.seq
                m.auto_move()
                self.assertGreater(m.seq, seq)
            self.assertEqual(m.phase, "over")


if __name__ == "__main__":
    unittest.main()
