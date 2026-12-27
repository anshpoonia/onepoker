"""Marshal's rules, robots included."""
import copy
import json
import random
import unittest

from games.marshal import atlas, bot, world
from games.marshal.engine import (FIXED, NEUTRAL, RISING, START_ARMIES, WILDS, Game, MarshalError, find_sets, fixed_value,
                                  is_set, kind_of)
from games.marshal.world import CONTINENTS, IDS, LAND, MEMBERS, NEIGHBOURS, SEA


class Loaded(random.Random):
    """Rolls exactly these dice, then behaves normally."""

    def __init__(self, *dice, seed=1):
        super().__init__(seed)
        self.dice = list(dice)

    def randint(self, a, b):
        return self.dice.pop(0) if self.dice and (a, b) == (1, 6) else super().randint(a, b)


def new(n=3, seed=1, **kw):
    kw.setdefault("setup", "quick")
    return Game.start([f"p{i}" for i in range(n)], rng=random.Random(seed), **kw)


def table(holdings, turn="p0", phase="attack", n=3, **kw):
    """A game with the map set by hand: {territory: (owner, armies)}, everything else p2's with 1."""
    g = new(n, **kw)
    g.turn = g.order.index(turn)
    for r in IDS:
        g.owner[r], g.armies[r] = holdings.get(r, (f"p{n - 1}", 1))
    g.phase = phase
    g.deploy_left = 0
    g.conquered = g.matched = g.must_trade = False
    return g


def everything(g):
    d = copy.deepcopy(g.to_dict())
    return json.dumps(d, sort_keys=True)


class World(unittest.TestCase):
    def test_board(self):
        self.assertEqual(len(IDS), 42)
        self.assertEqual({c: (len(m), CONTINENTS[c][1]) for c, m in MEMBERS.items()},
                         {"na": (8, 5), "la": (5, 3), "eu": (8, 6), "af": (6, 4), "as": (10, 7), "oc": (5, 3)})
        for r in IDS:
            self.assertTrue(NEIGHBOURS[r])
            for n in NEIGHBOURS[r]:
                self.assertIn(r, NEIGHBOURS[n])
        seen, todo = {IDS[0]}, [IDS[0]]
        while todo:
            for n in NEIGHBOURS[todo.pop()]:
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        self.assertEqual(len(seen), 42)

    def test_the_drawing_agrees_with_the_rules(self):
        d = atlas.build()
        drawn = {frozenset(k[1:].split("_")) for k in d["lines"] if k[0] == "_"}
        self.assertEqual(drawn, {frozenset(p) for p in LAND})
        lanes = {frozenset(k.split("-")) for k in d["lanes"]} | {frozenset(("ala", "kam"))}
        self.assertEqual(lanes, {frozenset(p) for p in SEA})
        for r, v in d["regions"].items():
            self.assertTrue(any(atlas.inside(v["at"], ring) for ring in atlas.rings_of(v, d["lines"])), f"{r}'s counter is off its land")


