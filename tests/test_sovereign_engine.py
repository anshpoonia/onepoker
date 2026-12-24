"""Sovereign's rules: the turning sky, commands and their charge, battles, conjunctions, the star, trades, secrets."""
import json
import random
import unittest

from games.sovereign import ai, sky
from games.sovereign.engine import Game, SovError
from games.sovereign.rules import (AMBITION_POINTS, COMMANDS, DRIFT, HOME_ORBIT, HOUSE_IDS, LENGTHS, MANDATE_POINTS, MANDATES,
                                   MAX_CHARGE, ORBITS, RESOURCES, SPOKES, STOCK_CAP, tri)


def deal(n=3, seed=1, rounds=12, houses=None, ai_seats=(), level=1):
    rng = random.Random(seed)
    houses = houses or rng.sample(HOUSE_IDS, n)
    return Game.start([{"pid": f"p{i}", "name": f"P{i}", "house": h, "ai": i in ai_seats, "level": level}
                       for i, h in enumerate(houses)], rng=rng, rounds=rounds)


def board(worlds, houses=("ismere", "cinder"), rounds=12, stock=9, **fields):
    """A game on a hand-made sky. Worlds: (kind, orbit, mark, owner, ships[, structure])."""
    g = deal(houses=list(houses), rounds=rounds)
    g.worlds = [{"id": i, "name": f"W{i}", "kind": w[0], "orbit": w[1], "mark": w[2], "owner": w[3], "ships": w[4],
                 "structure": w[5] if len(w) > 5 else None} for i, w in enumerate(worlds)]
    for h in g.houses:
        h["stock"] = {r: stock for r in RESOURCES}
    for k, v in fields.items():
        setattr(g, k, v)
    g._memo.clear()
    return g


def play(g, *plans):
    """Lock one plan per seat (None = pass) and play the round out."""
    for i, p in enumerate(plans):
        g.lock(g.houses[i]["pid"], p or [])
    for h in g.houses[len(plans):]:
        g.lock(h["pid"], [])
    g.resolve(random.Random(0))
    return g.report


harvest = lambda *w: {"c": "harvest", "worlds": list(w)}  # noqa: E731
forge = lambda *r: {"c": "forge", "ships": [list(x) for x in r]}  # noqa: E731
sail = lambda *r: {"c": "sail", "moves": [list(x) for x in r]}  # noqa: E731
raise_ = lambda *r: {"c": "raise", "builds": [list(x) for x in r]}  # noqa: E731
turn = lambda *r: {"c": "turn", "orbits": [list(x) for x in r]}  # noqa: E731


