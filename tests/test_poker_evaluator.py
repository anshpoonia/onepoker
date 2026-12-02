import random
import unittest
from itertools import combinations

from games.poker.cards import full_deck
from games.poker.evaluator import (
    FLUSH, FULL_HOUSE, HIGH_CARD, PAIR, QUADS, STRAIGHT, STRAIGHT_FLUSH, TRIPS, TWO_PAIR,
    describe_cards, evaluate, score5,
)


def s(cards: str):
    return cards.split()


class EvaluatorTests(unittest.TestCase):
    def test_categories(self):
        cases = {
            "As Ks Qs Js Ts": STRAIGHT_FLUSH,
            "9h 9d 9s 9c 2d": QUADS,
            "Kh Kd Ks 7c 7d": FULL_HOUSE,
            "Ah 9h 7h 4h 2h": FLUSH,
            "9c 8d 7h 6s 5c": STRAIGHT,
            "Ah 2d 3c 4s 5h": STRAIGHT,
            "Qh Qd Qs 7c 2d": TRIPS,
            "Jh Jd 4s 4c Ad": TWO_PAIR,
            "Th Td 8s 4c 2d": PAIR,
            "Ah Jd 8s 4c 2d": HIGH_CARD,
        }
        for cards, cat in cases.items():
            with self.subTest(cards=cards):
                self.assertEqual(score5(s(cards))[0], cat)

    def test_wheel_is_lowest_straight(self):
        wheel = score5(s("Ah 2d 3c 4s 5h"))
        six_high = score5(s("2h 3d 4c 5s 6h"))
        self.assertEqual(wheel, (STRAIGHT, 5))
        self.assertLess(wheel, six_high)
        self.assertEqual(score5(s("5s 4s 3s 2s As")), (STRAIGHT_FLUSH, 5))

    def test_no_wraparound_straight(self):
        self.assertEqual(score5(s("Qh Kd Ac 2s 3h"))[0], HIGH_CARD)

    def test_kickers(self):
        self.assertGreater(score5(s("Ah Ad Kc 9s 3h")), score5(s("As Ac Qc Js Th")))
        self.assertGreater(score5(s("Kh Kd 7c 7s 9h")), score5(s("Ks Kc 7h 7d 8h")))
        self.assertEqual(score5(s("Kh Kd 7c 7s 9h")), score5(s("Ks Kc 7h 7d 9d")))
        self.assertGreater(score5(s("Ah Jh 8h 4h 3h")), score5(s("Ad Jd 8d 4d 2d")))
        self.assertGreater(score5(s("9h 9d 9c As 2h")), score5(s("9h 9d 9c Ks Qh")))

    def test_full_house_ordering(self):
        self.assertGreater(score5(s("3h 3d 3c 2s 2h")), score5(s("2h 2d 2c As Ah")))
        self.assertGreater(score5(s("Kh Kd Kc 3s 3h")), score5(s("Kh Kd Kc 2s 2h")))

    def test_seven_card_best_hand(self):
        v = evaluate(s("Ah Kh 2c 3d Qh Jh Th"))
        self.assertEqual(v.score, (STRAIGHT_FLUSH, 14))
        self.assertEqual(v.description, "Royal Flush")
        self.assertEqual(set(v.cards), set(s("Ah Kh Qh Jh Th")))
        # Board plays: both players share the straight.
        a = evaluate(s("2c 2d 5h 6s 7d 8c 9h"))
        b = evaluate(s("3c 3d 5h 6s 7d 8c 9h"))
        self.assertEqual(a.score, b.score)
        # Two pair on board + pocket pair makes a better two pair, kicker counts.
        v = evaluate(s("Qc Qd 9h 9s 4d 4c 2h"))
        self.assertEqual(v.score, (TWO_PAIR, 12, 9, 4))

    def test_descriptions(self):
        self.assertEqual(evaluate(s("Kh Kd Ks 7c 7d 2h 3c")).description, "Full House, Kings full of Sevens")
        self.assertEqual(evaluate(s("6h 6d 6s 6c 2d 3h 9c")).description, "Four of a Kind, Sixes")
        self.assertEqual(evaluate(s("Jh Jd 4s 4c Ad 2h 7c")).description, "Two Pair, Jacks and Fours")
        self.assertEqual(evaluate(s("Ah 2d 3c 4s 5h Kd Qc")).description, "Straight, Five high")
        self.assertEqual(describe_cards(s("Ah Ad")), "Pair of Aces")
        self.assertEqual(describe_cards(s("Ah Kd")), "High Card, Ace")

    def test_seven_card_matches_brute_force(self):
        rng = random.Random(7)
        deck = full_deck()
        for _ in range(300):
            cards = rng.sample(deck, 7)
            best = max(score5(c) for c in combinations(cards, 5))
            self.assertEqual(evaluate(cards).score, best)

    def test_category_frequencies_on_random_five_card_hands(self):
        # Sanity check against known probabilities (loose bounds; deterministic seed).
        rng = random.Random(42)
        deck = full_deck()
        counts = [0] * 9
        n = 40000
        for _ in range(n):
            counts[score5(rng.sample(deck, 5))[0]] += 1
        self.assertAlmostEqual(counts[HIGH_CARD] / n, 0.5012, delta=0.01)
        self.assertAlmostEqual(counts[PAIR] / n, 0.4226, delta=0.01)
        self.assertAlmostEqual(counts[TWO_PAIR] / n, 0.0475, delta=0.005)
        self.assertAlmostEqual(counts[TRIPS] / n, 0.0211, delta=0.004)


if __name__ == "__main__":
    unittest.main()
