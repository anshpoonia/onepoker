"""Sovereign save files: download, chunked upload, validation, tribe claims and resuming in a new room."""
import base64
import copy
import gzip
import json
import random
import unittest

from felt.room import GameError
from games.sovereign import saves
from games.sovereign.engine import Game, SovError
from games.sovereign.room import Room
from tests.fakes import FakeClock


def room(code="ROOM", names=("Ansh", "Sam"), **settings):
    clock = FakeClock()
    s = {"ai": 2, "turn_seconds": 60}
    s.update(settings)
    r = Room(code, Room.clean_settings(s), clock=clock, scheduler=clock, rng=random.Random(5))
    events = []
    r.on_event = lambda rm, e: events.append(e)
    ps = [r.join(n) for n in names]
    return r, clock, ps, events


def played(rounds=5):
    """A room with a game a few rounds in, plus the save file of it."""
    r, clock, ps, events = room()
    r.start(ps[0].id)
    for _ in range(rounds):
        for p in ps:
            if r.match.legal_for(p.id):
                r.dispatch(p.id, "endturn", {})
        clock.advance(1)
    r.dispatch(ps[0].id, "save", {})
    return r, ps, events[-1]["file"]


def upload(r, pid, doc=None, *, text=None, gz=True, size=6000, uid="up1"):
    raw = (text if text is not None else json.dumps(doc)).encode()
    if gz:
        raw = gzip.compress(raw)
    b64 = base64.b64encode(raw).decode()
    parts = [b64[i:i + size] for i in range(0, len(b64), size)] or [""]
    for i, part in enumerate(parts):
        r.dispatch(pid, "loadpart", {"id": uid, "n": i, "of": len(parts), "gz": gz, "data": part})
    return len(parts)


class Saving(unittest.TestCase):
    def test_save_goes_to_the_host_only(self):
        r, ps, doc = played()
        self.assertEqual(doc["format"], saves.FORMAT)
        self.assertEqual(doc["check"], saves.fingerprint(doc["game"]))
        self.assertEqual(r.last_saved, r.match.round_no)
        self.assertEqual(r.room_view()["last_saved"], r.match.round_no)
        with self.assertRaises(GameError):
            r.dispatch(ps[1].id, "save", {})  # only the host saves (a save shows the whole map)

    def test_nothing_to_save_in_the_lobby(self):
        r, clock, ps, events = room()
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "save", {})


