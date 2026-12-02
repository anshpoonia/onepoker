import json
import random
import unittest

from felt.room import GameError
from games.bridge import room as bridge_mod
from games.bridge.engine import is_bot
from games.bridge.room import Room
from tests.fakes import FakeClock


def make_room(n=2, seed=6, **settings):
    clock = FakeClock()
    r = Room("BRDG", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
    players = [r.join(f"P{i}") for i in range(n)]
    return r, clock, players


def wait_for_human(r, clock, pid, limit=600):
    for _ in range(limit):
        if r.match.on_clock() == pid or r.status != "playing":
            return True
        clock.advance(0.5)
    return False


class Seats(unittest.TestCase):
    def test_auto_seating_puts_the_first_two_together(self):
        r, _, ps = make_room(5)
        self.assertEqual([p.compass for p in ps], [2, 0, 3, 1, None])
        self.assertEqual(r.seat_map(), [ps[1].id, ps[3].id, ps[0].id, ps[2].id])

    def test_sit_and_stand(self):
        r, _, ps = make_room(2)
        with self.assertRaises(GameError):
            r.dispatch(ps[1].id, "sit", {"seat": 2})  # South is taken
        r.dispatch(ps[1].id, "sit", {"seat": 1})
        self.assertEqual(ps[1].compass, 1)
        r.dispatch(ps[0].id, "stand", {})
        self.assertIsNone(ps[0].compass)
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "sit", {"seat": 9})

    def test_needs_someone_seated(self):
        r, _, ps = make_room(1)
        r.dispatch(ps[0].id, "stand", {})
        with self.assertRaises(GameError):
            r.start(ps[0].id)


class Playing(unittest.TestCase):
    def test_robots_fill_seats_and_humans_get_hints(self):
        r, clock, ps = make_room(1)
        r.start(ps[0].id)
        m = r.match
        self.assertEqual(sum(not is_bot(x) for x in m.seat_ids), 1)
        self.assertTrue(wait_for_human(r, clock, ps[0].id))
        v = r.view_for(ps[0].id)
        self.assertIn("legal", v)
        self.assertIn("hint", v)
        if v["legal"]["kind"] == "call":
            self.assertIn(v["hint"]["call"], v["legal"]["calls"])
            self.assertTrue(v["hint"]["why"])
        r.update_settings(ps[0].id, {"teach": False})
        self.assertNotIn("hint", r.view_for(ps[0].id))

    def test_moves_and_stale_guard(self):
        r, clock, ps = make_room(1, turn_seconds=0)
        r.start(ps[0].id)
        self.assertTrue(wait_for_human(r, clock, ps[0].id))
        legal = r.match.legal_for(ps[0].id)
        old = {"seq": legal["seq"] - 1, "round": legal["round"]}
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "call" if legal["kind"] == "call" else "play",
                       {"call": "P", "card": "2c", **old})
        if legal["kind"] == "call":
            with self.assertRaises(GameError):
                r.dispatch(ps[0].id, "call", {"call": "8N", "seq": legal["seq"]})
            r.dispatch(ps[0].id, "call", {"call": "P", "seq": legal["seq"], "round": legal["round"]})
        else:
            r.dispatch(ps[0].id, "play", {"card": legal["cards"][0], "seq": legal["seq"]})
        self.assertGreater(r.match.seq, legal["seq"])

    def test_full_game_credits_both_partners(self):
        r, clock, ps = make_room(2, deals=2, turn_seconds=10)
        r.start(ps[0].id)
        for _ in range(20000):
            if r.status == "over":
                break
            clock.advance(1.0)
        self.assertEqual(r.status, "over")
        m = r.match
        self.assertEqual(len(m.history), 2)
        if m.winner_side == 0:  # the two humans sit North–South
            self.assertEqual([p.wins for p in ps], [1, 1])
        else:
            self.assertEqual([p.wins for p in ps], [0, 0])
        self.assertTrue(any("🏆" in e["text"] or "tie" in e["text"] for e in r.log))

    def test_leaving_hands_the_seat_to_a_robot_and_sitting_back_between_deals(self):
        r, clock, ps = make_room(2, turn_seconds=10)
        r.start(ps[0].id)
        r.leave(ps[1].id)
        self.assertTrue(is_bot(r.match.seat_ids[0]))
        late = r.join("Late")
        self.assertIsNone(late.compass, "joined mid-game: watching")
        with self.assertRaises(GameError):
            r.dispatch(late.id, "sit", {"seat": 0})  # not mid-deal
        for _ in range(5000):
            if r.match.between():
                break
            clock.advance(1.0)
        self.assertTrue(r.match.between())
        r.dispatch(late.id, "sit", {"seat": 0})
        self.assertEqual(r.match.seat_ids[0], late.id)
        clock.advance(bridge_mod.DEAL_PAUSE + 1)
        self.assertEqual(r.match.phase, "auction")

    def test_persistence_round_trip(self):
        r, clock, ps = make_room(2, turn_seconds=30)
        r.start(ps[0].id)
        for _ in range(8):
            clock.advance(1.2)
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(json.loads(json.dumps(r.to_dict())), clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.match.deal.hands, r.match.deal.hands)
        self.assertEqual(r2.match.deal.calls, r.match.deal.calls)
        self.assertEqual(r2.seat_map(), r.seat_map())


