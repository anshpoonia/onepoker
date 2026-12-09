"""Sovereign engine: map generation, movement, combat, economy, diplomacy, turn slots, fog and AI fuzzing."""
import json
import random
import unittest

from games.sovereign import ai
from games.sovereign.engine import WILD, Game, SovError, _key
from games.sovereign.hexmap import MapError, check_size, generate, hexes
from games.sovereign.rules import (CROWN_HOLD, LAND, MAP_SIZES, PERKS, TECH_BASE, TECHS, TRIBE_IDS, TRIBES, UNITS,
                                   trainable_for)


def world(rows, players=("a", "b"), rel="war", tribes=None):
    """A hand-made map: one character per tile (g f h m w o), rows of equal length."""
    g = Game()
    g.h = len(rows)
    g.w = len(rows[0])
    g.terrain = list("".join(rows))
    g._reindex()
    tribes = tribes or ["frostfang"] * len(players)
    for pid, tribe in zip(players, tribes):
        g.add_player(pid, pid.upper(), tribe)
        g.players[pid]["techs"] = []
    for a in players:
        for b in players:
            if a < b:
                g.rel[_key(a, b)] = rel
    g.settings = {"victory": 0, "rounds": 60, "teams": 0, "humans": 0}
    g.round_no = 1
    g.slots = [[players[0]], list(players[1:])] if rel == "war" else [list(players)]
    g.slot_i = 0
    g._rng = random.Random(1)
    return g


def unit(g, owner, kind, tile, **kw):
    u = g._spawn(owner, kind, tile, fresh=False)
    u.update(kw)
    u["mp"] = g.max_mp(u)
    return u


OPEN = ["ggggggg"] * 7


class Hexes(unittest.TestCase):
    def test_neighbours_are_symmetric_and_distance_one(self):
        hx = hexes(9, 7)
        for i in range(hx.n):
            for j in hx.nb[i]:
                self.assertIn(i, hx.nb[j])
                self.assertEqual(hx.dist(i, j), 1)
            self.assertLessEqual(len(hx.nb[i]), 6)
        self.assertEqual(len(hx.nb[3 * 9 + 4]), 6)

    def test_within_and_rings(self):
        hx = hexes(11, 11)
        mid = 5 * 11 + 5
        self.assertEqual(len(hx.within(mid, 1)), 7)
        self.assertEqual(len(hx.within(mid, 2)), 19)
        self.assertEqual(len(hx.ring(mid, 2)), 12)
        for t in hx.within(mid, 3):
            self.assertLessEqual(hx.dist(mid, t), 3)


class MapGen(unittest.TestCase):
    def test_every_size_and_world_type(self):
        for size in range(1, 7):
            for mt in range(4):
                n = {1: 3, 2: 4, 3: 6, 4: 8, 5: 8, 6: 8}[size]
                tribes = list(TRIBE_IDS[:n])
                m = generate(random.Random(size * 7 + mt), tribes=tribes, size=size, map_type=mt, crown=mt == 1)
                w, h = MAP_SIZES[size]
                self.assertEqual((m["w"], m["h"]), (w, h))
                self.assertEqual(len(m["terrain"]), w * h)
                hx = hexes(w, h)
                caps = [c["tile"] for c in m["cities"] if c["seat"] is not None]
                self.assertEqual(len(caps), n)
                for a in caps:
                    self.assertIn(m["terrain"][a], LAND)
                    for b in caps:
                        if a != b:
                            self.assertGreaterEqual(hx.dist(a, b), 3)
                    food = sum(1 for t in hx.nb[a] if t in m["res"])
                    self.assertGreaterEqual(food, 2, "every capital gets food next door")
                tiles = [c["tile"] for c in m["cities"]] + m["ruins"] + list(m["lairs"])
                self.assertEqual(len(tiles), len(set(tiles)))
                if mt == 1:
                    self.assertIsNotNone(m["crown"])

    def test_same_seed_same_world(self):
        a = generate(random.Random(9), tribes=["ironpeak", "tidekin"], size=2, map_type=2)
        b = generate(random.Random(9), tribes=["ironpeak", "tidekin"], size=2, map_type=2)
        self.assertEqual(a, b)

    def test_too_many_tribes_for_a_tiny_map(self):
        with self.assertRaises(MapError):
            check_size(1, 5)
        with self.assertRaises(SovError):
            Game.start([{"id": f"p{i}", "name": "x", "tribe": "ironpeak", "ai": True} for i in range(5)], size=1)

    def test_tribe_homelands(self):
        for tribe in ("tidekin", "greenwardens"):
            m = generate(random.Random(3), tribes=[tribe, "ironpeak"], size=2, map_type=1)
            hx = hexes(m["w"], m["h"])
            cap = next(c["tile"] for c in m["cities"] if c["seat"] == 0)
            near = hx.within(cap, 3)
            if tribe == "tidekin":
                self.assertTrue(any(m["terrain"][t] in "wo" for t in hx.nb[cap]))
            else:
                self.assertGreater(sum(1 for t in near if m["terrain"][t] == "f"), 5)


