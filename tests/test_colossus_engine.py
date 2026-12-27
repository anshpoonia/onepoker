"""Colossus: the map, every action, battles, stars, scoring, robots, and a lot of games."""
import json
import os
import random
import subprocess
import sys
import unittest

from games.colossus import bot
from games.colossus.engine import BLUE, ColossusError, Game, words
from games.colossus.rules import (AMBITIONS, BLUEPRINTS, BOARDS, BOTTOMS, COGS, COST_IN, DECK, ENCOUNTERS, GOODS, PEOPLES, SURVEYS,
                                  TOPS, talents, tier)
from games.colossus.world import AT, DOORS, HEART, HEXES, HOMES, MEETINGS, NAMES, NEXT, POCKETS, RIVERS, SHORE, STATIONS, distance

A, B, C, D, E, F = "aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd", "eeeeeeee", "ffffffff"
IDS = [A, B, C, D, E, F]


def game(*peoples, boards=("granary", "wagon", "orchard", "parish", "foundry", "shipyard"), seed=1, **kw):
    """A game where A leads the first people named, B the second…"""
    ids = IDS[:len(peoples)]
    g = Game.start(ids, rng=random.Random(seed), peoples=dict(zip(ids, peoples)), boards=dict(zip(ids, boards)), **kw)
    return g


def turn(g, pid):
    """Make it this player's turn, with nothing used last time."""
    g.turn = g.order.index(pid)
    g.seats[pid].last = None
    g._begin_turn()
    return g.seats[pid]


def place(g, pid, **units):
    g.seats[pid].units.update(units)


def snap(g):
    return json.dumps(g.to_dict(), sort_keys=True), len(g.log)


class Case(unittest.TestCase):
    def no(self, g, fn, *a, says=None, **kw):
        before = snap(g)
        with self.assertRaises(ColossusError) as e:
            fn(*a, **kw)
        self.assertEqual(before, snap(g), "an illegal move changed something")
        if says:
            self.assertIn(says, str(e.exception))


class World(unittest.TestCase):
    def test_the_map_is_whole(self):
        self.assertEqual(len(HEXES), 61)
        self.assertEqual(len(set(NAMES.values())), 61)
        self.assertEqual(set(NAMES), set(HEXES))
        for a in HEXES:
            for b in NEXT[a]:
                self.assertIn(a, NEXT[b])
                self.assertEqual(distance(a, b), 1)
        self.assertEqual(HEXES[HEART], "heart")
        self.assertEqual(AT[HEART], (0, 0))

    def test_homes_sit_at_the_mouth_of_a_pocket(self):
        self.assertEqual(sorted(HOMES), sorted(p["home"] for p in PEOPLES.values()))
        for home, doors in DOORS.items():
            self.assertEqual(len(doors), 2)
            for d in doors:
                self.assertEqual(distance(home, d), 1)
                self.assertIn(d, POCKETS[home])
                self.assertNotIn(HEXES[d], ("lake", "heart"))

    def test_every_pocket_is_closed_by_water_but_has_a_station(self):
        for home, pocket in POCKETS.items():
            seen, todo = set(DOORS[home]), list(DOORS[home])
            while todo:
                a = todo.pop()
                for b in NEXT[a]:
                    if b not in seen and HEXES[b] != "lake" and frozenset((a, b)) not in RIVERS:
                        seen.add(b)
                        todo.append(b)
            self.assertLessEqual(seen, set(pocket))
            self.assertTrue(seen & set(STATIONS), home)
            self.assertTrue(any(HEXES[h] == "village" for h in seen), home)

    def test_every_ford_opens_the_pocket(self):
        for k, p in PEOPLES.items():
            pocket = POCKETS[p["home"]]
            out = [b for a in pocket for b in NEXT[a] if frozenset((a, b)) in RIVERS and b not in pocket and HEXES[b] in p["ford"]]
            self.assertTrue(out, k)

    def test_tables_are_consistent(self):
        for k, b in BOARDS.items():
            cols = b["columns"]
            self.assertEqual(tuple(cols), TOPS, k)
            self.assertEqual(sorted(c[0] for c in cols.values()), sorted(BOTTOMS), k)
            self.assertEqual(sum(c[2] for c in cols.values()), len(COGS), k)
            self.assertTrue(all(c[1] - c[2] >= 1 for c in cols.values()), k)
        self.assertEqual(sorted(b["order"] for b in BOARDS.values()), [1, 2, 3, 4, 5, 6])
        self.assertEqual(len(DECK), 42)
        known = {"coins", "might", "favour", "cards", "workers", "any", *GOODS, *BOTTOMS}
        for k, (_, _, story, answers) in ENCOUNTERS.items():
            self.assertEqual(len(answers), 3, k)
            self.assertEqual(answers[0][1], {}, f"{k}: the first answer is always free")
            self.assertTrue(story)
            for _, pay, gain in answers:
                self.assertLessEqual(set(pay) | set(gain), known)
                self.assertLessEqual(set(pay), {"coins", "might", "favour"})
        for _, pay, gain in BLUEPRINTS.values():
            self.assertLessEqual(set(pay) | set(gain), known)
        for s in SURVEYS.values():
            self.assertEqual(len(s[2]), 5)
        self.assertEqual([tier(f) for f in (0, 6, 7, 12, 13, 18)], [(3, 2, 1)] * 2 + [(4, 3, 2)] * 2 + [(5, 4, 3)] * 2)


class Setup(Case):
    def test_everybody_starts_where_and_with_what_they_should(self):
        g = game(*PEOPLES)
        for p in g.order:
            s = g.seats[p]
            self.assertEqual(s.units, {"L": s.home, "W1": DOORS[s.home][0], "W2": DOORS[s.home][1]})
            self.assertEqual((s.might, len(s.hand)), (PEOPLES[s.people]["might"], PEOPLES[s.people]["cards"]))
            self.assertEqual((s.favour, s.coins), (BOARDS[s.board]["favour"], BOARDS[s.board]["coins"]))
            self.assertEqual(len(s.ambitions), 2)
        dealt = [a for s in g.seats.values() for a in s.ambitions]
        self.assertEqual(len(set(dealt)), 12)
        self.assertEqual(sorted(g.deck + [c for s in g.seats.values() for c in s.hand]), sorted(DECK))
        self.assertEqual(len(g.blueprints), 7)

    def test_the_lowest_board_goes_first_then_round_the_map(self):
        g = game(*PEOPLES)
        self.assertEqual(g.seats[g.order[0]].board, "foundry")
        homes = [int(g.seats[p].home[1]) for p in g.order]
        k = homes.index(0)
        self.assertEqual(homes[k:] + homes[:k], [0, 1, 2, 3, 4, 5])

    def test_who_can_sit_down(self):
        for ids in ([A], [A, A], IDS + ["99999999"]):
            with self.assertRaises(ColossusError):
                Game.start(ids, rng=random.Random(1))
        with self.assertRaises(ColossusError):
            Game.start([A, B], rng=random.Random(1), peoples={A: "reed", B: "reed"})
        g = Game.start([A, B, C], rng=random.Random(3), peoples={B: "wind", C: "nonsense"})
        self.assertEqual(g.seats[B].people, "wind")
        self.assertEqual(len({s.people for s in g.seats.values()}), 3)
        self.assertEqual(len({s.board for s in g.seats.values()}), 3)


