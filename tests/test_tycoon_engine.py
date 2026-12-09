import json
import random
import unittest

from games.tycoon import bot
from games.tycoon.board import (AUDIT_FINE, AUDIT_SPACE, LEVEL_MULT, MARKET_SPACE, METRO_RENT, SALARY, SHARES,
                                SPACES, START_CASH, bank_buyback, base_rent, build_cost, share_price, space_index)
from games.tycoon.engine import BANK, Game, TycoonError


class Dice:
    """A stand-in rng: randint returns scripted values; everything else is seeded."""

    def __init__(self, rolls, seed=0):
        self.rolls = list(rolls)
        self.r = random.Random(seed)

    def randint(self, a, b):
        return self.rolls.pop(0) if self.rolls else self.r.randint(a, b)

    def choice(self, seq):
        return self.r.choice(seq)

    def shuffle(self, seq):
        self.r.shuffle(seq)


def new(n=3, **kw):
    return Game.start([f"p{i}" for i in range(n)], rng=random.Random(1), **kw)


def own(g, idx, shares, level=0):
    g.props[str(idx)] = {"shares": dict(shares), "level": level, "ctrl": None}
    g._recount(idx)


ROPE, FISH = space_index("Margao"), space_index("Panaji")  # Goa (2 cities)
SPICE, COPPER, SILK = space_index("Jodhpur"), space_index("Udaipur"), space_index("Jaipur")  # Rajasthan
RED, BLUE = space_index("Howrah Junction"), space_index("Chennai Central")
POWER, WATER = space_index("Power Grid"), space_index("Jal Board")


def P(i):
    return SPACES[i]["price"]


