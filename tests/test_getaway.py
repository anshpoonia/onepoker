import json
import random
import unittest

from felt import fairness
from felt.room import GameError
from games.getaway import engine as E
from games.getaway import room as room_mod
from games.getaway.engine import COFFEE_CALM, DIAMOND, DOG_NOISE, Game, GetawayError, chance
from games.getaway.room import Room
from tests.fakes import FakeClock

IDS = [f"{i:08x}" for i in range(1, 13)]


def rigged(n=3, alarm=30, rooms=None, heists=2):
    g = Game.start(IDS[:n], heists=heists, rng=random.Random(1))
    g.alarm = alarm
    if rooms:
        g.rooms = rooms + g.rooms[len(rooms):]
        g.card = g.rooms[0]
    g._seal()
    return g


def room(cash=9000, extra=None, kind="room"):
    return {"kind": kind, "cash": cash, "extra": extra}


def play(g, picks):
    for p, c in picks.items():
        g.choose(p, c)
    g.resolve(random.Random(0))
    return g.last


class Rules(unittest.TestCase):
    def test_chance(self):
        self.assertEqual(chance(10, 19, 0, 5), 0.0)
        self.assertEqual(chance(10, 19, 0, 10), 0.1)
        self.assertEqual(chance(10, 19, 14, 1), 0.2, "knowing it's above 14 narrows it to 15..19")
        self.assertEqual(chance(10, 19, 0, 30), 1.0)

    def test_split_by_shares(self):
        g = rigged(3, rooms=[room(9000)])
        a, b, c = IDS[:3]
        last = play(g, {a: "sneak", b: "grab", c: "sneak"})
        self.assertEqual(last["gains"], {a: 2250, b: 4500, c: 2250})
        self.assertEqual(g.meter, 4)
        self.assertFalse(last["caught"])
        self.assertEqual(g.phase, "reveal")
        g.resolve(random.Random(0))
        self.assertEqual((g.phase, g.room_no), ("choose", 2))

    def test_running_banks_your_bag(self):
        g = rigged(3, rooms=[room(9000), room(9000)])
        a, b, c = IDS[:3]
        play(g, {a: "sneak", b: "sneak", c: "sneak"})
        g.resolve(random.Random(0))
        last = play(g, {a: "run", b: "grab", c: "sneak"})
        self.assertEqual(g.banked[a], 3000)
        self.assertNotIn(a, g.inside)
        self.assertEqual(last["escaped"], [a])
        with self.assertRaises(GetawayError):
            g.resolve(random.Random(0)) or g.choose(a, "grab")

    def test_alarm_catches_everyone_who_stayed(self):
        g = rigged(3, alarm=5, rooms=[room(9000), room(9000)])
        a, b, c = IDS[:3]
        play(g, {a: "sneak", b: "sneak", c: "sneak"})  # meter 3
        g.resolve(random.Random(0))
        last = play(g, {a: "run", b: "grab", c: "sneak"})  # meter 6 >= 5
        self.assertTrue(last["caught"])
        self.assertEqual(last["lost"], {b: 3000, c: 3000})
        self.assertEqual(g.banked, {a: 3000, b: 0, c: 0})
        self.assertTrue(g.heist_over)
        g.resolve(random.Random(0))
        self.assertEqual(g.phase, "summary")
        self.assertTrue(g.outcome["caught"])
        self.assertEqual(g.outcome["alarm"], 5)
        g.resolve(random.Random(0))
        self.assertEqual((g.phase, g.heist, g.room_no), ("choose", 2, 1))
        self.assertEqual(sorted(g.inside), sorted(IDS[:3]), "everyone's back for the next heist")

    def test_timeouts_run(self):
        g = rigged(3, rooms=[room(9000)])
        a, b, c = IDS[:3]
        last = play(g, {a: "grab"})
        self.assertEqual(last["timed_out"], [b, c])
        self.assertEqual(last["picks"][b], "run")
        self.assertEqual(g.inside, [a])

    def test_dog_coffee_and_diamond(self):
        g = rigged(3, alarm=40, rooms=[room(9000, "dog"), room(9000, "coffee"), room(9000, "diamond"),
                                       room(9000, "diamond")])
        a, b, c = IDS[:3]
        play(g, {a: "sneak", b: "sneak", c: "sneak"})
        self.assertEqual(g.meter, 3 + DOG_NOISE)
        g.resolve(random.Random(0))
        play(g, {a: "sneak", b: "sneak", c: "sneak"})
        self.assertEqual(g.meter, 3 + DOG_NOISE - COFFEE_CALM + 3)
        g.resolve(random.Random(0))
        last = play(g, {a: "grab", b: "sneak", c: "sneak"})
        self.assertEqual(last["diamond"], a)
        self.assertEqual(last["gains"][a], 4500 + DIAMOND)
        g.resolve(random.Random(0))
        last = play(g, {a: "grab", b: "grab", c: "sneak"})
        self.assertIsNone(last["diamond"], "two grabbers fumble it")

    def test_vault_and_everyone_running_end_the_heist(self):
        rooms = [room(1000) for _ in range(E.ROOMS)] + [room(30000, kind="vault")]
        g = rigged(2, alarm=99, rooms=rooms)
        a, b = IDS[:2]
        for _ in range(E.ROOMS):
            play(g, {a: "sneak", b: "sneak"})
            g.resolve(random.Random(0))
        self.assertEqual(g.card["kind"], "vault")
        last = play(g, {a: "grab", b: "run"})
        self.assertTrue(last["vault_done"])
        self.assertEqual(g.banked[a], 500 * E.ROOMS + 30000)
        self.assertEqual(g.banked[b], 500 * E.ROOMS)
        g.resolve(random.Random(0))
        self.assertEqual(g.phase, "summary")
        g2 = rigged(2)
        play(g2, {IDS[0]: "run", IDS[1]: "run"})
        self.assertTrue(g2.heist_over)

    def test_game_ends_with_the_richest(self):
        g = rigged(2, heists=1, rooms=[room(10000)])
        a, b = IDS[:2]
        play(g, {a: "grab", b: "sneak"})
        g.resolve(random.Random(0))
        play(g, {a: "run", b: "run"})
        g.resolve(random.Random(0))
        g.resolve(random.Random(0))
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, [a])
        self.assertEqual(g.placings(), [a, b])

    def test_secret_choices_and_sealed_heist(self):
        g = rigged(3, rooms=[room(9000)])
        a, b, c = IDS[:3]
        g.choose(a, "grab")
        for viewer in (b, c, None):
            v = g.view(viewer)
            self.assertNotIn("mine", v)
            self.assertIsNone(v["last"])
            self.assertNotIn("grab", json.dumps(v["players"]))
        self.assertEqual(g.view(a)["mine"], "grab")
        self.assertTrue(next(p for p in g.view(b)["players"] if p["id"] == a)["ready"])
        self.assertNotIn("alarm", g.view(a))
        play(g, {b: "run", c: "run"})
        g.resolve(random.Random(0)) if g.phase == "reveal" and not g.heist_over else None
        while g.phase != "summary":
            if g.phase == "choose":
                play(g, {p: "run" for p in g.inside})
            else:
                g.resolve(random.Random(0))
        proof = g.view(None)["proof"]
        self.assertTrue(fairness.verify(proof["root"], proof["hashes"], proof["revealed"]))
        self.assertEqual(proof["revealed"][0]["value"], f"alarm:{g.alarm}")

    def test_bad_moves(self):
        g = rigged(2)
        with self.assertRaises(GetawayError):
            g.choose(IDS[0], "dance")
        with self.assertRaises(GetawayError):
            g.choose("nobody00", "grab")
        g.choose(IDS[0], "grab")
        g.choose(IDS[1], "grab")
        g.resolve(random.Random(0))
        with self.assertRaises(GetawayError):
            g.choose(IDS[0], "grab")

    def test_people_coming_and_going(self):
        g = rigged(3)
        g.add(IDS[5])
        self.assertNotIn(IDS[5], g.inside, "late arrivals wait for the next heist")
        self.assertTrue(g.remove(IDS[0]))
        self.assertNotIn(IDS[0], g.inside)
        g.remove(IDS[1])
        g.remove(IDS[2])
        self.assertEqual(g.phase, "over")

    def test_persistence(self):
        g = rigged(3, rooms=[room(9000)])
        g.choose(IDS[0], "grab")
        g2 = Game.from_dict(json.loads(json.dumps(g.to_dict())))
        self.assertEqual(g2.view(IDS[0]), g.view(IDS[0]))
        play(g2, {IDS[1]: "sneak", IDS[2]: "sneak"})
        self.assertEqual(g2.last["gains"][IDS[0]], 4500)

    def test_random_games(self):
        rng = random.Random(3)
        for trial in range(120):
            n = rng.randint(2, 9)
            g = Game.start(IDS[:n], heists=rng.randint(1, 4), rng=rng)
            spare = list(IDS[n:])
            for _ in range(2000):
                if g.phase == "over":
                    break
                if rng.random() < 0.02 and spare:
                    g.add(spare.pop())
                if rng.random() < 0.01:
                    g.remove(rng.choice(g.ids))
                    continue
                if g.phase == "choose":
                    for p in list(g.inside):
                        if rng.random() < 0.9:
                            g.choose(p, rng.choice(E.CHOICES))
                g.resolve(rng, set(g.ids))
                total = sum(g.banked.values()) + sum(g.bags.get(p, 0) for p in g.inside)
                self.assertGreaterEqual(total, 0)
                self.assertTrue(set(g.inside) <= set(g.ids))
                json.dumps(g.view(None))
            self.assertEqual(g.phase, "over", trial)