class Setup(unittest.TestCase):
    def ents(self, n, **kw):
        return [{"id": f"p{i}", "name": f"P{i}", "tribe": TRIBE_IDS[i], "ai": True, **kw} for i in range(n)]

    def test_start(self):
        g = Game.start(self.ents(3), rng=random.Random(2))
        self.assertEqual(g.round_no, 1)
        for pid in g.order:
            self.assertEqual(len(g.my_cities(pid)), 1)
            self.assertGreaterEqual(len(g.my_units(pid)), 1)
            self.assertIn(TRIBES[g.players[pid]["tribe"]]["tech"], g.players[pid]["techs"])
        self.assertEqual(len(g.slots), 1, "everyone starts at peace and moves together")

    def test_war_start_is_sequential(self):
        g = Game.start(self.ents(4), rng=random.Random(2), peace_start=False)
        self.assertEqual([len(s) for s in g.slots], [1, 1, 1, 1])

    def test_teams_share_a_slot_and_are_allies(self):
        ents = self.ents(4)
        for i, e in enumerate(ents):
            e["team"] = 1 + i % 2
        g = Game.start(ents, rng=random.Random(2), peace_start=False, teams=2)
        self.assertEqual(sorted(len(s) for s in g.slots), [2, 2])
        for slot in g.slots:
            a, b = slot
            self.assertEqual(g.relation(a, b), "ally")
            self.assertEqual(g.players[a]["team"], g.players[b]["team"])

    def test_need_two_tribes(self):
        with self.assertRaises(SovError):
            Game.start(self.ents(1))


class Movement(unittest.TestCase):
    def test_costs_and_roads(self):
        g = world(["gggffgg"] * 3, rel="peace")
        u = unit(g, "a", "warrior", 7)  # row 1, col 0
        r = g.reach(u)
        self.assertIn(9, r)  # two open steps
        self.assertNotIn(10, r)  # forest costs 2 moves
        g.road_set |= {7, 8, 9, 10, 11}
        g.roads = sorted(g.road_set)
        self.assertIn(11, g.reach(u), "roads halve the cost")

    def test_full_moves_can_always_step_once(self):
        g = world(["gm", "gg"], rel="peace")
        g.players["a"]["techs"] = ["climbing"]
        u = unit(g, "a", "catapult", 0)
        self.assertIn(1, g.reach(u), "a fresh unit can always take one step, even onto a mountain")

    def test_mountains_need_climbing(self):
        g = world(["gmg"] * 3, rel="peace")
        u = unit(g, "a", "warrior", 0)
        self.assertNotIn(1, g.reach(u))
        g.players["a"]["techs"].append("climbing")
        self.assertIn(1, g.reach(u))

    def test_zone_of_control_stops_movement(self):
        g = world(OPEN)
        u = unit(g, "a", "rider", 3 * 7 + 0)
        unit(g, "b", "warrior", 3 * 7 + 3)
        r = g.reach(u)
        self.assertIn(3 * 7 + 2, r)
        self.assertEqual(r[3 * 7 + 2][0], 0, "next to an enemy: no moves left")
        self.assertNotIn(3 * 7 + 4, r, "can't slip past")
        scout = unit(g, "a", "scout", 6 * 7 + 2)
        self.assertTrue(any(left > 0 for t, (left, _) in g.reach(scout).items() if g.hx.dist(t, 3 * 7 + 3) == 1),
                        "scouts slip past zones of control")

    def test_peace_closes_borders(self):
        g = world(OPEN, rel="peace")
        g.add_city(3 * 7 + 4, "b", capital=True)
        u = unit(g, "a", "warrior", 3 * 7 + 1)
        r = g.reach(u)
        self.assertNotIn(3 * 7 + 3, r)
        with self.assertRaises(SovError):
            g.move("a", u["id"], 3 * 7 + 3)
        g.rel[_key("a", "b")] = "war"
        g._vis = {}
        self.assertIn(3 * 7 + 3, g.reach(u))

    def test_embarking_needs_sailing_and_ends_the_move(self):
        g = world(["ggwwg"] * 3, rel="peace")
        u = unit(g, "a", "warrior", 1)
        self.assertNotIn(2, g.reach(u))
        g.players["a"]["techs"].append("sailing")
        r = g.reach(u)
        self.assertIn(2, r)
        self.assertEqual(r[2][0], 0)
        g.move("a", u["id"], 2)
        self.assertTrue(u["emb"])
        self.assertEqual(u["mp"], 0)

    def test_ships_stay_at_sea(self):
        g = world(["gwwwg"] * 3, rel="peace")
        g.players["a"]["techs"].append("sailing")
        s = unit(g, "a", "galley", 1)
        r = g.reach(s)
        self.assertNotIn(0, r)
        self.assertNotIn(4, r)
        self.assertIn(3, r)

    def test_move_validation(self):
        g = world(OPEN)
        u = unit(g, "a", "warrior", 0)
        with self.assertRaises(SovError):
            g.move("a", u["id"], 40)
        with self.assertRaises(SovError):
            g.move("b", u["id"], 1)
        with self.assertRaises(SovError):
            g.move("a", u["id"], "1")
        g.move("a", u["id"], 1)
        self.assertEqual(u["tile"], 1)
        self.assertTrue(u["moved"])


