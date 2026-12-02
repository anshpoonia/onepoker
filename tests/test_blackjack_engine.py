import json
import random
import unittest

from felt import fairness
from felt.cards import full_deck
from games.blackjack.engine import (BlackjackError, Round, Shoe, hand_value, is_natural)


def rig_shoe(order, decks=1, penetration=75):
    """A shoe whose first cards are exactly ``order`` (the rest follow in any order)."""
    pool = full_deck() * decks
    for c in order:
        pool.remove(c)
    cards = list(order) + pool
    salts, hashes, root = fairness.commit(cards)
    comp = {}
    for c in cards:
        comp[c[0]] = comp.get(c[0], 0) + 1
    return Shoe(decks=decks, penetration=penetration, cards=cards, salts=salts, hashes=hashes, root=root,
                composition=comp, seen={})


def deal(order, players=1, bets=None, stacks=None, decks=1, **rules):
    """Deal order: one card to each player, dealer up, second card to each, dealer hole, then draws."""
    bets = bets or [100] * players
    stacks = stacks or [1000] * players
    entrants = [(f"p{i}", i, stacks[i], bets[i]) for i in range(players)]
    return Round.start(1, entrants, rig_shoe(order, decks), rules)


def spot(r, i=0):
    return r.spots[i]


def finish(r):
    while r.phase == "dealer":
        r.dealer_step()


class Values(unittest.TestCase):
    def test_totals(self):
        self.assertEqual(hand_value(["Ah", "6c"]), (17, True))
        self.assertEqual(hand_value(["Ah", "6c", "9d"]), (16, False))
        self.assertEqual(hand_value(["Ah", "Ad", "9c"]), (21, True))
        self.assertEqual(hand_value(["Kh", "Qd", "2c"]), (22, False))
        self.assertEqual(hand_value(["Ah", "Ad"]), (12, True))
        self.assertTrue(is_natural(["Ah", "Kd"]))
        self.assertFalse(is_natural(["Ah", "Kd"], split=True))
        self.assertFalse(is_natural(["7h", "7d", "7c"]))


class Payouts(unittest.TestCase):
    def test_win_lose_push(self):
        # player 20 vs dealer 18
        r = deal(["Kh", "9c", "Qd", "9d"])
        r.stand("p0")
        finish(r)
        self.assertEqual((r.phase, spot(r).hands[0].result, spot(r).stack), ("done", "win", 1100))
        r = deal(["Kh", "9c", "7d", "9d"])  # 17 vs 18
        r.stand("p0")
        finish(r)
        self.assertEqual((spot(r).hands[0].result, spot(r).stack), ("lose", 900))
        r = deal(["Kh", "9c", "8d", "9d"])  # 18 vs 18
        r.stand("p0")
        finish(r)
        self.assertEqual((spot(r).hands[0].result, spot(r).stack), ("push", 1000))

    def test_blackjack_pays_three_to_two(self):
        r = deal(["Ah", "9c", "Kd", "8d"], bets=[100])
        self.assertEqual(r.phase, "dealer", "a natural needs no decisions")
        finish(r)
        self.assertEqual((spot(r).hands[0].result, spot(r).stack), ("blackjack", 1150))
        r = deal(["Ah", "9c", "Kd", "8d"], bets=[25])
        finish(r)
        self.assertEqual(spot(r).stack, 1000 - 25 + 25 + 37, "3:2 rounds down to whole chips")

    def test_dealer_draws_and_busts(self):
        # player 13 stands; dealer 6+T=16 draws K -> 26
        r = deal(["Th", "6c", "3d", "Td", "Kc"])
        r.stand("p0")
        self.assertEqual(r.phase, "dealer")
        self.assertTrue(r.dealer_step())  # reveal
        self.assertTrue(r.dealer_step())  # draw
        self.assertFalse(r.dealer_step())  # settle
        self.assertEqual(hand_value(r.dealer)[0], 26)
        self.assertEqual(spot(r).hands[0].result, "win")

    def test_dealer_does_not_draw_when_everyone_busted(self):
        r = deal(["Th", "6c", "6d", "Td", "Kc", "2h"])
        r.hit("p0")  # 16 + K -> bust
        self.assertEqual(r.phase, "dealer")
        finish(r)
        self.assertEqual(len(r.dealer), 2, "dealer just turns the hole card")
        self.assertEqual(spot(r).stack, 900)

    def test_soft_17_rules(self):
        order = ["Th", "Ac", "9d", "6d", "2c"]  # player 19, dealer A+6 = soft 17, next card 2 (soft 19)
        r = deal(order)
        r.close_insurance()  # ace up: insurance window
        r.stand("p0")
        finish(r)
        self.assertEqual(len(r.dealer), 2, "S17: dealer stands on soft 17")
        self.assertEqual(spot(r).hands[0].result, "win")
        r = deal(order, h17=True)
        r.close_insurance()  # ace up: insurance window
        r.stand("p0")
        finish(r)
        self.assertEqual(len(r.dealer), 3, "H17: dealer hits soft 17")


