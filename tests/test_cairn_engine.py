"""The rules of Cairn: every step, every action, undo, nights, scoring, robots, and whole games of anything."""
import json
import random
import unittest
from collections import Counter

from games.cairn import bot
from games.cairn import rules as R
from games.cairn import world as W
from games.cairn.engine import CARD, CairnError, Game, cheaper, hire, short, words

A, B, C, D = IDS = ["aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd"]
PLENTY = dict.fromkeys(R.GOODS, 9)


def game(n=3, stair="spiral", seed=1, **kw):
    """A fresh game where A goes first, with nothing much in anybody's pockets."""
    g = Game.start(IDS[:n], rng=random.Random(seed), stair=stair, **kw)
    g.order = IDS[:n]
    g.turn = g.first = 0
    for s in g.seats.values():
        s.stock = dict.fromkeys(R.GOODS, 0)
    g.finds = {}
    g.log.clear()
    return g


def rich(g, pid=A, **stock):
    g.seats[pid].stock.update(stock or PLENTY)
    return g.seats[pid]


def step(g, *steps):
    """Put steps in front of whoever's turn it is, as if a card had just been played."""
    g.todo = [json.loads(json.dumps(s)) for s in steps]
    g._run()


def find(g, site, tile, warden=None):
    """Make a place known, keeping every pile honest."""
    pile = g.gorge_deck if site in W.GORGE else g.ledge_deck
    pile.remove(tile)
    if warden:
        g.warden_deck.remove(warden)
    g.spots[site] = {"masks": [], "tile": tile, "warden": warden}


def snap(g):
    return json.dumps([g.to_dict(), len(g._back)], sort_keys=True)


class Rules(unittest.TestCase):
    def test_what_symbols_pay_for(self):
        for need, have, left in (("f", "", "f"), ("f", "r", ""), ("ff", "rb", ""), ("rb", "B", "b"), ("rr", "BB", ""), ("B", "rb", "B"), ("rf", "r", "f"),
                                 ("rf", "bb", "r"), ("bb", "bf", "b"), ("rb", "BB", ""), ("B", "B", ""), ("ff", "B", "f"), ("r", "f", "r"), ("", "fr", "")):
            self.assertEqual(short(need, have), left, (need, have))
        self.assertEqual((hire("f"), hire("rb"), hire("B")), (2, 4, 2))

    def test_discounts_take_the_dearest_first(self):
        self.assertEqual(cheaper({"amber": 1, "bronze": 1, "tile": 1}, 2), {"tile": 1})
        self.assertEqual(cheaper({"coin": 4}, 3), {"coin": 1})
        self.assertEqual(cheaper({"tile": 1}, 5), {})

    def test_words(self):
        self.assertEqual(words({"coin": 2, "tile": 1, "bronze": 3, "amber": 0}), "2 coins, 1 tile and 3 bronze")

    def test_everything_written_down_can_be_done(self):
        """Each effect in the game, with everything to hand: it runs to the end without a hitch."""
        for where, steps in R.every_effect():
            g = game(3)
            s = rich(g)
            s.crew, s.masks, s.wardens = [["cook", False, False], ["surveyor", False, True]], 2, [["beetle", False]]
            find(g, "t1", "bath", "adder")
            s.scouts = ["t1", None]
            s.hand += ["chill"]
            step(g, *steps)
            for _ in range(20):
                if not g.todo:
                    break
                bot.do(g, A, bot.answer(g, A))
            self.assertEqual(g.todo, [], where)

    def test_start(self):
        for n in (2, 3, 4):
            g = Game.start(IDS[:n], rng=random.Random(n))
            self.assertEqual([len(s.hand) for s in g.seats.values()], [R.HAND] * n)
            self.assertEqual([sorted(s.cards) for s in g.seats.values()], [sorted(R.START_DECK)] * n)
            self.assertEqual((len(g.wagon["relic"]), len(g.wagon["gear"]), len(g.offer)), (2, 5, 3))
            self.assertEqual(g.panes, dict.fromkeys(W.PANES, n))
            self.assertEqual([len(g.spots[h]["masks"]) for h in W.SPOTS], [1] * 7 + [2] * 4)
            check(self, g)
        for bad in ([A], IDS + ["eeeeeeee"], [A, A]):
            with self.assertRaises(CairnError):
                Game.start(bad, rng=random.Random(1))
        with self.assertRaises(CairnError):
            Game.start([A, B], rng=random.Random(1), banners={A: "finch", B: "finch"})
        self.assertEqual(Game.start([A, B], rng=random.Random(1), banners={B: "finch"}).seats[B].banner, "finch")


