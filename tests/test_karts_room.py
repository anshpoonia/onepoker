"""House of Karts room: the garage, the countdown, who drives what, the position relay, pausing, restarts, bad browsers."""
import json
import random
import unittest

from felt.room import GameError
from games.karts.room import QUIET_AFTER, Room
from games.karts.rules import CIRCUITS, CLOSING, COLOURS, GRID_SECONDS, LOAD_SECONDS, RACE_LIMIT, RESULTS_SECONDS
from tests.fakes import FakeClock


def make(n=2, start=True, **settings):
    clock = FakeClock()
    r = Room("KART", Room.clean_settings({"mode": 0, "track": 1, "laps": 1, "robots": 4, **settings}), clock=clock, scheduler=clock, rng=random.Random(7))
    r.events, r.packets = [], []
    r.on_event = lambda room, e: r.events.append(json.loads(json.dumps(e, allow_nan=False)))
    r.on_fast = lambda room, s: r.packets.append((clock(), s))
    ps = [r.join(f"P{i}") for i in range(n)]
    for p in ps:
        r.connect(p.id)
    if start:
        r.start(ps[0].id)
    return r, clock, ps


def at(k, x=0, t=0):
    return f"{k}:{t},{x},0,0,0,0,0,0,0,0"


def race(r, clock, ps):
    for p in ps:
        r.dispatch(p.id, "loaded", {"heat": r.match.heat})
    clock.advance(0.4)
    clock.advance(GRID_SECONDS)
    assert r.match.phase == "race", r.match.phase


def alive(r, clock, ps, secs):
    """Time passes with these browsers sending what they should."""
    for _ in range(int(secs * 2)):
        for p in ps:
            r.fast(p.id, "|".join(at(k) for k, o in enumerate(r.owners) if o == p.id))
        clock.advance(0.5)


def kinds(r):
    return [e for x in r.events if x["type"] == "karts" for e in x["ev"]]


class Garage(unittest.TestCase):
    def test_cars_and_colours(self):
        r, _, ps = make(3, start=False)
        self.assertEqual(len({p.color for p in ps}), 3)
        r.dispatch(ps[0].id, "car", {"car": "buggy", "color": 9})
        self.assertEqual((ps[0].car, ps[0].color), ("buggy", 9))
        with self.assertRaises(GameError):
            r.dispatch(ps[1].id, "car", {"color": 9})
        r.dispatch(ps[1].id, "car", {"car": "saloon", "color": 9, "gently": True})  # last time's favourite, but it's taken
        self.assertEqual(ps[1].car, "saloon")
        self.assertNotEqual(ps[1].color, 9)
        for bad in ({"car": "tank"}, {"car": ["buggy"]}, {"car": None}, {"color": 0}, {"color": COLOURS + 1}, {"color": True}, {"color": "3"}, {"color": 2.0}, {"color": {}}):
            with self.assertRaises(GameError):
                r.dispatch(ps[0].id, "car", bad)
        self.assertEqual((ps[0].car, ps[0].color), ("buggy", 9))

    def test_a_full_house_has_ten_colours(self):
        r, _, ps = make(10, robots=0)
        self.assertEqual(sorted(p.color for p in ps), list(range(1, 11)))
        self.assertEqual(len(r.match.karts), 10)
        with self.assertRaises(GameError):
            r.join("One too many")

    def test_programmes(self):
        for mode, heats, track, want in ((0, 4, 2, ["study"] * 4), (1, 2, 0, ["wheel"] * 2), (2, 1, 3, ["garden"])):
            r, _, _ = make(1, start=False, mode=mode, heats=heats, track=track)
            self.assertEqual(r.programme(), want)
        r, _, _ = make(1, start=False, mode=2, heats=9, track=0)
        p = r.programme()
        self.assertEqual([i for i, t in enumerate(p) if t == "wheel"], [1, 4, 7])
        races = [t for t in p if t != "wheel"]
        self.assertEqual(set(races[:3]), set(CIRCUITS))  # all of them before any comes round again

    def test_settings_are_checked(self):
        r, _, ps = make(1, start=False)
        for bad in ({"heats": 0}, {"heats": 99}, {"laps": "x"}, {"track": 9}, {"skill": 0}, {"secs": 1}):
            try:
                s = Room.clean_settings({**r.settings, **bad})
            except GameError:
                continue
            self.assertNotEqual({k: s[k] for k in bad}, bad)


