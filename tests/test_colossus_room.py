"""The Colossus table: turn clock, people dropping out, robots, peoples, save files."""
import base64
import copy
import gzip
import json
import random
import unittest

from felt.room import GameError
from games.colossus import saves
from games.colossus.engine import ColossusError
from games.colossus.room import DEFAULT_SETTINGS, Room
from games.colossus.rules import PEOPLES
from games.colossus.world import HEXES
from tests.fakes import FakeClock


def make(n=3, start=True, seed=4, **settings):
    clock = FakeClock()
    r = Room("GIAN", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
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


def battle(r, a, b):
    """Set two people's leaders against each other."""
    m = r.match
    m.turn = m.order.index(a)
    m._begin_turn()
    m.seats[a].last = None
    m.seats[a].units.update(L="e3")
    m.seats[b].units.update(L="e4")
    do(r, a, "move", unit="L", to="e4")
    do(r, a, "skip")


class Settings(unittest.TestCase):
    def test_limits(self):
        for bad in ({"robots": 6}, {"skill": 3}, {"rounds": 5}, {"rounds": 41}, {"turn_seconds": 3}, {"turn_seconds": 601}, {"robots": "two"}):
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
        self.assertEqual((len(r.match.order), len(r.robots), len(set(r.robots.values()))), (6, 2, 2))


class Lobby(unittest.TestCase):
    def test_picking_a_people(self):
        r, clock, (a, b, c) = make(3, start=False)
        r.dispatch(a.id, "people", {"people": "wind"})
        for bad in ("wind", "gnomes", 3, ["reed"], True):
            with self.assertRaises(GameError):
                r.dispatch(b.id, "people", {"people": bad})
        r.dispatch(a.id, "people", {"people": None})
        r.dispatch(b.id, "people", {"people": "wind"})
        r.dispatch(b.id, "people", {"people": "reed"})
        r.start(a.id)
        self.assertEqual(r.match.seats[b.id].people, "reed")
        self.assertEqual(len({s.people for s in r.match.seats.values()}), 3)
        with self.assertRaises(GameError):
            r.dispatch(b.id, "people", {"people": "high"})

    def test_a_people_is_free_again_when_someone_leaves(self):
        r, clock, (a, b, c) = make(3, start=False)
        r.dispatch(b.id, "people", {"people": "high"})
        r.leave(b.id)
        r.dispatch(a.id, "people", {"people": "high"})
        self.assertEqual(r.picks, {a.id: "high"})


class Clock(unittest.TestCase):
    def test_every_move_restarts_the_clock(self):
        r, clock, ps = make(3, turn_seconds=60)
        p = on_turn(r)
        clock.advance(50)
        do(r, p.id, "move", unit="W1", to=r.match.movable(p.id)["W1"][0])
        clock.advance(50)
        self.assertIsNone(p.away)
        self.assertEqual(r.match.current, p.id)
        clock.advance(11)
        self.assertNotEqual(r.match.current, p.id)

    def test_no_timer_means_no_timer(self):
        r, clock, ps = make(3, turn_seconds=0)
        seq = r.match.seq
        clock.advance(5000)
        self.assertEqual(r.match.seq, seq)

    def test_stale_and_out_of_turn_moves(self):
        r, clock, ps = make(3)
        p = on_turn(r)
        other = next(x for x in ps if x is not p)
        with self.assertRaises(GameError) as e:
            r.dispatch(p.id, "wages", {"seq": r.match.seq - 1, "round": r.match.round})
        self.assertEqual(e.exception.code, "stale")
        with self.assertRaises(GameError):
            do(r, other.id, "wages")
        do(r, p.id, "wages")

    def test_both_sides_of_a_battle_can_choose_at_once(self):
        r, clock, ps = make(2)
        a, b = ps[0].id, ps[1].id
        battle(r, a, b)
        n = r.match.battle["n"]
        with self.assertRaises(GameError):
            r.dispatch(b, "fight", {"n": n + 1, "might": 0, "cards": []})
        r.dispatch(b, "fight", {"n": n, "might": 0, "cards": []})
        r.dispatch(a, "fight", {"n": n, "might": 1, "cards": []})  # sent before hearing about the other: still good
        self.assertEqual(r.match.result["winner"], a)

    def test_a_robot_never_keeps_a_battle_waiting(self):
        r, clock, ps = make(1, robots=1, turn_seconds=0)
        a, b = ps[0].id, next(iter(r.robots))
        battle(r, a, b)
        self.assertEqual(r.match.on_clock(), b)
        clock.advance(3)
        self.assertEqual((list(r.match.battle["bids"]), r.match.on_clock()), ([b], a))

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
        self.assertFalse(r.idle or r.paused)
        clock.advance(120)
        self.assertGreater(r.match.seq, seq)

    def test_pausing(self):
        r, clock, ps = make(2, robots=2)
        r.dispatch(ps[0].id, "pause", {"value": True})
        seq = r.match.seq
        clock.advance(600)
        self.assertEqual(r.match.seq, seq)
        r.dispatch(ps[0].id, "pause", {"value": False})
        clock.advance(600)
        self.assertGreater(r.match.seq, seq)


class Leaving(unittest.TestCase):
    def test_a_robot_leads_on_and_someone_can_step_in(self):
        r, clock, (a, b, c) = make(3, turn_seconds=30)
        r.leave(b.id)
        self.assertIn(b.id, r.match.gone)
        clock.advance(100)
        self.assertGreater(r.match.round_no, 1)
        d = r.join("Dee")
        r.connect(d.id)
        self.assertIsNone(r.view_for(d.id).get("legal"))
        self.assertNotIn("hand", r.view_for(d.id)["match"])
        for bad in ("nobody", None, a.id, ["x"], 4):
            with self.assertRaises(GameError):
                r.dispatch(d.id, "takeover", {"seat": bad})
        people = r.match.seats[b.id].people
        r.dispatch(d.id, "takeover", {"seat": b.id})
        self.assertTrue(r.match.is_playing(d.id))
        self.assertEqual((r.match.seats[d.id].people, r.picks[d.id]), (people, people))
        self.assertIn("hand", r.view_for(d.id)["match"])
        with self.assertRaises(GameError):
            r.dispatch(d.id, "takeover", {"seat": c.id})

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

    def test_someone_who_drops_out_loses_nothing(self):
        r, clock, ps = make(3, turn_seconds=60)
        p = on_turn(r)
        coins = r.match.seats[p.id].coins
        r.disconnect(p.id)
        clock.advance(40)
        self.assertNotEqual(r.match.current, p.id)
        self.assertGreaterEqual(r.match.seats[p.id].coins, coins)
        r.connect(p.id)
        self.assertIsNone(p.away)

    def test_host_ends_the_game(self):
        r, clock, ps = make(3)
        r.dispatch(ps[0].id, "end", {})
        self.assertEqual((r.status, r.match.winner), ("over", None))
        self.assertEqual([p.wins for p in ps], [0, 0, 0])
        self.assertEqual(len(r.view_for(ps[1].id)["match"]["table"]), 3)
        r.start(ps[0].id)
        self.assertEqual(r.status, "playing")


class Restarting(unittest.TestCase):
    def test_restart_in_the_middle(self):
        r, clock, ps = make(3, robots=2)
        clock.advance(300)
        r2 = reload(r, clock)
        self.assertEqual(r2.match.to_dict(), r.match.to_dict())
        self.assertEqual((r2.robots, r2.picks), (r.robots, r.picks))
        for p in ps:
            r2.connect(p.id)
        seq = r2.match.seq
        clock.advance(600)
        self.assertGreater(r2.match.seq, seq)

    def test_an_old_game_goes_back_to_the_lobby(self):
        r, clock, ps = make(3)
        for spoil in (lambda d: d["match"].pop("order"), lambda d: d["match"]["seats"][ps[0].id].pop("cogs"), lambda d: d.update(match={"x": 1}),
                      lambda d: d["match"].update(version=0)):
            data = json.loads(json.dumps(r.to_dict()))
            data = data if "match" in data else data["state"]
            spoil(data)
            r2 = Room.from_dict(data, clock=clock, scheduler=clock, rng=random.Random(5))
            self.assertEqual((r2.status, r2.match, len(r2.players)), ("lobby", None, 3))
            r2.start(ps[0].id)
            self.assertEqual(r2.status, "playing")


def parts(doc, gz=True, size=3000):
    raw = json.dumps(doc).encode()
    b = base64.b64encode(gzip.compress(raw) if gz else raw).decode()
    cut = [b[i:i + size] for i in range(0, len(b), size)]
    return [{"id": "up1", "n": i, "of": len(cut), "gz": gz, "data": c} for i, c in enumerate(cut)]


def refit_check(doc):
    doc["check"] = saves.fingerprint(doc)
    return doc


class SaveFiles(unittest.TestCase):
    def saved(self, n=3, robots=1, seconds=150, **kw):
        r, clock, ps = make(n, robots=robots, turn_seconds=30, **kw)
        clock.advance(seconds)
        out = []
        r._emit = out.append
        r.dispatch(ps[0].id, "save", {})
        doc = next(e for e in out if e["type"] == "save")
        self.assertEqual(doc["to"], [ps[0].id])
        del r._emit
        return r, clock, ps, json.loads(json.dumps(doc["file"])), doc["name"]

    def test_only_the_host_and_only_while_playing(self):
        r, clock, ps = make(2, start=False)
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "save", {})
        r.start(ps[0].id)
        with self.assertRaises(GameError):
            r.dispatch(ps[1].id, "save", {})

    def test_there_and_back_in_another_room(self):
        r, clock, ps, doc, name = self.saved()
        self.assertRegex(name, r"^colossus-GIAN-round\d+\.json$")
        self.assertLess(len(json.dumps(doc)), 20_000)
        before = r.match.table()
        for gz in (True, False):
            clock2 = FakeClock()
            s = Room("ELSE", Room.clean_settings({"turn_seconds": 0}), clock=clock2, scheduler=clock2, rng=random.Random(1))
            old, new = s.join("p1"), s.join("Newcomer")
            for p in (old, new):
                s.connect(p.id)
            with self.assertRaises(GameError):
                s.dispatch(new.id, "loadpart", parts(doc, gz)[0])
            for x in reversed(parts(doc, gz)):  # any order will do
                s.dispatch(old.id, "loadpart", x)
            info = s.room_view()["save"]
            self.assertEqual(info["claims"], {ps[1].id: old.id})  # recognised by name
            self.assertNotIn("doc", info)
            self.assertNotIn("ambitions", json.dumps(s.view_for(new.id)))
            with self.assertRaises(GameError):
                s.dispatch(new.id, "claim", {"seat": ps[1].id})
            for bad in ("zz", 3, ["x"]):
                with self.assertRaises(GameError):
                    s.dispatch(new.id, "claim", {"seat": bad})
            s.dispatch(new.id, "claim", {"seat": ps[2].id})
            s = Room.from_dict(json.loads(json.dumps(s.to_dict())), clock=clock2, scheduler=clock2, rng=random.Random(5))
            for p in (old, new):
                s.connect(p.id)
            s.start(old.id)
            m = s.match
            self.assertEqual(m.seats[old.id].people, r.match.seats[ps[1].id].people)
            self.assertEqual(m.seats[new.id].people, r.match.seats[ps[2].id].people)
            self.assertEqual([x["total"] for x in m.table()], [x["total"] for x in before])
            self.assertEqual([m.seats[p].people for p in m.order], [r.match.seats[p].people for p in r.match.order])
            self.assertEqual((len(m.bots), len(s.robots)), (2, 2))
            self.assertEqual(set(m.bots), set(s.robots))
            self.assertNotIn("tmp", json.dumps(m.to_dict()))
            self.assertNotIn(ps[0].id, json.dumps(m.to_dict()))
            self.assertIsNone(s.saved)
            seq = m.seq
            clock2.advance(200)
            self.assertGreaterEqual(m.seq, seq)

    def test_the_same_people_in_the_same_room(self):
        r, clock, ps, doc, _ = self.saved()
        r.dispatch(ps[0].id, "end", {})
        for x in parts(doc):
            r.dispatch(ps[0].id, "loadpart", x)
        self.assertEqual(r.claims, {p.id: p.id for p in ps})
        r.dispatch(ps[1].id, "claim", {"seat": None})
        r.dispatch(ps[0].id, "claim", {"seat": ps[1].id})  # swap about: ids mustn't get tangled
        r.dispatch(ps[1].id, "claim", {"seat": ps[0].id})
        want = {ps[0].id: doc["game"]["seats"][ps[1].id]["people"], ps[1].id: doc["game"]["seats"][ps[0].id]["people"]}
        r.start(ps[0].id)
        self.assertEqual({p: r.match.seats[p].people for p in want}, want)

    def test_it_needs_somebody_to_play(self):
        r, clock, ps, doc, _ = self.saved()
        r.dispatch(ps[0].id, "end", {})
        for x in parts(doc):
            r.dispatch(ps[0].id, "loadpart", x)
        for p in ps:
            r.dispatch(p.id, "claim", {"seat": None})
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        self.assertEqual(r.status, "over")
        r.dispatch(ps[0].id, "dropsave", {})
        r.start(ps[0].id)
        self.assertEqual(r.match.round_no, 1)

    def test_a_battle_in_progress_keeps_its_secrets(self):
        r, clock, ps = make(2)
        battle(r, ps[0].id, ps[1].id)
        r.dispatch(ps[1].id, "fight", {"n": r.match.battle["n"], "might": 1, "cards": []})
        doc = saves.make_save("GIAN", r.match, {p.id: p.name for p in ps})
        self.assertEqual(doc["game"]["battle"]["bids"], {})
        self.assertEqual(len(r.match.battle["bids"]), 1)
        saves.check_save(json.loads(json.dumps(doc)))

    def test_every_moment_can_be_saved(self):
        """Whatever the game is in the middle of, the file is accepted."""
        seen = set()
        for seed in range(3):
            r, clock, ps = make(1, robots=3, seed=seed, skill=2)
            m = r.match
            m.bots[ps[0].id] = 2
            while m.phase != "over" and m.seq < 260:
                m.auto_move()
                if m.phase != "over" and (m.seq % 11 == 0 or m.phase not in seen):
                    seen.add(m.phase)
                    saves.check_save(json.loads(json.dumps(saves.make_save("GIAN", m, dict.fromkeys(m.order, "Robin")))))
        self.assertGreaterEqual(seen, {"pick", "top", "battle", "meet", "gift"})

    def test_tampering(self):
        r, clock, ps, doc, _ = self.saved()
        a = r.match.order[0]
        for bad in (None, [], "x", {}, {"format": saves.FORMAT}, {**doc, "version": 9}, {**doc, "engine": 0}, {**doc, "game": []}, {**doc, "names": None}):
            with self.assertRaises(ColossusError):
                saves.check_save(bad)
        d = copy.deepcopy(doc)
        d["game"]["seats"][a]["coins"] = 5000
        with self.assertRaises(ColossusError) as e:
            saves.check_save(d)
        self.assertIn("changed or damaged", str(e.exception))
        g = lambda d: d["game"]  # noqa: E731
        spoils = [
            lambda d: g(d)["seats"][a].update(coins=-1), lambda d: g(d)["seats"][a].update(coins=True), lambda d: g(d)["seats"][a].update(might=17),
            lambda d: g(d)["seats"][a].update(hand=[5] * 30), lambda d: g(d)["seats"][a].update(people="gnomes"), lambda d: g(d)["seats"][a].update(people=["reed"]),
            lambda d: g(d)["seats"][a]["units"].update(W1="z9"), lambda d: g(d)["seats"][a]["units"].update(X="a3"), lambda d: g(d)["seats"][a]["units"].pop("L"),
            lambda d: g(d)["seats"][a]["units"].update(W1=["a3"]), lambda d: g(d)["seats"][a].update(cogs=["march"] * 9), lambda d: g(d)["seats"][a].update(stars=["x"]),
            lambda d: g(d)["seats"][a].update(stars=["might"] * 2), lambda d: g(d)["seats"][a].update(ambitions=["<b>"]), lambda d: g(d)["seats"][a].update(ambitions=[]),
            lambda d: g(d)["seats"][a].update(last=9), lambda d: g(d)["seats"][a].pop("wins"), lambda d: g(d)["seats"][a].update(extra=1),
            lambda d: g(d)["goods"].update(a3={"gold": 1}), lambda d: g(d)["goods"].update(a3={"iron": -1}), lambda d: g(d)["goods"].update(a3={"iron": 10 ** 9}),
            lambda d: g(d)["goods"].update(z9={"iron": 1}), lambda d: g(d)["buildings"].update(b3=[a, "mill"]), lambda d: g(d)["buildings"].update(a3=[a, "castle"]),
            lambda d: g(d)["buildings"].update(a3=["nobody00", "mill"]), lambda d: g(d).update(turn=9), lambda d: g(d).update(phase="over"), lambda d: g(d).update(phase="battle"),
            lambda d: g(d).update(phase="meet"), lambda d: g(d).update(survey="x"), lambda d: g(d).update(deck=[9] * 5), lambda d: g(d)["deck"].append(5),
            lambda d: g(d).update(order=[a, a]), lambda d: g(d).update(order=[a]), lambda d: g(d).update(bots={"zz": 1}), lambda d: g(d).update(tokens=["a3"]),
            lambda d: g(d).update(march={"left": 1}), lambda d: g(d).update(battle={"n": 1}), lambda d: g(d).update(todo=["refit"] * 40), lambda d: g(d).update(encounters=[1]),
            lambda d: g(d).update(col="x", phase="bottom"), lambda d: g(d).update(last_move={"x": "<script>"}), lambda d: g(d).update(seats=[]), lambda d: g(d).pop("gone"),
            lambda d: g(d).update(winner=a), lambda d: d["names"].update({a: 7}), lambda d: d["names"].update({a: "x" * 99}), lambda d: d["names"].pop(a),
        ]
        for i, spoil in enumerate(spoils):
            d = copy.deepcopy(doc)
            spoil(d)
            with self.assertRaises(ColossusError, msg=str(i)):
                saves.check_save(refit_check(d))
        saves.check_save(refit_check(copy.deepcopy(doc)))

    def test_bad_uploads(self):
        r, clock, ps, doc, _ = self.saved()
        h = ps[0].id
        good = parts(doc)[0]
        with self.assertRaises(GameError):
            r.dispatch(h, "loadpart", good)  # not in the middle of a game
        r.dispatch(h, "end", {})
        for bad in ({"id": "../x"}, {"id": 4}, {"data": "<>"}, {"data": 4}, {"data": "A" * 7001}, {"of": 0}, {"of": 9999}, {"n": -1}, {"n": 50}, {"n": "x"}):
            with self.assertRaises(GameError, msg=str(bad)):
                r.dispatch(h, "loadpart", {**good, **bad})
        for raw in (b"not json", b"[]", json.dumps({"format": "felt-sovereign-save"}).encode()):
            with self.assertRaises(GameError):
                r.dispatch(h, "loadpart", {"id": "q", "n": 0, "of": 1, "gz": False, "data": base64.b64encode(raw).decode()})
        bomb = base64.b64encode(gzip.compress(b" " * 40_000_000)).decode()
        chunks = [bomb[i:i + 7000] for i in range(0, len(bomb), 7000)]
        with self.assertRaises(GameError):
            for i, c in enumerate(chunks):
                r.dispatch(h, "loadpart", {"id": "b", "n": i, "of": len(chunks), "gz": True, "data": c})
        self.assertIsNone(r.saved)


