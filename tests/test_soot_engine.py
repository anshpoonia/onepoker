"""Soot's rules, one at a time, then whole games with everything accounted for after every move."""
import json
import random
import unittest
from collections import Counter

from games.soot import bot
from games.soot.engine import Game, SootError, fits
from games.soot.rules import (BUYERS, DEAREST, LINKS, RAIL_BEER, SPACES, START_MARKET, TILES, TOP_INCOME, buy_price, full_mat, income, sell_price,
                              space_for)
from games.soot.world import (ANY_TOWN, ANY_WORKS, BREWHOUSES, HAND, MARKETS, PLACES, PLOTS, PLOTS_AT, ROUNDS, TOWNS, TRADES, WAYS, WAYS_AT, WORKS,
                              deck_for, town_of)

A, B, C, D = "aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd"


def game(n=2, seed=1, left=2, era="canal", first=A, money=100, hand=None):
    """A game with A to move, plenty of money and a hand to suit."""
    g = Game.start([A, B, C, D][:n], rng=random.Random(seed))
    g.order.sort(key=lambda p: (p != first, p))
    g.round_no = 2
    g.left = left
    g.era = era
    g.log.clear()
    for s in g.seats.values():
        s.money = money
    if hand:
        g.seats[first].hand = list(hand) + ["c"] * (HAND - len(hand))
    for row in g.stalls.values():
        for x in row:
            x[:] = ["", False]
    return g


def put(g, at, pid, w, level=0, held=None, done=False):
    t = TILES[w][level]
    g.board[at] = [pid, w, level, 0 if done else t["holds"] if held is None else held, done]
    g.seats[pid].mat[w][level] -= 1


def join(g, pid, *ways):
    for w in ways:
        assert w in WAYS, w
        g.links[w] = pid
        g.seats[pid].links -= 1
    g._far = {}


def skip_to(g, pid, w, level):
    g.seats[pid].mat[w] = [0] * level + g.seats[pid].mat[w][level:]


class Case(unittest.TestCase):
    def no(self, text, fn, *args, **kw):
        g = fn.__self__
        before = json.dumps(g.to_dict())
        with self.assertRaises(SootError) as e:
            fn(*args, **kw)
        self.assertIn(text, str(e.exception))
        self.assertEqual(json.dumps(g.to_dict()), before, "a refused move changed something")