class Journeys(unittest.TestCase):
    def test_a_camp(self):
        g = game()
        s = g.seats[A]
        s.hand = ["purse", "chill", "mule"]
        g.trek(A, "q1")
        self.assertEqual((s.stock["coin"], s.scouts, s.table, s.hand), (2, ["q1", None], ["chill"], ["purse", "mule"]))  # the chill was the one to spare
        self.assertTrue(g.acted and not g.mains)
        with self.assertRaises(CairnError):
            g.trek(A, "q2")

    def test_berths(self):
        g = game(2)
        g.seats[B].scouts = ["q1", None]
        self.assertIsNone(g.berth("q1"))
        g = game(3)
        self.assertEqual(g.berth("q1"), "f")
        g.seats[B].scouts = ["q1", None]
        self.assertEqual(g.berth("q1"), "ff")
        g.seats[C].scouts = ["q1", None]
        with self.assertRaises(CairnError):
            g.trek(A, "q1")
        find(g, "t1", "bath")
        g.seats[B].scouts = ["t1", None]
        self.assertIsNone(g.berth("t1"))

    def test_paying(self):
        g = game()
        s = g.seats[A]
        s.hand = ["purse", "chain", "mule"]
        for cards, why in ((["stall"], "don't have"), (["purse", "chain"], "don't need"), (["mule", "purse"], "don't need")):
            before = snap(g)
            with self.assertRaises(CairnError) as e:
                g.trek(A, "q3", cards)
            self.assertIn(why, str(e.exception))
            self.assertEqual(snap(g), before)
        with self.assertRaises(CairnError):
            g.trek(A, "q4", ["purse"])  # boots aren't a rope, and there's nothing to hire one with
        s.stock["coin"] = 2
        g.trek(A, "q4", [])
        self.assertEqual((s.stock["coin"], s.table), (0, []))  # the guide took both coins

    def test_saved_symbols_are_used_before_cards(self):
        g = game()
        s = g.seats[A]
        s.credit, s.hand = "rB", ["purse"]
        g.trek(A, "q4")
        self.assertEqual((s.credit, s.hand[:1]), ("B", ["purse"]))
        g.skip(A)
        g.done(A)
        self.assertEqual(s.credit, "")

    def test_a_find(self):
        g = game()
        s = rich(g, league=3)
        s.hand = ["grapnel"]
        g.spots["t1"]["masks"] = ["m_coin"]
        g.ledge_deck.append(g.ledge_deck.pop(g.ledge_deck.index("scales")))
        top = g.warden_deck[-1]
        self.assertEqual(g.legal_for(A)["trek"]["t1"]["find"], 3)
        g.trek(A, "t1")
        self.assertEqual((s.stock["coin"], s.stock["league"], s.masks), (4, 2, 1))  # mask 2, then 2 and 2 from the place itself
        self.assertEqual(g.spots["t1"], {"masks": [], "tile": "scales", "warden": top})
        self.assertEqual(g._back, [])  # something was turned over: no taking that back

    def test_finding_costs_the_same_every_day(self):
        g = game()
        for g.day in range(1, 6):
            self.assertEqual((g.find_cost("t1"), g.find_cost("d1"), g.find_cost("q1")), (W.FIND_LEDGE, W.FIND_GORGE, 0))
        s = rich(g, league=W.FIND_GORGE - 1, coin=9)
        with self.assertRaises(CairnError):
            g.trek(A, "d1")
        s.stock["league"] = W.FIND_GORGE
        g.trek(A, "d1")
        self.assertEqual(s.masks, 2)

    def test_both_scouts_out(self):
        g = game()
        rich(g)
        g.seats[A].scouts = ["q1", "q2"]
        self.assertEqual(g.legal_for(A)["trek"], {})
        with self.assertRaises(CairnError):
            g.trek(A, "q3")


class Wardens(unittest.TestCase):
    def setUp(self):
        self.g = game()
        find(self.g, "t1", "court", "spider")

    def test_settling_and_the_favour(self):
        g = self.g
        s = rich(g, tile=1, bronze=1)
        with self.assertRaises(CairnError):
            g.settle(A, "t1")
        s.scouts = ["t1", None]
        g.settle(A, "t1")
        self.assertEqual((s.stock["tile"], s.stock["bronze"], s.wardens, g.spots["t1"]["warden"]), (0, 0, [["spider", False]], None))
        self.assertEqual(g.score(A)["wardens"], 6)
        s.hand = ["chill", "chill", "purse"]
        g.favour(A, 0)
        g.choose(A, "chill", "hand")
        g.choose(A, "chill", "hand")
        self.assertEqual((s.hand, g.todo), (["purse"], []))
        with self.assertRaises(CairnError):
            g.favour(A, 0)
        g.done(A)
        self.assertEqual(g.current, B)

    def test_a_chill_at_night(self):
        g = self.g
        find(g, "t2", "post", "beetle")
        g.seats[A].scouts = ["t1", "t2"]
        g.seats[B].scouts = ["q1", None]
        for p in (A, B, C):
            g.finish(p)
        self.assertEqual([g.seats[p].cards.count("chill") for p in (A, B, C)], [4, 2, 2])
        self.assertEqual(g.seats[A].scouts, [None, None])

    def test_no_chill_once_settled_or_home(self):
        g = self.g
        s = rich(g)
        s.scouts = ["t1", None]
        step(g, ["home"])
        self.assertEqual(s.scouts, [None, None])
        for p in (A, B, C):
            g.finish(p)
        self.assertEqual(s.cards.count("chill"), 2)