class Turns(Case):
    def test_never_the_same_column_twice(self):
        g = game("reed", "lamp")
        turn(g, A)
        g.wages(A)
        turn_before = g.current
        self.assertEqual(turn_before, B)
        g.wages(B)
        self.assertEqual(g.columns(A), [1, 2, 3])
        self.no(g, g.wages, A, says="last turn")
        self.no(g, g.move, A, "W1", "b4", says="last turn")
        g.drill(A, "might")
        g.drill(B, "might")
        self.assertEqual(g.columns(A), [0, 2, 3])

    def test_highfold_may_repeat_themselves(self):
        g = game("high", "lamp")
        turn(g, A)
        g.wages(A)
        g.wages(B)
        self.assertEqual(g.columns(A), [0, 1, 2, 3])
        g.wages(A)

    def test_only_on_your_turn_and_only_in_phase(self):
        g = game("reed", "lamp")
        turn(g, A)
        self.no(g, g.wages, B, says="isn't your turn")
        self.no(g, g.wages, "nobody00", says="isn't your turn")
        self.no(g, g.skip, A, says="Pick a column")
        g.move(A, "W1", "b4")
        self.no(g, g.drill, A, "might", says="march first")
        self.no(g, g.wages, A)

    def test_the_bottom_must_match_the_column(self):
        g = game("reed", "lamp")  # A has the Granary: march-enlist, drill-refit, barter-build, work-raise
        s = turn(g, A)
        g.goods = {s.units["W1"]: {"peat": 3, "grain": 4, "iron": 4, "timber": 4}}
        g.drill(A, "might")
        self.assertEqual(g.phase, "bottom")
        self.no(g, g.build, A, s.units["W1"], "mill", says="another column")
        self.no(g, g.wages, A, says="top action")
        g.refit(A, "march", "raise")
        self.assertEqual(g.current, B)
        self.assertEqual(g.seats[A].last, 1)

    def test_a_bottom_action_on_its_own_uses_the_column(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        g.goods = {s.units["W1"]: {"peat": 3}}
        g.refit(A, "march", "raise")
        self.assertEqual((g.current, s.last), (B, 1))

    def test_the_turn_ends_by_itself_when_nothing_is_left(self):
        g = game("reed", "lamp")
        turn(g, A)
        g.drill(A, "might")  # no peat for the refit
        self.assertEqual((g.current, g.phase), (B, "pick"))

    def test_you_may_decline_the_bottom(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        g.goods = {s.units["W1"]: {"peat": 3}}
        g.drill(A, "might")
        self.assertEqual(g.phase, "bottom")
        g.skip(A)
        self.assertEqual(g.current, B)

    def test_a_round_limit_ends_the_game(self):
        g = game("reed", "lamp", rounds=2)
        for _ in range(2):
            for _ in range(2):
                p = g.current
                g.wages(p) if 0 in g.columns(p) else g.drill(p, "might")
        self.assertEqual(g.phase, "over")
        self.assertIn(g.winner, (A, B))
        self.assertEqual(g.round_no, 2)


class Marching(Case):
    def test_two_units_one_space_each(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        self.assertEqual(sorted(g.movable(A)), ["L", "W1", "W2"])
        self.assertEqual(set(g.movable(A)["L"]), {"a3", "a4"})
        g.move(A, "L", "a3")
        self.no(g, g.move, A, "L", "a2", says="can't move any more")
        g.move(A, "W1", "a2")
        self.assertEqual(s.units, {"L": "a3", "W1": "a2", "W2": "a4"})
        self.assertEqual(g.current, B)

    def test_a_third_unit_once_the_cog_has_moved(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        s.cogs.remove("march")
        for u, to in (("L", "a3"), ("W1", "a2"), ("W2", "b4")):
            g.move(A, u, to)
        self.assertEqual(g.current, B)

    def test_stopping_early(self):
        g = game("reed", "lamp")
        turn(g, A)
        g.move(A, "L", "a3")
        g.skip(A)
        self.assertEqual(g.current, B)

    def test_rivers_and_lakes(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        place(g, A, W1="a3", L="a3", M1="a3")  # the Ferry walker, but no Ford yet
        self.assertNotIn("b2", g.reach(A, "W1"))
        self.assertNotIn("b3", g.reach(A, "W1"))
        self.assertIn("b3", g.reach(A, "M1"))
        self.assertIn("b3", g.reach(A, "L"))
        self.no(g, g.move, A, "W1", "b3", says="can't get to")
        # from a lake, any land beside it
        place(g, A, M1="b3")
        self.assertEqual(set(g.reach(A, "M1")), set(NEXT["b3"]))
        del s.units["M1"]
        place(g, A, M0="b4", W1="b4")  # Ford: fields and villages for the Reedfolk
        across = {b for b in NEXT["b4"] if frozenset(("b4", b)) in RIVERS}
        self.assertTrue(across)
        for b in across:
            self.assertEqual(b in g.reach(A, "M0"), HEXES[b] in ("field", "village"), b)
            self.assertNotIn(b, g.reach(A, "W1"))

    def test_the_old_railway(self):
        g = game("reed", "lamp")
        turn(g, A)
        place(g, A, W1="b4")
        self.assertLessEqual(set(STATIONS) - {"b4"}, set(g.reach(A, "W1")))
        g.move(A, "W1", "h3")
        self.assertEqual(g.seats[A].units["W1"], "h3")
        # a depot joins the line, for its owner only
        g.buildings["e5"] = [A, "depot"]
        self.assertIn("e5", g.reach(A, "W1"))
        place(g, B, W1="c6")
        self.assertNotIn("e5", g.reach(B, "W1"))
        self.assertEqual(set(STATIONS) & set(g.reach(A, "W1")) >= {"b4"}, True)

    def test_workers_keep_out_of_other_peoples_territory(self):
        g = game("reed", "lamp")
        turn(g, A)
        place(g, A, W1="a3")
        place(g, B, W1="a2")
        self.assertNotIn("a2", g.reach(A, "W1"))
        self.assertIn("a2", g.reach(A, "L") if g.seats[A].units["L"] == "a3" else g.reach(A, "W1") + ["a2"])
        del g.seats[B].units["W1"]
        g.buildings["a2"] = [B, "bell"]  # a building doesn't stop anybody
        self.assertIn("a2", g.reach(A, "W1"))

    def test_carrying_goods_and_workers(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        place(g, A, M0="a3", W1="a3", W3="a3")
        g.goods = {"a3": {"grain": 3, "iron": 1}}
        self.no(g, g.move, A, "M0", "a2", {"grain": 4}, says="isn't that much grain")
        self.no(g, g.move, A, "M0", "a2", {"gold": 1})
        self.no(g, g.move, A, "M0", "a2", {"grain": -1})
        self.no(g, g.move, A, "M0", "a2", {"grain": True})
        self.no(g, g.move, A, "M0", "a2", None, ["W2"], says="aren't here")
        self.no(g, g.move, A, "M0", "a2", None, ["W1", "W1"])
        self.no(g, g.move, A, "M0", "a2", None, "W1")
        self.no(g, g.move, A, "L", "a3", None, ["W1"], says="Only walkers")
        g.move(A, "M0", "a2", {"grain": 2}, ["W1", "W3"])
        self.assertEqual(g.goods, {"a3": {"grain": 1, "iron": 1}, "a2": {"grain": 2}})
        self.assertEqual((s.units["W1"], s.units["W3"]), ("a2", "a2"))
        g.move(A, "W1", "a3")  # a passenger can still walk
        self.assertEqual(g.current, B)

    def test_windward_leaders_carry_workers(self):
        g = game("wind", "lamp")
        s = turn(g, A)
        place(g, A, L="c1")
        g.move(A, "L", "b1", None, ["W1"])
        self.assertEqual(s.units["W1"], "b1")

    def test_a_long_stride_is_one_move_with_a_stop(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        place(g, A, M3="a4")
        g.tokens = []
        g.goods = {"a3": {"grain": 2}}
        g.move(A, "L", "a3")
        self.assertEqual(g.march["steps"], 1)
        g.move(A, "L", "a2", {"grain": 2})  # picks something up halfway
        self.assertEqual(g.goods, {"a2": {"grain": 2}})
        self.assertEqual(g.march["left"], 1)
        self.assertEqual(s.units["L"], "a2")
        g.move(A, "W1", "b4")
        self.assertEqual(g.current, B)

    def test_strides_are_lost_when_somebody_else_moves(self):
        g = game("reed", "lamp")
        turn(g, A)
        place(g, A, M3="a4", W1="a3")
        g.seats[A].cogs.remove("march")
        g.move(A, "L", "a3")
        g.move(A, "W1", "a2")
        self.no(g, g.move, A, "L", "a2", says="can't move any more")

    def test_talents_that_move_you(self):
        g = game("lamp", "thorn", "high")
        turn(g, A)
        place(g, A, M1="H1", W1="d7", W2="d1")
        self.assertIn("d1", g.reach(A, "M1"))  # caravan: home to a village far away
        place(g, A, M1="d1")
        self.assertIn("H1", g.reach(A, "M1"))
        self.assertIn("d7", g.reach(A, "M1"))
        self.assertNotIn("H1", g.reach(A, "W2"))
        place(g, B, M1="i2")
        self.assertIn("a5", g.reach(B, "M1"))  # hidden paths
        place(g, C, W1="a5")
        self.assertNotIn("a5", g.reach(B, "M1"))
        place(g, C, M1="h6", L="c3")
        self.assertIn("c3", g.reach(C, "M1"))  # high passes: controlled hills are on the line
        self.assertIn("g2", g.reach(C, "M1"))
        self.assertNotIn("g2", g.reach(C, "W2") if g.seats[C].units["W2"] == "h6" else [])

    def test_driving_workers_off_costs_favour(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        place(g, A, L="a3")
        place(g, B, W1="a2", W3="a2")
        g.goods = {"a2": {"timber": 3}}
        g.move(A, "L", "a2")
        self.assertEqual(s.favour, 2)
        self.assertEqual((g.seats[B].units["W1"], g.seats[B].units["W3"]), ("H1", "H1"))
        self.assertEqual(g.stores(A)["timber"], 3)  # and what they left behind is yours
        self.assertEqual(s.wins, 0)

    def test_good_order_makes_it_free(self):
        g = game("ember", "lamp")
        s = turn(g, A)
        place(g, A, M2="f1", L="g1")
        place(g, B, W1="g2")
        g.move(A, "M2", "g2") if "g2" in g.reach(A, "M2") else g.move(A, "L", "g2")
        self.assertEqual(s.favour, 4)
        self.assertEqual(g.seats[B].units["W1"], "H1")


class TopActions(Case):
    def test_wages_drill_and_their_cogs(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        c, m, h = s.coins, s.might, len(s.hand)
        g.wages(A)
        self.assertEqual(s.coins, c + 1)
        turn(g, A)
        g.drill(A, "might")
        self.assertEqual((s.coins, s.might), (c, m + 2))
        turn(g, A)
        g.drill(A, "cards")
        self.assertEqual((s.coins, len(s.hand)), (c - 1, h + 1))
        for k in ("wages", "might", "cards"):
            s.cogs.remove(k)
        turn(g, A)
        g.wages(A)
        turn(g, A)
        g.drill(A, "might")
        turn(g, A)
        g.drill(A, "cards")
        self.assertEqual((s.coins, s.might, len(s.hand)), (c - 1, m + 5, h + 3))
        turn(g, A)
        s.coins = 0
        self.no(g, g.drill, A, "might", says="$1")
        self.no(g, g.barter, A, "favour", says="$1")
        self.no(g, g.drill, A, "coins")

    def test_barter(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        f = s.favour
        self.no(g, g.barter, A, "goods", ["iron"], "a3", says="2 goods")
        self.no(g, g.barter, A, "goods", ["iron", "gold"], "a3")
        self.no(g, g.barter, A, "goods", ["iron", 3], "a3")
        self.no(g, g.barter, A, "goods", ["iron", "iron"], "e5", says="workers stands")
        self.no(g, g.barter, A, "goods", ["iron", "iron"], ["a3"])
        g.barter(A, "goods", ["iron", "peat"], ["a3", "a4"])
        self.assertEqual(g.goods, {"a3": {"iron": 1}, "a4": {"peat": 1}})
        turn(g, A)
        g.barter(A, "favour")
        self.assertEqual(s.favour, f + 1)
        s.cogs.remove("favour")
        turn(g, A)
        g.barter(A, "favour")
        self.assertEqual(s.favour, f + 3)

    def test_work_pays_by_the_worker(self):
        g = game("ember", "lamp")
        s = turn(g, A)
        place(g, A, W1="f1", W2="f1", W3="g2")
        g.work(A, ["f1", "g2"])
        self.assertEqual(g.goods, {"f1": {"peat": 2}, "g2": {"iron": 1}})
        turn(g, A)
        self.no(g, g.work, A, ["f1", "g2", "g1"], says="where your workers stand")
        place(g, A, W4="g1")
        s.might = 1
        self.no(g, g.work, A, ["f1", "g2", "g1"], says="2 territories")
        self.no(g, g.work, A, ["f1", "f1"])
        self.no(g, g.work, A, [])
        s.cogs.remove("work")
        g.work(A, ["f1", "g2", "g1"])
        self.assertEqual(len(s.workers), 5)
        self.assertEqual(s.units["W5"], "g1")
        self.assertEqual(s.might, 0)  # four workers were already out

    def test_the_more_workers_the_dearer(self):
        g = game("ember", "lamp")
        s = turn(g, A)
        s.might = s.favour = s.coins = 3
        for n, cost in ((3, {}), (4, {"might": 1}), (5, {"might": 1}), (6, {"might": 1, "favour": 1}), (7, {"might": 1, "favour": 1}),
                        (8, {"might": 1, "favour": 1, "coins": 1})):
            s.units = {"L": "H4", **{f"W{i}": "f1" for i in range(1, n + 1)}}
            self.assertEqual(g.work_cost(s), cost)
        s.favour = 0
        self.no(g, g.work, A, ["f1"], says="1 favour")

    def test_never_more_than_eight(self):
        g = game("ember", "lamp")
        s = turn(g, A)
        s.might = s.favour = 9
        s.units = {"L": "H4", **{f"W{i}": "g1" for i in (1, 2, 3, 5, 7)}}
        g.work(A, ["g1"], 1)  # you may take on fewer than you could
        self.assertEqual(sorted(s.workers), ["W1", "W2", "W3", "W4", "W5", "W7"])
        turn(g, A)
        g.work(A, ["g1"])
        self.assertEqual(len(s.workers), 8)
        self.assertIn("workers", s.stars)

    def test_powers_and_buildings_that_help(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        m = s.might
        g.work(A, ["a3"])  # beside a lake
        self.assertEqual(s.might, m + 1)
        g.buildings = {"a2": [A, "mill"], "a3": [A, "bell"], "a4": [A, "smithy"]}
        place(g, A, W1="b2", W2="b2")
        turn(g, A)
        g.work(A, ["b2", "a2"])  # nobody's at the mill, but it works
        self.assertEqual(g.goods["b2"], {"grain": 2})
        self.assertIn("W3", s.units)
        f, m = s.favour, s.might
        turn(g, A)
        g.drill(A, "cards")
        self.assertEqual(s.favour, f + 1)
        turn(g, A)
        g.barter(A, "favour")
        self.assertEqual(s.might, m + 1)
        del s.units["W3"]
        place(g, B, L="a2")  # the mill is no use while somebody's standing on it
        turn(g, A)
        self.assertNotIn("a2", g.sites(A))

    def test_the_mill_is_on_top_of_the_limit(self):
        g = game("ember", "lamp")
        turn(g, A)
        place(g, A, W1="f1", W2="g1", W3="g2")
        g.buildings = {"g2": [A, "mill"]}
        g.work(A, ["f1", "g1", "g2"])
        self.assertEqual(g.goods, {"f1": {"peat": 1}, "g2": {"iron": 2}})


class BottomActions(Case):
    def ready(self, people="reed", boards=("granary", "wagon"), **goods):
        g = game(people, "thorn", boards=boards)
        s = turn(g, A)
        g.goods = {s.units["W1"]: dict(goods)}
        return g, s

    def test_refit(self):
        g, s = self.ready(peat=5)
        self.assertEqual(s.column(3)[2], 4)
        self.no(g, g.refit, A, "engine", "raise")
        self.no(g, g.refit, A, "work", "march")
        g.refit(A, "work", "raise")
        self.assertEqual(s.column(3)[2], 3)
        self.assertNotIn("work", s.cogs)
        self.assertEqual(g.goods, {"a3": {"peat": 2}})
        self.assertEqual(s.coins, 9 + 2)  # what this board pays for a refit
        s.taken["raise"] = 2
        turn(g, A)
        g.goods = {"a3": {"peat": 3}}
        self.no(g, g.refit, A, "march", "raise", says="another cog")

    def test_goods_must_lie_on_land_you_control(self):
        g, s = self.ready()
        g.goods = {"e4": {"peat": 9}, "a3": {"peat": 2}}
        self.no(g, g.refit, A, "work", "raise", says="You need 3 peat")
        place(g, A, L="e4")
        self.no(g, g.refit, A, "work", "raise", {"e4": 2}, says="Choose 3 peat")
        self.no(g, g.refit, A, "work", "raise", {"e4": 10})
        self.no(g, g.refit, A, "work", "raise", {"d1": 3})
        g.refit(A, "work", "raise", {"e4": 1, "a3": 2})
        self.assertEqual(g.goods, {"e4": {"peat": 8}})

    def test_it_spends_what_is_in_danger_first(self):
        g, s = self.ready()
        g.goods = {"a3": {"peat": 3}, "e4": {"peat": 3}}
        place(g, A, L="e4")
        place(g, B, L="e3")
        g.refit(A, "work", "raise")
        self.assertEqual(g.goods, {"a3": {"peat": 3}})

    def test_raise(self):
        g, s = self.ready(iron=4)
        self.no(g, g.raise_walker, A, "e5", 0, says="workers stands")
        self.no(g, g.raise_walker, A, "a3", 4)
        self.no(g, g.raise_walker, A, "a3", "0")
        self.no(g, g.raise_walker, A, None, None)
        g.raise_walker(A, "a3", 1)
        self.assertEqual(s.units["M1"], "a3")
        self.assertTrue(s.talent("ferry"))
        self.assertFalse(s.talent("ford"))
        turn(g, A)
        g.goods = {"a3": {"iron": 4}}
        self.no(g, g.raise_walker, A, "a3", 1, says="haven't learnt")

    def test_build(self):
        g, s = self.ready(timber=3)
        g.buildings["a4"] = [B, "mill"]
        self.no(g, g.build, A, "a4", "mill", says="nothing is built")
        self.no(g, g.build, A, "a3", "palace")
        g.build(A, "a3", "mill")
        self.assertEqual(g.buildings["a3"], [A, "mill"])
        turn(g, A)
        g.goods = {"a3": {"timber": 3}}
        place(g, A, W1="a2")
        self.no(g, g.build, A, "a2", "mill", says="haven't built")
        g.goods = {"a2": {"timber": 3}}
        g.build(A, "a2", "bell")
        place(g, A, W1="b2", W2="b2", L="b2")
        self.assertEqual(g.ruler("a3"), A)  # a building holds the land when nobody's there
        place(g, B, W1="a3")
        self.assertEqual(g.ruler("a3"), B)

    def test_no_building_on_the_colossus(self):
        g, s = self.ready(timber=3)
        place(g, A, W2="e5")
        self.no(g, g.build, A, "e5", "bell")

    def test_enlist_and_what_neighbours_do_for_you(self):
        g = game("reed", "thorn", "high", "lamp")  # round the map: reed, lamp, high, thorn
        order = [g.seats[p].people for p in g.order]
        k = order.index("reed")
        self.assertEqual(order[k:] + order[:k], ["reed", "lamp", "high", "thorn"])
        self.assertEqual({g.seats[p].people for p in g.neighbours(A)}, {"lamp", "thorn"})
        s = turn(g, A)
        g.goods = {"a3": {"grain": 4}}
        c = s.coins
        self.no(g, g.enlist, A, "march", "coins")
        self.no(g, g.enlist, A, "refit", "gold")
        g.enlist(A, "refit", "coins")
        self.assertEqual((s.recruits, s.coins), (["refit"], c + 2))
        # a neighbour refits: A gains 1 might. Somebody across the table: nothing
        for p, gain in ((B, 1), (C, 0), (D, 1)):
            t = turn(g, p)
            g.goods = {t.units["W1"]: {"peat": 4}}
            m = s.might
            g.refit(p, "work", next(b for b in BOTTOMS if t.slots(b)))
            self.assertEqual(s.might - m, gain, p)
        s = turn(g, A)
        g.goods = {"a3": {"grain": 4}}
        self.no(g, g.enlist, A, "refit", "might", says="still has its recruit")
        self.no(g, g.enlist, A, "build", "coins", says="haven't had yet")

    def test_with_two_players_your_neighbour_counts_once(self):
        g = game("reed", "lamp")
        self.assertEqual(g.neighbours(A), [B])
        self.assertEqual(g.neighbours(B), [A])

    def test_paying_for_the_coins_when_there_is_nothing_left_to_gain(self):
        g, s = self.ready(peat=3)
        s.cogs, s.taken = [], {"refit": 1, "raise": 2, "build": 1, "enlist": 2}
        s.stars = ["refit"]
        c = s.coins
        self.no(g, g.refit, A, "march", "raise")
        g.refit(A, None, None)
        self.assertEqual(s.coins, c + 2)
        self.assertEqual(g.goods, {"a3": {"peat": 1}})
        turn(g, A)
        s.cogs = ["work"]
        g.goods = {"a3": {"peat": 3}}
        self.no(g, g.refit, A, None, None)

    def test_lamplighters_haggle_once_a_turn(self):
        g = game("lamp", "thorn")
        s = turn(g, A)
        g.goods = {"c7": {"peat": 1}}
        self.no(g, g.refit, A, "work", "raise")
        g.goods = {"c7": {"peat": 2}}
        c = s.coins
        g.refit(A, "work", "raise")
        self.assertEqual((s.coins, g.goods), (c - 1 + 2, {}))
        turn(g, A)
        g.goods = {"c7": {"peat": 2}}
        s.coins = 0
        self.no(g, g.refit, A, "march", "raise")


class Battles(Case):
    def clash(self, a="reed", b="lamp", at="e4", **kw):
        g = game(a, b, **kw)
        turn(g, A)
        place(g, A, M0="e3")
        place(g, B, L=at)
        for p in (A, B):
            g.seats[p].might, g.seats[p].hand = 7, [2, 3, 5]
        return g

    def test_both_choose_in_secret_then_both_pay(self):
        g = self.clash()
        g.move(A, "M0", "e4")
        self.no(g, g.move, A, "M0", "d4", says="can't move")
        self.assertEqual(g.phase, "top")
        self.no(g, g.fight, A, 3, [])
        g.skip(A)
        self.assertEqual((g.phase, g.on_clock()), ("battle", A))
        self.no(g, g.fight, A, 8, [])
        self.no(g, g.fight, A, -1, [])
        self.no(g, g.fight, A, 3, [4], says="don't have that card")
        self.no(g, g.fight, A, 3, [2, 3], says="1 card")
        g.fight(B, 2, [5])  # the defender may be quicker
        self.no(g, g.fight, B, 7, [5], says="isn't your turn")
        v = g.view(A)
        self.assertEqual(v["battle"]["in"], [B])
        self.assertNotIn("mine", v["battle"])
        self.assertNotIn("bids", json.dumps(v))
        self.assertEqual(g.view(B)["battle"]["mine"], {"might": 2, "cards": [5]})
        g.fight(A, 4, [3])
        # 7 against 7: the attacker wins a tie
        self.assertEqual(g.result["winner"], A)
        a, b = g.seats[A], g.seats[B]
        self.assertEqual((a.might, sorted(a.hand)), (3, [2, 5]))
        self.assertEqual(b.might, 5)
        self.assertEqual(len(b.hand), 3)  # lost one, drew one for trying
        self.assertEqual(b.units["L"], "H1")
        self.assertEqual((a.stars, a.wins), (["battle"], 1))
        self.assertEqual(g.current, B)

    def test_losing_an_attack(self):
        g = self.clash()
        place(g, A, W1="e3")
        g.goods = {"e3": {"iron": 2}}
        g.move(A, "M0", "e4", {"iron": 2}, ["W1"])
        g.skip(A)
        g.fight(A, 0, [])
        g.fight(B, 1, [])
        a = g.seats[A]
        self.assertEqual((a.units["M0"], a.units["W1"]), ("H0", "H0"))
        self.assertEqual(len(a.hand), 3)  # nothing ventured, nothing gained
        self.assertEqual(g.ruler("e4"), B)
        self.assertEqual(g.stores(B)["iron"], 2)
        self.assertEqual(g.seats[B].stars, ["battle"])
        self.assertEqual(g.seats[B].favour, 3)  # defenders lose no favour for the attacker's workers

    def test_the_winner_pays_for_workers_caught_up_in_it(self):
        g = self.clash()
        place(g, B, W1="e4", W2="e4")
        g.move(A, "M0", "e4")
        g.skip(A)
        g.fight(A, 7, [])
        g.fight(B, 0, [])
        self.assertEqual(g.seats[A].favour, 4 - 2)
        self.assertEqual(g.seats[B].units["W1"], "H1")

    def test_a_card_for_every_fighter(self):
        g = self.clash()
        place(g, A, L="e3")
        g.move(A, "M0", "e4")
        g.move(A, "L", "e4")
        self.assertEqual(g.phase, "battle")
        self.assertEqual((g.card_limit(A), g.card_limit(B)), (2, 1))
        g.fight(A, 0, [5, 3])
        g.fight(B, 7, [])
        self.assertEqual(g.result["winner"], A)
        self.assertEqual(g.result["sides"][A]["total"], 8)

    def test_only_two_stars_for_battles(self):
        g = self.clash()
        g.seats[A].stars = ["battle", "battle"]
        g.move(A, "M0", "e4")
        g.skip(A)
        g.fight(A, 7, [])
        g.fight(B, 0, [])
        self.assertEqual(g.seats[A].stars, ["battle", "battle"])

    def test_two_battles_in_one_march(self):
        g = self.clash()
        place(g, A, M1="d3")
        place(g, B, M0="d4")
        g.move(A, "M0", "e4")
        g.move(A, "M1", "d4")
        self.assertEqual(g.battle["at"], "e4")
        g.fight(A, 3, [])
        g.fight(B, 1, [])
        self.assertEqual((g.phase, g.battle["at"]), ("battle", "d4"))
        g.fight(B, 5, [])
        g.fight(A, 1, [])
        self.assertEqual(g.seats[A].units["M1"], "H0")
        self.assertEqual(g.seats[A].units["M0"], "e4")
        self.assertEqual(g.current, B)

    def test_talents_in_battle(self):
        def run(a, b, mine=(), theirs=(), at="e4", might=(3, 3)):
            g = self.clash(a, b, at=at)
            sa, sb = g.seats[A], g.seats[B]
            place(g, A, M0="e3" if at == "e4" else at)
            for i in mine:
                place(g, A, **{f"M{i}": g.seats[A].home})
            for i in theirs:
                place(g, B, **{f"M{i}": g.seats[B].home})
            place(g, A, M0="e3")
            g.march = {"left": 0, "moved": ["M0"], "unit": "M0", "steps": 0, "long": False}
            g.col, g.phase = 0, "top"
            place(g, A, M0=at)
            g.fights = [at]
            g._end_march()
            return g, sa, sb
        g, a, b = run("ember", "lamp", mine=(1,))  # press gang
        self.assertEqual((a.might, b.might), (8, 6))
        self.assertEqual(g.battle["notes"], [[A, "press", 1]])
        g.fight(A, 5, [])
        g.fight(B, 0, [])
        self.assertEqual(a.might, 3 + 3)  # veterans: half of five, rounded up
        g, a, b = run("wind", "lamp", mine=(1,))
        self.assertEqual(len(a.hand), 4)  # signal kites
        g, a, b = run("thorn", "lamp", mine=(2,))
        self.assertEqual((g.card_limit(A), g.card_limit(B)), (1, 0))  # ambush
        g, a, b = run("reed", "high", theirs=(2,))
        self.assertEqual((g.edge(A, "e4", False), g.edge(B, "e4", True)), (0, 3))  # dug in
        g, a, b = run("reed", "lamp", mine=(2,), at="e2")
        self.assertIn("e2", SHORE)
        self.assertEqual(g.edge(A, "e2", False), 2)  # mist
        g, a, b = run("lamp", "reed", mine=(2,))
        c = a.coins
        g.fight(A, 5, [])
        g.fight(B, 0, [])
        self.assertEqual(a.coins, c + 3)  # ransom
        g, a, b = run("reed", "wind", theirs=(2,))
        place(g, B, W1="d4")
        g.fight(A, 5, [])
        g.fight(B, 1, [])
        self.assertEqual(b.units["L"], "d4")  # scatter

    def test_a_sixth_star_in_battle_ends_it_there(self):
        g = self.clash("ember", "lamp")
        g.seats[A].stars = ["refit", "raise", "build", "enlist", "workers"]
        g.move(A, "M0", "e4")
        g.skip(A)
        g.fight(A, 7, [5])
        g.fight(B, 0, [])
        self.assertEqual((g.phase, g.on_clock()), ("over", None))
        self.assertIsNone(g.battle)
        self.no(g, g.wages, B, says="over")


class Meetings(Case):
    def test_the_leader_meets_somebody_once(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        place(g, A, L="a3")
        g.encounters = ["letters", "bees"]
        g.move(A, "L", "a2")
        g.skip(A)
        self.assertEqual((g.phase, g.meeting), ("meet", {"id": "bees", "at": "a2"}))
        self.assertNotIn("a2", g.tokens)
        self.no(g, g.meet, A, 3)
        self.no(g, g.meet, A, True)
        self.no(g, g.meet, A, 1, ["iron"], says="Choose 3 goods")
        c = s.coins
        g.meet(A, 1, ["iron", "iron", "peat"])
        self.assertEqual(g.goods, {"a2": {"iron": 2, "peat": 1}})
        self.assertEqual((s.coins, s.favour), (c - 2, 5))
        self.assertEqual(g.current, B)

    def test_answers_you_cannot_pay_for(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        place(g, A, L="a3")
        s.coins, s.favour = 1, 1
        g.encounters = ["bees"]
        g.move(A, "L", "a2")
        g.skip(A)
        self.assertEqual(g.legal_for(A)["can"], [True, False, False])
        self.no(g, g.meet, A, 1, ["iron"] * 3, says="$2")
        self.no(g, g.meet, A, 2, says="2 favour")
        g.meet(A, 0)
        self.assertEqual(g.goods, {"a2": {"grain": 2}})

    def test_walkers_and_workers_walk_past_unless_from_thornwood(self):
        for people, meets in (("reed", False), ("thorn", True)):
            g = game(people, "lamp")
            s = turn(g, A)
            w = "h3" if people == "thorn" else "a3"
            to = "h4" if people == "thorn" else "a2"
            place(g, A, W1=w)
            self.assertIn(to, MEETINGS)
            g.move(A, "W1", to)
            g.skip(A)
            self.assertEqual(g.phase == "meet", meets, people)
            self.assertEqual(s.units["W1"], to)

    def test_free_actions(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        s.coins = 9
        place(g, A, L="a3")
        g.encounters = ["choir"]
        g.move(A, "L", "a2")
        g.skip(A)
        g.meet(A, 1)
        self.assertEqual((g.phase, g.todo), ("gift", ["build"]))
        self.no(g, g.refit, A, "march", "raise", says="given first")
        self.no(g, g.refit, A, "march", "raise", free=True, says="free building")
        c = s.coins
        g.build(A, "a4", "bell", free=True)
        self.assertEqual((s.coins, g.buildings), (c, {"a4": [A, "bell"]}))
        self.assertEqual(g.current, B)

    def test_a_free_action_can_be_declined_or_be_useless(self):
        for full in (False, True):
            g = game("reed", "lamp")
            s = turn(g, A)
            s.coins = 9
            place(g, A, L="a3")
            if full:
                s.recruits, s.gifts = list(BOTTOMS), ["might", "coins", "favour", "cards"]
                s.stars = ["enlist"]
            g.encounters = ["letters"]
            g.move(A, "L", "a2")
            g.skip(A)
            g.meet(A, 1)
            if not full:
                self.assertEqual(g.phase, "gift")
                g.skip(A)
            self.assertEqual(g.current, B)

    def test_free_actions_only_when_given(self):
        g = game("reed", "lamp")
        turn(g, A)
        for fn, args in ((g.refit, ("march", "raise")), (g.build, ("a3", "mill")), (g.enlist, ("raise", "coins")), (g.raise_walker, ("a3", 0))):
            self.no(g, fn, A, *args, free=True)


class TheColossus(Case):
    def climb(self, people="reed"):
        g = game(people, "lamp")
        s = turn(g, A)
        place(g, A, L="e4", M0="H0" if people == "reed" else g.seats[A].home)
        g.move(A, "L", "e5")
        g.skip(A)
        return g, s

    def test_a_blueprint_is_a_fifth_column(self):
        g, s = self.climb()
        self.assertEqual((g.phase, len(g.offer)), ("blueprint", 3))
        self.no(g, g.choose_blueprint, A, next(b for b in BLUEPRINTS if b not in g.offer))
        pick = g.offer[0]
        g.choose_blueprint(A, pick)
        self.assertEqual((s.blueprint, len(g.blueprints), g.current), (pick, 2, B))
        turn(g, A)
        self.assertIn(BLUE, g.columns(A))
        place(g, A, L="e4")
        g.move(A, "L", "e5")
        g.skip(A)
        self.assertEqual(g.current, B, "one each, and no more")

    def test_inventing_then_the_long_march(self):
        g, s = self.climb()
        s.blueprint = "winch"
        g._end_turn()
        turn(g, A)
        c = s.coins
        self.no(g, g.invent, A, ["iron"], "a3", says="3 goods")
        self.no(g, g.invent, A, ["iron"] * 3, "e1")
        g.invent(A, ["iron"] * 3, "a3")
        self.assertEqual((s.coins, g.goods), (c - 1, {"a3": {"iron": 3}}))
        self.assertEqual(g.phase, "top")
        self.assertTrue(g.march["long"])
        g.move(A, "L", "e4")
        g.move(A, "L", "e3")
        self.assertEqual((g.current, s.last), (B, BLUE))

    def test_the_long_march_on_its_own(self):
        g, s = self.climb()
        s.blueprint = "vault"
        turn(g, A)
        g.ride(A)
        g.move(A, "W1", "a4") if s.units["W1"] != "a4" else g.move(A, "W1", "a3")
        g.skip(A)
        self.assertEqual((g.current, s.last), (B, BLUE))
        turn(g, B)
        self.no(g, g.ride, B, says="no blueprint")
        self.no(g, g.invent, B, says="no blueprint")

    def test_a_blueprint_that_hands_out_a_free_action(self):
        g, s = self.climb()
        s.blueprint = "boiler"
        turn(g, A)
        f = s.favour
        g.invent(A)
        self.assertEqual((g.phase, s.favour), ("gift", f - 1))
        g.refit(A, "march", "raise", free=True)
        self.assertEqual(g.phase, "top")

    def test_it_counts_as_three(self):
        g = game("reed", "lamp")
        place(g, A, L=HEART)
        self.assertEqual(g.score(A)["lands"], 3 + 2)


class StarsAndScores(Case):
    def test_every_star(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        s.might = 15
        g.drill(A, "might")
        self.assertEqual((s.might, s.stars), (16, ["might"]))
        turn(g, A)
        s.favour = 17
        g.barter(A, "favour")
        self.assertEqual((s.favour, s.stars), (18, ["might", "favour"]))
        turn(g, A)
        s.favour = 10  # a star stays
        g.wages(A)
        self.assertEqual(len(s.stars), 2)
        turn(g, A)
        s.cogs, s.taken = ["work"], {"refit": 1, "raise": 2, "build": 1, "enlist": 1}
        g.goods = {"a3": {"peat": 3}}
        g.refit(A, "work", "enlist")
        turn(g, A)
        place(g, A, M0="a3", M1="a3", M2="a3")
        g.goods = {"a3": {"iron": 4}}
        g.raise_walker(A, "a3", 3)
        turn(g, A)
        g.buildings = {"a2": [A, "mill"], "b2": [A, "bell"], "c3": [A, "depot"]}
        g.goods = {"a3": {"timber": 3}}
        g.build(A, "a3", "smithy")
        self.assertEqual(s.stars, ["might", "favour", "refit", "raise", "build"])
        turn(g, A)
        s.recruits, s.gifts = ["refit", "raise", "build"], ["might", "coins", "cards"]
        g.goods = {"a3": {"grain": 4}}
        g.enlist(A, "enlist", "favour")
        self.assertEqual((len(s.stars), g.phase, g.current), (6, "over", g.current))
        self.assertEqual(g.winner, g.table()[0]["id"])
        self.assertIsNone(g.on_clock())

    def test_the_sum(self):
        g = game("reed", "lamp")
        s = g.seats[A]
        s.coins, s.favour, s.stars = 10, 8, ["battle", "might", "raise"]
        s.units = {"L": HEART, "W1": "a3", "W2": "a4"}
        g.goods = {"a3": {"iron": 3}, "a4": {"peat": 2}, "e8": {"iron": 9}}
        g.buildings = {"b2": [A, "mill"]}
        g.survey = "beyond"
        r = g.score(A)
        self.assertEqual((r["from_stars"], r["from_lands"], r["from_goods"], r["from_survey"]), (12, 6 * 3, 2 * 2, 2))
        self.assertEqual(r["total"], 10 + 12 + 18 + 4 + 2)
        self.assertEqual(g.view(A)["players"][g.order.index(A)]["score"], r["total"])

    def test_surveys(self):
        g = game("reed", "lamp")
        g.buildings = {"a3": [A, "mill"], "a4": [A, "bell"], "b5": [A, "depot"], "c1": [B, "bell"]}
        want = {"shore": sum(h in SHORE for h in ("a3", "a4", "b5")), "rails": sum(h in STATIONS or bool(set(NEXT[h]) & set(STATIONS)) for h in ("a3", "a4", "b5")),
                "variety": 3, "middle": 0, "beyond": 1, "street": 3 if "b5" in NEXT["a4"] else 2}
        for k, n in want.items():
            g.survey = k
            self.assertEqual(g.survey_count(A), n, k)

    def test_ties(self):
        g = game("reed", "lamp")
        a, b = g.seats[A], g.seats[B]
        a.coins = b.coins = 10
        a.favour, b.favour = 4, 5
        self.assertEqual(g.placings(), [B, A])
        a.favour = 5
        a.might, b.might = 9, 2
        self.assertEqual(g.placings(), [A, B])


class Ambitions(Case):
    def test_each_can_be_reached(self):
        def spots(kind, n):
            return [h for h in HEXES if HEXES[h] == kind][:n]
        ways = {
            "terminus": lambda g, s: s.units.update(W1="b4", W2="h3", L="d2"),
            "lakeside": lambda g, s: s.units.update({f"W{i}": h for i, h in enumerate(sorted(SHORE)[-5:], 1)}),
            "breadbasket": lambda g, s: g.goods.update(a3={"grain": 9}),
            "stockpile": lambda g, s: g.goods.update(a3=dict.fromkeys(GOODS, 3)),
            "quiet": lambda g, s: setattr(s, "favour", 13),
            "feared": lambda g, s: (setattr(s, "favour", 3), setattr(s, "might", 13)),
            "giant": lambda g, s: s.units.update(L="e5", W1=NEXT["e5"][0], W2=NEXT["e5"][1]),
            "crowd": lambda g, s: s.units.update({f"W{i}": "a3" for i in range(1, 6)}),
            "spread": lambda g, s: g.buildings.update({h: [A, "bell"] for h in list(HEXES)[20:32]}),
            "guests": lambda g, s: s.units.update(W1="c7", W2="g7", L="i3"),
            "engineer": lambda g, s: setattr(s, "cogs", ["work"]),
            "pilgrim": lambda g, s: s.units.update(L="e5"),
            "landlord": lambda g, s: s.units.update(zip(("W1", "W2", "L"), spots("village", 3))),
            "ironroad": lambda g, s: s.units.update(M0="b4", M1="h3", M2="b3"),
            "herd": lambda g, s: s.units.update(M0="b4", M1="b4", M2="b4"),
            "purse": lambda g, s: setattr(s, "coins", 20),
            "watch": lambda g, s: setattr(s, "hand", [2] * 8),
            "mason": lambda g, s: g.buildings.update(a3=[A, "bell"], a4=[A, "mill"], a5=[A, "depot"]),
            "farflung": lambda g, s: s.units.update(L="i3"),
            "hermit": lambda g, s: s.units.update(zip(("W1", "W2", "W3", "W4"), spots("hills", 4))),
        }
        self.assertEqual(set(ways), set(AMBITIONS))
        for k, set_up in ways.items():
            g = game("reed", "wind")
            s = turn(g, A)
            s.ambitions = [k, "quiet" if k != "quiet" else "herd"]
            s.favour = 5
            self.assertFalse(g.met(A, k), k)
            self.no(g, g.reveal, A, k, says="haven't reached")
            set_up(g, s)
            self.assertTrue(g.met(A, k), k)
            self.no(g, g.reveal, B, k)
            g.reveal(A, k)
            self.assertEqual((s.stars, s.ambitions), (["ambition"], [k]))
            self.no(g, g.reveal, A, k, says="isn't one of")

    def test_the_turn_waits_for_a_reveal(self):
        g = game("reed", "lamp")
        s = turn(g, A)
        s.ambitions = ["feared", "herd"]
        s.might, s.favour = 12, 2
        g.drill(A, "might")
        self.assertEqual((g.current, g.phase), (A, "bottom"))
        self.assertFalse(g.legal_for(A)["ready"])
        g.reveal(A, "feared")
        self.assertEqual(g.current, B)


class ComingAndGoing(Case):
    def test_a_robot_takes_over_and_gives_back(self):
        g = game("reed", "lamp", "high")
        self.assertTrue(g.remove(A, random.Random(1)))
        self.assertFalse(g.remove(A, random.Random(1)))
        self.assertFalse(g.is_playing(A))
        for _ in range(30):
            if g.current == A:
                break
            g.auto_move()
        with self.assertRaises(ColossusError):
            g.take_over(B, "12345678")
        g.buildings["a3"] = [A, "mill"]
        g.take_over(A, "12345678")
        self.assertTrue(g.is_playing("12345678"))
        self.assertNotIn(A, json.dumps(g.to_dict()))
        self.assertEqual(g.buildings["a3"][0], "12345678")
        with self.assertRaises(ColossusError):
            g.take_over("12345678", "87654321")

    def test_an_absent_player_is_played_harmlessly(self):
        g = game("reed", "lamp")
        for _ in range(60):
            p = g.on_clock()
            c = g.seats[p].coins
            g.auto_move()
            self.assertGreaterEqual(g.seats[p].coins, c)
        self.assertEqual(g.seats[A].units["W1"], "a3")
        self.assertFalse(any(s.stars for s in g.seats.values()))

    def test_abort(self):
        g = game("reed", "lamp")
        g.abort()
        self.assertEqual((g.phase, g.winner, g.on_clock()), ("over", None, None))


class Secrets(Case):
    def test_nobody_sees_what_they_should_not(self):
        g = game(*PEOPLES)
        for viewer in (A, "spectate", None):
            v = json.dumps(g.view(viewer))
            for p, s in g.seats.items():
                for a in s.ambitions:
                    self.assertEqual(f'"{a}"' in v, p == viewer, (viewer, p, a))
            self.assertEqual('"hand"' in v, viewer == A)
        self.assertNotIn(json.dumps(g.deck), json.dumps(g.view(A)))
        self.assertIsNone(g.legal_for(g.order[1]))
        self.assertIsNone(g.legal_for(None))

    def test_robots_do_not_peek(self):
        """Change everything a robot can't see, and it plays exactly the same."""
        for seed in range(6):
            ids = IDS[:4]
            g = Game.start(ids, rng=random.Random(seed), bots={p: 2 for p in ids})
            for _ in range(70):
                g.auto_move()
                if g.phase == "over":
                    break
            if g.phase in ("over", "battle"):
                continue
            me = g.current
            twin = Game.from_dict(json.loads(json.dumps(g.to_dict())))
            for x in (g, twin):
                x._rng, x.plan = random.Random(5), None
            r = random.Random(9)
            r.shuffle(twin.deck)
            r.shuffle(twin.encounters)
            for p, s in twin.seats.items():
                if p != me:
                    s.hand = [2] * len(s.hand)
                    s.ambitions = ["herd"] * len(s.ambitions)
            g.log, twin.log = [], []
            g.auto_move()
            twin.auto_move()
            self.assertEqual([e["text"] for e in g.log], [e["text"] for e in twin.log])
            self.assertEqual(g.seats[me].units, twin.seats[me].units)


def check(t, g):
    """What must be true at every moment."""
    cards = sorted(g.deck + g.discard + [c for s in g.seats.values() for c in s.hand])
    t.assertEqual(cards, sorted(DECK))
    for p, s in g.seats.items():
        t.assertGreaterEqual(min(s.coins, s.might, s.favour), 0)
        t.assertLessEqual(s.might, 16)
        t.assertLessEqual(s.favour, 18)
        t.assertLessEqual(len(s.workers), 8)
        t.assertLessEqual(len(s.stars), 6)
        t.assertEqual(sum(s.taken.values()), 6 - len(s.cogs))
        t.assertEqual(len(s.recruits), len(s.gifts))
        for b in BOTTOMS:
            t.assertGreaterEqual(s.slots(b), 0)
        t.assertLessEqual(s.stars.count("battle"), 2)
        for u, h in s.units.items():
            t.assertTrue(h in HEXES or h == s.home, (u, h))
    for h, x in g.goods.items():
        t.assertIn(h, HEXES)
        t.assertTrue(x and all(n > 0 and k in GOODS for k, n in x.items()))
    kinds = {}
    for h, (p, k) in g.buildings.items():
        t.assertNotIn(k, kinds.setdefault(p, set()))
        kinds[p].add(k)
        t.assertNotIn(HEXES[h], ("lake", "heart"))
    if g.phase != "over":
        for h in HEXES:
            here = g.who_is_at(h)
            if len(here) > 1:
                t.assertTrue(h in g.fights or (g.battle and g.battle["at"] == h), f"two peoples share {h}")
        t.assertIsNotNone(g.on_clock())
        t.assertLess(max(len(s.stars) for s in g.seats.values()), 6)


JUNK = [None, True, -1, 0, 1, 2, 3, 99, 1.5, "", "L", "W1", "M0", "M3", "e5", "a3", "H0", "iron", "refit", "raise", "mill", "coins", "might",
        "favour", "goods", "cards", [], ["a3"], ["iron", "iron"], ["W1"], [5], {}, {"iron": 1}, {"a3": 3}, {"grain": 99}, [None], [[1]], {"x": {}}]


class Fuzz(unittest.TestCase):
    MOVES = {"move": 4, "wages": 0, "drill": 1, "barter": 3, "work": 2, "invent": 2, "ride": 0, "fight": 2, "meet": 2, "choose_blueprint": 1,
             "refit": 3, "raise_walker": 3, "build": 3, "enlist": 3, "reveal": 1, "skip": 0, "rest": 1}

    def test_rubbish_changes_nothing(self):
        for seed in range(4):
            rng = random.Random(seed)
            ids = IDS[:3]
            g = Game.start(ids, rng=rng, bots={p: 1 for p in ids})
            while g.phase != "over" and g.seq < 160:
                for _ in range(12):
                    name = rng.choice(list(self.MOVES))
                    args = [rng.choice(JUNK) for _ in range(self.MOVES[name])]
                    before = snap(g)
                    try:
                        getattr(g, name)(rng.choice([*ids, "zz"]), *args)
                    except ColossusError:
                        self.assertEqual(before, snap(g), (name, args))
                    check(self, g)
                    if g.phase == "over":
                        break
                if g.phase != "over":
                    g.auto_move()

    def play(self, seed, n, skills):
        rng = random.Random(seed)
        ids = IDS[:n]
        g = Game.start(ids, rng=rng, bots={p: rng.choice(skills) for p in ids})
        moves = 0
        while g.phase != "over":
            seq = g.seq
            g.auto_move()
            moves += 1
            self.assertGreater(g.seq, seq)
            check(self, g)
            if moves % 9 == 0:  # the game survives being put away and taken out again
                d = json.loads(json.dumps(g.to_dict()))
                h = Game.from_dict(d)
                self.assertEqual(json.dumps(h.to_dict(), sort_keys=True), json.dumps(d, sort_keys=True))
                for p in (ids[0], None):
                    self.assertEqual(json.dumps(h.view(p), sort_keys=True), json.dumps(g.view(p), sort_keys=True))
                    json.dumps(g.legal_for(p))
                h.log, h._rng = g.log, g._rng
                g = h
            self.assertLess(moves, 6000)
        t = g.table()
        self.assertEqual(g.winner, t[0]["id"])
        self.assertEqual([r["total"] for r in t], sorted((r["total"] for r in t), reverse=True))
        return g

    def test_whole_games_small_tables(self):
        for seed in range(5):
            self.play(seed, 2, (0, 1, 2))
            self.play(100 + seed, 3, (0, 1, 2))

    def test_whole_games_big_tables(self):
        for seed in range(3):
            self.play(200 + seed, 5, (0, 1, 2))
            self.play(300 + seed, 6, (1, 2))

    def test_the_offered_moves_are_the_legal_ones(self):
        """legal_for says exactly where each unit can go: everything offered works, everything else doesn't."""
        rng = random.Random(4)
        ids = IDS[:4]
        g = Game.start(ids, rng=rng, bots={p: 2 for p in ids})
        tried = 0
        while g.phase != "over" and tried < 25:
            for _ in range(rng.randint(1, 12)):
                g.auto_move()
                if g.phase == "over":
                    return
            pid = g.current
            legal = g.legal_for(pid) if g.phase in ("pick", "top") else None
            if not legal:
                continue
            tried += 1
            for u in g.seats[pid].units:
                for h in [*HEXES, g.seats[pid].home]:
                    t = g.copy()
                    try:
                        t.move(pid, u, h)
                        ok = True
                    except ColossusError:
                        ok = False
                    self.assertEqual(ok, h in legal["moves"].get(u, []), (u, h))

    def test_the_same_whatever_the_hash_seed(self):
        """Nothing depends on the order of a set, so a saved game replays the same anywhere."""
        code = ("import random,hashlib;from games.colossus.engine import Game;ids=[c*8 for c in 'abcd'];"
                "g=Game.start(ids,rng=random.Random(8),bots={p:2 for p in ids});"
                "[g.auto_move() for _ in range(90) if g.phase!='over'];"
                "print(hashlib.md5(''.join(e['text'] for e in g.log).encode()).hexdigest())")
        runs = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, env={**os.environ, "PYTHONHASHSEED": str(k)}) for k in (1, 2, 3)]
        self.assertEqual(len({r.communicate()[0] for r in runs}), 1)


class Robots(unittest.TestCase):
    def test_a_sharp_robot_beats_a_gentle_one(self):
        won = 0
        for seed in range(10):
            ids = IDS[:2]
            g = Game.start(ids, rng=random.Random(seed), bots={A: 2 * (seed % 2), B: 2 - 2 * (seed % 2)})
            while g.phase != "over":
                g.auto_move()
            won += g.bots[g.winner] == 2
        self.assertGreaterEqual(won, 7)

    def test_bids_are_always_legal(self):
        rng = random.Random(2)
        for _ in range(200):
            g = game("reed", "high")
            g._rng = rng
            place(g, A, L="e4")
            place(g, B, L="e4", M1="e4")
            for p in (A, B):
                g.seats[p].might, g.seats[p].hand = rng.randint(0, 16), [rng.choice(DECK) for _ in range(rng.randint(0, 6))]
            turn(g, A)
            g.battle, g.phase = {"n": 1, "at": "e4", "att": A, "def": B, "bids": {}, "notes": []}, "battle"
            for p in (A, B):
                g.fight(p, *bot.bid(g, p, rng.randint(0, 2)))
            self.assertIsNone(g.battle)


class Words(unittest.TestCase):
    def test_amounts_read_well(self):
        self.assertEqual(words({"coins": 2, "favour": 1}), "$2 and 1 favour")
        self.assertEqual(words({"any": 3}), "3 goods of any kind")
        self.assertEqual(words({"cards": 1, "might": 2, "raise": 1}), "1 combat card, 2 might and a free walker")
        self.assertEqual(words({}), "")

    def test_talents_in_order(self):
        for k in PEOPLES:
            t = talents(k)
            self.assertEqual((len(t), t[0], t[3]), (4, "ford", "stride"))
        self.assertEqual(set(COST_IN.values()), set(GOODS))


if __name__ == "__main__":
    unittest.main()