class RoomTests(unittest.TestCase):
    def make(self, n=3, **settings):
        clock = FakeClock()
        r = Room("HEIS", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(9))
        ps = [r.join(f"P{i}") for i in range(n)]
        r.start(ps[0].id)
        return r, clock, ps

    def test_flow_and_early_reveal(self):
        r, clock, ps = self.make(3, choose_seconds=20)
        m = r.match
        self.assertEqual(r.turn_deadline - clock(), 20)
        for p in ps:
            r.dispatch(p.id, "pick", {"choice": "sneak", "round": m.round})
        clock.advance(room_mod.QUICK["choose"] + 0.1)
        self.assertEqual(m.phase, "reveal")
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "pick", {"choice": "grab", "round": m.round - 1})
        clock.advance(room_mod.REVEAL_DRAMA + 0.1)
        self.assertEqual((m.phase, m.room_no), ("choose", 2))
        self.assertEqual(r.view_for(ps[0].id)["legal"]["kind"], "choose")

    def test_timeouts_and_a_full_game(self):
        r, clock, ps = self.make(2, heists=2, choose_seconds=10)
        for _ in range(400):
            if r.status == "over":
                break
            m = r.match
            if m.phase == "choose" and ps[0].id in m.inside and m.room_no <= 2:
                r.dispatch(ps[0].id, "pick", {"choice": "sneak", "round": m.round})
            clock.advance(1.0)
        self.assertEqual(r.status, "over")
        self.assertTrue(any("wins game 1" in e["text"] or "tie for" in e["text"] for e in r.log))
        st = {row["id"]: row for row in r.standings()}
        self.assertIn("banked", st[ps[0].id])

    def test_late_joiner_and_leaver(self):
        r, clock, ps = self.make(3)
        late = r.join("Late")
        m = r.match
        self.assertIn(late.id, m.ids)
        self.assertNotIn(late.id, m.inside)
        r.leave(ps[1].id)
        self.assertNotIn(ps[1].id, m.ids)
        json.dumps(r.view_for(late.id))

    def test_persistence(self):
        r, clock, ps = self.make(3)
        m = r.match
        r.dispatch(ps[0].id, "pick", {"choice": "grab", "round": m.round})
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(json.loads(json.dumps(r.to_dict())), clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.match.choices, m.choices)
        clock2.advance(120)
        self.assertNotEqual(r2.match.round, m.round)


if __name__ == "__main__":
    unittest.main()