class Cards(unittest.TestCase):
    def test_gear_goes_under_the_deck(self):
        g = game()
        s = rich(g, coin=9)
        g.wagon["gear"][0] = "chart"
        g.buy(A, "chart")
        self.assertEqual((s.deck[-1], s.stock["coin"], g.wagon["gear"][0]), ("chart", 5, None))
        g.done(A)
        self.assertEqual((len(g.wagon["gear"]), None in g.wagon["gear"]), (5, False))

    def test_a_relic_works_at_once_and_costs_a_tile_later(self):
        g = game()
        s = rich(g, league=9)
        g.wagon["relic"][0] = "heron"
        g.buy(A, "heron")
        self.assertEqual((s.stock["bronze"], s.stock["league"], s.table), (2, 4, ["heron"]))
        g.done(A)
        g.turn, s.hand = 0, ["heron"]
        with self.assertRaises(CairnError):
            g.play(A, "heron")
        s.stock["tile"] = 1
        g.play(A, "heron")
        self.assertEqual((s.stock["bronze"], s.stock["tile"]), (4, 0))

    def test_quick_cards_leave_you_your_action(self):
        g = game()
        s = g.seats[A]
        s.hand = ["purse", "purse", "stall", "chisel"]
        g.play(A, "purse")
        g.play(A, "stall")
        g.play(A, "purse")
        self.assertEqual(s.stock["coin"], 5)
        with self.assertRaises(CairnError):
            g.play(A, "chisel")
        g.done(A)

    def test_nothing_is_wasted_by_accident(self):
        g = game()
        s = g.seats[A]
        s.hand = ["chill", "crowbar", "drum", "soup"]
        s.deck = []
        for c in s.hand:
            before = snap(g)
            with self.assertRaises(CairnError, msg=c):
                g.play(A, c)
            self.assertEqual(snap(g), before)

    def test_the_wagon(self):
        g = game()
        for day in range(1, 5):
            relics, gear = list(g.wagon["relic"]), list(g.wagon["gear"])
            self.assertEqual((len(relics), len(gear)), (day + 1, 6 - day))
            for p in list(g.order):
                g.finish(g.current)
            self.assertEqual(g.day, day + 1)
            self.assertEqual(g.wagon["relic"][:len(relics) - 1], relics[:-1])  # the card on either side of the line is gone
            self.assertEqual(g.wagon["gear"][:len(gear) - 1], gear[1:][:len(g.wagon["gear"])])