class Countdown(unittest.TestCase):
    def test_the_grid_waits_for_everyone_but_not_for_ever(self):
        r, clock, ps = make(2)
        self.assertEqual(r.match.phase, "load")
        r.dispatch(ps[0].id, "loaded", {"heat": 1})
        clock.advance(3)
        self.assertEqual(r.match.phase, "load")
        r.dispatch(ps[1].id, "loaded", {"heat": 7})  # some other heat
        clock.advance(3)
        self.assertEqual(r.match.phase, "load")
        r.dispatch(ps[1].id, "loaded", {"heat": 1})
        clock.advance(0.4)
        self.assertEqual(r.match.phase, "grid")
        r, clock, ps = make(2)
        clock.advance(LOAD_SECONDS + 0.1)
        self.assertEqual(r.match.phase, "grid")

    def test_everyone_is_told_the_same_start_signal(self):
        r, clock, ps = make(2)
        for p in ps:
            r.dispatch(p.id, "loaded", {"heat": 1})
        clock.advance(0.4)
        go = r.view_for(ps[0].id)["match"]["go_at"]
        self.assertEqual(go, r.view_for(ps[1].id)["match"]["go_at"])
        self.assertAlmostEqual(go / 1000 - clock(), GRID_SECONDS, delta=0.5)
        clock.advance(GRID_SECONDS)
        self.assertEqual(r.match.phase, "race")
        self.assertAlmostEqual(r.view_for(ps[0].id)["match"]["go_at"], go, delta=2)
        self.assertLess(abs(r.race_time()), 0.5)

    def test_nobody_home(self):
        r, clock, ps = make(1)
        r.disconnect(ps[0].id)
        clock.advance(LOAD_SECONDS * 6)
        self.assertEqual(r.match.phase, "load")  # no grand prix runs itself to an empty house
        r.connect(ps[0].id)
        race(r, clock, ps)

    def test_the_clock_can_be_asked(self):
        r, clock, ps = make(2)
        r.events.clear()
        r.dispatch(ps[1].id, "clock", {"c": 12.5})
        self.assertEqual(r.events, [{"type": "clock", "c": 12.5, "s": clock() * 1000, "to": [ps[1].id]}])
        for bad in (None, "x", True, float("nan"), float("inf"), 10 ** 400, []):
            r.dispatch(ps[1].id, "clock", {"c": bad})
        self.assertEqual(len(r.events), 1)

    def test_a_race_ends(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        k = r.match.kart_of(ps[0].id)
        t = 0
        for g in range(1, 13):
            alive(r, clock, ps, 3)
            r.dispatch(ps[0].id, "go", {"heat": 1, "ev": [["g", k, g, r.race_time()]]})
        self.assertIsNotNone(r.match.karts[k]["done"])
        self.assertAlmostEqual(r.closing_at, r.race_time() + CLOSING, delta=0.1)
        self.assertAlmostEqual(r.view_for(ps[1].id)["match"]["ends"], r.closing_at, delta=0.1)
        alive(r, clock, ps, CLOSING - 2)
        self.assertEqual(r.match.phase, "race")
        alive(r, clock, ps, 4)
        self.assertEqual(r.match.phase, "results")
        self.assertEqual(r.match.results[0]["id"], ps[0].id)
        for p in ps:
            r.dispatch(p.id, "ready", {"heat": 1})
        clock.advance(0.7)
        self.assertEqual((r.match.phase, r.match.heat), ("load", 2))

    def test_a_race_nobody_can_finish_ends_too(self):
        r, clock, ps = make(1)
        race(r, clock, ps)
        clock.advance(RACE_LIMIT + 1)
        self.assertEqual(r.match.phase, "results")
        clock.advance(RESULTS_SECONDS + 1)
        self.assertEqual(r.match.heat, 2)

    def test_an_idle_table_costs_nothing(self):
        r, clock, ps = make(2, start=False)
        self.assertEqual(clock.pending(), 0)
        r.start(ps[0].id)
        race(r, clock, ps)
        r.dispatch(ps[0].id, "end", {})
        clock.advance(60)
        self.assertNotEqual(r.status, "playing")
        self.assertNotIn("watch", r._timers)
        self.assertNotIn("fast", r._timers)


class Wheels(unittest.TestCase):
    """Who drives what."""

    def test_the_host_drives_the_robots(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        for k, c in enumerate(r.match.karts):
            self.assertEqual(r.owners[k], c["id"] if c["id"] in r.players else ps[0].id)

    def test_going_quiet(self):
        r, clock, ps = make(3)
        race(r, clock, ps)
        alive(r, clock, ps, 3)
        r.events.clear()
        alive(r, clock, ps[1:], QUIET_AFTER + 2.5)  # the host's phone is in their pocket
        self.assertNotIn(ps[0].id, r.owners)
        self.assertEqual(r.owners.count(ps[1].id), 3)
        change = [e for e in kinds(r) if e[0] == "o"]
        self.assertEqual(len(change), 1)
        self.assertEqual(change[0][1], r.owners)
        self.assertTrue(change[0][2])  # with where each kart was, so they can be picked up on the move
        self.assertEqual(change[0][3], r.turns)
        r.fast(ps[0].id, "")  # back again
        self.assertEqual(r.owners[r.match.kart_of(ps[0].id)], ps[0].id)
        self.assertEqual(r.owners.count(ps[1].id), 2)  # the robots stay where they are

    def test_a_tab_that_says_so(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        r.dispatch(ps[1].id, "here", {"on": False})
        self.assertNotIn(ps[1].id, r.owners)
        r.dispatch(ps[1].id, "here", {"on": True})
        self.assertIn(ps[1].id, r.owners)

    def test_leaving_and_being_removed(self):
        r, clock, ps = make(3)
        race(r, clock, ps)
        k = r.match.kart_of(ps[1].id)
        r.leave(ps[1].id)
        self.assertEqual(r.owners[k], ps[0].id)
        self.assertTrue(r.match.karts[k]["away"])
        view = r.view_for(ps[0].id)
        self.assertEqual(view["match"]["karts"][k]["name"], "P1")
        alive(r, clock, [ps[0], ps[2]], 2)

    def test_changes_of_driver_are_counted(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        k = r.match.kart_of(ps[1].id)
        a = r.view_for(ps[1].id)["match"]["karts"][k]["turn"]
        r.disconnect(ps[1].id)
        alive(r, clock, ps[:1], 1)
        r.connect(ps[1].id)
        self.assertEqual(r.view_for(ps[1].id)["match"]["karts"][k]["turn"], a)  # a blip
        r.disconnect(ps[1].id)
        alive(r, clock, ps[:1], 6)
        r.connect(ps[1].id)
        self.assertEqual(r.view_for(ps[1].id)["match"]["karts"][k]["turn"], a + 2)


class FastLane(unittest.TestCase):
    def test_everything_goes_out_in_one_packet(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        clock.advance(0.2)
        r.packets.clear()
        mine = [k for k, o in enumerate(r.owners) if o == ps[0].id]
        r.fast(ps[0].id, "|".join(at(k, 5) for k in mine))
        r.fast(ps[1].id, at(r.owners.index(ps[1].id), 6))
        r.fast(ps[1].id, at(r.owners.index(ps[1].id), 7))
        clock.advance(0.01)
        self.assertEqual(len(r.packets), 1)  # after a lull it goes straight out
        r.fast(ps[1].id, at(r.owners.index(ps[1].id), 8))
        clock.advance(0.05)
        self.assertEqual(len(r.packets), 1)  # and then they wait their turn
        clock.advance(0.05)
        self.assertEqual([p for _, p in r.packets[1:]], [at(r.owners.index(ps[1].id), 8)])
        parts = r.packets[0][1].split("|")
        self.assertEqual(len(parts), 4)
        self.assertIn(at(r.owners.index(ps[1].id), 7), parts)  # only the newest
        clock.advance(5)
        self.assertEqual(len(r.packets), 2)  # and silence when there's nothing new

    def test_rubbish_is_dropped(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        theirs = r.owners.index(ps[0].id)
        mine = r.owners.index(ps[1].id)
        for bad in ("", "|", "|||||", at(theirs), at(99), at(-1), f"{mine}:1,2,3", f"{mine}:" + ",".join(["9" * 8] * 10), f"{mine}:" + ",".join(["nan"] * 10),
                    f"{mine}:<img src=x>", at(mine) + ",1", "9" * 5000, at(mine) + "\n", "٣:1,2,3,4,5,6,7,8,9,0", (at(mine) + "|") * 200):
            r.fast(ps[1].id, bad)
        clock.advance(0.2)
        self.assertLessEqual({p for _, p in r.packets}, {at(mine)})
        self.assertNotIn(theirs, r.poses)

    def test_not_while_there_is_nothing_on(self):
        r, clock, ps = make(2, start=False)
        r.fast(ps[0].id, at(0))
        r.start(ps[0].id)
        r.fast(ps[0].id, at(0))  # still loading
        clock.advance(1)
        self.assertEqual(r.packets, [])


class Rulings(unittest.TestCase):
    def test_only_your_own_and_only_this_heat(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        alive(r, clock, ps, 6)
        k0, k1 = (r.match.kart_of(p.id) for p in ps)
        for heat in (0, 2, None, "1"):
            r.dispatch(ps[0].id, "go", {"heat": heat, "ev": [["g", k0, 1, 5]]})
        r.dispatch(ps[0].id, "go", {"heat": 1, "ev": [["g", k1, 1, 5]]})
        self.assertEqual([c["gates"] for c in r.match.karts], [0] * 4)
        r.dispatch(ps[0].id, "go", {"heat": 1, "ev": [["g", k0, 1, 5]]})
        self.assertEqual(r.match.karts[k0]["gates"], 1)
        for bad in (None, 3, "x", {}, [None], [[]], [[["g"]]], [["g", k0, 2]] * 500):
            r.dispatch(ps[0].id, "go", {"heat": 1, "ev": bad})
        json.dumps(r.view_for(ps[0].id), allow_nan=False)

    def test_spectators_and_strangers(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        late = r.join("Late")
        r.connect(late.id)
        r.dispatch(late.id, "go", {"heat": 1, "ev": [["g", 0, 1, 5]]})
        r.fast(late.id, at(0))
        with self.assertRaises(GameError):
            r.dispatch("nobody", "go", {"heat": 1, "ev": []})


class Pausing(unittest.TestCase):
    def test_the_race_clock_stands_still(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        alive(r, clock, ps, 10)
        t = r.race_time()
        r.set_paused(ps[0].id, True)
        clock.advance(100)
        self.assertAlmostEqual(r.race_time(), t, places=3)
        v = r.view_for(ps[0].id)
        self.assertAlmostEqual(v["now"] / 1000 - v["match"]["go_at"] / 1000, t, delta=0.02)
        r.fast(ps[0].id, at(0))
        r.dispatch(ps[0].id, "go", {"heat": 1, "ev": [["g", r.match.kart_of(ps[0].id), 1, 5]]})
        self.assertEqual(sum(c["gates"] for c in r.match.karts), 0)
        r.set_paused(ps[0].id, False)
        self.assertAlmostEqual(r.race_time(), t, places=3)
        clock.advance(1)
        self.assertEqual(set(r.owners), {p.id for p in ps})  # nobody is taken for asleep just because it was quiet

    def test_during_the_countdown(self):
        r, clock, ps = make(1)
        r.dispatch(ps[0].id, "loaded", {"heat": 1})
        clock.advance(0.4 + GRID_SECONDS - 1)
        r.set_paused(ps[0].id, True)
        clock.advance(20)
        self.assertEqual(r.match.phase, "grid")
        r.set_paused(ps[0].id, False)
        left = -r.race_time()
        self.assertAlmostEqual(left, 3, delta=0.2)  # a fair warning
        self.assertAlmostEqual(r.view_for(ps[0].id)["match"]["go_at"] / 1000 - clock(), left, delta=0.01)
        clock.advance(left + 0.01)
        self.assertEqual(r.match.phase, "race")
        self.assertLess(abs(r.race_time()), 0.2)


class Restarts(unittest.TestCase):
    def reload(self, r, clock):
        r2 = Room.from_dict(json.loads(json.dumps(r.to_dict(), allow_nan=False)), clock=clock, scheduler=clock, rng=random.Random(2))
        r2.events, r2.packets = [], []
        r2.on_event = lambda room, e: r2.events.append(e)
        r2.on_fast = lambda room, s: r2.packets.append((clock(), s))
        r2.restore()
        return r2

    def test_every_phase(self):
        for phase in ("load", "grid", "race", "results", "over"):
            r, clock, ps = make(2, heats=1)
            if phase != "load":
                race(r, clock, ps)
                if phase == "grid":
                    r.match.phase = "grid"
                if phase in ("results", "over"):
                    clock.advance(RACE_LIMIT + 1)
                if phase == "over":
                    clock.advance(RESULTS_SECONDS + 1)
            self.assertEqual(r.match.phase, phase)
            clock.advance(3)
            r2 = self.reload(r, clock)
            for p in ps:
                r2.connect(p.id)
                json.dumps(r2.view_for(p.id), allow_nan=False)
            if phase == "over":
                self.assertEqual(r2.status, r.status)
                continue
            self.assertEqual(r2.match.phase, "results" if phase == "results" else "load")
            self.assertEqual(r2.players[ps[0].id].car, ps[0].car)
            self.assertEqual(r2.players[ps[0].id].color, ps[0].color)
            clock.advance(LOAD_SECONDS + GRID_SECONDS + 5)
            self.assertIn(r2.match.phase, ("race", "over"))

    def test_nobody_comes_back(self):
        r, clock, ps = make(2)
        race(r, clock, ps)
        r2 = self.reload(r, clock)
        clock.advance(600)
        self.assertEqual(r2.match.phase, "load")


if __name__ == "__main__":
    unittest.main()
