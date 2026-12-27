import json
import random
import unittest

from felt.room import GameError
from games.kabom import room as kabom_mod
from games.kabom.room import Room
from tests.fakes import FakeClock


def make_room(n=3, seed=3, **settings):
    clock = FakeClock()
    r = Room("KABM", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
    return r, clock, [r.join(f"P{i}") for i in range(n)]


def send(r, pid, t, **kw):
    r.dispatch(pid, t, {"seq": r.match.seq, "round": r.match.round, **kw})


def opened(n=3, **settings):
    r, clock, ps = make_room(n, **settings)
    r.start(ps[0].id)
    for p in ps:
        send(r, p.id, "ready")
    return r, clock, ps


def discard_one(r):
    """The player on turn draws and discards."""
    a = r.match.on_clock()
    send(r, a, "draw")
    send(r, a, "discard")
    return a


class KabomRoom(unittest.TestCase):
    def test_memorising_ends_when_all_are_ready_or_on_the_clock(self):
        r, clock, ps = make_room()
        r.start(ps[0].id)
        self.assertEqual(len(r.view_for(ps[0].id)["match"]["shown"]), 2)
        send(r, ps[0].id, "ready")
        self.assertEqual(r.match.phase, "memorize")
        clock.advance(kabom_mod.HOLDS["memorize"] + 0.1)
        self.assertEqual(r.match.phase, "turn")
        r, _, _ = opened()
        self.assertEqual(r.match.phase, "turn")

    def test_a_shout_leaves_the_turn_clock_and_the_players_move_alone(self):
        r, clock, ps = opened(3, turn_seconds=30)
        discard_one(r)
        turn, deadline = r.match.on_clock(), r.turn_deadline
        stamp = {"seq": r.match.seq, "round": r.match.round}
        clock.advance(10)
        shouter = next(p.id for p in ps if p.id not in (turn, r.match.top_by))
        wrong = next(i for i, v in enumerate(r.match.player(shouter).slots) if v != r.match.pile[-1])
        send(r, shouter, "match", owner=shouter, slot=wrong, top=r.match.top)
        self.assertEqual(r.turn_deadline, deadline, "someone else's shout can't buy or cost time")
        r.dispatch(turn, "draw", stamp)  # sent before the shout arrived: still good
        self.assertEqual(r.match.phase, "drawn")

    def test_second_shouter_is_told_they_were_too_slow(self):
        r, _, ps = opened()
        by = discard_one(r)
        a, b = [p.id for p in ps if p.id != by]
        top, rnd = r.match.top, r.match.round
        r.dispatch(a, "mine", {"slot": 0, "top": top, "round": rnd})
        with self.assertRaises(GameError) as e:
            r.dispatch(b, "mine", {"slot": 0, "top": top, "round": rnd})
        self.assertEqual(e.exception.code, "stale")

    def test_bad_input(self):
        r, _, ps = opened()
        a = r.match.on_clock()
        send(r, a, "draw")
        for bad in (None, "0", -1, 4, True, 1.5):
            with self.assertRaises(GameError):
                send(r, a, "keep", slot=bad)
        send(r, a, "discard")
        for bad in ({"owner": 7, "slot": 0}, {"owner": "nobody", "slot": 0}, {"owner": a, "slot": []}, {}):
            with self.assertRaises(GameError):
                send(r, ps[0].id, "match", top=r.match.top, **bad)

    def test_owing_a_card_puts_you_on_the_clock(self):
        r, clock, ps = opened(3, turn_seconds=20)
        discard_one(r)
        g = r.match
        turn = g.on_clock()
        me, them = [p.id for p in ps if p.id != turn]
        g.player(them).slots[0] = g.pile[-1]
        send(r, me, "match", owner=them, slot=0, top=g.top)
        self.assertEqual(g.on_clock(), me)
        clock.advance(21)
        self.assertIsNone(g.giving, "the table hands one over when time runs out")
        self.assertEqual(g.on_clock(), turn)

    def test_last_call_then_reveal(self):
        r, clock, ps = opened(2)
        a = r.match.on_clock()
        send(r, a, "kabom")
        discard_one(r)
        self.assertEqual(r.match.phase, "lastcall")
        clock.advance(kabom_mod.HOLDS["lastcall"] + 0.1)
        self.assertEqual(r.match.phase, "reveal")
        v = r.view_for(a)["match"]
        self.assertTrue(all(q["cards"] for q in v["players"]))
        for p in ps:
            send(r, p.id, "ready")
        self.assertEqual((r.match.phase, r.match.round), ("memorize", 2))

    def test_whole_game_when_everyone_has_gone(self):
        """Nobody calls KABOM on autopilot, so finish it by hand after a while."""
        r, clock, ps = opened(3, rounds=2, turn_seconds=10)
        for _ in range(3000):
            if r.status == "over":
                break
            clock.advance(6)
            if r.match.phase == "turn" and not r.match.caller and r.match.seq % 40 == 0:
                send(r, r.match.on_clock(), "kabom")
        self.assertEqual(r.status, "over")
        self.assertEqual({p.id for p in r.players.values() if p.wins}, set(r.match.winners))
        self.assertEqual(len(r.match.history), 2)

    def test_restart_mid_turn(self):
        r, clock, ps = opened()
        a = r.match.on_clock()
        send(r, a, "draw")
        again = Room.from_dict(json.loads(json.dumps(r.to_dict())), clock=clock, scheduler=clock, rng=random.Random(1))
        again.restore()
        for p in ps:
            old, new = r.view_for(p.id)["match"], again.view_for(p.id)["match"]
            for m in (old, new):
                m.pop("deadline"), m.pop("turn_started")
            self.assertEqual(old, new)


if __name__ == "__main__":
    unittest.main()
