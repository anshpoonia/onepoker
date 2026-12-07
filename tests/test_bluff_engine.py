import json
import random
import unittest

from felt import fairness
from felt.cards import full_deck
from games.bluff.engine import BluffError, Game


def new(n=4, play_to_last=True, seed=1, deck=None):
    return Game.start([(f"p{i}", i) for i in range(n)], play_to_last=play_to_last, rng=random.Random(seed), deck=deck)


def rig(g: Game, *hands, lead=0):
    """Give players exact hands and put ``lead`` on a fresh lead (tests only)."""
    for p, cards in zip(g.players, hands):
        p.cards = list(cards)
    g.turn = lead
    g.rank = None
    g.pile = []
    g.last = None
    g.passes = 0


def cards_of(g, i):
    return g.players[i].cards


class Dealing(unittest.TestCase):
    def test_even_deal_and_hidden_leftovers(self):
        for n, per, hidden in ((2, 26, 0), (3, 17, 1), (4, 13, 0), (5, 10, 2), (7, 7, 3), (10, 5, 2)):
            g = new(n)
            self.assertEqual([len(p.cards) for p in g.players], [per] * n)
            self.assertEqual(len(g.hidden), hidden)
            everything = [c for p in g.players for c in p.cards] + g.hidden
            self.assertEqual(sorted(everything), sorted(full_deck()))
            self.assertEqual(g.total_cards(), 52)

    def test_ace_of_spades_leads(self):
        for seed in range(20):
            g = new(5, seed=seed)
            if g.ace_led:
                self.assertIn("As", g.player(g.first).cards)
                self.assertEqual(g.players[g.turn].id, g.first)

    def test_hidden_ace_of_spades_picks_a_random_leader(self):
        deck = [c for c in full_deck() if c != "As"] + ["As"]  # last card -> hidden with 5 players
        leaders = set()
        for seed in range(30):
            g = new(5, seed=seed, deck=deck)
            self.assertFalse(g.ace_led)
            self.assertIn("As", g.hidden)
            leaders.add(g.first)
        self.assertGreater(len(leaders), 2)


class Moves(unittest.TestCase):
    def test_lead_rules(self):
        g = new(3)
        rig(g, ["7s", "7h", "2c"], ["9d", "Kc"], ["3h", "3d"])
        with self.assertRaises(BluffError):
            g.pass_turn("p0")  # the leader can't pass
        with self.assertRaises(BluffError):
            g.play("p0", ["7s"])  # must name a rank
        with self.assertRaises(BluffError):
            g.play("p0", ["7s"], "Z")
        with self.assertRaises(BluffError):
            g.play("p0", ["Ah"], "A")  # not in hand
        with self.assertRaises(BluffError):
            g.play("p0", ["7s", "7s"], "7")
        with self.assertRaises(BluffError):
            g.play("p0", [], "7")
        with self.assertRaises(BluffError):
            g.play("p1", ["9d"], "9")  # not their turn
        g.play("p0", ["7s", "2c"], "7")  # a lie, and that's allowed
        self.assertEqual(g.rank, "7")
        self.assertEqual(g.players[g.turn].id, "p1")
        with self.assertRaises(BluffError):
            g.play("p1", ["9d"], "9")  # rank is locked for the round
        g.play("p1", ["9d"])  # claims a seven
        self.assertEqual(g.pile[-1]["rank"], "7")
        self.assertEqual(g.actions[-1], {"pid": "p1", "act": "play", "n": 1, "rank": "7"})

    def test_truthful_play_called_caller_picks_up_and_honest_player_leads(self):
        g = new(3)
        rig(g, ["7s", "7h", "2c", "4d"], ["9d", "Kc", "5s"], ["3h", "3d", "8c"])
        g.play("p0", ["2c"], "7")  # lie (never checked: only the latest play is)
        g.play("p1", ["9d"])  # lie
        g.play("p2", ["3h"])  # lie
        g.play("p0", ["7s", "7h"])  # truth
        r = g.call_bluff("p1")
        self.assertTrue(r["truthful"])
        self.assertEqual(r["taker"], "p1")
        self.assertEqual(r["count"], 5)
        self.assertEqual(sorted(cards_of(g, 1)), sorted(["Kc", "5s", "2c", "9d", "3h", "7s", "7h"]))
        self.assertEqual(g.phase, "reveal")
        self.assertIsNone(g.on_clock())
        g.advance()
        self.assertEqual((g.players[g.turn].id, g.rank), ("p0", None))

    def test_lie_called_liar_picks_up_and_caller_leads(self):
        g = new(3)
        rig(g, ["7s", "2c"], ["9d", "Kc", "5s"], ["3h", "3d"])
        g.play("p0", ["7s", "2c"], "7")
        r = g.call_bluff("p1")
        self.assertFalse(r["truthful"])
        self.assertEqual(r["taker"], "p0")
        self.assertEqual(sorted(cards_of(g, 0)), ["2c", "7s"])
        g.advance()
        self.assertEqual(g.players[g.turn].id, "p1")

    def test_passes_can_still_call_after_others_pass(self):
        g = new(3)
        rig(g, ["7s", "2c"], ["9d", "Kc"], ["3h", "3d"])
        g.play("p0", ["2c"], "7")
        g.pass_turn("p1")
        self.assertTrue(g.legal(g.turn)["call"])
        r = g.call_bluff("p2")
        self.assertEqual(r["taker"], "p0")

    def test_full_circle_of_passes_discards_the_pile(self):
        g = new(4)
        rig(g, ["7s", "2c", "4d"], ["9d", "Kc"], ["3h", "3d"], ["5c", "6c"])
        g.play("p0", ["7s"], "7")
        g.pass_turn("p1")
        g.play("p2", ["3h"])  # resets the circle
        g.pass_turn("p3")
        g.pass_turn("p0")
        self.assertEqual(g.players[g.turn].id, "p1")
        g.pass_turn("p1")  # everyone after p2 passed -> pile gone, p2 leads
        self.assertEqual(g.burned, 2)
        self.assertEqual(g.pile, [])
        self.assertIsNone(g.rank)
        self.assertEqual(g.players[g.turn].id, "p2")
        self.assertEqual(g.round, 2)

    def test_cant_call_your_own_play_or_nothing(self):
        g = new(2)
        rig(g, ["7s", "2c"], ["9d", "Kc"])
        with self.assertRaises(BluffError):
            g.call_bluff("p0")
        g.play("p0", ["7s"], "7")
        self.assertFalse(g.legal(0)["call"])