class Peeking(unittest.TestCase):
    def test_dealer_blackjack_under_a_ten(self):
        r = deal(["9h", "Kc", "8d", "Ad"], players=1)
        self.assertEqual(r.phase, "done")
        self.assertTrue(r.dealer_bj)
        self.assertEqual(spot(r).stack, 900, "only the original bet is lost")

    def test_dealer_blackjack_pushes_player_blackjack(self):
        r = deal(["Ah", "Kc", "Kh", "Ad"], players=1)
        self.assertEqual((r.phase, spot(r).hands[0].result, spot(r).stack), ("done", "push", 1000))

    def test_insurance_pays_two_to_one(self):
        r = deal(["9h", "Ac", "8d", "Kd"], bets=[100])
        self.assertEqual(r.phase, "insurance")
        self.assertEqual(r.legal_for("p0")["insurance"], 50)
        r.insure("p0", True)
        self.assertEqual(r.phase, "done")
        self.assertEqual(spot(r).stack, 1000, "lost 100, insurance won 100 (50 at 2:1)")

    def test_insurance_loses_when_no_blackjack(self):
        r = deal(["9h", "Ac", "Td", "7d"], bets=[100])
        r.insure("p0", True)
        self.assertEqual(r.phase, "play")
        r.stand("p0")
        finish(r)  # 19 vs soft 18
        self.assertEqual(spot(r).stack, 1000 - 50 + 100)

    def test_even_money(self):
        r = deal(["Ah", "Ac", "Kd", "Kc"], bets=[100])
        self.assertTrue(r.legal_for("p0")["even_money"])
        r.insure("p0", True)
        self.assertEqual(spot(r).stack, 1100, "blackjack pushes, insurance pays: even money")

    def test_insurance_window_times_out(self):
        r = deal(["9h", "8h", "Ac", "8d", "7d", "6d"], players=2)
        r.insure("p0", True)
        self.assertEqual(r.phase, "insurance")
        r.close_insurance()
        self.assertEqual(r.phase, "play")
        self.assertFalse(spot(r, 1).insured)


class Moves(unittest.TestCase):
    def test_turn_order_and_validation(self):
        r = deal(["Th", "9h", "6c", "7d", "8d", "Tc", "5s"], players=2)
        with self.assertRaises(BlackjackError):
            r.hit("p1")
        r.hit("p0")  # 17 + 5 = 22 bust
        self.assertEqual(r.on_clock(), "p1")
        with self.assertRaises(BlackjackError):
            r.double("p0")
        r.stand("p1")
        self.assertEqual(r.phase, "dealer")

    def test_double(self):
        r = deal(["5h", "6c", "6d", "Td", "Kc", "Th"])
        self.assertTrue(r.legal_for("p0")["double"])
        r.double("p0")  # 11 + K = 21 for 200
        self.assertEqual(spot(r).hands[0].bet, 200)
        finish(r)  # dealer 16 + T bust
        self.assertEqual(spot(r).stack, 1200)

    def test_cant_double_without_chips_or_after_hitting(self):
        r = deal(["5h", "6c", "2d", "Td", "2c"], stacks=[100], bets=[100])
        self.assertFalse(r.legal_for("p0")["double"])
        with self.assertRaises(BlackjackError):
            r.double("p0")
        r = deal(["5h", "6c", "2d", "Td", "2c"])
        r.hit("p0")
        self.assertFalse(r.legal_for("p0")["double"])

    def test_split_plays_each_hand(self):
        # 8 8 vs dealer 6; hand 1 gets 3 (11), doubles with T; hand 2 gets K (18) and stands
        r = deal(["8h", "6c", "8d", "Td", "3c", "Th", "Kd", "2s"])
        r.split("p0")
        s = spot(r)
        self.assertEqual(len(s.hands), 2)
        self.assertEqual(s.hands[0].cards, ["8h", "3c"])
        self.assertEqual(s.hands[1].cards, ["8d"], "second hand waits for its card")
        self.assertEqual(r.legal_for("p0")["hand"], 0)
        r.double("p0")
        self.assertEqual(s.hands[1].cards, ["8d", "Kd"])
        self.assertEqual(r.legal_for("p0")["hand"], 1)
        r.stand("p0")
        finish(r)  # dealer 16 + 2 = 18
        self.assertEqual([h.result for h in s.hands], ["win", "push"])
        self.assertEqual(s.stack, 1000 + 200)

    def test_split_aces_one_card_each_and_21_is_not_blackjack(self):
        r = deal(["Ah", "9c", "Ad", "8d", "Kh", "Kd"])
        r.close_insurance() if r.phase == "insurance" else None
        r.split("p0")
        s = spot(r)
        self.assertTrue(all(h.done for h in s.hands))
        self.assertEqual(r.phase, "dealer")
        finish(r)  # dealer 17
        self.assertEqual([h.result for h in s.hands], ["win", "win"], "paid 1:1, not 3:2")
        self.assertEqual(s.stack, 1200)

    def test_split_limits(self):
        r = deal(["8h", "6c", "8d", "Td", "8c", "8s"], decks=2)
        r.split("p0")
        r.split("p0")  # first hand got another 8
        self.assertEqual(len(spot(r).hands), 3)
        r = deal(["Kh", "6c", "Qd", "Td"])
        self.assertTrue(r.legal_for("p0")["split"], "equal value splits")
        r = deal(["Kh", "6c", "9d", "Td"])
        self.assertFalse(r.legal_for("p0")["split"])
        with self.assertRaises(BlackjackError):
            r.split("p0")
        r = deal(["8h", "6c", "8d", "Td"], stacks=[150], bets=[100])
        self.assertFalse(r.legal_for("p0")["split"], "not enough chips")

    def test_four_hand_cap(self):
        r = deal(["8h", "6c", "8d", "Td", "8c", "8s", "8h", "2c", "2d", "2h", "2s"], decks=2)
        r.split("p0")
        r.split("p0")
        r.split("p0")
        self.assertEqual(len(spot(r).hands), 4)
        self.assertFalse(r.legal_for("p0")["split"])

    def test_surrender(self):
        r = deal(["Th", "9c", "6d", "Td"], surrender=True)
        self.assertTrue(r.legal_for("p0")["surrender"])
        r.surrender("p0")
        finish(r)
        self.assertEqual(spot(r).stack, 950)
        r = deal(["Th", "9c", "6d", "Td"])
        self.assertFalse(r.legal_for("p0")["surrender"], "off unless the host enables it")