class Combat(unittest.TestCase):
    def setUp(self):
        self.g = world(OPEN)

    def test_even_fight_numbers(self):
        g = self.g
        a = unit(g, "a", "warrior", 3 * 7 + 2)
        d = unit(g, "b", "warrior", 3 * 7 + 3)
        pv = g.preview(a, d)
        self.assertEqual((pv["dmg"], pv["ret"], pv["kill"]), (5, 3, False))
        g.attack("a", a["id"], d["tile"])
        self.assertEqual(d["hp"], 5)
        self.assertEqual(a["hp"], 7)
        self.assertEqual(a["mp"], 0)
        with self.assertRaises(SovError):
            g.attack("a", a["id"], d["tile"])

    def test_dug_in_defenders_are_tougher(self):
        g = self.g
        a = unit(g, "a", "warrior", 3 * 7 + 2)
        d = unit(g, "b", "warrior", 3 * 7 + 3, fort=True)
        pv = g.preview(a, d)
        self.assertEqual((pv["dmg"], pv["ret"]), (4, 4))

    def test_flanking(self):
        g = self.g
        d = unit(g, "b", "warrior", 3 * 7 + 3)
        a = unit(g, "a", "warrior", 3 * 7 + 2)
        base = g.preview(a, d)["dmg"]
        others = [t for t in g.hx.nb[d["tile"]] if t != a["tile"]][:2]
        for t in others:
            unit(g, "a", "warrior", t)
        self.assertGreater(g.preview(a, d)["dmg"], base)

    def test_kill_and_advance(self):
        g = self.g
        a = unit(g, "a", "swordsman", 3 * 7 + 2)
        d = unit(g, "b", "warrior", 3 * 7 + 3, hp=3)
        g.attack("a", a["id"], d["tile"])
        self.assertNotIn(d["id"], g.units)
        self.assertEqual(a["tile"], 3 * 7 + 3)
        self.assertEqual(a["kills"], 1)

    def test_ranged_attacks_draw_no_counter_from_afar(self):
        g = self.g
        a = unit(g, "a", "archer", 3 * 7 + 1)
        d = unit(g, "b", "warrior", 3 * 7 + 3)
        pv = g.preview(a, d)
        self.assertEqual(pv["ret"], 0)
        g.attack("a", a["id"], d["tile"])
        self.assertEqual(a["hp"], 10)
        self.assertEqual(a["tile"], 3 * 7 + 1, "archers don't advance")

    def test_brace_and_charge(self):
        g = self.g
        spear = unit(g, "b", "spearman", 3 * 7 + 3)
        rider = unit(g, "a", "rider", 3 * 7 + 2)
        sword = unit(g, "a", "warrior", 2 * 7 + 3)
        self.assertLess(g.preview(rider, spear)["dmg"], g.preview(sword, spear)["dmg"])
        k = unit(g, "a", "knight", 4 * 7 + 3)
        calm = g.preview(k, spear)["dmg"]
        k["steps"] = 2
        self.assertGreater(g.preview(k, spear)["dmg"], calm)

    def test_cities_and_walls_protect(self):
        g = self.g
        g.add_city(3 * 7 + 3, "b", capital=True)
        d = unit(g, "b", "warrior", 3 * 7 + 3)
        a = unit(g, "a", "warrior", 3 * 7 + 2)
        open_dmg = 5
        in_city = g.preview(a, d)["dmg"]
        g.cities[g.city_at[3 * 7 + 3]]["walls"] = True
        walled = g.preview(a, d)["dmg"]
        self.assertLess(in_city, open_dmg)
        self.assertLess(walled, in_city)
        cat = unit(g, "a", "catapult", 3 * 7 + 0)
        self.assertGreater(g.preview(cat, d)["dmg"], walled, "catapults crack walls")

    def test_catapults_set_up_before_firing(self):
        g = self.g
        cat = unit(g, "a", "catapult", 3 * 7 + 0)
        unit(g, "b", "warrior", 3 * 7 + 3)
        self.assertTrue(g.targets(cat))
        g.move("a", cat["id"], 2 * 7 + 0)
        self.assertFalse(g.targets(cat))

    def test_cant_attack_friends_or_at_peace(self):
        g = world(OPEN, rel="peace")
        a = unit(g, "a", "warrior", 3 * 7 + 2)
        unit(g, "b", "warrior", 3 * 7 + 3)
        self.assertEqual(g.targets(a), {})

    def test_promotion_after_three_kills(self):
        g = self.g
        a = unit(g, "a", "warrior", 0, kills=3)
        self.assertTrue(g.can_promote(a))
        g.promote("a", a["id"], "fierce")
        self.assertEqual(g.stat(a, "atk"), 3)
        self.assertFalse(g.can_promote(a))
        with self.assertRaises(SovError):
            g.promote("a", a["id"], "hardened")

    def test_beasts_bite_back_and_pay_out(self):
        g = self.g
        g.lairs[3 * 7 + 3] = "wolf"
        wolf = unit(g, WILD, "wolf", 3 * 7 + 3)
        a = unit(g, "a", "swordsman", 3 * 7 + 2)
        gold = g.players["a"]["gold"]
        g.attack("a", a["id"], wolf["tile"])
        if wolf["id"] not in g.units:
            self.assertEqual(g.players["a"]["gold"], gold + 8)
            self.assertNotIn(3 * 7 + 3, g.lairs)
        a2 = unit(g, "b", "warrior", 0)
        w2 = unit(g, WILD, "bear", 1)
        g._end_round(random.Random(1))
        self.assertLess(a2["hp"], 10, "beasts attack whatever stands next to them")
        self.assertIn(w2["id"], g.units)