class GoingOut(unittest.TestCase):
    def test_last_play_must_survive_a_call(self):
        g = new(3)
        rig(g, ["7s"], ["9d", "Kc"], ["3h", "3d"])
        g.play("p0", ["7s"], "7")
        self.assertEqual(g.players[0].place, None, "not out until the play survives")
        g.call_bluff("p1")  # it was true -> p0 is out
        self.assertEqual(g.players[0].place, 1)
        self.assertEqual(g.places, ["p0"])
        self.assertEqual(sorted(cards_of(g, 1)), ["7s", "9d", "Kc"])
        g.advance()
        self.assertEqual(g.players[g.turn].id, "p1", "next after the finisher leads")

    def test_caught_lying_on_the_last_cards(self):
        g = new(3)
        rig(g, ["2s"], ["9d", "Kc"], ["3h", "3d"])
        g.play("p0", ["2s"], "7")
        g.call_bluff("p1")
        self.assertIsNone(g.players[0].place)
        self.assertEqual(cards_of(g, 0), ["2s"])

    def test_played_over_or_passed_around_confirms_the_finish(self):
        g = new(3)
        rig(g, ["2s"], ["9d", "Kc"], ["3h", "3d"])
        g.play("p0", ["2s"], "7")
        g.play("p1", ["9d"])
        self.assertEqual(g.players[0].place, 1)
        g2 = new(3)
        rig(g2, ["2s"], ["9d", "Kc"], ["3h", "3d"])
        g2.play("p0", ["2s"], "7")
        g2.pass_turn("p1")
        g2.pass_turn("p2")
        self.assertEqual(g2.players[0].place, 1)
        self.assertEqual(g2.players[g2.turn].id, "p1")

    def test_first_out_wins_mode(self):
        g = new(3, play_to_last=False)
        rig(g, ["7s"], ["9d", "Kc"], ["3h", "3d"])
        g.play("p0", ["7s"], "7")
        g.pass_turn("p1")
        g.pass_turn("p2")
        self.assertEqual((g.phase, g.winner), ("over", "p0"))
        self.assertEqual(g.placings()[0], "p0")

    def test_play_until_one_is_left(self):
        g = new(3, play_to_last=True)
        rig(g, ["7s"], ["9d"], ["3h", "3d", "4c"])
        g.play("p0", ["7s"], "7")
        g.play("p1", ["9d"])  # p0 out (1st)
        self.assertEqual(g.places, ["p0"])
        g.pass_turn("p2")  # circle complete -> p1 out (2nd), p2 last
        self.assertEqual((g.phase, g.places, g.winner), ("over", ["p0", "p1", "p2"], "p0"))
        self.assertEqual(g.players[2].place, 3)