class LeavingAndViews(unittest.TestCase):
    def test_force_out_on_turn_and_in_insurance(self):
        r = deal(["9h", "8h", "7c", "8d", "7d", "6d"], players=2)
        self.assertTrue(r.force_out("p0"))
        self.assertEqual(r.on_clock(), "p1")
        r = deal(["9h", "8h", "Ac", "8d", "7d", "6d"], players=2)
        r.force_out("p0")
        self.assertFalse(spot(r, 0).insured)

    def test_void_returns_everything(self):
        r = deal(["8h", "6c", "8d", "Td"])
        r.split("p0")
        r.void()
        self.assertEqual(spot(r).stack, 1000)

    def test_hole_card_stays_secret_until_shown(self):
        r = deal(["9h", "6c", "8d", "Qs", "Kc"])
        blob = json.dumps(r.view())
        self.assertNotIn('"Qs"', blob)
        self.assertNotIn("Qs", [d[2] for d in r.dealt])
        self.assertEqual(r.shoe.seen.get("Q", 0), 0, "the count doesn't know the hole card")
        r.stand("p0")
        r.dealer_step()
        self.assertIn('"Qs"', json.dumps(r.view()))
        self.assertEqual(r.shoe.seen["Q"], 1)

    def test_round_trip(self):
        r = deal(["8h", "6c", "8d", "Td", "3c", "Th"])
        r.split("p0")
        shoe2 = Shoe.from_dict(json.loads(json.dumps(r.shoe.to_dict())))
        r2 = Round.from_dict(json.loads(json.dumps(r.to_dict())), shoe2)
        self.assertEqual(r2.view(), r.view())
        r2.stand("p0")
        self.assertEqual(r2.spots[0].hands[1].cards, ["8d", "Th"])


class ShoeTests(unittest.TestCase):
    def test_counting_and_cut_card(self):
        shoe = Shoe.fresh(1, 50, rng=random.Random(1))
        self.assertEqual(shoe.cut, 26)
        for _ in range(26):
            c, _, _ = shoe.draw()
            shoe.expose(c)
        self.assertTrue(shoe.due)
        unseen = shoe.unseen()
        self.assertEqual(sum(unseen.values()), 26)
        expected = sum({"2": 1, "3": 1, "4": 1, "5": 1, "6": 1, "T": -1, "J": -1, "Q": -1, "K": -1, "A": -1}.get(c[0], 0)
                       for c in shoe.cards[:26])
        self.assertEqual(shoe.running_count(), expected)
        v = shoe.view(helper=True)
        self.assertEqual(v["running"], expected)
        self.assertNotIn("running", shoe.view(helper=False))

    def test_reveal_verifies(self):
        shoe = Shoe.fresh(2, 75)
        rv = shoe.reveal()
        hashes = [fairness.item_hash(s, c) for s, c in zip(rv["salts"], rv["cards"])]
        self.assertEqual(fairness.root_of(hashes), rv["root"])

    def test_emergency_reshuffle_keeps_table_cards_out(self):
        shoe = Shoe.fresh(1, 100, rng=random.Random(2))
        entrants = [(f"p{i}", i, 10_000, 10) for i in range(7)]
        r = Round.start(1, entrants, shoe)
        if r.phase == "insurance":
            r.close_insurance()
        while r.phase == "play":  # everyone hits until they bust
            r.hit(r.on_clock())
        finish(r)
        while len(shoe.retired) == 0:
            r = Round.start(2, entrants, shoe)
            if r.phase == "insurance":
                r.close_insurance()
            while r.phase == "play":
                r.hit(r.on_clock())
            finish(r)
            on_table = r.on_table()
            self.assertTrue(all(on_table.count(c) <= 1 for c in on_table), "a 1-deck shoe never repeats a card")
        self.assertEqual(shoe.number, 2)
        self.assertEqual(shoe.retired[0]["number"], 1)


