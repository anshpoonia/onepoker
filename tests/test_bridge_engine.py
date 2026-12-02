import json
import random
import unittest

from felt import fairness
from felt.cards import full_deck
from games.bridge import bot
from games.bridge.engine import BridgeError, Match, bot_id, is_bot
from games.bridge.rules import (auction_state, contract_of, legal_calls, legal_cards, score, trick_winner,
                                vulnerability)

P = ["n", "e", "s", "w"]  # human ids by seat


def calls_of(*seq, dealer=0):
    return [{"seat": (dealer + i) % 4, "call": c} for i, c in enumerate(seq)]


def new(seat_ids=None, deals=4, seed=1, first_dealer=0, deck=None):
    m = Match(seat_ids=list(seat_ids or P), deals=deals, first_dealer=first_dealer)
    m._new_deal(random.Random(seed), deck=deck)
    return m


def run_auction(m, *seq):
    for c in seq:
        m.call(m.on_clock(), c)


class Scoring(unittest.TestCase):
    def test_standard_scores(self):
        cases = [((4, "S", 0, False, 10), 420), ((4, "S", 0, True, 10), 620), ((3, "N", 0, False, 9), 400),
                 ((3, "N", 0, True, 9), 600), ((1, "N", 0, False, 8), 120), ((2, "H", 0, False, 8), 110),
                 ((6, "S", 0, True, 12), 1430), ((7, "N", 0, True, 13), 2220), ((4, "S", 1, False, 10), 590),
                 ((3, "N", 1, False, 8), -100), ((3, "N", 1, True, 6), -800), ((3, "N", 1, False, 6), -500),
                 ((1, "C", 2, False, 7), 230), ((2, "C", 1, False, 8), 180), ((2, "H", 1, False, 8), 470),
                 ((4, "H", 0, False, 7), -150), ((4, "H", 1, True, 9), -200), ((3, "N", 0, False, 10), 430),
                 ((2, "S", 1, True, 10), 1070), ((1, "N", 2, False, 7), 560), ((5, "D", 0, False, 11), 400),
                 ((3, "N", 2, True, 5), -2200), ((6, "N", 0, False, 12), 990), ((5, "C", 1, True, 11), 750)]
        for args, expect in cases:
            self.assertEqual(score(*args), expect, args)

    def test_chicago_vulnerability(self):
        self.assertEqual(vulnerability(1, 0), [False, False])
        self.assertEqual(vulnerability(2, 1), [False, True])  # dealer East: EW vulnerable
        self.assertEqual(vulnerability(3, 2), [True, False])
        self.assertEqual(vulnerability(4, 3), [True, True])
        self.assertEqual(vulnerability(5, 0), [False, False])


class Auction(unittest.TestCase):
    def test_legal_calls(self):
        c = calls_of("1H")
        legal = legal_calls(c, 1)
        self.assertIn("X", legal)
        self.assertNotIn("XX", legal)
        self.assertNotIn("1D", legal)
        self.assertIn("1S", legal)
        self.assertNotIn("X", legal_calls(calls_of("1H", "P"), 2), "can't double partner")
        c = calls_of("1H", "X")
        self.assertIn("XX", legal_calls(c, 2))
        self.assertNotIn("XX", legal_calls(c, 3))
        self.assertEqual(legal_calls(calls_of("7N"), 1), ["P", "X"])

    def test_auction_end_and_declarer(self):
        self.assertIsNone(auction_state(calls_of("P", "P", "P")))
        self.assertEqual(auction_state(calls_of("P", "P", "P", "P")), "passed")
        c = calls_of("1H", "P", "2H", "P", "4H", "P", "P", "P")
        self.assertEqual(auction_state(c), "done")
        self.assertEqual(contract_of(c), {"level": 4, "strain": "H", "doubled": 0, "declarer": 0},
                         "the first of the partnership to name hearts declares")
        c = calls_of("P", "1S", "P", "2D", "P", "2S", "X", "XX", "P", "P", "P", dealer=3)
        k = contract_of(c)
        self.assertEqual((k["level"], k["strain"], k["doubled"], k["declarer"]), (2, "S", 2, 0))
        c = calls_of("1C", "1N", "X", "P", "P", "P")
        self.assertEqual(contract_of(c)["doubled"], 1)