class Steps(unittest.TestCase):
    def setUp(self):
        self.g = game()
        self.s = rich(self.g)

    def test_trade_and_skip(self):
        g, s = self.g, self.s
        step(g, ["trade", {"tile": 1}, {"amber": 1}], ["gain", {"coin": 1}])
        for bad in (False, None, 1, "yes"):
            with self.assertRaises(CairnError):
                g.choose(A, bad)
        g.choose(A, True)
        self.assertEqual((s.stock["tile"], s.stock["amber"], s.stock["coin"]), (8, 10, 10))
        step(g, ["trade", {"tile": 1}, {"amber": 1}])
        g.skip(A)
        self.assertEqual((s.stock["tile"], g.todo), (8, []))
        s.stock["tile"] = 0
        step(g, ["trade", {"tile": 1}, {"amber": 1}])
        self.assertEqual(g.todo, [])  # can't afford it: not even asked

    def test_either(self):
        g, s = self.g, self.s
        s.crew = [["purser", True, True]]
        g.use(A, 0)
        g.choose(A, 1)
        self.assertEqual(s.perk, {"relic": 2})
        g.wagon["relic"][0] = "bowl"
        g.buy(A, "bowl")
        self.assertEqual((s.stock["league"], s.perk), (8, {}))
        s.deck = []
        step(g, ["either", [["draw", 1]], [["gain", {"tile": 1}]]])
        self.assertEqual((s.stock["tile"], g.todo), (10, []))  # only one side can do anything

    def test_banish(self):
        g, s = self.g, self.s
        s.hand, s.table = ["purse", "chill"], ["chain", "chill"]
        step(g, ["banish", 2, "any"])
        for bad in (("chill", "deck"), ("stall", "hand"), ("chill", None), (None, "hand"), ("chain", "hand")):
            with self.assertRaises(CairnError):
                g.choose(A, *bad)
        g.choose(A, "chill", "table")
        g.choose(A, "purse", "hand")
        self.assertEqual((s.hand, s.table, g.todo), (["chill"], ["chain"], []))
        step(g, ["banish", 1, "chill"])
        self.assertEqual(g.legal_for(A)["options"], {"hand": ["chill"]})

    def test_again(self):
        g, s = self.g, self.s
        g.seats[B].scouts = ["q6", "q1"]
        step(g, ["again", "camp"])  # taken or not
        g.choose(A, "q6")
        self.assertEqual(s.stock["amber"], 10)
        find(g, "t1", "court", "adder")
        s.scouts = ["t1", None]
        step(g, ["again", "mine"])  # only one place it could be
        self.assertEqual(s.stock["tile"], 12)

    def test_home_then_out_again(self):
        g, s = self.g, self.s
        s.scouts, s.hand = ["q1", "q2"], ["boots", "chill"]
        g.play(A, "boots")
        g.choose(A, 1)
        self.assertEqual(s.scouts, ["q1", None])
        self.assertEqual(g.todo[0][0], "trek")
        g.trek(A, "q2")
        self.assertEqual((s.hand, s.stock["league"], s.scouts), (["chill"], 11, ["q1", "q2"]))  # the boots came with the air line

    def test_a_journey_with_help(self):
        g, s = self.g, self.s
        s.hand = ["chart"]
        g.play(A, "chart")
        self.assertEqual(g.legal_for(A)["trek"]["t3"]["find"], 1)
        s.stock.update(coin=2, league=1)
        g.trek(A, "t3")  # one pair of boots from the map, one from the guide
        self.assertEqual(g.spots["t3"]["masks"], [])
        self.assertEqual(g.mains, 0)

    def test_settle_buy_and_study_for_less(self):
        g, s = self.g, self.s
        find(g, "t1", "court", "owl")
        s.scouts = ["t1", None]
        s.stock.update(bronze=0, tile=0, coin=1)
        step(g, ["settle", 2])
        g.settle(A, "t1")
        self.assertEqual((s.stock["coin"], s.wardens), (0, [["owl", False]]))
        g.wagon["gear"][0] = "balloon"
        step(g, ["buy", "gear", 3])
        with self.assertRaises(CairnError):
            g.buy(A, g.wagon["relic"][0])
        g.buy(A, "balloon")
        self.assertEqual(s.deck[-1], "balloon")
        step(g, ["study", "lamp", 1])
        with self.assertRaises(CairnError):
            g.study(A, "log", "a1")
        g.study(A, "lamp", "a1")
        self.assertEqual((s.lamp, s.stock["tile"]), ("a1", 0))
        self.assertEqual((g.mains, g.acted), (1, False))  # none of it used the turn's action

    def test_crew(self):
        g, s = self.g, self.s
        g.offer = ["porter", "smith", "cook"]
        step(g, ["recruit"])
        g.choose(A, 2)
        self.assertEqual((s.crew, g.offer), ([["cook", False, True]], ["porter", "smith", None]))
        g.use(A, 0)
        self.assertEqual(s.stock["coin"], 10)
        with self.assertRaises(CairnError):
            g.use(A, 0)
        step(g, ["train"])  # wakes them, too
        g.use(A, 0)
        self.assertEqual(s.stock["coin"], 12)
        s.crew.append(["smith", False, False])
        step(g, ["ready", 1])
        g.choose(A, 1)
        self.assertEqual([c[2] for c in s.crew], [False, True])
        s.crew[1][2] = False
        step(g, ["ready", 9])
        self.assertEqual([c[2] for c in s.crew], [True, True])
        step(g, ["recruit"])
        self.assertEqual(g.todo, [])  # two's the limit
        g.play(A, "purse") if "purse" in s.hand else None
        g.finish(A)
        self.assertNotIn(None, g.offer)

    def test_cycle_and_draw(self):
        g, s = self.g, self.s
        s.hand, s.deck = ["mule", "chill"], ["stall", "cat"]
        g.play(A, "mule")
        g.choose(A, "chill")
        self.assertEqual((s.hand, s.deck, s.table), (["stall"], ["cat"], ["mule", "chill"]))
        step(g, ["draw", 5])
        self.assertEqual((s.hand, s.deck), (["stall", "cat"], []))  # no reshuffling until tonight
        step(g, ["draw", 1])
        self.assertEqual(len(s.hand), 2)

    def test_borrow(self):
        g, s = self.g, self.s
        g.wagon["gear"] = ["stall", "chisel", "drum", "cat", "lantern"]
        step(g, ["borrow"])
        self.assertEqual(g.legal_for(A)["options"], ["stall", "chisel", "cat", "lantern"] if s.hand.count("chill") else ["stall", "chisel", "lantern"])
        with self.assertRaises(CairnError):
            g.choose(A, "drum")
        g.choose(A, "chisel")
        self.assertEqual((s.stock["tile"], "chisel" in g.wagon["gear"]), (11, True))

    def test_per_and_extra(self):
        g, s = self.g, self.s
        s.masks, s.hooks = 2, [0, 1, 2]
        step(g, ["per", "mask", {"coin": 1}, 4])
        self.assertEqual(s.stock["coin"], 13)
        s.hand, s.table = ["chill"], ["chill"]
        step(g, ["per", "chill", {"coin": 1}, 2])
        self.assertEqual(s.stock["coin"], 15)
        s.hand = ["stall", "chisel"]
        g.play(A, "stall")
        step(g, ["extra"])
        self.assertEqual((g.mains, g.acted), (1, True))
        g.play(A, "chisel")
        g.done(A)

    def test_an_extra_action_can_be_left(self):
        g = self.g
        self.s.hand = ["stall"]
        g.play(A, "stall")
        step(g, ["extra"])
        with self.assertRaises(CairnError):
            g.finish(A)  # they've had an action: end the turn instead
        g.done(A)
        self.assertEqual((g.current, g.mains), (B, 1))

    def test_first_things_first(self):
        g, s = self.g, self.s
        s.masks, s.crew, s.wardens, s.hand = 1, [["cook", False, True]], [["beetle", False]], ["purse"]
        step(g, ["trade", {"tile": 1}, {"amber": 1}])
        for go in (lambda: g.play(A, "purse"), lambda: g.use(A, 0), lambda: g.favour(A, 0), lambda: g.hang(A, 0), lambda: g.trek(A, "q1"), lambda: g.done(A), lambda: g.finish(A),
                   lambda: g.buy(A, g.wagon["gear"][0]), lambda: g.study(A, "lamp", "a1")):
            before = snap(g)
            with self.assertRaises(CairnError):
                go()
            self.assertEqual(snap(g), before)


class Masks(unittest.TestCase):
    def test_hanging_one(self):
        g = game()
        s = g.seats[A]
        with self.assertRaises(CairnError):
            g.hang(A, 1)
        s.masks = 2
        self.assertEqual(g.score(A)["masks"], 6)
        g.hang(A, 1)
        self.assertEqual((s.stock["bronze"], s.masks, s.hooks, g.score(A)["masks"]), (1, 1, [1], 4))
        for bad in (1, 4, -1, "0", None, True):
            with self.assertRaises(CairnError):
                g.hang(A, bad)
        g.hang(A, 2)
        self.assertEqual((s.credit, s.stock["coin"], s.masks), ("B", 1, 0))
        self.assertFalse(g.acted)


