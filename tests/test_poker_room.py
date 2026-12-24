import json
import random
import unittest

from felt import room as base_room
from games.poker import room as room_mod
from games.poker.room import DEFAULT_SETTINGS, GameError, Room, clean_settings
from tests.fakes import FakeClock


def make_room(n=3, **settings):
    clock = FakeClock()
    settings.setdefault("auto_deal", True)  # most tests drive many hands; ReadyToDeal covers the default
    s = clean_settings(settings, DEFAULT_SETTINGS)
    r = Room("TEST", s, clock=clock, scheduler=clock, rng=random.Random(5))
    players = [r.join(f"P{i}") for i in range(n)]
    return r, clock, players


def actor_id(r):
    h = r.hand
    return h.players[h.to_act].id if h and h.to_act is not None else None


def ledger_balanced(tc, r):
    total_in = sum(p.buy_in for p in r.players.values()) + sum(d["buy_in"] for d in r.departed)
    total_out = sum(p.stack + p.pending_chips for p in r.players.values()) + sum(d["cash_out"] for d in r.departed)
    tc.assertEqual(total_in, total_out, "every chip is accounted for")
    tc.assertEqual(sum(row["net"] for row in r.standings()), 0)


class RoomBasics(unittest.TestCase):
    def test_first_player_is_host_and_names_are_unique(self):
        r, _, ps = make_room(2)
        self.assertEqual(r.host_id, ps[0].id)
        dup = r.join("p0")
        self.assertEqual(dup.name, "p0 2")
        with self.assertRaises(GameError):
            r.join("   ")

    def test_table_limit(self):
        r, _, _ = make_room(10)
        with self.assertRaises(GameError):
            r.join("eleven")

    def test_only_host_controls(self):
        r, _, ps = make_room(3)
        with self.assertRaises(GameError):
            r.start(ps[1].id)
        with self.assertRaises(GameError):
            r.update_settings(ps[1].id, {"small_blind": 50})
        r.start(ps[0].id)
        self.assertEqual(r.status, "playing")
        self.assertIsNotNone(r.hand)

    def test_settings_validation(self):
        with self.assertRaises(GameError):
            clean_settings({"small_blind": 0}, DEFAULT_SETTINGS)
        with self.assertRaises(GameError):
            clean_settings({"starting_stack": -5}, DEFAULT_SETTINGS)
        with self.assertRaises(GameError):
            clean_settings({"turn_seconds": 2}, DEFAULT_SETTINGS)
        s = clean_settings({"starting_stack": "5000", "small_blind": 25.0, "big_blind": 50}, DEFAULT_SETTINGS)
        self.assertEqual((s["starting_stack"], s["small_blind"], s["big_blind"]), (5000, 25, 50))

    def test_big_blind_is_always_double_the_small_blind(self):
        s = clean_settings({"small_blind": 25, "big_blind": 30}, DEFAULT_SETTINGS)
        self.assertEqual(s["big_blind"], 50, "whatever is sent, the big blind is 2× the small blind")
        s = clean_settings({"small_blind": 40, "big_blind": "nonsense"}, DEFAULT_SETTINGS)
        self.assertEqual(s["big_blind"], 80)
        r, _, ps = make_room(3)
        r.settings["big_blind"] = 7  # an older saved table with an odd big blind
        r.start(ps[0].id)
        self.assertEqual(r.hand.bb, r.hand.sb * 2)
        self.assertEqual(r.settings["big_blind"], r.settings["small_blind"] * 2)

    def test_needs_two_players(self):
        r, _, ps = make_room(1)
        with self.assertRaises(GameError):
            r.start(ps[0].id)

    def test_views_never_leak_hole_cards(self):
        r, _, ps = make_room(4)
        r.start(ps[0].id)
        for viewer in ps:
            blob = json.dumps(r.view_for(viewer.id))
            for hp in r.hand.players:
                for c in hp.hole:
                    if hp.id == viewer.id:
                        self.assertIn(f'"{c}"', blob)
                    else:
                        self.assertNotIn(f'"{c}"', blob)