class Loading(unittest.TestCase):
    def test_round_trip_into_a_new_room(self):
        r, ps, doc = played(6)
        before = r.match
        old_ids = {p.name: p.id for p in ps}
        r2, clock2, ps2, _ = room("NEWR", names=("ansh", "Sam", "Late"))
        n = upload(r2, ps2[0].id, doc, size=4000)
        self.assertGreater(n, 1, "the upload really arrived in pieces")
        info = r2.room_view()["save"]
        self.assertEqual(info["round"], before.round_no)
        self.assertEqual(sorted(info["claims"].values()), sorted([ps2[0].id, ps2[1].id]), "claimed by name")
        self.assertNotIn("game", info)
        r2.start(ps2[0].id)
        m = r2.match
        self.assertEqual(m.round_no, before.round_no)
        for p_old, p_new in ((old_ids["Ansh"], ps2[0].id), (old_ids["Sam"], ps2[1].id)):
            a, b = before.players[p_old], m.players[p_new]
            self.assertEqual((a["tribe"], a["gold"], a["techs"], a["seat"]), (b["tribe"], b["gold"], b["techs"], b["seat"]))
            self.assertFalse(b["ai"])
            self.assertEqual(len(m.my_units(p_new)), len(before.my_units(p_old)))
            self.assertEqual(len(m.my_cities(p_new)), len(before.my_cities(p_old)))
        self.assertFalse(m.has_player(ps2[2].id), "latecomers watch")
        for a in m.order:
            for b in m.order:
                if a != b:
                    inv = {v: k for k, v in {old_ids["Ansh"]: ps2[0].id, old_ids["Sam"]: ps2[1].id}.items()}
                    self.assertEqual(m.relation(a, b), before.relation(inv.get(a, a), inv.get(b, b)))
        self.assertIn("Resumed from a save", r2.log[-1]["text"] + " ".join(e["text"] for e in r2.log))
        self.assertIsNone(r2.saved)
        # the resumed game plays on
        for _ in range(3):
            for p in ps2:
                if m.legal_for(p.id):
                    r2.dispatch(p.id, "endturn", {})
            clock2.advance(1)
        self.assertGreater(m.round_no, before.round_no)

    def test_uncompressed_upload_and_parts_in_any_order(self):
        r, ps, doc = played()
        r2, clock2, ps2, _ = room("NEWR")
        raw = base64.b64encode(json.dumps(doc).encode()).decode()
        parts = [raw[i:i + 6500] for i in range(0, len(raw), 6500)]
        order = list(range(len(parts)))
        random.Random(1).shuffle(order)
        for i in order:
            r2.dispatch(ps2[0].id, "loadpart", {"id": "x9", "n": i, "of": len(parts), "data": parts[i]})
        self.assertIsNotNone(r2.saved)

    def test_unclaimed_humans_go_to_the_ai_and_ai_tribes_can_be_claimed(self):
        r, ps, doc = played()
        r2, clock2, ps2, _ = room("NEWR", names=("Ansh", "Newcomer"))
        upload(r2, ps2[0].id, doc)
        sam_tribe = next(t for t in r2.saved["info"]["tribes"] if t["name"] == "Sam")
        ai_tribe = next(t for t in r2.saved["info"]["tribes"] if not t["human"])
        with self.assertRaises(GameError):
            r2.dispatch(ps2[1].id, "claim", {"tribe": r2.saved["info"]["tribes"][[t["name"] for t in r2.saved["info"]["tribes"]].index("Ansh")]["id"]})
        r2.dispatch(ps2[1].id, "claim", {"tribe": ai_tribe["id"]})
        r2.start(ps2[0].id)
        m = r2.match
        self.assertTrue(m.players[sam_tribe["id"]]["ai"], "nobody claimed Sam's tribe: the AI plays it")
        self.assertTrue(m.players[sam_tribe["id"]]["left"])
        self.assertFalse(m.players[ps2[1].id]["ai"])
        self.assertEqual(m.players[ps2[1].id]["tribe"], ai_tribe["tribe"])
        self.assertEqual(m.players[ps2[1].id]["name"], "Newcomer")

    def test_claims(self):
        r, ps, doc = played()
        r2, clock2, ps2, _ = room("NEWR", names=("X", "Y"))
        upload(r2, ps2[0].id, doc)
        self.assertEqual(r2.claims, {})
        with self.assertRaises(GameError):
            r2.start(ps2[0].id)  # nobody has claimed a tribe
        tid = r2.saved["info"]["tribes"][0]["id"]
        r2.dispatch(ps2[0].id, "claim", {"tribe": tid})
        with self.assertRaises(GameError):
            r2.dispatch(ps2[1].id, "claim", {"tribe": tid})
        with self.assertRaises(GameError):
            r2.dispatch(ps2[1].id, "claim", {"tribe": "nope"})
        r2.dispatch(ps2[0].id, "claim", {"tribe": None})
        self.assertEqual(r2.claims, {})
        r2.dispatch(ps2[1].id, "claim", {"tribe": tid})
        r2.leave(ps2[1].id)
        self.assertEqual(r2.claims, {}, "leaving drops your claim")
        r2.dispatch(ps2[0].id, "dropsave", {})
        self.assertIsNone(r2.saved)

    def test_saved_upload_survives_a_restart(self):
        r, ps, doc = played()
        r2, clock2, ps2, _ = room("NEWR")
        upload(r2, ps2[0].id, doc)
        data = json.loads(json.dumps(r2.to_dict()))
        r3 = Room.from_dict(data, clock=clock2, scheduler=clock2)
        self.assertEqual(r3.claims, r2.claims)
        self.assertEqual(r3.saved["info"]["round"], r2.saved["info"]["round"])

    def test_only_the_host_loads_and_never_mid_game(self):
        r, ps, doc = played()
        with self.assertRaises(GameError):
            upload(r, ps[0].id, doc)  # a game is running
        r2, clock2, ps2, _ = room("NEWR")
        with self.assertRaises(GameError):
            upload(r2, ps2[1].id, doc)