class Play(unittest.TestCase):
    def test_follow_suit_and_trick_winner(self):
        self.assertEqual(legal_cards(["Ah", "2c", "3c"], [{"seat": 0, "card": "Kc"}]), ["2c", "3c"])
        self.assertEqual(legal_cards(["Ah", "2d"], [{"seat": 0, "card": "Kc"}]), ["Ah", "2d"])
        t = [{"seat": 0, "card": "Kc"}, {"seat": 1, "card": "2h"}, {"seat": 2, "card": "Ac"}, {"seat": 3, "card": "5h"}]
        self.assertEqual(trick_winner(t, "H")["seat"], 3)
        self.assertEqual(trick_winner(t, "N")["seat"], 2)
        self.assertEqual(trick_winner(t, "S")["seat"], 2)

    def test_full_deal_flow(self):
        m = new(first_dealer=1)
        d = m.deal
        self.assertEqual(d.dealer, 1)
        self.assertEqual([len(h) for h in d.hands], [13] * 4)
        self.assertEqual(sorted(c for h in d.hands for c in h), sorted(full_deck()))
        self.assertEqual(m.on_clock(), "e")
        with self.assertRaises(BridgeError):
            m.call("s", "1C")  # not South's turn
        with self.assertRaises(BridgeError):
            m.call("e", "X")  # nothing to double
        run_auction(m, "1S", "P", "2S", "P", "P", "P")  # E opens, W raises
        self.assertEqual(m.phase, "play")
        self.assertEqual(d.declarer, 1)
        self.assertEqual(d.dummy, 3)
        self.assertEqual(m.on_clock(), "s", "declarer's left-hand opponent leads")
        self.assertFalse(d.dummy_shown)
        lead = legal_cards(d.hands[2], [])[0]
        m.play("s", lead)
        self.assertTrue(d.dummy_shown)
        self.assertEqual(d.turn, 3)
        self.assertEqual(m.on_clock(), "e", "declarer plays dummy's cards")
        with self.assertRaises(BridgeError):
            m.play("w", d.hands[3][0])  # dummy can't play for themselves
        followed = [c for c in d.hands[3] if c[1] == lead[1]]
        if followed:
            other = next((c for c in d.hands[3] if c[1] != lead[1]), None)
            if other:
                with self.assertRaises(BridgeError):
                    m.play("e", other)  # must follow suit
        while m.phase == "play":
            m.auto_move()
        self.assertEqual(m.phase, "between")
        self.assertEqual(sum(d.won), 13)
        self.assertEqual(len(m.history), 1)
        self.assertEqual(sum(m.totals), max(m.history[0]["score"]))

    def test_passed_out_is_redealt_by_same_dealer(self):
        m = new(first_dealer=2)
        run_auction(m, "P", "P", "P", "P")
        self.assertEqual(m.phase, "between")
        m.advance(random.Random(2))
        self.assertEqual((m.deal_no, m.deal.dealer, m.round), (1, 2, 2))

    def test_game_over_after_the_last_deal(self):
        m = Match.start([bot_id(i) for i in range(3)] + ["w"], deals=2, rng=random.Random(4), first_dealer=0)
        while m.phase != "over":
            if m.phase == "between":
                m.advance(random.Random(5))
            else:
                m.auto_move()
        self.assertEqual(len(m.history), 2)
        ns, ew = m.totals
        self.assertEqual(m.winner_side, 0 if ns > ew else 1 if ew > ns else None)
        if m.winner_side == 1:
            self.assertEqual(m.winner, "w")