class HandFlow(unittest.TestCase):
    def test_hands_continue_and_button_moves(self):
        r, clock, ps = make_room(3)
        r.start(ps[0].id)
        first_button = r.button_seat
        while r.hand.phase == "betting":
            r.act(actor_id(r), "fold" if r.hand.legal_actions(r.hand.to_act)["to_call"] else "check")
        self.assertEqual(r.hand.phase, "complete")
        clock.advance(room_mod.SHOWDOWN_DELAY + 1)
        self.assertEqual(r.hand.number, 2)
        self.assertNotEqual(r.button_seat, first_button)
        ledger_balanced(self, r)

    def test_stale_action_rejected(self):
        r, _, ps = make_room(3)
        r.start(ps[0].id)
        legal = r.view_for(actor_id(r))["legal"]
        r.act(actor_id(r), "call", seq=legal["seq"], hand_no=legal["hand"])
        with self.assertRaises(GameError) as ctx:
            r.act(actor_id(r), "call", seq=legal["seq"], hand_no=legal["hand"])
        self.assertEqual(ctx.exception.code, "stale")

    def test_turn_timer_auto_acts_then_sits_out(self):
        r, clock, ps = make_room(3, turn_seconds=10)
        r.start(ps[0].id)
        slow = actor_id(r)
        clock.advance(10.1)
        hp = r.hand.player(slow)
        self.assertTrue(hp.folded)  # facing the big blind -> fold
        self.assertEqual(r.players[slow].missed, 1)
        self.assertFalse(r.players[slow].sitting_out)
        # Play on until the same player times out again.
        for _ in range(200):
            if r.players[slow].sitting_out:
                break
            if r.hand and r.hand.phase == "betting" and actor_id(r) != slow:
                a = actor_id(r)
                r.act(a, "check" if r.hand.legal_actions(r.hand.to_act)["check"] else "call")
            else:
                clock.advance(10.1)
        self.assertTrue(r.players[slow].sitting_out)
        self.assertEqual(r.players[slow].away, "timeout")

    def test_disconnected_player_gets_grace_then_folds_and_returns_on_reconnect(self):
        r, clock, ps = make_room(3, turn_seconds=0)
        r.start(ps[0].id)
        gone = actor_id(r)
        r.disconnect(gone)
        self.assertAlmostEqual(r.turn_deadline - clock(), room_mod.DISCONNECT_GRACE)
        clock.advance(room_mod.DISCONNECT_GRACE + 0.1)
        self.assertTrue(r.hand.player(gone).folded)
        self.assertTrue(r.players[gone].sitting_out)
        self.assertEqual(r.players[gone].away, "disconnected")
        r.connect(gone)
        self.assertFalse(r.players[gone].sitting_out)

    def test_no_timer_without_limit_while_connected(self):
        r, clock, ps = make_room(2, turn_seconds=0)
        r.start(ps[0].id)
        self.assertIsNone(r.turn_deadline)
        clock.advance(3600)
        self.assertEqual(r.hand.phase, "betting")

    def test_pause_stops_timer_and_new_hands(self):
        r, clock, ps = make_room(2, turn_seconds=10)
        r.start(ps[0].id)
        r.set_paused(ps[0].id, True)
        self.assertIsNone(r.turn_deadline)
        clock.advance(100)
        self.assertEqual(r.hand.phase, "betting")
        r.act(actor_id(r), "fold")
        clock.advance(100)
        self.assertEqual(r.hand.phase, "complete")
        self.assertEqual(r.hand_no, 1)
        r.set_paused(ps[0].id, False)
        clock.advance(2)
        self.assertEqual(r.hand_no, 2)

    def test_all_in_runout_is_timed(self):
        r, clock, ps = make_room(2)
        r.start(ps[0].id)
        r.act(actor_id(r), "allin")
        r.act(actor_id(r), "call")
        self.assertEqual(r.hand.phase, "runout")
        self.assertEqual(len(r.hand.board), 0)
        clock.advance(room_mod.RUNOUT_DELAY + 0.01)
        self.assertEqual(len(r.hand.board), 3)
        clock.advance(room_mod.RUNOUT_DELAY * 3 + 0.1)
        self.assertEqual(r.hand.phase, "complete")
        ledger_balanced(self, r)

    def test_game_over_when_one_player_has_everything(self):
        r, clock, ps = make_room(3)
        r.start(ps[0].id)
        for _ in range(500):
            if r.status == "over":
                break
            if r.hand and r.hand.phase == "betting":
                r.act(actor_id(r), "allin")
            else:
                clock.advance(10)
        self.assertEqual(r.status, "over")
        winners = [p for p in r.players.values() if p.stack > 0]
        self.assertEqual(len(winners), 1)
        self.assertEqual(r.winner_id, winners[0].id)
        self.assertEqual(winners[0].stack, 3000)
        ledger_balanced(self, r)
        r.reset(ps[0].id)
        self.assertEqual(r.status, "lobby")
        self.assertTrue(all(p.stack == 1000 for p in r.players.values()))

    def test_rebuy_keeps_game_going(self):
        r, clock, ps = make_room(2, allow_rebuy=True)
        r.start(ps[0].id)
        r.act(actor_id(r), "allin")
        r.act(actor_id(r), "call")
        clock.advance(20)
        busted = [p for p in r.players.values() if p.stack == 0]
        if not busted:  # split pot; extremely unlikely with this seed
            self.skipTest("split pot")
        self.assertEqual(r.status, "playing")
        self.assertIsNone(r.hand)
        self.assertIn("rebuy", r.view_for(busted[0].id)["room"]["waiting"])
        r.rebuy(busted[0].id)
        self.assertEqual(busted[0].stack, 1000)
        self.assertEqual(busted[0].buy_in, 2000)
        clock.advance(2)
        self.assertIsNotNone(r.hand)
        ledger_balanced(self, r)

    def test_leave_mid_hand_cashes_out_after_hand(self):
        r, clock, ps = make_room(3)
        r.start(ps[0].id)
        leaver = next(p for p in ps if p.id != actor_id(r))
        r.leave(leaver.id)
        self.assertTrue(r.hand.player(leaver.id).folded)
        self.assertIn(leaver.id, r.players)
        while r.hand.phase == "betting":
            r.act(actor_id(r), "check" if r.hand.legal_actions(r.hand.to_act)["check"] else "call")
        clock.advance(20)
        self.assertNotIn(leaver.id, r.players)
        self.assertEqual(r.departed[-1]["id"], leaver.id)
        ledger_balanced(self, r)

    def test_host_leaving_hands_over_host(self):
        r, _, ps = make_room(3)
        r.leave(ps[0].id)
        self.assertIn(r.host_id, {ps[1].id, ps[2].id})

    def test_host_handoff_after_disconnect(self):
        r, clock, ps = make_room(3)
        r.disconnect(ps[0].id)
        clock.advance(base_room.HOST_HANDOFF_AFTER + 1)
        self.assertEqual(r.host_id, ps[1].id)

    def test_kick_invalidates_token(self):
        r, _, ps = make_room(3)
        token = ps[2].token
        r.kick(ps[0].id, ps[2].id)
        self.assertIsNone(r.player_by_token(token))
        self.assertNotIn(ps[2].id, r.players)

    def test_give_chips_mid_hand_applies_after(self):
        r, clock, ps = make_room(2)
        r.start(ps[0].id)
        r.give_chips(ps[0].id, ps[1].id, 500)
        self.assertEqual(ps[1].pending_chips, 500)
        r.act(actor_id(r), "fold")
        clock.advance(10)
        self.assertEqual(ps[1].pending_chips, 0)
        self.assertEqual(ps[1].buy_in, 1500)
        ledger_balanced(self, r)

    def test_blinds_double_on_schedule(self):
        r, clock, ps = make_room(2, blind_up_minutes=1)
        r.start(ps[0].id)
        clock.advance(61)
        r.act(actor_id(r), "fold")
        clock.advance(10)
        self.assertEqual((r.settings["small_blind"], r.settings["big_blind"]), (10, 20))
        self.assertEqual(r.hand.bb, 20)

    def test_end_game_mid_hand_voids_hand(self):
        r, _, ps = make_room(3)
        r.start(ps[0].id)
        r.act(actor_id(r), "raise", 100)
        r.end_game(ps[0].id)
        self.assertEqual(r.status, "over")
        self.assertTrue(all(p.stack == 1000 for p in r.players.values()))
        ledger_balanced(self, r)

    def test_persistence_round_trip_mid_hand(self):
        r, clock, ps = make_room(3)
        r.start(ps[0].id)
        r.act(actor_id(r), "call")
        data = json.loads(json.dumps(r.to_dict()))
        r.close()
        r2 = Room.from_dict(data, clock=clock, scheduler=clock)
        r2.restore()
        self.assertTrue(all(not p.connected for p in r2.players.values()))
        self.assertGreaterEqual(r2.turn_deadline - clock(), 59)
        a = actor_id(r2)
        r2.connect(a)
        r2.act(a, "call")
        while r2.hand.phase == "betting":
            r2.act(actor_id(r2), "check" if r2.hand.legal_actions(r2.hand.to_act)["check"] else "call")
        ledger_balanced(self, r2)


