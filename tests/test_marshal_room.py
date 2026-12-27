"""The Marshal table: turn clock, people dropping out, robots, colours, saving."""
import json
import random
import unittest

from felt.room import GameError
from games.marshal.room import DEFAULT_SETTINGS, Room
from games.marshal.world import IDS
from tests.fakes import FakeClock


def make(n=3, start=True, seed=4, **settings):
    clock = FakeClock()
    settings.setdefault("setup", 2)
    r = Room("WARS", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
    ps = [r.join(f"P{i}") for i in range(n)]
    for p in ps:
        r.connect(p.id)
    if start:
        r.start(ps[0].id)
    return r, clock, ps


def reload(r, clock):
    data = json.loads(json.dumps(r.to_dict()))
    return Room.from_dict(data, clock=clock, scheduler=clock, rng=random.Random(5))


def on_turn(r):
    return next((p for p in r.players.values() if p.id == r.match.on_clock()), None)


def do(r, pid, t, **msg):
    r.dispatch(pid, t, {"seq": r.match.seq, "round": r.match.round, **msg})


class Settings(unittest.TestCase):
    def test_limits(self):
        for bad in ({"goal": 3}, {"setup": -1}, {"chunk": 2}, {"robots": 6}, {"skill": 3}, {"rounds": 3}, {"turn_seconds": 3}, {"goal": "world"}):
            with self.assertRaises(GameError, msg=str(bad)):
                Room.clean_settings(bad)
        self.assertEqual(Room.clean_settings({}), DEFAULT_SETTINGS)

    def test_solo_needs_a_robot(self):
        r, clock, ps = make(1, start=False)
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        self.assertEqual(r.status, "lobby")
        r.dispatch(ps[0].id, "settings", {"settings": {"robots": 2}})
        r.start(ps[0].id)
        self.assertEqual(len(r.match.order), 3)

    def test_robots_only_fill_empty_seats(self):
        r, clock, ps = make(4, robots=5)
        self.assertEqual((len(r.match.order), len(r.robots)), (6, 2))
        self.assertEqual(len(set(r.robots.values())), 2)


class Colours(unittest.TestCase):
    def test_picking(self):
        r, clock, (a, b, c) = make(3, start=False)
        r.dispatch(a.id, "colour", {"colour": 4})
        with self.assertRaises(GameError):
            r.dispatch(b.id, "colour", {"colour": 4})
        for bad in (6, -1, "red", True, [1]):
            with self.assertRaises(GameError):
                r.dispatch(b.id, "colour", {"colour": bad})
        r.dispatch(a.id, "colour", {"colour": None})
        r.dispatch(b.id, "colour", {"colour": 4})
        r.start(a.id)
        self.assertEqual(r.colours[b.id], 4)
        self.assertEqual(len(set(r.colours.values())), 3)
        with self.assertRaises(GameError):
            r.dispatch(b.id, "colour", {"colour": 1})

    def test_six_armies_six_colours(self):
        r, clock, ps = make(2, robots=4)
        self.assertEqual(sorted(r.colours.values()), list(range(6)))
        self.assertEqual(set(r.colours), set(r.match.order))

    def test_a_colour_is_free_again_when_someone_leaves(self):
        r, clock, (a, b, c) = make(3, start=False)
        r.dispatch(b.id, "colour", {"colour": 2})
        r.leave(b.id)
        r.dispatch(a.id, "colour", {"colour": 2})
        self.assertEqual(r.colours, {a.id: 2})


class Clock(unittest.TestCase):
    def test_every_move_restarts_the_clock(self):
        r, clock, ps = make(3, turn_seconds=60)
        p = on_turn(r)
        clock.advance(50)
        do(r, p.id, "deploy", puts={r.match.lands(p.id)[0]: 1})
        clock.advance(50)
        self.assertIsNone(p.away)
        self.assertEqual(r.match.current, p.id)
        clock.advance(11)
        self.assertGreater(r.match.seq, 1)

    def test_running_out_of_time_never_attacks_for_you(self):
        r, clock, ps = make(3, turn_seconds=45)
        p = on_turn(r)
        lands = set(r.match.lands(p.id))
        t = 0
        while r.match.current == p.id and t < 400:
            clock.advance(5)
            t += 5
        self.assertNotEqual(r.match.current, p.id)
        self.assertTrue(lands >= set(r.match.lands(p.id)) and len(r.match.lands(p.id)) == len(lands))

    def test_no_timer_means_no_timer(self):
        r, clock, ps = make(3, turn_seconds=0)
        seq = r.match.seq
        clock.advance(5000)
        self.assertEqual(r.match.seq, seq)

    def test_stale_and_out_of_turn_moves(self):
        r, clock, ps = make(3)
        p = on_turn(r)
        other = next(x for x in ps if x is not p)
        land = r.match.lands(p.id)[0]
        with self.assertRaises(GameError) as e:
            r.dispatch(p.id, "deploy", {"seq": r.match.seq - 1, "round": r.match.round, "puts": {land: 1}})
        self.assertEqual(e.exception.code, "stale")
        with self.assertRaises(GameError):
            do(r, other.id, "deploy", puts={land: 1})
        with self.assertRaises(GameError):
            do(r, p.id, "endturn")

    def test_pausing(self):
        r, clock, ps = make(2, robots=2)
        r.dispatch(ps[0].id, "pause", {"value": True})
        seq = r.match.seq
        clock.advance(600)
        self.assertEqual(r.match.seq, seq)
        r.dispatch(ps[0].id, "pause", {"value": False})
        clock.advance(600)
        self.assertGreater(r.match.seq, seq)

    def test_frozen_while_nobody_is_there(self):
        r, clock, ps = make(2, robots=3, turn_seconds=45)
        for p in ps:
            r.disconnect(p.id)
        clock.advance(50)
        seq = r.match.seq
        clock.advance(86400)
        self.assertEqual(r.match.seq, seq)
        self.assertTrue(r.idle)
        r.connect(ps[0].id)
        self.assertFalse(r.idle)
        self.assertFalse(r.paused)
        clock.advance(120)
        self.assertGreater(r.match.seq, seq)

    def test_coming_back_after_a_freeze_gives_a_full_turn(self):
        r, clock, ps = make(2, turn_seconds=60)
        p = on_turn(r)
        clock.advance(20)
        for x in ps:
            r.disconnect(x.id)
        clock.advance(4000)
        r.connect(p.id)
        self.assertTrue(r.turn_deadline is None or r.turn_deadline - clock() > 40)


class Leaving(unittest.TestCase):
    def test_a_robot_leads_on_and_someone_can_step_in(self):
        r, clock, (a, b, c) = make(3)
        lands = r.match.lands(b.id)
        r.leave(b.id)
        self.assertEqual(r.match.lands(b.id), lands)
        self.assertIn(b.id, r.match.gone)
        view = r.view_for(a.id)
        self.assertEqual(view["room"]["colours"][b.id], r.colours[b.id])
        clock.advance(500)
        self.assertGreater(r.match.round_no, 1)
        d = r.join("Dee")
        r.connect(d.id)
        self.assertIsNone(r.view_for(d.id).get("legal"))
        for bad in ("nobody", None, a.id, ["x"], 4):
            with self.assertRaises(GameError):
                r.dispatch(d.id, "takeover", {"seat": bad})
        self.assertTrue(r.match.alive(b.id))
        colour = r.colours[b.id]
        r.dispatch(d.id, "takeover", {"seat": b.id})
        self.assertTrue(r.match.is_playing(d.id))
        self.assertEqual(r.colours[d.id], colour)
        with self.assertRaises(GameError):
            r.dispatch(d.id, "takeover", {"seat": c.id})

    def test_taking_over_a_robot_from_the_start(self):
        r, clock, ps = make(2, robots=2)
        d = r.join("Dee")
        seat = next(iter(r.robots))
        r.dispatch(d.id, "takeover", {"seat": seat})
        self.assertNotIn(seat, r.robots)
        self.assertNotIn(seat, json.dumps(r.match.to_dict()))
        r2 = reload(r, clock)
        self.assertTrue(r2.match.is_playing(d.id))

    def test_leaving_on_your_own_turn_does_not_stall_the_table(self):
        # with no turn timer there's nothing else to wake the robot that takes over
        for go in ("leave", "kick"):
            r, clock, ps = make(3, turn_seconds=0, robots=0)
            clock.advance(60)
            pid = r.match.on_clock()
            if go == "leave":
                r.leave(pid)
            else:
                r.kick(r.host_id if r.host_id != pid else self._hand_over(r, pid), pid)
            seq = r.match.seq
            clock.advance(60)
            self.assertGreater(r.match.seq, seq, go)
            self.assertNotEqual(r.match.on_clock(), pid, go)

    @staticmethod
    def _hand_over(r, pid):
        other = next(p for p in r.players if p != pid)
        r.make_host(pid, other)
        return other

    def test_everyone_leaves(self):
        r, clock, ps = make(3)
        for p in ps:
            r.leave(p.id)
        clock.advance(10_000)  # nothing blows up

    def test_disconnected_players_are_played_carefully(self):
        r, clock, ps = make(3, turn_seconds=60)
        p = on_turn(r)
        r.disconnect(p.id)
        fought = r.match.battle_n
        clock.advance(40)
        self.assertNotEqual(r.match.current, p.id)
        self.assertEqual(r.match.battle_n, fought)
        r.connect(p.id)
        self.assertIsNone(p.away)

    def test_host_ends_the_game(self):
        r, clock, ps = make(3, goal=1)
        r.dispatch(ps[0].id, "end", {})
        self.assertEqual((r.status, r.match.winner), ("over", None))
        self.assertEqual([p.wins for p in ps], [0, 0, 0])
        self.assertIn("missions", r.view_for(ps[1].id)["match"])
        r.start(ps[0].id)
        self.assertEqual(r.status, "playing")


class Saving(unittest.TestCase):
    def test_restart_in_the_middle(self):
        r, clock, ps = make(3, robots=2, goal=1)
        clock.advance(100)
        r2 = reload(r, clock)
        self.assertEqual(r2.match.to_dict(), r.match.to_dict())
        self.assertEqual((r2.robots, r2.colours), (r.robots, r.colours))
        for p in ps:
            r2.connect(p.id)
        seq = r2.match.seq
        clock.advance(400)
        self.assertGreater(r2.match.seq, seq)

    def test_a_broken_save_goes_back_to_the_lobby(self):
        r, clock, ps = make(3)
        for spoil in (lambda d: d["match"].pop("owner"), lambda d: d["match"]["owner"].pop("aus"), lambda d: d.update(match={"x": 1})):
            data = json.loads(json.dumps(r.to_dict()))
            data = data if "match" in data else data["state"]
            spoil(data)
            r2 = Room.from_dict(data, clock=clock, scheduler=clock, rng=random.Random(5))
            self.assertEqual((r2.status, r2.match, len(r2.players)), ("lobby", None, 3))
            r2.start(ps[0].id)
            self.assertEqual(r2.status, "playing")


class Finishing(unittest.TestCase):
    def test_robots_finish_the_game_and_the_scoreboard_is_right(self):
        for goal in (0, 1, 2):
            r, clock, ps = make(2, robots=3, goal=goal, turn_seconds=45, rounds=15, skill=2)
            for _ in range(4000):
                if r.status == "over":
                    break
                clock.advance(20)
            self.assertEqual(r.status, "over")
            self.assertEqual([p.played for p in ps], [1, 1])
            self.assertEqual(sum(p.wins for p in ps), 1 if r.match.winner in r.players else 0)
            log = " ".join(e["text"] for e in r.log)
            self.assertNotIn("{", log)
            self.assertNotIn("b07", log)

    def test_views_are_small(self):
        r, clock, ps = make(6)
        clock.advance(600)
        v = r.view_for(ps[0].id)
        self.assertLess(len(json.dumps(v["match"])), 6000)


class Chaos(unittest.TestCase):
    """People hammer the table with random requests while others come, go and reload."""

    def test_anything_goes(self):
        for seed in range(6):
            rng = random.Random(seed)
            r, clock, ps = make(3, robots=2, seed=seed, setup=seed % 3, goal=(seed // 2) % 3, chunk=(1, 3, 5)[seed % 3], defence=True, turn_seconds=45, rounds=12)
            junk = [None, True, -1, 0, 1, 2, 3, 9, "", "bri", [], ["bri"] * 3, {}, {"bri": 1}, {"nor": -1}, {"x": "y"}, 2.5, "b0700000"]
            cmds = ["claim", "place", "capital", "trade", "deploy", "attack", "blitz", "defend", "occupy", "stop", "fortify", "endturn",
                    "takeover", "colour", "settings", "pause", "start", "back", "end", "reset"]
            for step in range(900):
                people = list(r.players)
                roll = rng.random()
                if roll < 0.55 and people:
                    pid = rng.choice(people)
                    t = rng.choices(cmds, [6] * 14 + [1, 1, 2, 2, 0.1, 0.1])[0]
                    msg = {k: rng.choice([*junk, *IDS]) for k in ("at", "puts", "neutral", "cards", "from", "to", "dice", "keep", "n", "seat", "colour", "value", "settings") if rng.random() < 0.9}
                    try:
                        r.dispatch(pid, t, msg)
                    except GameError:
                        pass
                elif roll < 0.60 and len(people) > 1:
                    r.leave(rng.choice(people))
                elif roll < 0.66 and len(people) < 6:
                    p = r.join(f"N{step}")
                    r.connect(p.id)
                elif roll < 0.72 and people:
                    r.disconnect(rng.choice(people))
                elif roll < 0.80 and people:
                    r.connect(rng.choice(people))
                elif roll < 0.83:
                    r = reload(r, clock)
                else:
                    clock.advance(rng.choice([0.3, 1, 5, 30]))
                if step % 10 == 0:
                    for pid in list(r.players):
                        json.dumps(r.view_for(pid))
                m = r.match
                if m is not None and r.live:
                    self.assertTrue(all(m.armies[x] >= 1 for x in IDS if m.owner[x]))
                    self.assertTrue(m.on_clock() in m.order)
                    self.assertLessEqual(set(m.order), set(r.colours))


if __name__ == "__main__":
    unittest.main()