# ===================================================================== the valley and the numbers
class Tables(Case):
    def test_the_deck_runs_out_exactly_when_the_age_does(self):
        for n, rounds in ROUNDS.items():
            # one card each is set aside, and the very first turn is a single action
            self.assertEqual(len(deck_for(n)), n + n * (2 * rounds - 1))
            self.assertEqual(len(deck_for(n)), n * 2 * rounds)

    def test_every_plot_can_be_used_and_every_place_reached(self):
        self.assertTrue(all(set(p) <= set(WORKS) and p for p in PLOTS.values()))
        for era in "cr":
            seen, queue = {"add"}, ["add"]
            for p in queue:
                for w in WAYS_AT[p]:
                    if WAYS[w][1] in ("b", era):
                        for q in WAYS[w][0]:
                            if q not in seen:
                                seen.add(q)
                                queue.append(q)
            self.assertEqual(seen, set(PLACES))

    def test_income_gets_harder_to_raise(self):
        steps = Counter(income(s) for s in range(TOP_INCOME + 1))
        self.assertEqual([steps[k] for k in (-10, 0, 1, 10, 11, 20, 21, 29)], [1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual((income(0), income(10), income(TOP_INCOME)), (-10, 0, 30))
        for level in range(-10, 31):
            s = space_for(level)
            self.assertEqual(income(s), level)
            self.assertTrue(s == TOP_INCOME or income(s + 1) == level + 1)

    def test_market_prices(self):
        self.assertEqual([buy_price("coal", n) for n in (14, 13, 12, 11, 2, 1, 0)], [1, 1, 2, 2, 7, 7, 8])
        self.assertEqual([buy_price("iron", n) for n in (10, 9, 8, 1, 0)], [1, 1, 2, 5, 6])
        for k, size in SPACES.items():  # what you sell a cube for is what it would cost to buy back
            for n in range(size):
                self.assertEqual(sell_price(k, n), buy_price(k, n + 1))

    def test_the_first_works_come_down_with_the_canals(self):
        for w, rows in TILES.items():
            self.assertTrue(all(t["era"] == "" or t["era"] == "r" for t in rows[1:]), w)
            self.assertEqual([t["points"] > 0 for t in rows], [True] * len(rows))


class Setup(Case):
    def test_everybody_starts_level(self):
        for n in ROUNDS:
            g = Game.start([A, B, C, D][:n], rng=random.Random(3))
            self.assertEqual((g.left, g.era, g.round_no, g.coal, g.iron), (1, "canal", 1, START_MARKET["coal"], START_MARKET["iron"]))
            self.assertEqual({(s.money, s.income, len(s.hand), s.links) for s in g.seats.values()}, {(17, 0, HAND, LINKS)})
            self.assertEqual(len(g.discard), n)
            self.assertEqual(Counter(x[0] for row in g.stalls.values() for x in row if x[0]), Counter(w for w in BUYERS[n] if w))
            for m, row in MARKETS.items():
                if n < row[4]:
                    self.assertTrue(all(x == ["", False] for x in g.stalls[m]))

    def test_far_towns_have_cards_only_with_enough_players(self):
        self.assertNotIn("tar", deck_for(2) + deck_for(3))
        self.assertNotIn("pik", deck_for(2))
        self.assertTrue(set(TOWNS) <= set(deck_for(4)))
        self.assertFalse(set(BREWHOUSES) & set(deck_for(4)))

    def test_who_can_play(self):
        for ids in ([A], [A, A], [A, B, C, D, "eeeeeeee"], []):
            with self.assertRaises(SootError):
                Game.start(ids, rng=random.Random(1))
        with self.assertRaises(SootError):
            Game.start([A, B], rng=random.Random(1), houses={A: "crake", B: "crake"})
        g = Game.start([A, B], rng=random.Random(1), houses={B: "pell"})
        self.assertEqual(g.seats[B].house, "pell")
        self.assertNotEqual(g.seats[A].house, "pell")


# ===================================================================== building
class Building(Case):
    def test_which_cards_do(self):
        self.assertEqual([fits("add", "t", "add"), fits("add", "t", "loo"), fits(ANY_TOWN, "b", "add"), fits(ANY_TOWN, "b", "mal")], [True, False, True, False])
        self.assertEqual([fits("mt", "m", "loo"), fits("mt", "t", "add"), fits("mt", "g", "wit"), fits(ANY_WORKS, "g", "wit"), fits("b", "b", "mal")],
                         [None, None, False, None, None])

    def test_a_town_card_works_anywhere_but_a_works_card_needs_the_network(self):
        g = game(hand=["add", "i", "c"])
        put(g, "wet:0", A, "c")
        self.no("network", g.build, A, "c", "c", "gre:0")
        self.no("won't let you", g.build, A, "add", "c", "gre:0")
        g.build(A, "add", "m", "add:0")
        self.assertEqual(g.board["add:0"], [A, "m", 0, 0, False])
        self.assertEqual((g.seats[A].money, g.seats[A].spent, g.left), (89, 11, 1))
        self.assertNotIn("add", g.seats[A].hand)
        self.assertEqual(g.discard[-1], "add")

    def test_with_nothing_on_the_map_you_can_start_anywhere(self):
        g = game(hand=["b"])
        self.assertIsNone(g.network(A))
        g.build(A, "b", "b", "mal:0")
        self.assertEqual(g.network(A), {"mal"})

    def test_links_carry_the_network(self):
        g = game(hand=["b"])
        join(g, A, "qua-mon-bra")
        self.assertEqual(g.network(A), {"qua", "mon", "bra"})
        g.build(A, "b", "b", "mon:0")

    def test_a_brewhouse_in_the_fields_has_no_card(self):
        g = game(hand=[ANY_TOWN, ANY_WORKS])
        self.no("won't let you", g.build, A, ANY_TOWN, "b", "mal:0")
        put(g, "hob:1", A, "c")
        self.no("network", g.build, A, ANY_WORKS, "b", "mal:0")
        join(g, A, "cin-mal")
        g.build(A, ANY_WORKS, "b", "mal:0")
        self.assertNotIn(ANY_WORKS, g.discard, "wild cards don't go in the deck")

    def test_one_works_in_each_town_until_the_railways(self):
        g = game(hand=["add", "add"])
        put(g, "add:1", A, "t")
        self.no("only one works in each town", g.build, A, "add", "i", "add:2")
        g = game(hand=["add", "add"], era="rail")
        for w in "tm":
            skip_to(g, A, w, 1)
        put(g, "add:1", A, "t", 1)
        skip_to(g, A, "b", 1)
        g.build(A, "add", "b", "add:3")

    def test_other_people_do_not_count_towards_that(self):
        g = game(hand=["add"])
        put(g, "add:1", B, "t")
        g.build(A, "add", "m", "add:0")

    def test_a_plot_of_its_own_comes_first(self):
        g = game(hand=["wet", "wet"], era="rail")
        skip_to(g, A, "c", 1)
        self.no("just for a colliery", g.build, A, "wet", "c", "wet:1")
        g.build(A, "wet", "c", "wet:0")
        g.build(A, "wet", "c", "wet:1")

    def test_the_lowest_level_comes_first_and_each_age_has_its_own(self):
        g = game(hand=["cin"], era="rail")
        self.no("canal age", g.build, A, "cin", "c", "cin:0")
        g = game(hand=["wit"])
        skip_to(g, A, "g", 2)
        self.no("railways", g.build, A, "wit", "g", "wit:1")
        g = game(hand=["cin"])
        g.seats[A].mat["c"] = [0] * len(TILES["c"])
        self.no("every colliery", g.build, A, "cin", "c", "cin:0")

    def test_money(self):
        g = game(hand=["add"], money=10)
        self.no("£11, and you have £10", g.build, A, "add", "m", "add:0")

    def test_nonsense(self):
        g = game(hand=["add"])
        for args in (("add", "c", "add:0"), ("add", "m", "add:9"), ("add", "z", "add:0"), ("add", None, "add:0"), ("add", "m", None), ("add", "m", ["add:0"]),
                     ("add", ["m"], "add:0"), ("add", "m", "nor:0")):
            self.no("can't be built", g.build, A, *args)
        for card in ("loo", None, 3, ["add"], "?"):
            self.no("takes a card", g.build, A, card, "m", "add:0")
        for src in ("wet:0", [1], ["x" * 9], ["a"] * 9, {"a": 1}):
            self.no("take it from", g.build, A, "add", "m", "add:0", src)


class Overbuilding(Case):
    def test_your_own(self):
        g = game(hand=["cin", "cin"])
        put(g, "cin:0", A, "c", 0, done=True)
        g.seats[A].mat["c"][0] = 1
        self.no("standing there", g.build, A, "cin", "c", "cin:0")  # the same level isn't an improvement
        skip_to(g, A, "c", 1)
        g.build(A, "cin", "c", "cin:0")
        self.assertEqual(g.board["cin:0"][:3], [A, "c", 1])
        g.seats[A].hand[0] = "sta"
        put(g, "sta:1", A, "t", 0, done=True)
        self.no("standing there", g.build, A, "sta", "i", "sta:1")  # and it has to be the same kind of works

    def test_somebody_elses_only_when_there_is_no_coal_anywhere(self):
        g = game(hand=["cin", "cin"])
        put(g, "cin:0", B, "c", 0, done=True)
        skip_to(g, A, "c", 1)
        self.no("standing there", g.build, A, "cin", "c", "cin:0")  # there's coal on the market
        g.coal = 0
        put(g, "wet:0", B, "c", 1)
        self.no("standing there", g.build, A, "cin", "c", "cin:0")  # there's coal in the hills
        g.board["wet:0"][3:] = [0, True]
        g.build(A, "cin", "c", "cin:0")
        self.assertEqual(g.board["cin:0"][:3], [A, "c", 1])

    def test_never_somebody_elses_mill(self):
        g = game(hand=["loo"])
        put(g, "loo:0", B, "m", 0, done=True)
        put(g, "loo:1", B, "m", 0, done=True)
        skip_to(g, A, "m", 1)
        join(g, A, "nor-hag", "hag-loo")
        self.no("standing there", g.build, A, "loo", "m", "loo:0")

    def test_not_if_it_would_give_you_two_in_a_town(self):
        g = game(hand=["cin"])
        put(g, "cin:0", B, "c", 0, done=True)
        put(g, "cin:2", A, "t")
        skip_to(g, A, "c", 1)
        g.coal = 0
        self.no("only one works", g.build, A, "cin", "c", "cin:0")


# ===================================================================== coal, iron and beer
class Fetching(Case):
    def test_coal_needs_a_way_there(self):
        g = game(hand=["add", "add"])
        self.no("no way to get coal", g.build, A, "add", "t", "add:1")
        put(g, "wet:0", B, "c")
        self.no("no way to get coal", g.build, A, "add", "t", "add:1")
        join(g, B, "wet-gre", "gre-add")
        g.build(A, "add", "t", "add:1")
        self.assertEqual(g.board["wet:0"][3], 1)
        self.assertEqual(g.seats[A].money, 93, "somebody else's coal is free")

    def test_nearest_coal_first(self):
        g = game(hand=["add"])
        put(g, "wet:0", A, "c")
        put(g, "gre:0", B, "c")
        join(g, B, "wet-gre", "gre-add")
        g.build(A, "add", "t", "add:1", ["wet:0"])  # you can ask, but nearer coal goes first
        self.assertEqual((g.board["gre:0"][3], g.board["wet:0"][3]), (1, 2))

    def test_equally_near_coal_is_your_choice(self):
        for want, left in ((None, (1, 2)), (["cin:0"], (2, 1))):
            g = game(hand=["add"])
            put(g, "gre:0", A, "c")
            put(g, "cin:0", B, "c")
            join(g, B, "gre-add", "add-cin")
            g.build(A, "add", "t", "add:1", want)
            self.assertEqual((g.board["gre:0"][3], g.board["cin:0"][3]), left)

    def test_market_coal_needs_a_market(self):
        g = game(hand=["cin"])
        join(g, B, "ket-cin")
        g.coal = 5
        g.build(A, "cin", "t", "cin:2")
        self.assertEqual((g.coal, g.seats[A].money), (4, 100 - 7 - buy_price("coal", 5)))

    def test_with_none_left_coal_costs_the_most(self):
        g = game(hand=["cin"])
        join(g, B, "ket-cin")
        g.coal = 0
        g.build(A, "cin", "t", "cin:2")
        self.assertEqual((g.coal, g.seats[A].money), (0, 93 - DEAREST["coal"]))

    def test_the_second_piece_can_come_from_further_away(self):
        g = game(hand=["wit"], era="rail")
        skip_to(g, A, "g", 1)  # takes 2 coal
        put(g, "dun:0", B, "g", 0)
        put(g, "hob:1", B, "c", 1, held=1)
        join(g, B, "wit-hob", "hob-sal", "mal-sal", "ket-mal")
        g.coal = 14
        g.build(A, "wit", "g", "wit:1")
        self.assertEqual((g.board["hob:1"][3:], g.coal, g.seats[A].money), ([0, True], 13, 100 - 10 - 1))

    def test_iron_turns_up_anywhere_and_yours_goes_first(self):
        g = game(hand=["cin"])
        put(g, "pik:0", B, "i")
        put(g, "bra:0", A, "i", held=1)
        g.seats[A].hand[0] = "wit"
        g.build(A, "wit", "b", "wit:0")
        self.assertEqual((g.board["bra:0"][3:], g.board["pik:0"][3], g.iron), ([0, True], 4, START_MARKET["iron"]))
        self.assertEqual(g.seats[A].space, 10 + TILES["i"][0]["income"], "the last of it raises its owner's income")

    def test_whose_iron_is_your_choice(self):
        g = game(hand=["wit"])
        put(g, "pik:0", B, "i")
        put(g, "bra:0", A, "i")
        g.build(A, "wit", "b", "wit:0", ["pik:0"])
        self.assertEqual((g.board["bra:0"][3], g.board["pik:0"][3]), (4, 3))

    def test_using_up_somebody_elses_pays_them(self):
        g = game(hand=["wit"])
        put(g, "pik:0", B, "i", held=1)
        g.build(A, "wit", "b", "wit:0")
        self.assertEqual((g.seats[B].space, g.board["pik:0"][4]), (10 + TILES["i"][0]["income"], True))

    def test_new_iron_goes_to_market_dear_end_first(self):
        g = game(hand=["cin"])
        put(g, "cin:0", B, "c")
        g.iron = 1
        g.build(A, "cin", "i", "cin:1")
        self.assertEqual((g.iron, g.board["cin:1"]), (5, [A, "i", 0, 0, True]))
        self.assertEqual(g.seats[A].money, 100 - 6 + sum(sell_price("iron", n) for n in (1, 2, 3, 4)))
        self.assertEqual(g.seats[A].spent, 6, "what you're paid doesn't make you a smaller spender")

    def test_the_market_takes_only_what_it_has_room_for(self):
        g = game(hand=["cin"])
        put(g, "cin:0", B, "c")
        g.iron = 9
        g.build(A, "cin", "i", "cin:1")
        self.assertEqual((g.iron, g.board["cin:1"][3:]), (10, [3, False]))

    def test_new_coal_only_sells_if_there_is_a_way_to_market(self):
        g = game(hand=["cin", "gre"])
        g.coal = 10
        g.build(A, "gre", "c", "gre:0")
        self.assertEqual((g.coal, g.board["gre:0"][3]), (10, 2))
        join(g, B, "ket-cin")
        g.build(A, "cin", "c", "cin:0")
        self.assertEqual((g.coal, g.board["cin:0"][3:]), (12, [0, True]))
        self.assertEqual(g.board["gre:0"][3], 2, "older coal stays where it is")


# ===================================================================== links
class Links(Case):
    def test_canals(self):
        g = game(hand=["c", "c"])
        g.link(A, "c", ["gre-add"])
        self.assertEqual((g.links, g.seats[A].money, g.seats[A].links), ({"gre-add": A}, 97, LINKS - 1))
        self.no("joined those up", g.link, A, "c", ["gre-add"])
        self.no("doesn't touch", g.link, A, "c", ["orr-tar"])
        self.no("No canal", g.link, A, "c", ["hag-gre"])
        self.no("one at a time", g.link, A, "c", ["add-hob", "add-cin"])
        g.link(A, "c", ["add-hob"])

    def test_railways_burn_coal(self):
        g = game(hand=["c"], era="rail")
        self.no("no way to get coal", g.link, A, "c", ["gre-add"])
        put(g, "gre:0", B, "c", 1)
        self.no("No railway", g.link, A, "c", ["mos-qua"])
        g.link(A, "c", ["gre-add"])
        self.assertEqual((g.board["gre:0"][3], g.seats[A].money), (2, 95))

    def test_a_railway_to_a_market_can_buy_there(self):
        g = game(hand=["c"], era="rail")
        g.link(A, "c", ["ket-cin"])
        self.assertEqual((g.seats[A].money, g.coal), (100 - 5 - 1, 12))

    def test_two_at_once(self):
        g = game(hand=["c"], era="rail")
        self.no("enough beer", g.link, A, "c", ["ket-cin", "add-cin"])
        put(g, "pik:0", A, "i", 1)
        put(g, "mos:2", A, "b", 1, held=2)
        self.no("doesn't touch", g.link, A, "c", ["ket-cin", "add-cin"])
        del g.board["pik:0"], g.board["mos:2"]
        put(g, "loo:2", A, "b", 1, held=2)
        self.no("doesn't touch", g.link, A, "c", ["add-cin", "ket-cin"][::-1])
        put(g, "add:1", B, "t", 1)
        join(g, B, "ket-cin")
        g.board["cin:2"] = [A, "t", 1, 0, False]
        g.link(A, "c", ["add-cin", "add-hob"])  # the second one carries on from the first
        self.assertEqual((g.seats[A].money, g.board["loo:2"][3], g.coal), (100 - 15 - 1 - 2 + 0, 1, 11))
        self.assertEqual((g.links["add-hob"], g.left), (A, 1))

    def test_somebody_elses_beer_has_to_reach_the_second_railway(self):
        g = game(hand=["c", "c"], era="rail")
        put(g, "hag:0", B, "b", 1, held=2)
        self.no("enough beer", g.link, A, "c", ["ket-cin", "add-cin"])
        join(g, B, "hag-loo", "loo-add")
        g.link(A, "c", ["ket-cin", "add-cin"])
        self.assertEqual(g.board["hag:0"][3], 1)

    def test_running_out(self):
        g = game(hand=["c"])
        g.seats[A].links = 0
        self.no("no links left", g.link, A, "c", ["gre-add"])

    def test_nonsense(self):
        g = game(hand=["c"])
        for ways in (None, [], "gre-add", ["nowhere"], [1], ["gre-add"] * 2, ["gre-add", "add-cin", "add-hob"], [["gre-add"]]):
            self.no("Pick a way", g.link, A, "c", ways)

    def test_a_link_past_three_places(self):
        g = game(hand=["c"])
        g.link(A, "c", ["qua-mon-bra"])
        self.assertEqual(g.reach(["qua"]), {"qua": 0, "mon": 1, "bra": 1})


# ===================================================================== developing, selling, borrowing, scouting
class Developing(Case):
    def test_one_or_two(self):
        g = game(hand=["c", "c"])
        g.iron = 10
        g.develop(A, "c", ["i"])
        self.assertEqual((g.seats[A].mat["i"], g.seats[A].money), ([0, 2, 2], 99))
        g.develop(A, "c", ["i", "m"])
        self.assertEqual((g.seats[A].mat["i"], g.seats[A].mat["m"][0], g.seats[A].money, g.left), ([0, 1, 2], 2, 99 - 1 - 2, 0))

    def test_some_things_cannot_be_skipped(self):
        g = game(hand=["c"])
        self.no("can't be skipped", g.develop, A, "c", ["g"])
        skip_to(g, A, "g", 1)
        self.no("can't be skipped", g.develop, A, "c", ["g", "g"])
        g.develop(A, "c", ["g"])

    def test_nonsense(self):
        g = game(hand=["c"])
        for works in (None, [], ["z"], "c", ["c"] * 3, [["c"]]):
            self.no("Pick one or two", g.develop, A, "c", works)
        g.seats[A].mat["c"] = [0, 0, 0, 1]
        self.no("no collieries left", g.develop, A, "c", ["c", "c"])


class Selling(Case):
    def mill(self, n=2, **kw):
        g = game(n, hand=["c", "c"], **kw)
        put(g, "loo:0", A, "m")
        join(g, B, "nor-hag", "hag-loo")
        g.stalls["nor"] = [["m", True], ["t", True]]
        return g

    def test_to_a_buyer_with_their_own_beer(self):
        g = self.mill()
        g.sell(A, "c", "loo:0", "nor:0")
        self.assertEqual((g.board["loo:0"][4], g.stalls["nor"][0], g.seats[A].space, g.left), (True, ["m", False], 15, 1))
        self.assertEqual((g.todo, g.legal_for(A)["kind"]), (["develop"], "favour"))
        self.no("Finish what", g.loan, A, "c")
        self.no("can't be skipped", g.favour, A, "g")
        g.favour(A, "m")
        self.assertEqual((g.seats[A].mat["m"][0], g.todo), (1, []))

    def test_a_favour_can_be_turned_down(self):
        g = self.mill()
        g.sell(A, "c", "loo:0", "nor:0")
        g.favour(A, None)
        self.assertEqual(g.seats[A].mat["m"][0], 2)
        self.no("Nobody owes", g.favour, A, "m")

    def test_who_buys_what(self):
        g = self.mill()
        self.no("aren't buying that", g.sell, A, "c", "loo:0", "nor:1")
        g.stalls["nor"] = [["g", True], ["t", True]]
        self.no("Nobody you can reach", g.sell, A, "c", "loo:0", "nor:0")
        g.stalls["nor"] = [["*", True], ["t", True]]
        g.sell(A, "c", "loo:0", "nor:0")

    def test_there_has_to_be_a_way(self):
        g = self.mill()
        g.links.pop("hag-loo")
        g._far = {}
        self.no("Nobody you can reach", g.sell, A, "c", "loo:0", "nor:0")

    def test_whose_beer(self):
        g = self.mill()
        g.stalls["nor"][0][1] = False
        self.no("enough beer", g.sell, A, "c", "loo:0", "nor:0")
        put(g, "tam:2", B, "b")
        self.no("enough beer", g.sell, A, "c", "loo:0", "nor:0")  # theirs would have to be joined up
        put(g, "tar:3", A, "b")
        g.sell(A, "c", "loo:0", "nor:0")  # yours needn't be
        self.assertEqual((g.board["tar:3"][3:], g.todo), ([0, True], []))

    def test_you_choose_the_beer(self):
        g = self.mill()
        put(g, "hag:0", B, "b")
        put(g, "tar:3", A, "b")
        g.sell(A, "c", "loo:0", "nor:0", ["hag:0"])
        self.assertEqual((g.board["hag:0"][4], g.stalls["nor"][0][1], g.board["tar:3"][3]), (True, True, 1))

    def test_as_much_as_you_like_on_one_card(self):
        g = self.mill()
        put(g, "hag:0", A, "m")
        put(g, "tar:3", A, "b")
        g.sell(A, "c", "loo:0", "nor:0")
        g.favour(A, None)
        cards = len(g.seats[A].hand)
        g.sell(A, None, "hag:0", "nor:0")
        self.assertEqual((g.board["hag:0"][4], g.left, len(g.seats[A].hand)), (True, 1, cards))
        self.no("nothing of yours", g.sell, A, None, "hag:0", "nor:0")

    def test_selling_ends_with_the_next_thing_you_do(self):
        g = self.mill()
        put(g, "hag:0", A, "m")
        put(g, "tar:3", A, "b")
        g.sell(A, "c", "loo:0", "nor:0")
        g.favour(A, None)
        g.loan(A, "c")
        self.no("had your actions", g.sell, A, "c", "hag:0", "nor:0")

    def test_two_beers_from_two_places(self):
        g = game(hand=["c"], era="rail")
        skip_to(g, A, "g", 2)
        put(g, "wit:1", A, "g", 2)
        join(g, B, "wit-hob", "hob-sal", "mal-sal", "ket-mal")
        g.stalls["ket"] = [["g", True], ["", False]]
        self.no("enough beer", g.sell, A, "c", "wit:1", "ket:0")
        put(g, "tar:3", A, "b", 1, held=1)
        g.sell(A, "c", "wit:1", "ket:0")
        self.assertEqual((g.stalls["ket"][0][1], g.board["tar:3"][4], g.seats[A].money), (False, True, 106))

    def test_what_each_market_adds(self):
        for m, ways, at, want in (("ket", ["ket-cin"], "cin:2", ("money", 106)), ("wes", ["wes-sta"], "sta:2", ("space", 10 + 5 + 2)),
                                  ("fen", ["fen-tam"], "tam:0", ("points", 3)), ("gat", ["gat-tar"], "tar:1", ("points", 4))):
            g = game(4, hand=["c"])
            put(g, at, A, "t")
            join(g, B, *ways)
            g.stalls[m][0] = ["t", True]
            g.sell(A, "c", at, f"{m}:0")
            self.assertEqual(getattr(g.seats[A], want[0]), want[1], m)

    def test_some_goods_sell_without_a_drink(self):
        g = game(hand=["c"])
        put(g, "cin:2", A, "t", 2)
        join(g, B, "ket-cin")
        g.stalls["ket"][0] = ["*", True]
        g.sell(A, "c", "cin:2", "ket:0")
        self.assertEqual((g.stalls["ket"][0][1], g.seats[A].money), (True, 100))

    def test_nonsense(self):
        g = self.mill()
        for at in ("nowhere", None, ["loo:0"], "hag:0", 4):
            self.no("", g.sell, A, "c", at, "nor:0")
        for stall in ("nor:5", None, 3, ["nor:0"], "nor"):
            self.no("aren't buying", g.sell, A, "c", "loo:0", stall)
        put(g, "wet:0", A, "c")
        self.no("nothing of yours", g.sell, A, "c", "wet:0", "nor:0")


class Money(Case):
    def test_borrowing(self):
        g = game(hand=["c", "c"], money=0)
        g.seats[A].space = 25  # £8 a round
        g.loan(A, "c")
        self.assertEqual((g.seats[A].money, g.seats[A].income, g.seats[A].space, g.seats[A].spent), (30, 5, 20, 0))

    def test_there_is_a_limit(self):
        g = game(hand=["c", "c"])
        g.seats[A].space = 3
        g.loan(A, "c")
        self.assertEqual(g.seats[A].income, -10)
        self.no("lend you any more", g.loan, A, "c")

    def test_scouting(self):
        g = game(hand=["add", "loo", "b"])
        g.scout(A, ["add", "loo", "b"])
        hand = g.seats[A].hand
        self.assertEqual((len(hand), hand[-2:], g.left), (7, [ANY_TOWN, ANY_WORKS], 1))
        self.no("Use the wild card", g.scout, A, ["c", "c", "c"])

    def test_scouting_nonsense(self):
        g = game(hand=["add", "loo", "b"])
        for cards in (None, [], ["add"], ["add", "loo"], ["add", "loo", "b", "c"], [1, 2, 3], "add"):
            self.no("three cards", g.scout, A, cards)
        self.no("don't have that card", g.scout, A, ["add", "add", "loo"])

    def test_letting_an_action_go(self):
        g = game(hand=["add"])
        g.rest(A, "add")
        self.assertEqual((g.left, g.discard[-1], g.seats[A].money), (1, "add", 100))


# ===================================================================== turns, rounds and ages
class Turns(Case):
    def end(self, g, spend=None):
        """Everybody lets their turn go by; ``spend`` says what each is down as having spent."""
        for _ in g.order:
            p = g.current
            while g.left:
                g.rest(p, g.seats[p].hand[0])
            if spend:
                g.seats[p].spent = spend[p]
            g.done(p)

    def test_one_action_first_and_two_after_that(self):
        g = Game.start([A, B], rng=random.Random(2))
        self.assertEqual(g.left, 1)
        self.end(g)
        self.assertEqual((g.round_no, g.left), (2, 2))

    def test_your_turn_only(self):
        g = game(hand=["c"])
        self.no("isn't your turn", g.rest, B, g.seats[B].hand[0])
        self.no("still have 2 actions", g.done, A)
        g.rest(A, "c")
        self.no("still have 1 action", g.done, A)

    def test_hands_fill_up_after_the_turn(self):
        g = game()
        n = len(g.deck)
        for _ in range(2):
            g.rest(A, g.seats[A].hand[0])
        self.assertEqual(len(g.seats[A].hand), 6)
        g.done(A)
        self.assertEqual((len(g.seats[A].hand), len(g.deck), g.current), (8, n - 2, B))

    def test_the_smallest_spender_goes_first(self):
        g = game(4)
        self.end(g, {A: 20, B: 5, C: 5, D: 0})
        self.assertEqual(g.order, [D, B, C, A])
        self.assertEqual({s.spent for s in g.seats.values()}, {0})

    def test_income_every_round(self):
        g = game()
        g.seats[A].space, g.seats[B].space = 20, 7
        self.end(g)
        self.assertEqual((g.seats[A].money, g.seats[B].money), (105, 97))

    def test_paying_up_by_selling_something_off(self):
        g = game(money=0)
        g.seats[A].space = 4  # owes £6
        put(g, "loo:0", A, "m")
        put(g, "gre:0", A, "c")
        self.end(g)
        self.assertEqual((g.debts, g.current, g.round_no), ([A], A, 2))
        legal = g.legal_for(A)
        self.assertEqual((legal["kind"], legal["owes"], legal["sell"]), ("debt", 6, {"loo:0": 5, "gre:0": 2}))
        self.no("Settle what you owe", g.rest, A, g.seats[A].hand[0])
        self.no("one of your own", g.liquidate, A, "add:0")
        g.liquidate(A, "loo:0")
        self.assertEqual((g.debts, g.seats[A].money), ([A], 5))
        g.liquidate(A, "gre:0")
        self.assertEqual((g.debts, g.seats[A].money, g.round_no, g.board), ([], 1, 3, {}))
        self.no("don't owe", g.liquidate, g.current, "gre:0")

    def test_with_nothing_to_sell_it_costs_points(self):
        g = game(money=0)
        g.seats[A].space, g.seats[A].points = 4, 4
        self.end(g)
        self.assertEqual((g.seats[A].points, g.seats[A].money, g.seats[A].tally["debts"], g.round_no), (0, 0, -4, 3))

    def test_the_canals_give_way_to_railways(self):
        g = game()
        g.round_no = ROUNDS[2]
        put(g, "loo:0", A, "m", 0, done=True)
        put(g, "gre:0", A, "c", 1, done=True)
        put(g, "add:0", B, "m", 1)
        put(g, "wit:0", B, "b", 0)
        join(g, A, "gre-add", "hag-loo")
        join(g, B, "nor-hag")
        g.stalls["nor"][0] = ["m", False]
        g.deck = []
        for s in g.seats.values():
            s.hand = s.hand[:2]
        cards = Counter(g.discard) + Counter(c for s in g.seats.values() for c in s.hand)
        self.end(g)
        # A: gre-add touches a finished level 2 colliery (2), hag-loo a finished mill (1); then the two works themselves
        self.assertEqual(g.scores[0]["rows"][A], {"links": 3, "works": TILES["m"][0]["points"] + TILES["c"][1]["points"]})
        self.assertEqual(g.scores[0]["rows"][B], {"links": 2, "works": 0})  # a market is worth 2 to a link, unsold goods nothing
        self.assertEqual((g.era, g.round_no, g.left, g.links), ("rail", 1, 2, {}))
        self.assertEqual(set(g.board), {"gre:0", "add:0"}, "level 1 works come down, whoever's they are")
        self.assertEqual(g.stalls["nor"][0], ["m", True])
        self.assertEqual({s.links for s in g.seats.values()}, {LINKS})
        self.assertEqual(Counter(g.deck) + Counter(c for s in g.seats.values() for c in s.hand), cards)
        self.assertEqual(g.seats[A].money, 100, "income still comes in after the last round of canals")

    def test_breweries_hold_twice_as_much_by_rail(self):
        g = game(hand=["wit"], era="rail")
        skip_to(g, A, "b", 1)
        g.build(A, "wit", "b", "wit:0")
        self.assertEqual(g.board["wit:0"][3], RAIL_BEER)

    def test_the_end(self):
        g = game(era="rail")
        g.scores = [{"era": "canal", "rows": {A: {"links": 0, "works": 0}, B: {"links": 0, "works": 0}}}]
        g.round_no = ROUNDS[2]
        put(g, "gre:0", B, "c", 1, done=True)
        g.seats[A].space = 40
        self.end(g)
        self.assertEqual((g.phase, g.winner, g.seats[A].money), ("over", B, 100), "no income after the very last round")
        self.no("over", g.rest, A, "c")
        self.assertEqual(g.view(A)["table"][0]["id"], B)

    def test_ties_go_to_income_then_money(self):
        g = game(3, era="rail")
        g.round_no = ROUNDS[3]
        g.seats[B].space = 30
        g.seats[C].space, g.seats[C].money = 30, 101
        self.end(g)
        self.assertEqual(g.placings(), [C, B, A])


class Undoing(Case):
    def test_all_the_way_back(self):
        g = Game.start([A, B], rng=random.Random(5))
        g.order, g.round_no, g.left = [A, B], 2, 2
        g.seats[A].hand[:2] = ["cin", "c"]
        start = {k: v for k, v in g.to_dict().items() if k not in ("seq",)}
        start = json.loads(json.dumps(start))
        g.build(A, "cin", "c", "cin:0")
        g.link(A, "c", ["ket-cin"])
        self.assertEqual(g.legal_for(A)["undo"], 2)
        seq = g.seq
        g.undo(A)
        g.undo(A)
        self.assertGreater(g.seq, seq)
        now = json.loads(json.dumps({k: v for k, v in g.to_dict().items() if k not in ("seq",)}))
        self.assertEqual(now, start)
        self.no("nothing to take back", g.undo, A)

    def test_not_past_the_end_of_your_turn(self):
        g = game()
        for _ in range(2):
            g.rest(A, g.seats[A].hand[0])
        g.done(A)
        self.no("isn't your turn", g.undo, A)
        self.no("nothing to take back", g.undo, B)

    def test_routes_are_forgotten_too(self):
        g = game(hand=["c", "cin"])
        g.link(A, "c", ["ket-cin"])
        self.assertIn("ket", g.reach(["cin"]))
        g.undo(A)
        self.assertNotIn("ket", g.reach(["cin"]))


# ===================================================================== whole games
def everything(t, g):
    """Nothing has appeared or vanished, and nothing breaks a rule of the board."""
    n = len(g.order)
    t.assertEqual(sorted(g.order), sorted(g.seats))
    if g.phase != "over":
        cards = Counter(g.deck) + Counter(g.discard) + Counter(c for s in g.seats.values() for c in s.hand if c[0] != "*")
        t.assertEqual(cards, Counter(deck_for(n)))
    t.assertTrue(0 <= g.coal <= SPACES["coal"] and 0 <= g.iron <= SPACES["iron"])
    towns = Counter()
    for at, (who, w, level, held, done) in g.board.items():
        tile = TILES[w][level]
        t.assertIn(w, PLOTS[at])
        t.assertNotEqual(tile["era"], "r" if g.era == "canal" else "c")
        t.assertTrue(0 <= held <= tile["holds"] * (RAIL_BEER if w == "b" else 1))
        if w not in TRADES:
            t.assertEqual(done, held == 0)
        towns[who, town_of(at)] += 1
    if g.era == "canal":
        t.assertTrue(all(k == 1 for k in towns.values()))
    for w in g.links:
        t.assertIn(WAYS[w][1], "bc" if g.era == "canal" else "br")
    for p, s in g.seats.items():
        t.assertGreaterEqual(s.money, 0)
        t.assertGreaterEqual(s.points, 0)
        t.assertLessEqual(len(s.hand), HAND)
        t.assertTrue(0 <= s.space <= TOP_INCOME)
        t.assertEqual(s.links + sum(x == p for x in g.links.values()), LINKS)
        t.assertEqual(s.points, sum(s.tally.values()))
        for w, row in s.mat.items():
            for level, k in enumerate(row):
                t.assertTrue(0 <= k and k + sum(x[:3] == [p, w, level] for x in g.board.values()) <= TILES[w][level]["n"])


class WholeGames(Case):
    def play(self, n, seed, skill=1):
        g = Game.start([A, B, C, D][:n], rng=random.Random(seed), bots={p: skill for p in [A, B, C, D][:n]})
        bot.SEED.seed(seed)
        turns = 0
        while g.phase != "over":
            left = g.left
            g.auto_move()
            everything(self, g)
            turns += left > g.left
            self.assertLess(g.seq, 900)
        return g

    def test_two(self):
        for seed in range(3):
            g = self.play(2, seed)
            self.assertFalse(g.deck or any(s.hand for s in g.seats.values()), "every card gets used")

    def test_three(self):
        for seed in range(2):
            self.play(3, seed)

    def test_four(self):
        for seed in range(2):
            self.play(4, seed, skill=2)

    def test_every_offer_is_real_and_everything_else_is_refused(self):
        """At many moments of real games, try every build and link there is: exactly the offered ones work, at the price offered."""
        rng = random.Random(9)
        tried = Counter()
        for n, seed in ((2, 1), (3, 2), (4, 3)):
            g = Game.start([A, B, C, D][:n], rng=random.Random(seed), bots={p: 1 for p in [A, B, C, D][:n]})
            while g.phase != "over":
                if g.left and not g.todo and not g.debts and rng.random() < 0.1:
                    self.check_offers(g, tried)
                g.auto_move()
        self.assertGreater(min(tried[k] for k in ("build", "link", "pair", "sell", "develop")), 5, tried)

    def check_offers(self, g, tried):
        p = g.current
        s = g.seats[p]
        s.money += 25  # so that more things are possible
        legal = g.legal_for(p)

        def attempt(name, *args):
            t = g.copy()
            before = t.seats[p].money
            try:
                getattr(t, name)(p, *args)
            except SootError:
                return None
            return before - t.seats[p].money, t.seats[p].spent - s.spent
        for w in WORKS:
            for at, kinds in PLOTS.items():
                if w not in kinds:
                    continue
                o = legal["build"][w].get(at)
                for c in set(s.hand):
                    ok = attempt("build", c, w, at)
                    offered = isinstance(o, list) and c in o[1] and o[0] <= s.money
                    self.assertEqual(ok is not None, offered, (w, at, c, o))
                    if ok:
                        self.assertEqual(ok[1], o[0])
                        tried["build"] += 1
        card = s.hand[0]
        for w in WAYS:
            o = legal["link"].get(w)
            ok = attempt("link", card, [w])
            self.assertEqual(ok is not None, isinstance(o, int) and o <= s.money, (w, o))
            tried["link"] += ok is not None
        if g.era == "rail":
            for a in list(legal["link"])[:6]:
                for b in WAYS:
                    o = legal["pairs"].get(a, {}).get(b)
                    ok = attempt("link", card, [a, b])
                    self.assertEqual(ok is not None, o is not None and o <= s.money, (a, b, o))
                    tried["pair"] += ok is not None
        stalls = [f"{m}:{i}" for m, row in g.stalls.items() for i in range(len(row))]
        for at, o in legal["sell"].items():
            for stall in stalls:
                ok = attempt("sell", card, at, stall)
                self.assertEqual(ok is not None, stall in o["to"] and o["have"] + o["to"][stall] >= o["need"])
                tried["sell"] += ok is not None
        for w in WORKS:
            ok = attempt("develop", card, [w])
            self.assertEqual(ok is not None, w in legal["develop"] and legal["iron"][0] <= s.money)
            tried["develop"] += ok is not None
        self.assertEqual(attempt("loan", card) is not None, legal["loan"])
        self.assertEqual(attempt("scout", s.hand[:3]) is not None, legal["scout"])
        s.money -= 25
        g._legal = None

    def test_bills_are_exact(self):
        rng = random.Random(4)
        g = Game.start([A, B, C], rng=random.Random(8), bots={A: 1, B: 1, C: 1})
        seen = 0
        while g.phase != "over":
            if g.left and not g.todo and not g.debts and rng.random() < 0.3:
                p = g.current
                legal = g.legal_for(p)
                for w, row in legal["build"].items():
                    for at, o in row.items():
                        if isinstance(o, list):
                            q = g.quote(p, {"works": w, "at": at})
                            self.assertEqual(q["pay"], o[0])
                            self.assertTrue(all(x in q["could"]["coal"] for x in q["coal"][:1] if x != "market"))
                            seen += 1
                for a, row in legal["pairs"].items():
                    for b, cost in row.items():
                        q = g.quote(p, {"ways": [a, b]})
                        self.assertEqual((q["pay"], len(q["coal"]), len(q["beer"])), (cost, 2, 1))
            g.auto_move()
        self.assertGreater(seen, 100)
        for bad in ({}, {"works": "c"}, {"works": "c", "at": "add:0"}, {"works": ["c"] * 3}, {"ways": ["x"]}, {"ways": []}, {"works": 3}, {"src": 3}):
            g2 = game(hand=["c"])
            with self.assertRaises(SootError):
                g2.quote(A, bad)

    def test_undo_after_anything(self):
        g = Game.start([A, B], rng=random.Random(12))
        rng = random.Random(3)
        for _ in range(150):
            if g.phase == "over":
                break
            p = g.current
            before = g.to_dict()
            before.pop("seq")
            before = json.loads(json.dumps(before))
            turn = g.round
            bot.play(g, p, 1)
            if g.round == turn and g.phase != "over" and rng.random() < 0.6:
                g.undo(p)
                after = g.to_dict()
                after.pop("seq")
                self.assertEqual(json.loads(json.dumps(after)), before)
                bot.play(g, p, 0)

    def test_saving_changes_nothing(self):
        g = Game.start([A, B, C], rng=random.Random(6), bots={A: 1, B: 1, C: 1})
        for _ in range(60):
            g.auto_move()
        h = Game.from_dict(json.loads(json.dumps(g.to_dict())))
        g._rng, h._rng = random.Random(1), random.Random(1)
        while g.phase != "over":
            seed = g.seq
            for x in (g, h):
                bot.SEED.seed(seed)
                x.auto_move()
            self.assertEqual(g.to_dict(), h.to_dict())
        with self.assertRaises(SootError):
            Game.from_dict({**g.to_dict(), "version": 0})


class Secrets(Case):
    def test_only_your_own_hand(self):
        g = Game.start([A, B, C], rng=random.Random(7), bots={A: 1, B: 1, C: 1})
        for _ in range(30):
            g.auto_move()
        for p in (A, B, C, None):
            v = g.view(p)
            self.assertEqual(v.get("hand"), g.seats[p].hand if p else None)
            self.assertEqual(v["deck"], len(g.deck))
            self.assertTrue(all("hand" not in row for row in v["players"]))
            self.assertNotIn("discard", v)

    def test_robots_do_not_peek(self):
        """Shuffle everything a robot can't see, and it does exactly the same."""
        rng = random.Random(2)
        g = Game.start([A, B, C], rng=random.Random(3), bots={A: 2, B: 2, C: 2})
        checked = 0
        while g.phase != "over":
            if rng.random() < 0.25 and not g.debts:
                p = g.current
                h = Game.from_dict(json.loads(json.dumps(g.to_dict())))
                hidden = h.deck + [c for q, s in h.seats.items() if q != p for c in s.hand]
                rng.shuffle(hidden)
                for q, s in h.seats.items():
                    if q != p:
                        s.hand = [hidden.pop() for _ in s.hand]
                h.deck = hidden
                self.assertEqual(bot.choose(g, p, 2), bot.choose(h, p, 2))
                checked += 1
            g.auto_move()
        self.assertGreater(checked, 15)

    def test_thinking_changes_nothing(self):
        g = Game.start([A, B], rng=random.Random(3), bots={A: 2, B: 2})
        for _ in range(40):
            before = json.dumps(g.to_dict())
            bot.choose(g, g.current, 2)
            self.assertEqual(json.dumps(g.to_dict()), before)
            g.auto_move()


class People(Case):
    def test_leaving_and_stepping_in(self):
        g = Game.start([A, B, C], rng=random.Random(4), bots={C: 1})
        for _ in range(12):
            bot.play(g, g.current)
        self.assertTrue(g.remove(A, random.Random(1)))
        self.assertFalse(g.remove(A, random.Random(1)))
        self.assertFalse(g.is_playing(A))
        with self.assertRaises(SootError):
            g.take_over(B, D)  # somebody is sitting there
        g.take_over(A, D)
        self.assertNotIn(A, json.dumps(g.to_dict()))
        self.assertTrue(g.is_playing(D))
        everything(self, g)
        g.take_over(C, A)
        self.assertEqual(g.bots, {})

    def test_a_slow_player_loses_the_turn_and_nothing_else(self):
        g = game()
        g._rng = random.Random(1)
        turn, money = g.round, g.seats[A].money
        g.auto_move()
        self.assertEqual((g.round, g.seats[A].money, g.current, g.board), (turn + 1, money, B, {}))
        g.minded = {B}
        g.auto_move()
        self.assertEqual(g.round, turn + 1, "somebody who's away has a robot playing properly, a move at a time")


if __name__ == "__main__":
    unittest.main()