class BadFiles(unittest.TestCase):
    def setUp(self):
        self.r, self.ps, self.doc = played()
        self.r2, _, self.ps2, _ = room("NEWR")
        self.host = self.ps2[0].id

    def refused(self, doc=None, text=None, msg=None):
        with self.assertRaises(GameError) as ctx:
            upload(self.r2, self.host, doc, text=text)
        if msg:
            self.assertIn(msg, str(ctx.exception))
        self.assertIsNone(self.r2.saved)

    def test_edited_file_is_refused(self):
        doc = copy.deepcopy(self.doc)
        pid = doc["game"]["order"][0]
        doc["game"]["players"][pid]["gold"] = 99999
        self.refused(doc, msg="changed or damaged")

    def test_damaged_structure_is_refused_even_with_a_fresh_fingerprint(self):
        breakers = [
            lambda g: g.update(w=500, h=500),
            lambda g: g.update(terrain=g["terrain"][:-1]),
            lambda g: next(iter(g["units"].values())).update(tile=10 ** 6),
            lambda g: next(iter(g["units"].values())).update(type="dragon"),
            lambda g: next(iter(g["units"].values())).update(hp=-4),
            lambda g: next(iter(g["cities"].values())).update(owner="ghost"),
            lambda g: g["players"][g["order"][0]].update(techs=["warp drive"]),
            lambda g: g["players"][g["order"][0]].update(gold="lots"),
            lambda g: g.update(order=g["order"][:1]),
            lambda g: g["res"].update({"99999": "fruit"}),
            lambda g: g.update(rel={"x|y": "war"}),
            lambda g: g["settings"].update(rounds="ten"),
            lambda g: g.update(fx=[{"oops": 1}]),
        ]
        for k, brk in enumerate(breakers):
            with self.subTest(k=k):
                doc = copy.deepcopy(self.doc)
                brk(doc["game"])
                doc["check"] = saves.fingerprint(doc["game"])
                self.refused(doc)

    def test_not_a_save(self):
        self.refused(text="{\"hello\": 1}", msg="isn't a Sovereign save")
        self.refused(text="not json at all", msg="isn't a Sovereign save")
        doc = copy.deepcopy(self.doc)
        doc["engine"] = "sovereign-0"
        self.refused(doc, msg="older version")

    def test_scrambled_and_oversized_uploads(self):
        with self.assertRaises(GameError):
            self.r2.dispatch(self.host, "loadpart", {"id": "a1", "n": 0, "of": 1, "data": "!!!not base64!!!"})
        with self.assertRaises(GameError):
            self.r2.dispatch(self.host, "loadpart", {"id": "a1", "n": 0, "of": 10 ** 6, "data": "AAAA"})
        with self.assertRaises(GameError):
            self.r2.dispatch(self.host, "loadpart", {"id": "a1", "n": 0, "of": 1, "data": "A" * 9000})
        with self.assertRaises(GameError):
            self.r2.dispatch(self.host, "loadpart", {"id": "BAD ID", "n": 0, "of": 1, "data": "AAAA"})
        bomb = base64.b64encode(gzip.compress(b"{" + b" " * 20_000_000 + b"}")).decode()
        parts = [bomb[i:i + 6000] for i in range(0, len(bomb), 6000)]
        with self.assertRaises(GameError) as ctx:
            for i, p in enumerate(parts):
                self.r2.dispatch(self.host, "loadpart", {"id": "zb", "n": i, "of": len(parts), "gz": True, "data": p})
        self.assertIn("too big", str(ctx.exception))

    def test_finished_games_cant_be_saved_or_loaded(self):
        g = Game.from_dict(copy.deepcopy(self.doc["game"]))
        g.abort()
        doc = copy.deepcopy(self.doc)
        doc["game"] = g.to_dict()
        doc["check"] = saves.fingerprint(doc["game"])
        with self.assertRaises(SovError):
            saves.check_save(doc)


class Remap(unittest.TestCase):
    def test_every_player_reference_is_renamed(self):
        g = Game.start([{"id": "aaaaaaaa", "name": "A", "tribe": "ironpeak"},
                        {"id": "bbbbbbbb", "name": "B", "tribe": "tidekin"},
                        {"id": "ai1", "name": "Bot", "tribe": "frostfang", "ai": True}], rng=random.Random(2))
        g.declare_war("aaaaaaaa", "bbbbbbbb")
        g.propose("aaaaaaaa", "ai1", "alliance")
        data = saves.remap(g.to_dict(), {"aaaaaaaa": "11111111", "bbbbbbbb": "22222222"})
        blob = json.dumps(data)
        self.assertNotIn("aaaaaaaa", blob)
        self.assertNotIn("bbbbbbbb", blob)
        g2 = Game.from_dict(data)
        self.assertEqual(g2.players["11111111"]["tribe"], "ironpeak")
        self.assertTrue(any(c["a"] == "11111111" and c["b"] == "22222222" for c in g2.pending))
        self.assertTrue(all(u["owner"] in g2.players or u["owner"] == "wild" for u in g2.units.values()))
        g2._new_round(random.Random(1))
        self.assertEqual(g2.relation("11111111", "22222222"), "war")


if __name__ == "__main__":
    unittest.main()
