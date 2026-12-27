import json
import random
import unittest

from felt import fairness
from felt.cards import full_deck
from games.sam.engine import Game, SamError, beats, combo, instant_win


def C(text):
    return text.split()


def rig(*hands):
    """A deck that deals these ten-card hands, one card at a time from the first seat."""
    n = len(hands)
    hands = [C(h) for h in hands]
    assert all(len(h) == 10 for h in hands), [len(h) for h in hands]
    top = [hands[k % n][k // n] for k in range(10 * n)]
    assert len(set(top)) == len(top), "duplicate cards in rig"
    return top + [c for c in full_deck() if c not in top]


def table(*hands, open_=True, **rules):
    g = Game.start([("abcdef"[i], i) for i in range(len(hands))], rng=random.Random(1), deck=rig(*hands), **rules)
    if open_ and g.phase == "declare":
        g.advance()
    return g


def pts(g):
    return [p.points for p in g.players]


# Three ordinary hands. The first holds the 3♠, so it leads.
A = "3s 4s 5s 7h 7d 9c 9h Js Qd 2s"
B = "3c 4d 6s 6h 8c 8d Tc Jh Kc Ah"
D = "3d 5h 6c 7s 8s 9d Th Qs Kd 2h"


class Combos(unittest.TestCase):
    def test_kinds(self):
        for text, want in {
            "3s": ("single", 1, 0), "2s": ("single", 1, 12), "Ks Kd": ("pair", 2, 10), "Ts Td Th": ("triple", 3, 7),
            "4s 4d 4h 4c": ("four", 4, 1), "3s 4d 5h": ("run", 3, 2), "Qs Kd Ah": ("run", 3, 11),
            "9s Td Jh Qc": ("run", 4, 9),
        }.items():
            c = combo(C(text))
            self.assertEqual((c["kind"], c["n"], c["top"]), want, text)

    def test_not_combinations(self):
        for text in ("", "3s 4s", "Ks Ad 2h", "As 2d 3h", "3s 3d 4h", "3s 5d 6h", "3s 3d 4h 4c"):
            self.assertIsNone(combo(C(text)), text)

    def test_low_runs_are_optional_and_lowest(self):
        low = combo(C("As 2d 3h"), low_run=True)
        self.assertEqual((low["kind"], low["n"]), ("run", 3))
        self.assertTrue(beats(combo(C("2s 3d 4h"), True), low))
        self.assertTrue(beats(combo(C("3s 4d 5h"), True), combo(C("2s 3d 4h"), True)))
        self.assertIsNone(combo(C("Ks Ad 2h"), low_run=True))
        self.assertIsNone(combo(C("Qs Ks As 2d 3h"), low_run=True), "runs don't wrap round")

    def test_beating(self):
        def b(x, y):
            return beats(combo(C(x)), combo(C(y)))
        self.assertTrue(b("2s", "As"))
        self.assertFalse(b("Ad", "As"), "suits don't matter")
        self.assertFalse(b("Ks Kd", "As"))
        self.assertTrue(b("5s 6s 7s", "4s 5s 6s"))
        self.assertFalse(b("5s 6s 7s 8s", "4s 5s 6s"))
        self.assertTrue(b("3s 3d 3h 3c", "2s"), "four of a kind chops a 2")
        self.assertFalse(b("3s 3d 3h 3c", "As"))
        self.assertFalse(b("3s 3d 3h 3c", "2s 2d"))
        self.assertTrue(b("4s 4d 4h 4c", "3s 3d 3h 3c"))

    def test_instant_hands(self):
        for text, want in {
            "3s 4d 5h 6c 7s 8d 9h Tc Js Qd": "dragon",
            "2s 2d 2h 2c 7s 8d 9h Tc Js Qd": "twos",
            "3h 4h 6d 7d 9h Td Jh Kd Kh 2d": "colour",
            "3s 3d 3h 5c 5s 5d 9h 9c 9s Qd": "triples",
            "3s 3d 5h 5c 7s 7d 9h 9c Js Jd": "pairs",
            "3s 3d 3h 3c 7s 7d 9h 9c Js Jd": "pairs",
            A: None, B: None, D: None,
        }.items():
            self.assertEqual(instant_win(C(text)), want, text)


class Playing(unittest.TestCase):
    def test_deal(self):
        g = table(A, B, D, open_=False)
        self.assertEqual([len(p.cards) for p in g.players], [10, 10, 10])
        self.assertEqual(g.phase, "declare")
        self.assertIsNone(g.on_clock())
        g.advance()
        self.assertEqual(g.on_clock(), "a", "lowest card leads the first hand")

    def test_follow_pass_and_new_trick(self):
        g = table(A, B, D)
        g.play("a", C("7h 7d"))
        with self.assertRaises(SamError):
            g.play("b", C("6s 6h"))  # too low
        with self.assertRaises(SamError):
            g.play("b", C("Kc"))  # wrong size
        with self.assertRaises(SamError):
            g.play("c", C("Kd"))  # not their turn
        g.play("b", C("8d 8c"))
        g.pass_turn("c")
        g.play("a", C("9c 9h"))
        g.pass_turn("b")
        self.assertEqual(g.on_clock(), "a", "c passed earlier, so everyone is out of this trick")
        self.assertIsNone(g.table)
        self.assertEqual(g.passed, [])
        with self.assertRaises(SamError):
            g.pass_turn("a")  # the leader has to play

    def test_a_bad_move_changes_nothing(self):
        g = table(A, B, D)
        before = json.dumps(g.to_dict())
        for bad in ([], ["Kc"], ["3s", "3s"], C("3s 4s"), [None], "3s", C("Js Qd 2s")):
            with self.assertRaises(SamError):
                g.play("a", bad)
        self.assertEqual(json.dumps(g.to_dict()), before)

    def test_chop_and_chopped_chop(self):
        g = table("3s 5s 6s 8h 9d Tc Jh Kd Ac 2s", "4s 4d 4h 4c 7s 8d 9h Jc Qs Kh", "3c 5d 5h 6h 6d 6c Ts Jd Qh As")
        g.play("a", C("2s"))
        g.play("b", C("4s 4d 4h 4c"))
        self.assertEqual(pts(g), [-10, 10, 0])
        g = table("3s 5s 7h 8h 9d Tc Jh Kd Ac 2s", "4s 4d 4h 4c 7s 8d 9h Jc Qs Kh", "3c 5d 6s 6h 6d 6c Ts Jd Qh As")
        g.play("a", C("2s"))
        g.play("b", C("4s 4d 4h 4c"))
        g.play("c", C("6s 6h 6d 6c"))
        self.assertEqual(pts(g), [0, -20, 20], "the last one chopped pays for the whole chain")

    def test_going_out_and_the_bill(self):
        g = table("3s 4s 5s 6s 7s 8s 9s Td Jh Qc", "3c 4c 5c 6d 7d 8d 9d Th Jc 2h", instant=False)
        g.play("a", C("3s 4s 5s 6s 7s 8s 9s Td Jh Qc"))
        self.assertEqual(g.phase, "result")
        row = g.result["rows"][0]
        self.assertEqual((row["frozen"], row["twos"], row["total"]), (True, 1, 30), "never played: 20, plus 10 for the 2")
        self.assertEqual(pts(g), [30, -30])
        self.assertEqual(g.result["kind"], "out")

    def test_cards_left_cost_one_each(self):
        g = table("3s 4s 5s 6s 7s 8s 9s Td Jh Kc", "3c 4d 5c 6d 7d 8d 9d Th Kd Ah", instant=False)
        g.play("a", C("Kc"))
        g.play("b", C("Ah"))
        g.pass_turn("a")
        g.play("b", C("3c"))
        g.pass_turn("a")
        g.play("b", C("4d 5c 6d 7d 8d 9d Th"))
        g.pass_turn("a")
        g.play("b", C("Kd"))
        self.assertEqual(g.result["winner"], "b")
        self.assertEqual(g.result["rows"][0]["total"], 9)
        self.assertEqual(pts(g), [-9, 9])

    def test_no_going_out_on_a_two(self):
        hands = ("3s 4s 5s 6s 7s 8s 9s Td Jh 2c", "3c 4d 5c 6d 7d 8d 9d Th Kd Ah")
        g = table(*hands)
        g.play("a", C("3s 4s 5s 6s 7s 8s 9s Td Jh"))
        g.pass_turn("b")
        self.assertEqual(g.on_clock(), "b", "a holds only a 2 and can't lead it")
        g.play("b", C("3c"))
        with self.assertRaises(SamError):
            g.play("a", C("2c"))
        g = table(*hands, strict_two=False)
        g.play("a", C("3s 4s 5s 6s 7s 8s 9s Td Jh"))
        g.pass_turn("b")
        g.play("a", C("2c"))
        self.assertEqual(g.result["winner"], "a")

    def test_washed_out_when_only_twos_are_left(self):
        g = table("3s 4s 5s 6s 7s 8s 9s Td Jh 2c", "4c 5d 6c 7d 8d 9d Th Jd Qh 2d")
        g.play("a", C("3s 4s 5s 6s 7s 8s 9s Td Jh"))
        g.play("b", C("4c 5d 6c 7d 8d 9d Th Jd Qh"))
        g.pass_turn("a")
        self.assertEqual(g.result["kind"], "void")
        self.assertEqual(pts(g), [0, 0])

    def test_winner_leads_the_next_hand(self):
        g = table(A, B, D)
        g.next_lead = None
        g._go_out(2, None)
        g.advance(random.Random(5))
        if g.phase == "declare":
            g.advance()
        self.assertEqual(g.on_clock() or g.result["winner"], "c")


class LastCardBlock(unittest.TestCase):
    def two(self, a_card="Qd", b="4d 8c Kc Ah"):
        """b leads straight into a's last card."""
        g = table(A, B)
        g.players[0].cards, g.players[1].cards = C(a_card), C(b)
        for p in g.players:
            p.played = True
        g._new_trick(1)
        return g

    def test_leading_low_into_a_last_card(self):
        g = self.two()
        self.assertEqual(g.legal_for("b")["block"], {"pid": "a", "rank": "A"})
        g.play("b", C("4d"))
        self.assertEqual(g.blame, {"pid": "b", "best": 11})
        g.play("a", C("Qd"))
        self.assertEqual(g.result["blamed"], "b")

    def test_no_blame_when_nothing_would_have_stopped_them(self):
        g = self.two(a_card="2d")
        g.strict_two = False
        g.play("b", C("4d"))
        g.play("a", C("2d"))
        self.assertIsNone(g.result["blamed"], "even the ace loses to a 2")

    def test_highest_card_or_another_shape_is_a_fair_try(self):
        g = self.two(a_card="2d")
        g.play("b", C("Ah"))
        self.assertIsNone(g.blame)
        g = self.two(b="8c 8d Ah 4d")
        g.play("b", C("8c 8d"))
        self.assertIsNone(g.blame)

    def test_blamed_player_pays_for_everyone(self):
        g = table(A, B, D)
        a, b, c = g.players
        # c leads, a passes, b could stop c but passes; c goes out
        a.cards, b.cards, c.cards = C("3s 4s 5s 9c"), C("4d Kc Ah"), C("Th Qs")
        for p in g.players:
            p.played = True
        g._new_trick(2)
        g.play("c", C("Th"))
        g.pass_turn("a")
        g.pass_turn("b")
        self.assertEqual(g.on_clock(), "c")
        g.play("c", C("Qs"))
        self.assertEqual(g.result["blamed"], "b")
        self.assertEqual(pts(g), [0, -7, 7])

    def test_rule_can_be_off(self):
        g = self.two()
        g.block_rule = False
        g.play("b", C("4d"))
        g.play("a", C("Qd"))
        self.assertIsNone(g.result["blamed"])


class DeclaringSam(unittest.TestCase):
    def test_declarer_leads_and_makes_it(self):
        g = table("3s 4s 5s 6s 7s 8s 9s Td Jh Qc", "3c 4c 5c 6d 7d 8d 9d Th Jc 2h", D.replace("2h", "2d")
                  .replace("3d", "3h").replace("6c", "6h").replace("7s", "7h").replace("8s", "8h").replace("9d", "9h")
                  .replace("Th", "Tc"), open_=False, instant=False)
        g.declare("a", True)
        g.declare("b", False)
        g.declare("c", True)
        g.advance()
        self.assertEqual(g.view("b")["declarer"], "a", "nearest the lead wins the right")
        g.play("a", C("3s 4s 5s 6s 7s 8s 9s Td Jh Qc"))
        self.assertEqual(g.result["kind"], "sam")
        self.assertEqual(pts(g), [40, -20, -20])

    def test_one_card_on_top_breaks_it(self):
        g = table(A, B, D, open_=False)
        g.declare("b", True)
        g.advance()
        self.assertEqual(g.on_clock(), "b", "the declarer leads whoever held the lowest card")
        g.play("b", C("Ah"))
        g.play("c", C("2h"))
        self.assertEqual(g.result["kind"], "broken")
        self.assertEqual(pts(g), [20, -40, 20])
        self.assertEqual(g.next_lead, "c")

    def test_declarer_stuck_with_a_two(self):
        g = table("3s 4s 5s 6s 7s 8s 9s Td Jh 2c", "3c 4d 5c 6d 7d 8d 9d Th Kd Ah", open_=False)
        g.declare("a", True)
        g.advance()
        g.play("a", C("3s 4s 5s 6s 7s 8s 9s Td Jh"))
        g.pass_turn("b")
        self.assertEqual(g.result["kind"], "broken")
        self.assertEqual(pts(g), [-20, 20])

    def test_decisions_stay_secret_until_all_are_in(self):
        g = table(A, B, D, open_=False)
        g.declare("a", True)
        row = g.view("b")["players"][0]
        self.assertTrue(row["decided"])
        self.assertIsNone(row["said"])
        self.assertFalse(any("SÂM" in e["text"] for e in g.log))
        with self.assertRaises(SamError):
            g.declare("a", False)
        self.assertFalse(g.all_ready({"a", "b"}))

    def test_instant_win_ends_the_hand_at_the_deal(self):
        g = table("3s 3d 5h 5c 7s 7d 9h 9c Js Jd", "3c 4c 6s 6h 8c 8d Tc Jh Kc Ah", open_=False)
        self.assertEqual(g.result["kind"], "instant")
        self.assertEqual(pts(g), [20, -20])
        g = table("3s 3d 5h 5c 7s 7d 9h 9c Js Jd", "3c 4c 6s 6h 8c 8d Tc Jh Kc Ah", open_=False, instant=False)
        self.assertEqual(g.phase, "declare")


class Leaving(unittest.TestCase):
    def test_leaving_on_turn_and_with_the_top_card(self):
        g = table(A, B, D)
        g.play("a", C("7h 7d"))
        g.remove("b")
        self.assertEqual(g.on_clock(), "c")
        g.pass_turn("c")
        self.assertEqual(g.on_clock(), "a")
        g.play("a", C("3s"))
        g.remove("a")
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, ["c"])

    def test_leader_leaves_with_their_card_on_the_table(self):
        g = table(A, B, D)
        g.play("a", C("3s"))
        g.remove("a")
        self.assertEqual(g.on_clock(), "b")
        self.assertIsNone(g.table)

    def test_declarer_leaves(self):
        g = table(A, B, D, open_=False)
        g.declare("a", True)
        g.advance()
        g.remove("a")
        self.assertEqual(g.result["kind"], "void")


class WholeGames(unittest.TestCase):
    def test_random_games_stay_sound(self):
        for seed in range(150):
            rng = random.Random(seed)
            n = rng.randint(2, 5)
            rules = {k: rng.random() < .5 for k in ("strict_two", "block_rule", "instant", "low_run")}
            g = Game.start([(f"p{i}", i) for i in range(n)], rng=rng, hands=4, **rules)
            for _ in range(3000):
                if g.phase == "over":
                    break
                self.assertEqual(sum(p.points for p in g.players), 0, seed)
                if g.phase == "declare":
                    for p in g.players:
                        if not p.left and rng.random() < .8:
                            g.declare(p.id, rng.random() < .15)
                    g.advance(rng)
                elif g.phase == "result":
                    self.assertEqual(sum(p.delta for p in g.players), 0)
                    g.advance(rng)
                else:
                    pid = g.on_clock()
                    legal = g.legal_for(pid)
                    if rng.random() < .004:
                        g.remove(pid)
                    elif rng.random() < .2:
                        g.auto_move()
                    elif legal["plays"] and (legal["lead"] or rng.random() < .8):
                        g.play(pid, rng.choice(legal["plays"]))
                    else:
                        g.pass_turn(pid)
                g = Game.from_dict(json.loads(json.dumps(g.to_dict())))
            self.assertEqual(g.phase, "over", f"seed {seed} never finished")
            self.assertTrue(g.winners)

    def test_deal_is_committed_and_checks_out(self):
        g = table(A, B, D)
        self.assertNotIn("fairness", g.view("a"))
        root = g.view("a")["commitment"]
        g._go_out(0, None)
        f = g.view("a")["fairness"]
        self.assertEqual(f["root"], root)
        self.assertTrue(fairness.verify(root, f["hashes"], f["revealed"]))


if __name__ == "__main__":
    unittest.main()
