import json
import random
import unittest

from felt.room import GameError
from games.dice import room as dice_mod
from games.dice.room import Room
from games.poker.room import Room as PokerRoom
from tests.fakes import FakeClock


def make_room(n=3, **settings):
    clock = FakeClock()
    r = Room("DICE", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(7))
    players = [r.join(f"P{i}") for i in range(n)]
    return r, clock, players


def actor(r):
    m = r.match
    return m.players[m.turn].id if m and m.turn is not None else None


def act(r, pid, kind="bid", **kw):
    m = r.match
    msg = {"seq": m.seq, "round": m.round, **kw}
    r.dispatch(pid, kind, msg)


class DiceRoomBasics(unittest.TestCase):
    def test_start_needs_host_and_two_players(self):
        r, _, ps = make_room(1)
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        p2 = r.join("Late")
        with self.assertRaises(GameError):
            r.start(p2.id)
        r.start(ps[0].id)
        self.assertEqual(r.status, "playing")
        self.assertEqual(r.match.total_dice(), 10)

    def test_settings_validation(self):
        with self.assertRaises(GameError):
            Room.clean_settings({"start_dice": 0})
        with self.assertRaises(GameError):
            Room.clean_settings({"start_dice": 11})
        with self.assertRaises(GameError):
            Room.clean_settings({"turn_seconds": 3})
        s = Room.clean_settings({"start_dice": "3", "wild_ones": False})
        self.assertEqual((s["start_dice"], s["wild_ones"], s["spot_on"]), (3, False, True))

    def test_views_never_leak_dice(self):
        r, _, ps = make_room(4)
        r.start(ps[0].id)
        for viewer in ps:
            v = r.view_for(viewer.id)
            for p in v["match"]["players"]:
                if p["id"] == viewer.id:
                    self.assertEqual(p["dice"], r.match.player(viewer.id).dice)
                else:
                    self.assertIsNone(p["dice"])
            self.assertNotIn("fairness", v["match"])

    def test_bid_flow_and_stale_rejection(self):
        r, clock, ps = make_room(3)
        r.start(ps[0].id)
        a = actor(r)
        m = r.match
        old = {"seq": m.seq, "round": m.round}
        act(r, a, "bid", q=2, face=3)
        b = actor(r)
        self.assertNotEqual(a, b)
        with self.assertRaises(GameError) as e:
            r.dispatch(b, "bid", {**old, "q": 3, "face": 3})
        self.assertEqual(e.exception.code, "stale")
        with self.assertRaises(GameError):
            act(r, a, "bid", q=5, face=5)  # not their turn
        with self.assertRaises(GameError):
            act(r, b, "bid", q="lots", face=3)
        act(r, b, "liar")
        self.assertEqual(r.match.phase, "reveal")
        self.assertIsNotNone(r.next_round_at)
        self.assertIn("fairness", r.view_for(ps[2].id)["match"])
        clock.advance(dice_mod.REVEAL_BASE + 3)
        self.assertEqual(r.match.phase, "bidding")
        self.assertEqual(r.match.round, 2)
        self.assertEqual(r.match.total_dice(), 14)

    def test_unknown_commands_are_rejected(self):
        r, _, ps = make_room(2)
        for t in ("_finish", "__class__", "start ", "BID", 5, None, "x" * 40):
            with self.assertRaises(GameError):
                r.dispatch(ps[0].id, t, {})

    def test_full_game_on_timeouts_crowns_a_winner_and_can_restart(self):
        r, clock, ps = make_room(3, start_dice=2, turn_seconds=10)
        r.start(ps[0].id)
        for _ in range(500):
            if r.status == "over":
                break
            clock.advance(11)
        self.assertEqual(r.status, "over")
        self.assertIsNotNone(r.winner_id)
        self.assertEqual(sum(p.wins for p in r.players.values()), 1)
        v = r.view_for(ps[1].id)
        self.assertEqual(len(v["match"]["placings"]), 3)
        self.assertEqual(v["standings"][0]["wins"], 1)
        # Everyone timed out twice, so they're away; starting again brings them back.
        r.start(ps[0].id)
        self.assertEqual(r.game_no, 2)
        self.assertTrue(all(p.away is None for p in r.players.values()))

    def test_timeouts_make_a_player_away_and_acting_brings_them_back(self):
        r, clock, ps = make_room(2, turn_seconds=20)
        r.start(ps[0].id)
        slow = actor(r)
        clock.advance(20.1)
        self.assertEqual(r.players[slow].missed, 1)
        # Opponent responds; then the slow player times out again -> away.
        act(r, actor(r), "bid", q=r.match.bid[0] + 1, face=r.match.bid[1])
        clock.advance(20.1)
        if r.match.phase == "reveal":
            self.skipTest("auto-move happened to challenge")
        self.assertEqual(r.players[slow].away, "timeout")
        # Away players are auto-played quickly.
        other = actor(r)
        act(r, other, "bid", q=min(r.match.total_dice(), r.match.bid[0] + 1), face=6)
        if r.match.phase == "bidding" and actor(r) == slow:
            self.assertLessEqual(r.turn_deadline - clock(), dice_mod.AWAY_DELAY + 0.01)
        r.dispatch(slow, "back", {})
        self.assertIsNone(r.players[slow].away)

    def test_disconnected_player_gets_grace_then_auto_and_returns_on_reconnect(self):
        r, clock, ps = make_room(3, turn_seconds=0)
        r.start(ps[0].id)
        a = actor(r)
        self.assertIsNone(r.turn_deadline, "no timer while connected and no limit")
        r.disconnect(a)
        self.assertAlmostEqual(r.turn_deadline - clock(), dice_mod.DISCONNECT_GRACE)
        clock.advance(dice_mod.DISCONNECT_GRACE + 0.1)
        self.assertEqual(r.players[a].away, "disconnected")
        r.connect(a)
        self.assertIsNone(r.players[a].away)

    def test_pause_freezes_turns_and_rounds(self):
        r, clock, ps = make_room(2, turn_seconds=10)
        r.start(ps[0].id)
        r.set_paused(ps[0].id, True)
        self.assertIsNone(r.turn_deadline)
        seq = r.match.seq
        clock.advance(100)
        self.assertEqual(r.match.seq, seq)
        act(r, actor(r), "bid", q=1, face=6)  # playing on while paused is fine
        act(r, actor(r), "liar")
        clock.advance(100)
        self.assertEqual(r.match.phase, "reveal", "no new round while paused")
        r.set_paused(ps[0].id, False)
        clock.advance(2)
        self.assertEqual(r.match.phase, "bidding")

    def test_leaving_mid_round_rerolls_and_last_player_wins(self):
        r, clock, ps = make_room(3)
        r.start(ps[0].id)
        act(r, actor(r), "bid", q=1, face=4)
        rnd = r.match.round
        r.leave(ps[1].id)
        self.assertEqual(r.match.round, rnd + 1)
        self.assertEqual(r.match.total_dice(), 10)
        self.assertEqual(r.status, "playing")
        r.kick(ps[0].id, ps[2].id)
        self.assertEqual(r.status, "over")
        self.assertEqual(r.winner_id, ps[0].id)
        self.assertEqual(r.players[ps[0].id].wins, 1)
        rows = {row["name"]: row for row in r.standings()}
        self.assertTrue(rows["P1"]["left"] and rows["P2"]["left"])

    def test_join_mid_game_spectates_until_next_game(self):
        r, clock, ps = make_room(2, start_dice=1, turn_seconds=5)
        r.start(ps[0].id)
        late = r.join("Late")
        v = r.view_for(late.id)
        me = next(p for p in v["players"] if p["id"] == late.id)
        self.assertTrue(me["spectating"])
        self.assertNotIn("legal", v)
        while r.status == "playing":
            clock.advance(6)
        r.start(ps[0].id)
        self.assertIsNotNone(r.match.player(late.id))

    def test_long_gone_players_sit_out_new_games(self):
        r, clock, ps = make_room(3)
        r.disconnect(ps[2].id)
        clock.advance(dice_mod.AWAY_AFTER + 1)
        r.start(ps[0].id)
        self.assertIsNone(r.match.player(ps[2].id))
        self.assertEqual(r.match.total_dice(), 10)
        r.end_game(ps[0].id)
        r.disconnect(ps[1].id)
        clock.advance(dice_mod.AWAY_AFTER + 1)
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        r.connect(ps[1].id)
        r.start(ps[0].id)

    def test_end_game_has_no_winner(self):
        r, _, ps = make_room(2)
        r.start(ps[0].id)
        r.end_game(ps[0].id)
        self.assertEqual(r.status, "over")
        self.assertIsNone(r.winner_id)
        self.assertEqual(sum(p.wins for p in r.players.values()), 0)
        r.reset_scores(ps[0].id)
        self.assertEqual(r.game_no, 0)

    def test_persistence_round_trip_mid_round(self):
        r, clock, ps = make_room(3, turn_seconds=30)
        r.start(ps[0].id)
        act(r, actor(r), "bid", q=2, face=5)
        blob = json.dumps(r.to_dict())
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(json.loads(blob), clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.match.bid, [2, 5])
        self.assertEqual(r2.match.player(ps[1].id).dice, r.match.player(ps[1].id).dice)
        self.assertGreaterEqual(r2.turn_deadline - clock2(), dice_mod.RESTORE_GRACE - 0.01)
        self.assertTrue(all(not p.connected for p in r2.players.values()))
        r2.connect(ps[0].id)
        nxt = actor(r2)
        r2.dispatch(nxt, "liar", {"seq": r2.match.seq})
        self.assertEqual(r2.match.phase, "reveal")