class Cities(unittest.TestCase):
    def test_neutral_village_captured_on_the_spot(self):
        g = world(OPEN, rel="peace")
        g.add_city(3 * 7 + 3, None, name="Fen")
        u = unit(g, "a", "warrior", 3 * 7 + 2)
        g.move("a", u["id"], 3 * 7 + 3)
        g.capture("a", u["id"])
        c = g.cities[g.city_at[3 * 7 + 3]]
        self.assertEqual(c["owner"], "a")
        self.assertEqual(g.terr[3 * 7 + 4], c["id"])
        self.assertTrue(c["capital"], "first city becomes the capital")

    def test_scouts_cant_capture(self):
        g = world(OPEN, rel="peace")
        g.add_city(3 * 7 + 3, None)
        s = unit(g, "a", "scout", 3 * 7 + 3)
        with self.assertRaises(SovError):
            g.capture("a", s["id"])

    def test_enemy_city_needs_a_turn_of_occupation(self):
        g = world(OPEN)
        g.add_city(0, "a", capital=True)
        g.add_city(3 * 7 + 3, "b", capital=True)
        g.add_city(6 * 7 + 6, "b")
        u = unit(g, "a", "warrior", 3 * 7 + 2)
        g.move("a", u["id"], 3 * 7 + 3)
        with self.assertRaises(SovError):
            g.capture("a", u["id"])
        g._begin_turn("a")
        g.capture("a", u["id"])
        self.assertEqual(g.cities[g.city_at[3 * 7 + 3]]["owner"], "a")
        self.assertEqual(g.players["b"]["capital"], g.city_at[6 * 7 + 6], "the capital moves")

    def test_losing_the_last_city_ends_the_tribe(self):
        g = world(OPEN)
        g.add_city(0, "a", capital=True)
        g.add_city(3 * 7 + 3, "b", capital=True)
        unit(g, "b", "warrior", 6 * 7 + 6)
        u = unit(g, "a", "warrior", 3 * 7 + 3)
        g.capture_block(u, g.cities[g.city_at[3 * 7 + 3]])
        g.capture("a", u["id"])
        self.assertFalse(g.players["b"]["alive"])
        self.assertFalse(g.my_units("b"))
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, ["a"])

    def test_growth_and_rewards(self):
        g = world(OPEN, rel="peace")
        c = g.add_city(3 * 7 + 3, "a", capital=True)
        g._grow(c, 2)
        self.assertEqual((c["level"], c["pop"], c["pending"]), (2, 0, [2]))
        with self.assertRaises(SovError):
            g.choose("a", c["id"], "walls")
        g.choose("a", c["id"], "workshop")
        self.assertEqual(c["bonus"], 1)
        g._grow(c, 3)
        g.choose("a", c["id"], "walls")
        self.assertTrue(c["walls"])
        g._grow(c, 4)
        g.choose("a", c["id"], "borders")
        self.assertEqual(c["radius"], 2)
        self.assertEqual(sum(1 for cid in g.terr.values() if cid == c["id"]), 19)

    def test_auto_reward_at_end_of_turn(self):
        g = world(OPEN, rel="peace")
        c = g.add_city(3 * 7 + 3, "a", capital=True)
        g._grow(c, 2)
        g.end_turn("a")
        self.assertEqual(c["pending"], [])
        self.assertEqual(len(c["perks"]), 1)

    def test_training_rules(self):
        g = world(OPEN, rel="peace")
        c = g.add_city(3 * 7 + 3, "a", capital=True)
        g.players["a"]["gold"] = 50
        g.train("a", c["id"], "warrior")
        u = g.units[g.at[c["tile"]]]
        self.assertTrue(u["fresh"])
        self.assertFalse(g.can_move(u))
        with self.assertRaises(SovError):
            g.train("a", c["id"], "warrior")
        self.assertIn("Needs", g.train_block("a", c, "archer") or "")
        self.assertEqual(g.army_cap("a"), 2)

    def test_unique_units_replace_the_base_unit(self):
        self.assertIn("ranger", trainable_for("greenwardens"))
        self.assertNotIn("archer", trainable_for("greenwardens"))
        self.assertIn("sellsword", trainable_for("goldmarch"))
        g = world(OPEN, rel="peace", tribes=["goldmarch", "ironpeak"])
        c = g.add_city(3 * 7 + 3, "a", capital=True)
        g.players["a"]["gold"] = 20
        g.train("a", c["id"], "sellsword")  # needs no tech