class Chaos(unittest.TestCase):
    def test_chaos(self):
        rng = random.Random(31)
        for trial in range(10):
            clock = FakeClock()
            r = Room("CHAO", Room.clean_settings({"deals": rng.randint(1, 3), "turn_seconds": 20}),
                     clock=clock, scheduler=clock, rng=random.Random(trial))
            names = iter(f"N{i}" for i in range(1000))
            for _ in range(rng.randint(1, 5)):
                r.join(next(names))
            for step in range(700):
                pids = list(r.players)
                roll = rng.random()
                try:
                    if roll < 0.03 and len(pids) < 8:
                        r.join(next(names))
                    elif roll < 0.05 and len(pids) > 1:
                        r.leave(rng.choice(pids))
                    elif roll < 0.07 and pids:
                        r.disconnect(rng.choice(pids))
                    elif roll < 0.1 and pids:
                        r.connect(rng.choice(pids))
                    elif roll < 0.14 and pids:
                        r.dispatch(rng.choice(pids), rng.choice(["sit", "stand"]), {"seat": rng.randint(0, 3)})
                    elif roll < 0.18 and r.status != "playing" and r.host_id:
                        r.start(r.host_id)
                    elif roll < 0.19 and r.status == "playing" and r.host_id:
                        r.set_paused(r.host_id, not r.paused)
                    elif roll < 0.195 and r.status == "playing" and r.host_id:
                        r.end_game(r.host_id)
                    elif roll < 0.6 and r.live and r.match.on_clock() in r.players:
                        pid = r.match.on_clock()
                        legal = r.match.legal_for(pid)
                        if legal["kind"] == "call":
                            r.dispatch(pid, "call", {"call": rng.choice(legal["calls"][:6]), "seq": legal["seq"]})
                        else:
                            r.dispatch(pid, "play", {"card": rng.choice(legal["cards"]), "seq": legal["seq"]})
                    else:
                        clock.advance(rng.choice([0.5, 1.2, 3, 21]))
                except GameError:
                    pass
                if r.live and r.match.on_clock() and not r.paused:
                    self.assertIn("turn", r._timers, "someone (or a robot) is always on the clock")
                if r.live and r.match.between() and not r.paused:
                    self.assertIn("next", r._timers)
                if r.match and r.match.deal:
                    d = r.match.deal
                    self.assertEqual(sum(len(h) for h in d.hands) + sum(len(t["cards"]) for t in d.tricks)
                                     + len(d.trick), 52)
                seats = [p.compass for p in r.players.values() if p.compass is not None]
                self.assertEqual(len(seats), len(set(seats)), "one person per seat")
                json.dumps(r.to_dict())
                for pid in list(r.players)[:2]:
                    json.dumps(r.view_for(pid))


if __name__ == "__main__":
    unittest.main()