class RoomFuzz(unittest.TestCase):
    """Random players doing random things at random times. The ledger must
    always balance and the table must never wedge."""

    def test_chaos(self):
        for seed in range(25):
            rng = random.Random(seed)
            r, clock, ps = make_room(rng.randint(2, 6), turn_seconds=rng.choice([0, 15]),
                                     allow_rebuy=rng.random() < 0.5)
            host = ps[0].id
            r.start(host)
            for step in range(600):
                roll = rng.random()
                ids = list(r.players)
                try:
                    if r.hand and r.hand.phase == "betting" and roll < 0.7:
                        a = actor_id(r)
                        legal = r.hand.legal_actions(r.hand.to_act)
                        choice = rng.choice(["fold", "call", "check", "raise", "allin"])
                        if choice == "raise" and legal["raise"]:
                            r.act(a, "raise", rng.randint(legal["raise"]["min"], legal["raise"]["max"]))
                        else:
                            r.act(a, choice)
                    elif roll < 0.75 and ids:
                        r.disconnect(rng.choice(ids))
                    elif roll < 0.80 and ids:
                        r.connect(rng.choice(ids))
                    elif roll < 0.81 and len(ids) > 2:
                        r.leave(rng.choice(ids))
                    elif roll < 0.82 and len(ids) < 10:
                        r.connect(r.join(f"N{step}").id)
                    elif roll < 0.84 and ids:
                        r.rebuy(rng.choice(ids))
                    elif roll < 0.85 and ids and r.host_id:
                        r.give_chips(r.host_id, rng.choice(ids), rng.randint(1, 500))
                    elif roll < 0.86 and ids:
                        r.sit_out(rng.choice(ids), rng.random() < 0.5)
                    else:
                        clock.advance(rng.choice([0.5, 2, 5, 16, 30]))
                except GameError:
                    pass
                ledger_balanced(self, r)
                if r.status == "over":
                    break
                if r.status == "playing" and not r.paused and not r.hand_active:
                    wedged = "next" not in r._timers and len(r._ready_players()) >= 2
                    self.assertFalse(wedged, f"seed {seed} step {step}: table stuck with players ready")
                if r.hand and r.hand.phase != "complete":
                    h = r.hand
                    self.assertEqual(sum(p.stack + p.committed for p in h.players),
                                     sum(p.start_stack for p in h.players))
            # Whatever happened, the table can always be ended cleanly.
            if r.status == "playing" and r.host_id:
                r.end_game(r.host_id)
                ledger_balanced(self, r)


