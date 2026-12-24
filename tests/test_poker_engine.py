import json
import unittest

from felt import fairness
from games.poker.engine import ActionError, Hand, compute_pots
from tests.helpers import cards, rigged_deck


def start(stacks, button=0, sb=5, bb=10, ante=0, holes=None, board=None):
    entrants = [(f"p{i}", i, st) for i, st in enumerate(stacks)]
    deck = None
    if holes:
        deck = rigged_deck([cards(h) for h in holes], cards(board), button=button)
    return Hand.start(1, entrants, button, sb, bb, ante, deck=deck)


def actor(h):
    return h.players[h.to_act].id


def run_out(h):
    while h.phase == "runout":
        h.runout_step()


class BlindsAndOrder(unittest.TestCase):
    def test_heads_up_button_posts_small_blind_and_acts_first(self):
        h = start([1000, 1000])
        self.assertEqual(h.players[0].bet, 5)
        self.assertEqual(h.players[1].bet, 10)
        self.assertEqual(actor(h), "p0")
        h.act("p0", "call")
        self.assertEqual(actor(h), "p1")  # big blind option
        legal = h.legal_actions(1)
        self.assertTrue(legal["check"])
        self.assertEqual(legal["raise"]["min"], 20)
        h.act("p1", "check")
        self.assertEqual(h.street, "flop")
        self.assertEqual(len(h.board), 3)
        self.assertEqual(actor(h), "p1")  # big blind acts first after the flop

    def test_three_handed_positions(self):
        h = start([1000, 1000, 1000], button=0)
        self.assertEqual(h.players[1].bet, 5)
        self.assertEqual(h.players[2].bet, 10)
        self.assertEqual(actor(h), "p0")  # under the gun == button when 3-handed
        h.act("p0", "call")
        h.act("p1", "call")
        self.assertEqual(actor(h), "p2")
        h.act("p2", "check")
        self.assertEqual(h.street, "flop")
        self.assertEqual(actor(h), "p1")  # first live player left of the button

    def test_button_on_other_seat(self):
        h = start([1000] * 5, button=3)
        self.assertEqual(h.players[4].bet, 5)
        self.assertEqual(h.players[0].bet, 10)
        self.assertEqual(actor(h), "p1")

    def test_antes(self):
        h = start([1000, 1000, 1000], ante=2)
        self.assertEqual(h.total_pot, 6 + 15)
        self.assertEqual(h.pots[0]["amount"], 6)
        self.assertEqual(h.players[2].bet, 10)