class Economy(unittest.TestCase):
    def test_income(self):
        g = world(OPEN, rel="peace")
        c = g.add_city(3 * 7 + 3, "a", capital=True)
        self.assertEqual(g.income("a"), 1 + 2)
        g.players["a"]["techs"].append("writing")
        self.assertEqual(g.income("a"), 4)
        c["bonus"] = 2
        self.assertEqual(g.income("a"), 6)
        g.imp[3 * 7 + 4] = "mine"
        self.assertEqual(g.income("a"), 7)

    def test_besieged_city_pays_nothing(self):
        g = world(OPEN)
        g.add_city(0, "a", capital=True)
        c = g.add_city(3 * 7 + 3, "a")
        unit(g, "b", "warrior", 3 * 7 + 3)
        self.assertTrue(g.besieged(c))
        self.assertEqual(g.income("a"), 3)

    def test_tech_costs_and_discounts(self):
        g = world(OPEN, rel="peace")
        g.add_city(0, "a", capital=True)
        self.assertEqual(g.tech_cost("a", "riding"), TECH_BASE[1])
        g.add_city(6 * 7 + 6, "a")
        self.assertEqual(g.tech_cost("a", "riding"), TECH_BASE[1] + 1)
        self.assertEqual(g.tech_cost("a", "roads"), TECH_BASE[2] + 2)
        g.players["b"]["techs"].append("riding")
        g.players["a"]["met"] = ["b"]
        self.assertLess(g.tech_cost("a", "riding"), TECH_BASE[1] + 1)
        with self.assertRaises(SovError):
            g.research("a", "roads")  # needs riding first

    def test_harvest_and_buildings(self):
        g = world(OPEN, rel="peace")
        c = g.add_city(3 * 7 + 3, "a", capital=True)
        g.players["a"]["gold"] = 100
        g.players["a"]["techs"] += ["foraging", "agriculture", "irrigation"]
        g.res[3 * 7 + 2] = "fruit"
        g.res[3 * 7 + 4] = "grain"
        g.build("a", 3 * 7 + 2, "gather")
        self.assertNotIn(3 * 7 + 2, g.res)
        self.assertEqual(c["level"], 1)
        self.assertEqual(c["pop"], 1)
        g.build("a", 3 * 7 + 4, "farm")
        self.assertEqual(g.imp[3 * 7 + 4], "farm")
        self.assertEqual(c["level"], 2)
        with self.assertRaises(SovError):
            g.build("a", 0, "gather")  # outside the borders
        mill = next(t for t in g.hx.nb[3 * 7 + 4] if g._open_tile(t) and g.terr.get(t) == c["id"])
        before = (c["level"], c["pop"])
        g.build("a", mill, "mill")
        self.assertNotEqual((c["level"], c["pop"]), before)
        other = next(t for t, cid in g.terr.items() if cid == c["id"] and g._open_tile(t)
                     and any(g.imp.get(n) == "farm" for n in g.hx.nb[t]))
        self.assertIn("already has", g.build_block("a", other, "mill") or "")

    def test_wonders_are_one_of_a_kind(self):
        g = world(OPEN, rel="peace")
        ca = g.add_city(1 * 7 + 1, "a", capital=True)
        cb = g.add_city(5 * 7 + 5, "b", capital=True)
        for p in ("a", "b"):
            g.players[p]["gold"] = 100
            g.players[p]["techs"] += ["banking"]
        spot_a = next(t for t, cid in g.terr.items() if cid == ca["id"] and g._open_tile(t))
        spot_b = next(t for t, cid in g.terr.items() if cid == cb["id"] and g._open_tile(t))
        g.build("a", spot_a, "w:bazaar")
        self.assertEqual(g._wonder_owner("bazaar"), "a")
        g.slots = [["a", "b"]]
        with self.assertRaises(SovError):
            g.build("b", spot_b, "w:bazaar")
        self.assertEqual(g.income_parts("a")["other"], 4)

    def test_feast(self):
        g = world(OPEN, rel="peace")
        c = g.add_city(3 * 7 + 3, "a", capital=True)
        g.players["a"]["gold"] = 30
        with self.assertRaises(SovError):
            g.feast("a", c["id"])
        g.players["a"]["techs"].append("festivals")
        g.feast("a", c["id"])
        self.assertEqual(c["pop"], 1)
        with self.assertRaises(SovError):
            g.feast("a", c["id"])

    def test_pillage(self):
        g = world(OPEN)
        g.add_city(3 * 7 + 3, "b", capital=True)
        g.imp[3 * 7 + 4] = "mine"
        u = unit(g, "a", "warrior", 3 * 7 + 4)
        g.pillage("a", u["id"])
        self.assertNotIn(3 * 7 + 4, g.imp)
        self.assertEqual(g.players["a"]["gold"], 5 + 4)  # frostfang pillage pays double