class Stair(unittest.TestCase):
    def test_the_log_follows_the_lamp(self):
        g = game()
        s = rich(g)
        self.assertEqual({(r["who"], r["to"]) for r in g.legal_for(A)["study"]}, {("lamp", "a1")})
        with self.assertRaises(CairnError) as e:
            g.study(A, "log", "a1")
        self.assertIn("further down than the lamp", str(e.exception))
        g.study(A, "lamp", "a1")
        self.assertEqual((s.stock["tile"], s.stock["league"]), (8, 10))
        step(g, ["study", "any", 0])
        g.study(A, "log", "a1")
        self.assertEqual(g.todo[0], ["recruit"])
        g.skip(A)
        self.assertEqual(g.score(A)["stair"], W.LAMP[1][1] + W.LOG[1][1])
        for bad in (("lamp", "c1"), ("lamp", "gate"), ("log", "b1"), ("cat", "a1"), (None, None), (["lamp"], "b1"), ("pane", "gold")):
            step(g, ["study", "any", 0])
            with self.assertRaises(CairnError):
                g.study(A, *bad)

    def test_the_first_lamp_takes_what_lies_there(self):
        g = game()
        g.finds = {"b1": "ingot"}
        for p in (A, B):
            s = rich(g, p, **PLENTY)
            s.lamp = "a1"
            g.study(p, "lamp", "b1")
            self.assertEqual(s.stock["bronze"], 10 if p == A else 9)
            g.done(p)
        self.assertEqual(g.finds, {})

    def test_one_step_at_a_time(self):
        for stair in W.STAIRS:
            for at, tos in W.STAIRS[stair]["ways"].items():
                g = game(stair=stair)
                s = rich(g)
                s.lamp = at
                self.assertEqual({r["to"] for r in g.legal_for(A)["study"] if r["who"] == "lamp"}, set(tos))
                self.assertTrue(all(W.step(stair, to) == W.step(stair, at) + 1 for to in tos))

    def test_the_gate_and_the_mosaic(self):
        g = game(2)
        for i, p in enumerate((B, A)):
            s = rich(g, p, **PLENTY)
            g.turn, s.lamp = g.order.index(p), "g1"
            with self.assertRaises(CairnError):
                g.study(p, "pane", "blue")
            g.study(p, "lamp", "gate")
            self.assertEqual((s.gate, g.score(p)["stair"]), (i, W.LAMP[8][1] + W.GATE_RANK[i]))
            g.done(p)
        for _ in range(2):
            for p in (g.current, g.order[1 - g.turn]):
                g.study(p, "pane", "gold") if g.panes["gold"] else g.study(p, "pane", "blue")
                g.done(p)
        self.assertEqual((g.panes["gold"], g.score(A)["panes"] + g.score(B)["panes"]), (0, 8 * 2 + 4 * 2))
        self.assertFalse(any(r["to"] == "gold" for r in g.legal_for(g.current)["study"]))
        with self.assertRaises(CairnError):
            g.study(g.current, "pane", "gold")

    def test_every_stair_can_be_walked(self):
        for stair in W.STAIRS:
            for seed in range(6):
                rng = random.Random(seed)
                g = game(2, stair=stair)
                s = g.seats[A]
                while s.log != "gate":
                    s.stock = dict(PLENTY)
                    g.turn, g.mains, g.todo = 0, 1, []
                    r = rng.choice([r for r in g.legal_for(A)["study"] if r["who"] != "pane"])
                    g.study(A, r["who"], r["to"])
                self.assertEqual(s.lamp, "gate")


class Undo(unittest.TestCase):
    def test_step_by_step(self):
        g = game()
        s = rich(g)
        s.hand = ["purse", "chain", "stall"]
        states = [g.to_dict() and json.dumps(g.to_dict())]
        for go in (lambda: g.play(A, "purse"), lambda: g.play(A, "stall"), lambda: g.play(A, "chain")):
            go()
            states.append(json.dumps(g.to_dict()))
        seq = g.seq
        for want in reversed(states[:-1]):
            self.assertTrue(g.legal_for(A)["undo"])
            g.undo(A)
            self.assertGreater(g.seq, seq)  # a move meant for before the undo is out of date
            seq = g.seq
            now, old = g.to_dict(), json.loads(want)
            now["seq"] = old["seq"] = 0
            self.assertEqual(json.loads(json.dumps(now)), old)
        with self.assertRaises(CairnError):
            g.undo(A)

    def test_not_after_seeing_something(self):
        g = game()
        s = rich(g)
        s.hand, s.deck = ["purse", "soup"], ["stall", "cat"]
        g.play(A, "purse")
        g.play(A, "soup")  # drew two cards
        self.assertEqual(g.legal_for(A)["undo"], 0)
        with self.assertRaises(CairnError):
            g.undo(A)
        g.play(A, "stall")
        self.assertEqual(g.legal_for(A)["undo"], 1)
        g.undo(A)
        self.assertIn("stall", g.seats[A].hand)

    def test_not_somebody_elses_or_yesterdays(self):
        g = game()
        g.seats[A].hand = ["stall"]
        g.play(A, "stall")
        with self.assertRaises(CairnError):
            g.undo(B)
        g.done(A)
        for p in (A, B):
            with self.assertRaises(CairnError):
                g.undo(p)

    def test_a_refused_move_leaves_nothing_to_undo(self):
        g = game()
        with self.assertRaises(CairnError):
            g.trek(A, "nowhere")
        self.assertEqual(g._back, [])