class SettingUp(unittest.TestCase):
    def test_claiming_in_turn(self):
        g = new(3, setup="claim")
        self.assertEqual(g.phase, "claim")
        turns = []
        free = list(IDS)
        while g.phase == "claim":
            turns.append(g.current)
            g.claim(g.current, free.pop())
        self.assertEqual(turns, g.order * 14)
        self.assertEqual(g.phase, "place")
        self.assertEqual(g.pool, {p: START_ARMIES[3] - 14 for p in g.order})
        with self.assertRaises(MarshalError):
            g.claim(g.current, IDS[0])

    def test_cannot_claim_twice_or_out_of_turn(self):
        g = new(3, setup="claim")
        g.claim(g.current, "ala")
        for pid, r in ((g.current, "ala"), (g.order[0], "nun"), (g.current, "atlantis"), (g.current, None), (g.current, ["ala"])):
            before = everything(g)
            with self.assertRaises(MarshalError):
                g.claim(pid, r)
            self.assertEqual(everything(g), before)

    def test_placing_one_at_a_time_until_all_are_down(self):
        for n in (3, 4, 5, 6):
            for chunk in (1, 3, 5):
                g = new(n, setup="deal", chunk=chunk)
                while g.phase == "place":
                    p = g.current
                    g.place(p, {g.lands(p)[0]: g.step_size(p)})
                self.assertEqual({p: g.strength(p) for p in g.order}, {p: START_ARMIES[n] for p in g.order})
                self.assertEqual((g.phase, g.current), ("reinforce", g.order[0]))

    def test_every_setup_uses_the_same_number_of_armies(self):
        for n in range(2, 7):
            g = new(n, setup="quick")
            for p in g.order + ([NEUTRAL] if n == 2 else []):
                self.assertEqual(g.strength(p), START_ARMIES[n])
            self.assertTrue(all(g.armies[r] >= 1 for r in IDS))

    def test_highest_roll_starts(self):
        g = Game.start(["a", "b", "c"], rng=Loaded(2, 5, 5, 3, 6), setup="deal")
        self.assertEqual(g.start_roll, {"a": 2, "b": 5, "c": 5})
        self.assertEqual(g.order, ["c", "a", "b"])  # b and c rolled again

    def test_two_players_share_the_map_with_a_neutral_army(self):
        g = new(2, setup="claim")  # dealt whatever the setting says
        self.assertEqual(g.phase, "place")
        self.assertEqual([len(g.lands(p)) for p in ("p0", "p1", NEUTRAL)], [14, 14, 14])
        p = g.current
        self.assertEqual((g.step_size(p), g.neutral_step()), (2, 1))
        mine, theirs = g.lands(p)[0], g.lands(NEUTRAL)[0]
        for bad in ({}, None, {mine: 1}, {theirs: 2}, {theirs: 1, mine: 1}):
            with self.assertRaises(MarshalError):
                g.place(p, {mine: 2}, bad)
        g.place(p, {mine: 2}, {theirs: 1})
        self.assertEqual(g.armies[theirs], 2)
        while g.phase == "place":
            g.auto_move()
        self.assertEqual([g.strength(p) for p in ("p0", "p1", NEUTRAL)], [40, 40, 40])

    def test_neutral_armies_never_get_a_turn_and_winning_ignores_them(self):
        g = table({"bri": ("p0", 9), "nor": ("p1", 1)}, n=2)
        for r in IDS:
            if r not in ("bri", "nor"):
                g.owner[r] = NEUTRAL
        self.assertNotIn(NEUTRAL, g.order)
        g.attack("p0", "bri", "nor", 3, Loaded(6, 6, 6, 1))
        self.assertEqual((g.phase, g.winner, g.won_by), ("over", "p0", "world"))

    def test_start_refuses_nonsense(self):
        for ids, kw in ((["a"], {}), (list("abcdefg"), {}), (["a", "a"], {}), (["a", "b"], {"goal": "love"}), (["a", "b"], {"setup": "x"})):
            with self.assertRaises(MarshalError):
                Game.start(ids, rng=random.Random(1), **kw)