class RaiseRules(unittest.TestCase):
    def test_min_raise_and_validation(self):
        h = start([1000, 1000, 1000])
        before = json.dumps(h.to_dict())
        with self.assertRaises(ActionError):
            h.act("p0", "raise", 15)  # below min raise-to of 20
        with self.assertRaises(ActionError):
            h.act("p1", "call")  # out of turn
        with self.assertRaises(ActionError):
            h.act("p0", "check")  # facing the big blind
        with self.assertRaises(ActionError):
            h.act("p0", "raise", 2000)
        self.assertEqual(json.dumps(h.to_dict()), before, "illegal actions must not change state")
        h.act("p0", "raise", 30)
        self.assertEqual(h.legal_actions(1)["raise"]["min"], 50)  # 30 + increment of 20
        h.act("p1", "raise", 100)
        self.assertEqual(h.legal_actions(2)["raise"]["min"], 170)

    def test_incomplete_all_in_does_not_reopen(self):
        h = start([1000, 160, 1000])
        h.act("p0", "raise", 100)
        self.assertEqual(h.legal_actions(1)["raise"], {"min": 160, "max": 160})
        h.act("p1", "allin")  # to 160: a 60 raise, less than the 90 needed
        self.assertEqual(h.current_bet, 160)
        self.assertEqual(h.min_raise, 90)
        self.assertEqual(h.legal_actions(2)["raise"]["min"], 250)  # BB hasn't acted, may raise
        h.act("p2", "call")
        legal = h.legal_actions(0)
        self.assertIsNone(legal["raise"], "p0 already acted; the short all-in doesn't reopen")
        self.assertEqual(legal["call"], 60)

    def test_full_raise_after_short_all_in_reopens(self):
        h = start([1000, 160, 1000])
        h.act("p0", "raise", 100)
        h.act("p1", "allin")
        h.act("p2", "raise", 250)
        self.assertIsNotNone(h.legal_actions(0)["raise"])

    def test_cumulative_short_all_ins_reopen(self):
        # UTG raises to 100 (increment 90); two short all-ins add up to 90 more.
        h = start([150, 190, 1000, 1000], button=0)
        self.assertEqual(actor(h), "p3")
        h.act("p3", "raise", 100)
        h.act("p0", "allin")  # 150
        h.act("p1", "allin")  # 190
        h.act("p2", "call")
        self.assertEqual(actor(h), "p3")
        self.assertIsNotNone(h.legal_actions(3)["raise"])

    def test_cumulative_short_all_ins_below_full_raise(self):
        h = start([150, 180, 1000, 1000], button=0)
        h.act("p3", "raise", 100)
        h.act("p0", "allin")
        h.act("p1", "allin")  # 180: 80 above p3's level, less than 90
        h.act("p2", "call")
        self.assertIsNone(h.legal_actions(3)["raise"])

    def test_cannot_raise_when_everyone_else_is_all_in(self):
        h = start([1000, 1000])
        h.act("p0", "allin")
        legal = h.legal_actions(1)
        self.assertIsNone(legal["raise"])
        self.assertEqual(legal["call"], 990)

    def test_big_blind_option_skipped_when_no_one_can_respond(self):
        # p0 shoves exactly the big blind, p1 folds; p2 (BB) has nothing to decide.
        h = start([10, 1000, 1000])
        h.act("p0", "call")
        self.assertTrue(h.players[0].all_in)
        h.act("p1", "fold")
        self.assertEqual(h.phase, "runout")