class Diplomacy(unittest.TestCase):
    def test_war_starts_next_round(self):
        g = world(OPEN, rel="peace")
        g.add_city(0, "a", capital=True)
        g.add_city(6 * 7 + 6, "b", capital=True)
        g.declare_war("a", "b")
        self.assertEqual(g.relation("a", "b"), "peace")
        with self.assertRaises(SovError):
            g.declare_war("a", "b")
        g._new_round(random.Random(1))
        self.assertEqual(g.relation("a", "b"), "war")
        self.assertEqual(len(g.slots), 2, "enemies no longer move together")

    def test_peace_and_truce(self):
        g = world(OPEN)
        g.add_city(0, "a", capital=True)
        g.add_city(6 * 7 + 6, "b", capital=True)
        g.players["b"]["ai"] = False
        g.propose("a", "b", "peace")
        o = g.offers[0]
        g.respond("b", o["id"], True)
        g._new_round(random.Random(1))
        self.assertEqual(g.relation("a", "b"), "peace")
        with self.assertRaises(SovError):
            g.declare_war("a", "b")
        self.assertEqual(len(g.slots), 1)

    def test_alliance_shares_sight_and_mutual_offer_accepts(self):
        g = world(["g" * 11] * 3, rel="peace")
        g.add_city(0, "a", capital=True)
        g.add_city(10, "b", capital=True)
        self.assertNotIn(10, g.sight_of("a"))
        g.propose("a", "b", "alliance")
        g.propose("b", "a", "alliance")  # crossing offers seal it
        g._new_round(random.Random(1))
        self.assertEqual(g.relation("a", "b"), "ally")
        self.assertIn(10, g.sight_of("a"))
        g.break_alliance("a", "b")
        g._new_round(random.Random(1))
        self.assertEqual(g.relation("a", "b"), "peace")

    def test_ai_answers_offers(self):
        g = world(OPEN)
        g.add_city(0, "a", capital=True)
        g.add_city(6 * 7 + 6, "b", capital=True)
        g.players["b"]["ai"] = True
        for k in range(4):
            unit(g, "a", "swordsman", 1 + k)
        g.propose("a", "b", "peace")
        self.assertEqual(g.offers, [], "the AI answers at once")
        self.assertTrue(any(ch["to"] == "peace" for ch in g.pending), "a much weaker AI takes peace")