class Reinforcing(unittest.TestCase):
    def test_income(self):
        g = table({"bri": ("p0", 1)})
        self.assertEqual(g.income("p0"), {"land": 3, "continents": {}, "total": 3})
        for r in IDS[:14]:
            g.owner[r] = "p0"
        self.assertEqual(g.income("p0")["land"], len(g.lands("p0")) // 3)
        for c, members in MEMBERS.items():
            g = table({r: ("p0", 1) for r in members})
            self.assertEqual(g.income("p0")["continents"], {c: CONTINENTS[c][1]})
            self.assertEqual(g.income("p0")["total"], max(3, len(members) // 3) + CONTINENTS[c][1])

    def test_deploy_in_parts(self):
        g = table({"bri": ("p0", 1), "ibe": ("p0", 1)}, phase="reinforce")
        g.deploy_left = 5
        g.deploy("p0", {"bri": 2})
        self.assertEqual((g.deploy_left, g.phase), (3, "reinforce"))
        for bad in ({"bri": 4}, {"nor": 1}, {"bri": 0}, {"bri": -1}, {"bri": 1.5}, {"bri": True}, {}, None, {"bri": 2, "ibe": 2}, {"x": 1}):
            before = everything(g)
            with self.assertRaises(MarshalError):
                g.deploy("p0", bad)
            self.assertEqual(everything(g), before)
        g.deploy("p0", {"bri": 1, "ibe": 2})
        self.assertEqual((g.armies["bri"], g.armies["ibe"], g.phase), (4, 3, "attack"))


def cards(kind, n, skip=0):
    return [r for r in IDS if kind_of(r) == kind][skip:skip + n]


class Cards(unittest.TestCase):
    def setUp(self):
        self.foot, self.horse, self.cannon = cards("foot", 3), cards("horse", 3), cards("cannon", 3)

    def hand(self, *hand, **kw):
        g = table({"bri": ("p0", 1)}, phase="reinforce", **kw)
        g.deploy_left = 3
        g.hands["p0"] = list(hand)
        for c in hand:
            if c in g.deck:
                g.deck.remove(c)
        return g

    def test_deck(self):
        g = new(3)
        self.assertEqual(sorted(g.deck), sorted([*IDS, *WILDS]))
        kinds = [kind_of(c) for c in g.deck]
        self.assertEqual([kinds.count(k) for k in ("foot", "horse", "cannon", "wild")], [14, 14, 14, 2])

    def test_sets(self):
        f, h, c = self.foot, self.horse, self.cannon
        for good in (f, h, c, [f[0], h[0], c[0]], [f[0], h[0], "wild1"], [f[0], f[1], "wild1"], [f[0], "wild1", "wild2"]):
            self.assertTrue(is_set(good), good)
        for bad in ([f[0], f[1], h[0]], f[:2], [f[0], f[0], f[0]], [c[0], c[1], h[0]]):
            self.assertFalse(is_set(bad), bad)

    def test_five_cards_always_hold_a_set(self):
        rng = random.Random(2)
        for _ in range(500):
            self.assertTrue(find_sets(rng.sample([*IDS, *WILDS], 5)))

    def test_values_rise_with_every_set(self):
        g = new(3)
        worth = []
        for g.sets in range(9):
            worth.append(g.next_set())
        self.assertEqual(worth, [*RISING, 20, 25, 30])

    def test_fixed_values(self):
        f, h, c = self.foot, self.horse, self.cannon
        for s, v in ((f, 4), (h, 6), (c, 8), ([f[0], h[0], c[0]], 10), ([f[0], f[1], "wild1"], 4), ([f[0], h[0], "wild1"], 10), ([c[0], "wild1", "wild2"], 10)):
            self.assertEqual(fixed_value(s), v, s)
        self.assertEqual(FIXED["mixed"], 10)
        g = self.hand(*h, rising=False)
        g.trade("p0", h)
        self.assertEqual(g.deploy_left, 9)

    def test_trading(self):
        g = self.hand(*self.foot, self.horse[0])
        for bad in (self.foot[:2], [self.foot[0], self.foot[1], self.horse[0]], [*self.foot[:2], self.cannon[0]], [self.foot[0]] * 3, None, "abc", [1, 2, 3], [["x"], 1, 2]):
            before = everything(g)
            with self.assertRaises(MarshalError):
                g.trade("p0", bad)
            self.assertEqual(everything(g), before)
        g.trade("p0", list(self.foot))
        self.assertEqual((g.deploy_left, g.sets, g.hands["p0"], g.discard), (7, 1, [self.horse[0]], self.foot))

    def test_two_extra_armies_on_a_territory_shown_once_a_turn(self):
        g = self.hand(*self.foot, *self.horse)
        for r in (self.foot[0], self.foot[1], self.horse[0]):
            g.owner[r] = "p0"
        g.trade("p0", list(self.foot))
        self.assertEqual(sorted((g.armies[self.foot[0]], g.armies[self.foot[1]])), [1, 3])
        self.assertEqual(g.deploy_left, 3 + 4)
        g.trade("p0", list(self.horse))
        self.assertEqual(g.armies[self.horse[0]], 1)  # only once a turn

    def test_five_cards_have_to_be_traded(self):
        g = self.hand(*self.foot, *self.horse[:2])
        self.assertTrue(g.legal_for("p0")["trade"])
        with self.assertRaises(MarshalError):
            g.deploy("p0", {"bri": 3})
        g.trade("p0", list(self.foot))
        self.assertFalse(g.legal_for("p0")["trade"])
        g.deploy("p0", {"bri": 7})

    def test_one_card_for_a_turn_with_a_capture(self):
        g = table({"bri": ("p0", 6), "ibe": ("p1", 1), "nor": ("p1", 1)})
        rng = Loaded(6, 6, 6, 1, 6, 6, 6, 1)
        g.attack("p0", "bri", "nor", 3, rng)
        g.occupy_with("p0", 4)
        g.attack("p0", "nor", "vis" if "vis" in NEIGHBOURS["nor"] else NEIGHBOURS["nor"][0], 3, rng)
        if g.phase == "occupy":
            g.occupy_with("p0", g.occupy["min"])
        self.assertEqual(g.hands["p0"], [])
        g.end_turn("p0")
        self.assertEqual(len(g.hands["p0"]), 1)
        g = table({"bri": ("p0", 6)})
        g.end_turn("p0")
        self.assertEqual(g.hands["p0"], [])  # nothing taken, no card

    def test_the_deck_is_shuffled_again_when_it_runs_out(self):
        g = table({"bri": ("p0", 6)})
        g.discard, g.deck, g.conquered = g.deck, [], True
        g.end_turn("p0")
        self.assertEqual((len(g.deck), len(g.discard), len(g.hands["p0"])), (43, 0, 1))


class Battles(unittest.TestCase):
    def fight(self, a, d, dice, *rolls, **kw):
        g = table({"bri": ("p0", a), "nor": ("p1", d), "aus": ("p1", 5)}, **kw)
        g.attack("p0", "bri", "nor", dice, Loaded(*rolls))
        return g

    def test_highest_meets_highest_and_ties_defend(self):
        for a, d, dice, rolls, left in (
            (4, 3, 3, (6, 5, 1, 5, 4), (4, 1)),
            (4, 3, 3, (6, 2, 1, 6, 1), (3, 2)),  # tie at the top goes to the defender
            (4, 3, 3, (3, 3, 3, 3, 3), (2, 3)),
            (4, 3, 1, (6, 5, 4), (4, 2)),
            (4, 3, 1, (5, 5, 1), (3, 3)),
            (3, 1, 2, (1, 2, 2), (2, 1)),
        ):
            g = self.fight(a, d, dice, *rolls)
            self.assertEqual((g.armies["bri"], g.armies["nor"]), left, rolls)

    def test_dice_need_armies(self):
        for a, dice in ((2, 2), (3, 3), (1, 1), (4, 4), (4, 0), (4, -1), (4, None), (4, "3"), (4, True), (4, 1.0)):
            g = table({"bri": ("p0", a), "nor": ("p1", 2)})
            before = everything(g)
            with self.assertRaises(MarshalError):
                g.attack("p0", "bri", "nor", dice, random.Random(1))
            self.assertEqual(everything(g), before)

    def test_only_neighbours_and_only_enemies(self):
        g = table({"bri": ("p0", 5), "nor": ("p0", 5), "aus": ("p1", 1)})
        for a, b in (("bri", "aus"), ("bri", "nor"), ("aus", "bri"), ("bri", "bri"), ("x", "bri"), ("bri", None)):
            with self.assertRaises(MarshalError):
                g.attack("p0", a, b, 1, random.Random(1))
        with self.assertRaises(MarshalError):
            g.attack("p1", "aus", NEIGHBOURS["aus"][0], 1, random.Random(1))

    def test_alaska_and_kamchatka_touch(self):
        g = table({"ala": ("p0", 5), "kam": ("p1", 1)})
        g.attack("p0", "ala", "kam", 3, Loaded(6, 6, 6, 1))
        self.assertEqual(g.owner["kam"], "p0")

    def test_moving_in(self):
        g = self.fight(8, 1, 3, 6, 6, 6, 1)
        self.assertEqual((g.phase, g.occupy), ("occupy", {"from": "bri", "to": "nor", "min": 3, "max": 7}))
        for bad in (2, 8, None, "3", 3.0):
            with self.assertRaises(MarshalError):
                g.occupy_with("p0", bad)
        with self.assertRaises(MarshalError):
            g.end_turn("p0")
        g.occupy_with("p0", 5)
        self.assertEqual((g.armies["bri"], g.armies["nor"], g.phase), (3, 5, "attack"))

    def test_no_question_when_there_is_no_choice(self):
        g = self.fight(4, 1, 3, 6, 6, 6, 1)
        self.assertEqual((g.phase, g.armies["bri"], g.armies["nor"]), ("attack", 1, 3))

    def test_all_in_matches_the_odds(self):
        rng = random.Random(5)
        for a, d in ((4, 1), (6, 4), (8, 8), (12, 7)):
            wins = 0
            for _ in range(2500):
                g = self.quick(a, d)
                g.blitz("p0", "bri", "nor", 1, rng)
                wins += g.owner["nor"] == "p0"
                self.assertTrue(g.owner["nor"] == "p0" or g.armies["bri"] == 1)
            self.assertAlmostEqual(wins / 2500, bot.odds(a, d), delta=0.035)

    base = None

    def quick(self, a, d):
        if Battles.base is None:
            Battles.base = table({"aus": ("p1", 5)})
        g = copy.copy(Battles.base)
        g.owner = {**g.owner, "bri": "p0", "nor": "p1"}
        g.armies = {**g.armies, "bri": a, "nor": d}
        g.stats, g.log = copy.deepcopy(g.stats), []
        return g

    def test_all_in_can_keep_some_back(self):
        for seed in range(30):
            g = table({"bri": ("p0", 10), "nor": ("p1", 12), "aus": ("p1", 5)})
            g.blitz("p0", "bri", "nor", 5, random.Random(seed))
            self.assertGreaterEqual(g.armies["bri"] + (g.armies["nor"] if g.owner["nor"] == "p0" else 0), 4)
        with self.assertRaises(MarshalError):
            g = table({"bri": ("p0", 5), "nor": ("p1", 2)})
            g.blitz("p0", "bri", "nor", 5, random.Random(1))

    def test_defender_picks_dice_when_that_is_on(self):
        g = table({"bri": ("p0", 4), "nor": ("p1", 3), "aus": ("p1", 5)}, choose_defence=True)
        g.attack("p0", "bri", "nor", 3, random.Random(1))
        self.assertEqual((g.phase, g.on_clock()), ("defend", "p1"))
        self.assertEqual(g.legal_for("p1"), {"kind": "defend", "from": "bri", "to": "nor", "dice": 3, "most": 2})
        with self.assertRaises(MarshalError):
            g.attack("p0", "bri", "nor", 3, random.Random(1))
        for bad in (0, 3, None, True):
            with self.assertRaises(MarshalError):
                g.defend("p1", bad, random.Random(1))
        g.defend("p1", 1, Loaded(6, 1, 1, 5))
        self.assertEqual((g.phase, g.armies["nor"], g.battle["rolls"]), ("attack", 2, [[[6, 1, 1], [5]]]))

    def test_nobody_is_asked_for_dice_without_a_choice(self):
        g = table({"bri": ("p0", 4), "nor": ("p1", 1), "aus": ("p1", 5)}, choose_defence=True)
        g.attack("p0", "bri", "nor", 3, Loaded(6, 6, 6, 1))
        self.assertEqual(g.owner["nor"], "p0")
        g = table({"bri": ("p0", 4), "nor": ("p1", 3), "aus": ("p1", 5)}, choose_defence=True, bots={"p1": 1})
        g.attack("p0", "bri", "nor", 3, random.Random(1))
        self.assertEqual(g.phase, "attack")


class KnockingOut(unittest.TestCase):
    def setUp(self):
        self.foot = cards("foot", 6)

    def last_stand(self, mine, theirs, left=1, **kw):
        g = table({"bri": ("p0", 9), "nor": ("p1", left)}, **kw)
        g.hands["p0"], g.hands["p1"] = list(mine), list(theirs)
        g.attack("p0", "bri", "nor", 3, Loaded(6, 6, 6, 1))
        return g

    def test_takes_the_cards(self):
        g = self.last_stand(self.foot[:1], self.foot[1:3])
        self.assertEqual((g.hands["p0"], g.hands["p1"]), (self.foot[:3], []))
        self.assertFalse(g.alive("p1"))
        self.assertEqual(g.out, [{"pid": "p1", "by": "p0"}])
        g.occupy_with("p0", 3)
        self.assertEqual(g.phase, "attack")  # five or fewer cards: carry on, trade next turn
        g.end_turn("p0")
        self.assertEqual(g.current, "p2")
        g.end_turn("p2") if g.phase == "attack" else None

    def test_six_cards_or_more_trade_down_at_once_and_then_stop(self):
        g = self.last_stand(self.foot[:4], self.foot[4:6] + ["wild1"])
        g.occupy_with("p0", 3)
        self.assertEqual((g.phase, g.must_trade, g.deploy_left), ("reinforce", True, 0))
        self.assertEqual(g.legal_for("p0"), {"kind": "reinforce", "n": 0, "trade": True, "cards": True})
        with self.assertRaises(MarshalError):
            g.deploy("p0", {"bri": 1})
        g.trade("p0", self.foot[:3])
        self.assertEqual(g.legal_for("p0"), {"kind": "reinforce", "n": g.deploy_left, "trade": False, "cards": False})
        with self.assertRaises(MarshalError):  # down to four: no more trading until next turn
            g.trade("p0", self.foot[3:6])
        g.deploy("p0", {"bri": g.deploy_left})
        self.assertEqual((g.phase, g.must_trade), ("attack", False))

    def test_the_beaten_are_skipped(self):
        g = self.last_stand([], [])
        g.occupy_with("p0", 3)
        g.end_turn("p0")
        self.assertEqual(g.current, "p2")
        while g.current == "p2":
            g.stop_attacking("p2") if g.phase == "attack" else g.auto_move()
            if g.phase == "fortify" and g.current == "p2":
                g.end_turn("p2")
        self.assertEqual(g.current, "p0")

    def test_last_one_standing_wins(self):
        g = table({"bri": ("p0", 9), "nor": ("p1", 1)}, n=2)
        for r in IDS:
            if r != "nor":
                g.owner[r] = "p0"
        g.attack("p0", "bri", "nor", 3, Loaded(6, 6, 6, 1))
        self.assertEqual((g.phase, g.winner, g.won_by), ("over", "p0", "world"))
        self.assertIsNone(g.legal_for("p0"))


class Fortifying(unittest.TestCase):
    def setUp(self):
        a = "bri"
        b = next(n for n in NEIGHBOURS[a])
        c = next(n for n in NEIGHBOURS[b] if n != a and n not in NEIGHBOURS[a])
        self.path = a, b, c

    def test_next_door_only_unless_linked(self):
        a, b, c = self.path
        for linked in (False, True):
            g = table({r: ("p0", 5) for r in self.path}, phase="fortify", linked=linked)
            if linked:
                g.fortify("p0", a, c, 2)
                self.assertEqual((g.armies[a], g.armies[c]), (3, 7))
            else:
                with self.assertRaises(MarshalError):
                    g.fortify("p0", a, c, 2)
                g.fortify("p0", a, b, 4)
                self.assertEqual((g.armies[a], g.armies[b]), (1, 9))
            self.assertEqual(g.current, "p1") if g.lands("p1") else None

    def test_one_stays_behind(self):
        a, b, c = self.path
        g = table({r: ("p0", 5) for r in self.path}, phase="fortify")
        for n in (0, 5, -1, None, 2.0, True):
            with self.assertRaises(MarshalError):
                g.fortify("p0", a, b, n)
        for x, y in ((a, a), (a, "aus"), ("aus", a)):
            with self.assertRaises(MarshalError):
                g.fortify("p0", x, y, 1)

    def test_only_one_move(self):
        a, b, c = self.path
        g = table({**{r: ("p0", 5) for r in self.path}, "aus": ("p1", 3)}, phase="fortify")
        g.fortify("p0", a, b, 1)
        with self.assertRaises(MarshalError):
            g.fortify("p0", a, b, 1)


class Winning(unittest.TestCase):
    def mission(self, m, holdings, **kw):
        g = table(holdings, goal="missions", **kw)
        g.missions["p0"] = m
        return g

    def test_continents(self):
        need = {r: ("p0", 1) for r in MEMBERS["as"] + MEMBERS["la"]}
        g = self.mission({"id": "east"}, need)
        self.assertTrue(g.mission_done("p0"))
        g.owner["jap"] = "p1"
        self.assertFalse(g.mission_done("p0"))

    def test_and_one_more_of_your_choice(self):
        two = {r: ("p0", 1) for r in MEMBERS["eu"] + MEMBERS["la"]}
        g = self.mission({"id": "old"}, two)
        self.assertFalse(g.mission_done("p0"))
        g = self.mission({"id": "old"}, {**two, **{r: ("p0", 1) for r in MEMBERS["oc"]}})
        self.assertTrue(g.mission_done("p0"))

    def test_land_grabs(self):
        g = self.mission({"id": "empire"}, {r: ("p0", 1) for r in IDS[:23]})
        self.assertFalse(g.mission_done("p0"))
        g.owner[IDS[23]] = "p0"
        self.assertTrue(g.mission_done("p0"))
        g = self.mission({"id": "garrison"}, {r: ("p0", 2) for r in IDS[:18]}, phase="reinforce")
        g.armies[IDS[0]] = 1
        self.assertFalse(g.mission_done("p0"))
        g.deploy_left = 3
        g.deploy("p0", {IDS[0]: 1})  # reinforcing finishes it
        self.assertEqual((g.phase, g.winner, g.won_by), ("over", "p0", "mission"))

    def test_hunting(self):
        g = self.mission({"id": "hunt", "target": "p1"}, {"bri": ("p0", 9), "nor": ("p1", 1)})
        g.attack("p0", "bri", "nor", 3, Loaded(6, 6, 6, 1))
        self.assertEqual((g.winner, g.won_by), ("p0", "mission"))

    def test_a_stolen_hunt_becomes_a_land_grab(self):
        g = self.mission({"id": "hunt", "target": "p1"}, {"bri": ("p2", 9), "nor": ("p1", 1), "aus": ("p0", 4)}, turn="p2")
        g.missions["p2"] = {"id": "empire"}
        g.owner.update({r: "p0" for r in IDS[:22] if r not in ("bri", "nor")})
        g.attack("p2", "bri", "nor", 3, Loaded(6, 6, 6, 1))
        self.assertEqual(g.mission_text("p0"), {"kind": "wide", "count": 24, "each": 1, "was": "p1"})
        self.assertNotEqual(g.phase, "over")

    def test_nobody_hunts_themselves(self):
        for seed in range(200):
            g = new(3 + seed % 4, seed=seed, goal="missions")
            for p in g.order:
                self.assertNotEqual(g.mission_of(p).get("target"), p)

    def test_capitals(self):
        g = new(3, goal="capitals")
        self.assertEqual(g.phase, "capital")
        chosen = {}
        while g.phase == "capital":
            p = g.current
            with self.assertRaises(MarshalError):
                g.pick_capital(p, next(r for r in IDS if g.owner[r] != p))
            chosen[p] = g.lands(p)[0]
            g.pick_capital(p, chosen[p])
            if g.phase == "capital":  # still secret
                other = next(q for q in g.order if q != p)
                self.assertIsNone(next(x for x in g.view(other)["players"] if x["id"] == p)["capital"])
        self.assertEqual({x["id"]: x["capital"] for x in g.view(None)["players"]}, chosen)
        g = table({"bri": ("p0", 9), "nor": ("p1", 1), "aus": ("p1", 3)}, goal="capitals")
        g.capitals = {"p0": "bri", "p1": "nor", "p2": "ibe"}
        g.owner["ibe"] = "p0"
        g.attack("p0", "bri", "nor", 3, Loaded(6, 6, 6, 1))
        self.assertEqual((g.phase, g.winner, g.won_by), ("over", "p0", "capitals"))

    def test_round_limit(self):
        g = table({r: ("p1", 1) for r in IDS[:25]}, turn="p2", rounds=5)
        g.turn, g.round_no = len(g.order) - 1, 5
        g.phase = "fortify"
        g.end_turn(g.current)
        self.assertEqual((g.phase, g.winner, g.won_by, g.round_no), ("over", "p1", "rounds", 5))


class Secrets(unittest.TestCase):
    def test_views_keep_other_peoples_cards_and_missions(self):
        g = new(4, goal="missions")
        g.hands = {p: [IDS[i * 2], IDS[i * 2 + 1]] for i, p in enumerate(g.order)}
        for p in g.order:
            v = json.loads(json.dumps(g.view(p)))
            self.assertEqual([c for c, _ in v["hand"]], g.hands[p])
            text = json.dumps({k: x for k, x in v.items() if k not in ("hand", "mission", "map")})
            for q in g.order:
                for c in g.hands[q]:
                    self.assertNotIn(f'"{c}"', text)
            self.assertNotIn("missions", v)
        v = g.view("someone watching")
        self.assertNotIn("hand", v)
        self.assertNotIn("mission", v)
        self.assertEqual(v["deck"], 44)

    def test_robots_play_from_what_they_can_see(self):
        """Swapping hidden things (hands, deck order, missions of others) never changes a robot's move."""
        for seed in range(40):
            g = new(4, seed=seed, goal="missions", bots={f"p{i}": seed % 3 for i in range(4)})
            for _ in range(60):
                if g.phase == "over":
                    break
                g.auto_move()
            if g.phase == "over":
                continue
            me = g.on_clock()
            twin = Game.from_dict(copy.deepcopy(g.to_dict()))
            random.Random(seed).shuffle(twin.deck)
            others = [p for p in twin.order if p != me]
            hidden = [twin.missions[p] for p in others]
            for p, m in zip(others, hidden[1:] + hidden[:1]):
                twin.missions[p] = m
            for p in others:
                k = len(twin.hands[p])
                pool = twin.hands[p] + twin.deck
                twin.hands[p], twin.deck = pool[-k:] if k else [], pool[:-k] if k else pool
            g._rng, twin._rng = random.Random(9), random.Random(9)
            g.auto_move()
            twin.auto_move()
            self.assertEqual((g.owner, g.armies, g.phase), (twin.owner, twin.armies, twin.phase))


class ComingAndGoing(unittest.TestCase):
    def test_a_robot_takes_over_from_someone_who_leaves(self):
        g = new(3)
        self.assertTrue(g.remove("p1", random.Random(1)))
        self.assertFalse(g.remove("p1", random.Random(1)))
        self.assertFalse(g.is_playing("p1"))
        self.assertTrue(g.alive("p1"))
        row = next(x for x in g.view("p0")["players"] if x["id"] == "p1")
        self.assertEqual((row["bot"], row["gone"]), (False, True))

    def test_leaving_mid_defence_doesnt_hang(self):
        g = table({"bri": ("p0", 4), "nor": ("p1", 3), "aus": ("p1", 5)}, choose_defence=True)
        g.attack("p0", "bri", "nor", 3, random.Random(1))
        g.remove("p1", random.Random(1))
        self.assertIn(g.phase, ("attack", "occupy", "fortify"))

    def test_taking_over(self):
        g = new(3, goal="missions", bots={"p1": 2})
        g.missions = {"p0": {"id": "hunt", "target": "p1"}, "p1": {"id": "east"}, "p2": {"id": "south"}}
        lands, hand = g.lands("p1"), g.hands["p1"]
        for seat, pid in (("p0", "new"), ("p1", "p2"), ("nobody", "new"), (None, "new"), (["p1"], "new")):
            with self.assertRaises(MarshalError):
                g.take_over(seat, pid)
        g.take_over("p1", "new")
        self.assertEqual((g.lands("new"), g.hands["new"], g.missions["p0"]["target"]), (lands, hand, "new"))
        self.assertNotIn("p1", json.dumps(g.to_dict()))
        self.assertTrue(g.is_playing("new"))

    def test_the_stand_in_never_attacks(self):
        g = new(3, seed=4)
        while g.current != "p0":
            g.auto_move()
        lands, fought, rnd = g.lands("p0"), g.battle_n, g.round
        while g.round == rnd:
            g.auto_move()
        self.assertEqual((g.lands("p0"), g.battle_n), (lands, fought))


class WholeGames(unittest.TestCase):
    """Robots play to the end while everything that must stay true is checked."""

    def check(self, g):
        self.assertEqual(set(g.owner), set(IDS))
        self.assertTrue(all(n >= 1 for r, n in g.armies.items() if g.owner[r]))
        everyone = [c for h in g.hands.values() for c in h] + g.deck + g.discard
        self.assertEqual(sorted(everyone), sorted([*IDS, *WILDS]))
        for p in g.order:
            self.assertEqual(bool(g.lands(p)) or g.phase == "claim", g.alive(p) or g.phase == "claim")
        self.assertEqual(g.legal_for(g.on_clock()) is None, g.phase == "over")
        if g.phase == "attack":
            self.assertTrue(g.can_attack(g.current))
        if g.phase == "fortify":
            self.assertTrue(g.can_fortify(g.current))

    @staticmethod
    def count_armies(g):
        """Every army there is: on the map, waiting to be set out, or waiting to be placed this turn."""
        return sum(g.armies.values()) + sum(g.pool.values()) + g.deploy_left

    def check_ledger(self, g, was):
        """Armies only ever come from a new turn or a set of cards, and only ever go in battle."""
        total, rnd, battles, sets, matched = was
        if g.battle_n > battles:
            self.assertEqual(g.battle_n, battles + 1)
            total -= sum(g.battle["lost"])
        if g.round > rnd:
            lands = g.lands(g.current)
            total += max(3, len(lands) // 3) + sum(CONTINENTS[c][1] for c in CONTINENTS if set(MEMBERS[c]) <= set(lands))
        worth = [0]
        if g.sets > sets:
            worth = [[4, 6, 8, 10, 12, 15][sets] if sets < 6 else 15 + 5 * (sets - 5)] if g.rising else [4, 6, 8, 10]
            if g.matched and not matched:
                total += 2
        self.assertIn(self.count_armies(g) - total, worth)

    def play(self, g, limit=6000, every=1):
        n = 0
        while g.phase != "over":
            before = g.seq
            was = (self.count_armies(g), g.round, g.battle_n, g.sets, g.matched)
            g.auto_move()
            self.assertGreater(g.seq, before)
            self.check_ledger(g, was)
            n += 1
            if n % every == 0:
                self.check(g)
            self.assertLess(n, limit)
        self.check(g)
        self.assertEqual(sorted(g.placings()), sorted(g.order))
        self.assertEqual(g.placings()[0], g.winner)
        return n

    def test_every_kind_of_game_finishes(self):
        k = 0
        for n in range(2, 7):
            for goal in ("world", "missions", "capitals"):
                for setup in ("claim", "deal", "quick"):
                    k += 1
                    g = new(n, seed=k, goal=goal, setup=setup, chunk=(1, 3, 5)[k % 3], linked=bool(k % 2), rising=k % 4 != 0,
                            bots={f"p{i}": (i + k) % 3 for i in range(n)})
                    self.play(g, every=3)

    def test_saved_and_loaded_at_every_move(self):
        for seed, n, kw in ((3, 3, {"goal": "missions"}), (4, 2, {"setup": "deal"}), (5, 5, {"goal": "capitals", "choose_defence": True})):
            a = new(n, seed=seed, bots={f"p{i}": 1 for i in range(n)}, **kw)
            b = Game.from_dict(json.loads(json.dumps(a.to_dict())))
            while a.phase != "over":
                a._rng, b._rng = random.Random(a.seq), random.Random(a.seq)
                a.auto_move()
                b.auto_move()
                self.assertEqual(a.to_dict(), b.to_dict())
                b = Game.from_dict(json.loads(json.dumps(b.to_dict())))

    def test_an_old_map_is_refused(self):
        d = new(3).to_dict()
        d["owner"] = {k: v for k, v in d["owner"].items() if k != "aus"}
        with self.assertRaises(MarshalError):
            Game.from_dict(d)

    def test_round_limits_are_kept(self):
        for seed in range(6):
            g = new(4, seed=seed, rounds=5, bots={f"p{i}": 0 for i in range(4)})
            self.play(g, every=5)
            self.assertLessEqual(g.round_no, 5)

    def test_people_who_do_nothing_still_let_the_game_finish(self):
        g = new(4, seed=8, rounds=12)
        self.play(g, every=5)

    def test_junk_never_changes_or_breaks_anything(self):
        rng = random.Random(77)
        junk = [None, True, -1, 0, 1, 2, 3, 99, 1.5, "", "x", "bri", "nor", NEUTRAL, [], ["bri"], {}, {"bri": 1}, {"bri": -4}, {"x": 1},
                {"bri": "1"}, ["wild1", "wild2", "bri"], float("nan"), 10**30, {"bri": 10**30}]
        moves = {"claim": 1, "place": 2, "pick_capital": 1, "trade": 1, "deploy": 1, "attack": 3, "blitz": 3, "defend": 1,
                 "occupy_with": 1, "stop_attacking": 0, "fortify": 3, "end_turn": 0, "take_over": 1}
        needs_rng = {"attack", "blitz", "defend"}
        for seed in range(10):
            g = new(3, seed=seed, setup=("claim", "deal", "quick")[seed % 3], goal=("world", "missions", "capitals")[seed % 3], choose_defence=True)
            for _ in range(350):
                if g.phase == "over":
                    break
                name = rng.choice(list(moves))
                pid = rng.choice(g.order + ["ghost", NEUTRAL, None])
                args = [rng.choice([*junk, *IDS]) for _ in range(moves[name])] + ([rng] if name in needs_rng else [])
                before, seq = everything(g), g.seq
                try:
                    getattr(g, name)(pid, *args)
                    self.assertGreater(g.seq, seq)
                except MarshalError:
                    self.assertEqual(everything(g), before, name)
                self.check(g)
                if rng.random() < 0.4:
                    g.auto_move()


if __name__ == "__main__":
    unittest.main()
