"""The Soot table: turn clock, people dropping out, robots, houses, undo, exact bills, save files."""
import base64
import copy
import gzip
import json
import random
import unittest

from felt.room import GameError
from games.soot import bot, saves
from games.soot.engine import Game, SootError
from games.soot.room import DEFAULT_SETTINGS, Room
from games.soot.rules import HOUSES
from games.soot.world import ANY_TOWN, PLOTS, ROUNDS, WAYS
from tests.fakes import FakeClock
from tests.test_soot_engine import everything


def make(n=3, start=True, seed=4, **settings):
    clock = FakeClock()
    bot.SEED.seed(seed)  # robots play the same way whichever tests ran before
    r = Room("TARN", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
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
        for bad in ({"robots": 4}, {"robots": -1}, {"skill": 3}, {"turn_seconds": 3}, {"turn_seconds": 601}, {"robots": "two"}):
            with self.assertRaises(GameError, msg=str(bad)):
                Room.clean_settings(bad)
        self.assertEqual(Room.clean_settings({}), DEFAULT_SETTINGS)

    def test_solo_needs_a_robot(self):
        r, clock, ps = make(1, start=False)
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        r.dispatch(ps[0].id, "settings", {"settings": {"robots": 2}})
        r.start(ps[0].id)
        self.assertEqual(len(r.match.order), 3)

    def test_robots_only_fill_empty_seats(self):
        r, clock, ps = make(3, robots=3)
        self.assertEqual((len(r.match.order), len(r.robots), len(set(r.robots.values()))), (4, 1, 1))

    def test_a_fifth_person_cannot_sit_down(self):
        r, clock, ps = make(4, start=False)
        with self.assertRaises(GameError):
            r.join("Five")


class Lobby(unittest.TestCase):
    def test_picking_a_house(self):
        r, clock, (a, b, c) = make(3, start=False)
        r.dispatch(a.id, "house", {"house": "pell"})
        for bad in ("pell", "gnomes", 3, ["orme"], True):
            with self.assertRaises(GameError):
                r.dispatch(b.id, "house", {"house": bad})
        r.dispatch(a.id, "house", {"house": None})
        r.dispatch(b.id, "house", {"house": "pell"})
        r.dispatch(c.id, "house", {"house": "crake"})
        r.start(a.id)
        self.assertEqual((r.match.seats[b.id].house, r.match.seats[c.id].house), ("pell", "crake"))
        with self.assertRaises(GameError):
            r.dispatch(a.id, "house", {"house": "orme"})

    def test_a_house_is_free_again_when_someone_leaves(self):
        r, clock, (a, b, c) = make(3, start=False)
        r.dispatch(b.id, "house", {"house": "orme"})
        r.leave(b.id)
        r.dispatch(a.id, "house", {"house": "orme"})
        self.assertEqual(r.picks, {a.id: "orme"})


class Clock(unittest.TestCase):
    def test_every_move_restarts_the_clock(self):
        r, clock, ps = make(3, turn_seconds=60)
        r.match.left = 2
        p = on_turn(r)
        clock.advance(50)
        do(r, p.id, "rest", card=r.match.seats[p.id].hand[0])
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

    def test_running_out_of_time_costs_one_turn_and_then_a_robot_minds_things(self):
        r, clock, ps = make(2, turn_seconds=60)
        p = on_turn(r)
        r.match.left = 2
        money = r.match.seats[p.id].money
        clock.advance(61)
        self.assertEqual((r.match.seats[p.id].money, r.match.board, p.away), (money, {}, None))
        self.assertNotEqual(r.match.current, p.id)
        clock.advance(260)  # nobody touches anything: both are away before long, and robots keep the game moving
        self.assertEqual({q.away for q in ps}, {"timeout"})
        self.assertTrue(r.match.board)
        self.assertEqual(r.status, "playing")
        me = next(q for q in ps if q.id == r.match.on_clock())
        r.dispatch(me.id, "back", {})
        self.assertIsNone(me.away)

    def test_stale_and_out_of_turn_moves(self):
        r, clock, ps = make(3)
        p = on_turn(r)
        other = next(x for x in ps if x is not p)
        card = r.match.seats[p.id].hand[0]
        with self.assertRaises(GameError) as e:
            r.dispatch(p.id, "rest", {"seq": r.match.seq - 1, "round": r.match.round, "card": card})
        self.assertEqual(e.exception.code, "stale")
        with self.assertRaises(GameError):
            do(r, other.id, "rest", card=r.match.seats[other.id].hand[0])
        do(r, p.id, "rest", card=card)

    def test_undo_makes_older_moves_stale(self):
        r, clock, ps = make(3)
        p = on_turn(r)
        do(r, p.id, "rest", card=r.match.seats[p.id].hand[0])
        old = {"seq": r.match.seq, "round": r.match.round}
        do(r, p.id, "undo")
        with self.assertRaises(GameError) as e:
            r.dispatch(p.id, "done", old)
        self.assertEqual(e.exception.code, "stale")
        self.assertIn("takes that back", r.log[-1]["text"])

    def test_frozen_while_nobody_is_there(self):
        r, clock, ps = make(2, robots=2, turn_seconds=45)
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

    def test_an_abandoned_table_still_finishes(self):
        r, clock, ps = make(2, robots=2, turn_seconds=30)
        clock.advance(3600 * 6)  # everyone's screen is on, but nobody is playing
        self.assertEqual(r.status, "over")
        self.assertEqual((r.match.era, r.match.round_no), ("rail", ROUNDS[4]))


class Bills(unittest.TestCase):
    def test_only_the_one_who_asks_hears(self):
        r, clock, ps = make(2)
        p = on_turn(r)
        out = []
        r._emit = out.append
        seq, log = r.match.seq, len(r.log)
        do(r, p.id, "ask", key="k1", works=["c"])
        self.assertEqual((out[0]["type"], out[0]["key"], out[0]["to"], out[0]["bill"]["pay"]), ("bill", "k1", [p.id], 2))
        do(r, p.id, "ask", key="k2", works="t", at="add:1")
        self.assertIn("no way to get coal", out[1]["bill"]["no"])
        self.assertEqual((r.match.seq, len(r.log)), (seq, log))
        for bad in ({"key": 3}, {}, {"key": "x" * 61}):
            with self.assertRaises(GameError):
                do(r, p.id, "ask", works="c", at="wet:0", **bad)
        other = next(x for x in ps if x is not p)
        do(r, other.id, "ask", key="k3", works=["c"])
        self.assertIn("isn't your turn", out[-1]["bill"]["no"])


class Leaving(unittest.TestCase):
    def test_a_robot_runs_things_and_someone_can_step_in(self):
        r, clock, (a, b, c) = make(3, turn_seconds=30)
        r.leave(b.id)
        self.assertIn(b.id, r.match.gone)
        clock.advance(200)
        self.assertGreater(r.match.round, 3)
        d = r.join("Dee")
        r.connect(d.id)
        v = r.view_for(d.id)
        self.assertIsNone(v.get("legal"))
        self.assertNotIn("hand", v["match"])
        for bad in ("nobody", None, a.id, ["x"], 4):
            with self.assertRaises(GameError):
                r.dispatch(d.id, "takeover", {"seat": bad})
        house = r.match.seats[b.id].house
        r.dispatch(d.id, "takeover", {"seat": b.id})
        self.assertTrue(r.match.is_playing(d.id))
        self.assertEqual((r.match.seats[d.id].house, r.picks[d.id]), (house, house))
        self.assertIn("hand", r.view_for(d.id)["match"])
        with self.assertRaises(GameError):
            r.dispatch(d.id, "takeover", {"seat": c.id})

    def test_leaving_on_your_own_turn_does_not_stall_the_table(self):
        for go in ("leave", "kick"):
            r, clock, ps = make(3, turn_seconds=0)
            pid = r.match.on_clock()
            if go == "leave":
                r.leave(pid)
            else:
                if r.host_id == pid:
                    r.make_host(pid, next(p for p in r.players if p != pid))
                r.kick(r.host_id, pid)
            clock.advance(60)
            self.assertNotEqual(r.match.on_clock(), pid, go)

    def test_leaving_in_debt(self):
        r, clock, ps = make(2, turn_seconds=0)
        m = r.match
        p = m.order[0]
        m.board["add:0"] = [p, "m", 0, 0, False]
        m.seats[p].mat["m"][0] -= 1
        m.seats[p].space, m.seats[p].money = 0, 0
        for q in list(m.order):
            do(r, q, "rest", card=m.seats[q].hand[0])
            do(r, q, "done")
        self.assertEqual((m.on_clock(), r.view_for(p)["legal"]["kind"]), (p, "debt"))
        r.leave(p)
        clock.advance(60)
        self.assertEqual((m.debts, m.round_no), ([], 2))

    def test_everyone_leaves(self):
        r, clock, ps = make(3)
        for p in ps:
            r.leave(p.id)
        clock.advance(10_000)  # nothing blows up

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
        r, clock, ps = make(2, robots=2)
        clock.advance(300)
        r2 = reload(r, clock)
        self.assertEqual(json.loads(json.dumps(r2.match.to_dict())), json.loads(json.dumps(r.match.to_dict())))
        self.assertEqual((r2.robots, r2.picks), (r.robots, r.picks))
        for p in ps:
            r2.connect(p.id)
        seq = r2.match.seq
        clock.advance(900)
        self.assertGreater(r2.match.seq, seq)

    def test_an_old_game_goes_back_to_the_lobby(self):
        r, clock, ps = make(3)
        for spoil in (lambda d: d["match"].pop("order"), lambda d: d["match"]["seats"][ps[0].id].pop("mat"), lambda d: d.update(match={"x": 1}),
                      lambda d: d["match"].update(version=0)):
            data = json.loads(json.dumps(r.to_dict()))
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


def reseal(doc):
    doc["check"] = saves.fingerprint(doc)
    return doc


class SaveFiles(unittest.TestCase):
    def saved(self, n=3, robots=1, moves=70):
        r, clock, ps = make(n, robots=robots, turn_seconds=30)
        r.match.bots.update({p.id: 1 for p in ps})
        for _ in range(moves):
            r.match.auto_move()
        while r.match.debts:
            r.match.auto_move()
        for p in ps:
            r.match.bots.pop(p.id)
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
        self.assertRegex(name, r"^soot-TARN-(canal|rail)\d+\.json$")
        self.assertLess(len(json.dumps(doc)), 9_000)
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
            self.assertNotIn('"deck"', json.dumps(s.view_for(new.id)))
            for bad in (ps[1].id, "zz", 3, ["x"]):
                with self.assertRaises(GameError):
                    s.dispatch(new.id, "claim", {"seat": bad})
            s.dispatch(new.id, "claim", {"seat": ps[2].id})
            s = Room.from_dict(json.loads(json.dumps(s.to_dict())), clock=clock2, scheduler=clock2, rng=random.Random(5))
            for p in (old, new):
                s.connect(p.id)
            s.start(old.id)
            m = s.match
            self.assertEqual(m.seats[old.id].hand, r.match.seats[ps[1].id].hand)
            self.assertEqual(m.seats[new.id].house, r.match.seats[ps[2].id].house)
            self.assertEqual([m.seats[p].house for p in m.order], [r.match.seats[p].house for p in r.match.order])
            self.assertEqual(sorted(m.board), sorted(r.match.board))
            self.assertEqual(set(m.bots), set(s.robots))
            text = json.dumps(m.to_dict())
            self.assertTrue("tmp" not in text and ps[0].id not in text)
            self.assertIsNone(s.saved)
            clock2.advance(200)

    def test_the_same_people_in_the_same_room(self):
        r, clock, ps, doc, _ = self.saved()
        r.dispatch(ps[0].id, "end", {})
        for x in parts(doc):
            r.dispatch(ps[0].id, "loadpart", x)
        self.assertEqual(r.claims, {p.id: p.id for p in ps})
        r.dispatch(ps[1].id, "claim", {"seat": None})
        r.dispatch(ps[0].id, "claim", {"seat": ps[1].id})  # swap about: ids mustn't get tangled
        r.dispatch(ps[1].id, "claim", {"seat": ps[0].id})
        want = {ps[0].id: doc["game"]["seats"][ps[1].id]["house"], ps[1].id: doc["game"]["seats"][ps[0].id]["house"]}
        r.start(ps[0].id)
        self.assertEqual({p: r.match.seats[p].house for p in want}, want)

    def test_every_moment_can_be_saved(self):
        """Whatever the game is in the middle of, the file is accepted."""
        seen = set()
        for seed in range(4):
            r, clock, ps = make(1, robots=1 + seed % 3, seed=seed)
            m = r.match
            m.bots[ps[0].id] = 1
            while m.phase != "over":
                m.auto_move()
                now = "debt" if m.debts else "favour" if m.todo else "selling" if m.selling else m.era
                if m.phase != "over" and (m.seq % 23 == 0 or now not in seen):
                    seen.add(now)
                    saves.check_save(json.loads(json.dumps(saves.make_save("TARN", m, dict.fromkeys(m.order, "Robin")))))
        self.assertGreaterEqual(seen, {"canal", "rail", "selling"})

    def test_a_debt_can_be_saved(self):
        r, clock, ps = make(2, turn_seconds=0)
        m = r.match
        p = m.order[0]
        m.board["add:0"] = [p, "m", 0, 0, False]
        m.seats[p].mat["m"][0] -= 1
        m.seats[p].space, m.seats[p].money = 0, 0
        for q in list(m.order):
            do(r, q, "rest", card=m.seats[q].hand[0])
            do(r, q, "done")
        self.assertEqual(m.debts, [p])
        doc = json.loads(json.dumps(saves.make_save("TARN", m, dict.fromkeys(m.order, "Robin"))))
        self.assertEqual(saves.check_save(doc)["when"], "round 1 of the canal age")

    def test_tampering(self):
        r, clock, ps, doc, _ = self.saved()
        a, b = r.match.order[:2]
        for bad in (None, [], "x", {}, {"format": saves.FORMAT}, {**doc, "version": 9}, {**doc, "engine": 0}, {**doc, "game": []}, {**doc, "names": None}):
            with self.assertRaises(SootError):
                saves.check_save(bad)
        d = copy.deepcopy(doc)
        d["game"]["seats"][a]["money"] = 500
        with self.assertRaises(SootError) as e:
            saves.check_save(d)
        self.assertIn("changed or damaged", str(e.exception))
        at = next(iter(doc["game"]["board"]))
        S = lambda d: d["game"]["seats"][a]  # noqa: E731
        T = lambda d: d["game"]["seats"][b]  # noqa: E731
        G = lambda d: d["game"]  # noqa: E731
        spoils = [
            lambda d: S(d).update(money=-1), lambda d: S(d).update(money=1e9), lambda d: S(d).update(money=True), lambda d: S(d).update(space=100), lambda d: S(d).update(points=-3),
            lambda d: S(d).update(house=T(d)["house"]), lambda d: S(d).update(house="windsor"), lambda d: S(d)["hand"].append("excalibur"), lambda d: S(d)["hand"].append(None),
            lambda d: S(d)["hand"].append("add"), lambda d: (G(d)["discard"] or G(d)["deck"]).pop(), lambda d: S(d)["hand"].extend([ANY_TOWN] * 2), lambda d: G(d)["deck"].append(ANY_TOWN),
            lambda d: S(d)["mat"].update(c=[2, 2, 2, 2]), lambda d: S(d)["mat"].update(c=[0]), lambda d: S(d)["mat"].pop("m"), lambda d: S(d)["mat"].update(m=[9, 9, 9, 9]),
            lambda d: S(d).update(links=15), lambda d: S(d).update(links=-1), lambda d: S(d).update(tally={}), lambda d: S(d).update(stats={}), lambda d: S(d).pop("spent"),
            lambda d: S(d).update(extra=1), lambda d: G(d).update(round_no=0), lambda d: G(d).update(round_no=99), lambda d: G(d).update(era="space"), lambda d: G(d).update(turn=9),
            lambda d: G(d).update(left=3), lambda d: G(d).update(left=-1), lambda d: G(d).update(todo=["win"]), lambda d: G(d).update(todo="develop"), lambda d: G(d).update(phase="over"),
            lambda d: G(d).update(coal=15), lambda d: G(d).update(iron=-1), lambda d: G(d)["board"].update({"nor:0": [a, "c", 0, 0, True]}),
            lambda d: G(d)["board"][at].__setitem__(0, "nobody"), lambda d: G(d)["board"][at].__setitem__(1, "z"), lambda d: G(d)["board"][at].__setitem__(2, 9),
            lambda d: G(d)["board"][at].__setitem__(3, 50), lambda d: G(d)["board"][at].append(1), lambda d: G(d)["links"].update({"add-moon": a}), lambda d: G(d)["links"].update({"gre-add": "nobody"}),
            lambda d: G(d)["stalls"].pop("nor"), lambda d: G(d)["stalls"].update(nor=[["*", True], ["*", True]], ket=[["*", True], ["*", True]]), lambda d: G(d)["stalls"].update(nor=[["", True], ["", False]]),
            lambda d: G(d).update(order=[a, a]), lambda d: G(d).update(order=[a]), lambda d: G(d).update(bots={"zz": 1}), lambda d: G(d).update(bots={a: 7}), lambda d: G(d).update(winner=a),
            lambda d: G(d).update(debts=["zz"]), lambda d: G(d).update(scores=[{}] * 3), lambda d: G(d).update(version=0), lambda d: G(d).pop("selling"), lambda d: G(d).update(last={"n": 1}),
            lambda d: d["names"].pop(a), lambda d: d["names"].update({a: ""}),
        ]
        for i, spoil in enumerate(spoils):
            d = copy.deepcopy(doc)
            spoil(d)
            with self.assertRaises(SootError, msg=f"spoil {i} got through"):
                saves.check_save(reseal(d))
        saves.check_save(doc)

    def test_random_damage(self):
        r, clock, ps, doc, _ = self.saved()
        rng = random.Random(2)

        def spots(x, path=()):
            if isinstance(x, dict):
                for k, v in x.items():
                    yield from spots(v, (*path, k))
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    yield from spots(v, (*path, i))
            yield path
        every = [p for p in spots(doc["game"]) if p]
        through = 0
        for _ in range(400):
            d = copy.deepcopy(doc)
            at = d["game"]
            *way, last = rng.choice(every)
            for k in way:
                at = at[k]
            at[last] = rng.choice([None, -1, 0, 1, 2, 10 ** 9, "", "x", "add", [], {}, [[]], True, False, 1.5, {"a": 1}, ["add"]])
            try:
                info = saves.check_save(reseal(d))
            except SootError:
                continue
            through += 1
            if through > 24:
                continue
            g = saves.load_game(d["game"])  # if it's let through, it has to be playable to the end
            g._rng = random.Random(3)
            g.gone, g.bots = [], {p: 0 for p in g.order}
            for _ in range(900):
                if g.phase == "over":
                    break
                g.auto_move()
            self.assertEqual((g.phase, len(info["seats"])), ("over", 4))

    def test_uploads_that_are_not_saves(self):
        r, clock, ps = make(1, start=False)
        host = ps[0].id
        for bad in ({"id": "x!", "n": 0, "of": 1, "data": "aa"}, {"id": "a", "n": 0, "of": 99, "data": "aa"}, {"id": "a", "n": 2, "of": 1, "data": "aa"}, {"id": "a", "n": 0, "of": 1, "data": "%%"},
                    {"id": "a", "n": 0, "of": 1, "data": "aGVsbG8="}, {"id": "a", "n": 0, "of": 1, "gz": True, "data": "aGVsbG8="}, {"id": "a", "n": "x", "of": 1, "data": ""}, {"id": None}):
            with self.assertRaises(GameError):
                r.dispatch(host, "loadpart", bad)
        bomb = base64.b64encode(gzip.compress(b"0" * 5_000_000)).decode()
        with self.assertRaises(GameError):
            for i in range(0, len(bomb), 6000):
                r.dispatch(host, "loadpart", {"id": "b", "n": i // 6000, "of": -(-len(bomb) // 6000), "gz": True, "data": bomb[i:i + 6000]})
        self.assertIsNone(r.saved)


def real_moves(l, m, pid, rng):
    """What a player is offered, as the requests a browser would send."""
    if l["kind"] == "debt":
        return [("liquidate", {"at": at}) for at in l["sell"]]
    if l["kind"] == "favour":
        return [("favour", {"works": w}) for w in [*l["develop"], None]]
    s = m.seats[pid]
    out = [("done", {})] if not l["left"] else []
    card = rng.choice(s.hand) if s.hand else None
    for at, o in l.get("sell", {}).items():
        out += [("sell", {"card": card, "at": at, "stall": st}) for st, beer in o["to"].items() if o["have"] + beer >= o["need"]] * 3
    if l["left"]:
        for w, row in l["build"].items():
            out += [("build", {"card": o[1][0], "works": w, "at": at}) for at, o in row.items() if isinstance(o, list) and o[0] <= s.money]
        out += [("link", {"card": card, "ways": [w]}) for w, cost in l["link"].items() if cost != "coal" and cost <= s.money]
        out += [("link", {"card": card, "ways": [a, b]}) for a, row in l["pairs"].items() for b, cost in row.items() if cost <= s.money]
        out += [("develop", {"card": card, "works": [w]}) for w in l["develop"] if l["iron"][0] <= s.money]
        out += [("loan", {"card": card})] if l["loan"] and s.money < 20 else []
        out += [("scout", {"cards": s.hand[:3]})] if l["scout"] and rng.random() < 0.2 else []
        out += [("rest", {"card": card})]
    return out + ([("undo", {})] if l["undo"] and rng.random() < 0.3 else [])


class Chaos(unittest.TestCase):
    """People hammer the table with random requests while others come, go and reload."""

    def storm(self, seed, steps=1100):
        rng = random.Random(seed)
        r, clock, ps = make(rng.choice([1, 2, 3]), start=False, seed=seed, robots=rng.choice([0, 1, 3]), turn_seconds=rng.choice([0, 30, 90]))
        junk = [None, -1, 7, "x", "add:0", "gre-add", ["gre-add"], ["c", "c"], {}, True, "c", ANY_TOWN, 1.5]
        done = bad = 0
        for _ in range(steps):
            here = list(r.players.values())
            roll = rng.random()
            if not here or (roll < 0.01 and len(here) < 5):
                try:
                    r.connect(r.join(f"N{rng.randrange(999)}").id)
                except GameError:
                    pass
                continue
            p = rng.choice(here)
            try:
                if roll < 0.02 and len(here) > 1:
                    r.leave(p.id)
                elif roll < 0.05:
                    (r.disconnect if p.connected else r.connect)(p.id)
                elif roll < 0.10:
                    clock.advance(rng.choice([1, 5, 40, 200]))
                elif roll < 0.12:
                    r = reload(r, clock)
                    for q in r.players.values():
                        r.connect(q.id)
                elif r.status != "playing":
                    r.dispatch(r.host_id, *rng.choice([("start", {}), ("house", {"house": rng.choice(list(HOUSES))}), ("settings", {"settings": {"robots": rng.randrange(4)}})]))
                elif roll < 0.13:
                    r.dispatch(p.id, rng.choice(["takeover", "pause", "back", "save"]), {"seat": rng.choice(r.match.order), "value": False})
                elif roll < 0.25:
                    t = rng.choice(["build", "link", "develop", "sell", "loan", "scout", "rest", "favour", "liquidate", "done", "undo", "ask"])
                    before = json.dumps(r.match.to_dict())
                    try:
                        do(r, p.id, t, **{k: rng.choice(junk) for k in ("card", "works", "at", "ways", "src", "stall", "cards", "key")})
                    except GameError:
                        bad += 1
                        self.assertEqual(json.dumps(r.match.to_dict()), before)
                else:
                    pid = r.match.on_clock()
                    l = r.match.legal_for(pid)
                    if pid in r.players and l:
                        t, msg = rng.choice(real_moves(l, r.match, pid, rng))
                        do(r, pid, t, **msg)
                        done += 1
                    else:
                        clock.advance(3)
            except GameError as e:
                if roll >= 0.25 and r.status == "playing":
                    raise AssertionError(f"an offered move was refused: {t} {msg}: {e}") from e
            if r.match is not None:
                everything(self, r.match)
                if r.live and not r.paused and not r.idle and r.settings["turn_seconds"]:
                    self.assertIn("turn", r._timers)
            for q in r.players.values():
                json.dumps(r.view_for(q.id))
        return done, bad

    def test_anything_goes(self):
        total = [self.storm(s) for s in range(3)]
        self.assertGreater(sum(d for d, _ in total), 600)
        self.assertGreater(sum(b for _, b in total), 100)

    def test_anything_goes_again(self):
        for s in range(3, 6):
            self.storm(s)


class Weight(unittest.TestCase):
    def test_updates_stay_small(self):
        """A busy four-player game still sends only a few KB each time."""
        r, clock, ps = make(1, robots=3, seed=3)
        m = r.match
        m.bots[ps[0].id] = 1
        most = legal = 0
        while m.phase != "over":
            m.auto_move()
            most = max(most, len(json.dumps(m.view(ps[0].id), separators=(",", ":"))))
            legal = max(legal, len(json.dumps(m.legal_for(m.on_clock()), separators=(",", ":"))))
        self.assertLess(most, 4500)
        self.assertLess(legal, 6500)

    def test_the_engine_is_the_one_the_room_uses(self):
        self.assertIs(Room.Engine, Game)
        self.assertTrue(PLOTS and WAYS)


if __name__ == "__main__":
    unittest.main()