class Leaving(unittest.TestCase):
    def test_leaver_on_turn_and_leaver_on_top(self):
        g = new(4)
        rig(g, ["7s", "2c"], ["9d", "Kc"], ["3h", "3d"], ["5c", "6c"])
        g.play("p0", ["7s"], "7")
        self.assertTrue(g.remove("p1"))  # on turn
        self.assertEqual(g.players[g.turn].id, "p2")
        self.assertEqual(g.gone, 2)
        g.play("p2", ["3h"])
        g.remove("p2")  # their play is on top -> round voided
        self.assertEqual(g.pile, [])
        self.assertIsNone(g.rank)
        self.assertEqual(g.players[g.turn].id, "p3")
        g.remove("p3")
        g.remove("p0")
        self.assertEqual(g.phase, "over")

    def test_leaving_can_complete_a_pass_circle(self):
        g = new(4)
        rig(g, ["7s", "2c"], ["9d", "Kc"], ["3h", "3d"], ["5c", "6c"])
        g.play("p0", ["7s"], "7")
        g.pass_turn("p1")
        g.pass_turn("p2")
        g.remove("p3")  # the only one left to respond
        self.assertEqual(g.players[g.turn].id, "p0")
        self.assertIsNone(g.rank)

    def test_last_one_standing_wins_if_nobody_finished(self):
        g = new(3)
        g.remove("p1")
        g.remove("p2")
        self.assertEqual((g.phase, g.winner), ("over", "p0"))


class Views(unittest.TestCase):
    def test_hands_and_pile_stay_secret(self):
        g = new(4)
        lead = g.players[g.turn]
        g.play(lead.id, lead.cards[:2], "K")
        for viewer in ("p0", "p1", "p2", "p3", None):
            v = g.view(viewer)
            blob = json.dumps(v)
            for p in g.players:
                if p.id != viewer:
                    for c in p.cards:
                        self.assertNotIn(f'"{c}"', blob)
            for c in g.pile[0]["cards"]:
                self.assertNotIn(f'"{c}"', blob, "pile cards are face down")
            self.assertNotIn("fairness", v)
            self.assertNotIn("hidden", v)

    def test_game_over_reveals_everything_verifiably(self):
        g = new(5, play_to_last=False)
        while g.phase != "over":
            if g.phase == "reveal":
                g.advance()
            else:
                g.auto_move()
        v = g.view("p1")
        f = v["fairness"]
        self.assertTrue(fairness.verify(f["root"], f["hashes"], f["revealed"]))
        self.assertEqual(f["root"], v["commitment"])
        self.assertEqual(len(v["hidden"]), 2)
        self.assertEqual(v["hidden"], g.deck[50:])
        bad = [dict(r) for r in f["revealed"]]
        bad[0]["card"], bad[1]["card"] = bad[1]["card"], bad[0]["card"]
        self.assertFalse(fairness.verify(f["root"], f["hashes"], bad))

    def test_serialization_round_trip(self):
        g = new(4)
        lead = g.players[g.turn]
        g.play(lead.id, lead.cards[:3], "Q")
        g2 = Game.from_dict(json.loads(json.dumps(g.to_dict())))
        self.assertEqual(g2.view("p1"), g.view("p1"))
        g2.call_bluff(g2.players[g2.turn].id)
        self.assertEqual(g2.phase, "reveal")