class ReadyToDeal(unittest.TestCase):
    """By default the table waits after each hand until everyone taps Ready."""

    def finish_hand(self, r):
        while r.hand_active:
            r.act(actor_id(r), "fold")

    def manual(self, n=3):
        r, clock, ps = make_room(n, auto_deal=False)
        r.start(ps[0].id)
        self.finish_hand(r)
        clock.advance(room_mod.SHOWDOWN_DELAY + 1)
        return r, clock, ps

    def test_waits_for_everyone(self):
        r, clock, ps = self.manual()
        first = r.hand.number
        clock.advance(600)
        self.assertEqual(r.hand.number, first, "no new hand by itself")
        v = r.view_for(ps[0].id)["room"]
        self.assertTrue(v["deal_wait"])
        self.assertEqual(sorted(v["ready_needed"]), sorted(p.id for p in ps))
        self.assertIsNone(v["waiting"])
        r.dispatch(ps[0].id, "ready", {"value": True})
        r.dispatch(ps[1].id, "ready", {"value": True})
        r.dispatch(ps[1].id, "ready", {"value": False})
        r.dispatch(ps[1].id, "ready", {})
        clock.advance(5)
        self.assertEqual(r.hand.number, first)
        r.dispatch(ps[2].id, "ready", {"value": True})
        clock.advance(room_mod.READY_DEAL_DELAY + 0.1)
        self.assertEqual(r.hand.number, first + 1)
        self.assertEqual(r.ready, set())
        self.assertFalse(r.deal_wait)
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "ready", {"value": True})

    def test_ready_early_deals_when_the_result_has_been_shown(self):
        r, clock, ps = make_room(3, auto_deal=False)
        r.start(ps[0].id)
        self.finish_hand(r)
        for p in ps:
            r.dispatch(p.id, "ready", {"value": True})
        clock.advance(room_mod.SHOWDOWN_DELAY + 1)
        self.assertTrue(r.hand_active)

    def test_host_deals_now(self):
        r, clock, ps = self.manual()
        first = r.hand.number
        with self.assertRaises(GameError):
            r.dispatch(ps[1].id, "deal", {})
        r.dispatch(ps[0].id, "deal", {})
        clock.advance(0.5)
        self.assertEqual(r.hand.number, first + 1)
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "deal", {})

    def test_absent_and_departed_players_dont_hold_it_up(self):
        r, clock, ps = self.manual(4)
        first = r.hand.number
        r.dispatch(ps[0].id, "ready", {"value": True})
        r.dispatch(ps[1].id, "ready", {"value": True})
        r.leave(ps[3].id)
        clock.advance(2)
        self.assertEqual(r.hand.number, first)
        r.disconnect(ps[2].id)
        clock.advance(room_mod.READY_DEAL_DELAY + 0.1)
        self.assertEqual(r.hand.number, first + 1)

    def test_sitting_out_and_switching_to_auto(self):
        r, clock, ps = self.manual()
        first = r.hand.number
        r.dispatch(ps[0].id, "ready", {"value": True})
        r.dispatch(ps[1].id, "ready", {"value": True})
        r.dispatch(ps[2].id, "sitout", {"value": True})
        clock.advance(1)
        self.assertEqual(r.hand.number, first + 1)
        self.finish_hand(r)
        clock.advance(room_mod.SHOWDOWN_DELAY + 1)
        self.assertTrue(r.deal_wait)
        r.update_settings(ps[0].id, {"auto_deal": True})
        clock.advance(2)
        self.assertTrue(r.hand_active)
        self.finish_hand(r)
        clock.advance(room_mod.SHOWDOWN_DELAY + 1)
        self.assertTrue(r.hand_active, "auto-deal keeps going on its own")

    def test_paused_table_doesnt_deal(self):
        r, clock, ps = self.manual()
        first = r.hand.number
        r.set_paused(ps[0].id, True)
        for p in ps:
            r.dispatch(p.id, "ready", {"value": True})
        clock.advance(10)
        self.assertEqual(r.hand.number, first)
        r.set_paused(ps[0].id, False)
        clock.advance(3)
        self.assertEqual(r.hand.number, first + 1)

    def test_folded_players_still_see_their_hand(self):
        r, clock, ps = make_room(3, auto_deal=False)
        r.start(ps[0].id)
        folder = actor_id(r)
        r.act(folder, "fold")
        v = r.view_for(folder)
        me = next(x for x in v["hand"]["players"] if x["id"] == folder)
        self.assertTrue(me["folded"])
        self.assertEqual(len(me["cards"]), 2)
        self.assertTrue(v["my_hand"])
        other = next(x for x in r.view_for(next(p.id for p in ps if p.id != folder))["hand"]["players"]
                     if x["id"] == folder)
        self.assertIsNone(other["cards"], "others still can't see a folded hand")


if __name__ == "__main__":
    unittest.main()