class Victory(unittest.TestCase):
    def test_crown(self):
        g = world(OPEN)
        g.settings["victory"] = 1
        g.add_city(0, "a", capital=True)
        g.add_city(6 * 7 + 6, "b", capital=True)
        crown = g.add_city(3 * 7 + 3, None, name="The Crown", level=3, crown=True)
        g.crown = crown["id"]
        u = unit(g, "a", "warrior", 3 * 7 + 3)
        g.capture("a", u["id"])
        self.assertEqual(g.crown_holder, "a")
        for _ in range(CROWN_HOLD):
            self.assertEqual(g.phase, "play")
            g._new_round(random.Random(1))
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, ["a"])

    def test_score_limit(self):
        g = world(OPEN, rel="peace")
        g.settings.update(victory=2, rounds=3)
        g.add_city(0, "a", capital=True)
        c = g.add_city(6 * 7 + 6, "b", capital=True)
        c["level"] = 4
        for _ in range(3):
            g._new_round(random.Random(1))
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, ["b"])

    def test_last_human_falling_ends_the_game(self):
        g = Game.start([{"id": "hum", "name": "Me", "tribe": "ironpeak"},
                        {"id": "ai1", "name": "Bot", "tribe": "tidekin", "ai": True}], rng=random.Random(4))
        for c in g.my_cities("hum"):
            c["owner"] = "ai1"
        g._check_alive("hum")
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, ["ai1"])


class FogAndViews(unittest.TestCase):
    def test_views_hide_what_you_cant_see(self):
        g = Game.start([{"id": "aa", "name": "A", "tribe": "ironpeak"}, {"id": "bb", "name": "B", "tribe": "tidekin"},
                        {"id": "cc", "name": "C", "tribe": "goldmarch", "ai": True}], rng=random.Random(11), size=3)
        v = g.view("aa")
        seen = g.sight_of("aa")
        ex = g.players["aa"]["explored"]
        for u in v["units"]:
            self.assertIn(u["t"], seen)
            if u["o"] != g.players["aa"]["seat"]:
                self.assertNotIn("mp", u)
                self.assertNotIn("kills", u)
        for i, ch in enumerate(v["terrain"]):
            self.assertEqual(ch != " ", ex[i] == "1")
        for t in v["res"]:
            self.assertEqual(ex[int(t)], "1")
        for c in v["cities"]:
            if c["o"] != g.players["aa"]["seat"]:
                self.assertNotIn("pop", c)
        self.assertIn("mine", v)
        self.assertTrue(all("gold" not in row for row in v["players"]), "nobody sees anyone else's gold")
        bv = g.view("bb")
        self.assertNotEqual(v["mine"], bv["mine"])
        spectator = g.view("someone-else")
        self.assertNotIn(" ", spectator["terrain"])
        self.assertNotIn("mine", spectator)

    def test_unit_actions_listed_only_on_your_turn(self):
        g = Game.start([{"id": "aa", "name": "A", "tribe": "ironpeak"}, {"id": "bb", "name": "B", "tribe": "tidekin"}],
                       rng=random.Random(5), peace_start=False)
        first, second = g.slots[0][0], g.slots[1][0]
        self.assertTrue(g.view(first)["mine"]["can"])
        self.assertFalse(g.view(second)["mine"]["can"])
        self.assertIsNotNone(g.legal_for(first))
        self.assertIsNone(g.legal_for(second))


