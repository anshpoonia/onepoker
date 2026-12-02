import json
import random
import unittest

from felt import fairness
from felt.room import GameError
from games.blackjack import room as bj_mod
from games.blackjack.engine import hand_value
from games.blackjack.room import Room
from tests.fakes import FakeClock


def make_room(n=2, seed=4, **settings):
    clock = FakeClock()
    r = Room("JACK", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
    events = []
    r.on_event = lambda room, e: events.append(e)
    players = [r.join(f"P{i}") for i in range(n)]
    return r, clock, players, events


def bet_all(r, ps, amount=100):
    for p in ps:
        r.dispatch(p.id, "bet", {"amount": amount})


def play_out(r, clock, choose=None, limit=400):
    """Act for whoever is on the clock until the round is settled."""
    for _ in range(limit):
        if r.phase != "round":
            return
        rd = r.round
        if rd.phase == "insurance":
            for pid in rd.pending_insurance():
                r.dispatch(pid, "insure", {"value": False, "round": rd.number})
            continue
        if rd.phase == "play":
            pid = rd.on_clock()
            legal = rd.legal_for(pid)
            move = choose(legal) if choose else ("hit" if hand_value(rd.spots[rd.turn[0]].hands[rd.turn[1]].cards)[0] < 15 else "stand")
            r.dispatch(pid, move, {"seq": legal["seq"], "round": legal["round"]})
            continue
        clock.advance(bj_mod.DEALER_STEP + 0.01)
    raise AssertionError("round never finished")


def ledger(tc, r):
    rows = r.standings()
    total_in = sum(x["buy_in"] for x in rows)
    total_out = sum(x["final"] for x in rows)
    tc.assertEqual(total_in - total_out, r.room_view()["house"], "the house's net is exactly what players lost")


class Betting(unittest.TestCase):
    def test_bet_validation_and_window(self):
        r, clock, ps, _ = make_room(3, min_bet=10, max_bet=200)
        r.start(ps[0].id)
        self.assertEqual(r.phase, "betting")
        for bad in (5, 500, "lots", -10, 2000):
            with self.assertRaises(GameError):
                r.dispatch(ps[0].id, "bet", {"amount": bad})
        r.dispatch(ps[0].id, "bet", {"amount": 50})
        self.assertAlmostEqual(r.deal_at - clock(), bj_mod.BET_WINDOW)
        r.dispatch(ps[1].id, "bet", {"amount": 0})  # sits this one out
        r.dispatch(ps[2].id, "bet", {"amount": 200})
        self.assertAlmostEqual(r.deal_at - clock(), bj_mod.ALL_IN_DELAY, msg="everyone decided -> deal soon")
        clock.advance(bj_mod.ALL_IN_DELAY + 0.01)
        self.assertEqual(r.phase, "round")
        self.assertEqual({s.id for s in r.round.spots}, {ps[0].id, ps[2].id})
        self.assertEqual(r.view_for(ps[0].id)["players"][0]["stack"], 950)

    def test_window_deals_whoever_bet(self):
        r, clock, ps, _ = make_room(3)
        r.start(ps[0].id)
        r.dispatch(ps[1].id, "bet", {"amount": 30})
        clock.advance(bj_mod.BET_WINDOW + 0.1)
        self.assertEqual(r.phase, "round")
        self.assertEqual([s.id for s in r.round.spots], [ps[1].id])

    def test_no_bets_no_deal(self):
        r, clock, ps, _ = make_room(2)
        r.start(ps[0].id)
        clock.advance(120)
        self.assertEqual(r.phase, "betting")
        self.assertIsNone(r.deal_at)

    def test_auto_rebet(self):
        r, clock, ps, _ = make_room(1)
        r.start(ps[0].id)
        r.dispatch(ps[0].id, "rebet", {"value": True})
        r.dispatch(ps[0].id, "bet", {"amount": 40})
        clock.advance(2)
        play_out(r, clock)
        clock.advance(bj_mod.RESULT_DELAY + 3)
        self.assertEqual(r.phase, "round", "auto-rebet dealt the next round by itself")
        self.assertEqual(r.round.spots[0].hands[0].bet, 40)


class Rounds(unittest.TestCase):
    def test_full_round_and_ledger(self):
        r, clock, ps, _ = make_room(3)
        r.start(ps[0].id)
        bet_all(r, ps, 100)
        clock.advance(2)
        self.assertIn(r.round.phase, ("insurance", "play", "dealer", "done"))
        hole = r.round.dealer[1]
        if not r.round.hole_shown:
            for p in ps:
                v = r.view_for(p.id)
                self.assertIsNone(v["round"]["dealer"]["cards"][1], "hole card is face down")
        play_out(r, clock)
        self.assertEqual(r.phase, "results")
        self.assertIn(hole, r.view_for(ps[0].id)["round"]["dealer"]["cards"])
        ledger(self, r)
        clock.advance(bj_mod.RESULT_DELAY + 3)
        self.assertEqual(r.phase, "betting")

    def test_turn_timer_stands_and_insurance_window_closes(self):
        r, clock, ps, _ = make_room(2, turn_seconds=10)
        r.start(ps[0].id)
        bet_all(r, ps, 50)
        clock.advance(2)
        for _ in range(600):
            if r.phase != "round":
                break
            clock.advance(1)
        self.assertEqual(r.phase, "results", "nobody acted, the table still finished the round")
        ledger(self, r)

    def test_disconnected_player_gets_grace(self):
        r, clock, ps, _ = make_room(1, turn_seconds=0)
        r.start(ps[0].id)
        bet_all(r, ps, 50)
        clock.advance(2)
        if r.round.phase == "insurance":
            r.dispatch(ps[0].id, "insure", {"value": False})
        if r.round.phase != "play":
            self.skipTest("dealt a natural")
        self.assertIsNone(r.turn_deadline)
        r.disconnect(ps[0].id)
        self.assertAlmostEqual(r.turn_deadline - clock(), bj_mod.DISCONNECT_GRACE)

    def test_stale_moves_rejected(self):
        r, clock, ps, _ = make_room(2)
        r.start(ps[0].id)
        bet_all(r, ps, 50)
        clock.advance(2)
        if r.round.phase != "play":
            self.skipTest("no decisions this deal")
        pid = r.round.on_clock()
        other = next(p.id for p in ps if p.id != pid)
        with self.assertRaises(GameError):
            r.dispatch(other, "hit", {"seq": r.round.seq})
        with self.assertRaises(GameError) as e:
            r.dispatch(pid, "hit", {"seq": r.round.seq - 1})
        self.assertEqual(e.exception.code, "stale")

    def test_leave_mid_round_cashes_out_after(self):
        r, clock, ps, _ = make_room(3)
        r.start(ps[0].id)
        bet_all(r, ps, 100)
        clock.advance(2)
        r.leave(ps[1].id)
        self.assertIn(ps[1].id, r.players)
        self.assertTrue(r.players[ps[1].id].leaving)
        play_out(r, clock)
        clock.advance(bj_mod.RESULT_DELAY + 3)
        self.assertNotIn(ps[1].id, r.players)
        ledger(self, r)

    def test_chips_granted_mid_round_land_after(self):
        r, clock, ps, _ = make_room(1)
        r.start(ps[0].id)
        bet_all(r, ps, 100)
        clock.advance(2)
        r.give_chips(ps[0].id, ps[0].id, 500)
        self.assertEqual(r.players[ps[0].id].pending_chips, 500)
        play_out(r, clock)
        clock.advance(bj_mod.RESULT_DELAY + 3)
        self.assertEqual(r.players[ps[0].id].pending_chips, 0)
        ledger(self, r)

    def test_rebuy_only_when_busted(self):
        r, clock, ps, _ = make_room(1, starting_stack=100, min_bet=60)
        r.start(ps[0].id)
        with self.assertRaises(GameError):
            r.rebuy(ps[0].id)
        r.players[ps[0].id].stack = 30
        r.players[ps[0].id].buy_in = 100
        r.rebuy(ps[0].id)
        self.assertEqual(r.players[ps[0].id].stack, 130)

    def test_end_mid_round_returns_bets_and_publishes_the_shoe(self):
        r, clock, ps, events = make_room(2)
        r.start(ps[0].id)
        bet_all(r, ps, 100)
        clock.advance(2)
        r.end_game(ps[0].id)
        self.assertEqual(r.status, "over")
        self.assertEqual([p.stack for p in r.players.values()], [1000, 1000])
        shoes = [e for e in events if e["type"] == "shoe"]
        self.assertEqual(len(shoes), 1)
        hashes = [fairness.item_hash(s, c) for s, c in zip(shoes[0]["salts"], shoes[0]["cards"])]
        self.assertEqual(fairness.root_of(hashes), shoes[0]["root"])
        r.reset(ps[0].id)
        self.assertEqual(r.status, "lobby")


class Shoes(unittest.TestCase):
    def test_reshuffle_at_the_cut_card(self):
        r, clock, ps, events = make_room(1, decks=1, penetration=50)
        r.start(ps[0].id)
        first = r.shoe.number
        r.dispatch(ps[0].id, "rebet", {"value": True})
        r.dispatch(ps[0].id, "bet", {"amount": 10})
        for _ in range(40):
            clock.advance(2)
            play_out(r, clock)
            clock.advance(bj_mod.RESULT_DELAY + 1)
            if r.shoe.number > first:
                break
        self.assertGreater(r.shoe.number, first)
        self.assertTrue(any(e["type"] == "shoe" and e["number"] == first for e in events))

    def test_changing_decks_brings_a_new_shoe(self):
        r, clock, ps, _ = make_room(1, decks=6)
        r.start(ps[0].id)
        r.update_settings(ps[0].id, {"decks": 2})
        r.dispatch(ps[0].id, "bet", {"amount": 10})
        clock.advance(2)
        play_out(r, clock)
        clock.advance(bj_mod.RESULT_DELAY + 1)
        self.assertEqual(r.shoe.decks, 2)
        with self.assertRaises(GameError):
            Room.clean_settings({"decks": 3})

    def test_count_helper_only_when_enabled(self):
        r, clock, ps, _ = make_room(1)
        r.start(ps[0].id)
        self.assertNotIn("running", r.view_for(ps[0].id)["room"]["shoe"])
        r.update_settings(ps[0].id, {"count_help": True})
        self.assertIn("running", r.view_for(ps[0].id)["room"]["shoe"])


class Persistence(unittest.TestCase):
    def test_round_trip_mid_round(self):
        r, clock, ps, _ = make_room(2, turn_seconds=30)
        r.start(ps[0].id)
        bet_all(r, ps, 100)
        clock.advance(2)
        blob = json.dumps(r.to_dict())
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(json.loads(blob), clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.round.view(), r.round.view())
        self.assertEqual(r2.shoe.pos, r.shoe.pos)
        play_out(r2, clock2)
        self.assertEqual(r2.phase, "results")
        ledger(self, r2)


class Chaos(unittest.TestCase):
    def test_chaos(self):
        rng = random.Random(21)
        for trial in range(15):
            clock = FakeClock()
            r = Room("CHAO", Room.clean_settings({"decks": rng.choice([1, 2, 6]), "turn_seconds": 10,
                                                    "surrender": rng.random() < 0.5, "starting_stack": 300}),
                     clock=clock, scheduler=clock, rng=random.Random(trial))
            names = iter(f"N{i}" for i in range(1000))
            for _ in range(rng.randint(1, 4)):
                r.join(next(names))
            for step in range(600):
                pids = list(r.players)
                roll = rng.random()
                try:
                    if roll < 0.03 and len(pids) < 7:
                        r.join(next(names))
                    elif roll < 0.05 and len(pids) > 1:
                        r.leave(rng.choice(pids))
                    elif roll < 0.06 and len(pids) > 1:
                        r.kick(r.host_id, rng.choice([p for p in pids if p != r.host_id]))
                    elif roll < 0.1 and pids:
                        r.disconnect(rng.choice(pids))
                    elif roll < 0.15 and pids:
                        r.connect(rng.choice(pids))
                    elif roll < 0.2 and r.status != "playing" and r.host_id:
                        (r.start if r.status == "lobby" else r.reset)(r.host_id)
                    elif roll < 0.21 and r.status == "playing" and r.host_id:
                        r.set_paused(r.host_id, not r.paused)
                    elif roll < 0.215 and r.status == "playing" and r.host_id:
                        r.end_game(r.host_id)
                    elif roll < 0.23 and pids and r.host_id:
                        r.give_chips(r.host_id, rng.choice(pids), rng.randint(1, 300))
                    elif roll < 0.25 and pids:
                        r.rebuy(rng.choice(pids))
                    elif roll < 0.4 and r.phase == "betting" and pids:
                        r.dispatch(rng.choice(pids), "bet", {"amount": rng.choice([0, 10, 25, 50, 100, 400])})
                    elif roll < 0.7 and r.round_live:
                        rd = r.round
                        if rd.phase == "insurance" and rd.pending_insurance():
                            pid = rng.choice(rd.pending_insurance())
                            r.dispatch(pid, "insure", {"value": rng.random() < 0.3})
                        elif rd.phase == "play":
                            pid = rd.on_clock()
                            legal = rd.legal_for(pid)
                            moves = ["hit", "stand"] + [m for m in ("double", "split", "surrender") if legal[m]]
                            r.dispatch(pid, rng.choice(moves), {"seq": legal["seq"]})
                    else:
                        clock.advance(rng.choice([0.5, 1, 3, 11]))
                except GameError:
                    pass
                # Invariants.
                for p in r.players.values():
                    self.assertGreaterEqual(p.stack, 0)
                ledger(self, r)
                if r.status == "playing" and not r.paused:
                    if r.round_live and r.round.phase in ("insurance", "play"):
                        self.assertIn("turn", r._timers, "someone is always on the clock")
                    if r.round_live and r.round.phase == "dealer":
                        self.assertIn("dealer", r._timers)
                    if r.phase == "betting" and r.bets:
                        self.assertIn("deal", r._timers)
                    if r.phase == "results":
                        self.assertIn("next", r._timers)
                if r.round is not None and not r.round.hole_shown and r.shoe and r.shoe.decks == 1:
                    for pid in list(r.players)[:1]:
                        blob = json.dumps(r.view_for(pid)["round"])
                        self.assertNotIn(f'"{r.round.dealer[1]}"', blob)
                json.dumps(r.to_dict())


if __name__ == "__main__":
    unittest.main()