class Turns(unittest.TestCase):
    def test_order_of_play(self):
        g = game()
        with self.assertRaises(CairnError):
            g.done(A)
        with self.assertRaises(CairnError):
            g.finish(B)
        g.finish(A)
        self.assertEqual(g.current, B)
        g.seats[B].hand = ["stall", "purse"]
        g.play(B, "stall")
        g.done(B)
        g.finish(C)
        self.assertEqual(g.current, B)  # alone now, but still going
        g.play(B, "purse")
        g.finish(B)
        self.assertEqual((g.day, g.current, g.first), (2, B, 1))
        self.assertFalse(any(s.passed for s in g.seats.values()))

    def test_night(self):
        g = game()
        s = g.seats[A]
        s.hand, s.deck, s.table = ["cat"], ["stall"], ["purse", "chain"]
        s.crew = [["cook", False, False]]
        for p in (A, B, C):
            g.finish(p)
        self.assertEqual(s.hand[:2], ["cat", "stall"])  # what was left comes before what was shuffled in
        self.assertEqual((sorted(s.hand[2:]), s.deck, s.table), (["chain", "purse"], [], []))
        self.assertEqual(s.crew, [["cook", False, True]])

    def test_five_days(self):
        g = game()
        firsts = []
        while g.phase != "over":
            if g.current == g.order[g.first] and not any(s.passed for s in g.seats.values()):
                firsts.append(g.current)
            g.finish(g.current)
        self.assertEqual((g.day, firsts), (5, [A, B, C, A, B]))
        self.assertIsNone(g.on_clock())
        self.assertIsNone(g.legal_for(A))
        for go in (lambda: g.finish(A), lambda: g.undo(A), lambda: g.trek(A, "q1")):
            with self.assertRaises(CairnError):
                go()

    def test_scoring_by_hand(self):
        g = game()
        s = g.seats[A]
        s.lamp, s.log, s.gate, s.panes = "gate", "d1", 1, ["gold", "blue"]
        s.masks, s.hooks, s.wardens = 2, [0, 3], [["spider", True], ["beetle", False]]
        s.deck, s.hand, s.table = ["purse", "sketch", "chill"], ["comb"], ["chill", "cracked"]
        s.stock = dict(PLENTY)
        want = {"stair": 17 + 4 + 3, "panes": 12, "masks": 8, "wardens": 10, "cards": 3 + 4 + 3, "chills": -2}
        self.assertEqual(g.score(A), {**want, "total": sum(want.values())})

    def test_ties(self):
        g = game()
        for p, lamp, log in ((A, "a1", ""), (B, "a1", "a1"), (C, "", "")):
            g.seats[p].lamp, g.seats[p].log = lamp, log
        g.seats[A].wardens, g.seats[C].wardens = [], []
        g.seats[A].masks = 0
        g.seats[A].hand += ["grapnel"]  # one point, so A and B are level
        self.assertEqual(g.score(A)["total"], g.score(B)["total"])
        self.assertEqual(g.placings()[:2], [B, A])


class Coming_and_going(unittest.TestCase):
    def test_an_absent_player_loses_a_turn_not_the_day(self):
        g = game()
        g.auto_move()  # A isn't a robot: they're away
        self.assertEqual((g.current, g.seats[A].passed, g.seats[A].stock), (B, False, dict.fromkeys(R.GOODS, 0)))
        g.seats[B].hand = ["stall"]
        g.play(B, "stall")
        g.done(B)
        g.finish(C)
        g.auto_move()
        self.assertFalse(g.seats[A].passed)
        self.assertEqual(g.current, B)

    def test_nobody_waits_for_ever(self):
        g = game()
        for k in range(3000):
            if g.phase == "over":
                break
            g.auto_move()
        self.assertEqual(g.phase, "over")

    def test_a_choice_left_open_is_finished_for_them(self):
        g = game()
        s = rich(g)
        s.hand = ["jar", "chill", "purse"]
        g.play(A, "jar")
        self.assertEqual(g.todo[0][0], "banish")
        while g.current == A:
            g.auto_move()
        self.assertNotIn("chill", s.hand)  # and finished sensibly
        self.assertEqual(g.current, B)

    def test_leaving_and_taking_over(self):
        g = game()
        self.assertTrue(g.remove(B, random.Random(1)))
        self.assertFalse(g.remove(B, random.Random(1)))
        self.assertFalse(g.is_playing(B))
        for bad in (A, "zzzzzzzz", None, 3, ["x"]):
            with self.assertRaises(CairnError):
                g.take_over(bad, "eeeeeeee")
        with self.assertRaises(CairnError):
            g.take_over(B, C)
        banner = g.seats[B].banner
        g.last = {"n": 1, "pid": B, "kind": "night"}
        g.take_over(B, "eeeeeeee")
        self.assertEqual((g.seats["eeeeeeee"].banner, g.order[1], g.last["pid"], g.gone), (banner, "eeeeeeee", "eeeeeeee", []))
        self.assertNotIn(B, json.dumps(g.to_dict()))


def rubbish(rng):
    return rng.choice(JUNK)


JUNK = [None, True, False, -1, 0, 1, 2, 3, 7, 99, 1.5, "", "q1", "q6", "t1", "t7", "d1", "d4", "x9", "hand", "table", "deck", "lamp", "log", "pane", "a1", "b1", "gate", "gold",
        "chill", "purse", "chain", "stall", "eye", "heron", "?", [], ["purse"], ["chill"], ["chill", "chill"], ["purse", 3], [None], {}, {"coin": 1}, [["purse"]]]