class Secrets(unittest.TestCase):
    def test_views_hide_hands_until_dummy_and_reveal_all_after(self):
        m = new()
        for viewer in P + [None]:
            v = m.view(viewer)
            for i, h in enumerate(v["deal"]["hands"]):
                if viewer is not None and P[i] == viewer:
                    self.assertEqual(h["cards"], m.deal.hands[i])
                else:
                    self.assertIsNone(h["cards"])
        run_auction(m, "1N", "P", "3N", "P", "P", "P")  # N declares, S dummy
        m.play("e", legal_cards(m.deal.hands[1], [])[0])
        v = m.view("w")
        self.assertEqual(v["deal"]["hands"][2]["cards"], m.deal.hands[2], "dummy is face up")
        self.assertIsNone(v["deal"]["hands"][0]["cards"])
        self.assertIsNone(v["deal"]["hands"][1]["cards"])
        view = m._bot_view(m.deal.turn)
        self.assertEqual(set(view["visible"]), {m.controller(m.deal.turn), 2})
        while m.phase == "play":
            m.auto_move()
        v = m.view(None)
        self.assertTrue(all(h["cards"] and len(h["cards"]) == 13 for h in v["deal"]["hands"]))
        f = v["deal"]["fairness"]
        self.assertTrue(fairness.verify(f["root"], f["hashes"], f["revealed"]))

    def test_robot_card_choice_ignores_hidden_cards(self):
        rng = random.Random(8)
        for _ in range(40):
            m = Match.start([bot_id(i) for i in range(4)], rng=rng)
            while m.phase == "auction":
                m.auto_move()
            if m.phase != "play":
                continue
            for _ in range(rng.randint(0, 40)):
                if m.phase != "play":
                    break
                m.auto_move()
            if m.phase != "play":
                continue
            seat = m.deal.turn
            view = m._bot_view(seat)
            pick = bot.choose_card(view)
            # Shuffle every card nobody at this seat can see between the hidden hands: same choice.
            hidden_seats = [i for i in range(4) if i not in view["visible"] and i != seat]
            pool = [c for i in hidden_seats for c in m.deal.hands[i]]
            rng.shuffle(pool)
            for i in hidden_seats:
                n = len(m.deal.hands[i])
                m.deal.hands[i], pool = pool[:n], pool[n:]
            self.assertEqual(bot.choose_card(m._bot_view(seat)), pick)


class Robots(unittest.TestCase):
    def test_bidding_basics(self):
        hand = ["As", "Kh", "Qh", "Jd", "Tc", "9s", "8h", "7d", "6c", "5s", "4h", "3d", "2c"]  # 10 HCP 4333
        self.assertEqual(bot.choose_call(hand, 0, [])[0], "P")
        nt = ["As", "Kh", "Qh", "Jd", "Ac", "9s", "8h", "7d", "6c", "5s", "4h", "3d", "Kc"]  # 17 balanced
        self.assertEqual(bot.choose_call(nt, 0, [])[0], "1N")
        spades = ["As", "Ks", "Qs", "Js", "2s", "Ah", "3h", "4h", "5d", "6d", "7c", "8c", "9c"]
        call, why = bot.choose_call(spades, 0, [])
        self.assertEqual(call, "1S")
        self.assertIn("5+ spades", why)
        support = ["Ts", "9s", "8s", "Kh", "3h", "4h", "Qd", "6d", "7c", "8c", "9c", "Jd", "3c"]  # 6 HCP, 3 spades
        self.assertEqual(bot.choose_call(support, 2, calls_of("1S", "P"))[0], "2S")

    def test_explanations(self):
        texts = bot.explain_all(calls_of("1H", "1S", "2H", "X", "4H"))
        self.assertIn("Opening", texts[0])
        self.assertIn("Overcall", texts[1])
        self.assertIn("raise", texts[2].lower())
        self.assertIn("Penalty", texts[3]) if "Takeout" not in texts[3] else None
        self.assertIn("game", texts[4].lower())

    def test_robot_games_always_finish_legally(self):
        rng = random.Random(99)
        made = 0
        deals = 0
        for g in range(60):
            m = Match.start([bot_id(i) for i in range(4)], deals=4, rng=rng)
            steps = 0
            while m.phase != "over":
                steps += 1
                self.assertLess(steps, 3000)
                if rng.random() < 0.05:
                    m = Match.from_dict(json.loads(json.dumps(m.to_dict())))
                if m.phase == "between":
                    m.advance(rng)
                    continue
                d = m.deal
                cards_left = sum(len(h) for h in d.hands)
                played = sum(len(t["cards"]) for t in d.tricks) + len(d.trick)
                self.assertEqual(cards_left + played, 52)
                pid = m.on_clock()
                legal = m.legal_for(pid)
                self.assertIsNotNone(legal)
                m.auto_move()
            for h in m.history:
                deals += 1
                made += h["tricks"] >= h["contract"]["level"] + 6
            self.assertEqual(m.totals, [sum(h["score"][0] for h in m.history), sum(h["score"][1] for h in m.history)])
        self.assertGreater(made / deals, 0.45, "robots make a fair share of their contracts")

    def test_remove_hands_seat_to_robot(self):
        m = new()
        m.remove("s")
        self.assertTrue(is_bot(m.seat_ids[2]))
        m.sit("x", 2)
        self.assertEqual(m.seat_ids[2], "x")


if __name__ == "__main__":
    unittest.main()