class Fuzz(unittest.TestCase):
    def check(self, g: Game):
        self.assertEqual(g.total_cards(), 52, "every card is somewhere")
        seen = [c for p in g.players for c in p.cards] + [c for pl in g.pile for c in pl["cards"]] + g.hidden
        self.assertEqual(len(seen), len(set(seen)), "no card is in two places")
        pending = [i for i in range(len(g.players)) if g._pending(i)]
        self.assertLessEqual(len(pending), 1)
        if pending:
            self.assertEqual(pending[0], g.last, "only the latest player can be waiting to go out")
        if g.phase == "play":
            self.assertTrue(g._can_turn(g.turn), "whoever is on the clock can act")
            self.assertNotEqual(g.turn, g.last)
            self.assertEqual(g.rank is None, not g.pile)
        places = [p.place for p in g.players if p.place is not None]
        self.assertEqual(sorted(places), list(range(1, len(places) + 1)))

    def test_random_games(self):
        rng = random.Random(4242)
        for game in range(250):
            n = rng.randint(2, 8)
            g = Game.start([(f"p{i}", i) for i in range(n)], play_to_last=rng.random() < 0.6, rng=rng)
            steps = 0
            while g.phase != "over":
                steps += 1
                self.assertLess(steps, 6000, "game must finish")
                if rng.random() < 0.1:
                    g = Game.from_dict(json.loads(json.dumps(g.to_dict())))
                if g.phase == "reveal":
                    g.advance(rng)
                    self.check(g)
                    continue
                if rng.random() < 0.004:
                    g.remove(rng.choice([p.id for p in g.players if not p.left]))
                    self.check(g)
                    continue
                actor = g.players[g.turn]
                # Illegal moves change nothing.
                snap = json.dumps(g.to_dict())
                other = next(p for p in g.players if p is not actor)
                for bad in (lambda: g.play(other.id, other.cards[:1] or ["2c"], "5"),
                            lambda: g.play(actor.id, ["Zz"], "5"),
                            lambda: g.pass_turn(actor.id) if g.rank is None else g.play(actor.id, [], None)):
                    with self.assertRaises(BluffError):
                        bad()
                    self.assertEqual(json.dumps(g.to_dict()), snap)
                legal = g.legal(g.turn)
                roll = rng.random()
                late = steps > 400  # wind down with honest play so every game ends
                if late:
                    g.auto_move()
                elif legal["call"] and roll < 0.2:
                    g.call_bluff(actor.id)
                elif legal["pass"] and (roll < 0.55 or not legal["play"]):
                    if not legal["play"]:
                        with self.assertRaises(BluffError):
                            g.play(actor.id, actor.cards[:1], None)
                    g.pass_turn(actor.id)
                else:
                    k = rng.randint(1, min(4, len(actor.cards)))
                    chosen = rng.sample(actor.cards, k)
                    g.play(actor.id, chosen, rng.choice("23456789TJQKA") if legal["lead"] else None)
                self.check(g)
            self.assertTrue(g.winner is None or g.winner == g.places[0])
            self.assertEqual(sorted(g.placings()), sorted(p.id for p in g.players))
            if g.play_to_last and not any(p.left for p in g.players):
                self.assertEqual(len(g.places), n, "everyone gets a place")


class PassedPlayers(unittest.TestCase):
    """Pass once and you can only call bluff (or pass) for the rest of the round."""

    def setUp(self):
        deck = [f"{r}{s}" for r in "23456789TJQKA" for s in "shdc"]
        self.g = Game.start([("a", 0), ("b", 1), ("c", 2)], rng=random.Random(1), deck=deck)
        g = self.g
        g.players[g.turn].cards  # whoever leads
        self.order = [g.players[(g.turn + k) % 3].id for k in range(3)]

    def lead(self, pid):
        p = self.g.player(pid)
        self.g.play(pid, p.cards[:1], p.cards[0][0])

    def test_passed_player_cannot_play_but_can_call(self):
        g = self.g
        x, y, z = self.order
        self.lead(x)
        g.play(y, g.player(y).cards[:1])
        g.pass_turn(z)
        self.assertEqual(g.view()["passed"], [z])
        g.play(x, g.player(x).cards[:2])
        g.pass_turn(y)
        self.assertEqual(g.players[g.turn].id, z)
        legal = g.legal(g.turn)
        self.assertFalse(legal["play"])
        self.assertTrue(legal["passed"])
        self.assertTrue(legal["call"])
        self.assertEqual(legal["max"], 0)
        snap = json.dumps(g.to_dict())
        with self.assertRaises(BluffError):
            g.play(z, g.player(z).cards[:1])
        self.assertEqual(json.dumps(g.to_dict()), snap)
        g.call_bluff(z)
        self.assertEqual(g.phase, "reveal")
        g.advance()
        self.assertEqual(g.passed, [], "a new round wipes the slate")

    def test_full_circle_still_closes_the_round(self):
        g = self.g
        x, y, z = self.order
        self.lead(x)
        g.pass_turn(y)
        g.play(z, g.player(z).cards[:1])
        g.pass_turn(x)
        self.assertEqual(g.players[g.turn].id, y)
        g.pass_turn(y)  # y had passed already: back round to z, who played last
        self.assertEqual(g.round, 2)
        self.assertEqual(g.players[g.turn].id, z, "the last player to put cards down leads")
        self.lead(z)
        g.play(x, g.player(x).cards[:1])  # a fresh round: everyone may play again
        g.play(y, g.player(y).cards[:1])


if __name__ == "__main__":
    unittest.main()