def check(t, g):
    """What must be true at every moment."""
    where = Counter(c for c in g.wagon["relic"] + g.wagon["gear"] if c) + Counter(g.gear_deck) + Counter(g.relic_deck)
    people = Counter(g.crew_deck) + Counter(c for c in g.offer if c)
    wardens = Counter(g.warden_deck) + Counter(x["warden"] for x in g.spots.values() if x["warden"])
    masks = sum(len(x["masks"]) for x in g.spots.values())
    for s in g.seats.values():
        t.assertGreaterEqual(min(s.stock.values()), 0)
        where += Counter(c for c in s.cards if c in R.GEAR or c in R.RELICS)
        for c in ("purse", "chain", "mule"):
            t.assertLessEqual(s.cards.count(c), R.START_DECK.count(c))
        people += Counter(c[0] for c in s.crew)
        t.assertLessEqual(len(s.crew), R.CREW_MAX)
        wardens += Counter(w[0] for w in s.wardens)
        masks += s.masks + len(s.hooks)
        t.assertGreaterEqual(s.masks, 0)
        t.assertEqual(len(set(s.hooks)), len(s.hooks))
        t.assertLessEqual(W.step(g.stair, s.log), W.step(g.stair, s.lamp))
        t.assertEqual(s.gate is not None, s.lamp == "gate")
        t.assertTrue(all(h is None or h in W.CAMPS or g.spots[h]["tile"] for h in s.scouts))
    t.assertLessEqual(max(where.values()), 1)
    t.assertEqual(people, Counter(list(R.CREW)))
    t.assertEqual(wardens, Counter(list(R.WARDENS)))
    t.assertEqual(masks, sum(R.MASKS_AT.values()))
    for h in W.SITES:
        t.assertLessEqual(sum(s.scouts.count(h) for s in g.seats.values()), len(W.berths(h, len(g.order))))
    for k in W.PANES:
        t.assertEqual(g.panes[k] + sum(s.panes.count(k) for s in g.seats.values()), len(g.order))
    if g.phase != "over":
        t.assertFalse(g.me.passed)
        t.assertTrue(g.acted or g.mains >= 1)
        t.assertTrue(all(not s.credit and not s.perk for p, s in g.seats.items() if p != g.current))


class Fuzz(unittest.TestCase):
    CALLS = {"choose": 2, "skip": 0, "trek": 2, "settle": 1, "buy": 1, "play": 1, "study": 2, "use": 1, "favour": 1, "hang": 1, "done": 0, "finish": 0, "undo": 0}

    def test_rubbish_changes_nothing(self):
        for seed in range(5):
            rng = random.Random(seed)
            g = Game.start(IDS[:3], rng=rng)
            for k in range(1100):
                if g.phase == "over":
                    break
                if k % 9 == 0:  # keep the game moving through all kinds of moments
                    pid = g.current
                    bot.play(g, pid, 1)
                    g.plan = None
                name = rng.choice(list(self.CALLS))
                args = [rubbish(rng) for _ in range(self.CALLS[name])]
                before = snap(g)
                try:
                    getattr(g, name)(rng.choice([*IDS[:3], "zz"]), *args)
                except CairnError:
                    self.assertEqual(before, snap(g), (name, args))
                check(self, g)

    def play(self, seed, n, skills):
        rng = random.Random(seed)
        ids = IDS[:n]
        g = Game.start(ids, rng=rng, bots={p: rng.choice(skills) for p in ids[1:]})
        g.gone = [ids[0]]  # a person's seat, played by a robot: it remembers how to undo
        moves = 0
        while g.phase != "over":
            seq = g.seq
            g.auto_move()
            moves += 1
            self.assertGreater(g.seq, seq)
            check(self, g)
            if moves % 11 == 0:  # the game survives being put away and taken out again
                d = json.loads(json.dumps(g.to_dict()))
                h = Game.from_dict(d)
                self.assertEqual(json.dumps(h.to_dict(), sort_keys=True), json.dumps(d, sort_keys=True))
                for p in (*ids, None):
                    self.assertEqual(json.dumps([h.view(p), h.legal_for(p)], sort_keys=True).replace('"undo": 0', ""), json.dumps([g.view(p), g.legal_for(p)], sort_keys=True).replace('"undo": 0', ""))
                h.log, h._rng = g.log, g._rng
                g = h
            self.assertLess(moves, 3000)
        t = g.table()
        self.assertEqual((g.winner, g.day), (t[0]["id"], 5))
        self.assertEqual([r["total"] for r in t], sorted((r["total"] for r in t), reverse=True))
        return g

    def test_whole_games_for_two(self):
        for seed in range(7):
            self.play(seed, 2, (0, 1, 2))

    def test_whole_games_for_three(self):
        for seed in range(5):
            self.play(100 + seed, 3, (0, 1, 2))

    def test_whole_games_for_four(self):
        for seed in range(4):
            self.play(200 + seed, 4, (0, 1, 2))

    def test_the_offered_moves_are_the_legal_ones(self):
        """What a player is offered works, and what they aren't offered doesn't."""
        rng = random.Random(4)
        g = Game.start(IDS, rng=rng, bots={p: 2 for p in IDS})
        tried = Counter()
        while g.phase != "over" and tried["moments"] < 60:
            for _ in range(rng.randint(1, 7)):
                g.auto_move()
            if g.phase == "over":
                break
            tried["moments"] += 1
            pid, l = g.current, g.legal_for(g.current)
            s = g.seats[pid]
            offered = {
                *(("trek", h) for h, r in l.get("trek", {}).items() if "pay" in r), *(("settle", h) for h, r in l.get("settle", {}).items() if r["ok"]),
                *(("buy", c) for c, r in l.get("buy", {}).items() if r["ok"]), *(("study", r["who"], r["to"]) for r in l.get("study", ()) if r["ok"]),
                *(("play", c) for c, v in l.get("play", {}).items() if v is True), *(("use", i) for i in l.get("crew", ())), *(("favour", i) for i in l.get("favours", ())),
                *(("hang", i) for i in l.get("hooks", ())), *((("done",),) if l["kind"] == "act" and l["acted"] else ()),
                *((("finish",),) if l["kind"] == "act" and not l["acted"] else ()), *(tuple(m) for m in (bot.options(g, pid) if l["kind"] == "step" else ()) if m[0] == "choose"),
                *((("skip",),) if l["kind"] == "step" else ())}
            every = {*(("trek", h) for h in W.SITES), *(("settle", h) for h in W.SPOTS), *(("buy", c) for c in (*R.GEAR, *R.RELICS)), *(("play", c) for c in CARD if c != "?"),
                     *(("study", w, a) for w in ("lamp", "log") for a in W.STAIRS[g.stair]["landings"]), *(("study", "pane", k) for k in W.PANES),
                     *(("use", i) for i in range(3)), *(("favour", i) for i in range(len(s.wardens) + 1)), *(("hang", i) for i in range(5)), ("done",), ("finish",), ("skip",)}
            for m in offered | every:
                t = Game.from_dict(json.loads(json.dumps(g.to_dict())))
                t._rng = random.Random(1)
                try:
                    getattr(t, m[0])(pid, *m[1:])
                    ok = True
                except CairnError:
                    ok = False
                self.assertEqual(ok, m in offered, (m, l))
                tried[ok] += 1
        self.assertGreater(tried[True], 300)
        self.assertGreater(tried[False], 3000)