class Persistence(unittest.TestCase):
    def test_round_trip(self):
        g = Game.start([{"id": f"p{i}", "name": f"P{i}", "tribe": TRIBE_IDS[i], "ai": True} for i in range(4)],
                       rng=random.Random(3), victory=1)
        for _ in range(30):
            g.maybe_advance(random.Random(1))
        data = json.loads(json.dumps(g.to_dict()))
        g2 = Game.from_dict(data)
        self.assertEqual(json.loads(json.dumps(g2.to_dict())), data)
        self.assertEqual(g2.view("p0"), g.view("p0"))
        data["version"] = "old"
        with self.assertRaises(SovError):
            Game.from_dict(data)

    def test_leaving_player_hands_over_to_the_ai(self):
        g = Game.start([{"id": "aa", "name": "A", "tribe": "ironpeak"}, {"id": "bb", "name": "B", "tribe": "tidekin"}],
                       rng=random.Random(5))
        self.assertTrue(g.remove("aa", random.Random(1)))
        self.assertTrue(g.players["aa"]["ai"])
        self.assertTrue(g.players["aa"]["done"], "the AI finished their turn")
        self.assertFalse(g.remove("aa"))


class Fuzz(unittest.TestCase):
    """Whole games played by AI tribes, checking the rules hold every step."""

    def check(self, g):
        tiles = [u["tile"] for u in g.units.values()]
        self.assertEqual(len(tiles), len(set(tiles)))
        for uid, u in g.units.items():
            self.assertEqual(g.at[u["tile"]], uid)
            self.assertGreater(u["hp"], 0)
            self.assertLessEqual(u["hp"], u["mhp"])
            naval = "naval" in UNITS[u["type"]]["ab"]
            land = g.terrain[u["tile"]] in LAND
            if naval:
                self.assertTrue(not land or u["tile"] in g.city_at)
            elif u["owner"] != WILD:
                self.assertEqual(u["emb"], not land)
        for p in g.players.values():
            self.assertGreaterEqual(p["gold"], 0)
            if not p["alive"]:
                self.assertFalse(g.my_cities(p["id"]))
        for t, cid in g.terr.items():
            self.assertIn(cid, g.cities)
        for c in g.cities.values():
            self.assertEqual(g.city_at[c["tile"]], c["id"])
            if c["owner"]:
                self.assertTrue(g.players[c["owner"]]["alive"])

    def run_game(self, seed, n, **kw):
        rng = random.Random(seed)
        tribes = list(TRIBE_IDS)
        rng.shuffle(tribes)
        ents = [{"id": f"p{i}", "name": f"P{i}", "tribe": tribes[i], "ai": True, "level": i % 3,
                 "team": 1 + i % 2 if kw.get("teams") else None} for i in range(n)]
        g = Game.start(ents, rng=rng, **kw)
        for _ in range(400):
            if g.phase != "play" or g.round_no > 45:
                break
            g.maybe_advance(rng)
            self.check(g)
            for pid in g.order:
                json.dumps(g.view(pid))
        return g

    def test_ai_games(self):
        configs = [
            dict(n=2, size=1, map_type=0),
            dict(n=3, size=2, map_type=2, peace_start=False),
            dict(n=4, size=0, map_type=1, victory=1),
            dict(n=4, size=3, map_type=3, teams=2, peace_start=False),
            dict(n=5, size=0, map_type=0, victory=2, rounds=20),
        ]
        for seed, cfg in enumerate(configs):
            n = cfg.pop("n")
            with self.subTest(seed=seed, **cfg):
                g = self.run_game(seed, n, **cfg)
                self.assertGreater(g.round_no, 1)

    def test_every_tech_and_perk_is_reachable(self):
        for tech, t in TECHS.items():
            self.assertTrue(t["req"] is None or t["req"] in TECHS)
        for level, opts in PERKS.items():
            for k in opts:
                self.assertIn(k, ai.PERKS[level])


if __name__ == "__main__":
    unittest.main()