class Fuzz(unittest.TestCase):
    def test_random_rounds(self):
        rng = random.Random(777)
        for trial in range(120):
            decks = rng.choice([1, 2, 4, 6, 8])
            shoe = Shoe.fresh(decks, rng.choice([50, 75, 90]), rng=rng)
            rules = {"h17": rng.random() < 0.5, "surrender": rng.random() < 0.5}
            stacks = {f"p{i}": rng.randint(50, 2000) for i in range(rng.randint(1, 7))}
            for rnd in range(25):
                if shoe.due:
                    shoe.replace(rng=rng)
                entrants = []
                for i, (pid, st) in enumerate(stacks.items()):
                    if st >= 10 and rng.random() < 0.85:
                        entrants.append((pid, i, st, rng.randint(10, min(st, 500))))
                if not entrants:
                    break
                r = Round.start(rnd + 1, entrants, shoe, rules)
                before = {pid: st for pid, _, st, _ in entrants}
                steps = 0
                while r.phase not in ("done", "void"):
                    steps += 1
                    self.assertLess(steps, 500)
                    if rng.random() < 0.05:
                        r = Round.from_dict(json.loads(json.dumps(r.to_dict())), shoe)
                    if r.phase == "insurance":
                        for pid in r.pending_insurance():
                            if rng.random() < 0.5:
                                r.insure(pid, rng.random() < 0.4)
                        if r.phase == "insurance" and rng.random() < 0.5:
                            r.close_insurance()
                        continue
                    if r.phase == "dealer":
                        r.dealer_step()
                        continue
                    pid = r.on_clock()
                    legal = r.legal_for(pid)
                    # illegal moves change nothing
                    snap = json.dumps(r.to_dict())
                    other = next((s.id for s in r.spots if s.id != pid), None)
                    if other:
                        with self.assertRaises(BlackjackError):
                            r.hit(other)
                    if not legal["split"]:
                        with self.assertRaises(BlackjackError):
                            r.split(pid)
                    self.assertEqual(json.dumps(r.to_dict()), snap)
                    if not r.hole_shown:
                        self.assertNotIn(r.dealer[1], [d[2] for d in r.dealt[-1:]] if decks == 1 else [])
                    moves = ["hit", "stand"] + [m for m in ("double", "split", "surrender") if legal[m]]
                    getattr(r, rng.choice(moves))(pid)
                    if rng.random() < 0.02:
                        r.force_out(rng.choice([s.id for s in r.spots]))
                # settlement is exactly the rules
                dealer_total = hand_value(r.dealer)[0]
                for s in r.spots:
                    expect = s.start
                    expect -= sum(h.bet for h in s.hands) + s.insurance
                    for h in s.hands:
                        total = hand_value(h.cards)[0]
                        nat = is_natural(h.cards, h.split)
                        if h.surrendered:
                            pay = h.bet // 2
                        elif total > 21:
                            pay = 0
                        elif nat and r.dealer_bj:
                            pay = h.bet
                        elif nat:
                            pay = h.bet + h.bet * 3 // 2
                        elif r.dealer_bj:
                            pay = 0
                        elif dealer_total > 21 or total > dealer_total:
                            pay = 2 * h.bet
                        elif total == dealer_total:
                            pay = h.bet
                        else:
                            pay = 0
                        self.assertEqual(h.payout, pay)
                        expect += pay
                    expect += 3 * s.insurance if r.dealer_bj else 0
                    self.assertEqual(s.stack, expect)
                    self.assertGreaterEqual(s.stack, 0)
                    stacks[s.id] = s.stack
                    self.assertTrue(all(len(h.cards) >= 2 for h in s.hands) or r.dealer_bj)
                if r.hole_shown and r._live() and not r.dealer_bj:
                    self.assertGreaterEqual(dealer_total, 17)
                del before


if __name__ == "__main__":
    unittest.main()