class Switching(unittest.TestCase):
    def test_adopt_keeps_people_tokens_host_and_log(self):
        clock = FakeClock()
        poker = PokerRoom("ABCD", None, clock=clock, scheduler=clock)
        a, b = poker.join("Ann"), poker.join("Bo")
        poker.chat(b.id, "dice next?")
        poker.make_host(a.id, b.id)
        dice = Room.adopt(poker, Room.clean_settings({"start_dice": 3}))
        self.assertEqual(set(dice.players), {a.id, b.id})
        self.assertEqual(dice.players[a.id].token, a.token)
        self.assertEqual(dice.host_id, b.id)
        self.assertTrue(any(e["text"] == "dice next?" for e in dice.log))
        dice.start(b.id)
        self.assertEqual(dice.match.total_dice(), 6)
        back = PokerRoom.adopt(dice, PokerRoom.DEFAULT_SETTINGS)
        self.assertEqual(back.players[a.id].stack, PokerRoom.DEFAULT_SETTINGS["starting_stack"])


class Chaos(unittest.TestCase):
    """Random joins, leaves, kicks, disconnects, moves and timeouts. The table
    must never wedge: while a game runs, someone is always on the clock."""

    def test_chaos(self):
        rng = random.Random(77)
        for trial in range(25):
            clock = FakeClock()
            r = Room("CHAO", Room.clean_settings({"start_dice": rng.randint(1, 4), "turn_seconds": 15,
                                                    "wild_ones": rng.random() < 0.5}),
                     clock=clock, scheduler=clock, rng=random.Random(trial))
            names = iter(f"N{i}" for i in range(1000))
            for _ in range(rng.randint(2, 5)):
                r.join(next(names))
            for step in range(400):
                pids = list(r.players)
                roll = rng.random()
                try:
                    if roll < 0.05 and len(pids) < 10:
                        r.join(next(names))
                    elif roll < 0.08 and len(pids) > 1:
                        r.leave(rng.choice(pids))
                    elif roll < 0.10 and len(pids) > 1:
                        r.kick(r.host_id, rng.choice([p for p in pids if p != r.host_id]))
                    elif roll < 0.18 and pids:
                        r.disconnect(rng.choice(pids))
                    elif roll < 0.26 and pids:
                        r.connect(rng.choice(pids))
                    elif roll < 0.32 and r.status != "playing" and r.host_id:
                        r.start(r.host_id)
                    elif roll < 0.34 and r.status == "playing" and r.host_id:
                        r.set_paused(r.host_id, not r.paused)
                    elif roll < 0.35 and r.status == "playing" and r.host_id:
                        r.end_game(r.host_id)
                    elif roll < 0.75 and r.live and r.match.phase == "bidding":
                        a = actor(r)
                        m = r.match
                        if m.bid and rng.random() < 0.3:
                            act(r, a, "liar")
                        else:
                            opts = [(f, m.min_quantity(f)) for f in range(1, 7) if m.min_quantity(f)]
                            if opts:
                                f, q = rng.choice(opts)
                                act(r, a, "bid", q=q, face=f)
                            else:
                                act(r, a, "liar")
                    else:
                        clock.advance(rng.choice([1, 3, 8, 16]))
                except GameError:
                    pass
                # Invariants.
                if r.live and r.match.phase == "bidding" and not r.paused:
                    a = actor(r)
                    self.assertIn(a, r.players, "the player on the clock is still seated")
                    if r.settings["turn_seconds"] or not r.players[a].connected or r.players[a].away:
                        self.assertIsNotNone(r.turn_deadline, "someone is always on the clock")
                        self.assertIn("turn", r._timers)
                if r.live and r.match.phase == "reveal" and not r.paused:
                    self.assertIn("next", r._timers)
                if r.live:
                    for cup in r.match.players:
                        if not cup.out:
                            self.assertIn(cup.id, r.players, "departed players have no dice in play")
                            if r.match.phase == "bidding":
                                self.assertEqual(len(cup.dice), cup.count)
                json.dumps(r.to_dict())
                for pid in list(r.players)[:2]:
                    json.dumps(r.view_for(pid))
            wins = sum(p.wins for p in r.players.values()) + sum(d.get("wins", 0) for d in r.departed)
            self.assertLessEqual(wins, r.game_no)


if __name__ == "__main__":
    unittest.main()