class Rent(unittest.TestCase):
    def test_rent_is_a_dividend(self):
        g = new()
        own(g, SPICE, {"p0": 6, "p1": 4})
        rent = base_rent(P(SPICE))
        to = g._rent_split(SPICE, rent, "p2")
        self.assertEqual(sum(to.values()), rent)
        self.assertEqual(to["p0"], rent * 6 // 10 + (rent - rent * 6 // 10 - rent * 4 // 10))
        self.assertEqual(to["p1"], rent * 4 // 10)
        # a shareholder who lands pays only for the shares they don't hold
        to = g._rent_split(SPICE, 100, "p1")
        self.assertEqual(to, {"p0": 60})
        own(g, COPPER, {"p0": 7, BANK: 3})
        self.assertEqual(g._rent_split(COPPER, 100, "p2"), {"p0": 70, BANK: 30})

    def test_landing_pays_everyone(self):
        g = new()
        own(g, SPICE, {"p1": 6, "p2": 4})
        g.roll("p0", Dice([2, 3]))  # 0 -> 5
        rent = base_rent(P(SPICE))
        self.assertEqual(g.players["p0"]["cash"], START_CASH - rent)
        self.assertEqual(g.players["p1"]["cash"] + g.players["p2"]["cash"], 2 * START_CASH + rent)
        self.assertEqual(g.phase, "manage")

    def test_chair_double_rent_and_building(self):
        g = new()
        own(g, ROPE, {"p0": SHARES})
        self.assertIsNone(g.chair(0), "Fishmarket Row is still unowned")
        own(g, FISH, {"p1": 9, "p0": 1})
        self.assertEqual(g.chair(0), "p0", "11 of 20 shares is a majority")
        self.assertEqual(g.rent(ROPE, 7), base_rent(P(ROPE)) * 2)
        with self.assertRaises(TycoonError):
            g.build("p1", FISH)
        g.build("p0", FISH)  # the Chair can build even where they hold little
        g.build("p0", FISH)
        self.assertEqual(g.prop(FISH)["level"], 2)
        self.assertEqual(g.rent(FISH, 7), base_rent(P(FISH)) * LEVEL_MULT[2])
        self.assertEqual(g.players["p0"]["cash"], START_CASH - 2 * build_cost(P(FISH)))
        g.demolish("p0", FISH)
        self.assertEqual(g.players["p0"]["cash"], START_CASH - 2 * build_cost(P(FISH)) + build_cost(P(FISH)) // 2)
        g._move_shares(FISH, "p0", "p1", 1)
        self.assertIsNone(g.chair(0), "10 of 20 isn't a majority")
        with self.assertRaises(TycoonError):
            g.build("p0", ROPE)

    def test_joint_districts(self):
        g = new()
        own(g, SPICE, {"p0": SHARES})
        own(g, COPPER, {"p0": SHARES})
        own(g, SILK, {"p1": SHARES})
        self.assertEqual(g.chair(1), "p0", "two of three lots: 66% — the Chair")
        g.build("p0", SILK)
        before = g.players["p1"]["cash"]
        g.players["p2"]["pos"] = SILK - 3
        g.turn = 2
        g.roll("p2", Dice([1, 2]))
        self.assertEqual(g.players["p1"]["cash"], before + base_rent(P(SILK)) * LEVEL_MULT[1],
                         "the minority owner collects the higher rent the Chair paid for")

    def test_metro_and_utility(self):
        g = new()
        own(g, RED, {"p0": SHARES})
        self.assertEqual(g.rent(RED, 7), METRO_RENT[0])
        own(g, BLUE, {"p0": 6, "p1": 4})
        self.assertEqual(g.rent(RED, 7), METRO_RENT[1])
        own(g, POWER, {"p1": SHARES})
        self.assertEqual(g.rent(POWER, 8), 40)
        own(g, WATER, {"p1": 7, "p0": 3})
        self.assertEqual(g.rent(POWER, 8), 96)


class BankAndAuctions(unittest.TestCase):
    def test_bank_market(self):
        g = new()
        own(g, SPICE, {"p0": SHARES})
        g.sell_to_bank("p0", SPICE, 4)
        self.assertEqual(g.players["p0"]["cash"], START_CASH + 4 * bank_buyback(P(SPICE)))
        self.assertEqual(g.prop(SPICE)["shares"], {"p0": 6, BANK: 4})
        g.turn = 1
        g.buy_from_bank("p1", SPICE, 2)
        self.assertEqual(g.players["p1"]["cash"], START_CASH - 2 * share_price(P(SPICE)))
        g.market = True
        g.buy_from_bank("p1", SPICE, 2)
        self.assertEqual(g.players["p1"]["cash"], START_CASH - 2 * share_price(P(SPICE)) - 2 * ((share_price(P(SPICE)) + 1) // 2))
        with self.assertRaises(TycoonError):
            g.buy_from_bank("p1", SPICE, 1)
        with self.assertRaises(TycoonError):
            g.sell_to_bank("p0", SPICE, 11)

    def test_declining_starts_an_open_auction(self):
        g = new()
        g.roll("p0", Dice([2, 3]))
        self.assertEqual((g.phase, g.pending_buy), ("buy", SPICE))
        g.decline("p0", "open")
        self.assertIsNotNone(g.auction)
        self.assertIsNone(g.on_clock())
        g.bid("p1", 50)
        with self.assertRaises(TycoonError):
            g.bid("p2", 50)
        g.bid("p2", 70)
        g.bid("p0", 80)
        with self.assertRaises(TycoonError):
            g.roll("p0", Dice([1, 1]))
        g.fold_bid("p1")
        g.fold_bid("p2")
        self.assertTrue(g.auction_settled({"p0", "p1", "p2"}))
        g.close_auction(random.Random(0))
        self.assertEqual(g.prop(SPICE)["shares"], {"p0": SHARES})
        self.assertEqual(g.players["p0"]["cash"], START_CASH - 80)
        self.assertEqual(g.phase, "manage")

    def test_blind_auction_is_sealed(self):
        g = new()
        g.roll("p0", Dice([2, 3]))
        g.decline("p0", "blind")
        g.bid("p1", 90)
        g.bid("p2", 90)
        g.bid("p0", 40)
        v = g.view("p0")
        self.assertEqual(v["auction"]["mine"], 40)
        self.assertNotIn("90", json.dumps(v["auction"]))
        self.assertTrue(g.auction_settled({"p0", "p1", "p2"}))
        g.close_auction(random.Random(3))
        res = g.last_auction
        self.assertIn(res["winner"], ("p1", "p2"), "a tie is decided at random")
        self.assertEqual(res["bids"], {"p0": 40, "p1": 90, "p2": 90}, "all bids are shown once it closes")
        with self.assertRaises(TycoonError):
            g.bid("p1", 10)

    def test_no_bids_leaves_it_with_the_bank(self):
        g = new()
        g.roll("p0", Dice([2, 3]))
        g.decline("p0", "blind")
        g.close_auction(random.Random(0))
        self.assertIsNone(g.prop(SPICE))

    def test_floating_shares(self):
        g = new()
        own(g, SILK, {"p0": SHARES})
        g.float_shares("p0", SILK, 4, "open")
        with self.assertRaises(TycoonError):
            g.bid("p0", 10)  # can't bid on your own shares
        g.bid("p1", 55)
        g.close_auction(random.Random(0))
        self.assertEqual(g.prop(SILK)["shares"], {"p0": 6, "p1": 4})
        self.assertEqual(g.players["p0"]["cash"], START_CASH + 55)
        g.float_shares("p0", SILK, 2, "blind")
        g.close_auction(random.Random(0))
        self.assertEqual(g.prop(SILK)["shares"], {"p0": 6, "p1": 4}, "no bids, no sale")
        with self.assertRaises(TycoonError):
            g.float_shares("p0", SILK, 7, "open")


class Trading(unittest.TestCase):
    def test_trade_swaps_shares_cash_and_passes(self):
        g = new()
        own(g, SPICE, {"p0": SHARES})
        own(g, RED, {"p1": SHARES})
        own(g, BLUE, {"p1": SHARES})
        g.players["p1"]["passes"] = 1
        t = g.propose("p0", "p1", {"shares": {str(SPICE): SHARES}, "cash": 50}, {"shares": {str(RED): 10, str(BLUE): 5}, "passes": 1})
        self.assertEqual(g.view("p2")["trades"], [], "offers are private")
        self.assertEqual(len(g.view("p1")["trades"]), 1)
        with self.assertRaises(TycoonError):
            g.respond("p2", t["id"], True)
        g.respond("p1", t["id"], True)
        self.assertEqual(g.prop(SPICE)["shares"], {"p1": SHARES})
        self.assertEqual(g.prop(RED)["shares"], {"p0": SHARES})
        self.assertEqual(g.prop(BLUE)["shares"], {"p1": 5, "p0": 5})
        self.assertEqual(g.prop(BLUE)["ctrl"], "p1", "a tie leaves control where it was")
        self.assertEqual((g.players["p0"]["passes"], g.players["p1"]["passes"]), (1, 0))
        self.assertEqual(g.players["p0"]["cash"], START_CASH - 50)
        self.assertTrue(any("make a deal" in e["text"] for e in g.log))

    def test_stale_and_bad_offers(self):
        g = new()
        own(g, SPICE, {"p0": SHARES})
        with self.assertRaises(TycoonError):
            g.propose("p0", "p1", {"cash": 99999}, {})
        with self.assertRaises(TycoonError):
            g.propose("p0", "p1", {}, {})
        with self.assertRaises(TycoonError):
            g.propose("p0", "p0", {"cash": 1}, {})
        with self.assertRaises(TycoonError):
            g.propose("p0", "p1", {"shares": {str(SPICE): 11}}, {})
        t = g.propose("p0", "p1", {"shares": {str(SPICE): 5}}, {"cash": 100})
        g.sell_to_bank("p0", SPICE, 8)
        with self.assertRaises(TycoonError):
            g.respond("p1", t["id"], True)
        g.cancel_trade("p0", t["id"])
        self.assertEqual(g.trades, [])
        for _ in range(3):
            g.propose("p0", "p1", {"cash": 1}, {})
        with self.assertRaises(TycoonError):
            g.propose("p0", "p2", {"cash": 1}, {})


class Debt(unittest.TestCase):
    def test_raise_cash_then_pay(self):
        g = new()
        own(g, SPICE, {"p1": SHARES}, level=5)
        own(g, COPPER, {"p0": SHARES})
        g.players["p0"]["cash"] = 100
        g.roll("p0", Dice([2, 3]))
        self.assertEqual(g.phase, "debt")
        owe = g.debt["amount"]
        self.assertEqual(owe, base_rent(P(SPICE)) * LEVEL_MULT[5])
        with self.assertRaises(TycoonError):
            g.pay_debt("p0")
        with self.assertRaises(TycoonError):
            g.end_turn("p0")
        g.float_shares("p0", COPPER, 5, "open")
        g.bid("p2", 700)
        g.close_auction(random.Random(0))
        self.assertEqual(g.phase, "debt")
        g.pay_debt("p0")
        self.assertEqual(g.phase, "manage")
        self.assertEqual(g.players["p0"]["cash"], 800 - owe)

    def test_bankrupt_shares_go_to_the_creditor(self):
        g = new()
        own(g, SPICE, {"p1": SHARES}, level=5)
        own(g, SILK, {"p0": 6, "p2": 4})
        g.players["p0"]["cash"] = 10
        g.roll("p0", Dice([2, 3]))
        g.go_bankrupt("p0")
        self.assertTrue(g.players["p0"]["bankrupt"])
        self.assertEqual(g.prop(SILK)["shares"], {"p1": 6, "p2": 4})
        self.assertEqual(g.current, "p1")
        self.assertEqual(g.phase, "roll")

    def test_others_are_liquidated_automatically(self):
        g = new()
        own(g, SPICE, {"p1": SHARES})
        g.players["p1"]["cash"] = 5
        g._apply("p0", {"do": "each", "n": 20}, random.Random(0), 0)
        self.assertEqual(g.prop(SPICE)["shares"].get(BANK), 3)
        self.assertEqual(g.players["p1"]["cash"], 5 + 3 * bank_buyback(P(SPICE)) - 20)
        g.players["p2"]["cash"] = 0
        g._apply("p0", {"do": "each", "n": 20}, random.Random(0), 0)
        self.assertTrue(g.players["p2"]["bankrupt"])


class AuditAndDice(unittest.TestCase):
    def test_busted_and_ways_out(self):
        g = new()
        g.players["p0"]["pos"] = 23
        g.roll("p0", Dice([3, 4]))  # -> 30 Income Tax Raid!
        self.assertEqual((g.players["p0"]["pos"], g.players["p0"]["audit"]), (AUDIT_SPACE, True))
        g.end_turn("p0")
        g.end_turn("p1") if g.phase == "manage" else None
        g.turn = 0
        g.phase = "roll"
        g.pay_fine("p0")
        self.assertEqual(g.players["p0"]["cash"], START_CASH - AUDIT_FINE)
        self.assertFalse(g.players["p0"]["audit"])
        g.players["p0"]["audit"] = True
        g.players["p0"]["passes"] = 1
        g.use_pass("p0")
        self.assertFalse(g.players["p0"]["audit"])

    def test_three_failed_tries(self):
        g = new()
        g._send_to_audit("p0")
        g.phase = "roll"
        for i in range(2):
            g.roll("p0", Dice([1, 2]))
            self.assertTrue(g.players["p0"]["audit"])
            g.phase = "roll"
        g.roll("p0", Dice([1, 2]))
        self.assertFalse(g.players["p0"]["audit"])
        self.assertEqual(g.players["p0"]["pos"], AUDIT_SPACE + 3)
        self.assertEqual(g.players["p0"]["cash"], START_CASH - AUDIT_FINE - base_rent(160) * 0)

    def test_doubles(self):
        g = new()
        g.roll("p0", Dice([3, 3]))  # -> 6, Howrah Junction
        g.decline("p0", "open")
        g.close_auction(random.Random(0))
        self.assertTrue(g.again)
        with self.assertRaises(TycoonError):
            g.end_turn("p0")
        g.roll("p0", Dice([2, 2]))  # -> 10, just visiting Audit
        self.assertEqual(g.phase, "manage")
        g.roll("p0", Dice([1, 1]))
        self.assertTrue(g.players["p0"]["audit"], "three doubles in a row")
        g.end_turn("p0")
        self.assertEqual(g.current, "p1")

    def test_salary_and_spaces(self):
        g = new()
        g.players["p0"]["pos"] = 33
        g.roll("p0", Dice([2, 5]))  # 33 -> 0: landing on Payday pays too
        self.assertEqual(g.players["p0"]["cash"], START_CASH + SALARY)
        g2 = new()
        own(g2, SPICE, {"p0": SHARES})
        g2.players["p0"]["pos"] = 21
        g2.roll("p0", Dice([1, 3]))  # -> 25 Dalal Street
        self.assertEqual(g2.players["p0"]["cash"], START_CASH + 2 * SHARES)
        g3 = new()
        g3.players["p0"]["pos"] = 0
        g3.roll("p0", Dice([1, 3]))  # -> 4 GST Office
        self.assertEqual(g3.players["p0"]["cash"], START_CASH - START_CASH // 10)
        g4 = new()
        g4.players["p0"]["pos"] = 16
        g4.roll("p0", Dice([1, 3]))  # -> 20 Sunday Bazaar
        self.assertTrue(g4.market)
        self.assertEqual(MARKET_SPACE, 20)

    def test_cards_apply(self):
        g = new()
        own(g, SPICE, {"p0": SHARES})
        g._apply("p0", {"do": "dividend_all", "n": 3}, random.Random(0), 0)
        self.assertEqual(g.players["p0"]["cash"], START_CASH + 30)
        g._apply("p0", {"do": "move_to", "to": 0}, random.Random(0), 0)
        self.assertEqual(g.players["p0"]["cash"], START_CASH + 30 + SALARY)
        g._apply("p0", {"do": "nearest", "kind": "metro"}, random.Random(0), 0)
        self.assertEqual(g.players["p0"]["pos"], RED)
        self.assertEqual(g.phase, "buy")


class Ending(unittest.TestCase):
    def test_round_limit_and_net_worth(self):
        g = new(2, rounds=2)
        own(g, SPICE, {"p1": SHARES}, level=2)
        self.assertEqual(g.net_worth("p1"), START_CASH + P(SPICE) + 2 * build_cost(P(SPICE)))
        for _ in range(4):
            g.phase = "manage"
            g.again = False
            g.end_turn(g.current)
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, ["p1"])

    def test_leaving_and_last_standing(self):
        g = new(3)
        own(g, SPICE, {"p0": SHARES})
        g.remove("p0")
        self.assertEqual(g.prop(SPICE)["shares"], {BANK: SHARES})
        self.assertEqual(g.current, "p1")
        g.remove("p2")
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winners, ["p1"])

    def test_persistence(self):
        g = new()
        own(g, SPICE, {"p0": 7, "p1": 3}, level=1)
        g.roll("p0", Dice([1, 2]))
        g2 = Game.from_dict(json.loads(json.dumps(g.to_dict())))
        self.assertEqual(g2.view("p0"), g.view("p0"))


class Fuzz(unittest.TestCase):
    def test_bot_games(self):
        rng = random.Random(11)
        for trial in range(25):
            n = rng.randint(2, 5)
            g = Game.start([f"p{i}" for i in range(n)], rng=rng, rounds=rng.choice([0, 15, 25]))
            for _ in range(3000):
                if g.phase == "over":
                    break
                if g.auction:
                    for pid in list(g.auction["eligible"]):
                        b = bot.bid_for(g, pid, rng)
                        try:
                            g.bid(pid, b) if b is not None else g.fold_bid(pid)
                        except TycoonError:
                            g.fold_bid(pid)
                    g.close_auction(rng)
                    continue
                if rng.random() < 0.05:
                    pid = rng.choice(g.active())
                    t = bot.pick_trade(g, pid, rng)
                    if t:
                        tr = g.propose(pid, *t)
                        g.respond(t[0], tr["id"], bot.judge_trade(g, t[0], tr))
                if rng.random() < 0.01:
                    g.remove(rng.choice(g.active()))
                    continue
                if rng.random() < 0.05:
                    g.auto_move(rng)
                else:
                    bot.act(g, rng)
                for key, pr in g.props.items():
                    self.assertEqual(sum(pr["shares"].values()), SHARES)
                    self.assertTrue(0 <= pr["level"] <= 5)
                for p in g.players.values():
                    if not p["bankrupt"] and not (g.phase == "debt" and p["id"] == g.current):
                        self.assertGreaterEqual(p["cash"], 0)
                json.dumps(g.view("p0"))
            if g.rounds:
                self.assertEqual(g.phase, "over", trial)
            if g.phase == "over":
                self.assertTrue(g.winners or len(g.active()) == 0)


class IndiaEdition(unittest.TestCase):
    def test_board(self):
        from games.tycoon.board import DECKS, GROUP_LOTS, GROUPS, METROS, N_SPACES, UTILITIES
        self.assertEqual(N_SPACES, 40)
        self.assertEqual(len(GROUPS), 8)
        self.assertEqual(sum(len(v) for v in GROUP_LOTS.values()), 22)
        self.assertEqual(len(METROS), 4)
        self.assertEqual(len(UTILITIES), 2)
        self.assertEqual(SPACES[AUDIT_SPACE]["kind"], "audit")
        self.assertEqual(SPACES[30]["kind"], "busted")
        self.assertEqual(SPACES[39]["name"], "Mumbai")
        prices = [SPACES[i]["price"] for g in sorted(GROUP_LOTS) for i in GROUP_LOTS[g]]
        self.assertEqual(prices, sorted(prices), "states get pricier around the board")
        for deck in DECKS.values():
            self.assertEqual(len(deck), 18)
            self.assertEqual(len({c["id"] for c in deck}), 18)
        for c in DECKS["headline"] + DECKS["fortune"]:
            if c["do"] == "move_to":
                self.assertLess(c["to"], N_SPACES)

    def test_every_card_runs(self):
        from games.tycoon.board import DECKS
        for card in DECKS["headline"] + DECKS["fortune"]:
            g = new()
            own(g, SPICE, {"p0": 6, "p1": 4}, level=2)
            own(g, COPPER, {"p0": SHARES})
            own(g, SILK, {"p0": SHARES})
            g.players["p0"]["pos"] = 8
            g._apply("p0", card, random.Random(1), 0)
            for pr in g.props.values():
                self.assertEqual(sum(pr["shares"].values()), SHARES)
            json.dumps(g.view("p0"))

    def test_share_cards(self):
        g = new()
        own(g, SPICE, {"p0": 6, "p1": 4})
        own(g, COPPER, {"p0": SHARES})
        own(g, SILK, {"p0": SHARES})
        own(g, RED, {"p1": SHARES})
        rng = random.Random(0)
        g._apply("p0", {"do": "per_share", "n": 3}, rng, 0)
        self.assertEqual(g.players["p0"]["cash"], START_CASH + 26 * 3)
        g._apply("p0", {"do": "per_control", "n": 15}, rng, 0)
        self.assertEqual(g.players["p0"]["cash"], START_CASH + 78 + 45)
        g._apply("p0", {"do": "chair_bonus", "n": 100}, rng, 0)
        self.assertEqual(g.players["p0"]["cash"], START_CASH + 78 + 45 + 100)
        before = g.players["p0"]["cash"]
        g._apply("p0", {"do": "sebi"}, rng, 0)
        self.assertEqual(g.prop(SILK)["shares"], {"p0": 9, BANK: 1}, "the priciest holding loses a share")
        self.assertEqual(g.players["p0"]["cash"], before + bank_buyback(P(SILK)))
        g._apply("p0", {"do": "market"}, rng, 0)
        self.assertTrue(g.market)
        g.market = False
        g._apply("p1", {"do": "market"}, rng, 0)
        self.assertFalse(g.market, "only the player on turn gets the half-price bazaar")
        g._apply("p0", {"do": "per_share", "n": -3}, rng, 0)
        self.assertEqual(g.players["p0"]["cash"], before + bank_buyback(P(SILK)) - 25 * 3)

    def test_rupees(self):
        from games.tycoon.engine import money
        self.assertEqual(money(1500), "₹1,500")
        self.assertEqual(money(-20), "-₹20")
        g = new()
        self.assertIn("₹1,500", g.log[0]["text"])


if __name__ == "__main__":
    unittest.main()