class Payouts(unittest.TestCase):
    def test_uncalled_bet_is_returned(self):
        h = start([1000, 1000])
        h.act("p0", "raise", 100)
        h.act("p1", "fold")
        self.assertEqual(h.phase, "complete")
        self.assertEqual(h.players[0].stack, 1010)
        self.assertEqual(h.players[1].stack, 990)
        self.assertEqual(h.results[0]["amount"], 20)

    def test_side_pots_three_way_all_in(self):
        h = start([100, 300, 500], holes=["Ah Ad", "Kh Kd", "7c 2d"], board="2c 5d 9h Jc 3s")
        h.act("p0", "allin")
        h.act("p1", "allin")
        h.act("p2", "call")
        self.assertEqual(h.phase, "runout")
        self.assertTrue(all(p.shown for p in h.players))
        run_out(h)
        self.assertEqual(h.phase, "complete")
        self.assertEqual([p.stack for p in h.players], [300, 400, 200])
        self.assertEqual([r["amount"] for r in h.results], [300, 400])
        self.assertEqual(h.results[0]["winners"], ["p0"])
        self.assertEqual(h.results[1]["winners"], ["p1"])

    def test_short_stack_loses_main_but_side_pot_to_best_remaining(self):
        h = start([100, 300, 500], holes=["7c 2d", "Kh Kd", "Ah Ad"], board="2c 5d 9h Jc 3s")
        h.act("p0", "allin")
        h.act("p1", "allin")
        h.act("p2", "call")
        run_out(h)
        self.assertEqual([p.stack for p in h.players], [0, 0, 900])

    def test_split_pot_odd_chip_goes_left_of_button(self):
        h = start([1000, 1000, 1000], holes=["2c 3d", "4c 5d", "6c 7d"], board="As Ks Qs Js Ts")
        h.act("p0", "call")
        h.act("p1", "fold")
        h.act("p2", "check")
        for _ in range(3):
            h.act(actor(h), "check")
            h.act(actor(h), "check")
        self.assertEqual(h.phase, "complete")
        self.assertEqual(h.results[0]["amount"], 25)
        self.assertEqual(h.results[0]["winners"], ["p2", "p0"])
        self.assertEqual(h.players[2].stack, 1003)  # 990 + 13
        self.assertEqual(h.players[0].stack, 1002)  # 990 + 12
        self.assertEqual(h.players[1].stack, 995)

    def test_short_big_blind_all_in_creates_side_pot(self):
        h = start([1000, 1000, 4], holes=["Ah Ad", "Kh Kd", "7c 2d"], board="2c 5d 9h Jc 3s")
        self.assertTrue(h.players[2].all_in)
        h.act("p0", "call")
        h.act("p1", "call")
        self.assertEqual(h.street, "flop")
        while h.phase == "betting":
            h.act(actor(h), "check")
        self.assertEqual([r["amount"] for r in h.results], [12, 12])
        self.assertEqual([p.stack for p in h.players], [1014, 990, 0])

    def test_all_in_from_blinds_runs_out(self):
        h = start([3, 1000])
        self.assertTrue(h.players[0].all_in)
        self.assertEqual(h.phase, "runout")
        self.assertEqual(h.players[1].stack, 997)  # 7 uncalled returned
        run_out(h)
        self.assertEqual(sum(p.stack for p in h.players), 1003)

    def test_runout_steps_one_street_at_a_time(self):
        h = start([1000, 1000])
        h.act("p0", "allin")
        h.act("p1", "call")
        self.assertEqual((h.phase, len(h.board)), ("runout", 0))
        h.runout_step()
        self.assertEqual(len(h.board), 3)
        h.runout_step()
        self.assertEqual(len(h.board), 4)
        h.runout_step()
        self.assertEqual((h.phase, len(h.board)), ("runout", 5))
        h.runout_step()
        self.assertEqual(h.phase, "complete")
        with self.assertRaises(ActionError):
            h.runout_step()

    def test_small_blind_over_short_big_blind_has_no_decision(self):
        # BB is all-in for 3, SB already has 5 in: SB's extra 2 comes back, board runs.
        h = start([1000, 3], button=0)
        self.assertEqual(h.phase, "runout")
        self.assertEqual(h.players[0].stack, 997)
        run_out(h)
        self.assertEqual(sum(p.stack for p in h.players), 1003)

    def test_three_handed_dead_small_blind_refunded_over_short_big_blind(self):
        # BB all-in for 3; button calls 10, SB folds its 5. The button can only win
        # 3 from the BB; the SB's dead 5 goes to the side pot the button alone contests.
        h = start([1000, 1000, 3], holes=["7c 2d", "Kh Kd", "Ah Ad"], board="2c 5d 9h Jc 3s")
        h.act("p0", "call")
        h.act("p1", "fold")
        self.assertEqual(h.phase, "runout")
        run_out(h)
        self.assertEqual([p.stack for p in h.players], [999, 995, 9])

    def test_compute_pots(self):
        pots = compute_pots([("a", 100, False), ("b", 300, False), ("c", 300, True), ("d", 50, True)])
        self.assertEqual(pots, [{"amount": 350, "eligible": ["a", "b"]}, {"amount": 400, "eligible": ["b"]}])