class Sky(unittest.TestCase):
    def test_every_deal_is_fair(self):
        for n in SPOKES:
            for seed in range(6):
                g = deal(n, seed, rounds=(8, 12, 16)[seed % 3])
                thrones = [w for w in g.worlds if w["kind"] == "throne"]
                self.assertEqual(len(thrones), n)
                self.assertEqual({w["orbit"] for w in thrones}, {HOME_ORBIT})
                marks = sorted(w["mark"] for w in thrones)
                self.assertEqual({(b - a) % g.spokes for a, b in zip(marks, marks[1:] + marks[:1])} - {0}, {g.spokes // n})
                self.assertEqual(len({(w["orbit"], w["mark"]) for w in g.worlds}), len(g.worlds), "no two worlds in one spot")
                self.assertEqual(len({w["name"] for w in g.worlds}), len(g.worlds))
                self.assertEqual([len(g.held(s)) for s in range(n)], [1] * n)
                for s in range(n):
                    self.assertGreaterEqual(len(g.links_for(s)[g.held(s)[0]["id"]]), 3, "every throne has somewhere to go")
                final = sky.lines(g.worlds, g.turned, g.spokes, sky.burned_by(g.rounds, g.rounds - 1), g.rounds)
                self.assertGreaterEqual(len(final), 2, "the finale is worth fighting for")

    def test_the_forecast_comes_true(self):
        g = deal(4, 3)
        ahead = {k: sky.lines(g.worlds, g.turned, g.spokes, sky.burned_by(g.rounds, k - 1), k) for k in range(1, g.rounds + 1)}
        while g.phase != "over":
            if g.phase == "plan":
                for h in g.houses:
                    g.lock(h["pid"], [])
            g.resolve(random.Random(0))
            if g.phase == "reveal":
                self.assertEqual([ln["worlds"] for ln in g.report["lines"]], ahead[g.round_no])

    def test_links_follow_the_sky(self):
        g = board([("ore", 3, 0, 0, 3), ("ice", 3, 5, 1, 3), ("gas", 3, 8, None, 0), ("ore", 2, 1, None, 0),
                   ("ore", 2, 2, None, 0), ("gas", 4, 11, None, 0), ("gas", 1, 0, None, 0)], houses=("ismere", "thessal"))
        self.assertEqual(g.links_for(0)[0], {1, 2, 3, 5})  # both ring neighbours, one mark away in and out
        self.assertIn(4, g.links_for(1)[0])  # Thessal crosses two marks
        self.assertNotIn(6, g.links_for(1)[0], "never two orbits at once")
        play(g)
        self.assertNotEqual(g.links_for(0)[0], {1, 2, 3, 5}, "the map moved")

    def test_gates_link_everything_you_hold(self):
        g = board([("ore", 3, 0, 0, 3, "gate"), ("ice", 0, 6, 0, 0), ("gas", 3, 6, 1, 3)])
        self.assertIn(1, g.links_for(0)[0])
        self.assertIn(0, g.links_for(0)[1])
        self.assertNotIn(1, g.links_for(1)[0], "only for its owner")


class Commands(unittest.TestCase):
    def setUp(self):
        self.g = board([("throne", 3, 0, 0, 5), ("throne", 3, 6, 1, 5), ("ore", 3, 1, 0, 0), ("ice", 2, 0, None, 0),
                        ("gas", 4, 0, None, 0), ("ore", 0, 3, 0, 0)])

    def refuse(self, *plan, g=None, seat=0):
        with self.assertRaises(SovError):
            (g or self.g).check_plan(seat, list(plan))

    def test_two_different_commands_at_most(self):
        self.refuse(harvest(0), harvest(2))
        self.refuse(harvest(0), forge([0, 1]), sail([0, 2, 1]))
        self.g.check_plan(0, [harvest(0), forge([0, 1])])
        self.g.check_plan(0, [])

    def test_harvest(self):
        self.g.houses[0]["stock"] = {"ore": 1, "ice": 0, "gas": 5}
        play(self.g, [harvest(0, 2, 5)])
        # the throne pays the scarcest (ice), the ore world 1, and the orbit nearest the star pays double
        self.assertEqual(self.g.report["harvest"], [[0, 0, "ice", 1], [0, 2, "ore", 1], [0, 5, "ore", 2]])
        self.assertEqual(self.g.houses[0]["stock"], {"ore": 4, "ice": 1, "gas": 5})

    def test_harvest_limits(self):
        self.refuse(harvest())
        self.refuse(harvest(0, 0))
        self.refuse(harvest(1))
        self.refuse(harvest(3))
        self.g.houses[0]["charge"]["harvest"] = 1
        self.refuse(harvest(0, 2, 5))

    def test_forge_spends_this_rounds_harvest(self):
        self.g.houses[0]["stock"] = {"ore": 0, "ice": 0, "gas": 0}
        self.refuse(forge([0, 1]))
        self.refuse(harvest(2), forge([0, 2]))
        play(self.g, [forge([2, 1]), harvest(2)])  # the order you list them in doesn't matter
        self.assertEqual(self.g.worlds[2]["ships"], 1)
        self.assertEqual(self.g.houses[0]["stock"]["ore"], 0)

    def test_forge_limit_grows_with_charge(self):
        self.refuse(forge([0, 4]))
        self.g.houses[0]["charge"]["forge"] = 4
        self.g.check_plan(0, [forge([0, 3], [2, 2])])
        self.refuse(forge([0, 3], [2, 3]))
        self.refuse(forge([0, 1], [0, 1]))

    def test_sail_limits(self):
        self.refuse(sail([0, 1, 1], [0, 1, 2]))
        self.refuse(sail([0, 5, 1]))
        self.refuse(sail([0, 2, 6]))
        self.refuse(sail([0, 2, 3], [0, 3, 3]))
        self.refuse(sail([0, 2, 1], [0, 3, 1], [0, 4, 1]))
        self.g.houses[0]["charge"]["sail"] = 3
        self.g.check_plan(0, [sail([0, 2, 1], [0, 3, 1], [0, 4, 1])])

    def test_new_ships_wait_a_round(self):
        self.g.worlds[0]["ships"] = 0
        self.refuse(forge([0, 2]), sail([0, 2, 1]))

    def test_raise(self):
        self.refuse(raise_([1, "lens"]))
        self.refuse(raise_([0, "castle"]))
        self.refuse(raise_([0, "lens"], [2, "lens"]))
        self.g.houses[0]["charge"]["raise"] = 3
        play(self.g, [raise_([0, "lens"], [2, "siphon"])])
        self.assertEqual((self.g.worlds[0]["structure"], self.g.worlds[2]["structure"]), ("lens", "siphon"))
        self.assertEqual(self.g.houses[0]["stock"], {"ore": 8, "ice": 7, "gas": 7})
        self.g.resolve()
        self.refuse(raise_([0, "lens"]))
        play(self.g)
        self.assertEqual(self.g.report["drips"], [[0, 2, "ore"]])

    def test_turn(self):
        self.refuse(turn([1, 1]))  # holds nothing there
        self.refuse(turn([3, 2]))
        self.refuse(turn([3, 1.0]))
        self.refuse(turn([3, True]))
        self.refuse(turn([3, 1], [0, 1]))
        self.g.houses[0]["charge"]["turn"] = 3
        rep = play(self.g, [turn([3, 1], [0, -1])])
        self.assertEqual(rep["spin"], [-1, 0, 0, 1, 0])
        self.assertEqual(self.g.turned, [DRIFT[0] - 1, DRIFT[1], DRIFT[2], DRIFT[3] + 1, DRIFT[4]])
        self.assertEqual(self.g.houses[0]["stock"]["gas"], 7)

    def test_rival_pushes_cancel_and_never_add_up(self):
        rep = play(self.g, [turn([3, 1])], [turn([3, -1])])
        self.assertEqual(rep["spin"][3], 0)
        self.g.resolve()
        rep = play(self.g, [turn([3, 1])], [turn([3, 1])])
        self.assertEqual(rep["spin"][3], 1)

    def test_charge(self):
        play(self.g, [harvest(0), forge([0, 1])])
        self.assertEqual(self.g.houses[0]["charge"], {"harvest": 1, "forge": 1, "sail": 3, "raise": 3, "turn": 3})
        for _ in range(3):
            self.g.resolve()
            play(self.g)
        self.assertEqual(set(self.g.houses[0]["charge"].values()), {MAX_CHARGE})

    def test_nonsense_is_refused_not_crashed_on(self):
        junk = [None, 3, "x", {}, [], [[]], [None], {"c": "harvest"}, {"c": "nuke"}, harvest("0"), harvest(None), harvest([0]), harvest({}),
                harvest(True), harvest(-1), harvest(99), forge([0]), forge([0, "1"]), forge([0, 0]), forge([0, -1]), forge([0, True]),
                forge([[0], 1]), sail([0, 2]), sail([0, None, 1]), sail([0, 2, 0]), sail([{}, 2, 1]), raise_([0, None]), raise_([0, []]),
                raise_([[0], "lens"]), turn([None, 1]), turn([9, 1]), turn([-1, 1]), turn([3, None]), turn([3, [1]]), turn([[3], 1]),
                {"c": "forge", "ships": [[0, 1]] * 50}, {"c": "sail", "moves": {}}]
        for c in junk:
            with self.subTest(order=c):
                with self.assertRaises(SovError):
                    self.g.lock("p0", [c])
        for whole in (None, "x", 5, {}, [harvest(0)] * 9):
            with self.assertRaises(SovError):
                self.g.lock("p0", whole)
        self.assertEqual(self.g.plans, {})


class Battles(unittest.TestCase):
    """World 2 is the prize; worlds 0 and 1 (and 3) launch at it."""

    def fight(self, a, b=0, *, owner=None, ships=0, structure=None, kind="ore", houses=("halcyon", "vael", "orsa")):
        g = board([("ore", 3, 0, 0, 20), ("ore", 3, 2, 1, 20), (kind, 3, 1, owner, ships, structure), ("gas", 4, 6, 2, 1)], houses=houses)
        play(g, [sail([0, 2, a])] if a else [], [sail([1, 2, b])] if b else [])
        return g, g.worlds[2]

    def test_free_worlds_fall_to_anyone(self):
        g, w = self.fight(1)
        self.assertEqual((w["owner"], w["ships"]), (0, 1))
        self.assertEqual(g.report["battles"], [])

    def test_bigger_force_wins_and_pays_the_smaller(self):
        g, w = self.fight(5, 3)
        self.assertEqual((w["owner"], w["ships"]), (0, 2))
        self.assertEqual(g.report["battles"][0]["force"], {"0": 5, "1": 3})

    def test_dead_heat_destroys_everyone(self):
        _, w = self.fight(4, 4)
        self.assertEqual((w["owner"], w["ships"]), (None, 0))
        _, w = self.fight(4, 4, owner=2, ships=1)
        self.assertEqual((w["owner"], w["ships"]), (2, 0))

    def test_every_held_world_has_a_militia(self):
        _, w = self.fight(1, owner=1)
        self.assertEqual((w["owner"], w["ships"]), (1, 0))  # 1 against 1: a tie holds
        g, w = self.fight(2, owner=1)
        self.assertEqual((w["owner"], w["ships"]), (0, 1))
        self.assertEqual(g.houses[0]["tally"]["captured"], 1)

    def test_guards_add_up(self):
        for houses, kind, structure, guard in [(("halcyon", "vael", "orsa"), "ore", None, 1), (("halcyon", "vael", "orsa"), "throne", None, 2),
                                               (("halcyon", "vael", "orsa"), "ore", "bastion", 3), (("halcyon", "ismere", "orsa"), "throne", "bastion", 5)]:
            with self.subTest(guard=guard):
                _, w = self.fight(guard, owner=1, kind=kind, structure=structure, houses=houses)
                self.assertEqual(w["owner"], 1)
                _, w = self.fight(guard + 1, owner=1, kind=kind, structure=structure, houses=houses)
                self.assertEqual((w["owner"], w["ships"], w["structure"]), (0, 1, structure))

    def test_a_guard_takes_losses_before_ships(self):
        _, w = self.fight(3, owner=1, ships=4)
        self.assertEqual((w["owner"], w["ships"]), (1, 2))

    def test_korrin_hits_harder_and_is_paid(self):
        g, w = self.fight(1, owner=1, houses=("korrin", "vael", "orsa"))
        self.assertEqual((w["owner"], w["ships"]), (0, 1))
        self.assertEqual(g.houses[0]["radiance"], 2)
        g, w = self.fight(2, 2, houses=("korrin", "vael", "orsa"))
        self.assertIsNone(w["owner"], "no edge over an unclaimed world")

    def test_defender_can_reinforce_and_attackers_swap_worlds(self):
        _, w = self.fight(3, 2, owner=1, ships=1)
        self.assertEqual((w["owner"], w["ships"]), (1, 1))
        g = board([("ore", 3, 0, 0, 2), ("ore", 3, 1, 1, 2), ("gas", 4, 6, 1, 0)])
        play(g, [sail([0, 1, 2])], [sail([1, 0, 2])])
        self.assertEqual([w["owner"] for w in g.worlds], [0, 0, 1], "Ismere's empty world ties 2 against 2 and holds")

    def test_three_way(self):
        g = board([("ore", 3, 0, 0, 9), ("ore", 3, 2, 1, 9), ("ore", 3, 1, None, 0), ("gas", 4, 1, 2, 9)], houses=("halcyon", "vael", "orsa"))
        play(g, [sail([0, 2, 6])], [sail([1, 2, 4])], [sail([3, 2, 4])])
        self.assertEqual((g.worlds[2]["owner"], g.worlds[2]["ships"]), (0, 2), "loses as many as the second force, not all of them")


class Scoring(unittest.TestCase):
    LINE = [(0, 3), (1, 2), (2, 1), (3, 0)]  # (orbit, mark now + drift) all meet at mark 6 after one round

    def aligned(self, owners, structures=None, **kw):
        ws = [("ore", o, (6 - DRIFT[o]) % 12, owners[o], 1, (structures or {}).get(o)) for o in range(len(owners))]
        return board(ws + [("gas", 4, 0, 0, 1), ("gas", 4, 3, 1, 1)], houses=("ismere", "orsa"), **kw)

    def test_triangle(self):
        self.assertEqual([tri(n) for n in range(6)], [0, 1, 3, 6, 10, 15])

    def test_conjunction_pays_by_strength(self):
        g = self.aligned([0, 0, 1, None])
        rep = play(g)
        self.assertEqual(rep["lines"], [{"worlds": [0, 1, 2, 3], "points": {"0": 3, "1": 1}}])
        self.assertEqual([h["radiance"] for h in g.houses], [3, 1])
        self.assertEqual(g.history, [[3, 1]])

    def test_two_worlds_are_not_a_conjunction(self):
        g = self.aligned([0, 0])
        self.assertEqual(play(g)["lines"], [])

    def test_lens_counts_twice(self):
        g = self.aligned([0, 0, 1], {0: "lens"})
        play(g)
        self.assertEqual([h["radiance"] for h in g.houses], [6, 1])

    def test_last_sky_counts_double(self):
        g = self.aligned([None, None, 0, 0, ], rounds=12, round_no=12)
        g.burned = 0
        rep = play(g)
        self.assertTrue(rep["final"])
        self.assertEqual(g.houses[0]["radiance"], 6)

    def test_turning_can_spoil_it(self):
        g = self.aligned([0, 0, 1])
        play(g, [], [turn([2, 1])])
        self.assertEqual([h["radiance"] for h in g.houses], [0, 0])


class DyingStar(unittest.TestCase):
    def test_it_swallows_orbits_on_schedule(self):
        for rounds, when in LENGTHS.items():
            g = deal(3, 2, rounds)
            seen = []
            while g.phase != "over":
                b = g.burned
                g.resolve(random.Random(1))
                if g.burned > b:
                    seen.append(g.round_no)
            self.assertEqual(tuple(seen), when)

    def test_worlds_burn_and_cinder_profits(self):
        g = board([("ore", 0, 3, 0, 4, "lens"), ("ore", 0, 7, 1, 4), ("ice", 3, 0, 0, 1), ("gas", 4, 9, 1, 1), ("gas", 4, 2, 1, 1)], round_no=5)
        rep = play(g)
        self.assertEqual(rep["burned"], [0, 1])
        self.assertEqual((g.worlds[0]["owner"], g.worlds[0]["ships"], g.worlds[0]["structure"]), (None, 0, None))
        self.assertEqual([h["radiance"] for h in g.houses], [0, 3])
        self.assertEqual([h["tally"]["burned"] for h in g.houses], [1, 1])
        self.assertEqual(g.worlds[3]["ships"] + g.worlds[4]["ships"], 6, "the Ashborn escape")
        self.assertEqual(g.worlds[2]["ships"], 1)
        g.resolve()
        with self.assertRaises(SovError):
            g.check_plan(1, [sail([3, 0, 1])])
        with self.assertRaises(SovError):
            g.check_plan(0, [turn([0, 1])])

    def test_exiles_come_back(self):
        g = board([("ore", 0, 3, 0, 4), ("ore", 3, 7, 1, 4), ("ice", 3, 0, 1, 0), ("gas", 4, 9, None, 0)], round_no=5)
        rep = play(g)
        self.assertEqual(rep["exiles"], [[0, 3]])
        self.assertEqual((g.worlds[3]["owner"], g.worlds[3]["ships"]), (0, 2))

    def test_the_dimmest_house_is_helped(self):
        g = board([("ore", 3, 3, 0, 4), ("ore", 3, 7, 1, 4)])
        g.houses[0]["radiance"] = 5
        g.houses[1]["stock"] = {"ore": 4, "ice": 2, "gas": 3}
        self.assertEqual(play(g)["gift"], [1, "ice", 2])
        self.assertEqual(g.houses[1]["stock"]["ice"], 4)
        g.resolve()
        g.houses[1]["radiance"] = 5
        self.assertIsNone(play(g)["gift"], "nobody is alone in last place")


class TheEnd(unittest.TestCase):
    def final(self, mandates=("admiral", "hermit"), ambitions=("magnate", "warlord")):
        g = board([("ore", 3, 0, 0, 4), ("ore", 3, 6, 1, 4), ("gas", 4, 0, 1, 0)], round_no=12, mandates=list(mandates), burned=2)
        for h, a in zip(g.houses, ambitions):
            h["ambition"] = a
        return g

    def test_goals_are_paid_once_at_the_end(self):
        g = self.final()
        g.houses[0]["stock"]["ore"] = 20
        play(g)
        self.assertEqual([h["radiance"] for h in g.houses], [0, 0])
        g.resolve()
        self.assertEqual(g.phase, "over")
        # tied on ships: 4 each. Outermost world: seat 1. Most resources: seat 0's secret ambition.
        self.assertEqual(g.houses[0]["bonus"], [["admiral", 4, False], ["magnate", AMBITION_POINTS, True]])
        self.assertEqual(g.houses[1]["bonus"], [["admiral", 4, False], ["hermit", MANDATE_POINTS, False]])
        self.assertEqual((g.winners, g.winner), ([1], "p1"))
        self.assertEqual(g.placings(), ["p1", "p0"])

    def test_nobody_wins_a_mandate_with_nothing(self):
        g = self.final(mandates=("warlord", "clockwright"))
        self.assertEqual((g.leaders("warlord"), g.leaders("clockwright")), ([], []))

    def test_every_mandate_can_be_scored(self):
        g = deal(3, 4)
        for key in MANDATES:
            self.assertEqual(len(g.mandate_scores(key)), 3)

    def test_ties_go_to_worlds_then_ships_then_shared(self):
        g = self.final(mandates=("warlord", "clockwright"), ambitions=("warlord", "clockwright"))
        play(g)
        g.resolve()
        self.assertEqual(g.winners, [1], "one more world")
        g = board([("ore", 3, 0, 0, 4), ("ore", 3, 6, 1, 4)], round_no=12, mandates=["warlord", "clockwright"], burned=2)
        for h in g.houses:
            h["ambition"] = "ashen"
        play(g)
        g.resolve()
        self.assertEqual(g.winners, [0, 1])


class Trading(unittest.TestCase):
    def setUp(self):
        self.g = board([("ore", 3, 0, 0, 3), ("ore", 3, 4, 1, 3), ("ice", 3, 8, 2, 3)], houses=("vael", "orsa", "cinder"), stock=3)

    def stock(self, s):
        return self.g.houses[s]["stock"]

    def test_offer_and_answer(self):
        i = self.g.offer("p0", 1, {"ore": 2}, {"ice": 1})
        with self.assertRaises(SovError):
            self.g.answer("p2", i, True)
        self.g.answer("p1", i, True)
        self.assertEqual((self.stock(0), self.stock(1)), ({"ore": 1, "ice": 4, "gas": 3}, {"ore": 5, "ice": 2, "gas": 3}))
        self.assertEqual(self.g.offers, [])
        with self.assertRaises(SovError):
            self.g.answer("p1", i, True)

    def test_open_offer_goes_to_the_first_taker(self):
        i = self.g.offer("p0", None, {"ore": 1}, {"gas": 1})
        self.g.answer("p1", i, False)
        self.assertEqual(len(self.g.offers), 1, "one House passing doesn't end it")
        self.g.answer("p2", i, True)
        self.assertEqual(self.stock(2)["ore"], 4)

    def test_withdraw_and_decline(self):
        i = self.g.offer("p0", 1, {"ore": 1}, {"gas": 1})
        self.g.answer("p0", i, False)
        i = self.g.offer("p0", 1, {"ore": 1}, {"gas": 1})
        self.g.answer("p1", i, False)
        self.assertEqual(self.g.offers, [])

    def test_you_cannot_trade_what_your_plan_needs(self):
        self.g.lock("p0", [forge([0, 3])])
        with self.assertRaises(SovError):
            self.g.offer("p0", 1, {"ore": 1}, {"gas": 1})
        with self.assertRaises(SovError):
            self.g.bank("p0", "ore", "gas")
        self.g.offer("p0", 1, {"ice": 1}, {"gas": 1})
        self.g.unlock("p0")
        self.g.bank("p0", "ice", "gas")
        self.assertEqual(self.g.offers, [], "an offer you can no longer keep disappears")

    def test_bank_rates(self):
        self.g.bank("p0", "ore", "gas")
        self.assertEqual(self.stock(0), {"ore": 0, "ice": 3, "gas": 4})
        self.g.bank("p1", "ore", "gas")
        self.assertEqual(self.stock(1), {"ore": 1, "ice": 3, "gas": 4})
        for bad in (("ore", "gas"), ("gas", "gas"), ("gold", "gas"), (None, None)):
            with self.assertRaises(SovError):
                self.g.bank("p0", *bad)

    def test_bad_offers(self):
        for to, give, get in [(0, {"ore": 1}, {"ice": 1}), (9, {"ore": 1}, {"ice": 1}), (True, {"ore": 1}, {"ice": 1}), ("1", {"ore": 1}, {"ice": 1}),
                              (1, {"ore": 9}, {"ice": 1}), (1, {}, {"ice": 1}), (1, {"ore": 1}, {}), (1, {"ore": 1}, {"ore": 2}), (1, {"ore": -1}, {"ice": 1}),
                              (1, {"ore": 1.5}, {"ice": 1}), (1, {"gold": 1}, {"ice": 1}), (1, None, None), (1, [["ore", 1]], {"ice": 1})]:
            with self.subTest(to=to, give=give, get=get), self.assertRaises(SovError):
                self.g.offer("p0", to, give, get)
        for _ in range(3):
            self.g.offer("p0", None, {"ore": 1}, {"ice": 1})
        with self.assertRaises(SovError):
            self.g.offer("p0", None, {"ore": 1}, {"ice": 1})

    def test_offers_lapse_with_the_round_and_stay_private(self):
        self.g.offer("p0", 1, {"ore": 1}, {"ice": 1})
        self.assertEqual([len(self.g.view(p)["offers"]) for p in ("p0", "p1", "p2", None)], [1, 1, 0, 0])
        play(self.g)
        self.assertEqual(self.g.offers, [])

    def test_ai_takes_a_good_deal_and_leaves_a_bad_one(self):
        self.g.houses[1]["ai"] = True
        self.g.offer("p0", 1, {"ore": 1}, {"ice": 3})
        self.assertEqual(len(self.g.offers), 1)
        self.g.offer("p0", 1, {"ore": 2}, {"ice": 1})
        self.assertEqual(self.stock(0)["ice"], 4)


class Secrets(unittest.TestCase):
    def setUp(self):
        self.g = deal(3, 5, houses=["nocturne", "vael", "korrin"])

    def test_plans_and_ambitions_are_private(self):
        me = self.g.held(0)[0]
        self.g.lock("p0", [forge([me["id"], 1])])
        for who in ("p1", None):
            v = self.g.view(who)
            self.assertNotIn("p0's plan", v)
            self.assertIsNone(v.get("plan"))
            self.assertNotIn('"ships"', json.dumps(v))
            self.assertTrue(v["houses"][0]["locked"])
            self.assertNotIn("ambition", v["houses"][0])
        self.assertEqual(self.g.view("p0")["plan"], [forge([me["id"], 1])])
        self.assertEqual(self.g.view("p0")["houses"][0]["ambition"], self.g.houses[0]["ambition"])
        self.assertNotIn("ambition", self.g.view("p0")["houses"][1])

    def test_nocturne_fleets_stay_veiled(self):
        me = self.g.held(0)[0]
        to = next(b for b in self.g.links_for(0)[me["id"]] if self.g.worlds[b]["owner"] is None)
        rep = play(self.g, [forge([me["id"], 1]), sail([me["id"], to, 2])])
        self.assertEqual(rep["moves"], [[0, me["id"], to, 2]])
        for who in ("p1", None):
            v = self.g.view(who)
            self.assertEqual({w[6] for w in v["worlds"] if w[5] == 0}, {-1})
            self.assertEqual(v["report"]["moves"], [[0, me["id"], to, -1]])
            self.assertEqual(v["report"]["forge"], [[0, me["id"], -1]])
            self.assertEqual(v["report"]["before"]["worlds"][me["id"]][1], -1)
            self.assertEqual(v["report"]["plans"]["0"], [{"c": "forge"}, {"c": "sail"}])
        mine = self.g.view("p0")
        self.assertEqual(mine["report"]["moves"][0][3], 2)
        self.g.mandates = ["admiral", "hermit"]
        self.assertEqual(self.g.view("p1")["standing"]["admiral"][0], -1)

    def test_everything_is_shown_at_the_end(self):
        while self.g.phase != "over":
            self.g.resolve(random.Random(2))
        v = self.g.view(None)
        self.assertTrue(all("ambition" in h for h in v["houses"]))
        self.assertTrue(all(w[6] >= 0 for w in v["worlds"]))


class People(unittest.TestCase):
    def test_leaving_and_taking_over(self):
        g = deal(3, 6)
        g.lock("p1", [])
        self.assertTrue(g.remove("p1"))
        self.assertEqual((g.houses[1]["ai"], g.plans), (True, {}))
        self.assertFalse(g.remove("p1"))
        with self.assertRaises(SovError):
            g.take_over(1, "p0", "P0")
        with self.assertRaises(SovError):
            g.take_over(2, "x", "X")
        for bad in (None, True, 7, -1, "1"):
            with self.assertRaises(SovError):
                g.take_over(bad, "x", "X")
        g.take_over(1, "x", "X")
        self.assertEqual((g.seat_of("x"), g.houses[1]["name"], g.houses[1]["left"]), (1, "X", False))

    def test_only_players_plan_and_only_while_planning(self):
        g = deal(2, 6)
        with self.assertRaises(SovError):
            g.lock("stranger", [])
        g.resolve(random.Random(0))
        with self.assertRaises(SovError):
            g.lock("p0", [])

    def test_all_in_waits_for_people_only(self):
        g = deal(3, 6, ai_seats=(2,))
        self.assertFalse(g.all_in({"p0", "p1"}))
        g.lock("p0", [])
        self.assertTrue(g.all_in({"p0"}), "someone who is away doesn't hold the table up")
        self.assertFalse(g.all_in({"p0", "p1"}))
        g.lock("p1", [])
        g.resolve(random.Random(0))
        self.assertFalse(g.all_in({"p0", "p1"}))
        g.ack("p0")
        g.ack("p1")
        self.assertTrue(g.all_in({"p0", "p1"}))

    def test_a_missed_round_still_harvests(self):
        g = deal(2, 6)
        g.resolve(random.Random(0))
        self.assertEqual({r[0] for r in g.report["harvest"]}, {0, 1})
        self.assertEqual(g.report["moves"], [])


class Computers(unittest.TestCase):
    def test_plans_are_always_legal_and_never_peek(self):
        for seed in range(4):
            g = deal(4, seed, houses=["nocturne", "vael", "orsa", "thessal"], ai_seats=range(4), level=seed % 3)
            rng = random.Random(seed)
            while g.phase != "over":
                if g.phase == "plan":
                    for s in range(1, 4):  # the same table with other Nocturne fleets and secrets must give the same plan
                        twin = Game.from_dict(json.loads(json.dumps(g.to_dict())))
                        for w in twin.worlds:
                            if w["owner"] == 0:
                                w["ships"] += 7
                        for h in twin.houses:
                            if h["seat"] != s:
                                h["ambition"] = "ashen"
                        twin.plans = {"0": [harvest(g.held(0)[0]["id"])]}
                        one, two = ai.plan(g, s, random.Random(9)), ai.plan(twin, s, random.Random(9))
                        self.assertEqual(one, two)
                        g.check_plan(s, one)
                    while g.thinkers():
                        g.think(rng)
                g.resolve(rng)


class WholeGames(unittest.TestCase):
    def test_random_games_keep_every_invariant(self):
        for seed in range(18):
            rng = random.Random(seed)
            g = deal(2 + seed % 5, seed, (8, 12, 16)[seed % 3], ai_seats=range(1, 6), level=0)
            while g.phase != "over":
                if g.phase == "plan":
                    if rng.random() < 0.5:
                        g.lock("p0", ai.plan(g, 0, rng))
                    if rng.random() < 0.3:
                        g = Game.from_dict(json.loads(json.dumps(g.to_dict())))  # a restart at any point changes nothing
                before = [h["radiance"] for h in g.houses]
                g.resolve(rng)
                self.check(g, before)
            self.assertTrue(g.winners)
            self.assertEqual(len(g.history), g.rounds)

    def check(self, g, before):
        for h, was in zip(g.houses, before):
            self.assertGreaterEqual(h["radiance"], was)
            self.assertTrue(all(0 <= v <= STOCK_CAP for v in h["stock"].values()), h["stock"])
            self.assertTrue(all(1 <= v <= MAX_CHARGE for v in h["charge"].values()))
            if g.phase != "over":
                self.assertTrue(g.held(h["seat"]), "nobody is ever knocked out")
        for w in g.worlds:
            self.assertGreaterEqual(w["ships"], 0)
            self.assertIsInstance(w["ships"], int)
            if w["owner"] is None or w["orbit"] < g.burned:
                self.assertEqual((w["owner"], w["ships"]), (None, 0))
        self.assertTrue(all(type(t) is int for t in g.turned) and len(g.turned) == ORBITS)
        for h in g.houses:
            text = json.dumps(g.view(h["pid"]))
            self.assertLess(len(text), 16_000, "views stay small")
        self.assertEqual(set(COMMANDS), set(g.houses[0]["charge"]))


if __name__ == "__main__":
    unittest.main()
