"""Sovereign save files: an exact round trip, and nothing hostile gets through."""
import base64
import copy
import json
import random
import unittest
import zlib

from games.sovereign.engine import Game, SovError
from games.sovereign.saves import MAX_ENCODED, check_save, decode_upload, filename, fingerprint, make_save, resume_game
from tests.test_sovereign_engine import deal, harvest


def later(turns=5, n=3, seed=1, rounds=12):
    g = deal(n, seed, rounds, ai_seats=range(1, n))
    for _ in range(turns):
        g.resolve(random.Random(seed))
    return g


def resign(doc):
    doc["check"] = fingerprint(doc["game"])
    return doc


class RoundTrip(unittest.TestCase):
    def test_nothing_is_lost(self):
        for turns in (0, 2, 8, 14):
            g = later(turns, n=2 + turns % 5)
            doc = json.loads(json.dumps(make_save("ABCD", g)))
            info = check_save(doc)
            self.assertEqual((info["round"], info["rounds"], info["room"]), (g.round_no, 12, "ABCD"))
            h = resume_game(doc, {0: "new"}, {"new": "Newname"})
            self.assertEqual((h.worlds, h.turned, h.burned, h.history, h.mandates), (g.worlds, g.turned, g.burned, g.history, g.mandates))
            self.assertEqual([x["ambition"] for x in h.houses], [x["ambition"] for x in g.houses])
            self.assertEqual((h.houses[0]["pid"], h.houses[0]["name"], h.houses[0]["ai"]), ("new", "Newname", False))
            self.assertTrue(all(x["ai"] for x in h.houses[1:]))
            while h.phase != "over":
                h.resolve(random.Random(3))
        self.assertEqual(filename(doc), "sovereign-ABCD-round8.json")

    def test_locked_plans_stay_secret(self):
        g = later(0)
        g.lock("p0", [harvest(g.held(0)[0]["id"])])
        doc = make_save("ABCD", g)
        self.assertEqual(doc["game"]["plans"], {})
        self.assertIn("0", g.plans, "and the game itself is untouched")

    def test_saving_while_a_round_plays_out(self):
        g = later(3)
        self.assertEqual(g.phase, "reveal")
        doc = make_save("ABCD", g)
        self.assertEqual((doc["game"]["phase"], doc["game"]["round_no"], doc["game"]["report"]), ("plan", g.round_no + 1, None))
        self.assertEqual(g.phase, "reveal")
        check_save(doc)

    def test_nothing_left_to_save_at_the_very_end(self):
        g = later(15, rounds=8)
        self.assertTrue(g.report["final"])
        with self.assertRaises(SovError):
            make_save("ABCD", g)