class FoldsAndViews(unittest.TestCase):
    def test_force_fold_out_of_turn_keeps_turn(self):
        h = start([1000, 1000, 1000])
        seq = h.action_seq
        self.assertTrue(h.force_fold("p2"))
        self.assertEqual(actor(h), "p0")
        self.assertEqual(h.action_seq, seq)
        self.assertFalse(h.force_fold("p2"))

    def test_force_fold_leaves_winner(self):
        # The big blind leaves before the small blind acts: the SB can only win
        # the 5 it covered; the uncovered half of the big blind goes back.
        h = start([1000, 1000])
        h.force_fold("p1")
        self.assertEqual(h.phase, "complete")
        self.assertEqual([p.stack for p in h.players], [1005, 995])

    def test_short_all_in_opponent_cannot_be_overcalled(self):
        # BB is all-in for 4 (less than the SB already posted): no decision for SB.
        h = start([1000, 4])
        self.assertEqual(h.phase, "runout")
        self.assertEqual(h.players[0].stack, 996)

    def test_call_amount_capped_by_all_in_opponent(self):
        h = Hand.start(1, [("p0", 0, 1000), ("p1", 1, 40)], 0, 25, 50)
        self.assertEqual(h.legal_actions(0)["call"], 15)
        self.assertIsNone(h.legal_actions(0)["raise"])

    def test_ante_all_in_wins_only_what_it_covers(self):
        h = Hand.start(1, [("p0", 0, 125), ("p1", 1, 4)], 0, 25, 50, ante=12)
        self.assertEqual(h.phase, "runout")
        while h.phase == "runout":
            h.runout_step()
        self.assertEqual(sum(p.stack for p in h.players), 129)
        self.assertLessEqual(h.players[1].stack, 8)

    def test_force_fold_ignores_all_in_players(self):
        h = start([1000, 500, 1000])
        h.act("p0", "call")
        h.act("p1", "allin")
        self.assertFalse(h.force_fold("p1"))

    def test_view_hides_other_hole_cards(self):
        h = start([1000, 1000, 1000])
        v = h.view("p1")
        mine = [p for p in v["players"] if p["id"] == "p1"][0]
        others = [p for p in v["players"] if p["id"] != "p1"]
        self.assertEqual(len(mine["cards"]), 2)
        self.assertTrue(all(p["cards"] is None for p in others))
        self.assertNotIn("fairness", v)
        blob = json.dumps(h.view(None))
        for p in h.players:
            for c in p.hole:
                self.assertNotIn(f'"{c}"', blob)

    def test_show_after_uncontested_win(self):
        h = start([1000, 1000])
        h.act("p0", "raise", 100)
        h.act("p1", "fold")
        self.assertIsNone(h.view("p1")["players"][0]["cards"])
        self.assertTrue(h.show("p0"))
        self.assertEqual(len(h.view("p1")["players"][0]["cards"]), 2)

    def test_serialization_round_trip_mid_hand(self):
        h = start([1000, 1000, 1000])
        h.act("p0", "raise", 40)
        copy = Hand.from_dict(json.loads(json.dumps(h.to_dict())))
        self.assertEqual(copy.to_dict(), h.to_dict())
        copy.act("p1", "call")
        self.assertEqual(actor(copy), "p2")

    def test_fairness_commitment_verifies(self):
        h = start([1000, 1000], holes=["Ah Ad", "Kh Kd"], board="2c 5d 9h Jc 3s")
        root = h.root
        h.act("p0", "allin")
        h.act("p1", "call")
        run_out(h)
        reveal = h.view("p0")["fairness"]
        self.assertEqual(reveal["root"], root)
        self.assertTrue(fairness.verify(reveal["root"], reveal["hashes"], reveal["revealed"]))
        self.assertEqual(len(reveal["revealed"]), 9)
        tampered = [dict(r) for r in reveal["revealed"]]
        tampered[0]["card"] = "As"
        self.assertFalse(fairness.verify(reveal["root"], reveal["hashes"], tampered))



class RulesYouAskedFor(unittest.TestCase):
    """Raises at least double the big blind; re-raises at least the last raise."""

    def test_big_blind_50_minimum_raise_is_100(self):
        h = start([1000, 1000, 1000], sb=25, bb=50)
        p = actor(h)
        for bad in (51, 60, 99):
            with self.assertRaises(ActionError):
                h.act(p, "raise", bad)
        self.assertEqual(h.legal_actions(h.to_act)["raise"]["min"], 100)
        h.act(p, "raise", 100)
        nxt = h.legal_actions(h.to_act)
        self.assertEqual(nxt["raise"]["min"], 150, "a re-raise must add at least the last raise (50)")
        with self.assertRaises(ActionError):
            h.act(actor(h), "raise", 149)
        h.act(actor(h), "raise", 250)  # raises by 150
        self.assertEqual(h.legal_actions(h.to_act)["raise"]["min"], 400, "…and now by at least 150")

    def test_postflop_minimum_bet_is_the_big_blind(self):
        h = start([1000, 1000], sb=25, bb=50)
        h.act("p0", "call")
        h.act("p1", "check")
        legal = h.legal_actions(h.to_act)
        self.assertEqual(legal["bet_or_raise"], "bet")
        self.assertEqual(legal["raise"]["min"], 50)
        with self.assertRaises(ActionError):
            h.act(actor(h), "bet", 30)
        h.act(actor(h), "bet", 50)
        self.assertEqual(h.legal_actions(h.to_act)["raise"]["min"], 100)

    def test_only_an_all_in_can_be_less_than_a_full_raise(self):
        # button p0 (60 chips): p1 posts 25, p2 posts 50, p0 acts first
        h = start([60, 1000, 1000], sb=25, bb=50)
        legal = h.legal_actions(h.to_act)
        self.assertEqual((legal["raise"]["min"], legal["raise"]["max"]), (60, 60), "short stack: all-in only")
        h.act("p0", "raise", 60)  # all-in for less than a full raise
        self.assertEqual(h.legal_actions(h.to_act)["raise"]["min"], 110, "the full raise size (50) still counts")
        h.act("p1", "call")
        h.act("p2", "call")
        self.assertEqual(h.street, "flop")