class Finishing(unittest.TestCase):
    def test_robots_finish_the_game_and_the_scoreboard_is_right(self):
        for rounds in (0, 10):
            r, clock, ps = make(2, robots=3, turn_seconds=45, skill=2, rounds=rounds)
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
        r, clock, ps = make(6, turn_seconds=30)
        clock.advance(3000)
        v = r.view_for(ps[0].id)
        self.assertLess(len(json.dumps(v["match"])), 9000)


class Chaos(unittest.TestCase):
    """People hammer the table with random requests while others come, go and reload."""

    def test_anything_goes(self):
        cmds = ["move", "wages", "drill", "barter", "work", "invent", "ride", "refit", "raise", "build", "enlist", "fight", "meet", "blueprint", "reveal",
                "skip", "rest", "takeover", "people", "settings", "pause", "start", "save", "claim", "dropsave", "loadpart", "end"]
        weights = [8] * 17 + [2, 1, 1, 1, 2, 1, 1, 0.3, 1, 0.1]
        junk = [None, True, -1, 0, 1, 2, 3, 9, "", "L", "W1", "M0", "iron", "mill", "refit", "might", "goods", [], ["a3"], ["iron", "peat"], {}, {"iron": 1}, 2.5, "b0700000",
                *PEOPLES]
        for seed in range(5):
            rng = random.Random(seed)
            r, clock, ps = make(3, robots=2, seed=seed, turn_seconds=20)
            keys = ("unit", "to", "goods", "riders", "take", "at", "hands", "cog", "onto", "pay", "talent", "kind", "gift", "n", "might", "cards", "option", "which",
                    "col", "seat", "people", "value", "settings", "id", "of", "data")
            for step in range(700):
                people = list(r.players)
                roll = rng.random()
                if roll < 0.55 and people:
                    pid = rng.choice(people)
                    msg = {k: rng.choice([*junk, rng.choice(list(HEXES)), *people]) for k in keys if rng.random() < 0.9}
                    try:
                        r.dispatch(pid, rng.choices(cmds, weights)[0], msg)
                    except GameError:
                        pass
                elif roll < 0.60 and len(people) > 1:
                    r.leave(rng.choice(people))
                elif roll < 0.66 and len(people) < 6:
                    r.connect(r.join(f"N{step}").id)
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
                if r.live:
                    m = r.match
                    self.assertIn(m.on_clock(), m.order)
                    self.assertEqual(set(m.order), set(m.seats))
                    for p in m.order:
                        self.assertTrue(p in r.players or p in m.bots or p in m.gone, p)


if __name__ == "__main__":
    unittest.main()
