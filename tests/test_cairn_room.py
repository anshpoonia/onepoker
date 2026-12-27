"""The Cairn table: turn clock, people dropping out, robots, banners, undo, save files."""
import base64
import copy
import gzip
import json
import random
import unittest

from felt.room import GameError
from games.cairn import bot, saves
from games.cairn.engine import CairnError, Game
from games.cairn.room import DEFAULT_SETTINGS, Room
from games.cairn.rules import BANNERS
from games.cairn.world import SITES, STAIRS
from tests.fakes import FakeClock


def make(n=3, start=True, seed=4, **settings):
    clock = FakeClock()
    r = Room("VELL", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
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
        for bad in ({"robots": 4}, {"skill": 3}, {"stair": 3}, {"stair": -1}, {"turn_seconds": 3}, {"turn_seconds": 601}, {"robots": "two"}):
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

    def test_which_stair(self):
        for k, name in enumerate(STAIRS, 1):
            self.assertEqual({make(2, seed=s, stair=k)[0].match.stair for s in range(4)}, {name})
        self.assertEqual({make(2, seed=s)[0].match.stair for s in range(12)}, set(STAIRS))


class Lobby(unittest.TestCase):
    def test_picking_a_banner(self):
        r, clock, (a, b, c) = make(3, start=False)
        r.dispatch(a.id, "banner", {"banner": "finch"})
        for bad in ("finch", "gnomes", 3, ["jackdaw"], True):
            with self.assertRaises(GameError):
                r.dispatch(b.id, "banner", {"banner": bad})
        r.dispatch(a.id, "banner", {"banner": None})
        r.dispatch(b.id, "banner", {"banner": "finch"})
        r.dispatch(b.id, "banner", {"banner": "jackdaw"})
        r.start(a.id)
        self.assertEqual(r.match.seats[b.id].banner, "jackdaw")
        self.assertEqual(len({s.banner for s in r.match.seats.values()}), 3)
        with self.assertRaises(GameError):
            r.dispatch(b.id, "banner", {"banner": "kestrel"})

    def test_a_banner_is_free_again_when_someone_leaves(self):
        r, clock, (a, b, c) = make(3, start=False)
        r.dispatch(b.id, "banner", {"banner": "ptarmigan"})
        r.leave(b.id)
        r.dispatch(a.id, "banner", {"banner": "ptarmigan"})
        self.assertEqual(r.picks, {a.id: "ptarmigan"})


class Clock(unittest.TestCase):
    def test_every_move_restarts_the_clock(self):
        r, clock, ps = make(3, turn_seconds=60)
        p = on_turn(r)
        r.match.seats[p.id].hand = ["purse", "chain"]
        clock.advance(50)
        do(r, p.id, "play", card="purse")
        clock.advance(50)
        self.assertIsNone(p.away)
        self.assertEqual(r.match.current, p.id)
        clock.advance(11)
        self.assertNotEqual(r.match.current, p.id)
        self.assertFalse(r.match.seats[p.id].passed)  # a turn went by; the day didn't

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
            r.dispatch(p.id, "finish", {"seq": r.match.seq - 1, "round": r.match.round})
        self.assertEqual(e.exception.code, "stale")
        with self.assertRaises(GameError):
            do(r, other.id, "finish")
        do(r, p.id, "finish")

    def test_undo_makes_older_moves_stale(self):
        r, clock, ps = make(3)
        p = on_turn(r)
        r.match.seats[p.id].hand = ["stall", "purse"]
        do(r, p.id, "play", card="stall")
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
        self.assertEqual(r.match.day, 5)


class Leaving(unittest.TestCase):
    def test_a_robot_leads_on_and_someone_can_step_in(self):
        r, clock, (a, b, c) = make(3, turn_seconds=30)
        r.leave(b.id)
        self.assertIn(b.id, r.match.gone)
        clock.advance(200)
        self.assertGreater(r.match.round, 3)
        d = r.join("Dee")
        r.connect(d.id)
        v = r.view_for(d.id)
        self.assertIsNone(v.get("legal"))
        self.assertFalse({"hand", "pile"} & set(v["match"]))
        for bad in ("nobody", None, a.id, ["x"], 4):
            with self.assertRaises(GameError):
                r.dispatch(d.id, "takeover", {"seat": bad})
        banner = r.match.seats[b.id].banner
        r.dispatch(d.id, "takeover", {"seat": b.id})
        self.assertTrue(r.match.is_playing(d.id))
        self.assertEqual((r.match.seats[d.id].banner, r.picks[d.id]), (banner, banner))
        self.assertIn("hand", r.view_for(d.id)["match"])
        with self.assertRaises(GameError):
            r.dispatch(d.id, "takeover", {"seat": c.id})

    def test_leaving_on_your_own_turn_does_not_stall_the_table(self):
        for go in ("leave", "kick"):
            r, clock, ps = make(3, turn_seconds=0, robots=0)
            pid = r.match.on_clock()
            if go == "leave":
                r.leave(pid)
            else:
                if r.host_id == pid:
                    r.make_host(pid, next(p for p in r.players if p != pid))
                r.kick(r.host_id, pid)
            seq = r.match.seq
            clock.advance(60)
            self.assertGreater(r.match.seq, seq, go)
            self.assertNotEqual(r.match.on_clock(), pid, go)

    def test_everyone_leaves(self):
        r, clock, ps = make(3)
        for p in ps:
            r.leave(p.id)
        clock.advance(10_000)  # nothing blows up

    def test_someone_who_drops_out_loses_nothing(self):
        r, clock, ps = make(3, turn_seconds=60)
        p = on_turn(r)
        stock, hand = dict(r.match.seats[p.id].stock), list(r.match.seats[p.id].hand)
        r.disconnect(p.id)
        clock.advance(40)
        self.assertNotEqual(r.match.current, p.id)
        self.assertEqual((r.match.seats[p.id].stock, r.match.seats[p.id].hand, r.match.seats[p.id].passed), (stock, hand, False))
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
        r, clock, ps = make(2, robots=2)
        clock.advance(300)
        r2 = reload(r, clock)
        self.assertEqual(json.loads(json.dumps(r2.match.to_dict())), json.loads(json.dumps(r.match.to_dict())))
        self.assertEqual((r2.robots, r2.picks), (r.robots, r.picks))
        for p in ps:
            r2.connect(p.id)
        seq = r2.match.seq
        clock.advance(600)
        self.assertGreater(r2.match.seq, seq)

    def test_an_old_game_goes_back_to_the_lobby(self):
        r, clock, ps = make(3)
        for spoil in (lambda d: d["match"].pop("order"), lambda d: d["match"]["seats"][ps[0].id].pop("crew"), lambda d: d.update(match={"x": 1}),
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
    def saved(self, n=3, robots=1, seconds=400, **kw):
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
        self.assertRegex(name, r"^cairn-VELL-day\d\.json$")
        self.assertLess(len(json.dumps(doc)), 12_000)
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
            self.assertNotIn("gear_deck", json.dumps(s.view_for(new.id)))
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
            self.assertEqual(m.seats[new.id].banner, r.match.seats[ps[2].id].banner)
            self.assertEqual([x["total"] for x in m.table()], [x["total"] for x in before])
            self.assertEqual([m.seats[p].banner for p in m.order], [r.match.seats[p].banner for p in r.match.order])
            self.assertEqual(set(m.bots), set(s.robots))
            text = json.dumps(m.to_dict())
            self.assertTrue("tmp" not in text and ps[0].id not in text)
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
        want = {ps[0].id: doc["game"]["seats"][ps[1].id]["banner"], ps[1].id: doc["game"]["seats"][ps[0].id]["banner"]}
        r.start(ps[0].id)
        self.assertEqual({p: r.match.seats[p].banner for p in want}, want)

    def test_every_moment_can_be_saved(self):
        """Whatever the game is in the middle of, the file is accepted."""
        seen = set()
        for seed in range(4):
            r, clock, ps = make(1, robots=1 + seed % 3, seed=seed, skill=2)
            m = r.match
            m.bots[ps[0].id] = 2
            while m.phase != "over":
                m.auto_move()
                if m.phase != "over" and (m.seq % 23 == 0 or (m.todo and m.todo[0][0] not in seen)):
                    seen.add(m.todo[0][0] if m.todo else "act")
                    saves.check_save(json.loads(json.dumps(saves.make_save("VELL", m, dict.fromkeys(m.order, "Robin")))))
        self.assertGreaterEqual(seen, {"act", "banish", "trade", "recruit", "trek"})

    def test_tampering(self):
        r, clock, ps, doc, _ = self.saved()
        a, b = r.match.order[:2]
        for bad in (None, [], "x", {}, {"format": saves.FORMAT}, {**doc, "version": 9}, {**doc, "engine": 0}, {**doc, "game": []}, {**doc, "names": None}):
            with self.assertRaises(CairnError):
                saves.check_save(bad)
        d = copy.deepcopy(doc)
        d["game"]["seats"][a]["stock"]["coin"] = 500
        with self.assertRaises(CairnError) as e:
            saves.check_save(d)
        self.assertIn("changed or damaged", str(e.exception))
        S = lambda d: d["game"]["seats"][a]  # noqa: E731
        T = lambda d: d["game"]["seats"][b]  # noqa: E731
        G = lambda d: d["game"]  # noqa: E731
        spoils = [
            lambda d: S(d)["stock"].update(coin=-1), lambda d: S(d)["stock"].update(coin=1e9), lambda d: S(d)["stock"].update(gold=1), lambda d: S(d).update(banner=T(d)["banner"]),
            lambda d: S(d).update(banner="wagon"), lambda d: S(d)["hand"].append("excalibur"), lambda d: S(d)["hand"].extend(["purse"] * 3), lambda d: S(d)["hand"].append(None),
            lambda d: (S(d)["hand"].append("stall"), T(d)["deck"].append("stall")), lambda d: S(d).update(scouts=["q1"]), lambda d: S(d).update(scouts=["q1", "moon"]),
            lambda d: S(d).update(lamp="z9"), lambda d: S(d).update(lamp="", log="a1" if G(d)["stair"] == "spiral" else "b1"), lambda d: S(d).update(gate=0),
            lambda d: S(d).update(crew=[["cook", True]]), lambda d: S(d).update(crew=[["cook", True, True]] * 2), lambda d: S(d).update(crew=[["wizard", True, True]]),
            lambda d: S(d).update(masks=99), lambda d: S(d).update(masks=S(d)["masks"] + 1), lambda d: S(d).update(hooks=[9]), lambda d: S(d).update(hooks=[1, 1]),
            lambda d: S(d).update(wardens=[["dragon", False]]), lambda d: S(d).update(panes=["gold"]), lambda d: S(d).update(credit="BBx"), lambda d: S(d).update(perk={"gear": -4}),
            lambda d: S(d).update(passed="no"), lambda d: S(d).pop("table"), lambda d: S(d).update(extra=1), lambda d: S(d).update(stats={}),
            lambda d: G(d).update(day=6), lambda d: G(d).update(day=0), lambda d: G(d).update(day=True), lambda d: G(d).update(turn=9), lambda d: G(d).update(first=-1), lambda d: G(d).update(stair="escalator"),
            lambda d: G(d).update(phase="over"), lambda d: G(d).update(mains=-1), lambda d: G(d).update(mains=0, acted=False), lambda d: G(d).update(todo=[["win"]]),
            lambda d: G(d).update(todo=[["gain", {"amber": 99}]]), lambda d: G(d).update(todo=[["banish", 99, "any"]]), lambda d: G(d).update(todo="gain"), lambda d: G(d).update(todo=[[]]),
            lambda d: G(d)["wagon"].update(gear=["heron"]), lambda d: G(d)["wagon"].pop("relic"), lambda d: G(d)["gear_deck"].append(G(d)["gear_deck"][0]),
            lambda d: G(d).update(offer=["cook"]), lambda d: G(d)["spots"].pop("t1"), lambda d: G(d)["spots"]["d1"].update(tile="bath", masks=[]),
            lambda d: G(d)["spots"]["t1"].update(warden="beetle", tile=None), lambda d: G(d)["finds"].update(gate="coins"), lambda d: G(d)["panes"].update(gold=9), lambda d: G(d).update(gates=3),
            lambda d: G(d).update(order=[a, a]), lambda d: G(d).update(order=[a]), lambda d: G(d).update(bots={"zz": 1}), lambda d: G(d).update(bots={a: 7}), lambda d: G(d).update(winner=a),
            lambda d: G(d).update(version=0), lambda d: G(d).pop("skips"), lambda d: G(d).update(last={"n": 1}), lambda d: d["names"].pop(a), lambda d: d["names"].update({a: ""}),
        ]
        for i, spoil in enumerate(spoils):
            d = copy.deepcopy(doc)
            spoil(d)
            with self.assertRaises(CairnError, msg=f"spoil {i} got through"):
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
        for _ in range(260):
            d = copy.deepcopy(doc)
            at = d["game"]
            *way, last = rng.choice(every)
            for k in way:
                at = at[k]
            at[last] = rng.choice([None, -1, 1, 10 ** 9, "", "x", "q1", [], {}, [[]], True, 1.5, {"a": 1}, ["purse"]])
            try:
                info = saves.check_save(reseal(d))
            except CairnError:
                continue
            g = saves.load_game(d["game"])  # if it's let through, it has to be playable to the end
            g._rng = random.Random(3)
            g.gone = list(g.order)
            for _ in range(2500):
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


def real_moves(l, m, pid):
    """What a player is offered, as the requests a browser would send."""
    if l["kind"] == "step":
        out = [("skip", {})]
        for mv in bot.options(m, pid):
            out.append(("choose", dict(zip(("pick", "where"), mv[1:]))) if mv[0] == "choose" else (mv[0], dict(zip({"study": ("who", "to"), "buy": ("card",)}.get(mv[0], ("site",)), mv[1:]))))
        return out
    out = [("play", {"card": c}) for c, ok in l["play"].items() if ok is True] + [("use", {"i": i}) for i in l["crew"]] + [("hang", {"hook": i}) for i in l["hooks"]]
    out += [("trek", {"site": h, "cards": x["pay"]["cards"]}) for h, x in l.get("trek", {}).items() if "pay" in x] + [("buy", {"card": c}) for c, x in l.get("buy", {}).items() if x["ok"]]
    out += [("study", {"who": x["who"], "to": x["to"]}) for x in l.get("study", ()) if x["ok"]] + [("settle", {"site": h}) for h, x in l.get("settle", {}).items() if x["ok"]]
    return [*out, ("done" if l["acted"] else "finish", {}), *([("undo", {})] if l["undo"] else [])]


class Chaos(unittest.TestCase):
    """People hammer the table with random requests while others come, go and reload."""

    def hammer(self, seed, steps=520):
        cmds = ["trek", "settle", "buy", "play", "study", "choose", "skip", "use", "favour", "hang", "undo", "done", "finish", "takeover", "banner", "settings", "pause", "start",
                "save", "claim", "dropsave", "loadpart", "end"]
        weights = [8] * 12 + [3, 9, 1, 1, 1, 2, 1, 1, 0.3, 1, 0.1]
        junk = [None, True, -1, 0, 1, 2, 3, 9, "", "purse", "chain", "mule", "chill", "stall", "lamp", "log", "pane", "a1", "a2", "b1", "gold", "hand", "table", [], ["purse"], {}, {"coin": 1}, 2.5,
                "b0700000", *BANNERS]
        keys = ("site", "cards", "card", "who", "to", "pick", "where", "i", "hook", "seat", "banner", "value", "settings", "id", "n", "of", "data")
        rng = random.Random(seed)
        r, clock, ps = make(2, robots=2, seed=seed, turn_seconds=20)
        done = 0
        for step in range(steps):
            people = list(r.players)
            roll = rng.random()
            if not r.live and rng.random() < 0.3:
                try:
                    r.start(r.host_id)
                except GameError:
                    pass
            for _ in range(6):  # let the robots have their turns, mostly
                if r.live and r.match.on_clock() not in people and rng.random() < 0.9:
                    clock.advance(2)
            if roll < 0.55 and people:
                pid = r.match.on_clock() if r.live and r.match.on_clock() in people and rng.random() < 0.8 else rng.choice(people)
                msg = {k: rng.choice([*junk, rng.choice(SITES), *people]) for k in keys if rng.random() < 0.9}
                cmd = rng.choices(cmds, weights)[0]
                l = r.view_for(pid).get("legal")
                if l and rng.random() < 0.5:  # half the time, something that ought to work
                    cmd, msg = rng.choice(real_moves(l, r.match, pid))
                    msg.update(seq=r.match.seq, round=r.match.round)
                try:
                    r.dispatch(pid, cmd, msg)
                    done += 1
                except GameError:
                    pass
            elif roll < 0.59 and len(people) > 1:
                r.leave(rng.choice(people))
            elif roll < 0.66 and len(people) < 4:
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
        self.assertGreater(done, 60)

    def test_anything_goes(self):
        for seed in range(3):
            self.hammer(seed)

    def test_anything_goes_again(self):
        for seed in range(3, 6):
            self.hammer(seed)


class Weight(unittest.TestCase):
    def test_updates_stay_small(self):
        r, clock, ps = make(1, robots=3, seed=2)
        r.match.bots[ps[0].id] = 2
        most = 0
        while r.match.phase != "over":
            r.match.auto_move()
            r.match.log.clear()
            v = r.match.view(ps[0].id)
            most = max(most, len(json.dumps(v, separators=(",", ":"))) + len(json.dumps(r.match.legal_for(ps[0].id), separators=(",", ":"))))
        self.assertLess(most, 9000)

    def test_the_engine_is_the_one_the_room_uses(self):
        self.assertIs(Room.Engine, Game)


if __name__ == "__main__":
    unittest.main()