class ShowdownOrder(unittest.TestCase):
    """Last bettor shows first; a beaten hand is mucked unseen; all-ins table everything."""

    def test_last_bettor_shows_first_and_beaten_hands_are_mucked(self):
        # button p0: p1 SB, p2 BB, p0 first. p2 bets the river with kings, p0 has aces, p1 nothing.
        h = start([1000, 1000, 1000], holes=["As Ad", "2c 3d", "Kh Ks"], board="7c 8d 9h Js 4s")
        h.act("p0", "call")
        h.act("p1", "call")
        h.act("p2", "check")
        for _ in range(2):  # flop and turn checked through
            for _ in range(3):
                h.act(actor(h), "check")
        self.assertEqual(h.street, "river")
        h.act("p1", "check")
        h.act("p2", "bet", 20)
        h.act("p0", "call")
        h.act("p1", "call")
        self.assertTrue(h.showdown)
        shown = [e["pid"] for e in h.log if e.get("kind") == "show"]
        self.assertEqual(shown, ["p2", "p0"], "the river bettor first, then a hand that beats it")
        self.assertTrue(any(e["pid"] == "p1" and e["text"] == "mucks" for e in h.log))
        p1 = h.player("p1")
        self.assertFalse(p1.shown)
        self.assertIsNone(h.view("p2")["players"][1]["cards"], "a mucked hand stays hidden")
        self.assertEqual(h.player("p0").won, 90)
        self.assertTrue(h.show("p1"), "you can still show it yourself afterwards")
        self.assertIsNotNone(h.view("p2")["players"][1]["cards"])

    def test_checked_river_starts_left_of_the_button(self):
        h = start([1000, 1000, 1000], holes=["2c 3d", "As Ad", "Kh Ks"], board="7c 8d 9h Js 4s")
        h.act("p0", "call")
        h.act("p1", "call")
        h.act("p2", "check")
        while h.phase == "betting":
            h.act(actor(h), "check")
        shown = [e["pid"] for e in h.log if e.get("kind") == "show"]
        self.assertEqual(shown, ["p1"], "aces show first; kings and the rag are beaten and mucked")
        self.assertFalse(h.player("p2").shown)
        self.assertFalse(h.player("p0").shown)

    def test_ties_are_shown(self):
        h = start([1000, 1000], holes=["As 2d", "Ah 2c"], board="7c 8d 9h Js 4s")
        h.act("p0", "call")
        while h.phase == "betting":
            h.act(actor(h), "check")
        self.assertTrue(h.player("p0").shown and h.player("p1").shown)
        self.assertEqual(h.player("p0").won, h.player("p1").won)

    def test_all_in_tables_every_hand(self):
        h = start([500, 500], holes=["2c 3d", "As Ad"], board="7c 8d 9h Js 4s")
        h.act("p0", "allin")
        h.act("p1", "call")
        run_out(h)
        self.assertTrue(h.player("p0").shown and h.player("p1").shown)

    def test_showdown_state_survives_a_restart(self):
        h = start([1000, 1000], holes=["2c 3d", "As Ad"], board="7c 8d 9h Js 4s")
        h.act("p0", "call")
        h.act("p1", "check")
        h.act("p1", "bet", 10)
        h2 = Hand.from_dict(json.loads(json.dumps(h.to_dict())))
        self.assertEqual(h2.aggressor, "p1")

if __name__ == "__main__":
    unittest.main()