class Robots(unittest.TestCase):
    def test_they_only_know_what_they_could_see(self):
        """Shuffle everything a robot can't see, and it does exactly the same thing."""
        for seed in range(4):
            rng = random.Random(seed)
            ids = IDS[:3]
            g = Game.start(ids, rng=rng, bots={p: 2 for p in ids})
            for k in range(170):
                if g.phase == "over":
                    break
                pid = g.current
                a, b = (Game.from_dict(json.loads(json.dumps(g.to_dict()))) for _ in range(2))
                for x in ("gear_deck", "relic_deck", "crew_deck", "ledge_deck", "gorge_deck", "warden_deck"):
                    rng.shuffle(getattr(b, x))
                for p, s in b.seats.items():
                    rng.shuffle(s.deck)
                    if p != pid:
                        pool = s.hand + s.deck
                        rng.shuffle(pool)
                        s.hand, s.deck = pool[:len(s.hand)], pool[len(s.hand):]
                for t in (a, b):
                    t._rng = random.Random(9)
                    t.auto_move()
                said = [e["text"].split(" (")[0] for e in a.log if e.get("pid") == pid][:1], [e["text"].split(" (")[0] for e in b.log if e.get("pid") == pid][:1]
                if not (said[0] and said[0][0].startswith("finds")):  # what's found there is up to the deck
                    self.assertEqual(*said)
                g.auto_move()

    def test_better_robots_do_better(self):
        total = {0: 0, 2: 0}
        for seed in range(14):
            skill = {A: 0, B: 2} if seed % 2 else {A: 2, B: 0}
            g = Game.start([A, B], rng=random.Random(seed), bots=skill)
            while g.phase != "over":
                g.auto_move()
            for p, k in skill.items():
                total[k] += g.score(p)["total"]
        self.assertGreater(total[2], total[0])

    def test_a_copy_is_separate(self):
        g = game(3)
        rich(g)
        g.seats[A].crew = [["cook", False, True]]
        before = json.dumps(g.to_dict())
        t = g.copy()
        for p, s in t.seats.items():
            self.assertEqual(set(vars(s)), set(vars(g.seats[p])))
            for k, v in vars(s).items():
                if isinstance(v, (list, dict)):
                    self.assertIsNot(v, getattr(g.seats[p], k), k)
        while t.phase != "over":
            t._rng = random.Random(1)
            t.finish(t.current)
        self.assertEqual(json.dumps(g.to_dict()), before)


class Views(unittest.TestCase):
    def test_secrets(self):
        g = game(3)
        for who in (A, B, None):
            v = g.view(who)
            text = json.dumps(v)
            for k in ("gear_deck", "relic_deck", "crew_deck", "ledge_deck", "gorge_deck", "warden_deck"):
                self.assertNotIn(k, text)
            for row in v["players"]:
                self.assertFalse({"hand", "pile"} & set(row))
                self.assertIsInstance(row["deck"], int)
            self.assertEqual("hand" in v, who is not None)
        s = g.seats[A]
        s.deck = ["mule", "chill", "stall"]
        self.assertEqual(g.view(A)["pile"], ["chill", "mule", "stall"])  # what, but not in what order
        self.assertIsNone(g.legal_for(B))


if __name__ == "__main__":
    unittest.main()