class Tampering(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(json.dumps(make_save("ABCD", later(4))))
        check_save(self.doc)

    def test_edits_are_noticed(self):
        self.doc["game"]["houses"][0]["radiance"] += 50
        with self.assertRaises(SovError):
            check_save(self.doc)

    def test_wrong_files(self):
        for doc in (None, [], 5, "x", {}, {"format": "felt-sovereign-save"}, {**self.doc, "version": 1}, {**self.doc, "engine": "old"},
                    {**self.doc, "game": None}, {**self.doc, "game": []}):
            with self.assertRaises(SovError):
                check_save(doc)

    def test_recomputed_fingerprints_do_not_help(self):
        bomb = "<img src=x onerror=alert(1)>"
        edits = [
            lambda g: g.update(rounds=10), lambda g: g.update(rounds="12"), lambda g: g.update(spokes=0), lambda g: g.update(spokes=13),
            lambda g: g.update(phase="over"), lambda g: g.update(phase="reveal"), lambda g: g.update(report={"harvest": [[0, 0, bomb, 1]]}),
            lambda g: g.update(plans={"0": []}), lambda g: g.update(winners=[0]), lambda g: g.update(turned=[0]), lambda g: g.update(turned=[0.5] * 5),
            lambda g: g.update(burned=5), lambda g: g.update(burned=-1), lambda g: g.update(round_no=0), lambda g: g.update(round_no=99),
            lambda g: g.update(mandates=["warlord", bomb]), lambda g: g.update(history=[[bomb] * 3]), lambda g: g.update(offers=[{}]),
            lambda g: g.update(offers=[{"id": 1, "from": 0, "to": 1, "give": {bomb: 1}, "get": {"ore": 1}}]),
            lambda g: g.update(houses=[]), lambda g: g.update(houses=g["houses"][:1]), lambda g: g.update(worlds=[]), lambda g: g.pop("history"),
            lambda g: g["worlds"][0].update(kind=bomb), lambda g: g["worlds"][0].update(name=bomb), lambda g: g["worlds"][0].update(orbit=9),
            lambda g: g["worlds"][0].update(mark="1"), lambda g: g["worlds"][0].update(owner=7), lambda g: g["worlds"][0].update(ships=-1),
            lambda g: g["worlds"][0].update(ships=True), lambda g: g["worlds"][0].update(structure=bomb), lambda g: g["worlds"][3].update(id=0),
            lambda g: g["houses"][0].update(house=bomb), lambda g: g["houses"][0].update(ambition=bomb), lambda g: g["houses"][0].update(name=""),
            lambda g: g["houses"][0].update(name="x" * 99), lambda g: g["houses"][0].update(pid=bomb), lambda g: g["houses"][1].update(pid=g["houses"][0]["pid"]),
            lambda g: g["houses"][0].update(level=9), lambda g: g["houses"][0].update(stock={"ore": 1}), lambda g: g["houses"][0]["stock"].update(ore=10 ** 9),
            lambda g: g["houses"][0]["charge"].update(sail=9), lambda g: g["houses"][0]["tally"].update(turns=bomb), lambda g: g["houses"][0].update(bonus=[[bomb, 1, 1]]),
            lambda g: g["houses"][0].update(last=[bomb]), lambda g: g["houses"][0].update(radiance=None), lambda g: g.update(version="x"),
        ]
        for i, edit in enumerate(edits):
            doc = copy.deepcopy(self.doc)
            edit(doc["game"])
            with self.subTest(edit=i), self.assertRaises(SovError):
                check_save(resign(doc))

    def test_random_damage_never_crashes_anything(self):
        rng = random.Random(4)
        junk = [None, True, -1, 10 ** 12, 1.5, "", "x", [], {}, [None], {"a": 1}]
        for _ in range(400):
            doc = copy.deepcopy(self.doc)
            spot = doc["game"]
            for _ in range(rng.randrange(1, 4)):
                keys = list(spot) if isinstance(spot, dict) else list(range(len(spot))) if isinstance(spot, list) else []
                if not keys:
                    break
                k = rng.choice(keys)
                if isinstance(spot[k], (dict, list)) and spot[k] and rng.random() < 0.8:
                    spot = spot[k]
                else:
                    spot[k] = rng.choice(junk)
                    break
            try:
                check_save(resign(doc))
            except SovError:
                continue
            g = resume_game(doc, {0: "me"}, {"me": "Me"})  # whatever is accepted must be playable to the end
            while g.phase != "over":
                g.resolve(rng)


class Uploads(unittest.TestCase):
    def test_limits(self):
        z = zlib.compressobj(9, zlib.DEFLATED, 31)
        bomb = z.compress(b" " * 30_000_000) + z.flush()
        for parts, gz in [(["A" * (MAX_ENCODED + 4)], False), ([base64.b64encode(bomb).decode()], True), (["AAA"], False), (["AAAA"], True),
                          ([base64.b64encode(b"\xff\xfe").decode()], False), ([base64.b64encode(b"[" * 100_000).decode()], False)]:
            with self.assertRaises(SovError):
                decode_upload(parts, gz)

    def test_from_dict_refuses_other_versions(self):
        with self.assertRaises(SovError):
            Game.from_dict({"version": "sovereign-3"})


if __name__ == "__main__":
    unittest.main()
