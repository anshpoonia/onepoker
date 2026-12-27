import json
import random
import unittest
from collections import Counter

from felt import fairness
from games.kabom.engine import FULL_DECK, MAX_CARDS, Game, KabomError, points


def game(*hands, draws=(), ready=True, **rules):
    """A game where seat i holds hands[i] and the draw pile starts with ``draws``. Seat 0 opens."""
    hands = [h.split() for h in hands]
    n = len(hands)

    class First(random.Random):
        def randrange(self, *a):
            return 0
    top = [hands[k % n][k // n] for k in range(4 * n)] + list(draws)
    left = Counter(FULL_DECK) - Counter(top)
    assert sum(left.values()) == len(FULL_DECK) - len(top), "more copies than the deck has"
    g = Game.start([("abcdef"[i], i) for i in range(n)], rng=First(1), deck=top + sorted(left.elements()), **rules)
    if ready:
        g.advance()
    return g


def slots(g, pid):
    return g.player(pid).slots


def cards_in_play(g):
    c = Counter(g.stock) + Counter(g.pile) + Counter(v for p in g.players for v in p.slots if v is not None)
    if g.drawn:
        c[g.drawn] += 1
    return c


class Deck(unittest.TestCase):
    def test_deck(self):
        self.assertEqual(len(FULL_DECK), 56)
        c = Counter(FULL_DECK)
        self.assertEqual([c["1"], c["10"], c["0"], c["-1"], c["peek"], c["swap"], c["look"]], [4, 4, 2, 2, 4, 4, 4])
        self.assertEqual([points(v) for v in ("7", "0", "-1", "peek")], [7, 0, -1, 11])


class Memorising(unittest.TestCase):
    def test_only_your_bottom_two(self):
        g = game("1 2 3 4", "5 6 7 8", ready=False)
        self.assertEqual(g.view("a")["shown"], [{"owner": "a", "slot": 2, "v": "3"}, {"owner": "a", "slot": 3, "v": "4"}])
        self.assertEqual(g.view(None)["shown"], [])
        g.ready("a")
        self.assertEqual(g.view("a")["shown"], [], "once is once")
        self.assertFalse(g.all_ready({"a", "b"}))
        g.ready("b")
        self.assertTrue(g.all_ready({"a", "b"}))
        g.advance()
        self.assertEqual((g.phase, g.on_clock()), ("turn", "a"))


class Turns(unittest.TestCase):
    def test_draw_and_keep(self):
        g = game("1 2 3 9", "5 6 7 8", draws=["4"])
        with self.assertRaises(KabomError):
            g.keep("a", 0)
        g.draw("a")
        self.assertEqual(g.view("a")["drawn"], "4")
        self.assertIsNone(g.view("b")["drawn"])
        self.assertTrue(g.view("b")["holding"])
        g.keep("a", 3)
        self.assertEqual(slots(g, "a"), ["1", "2", "3", "4"])
        self.assertEqual((g.pile[-1], g.on_clock()), ("9", "b"))

    def test_draw_and_discard(self):
        g = game("1 2 3 9", "5 6 7 8", draws=["10"])
        g.draw("a")
        with self.assertRaises(KabomError):
            g.use("a")  # not an action card
        g.discard("a")
        self.assertEqual((g.pile, g.on_clock()), (["10"], "b"))

    def test_peek(self):
        g = game("1 2 3 9", "5 6 7 8", draws=["peek"])
        g.draw("a")
        g.use("a")
        self.assertEqual(g.pile, ["peek"])
        g.target("a", "b", 2)
        self.assertEqual(g.view("a")["shown"], [{"owner": "b", "slot": 2, "v": "7"}])
        self.assertEqual(g.view("b")["shown"], [])
        self.assertNotIn("v", g.view("b")["looked"])
        with self.assertRaises(KabomError):
            g.swap("a", 0, "b", 2)
        g.done("a")
        self.assertEqual(g.view("a")["shown"], [])
        self.assertEqual(g.on_clock(), "b")

    def test_blind_swap(self):
        g = game("1 2 3 9", "5 6 7 8", draws=["swap"])
        g.draw("a")
        g.use("a")
        with self.assertRaises(KabomError):
            g.target("a", "b", 0)
        with self.assertRaises(KabomError):
            g.swap("a", 0, "a", 1)
        g.swap("a", 3, "b", 0)
        self.assertEqual((slots(g, "a"), slots(g, "b")), (["1", "2", "3", "5"], ["9", "6", "7", "8"]))
        self.assertEqual(g.on_clock(), "b")

    def test_peek_and_swap(self):
        g = game("1 2 3 9", "5 6 7 0", draws=["look"], ready=True)
        g.draw("a")
        g.use("a")
        with self.assertRaises(KabomError):
            g.swap("a", 3, "b", 3)  # look first
        g.target("a", "b", 3)
        with self.assertRaises(KabomError):
            g.swap("a", 3, "b", 0)  # not the card you saw
        g.swap("a", 3, "b", 3)
        self.assertEqual((slots(g, "a")[3], slots(g, "b")[3]), ("0", "9"))

    def test_an_action_card_only_works_when_drawn(self):
        g = game("1 2 3 peek", "5 6 7 8", draws=["4"])
        g.draw("a")
        g.keep("a", 3)
        self.assertEqual((g.phase, g.on_clock(), g.pile), ("turn", "b", ["peek"]))

    def test_empty_draw_pile_is_reshuffled_and_sealed(self):
        g = game("1 2 3 9", "5 6 7 8")
        for _ in range(len(g.stock)):
            g.draw(g.on_clock())
            g.discard(g.on_clock())
        self.assertEqual((len(g.stock), len(g.pile)), (0, 48))
        g.draw(g.on_clock())
        self.assertEqual((len(g.stock), len(g.pile)), (46, 1))
        self.assertEqual(len(g.view("a")["commitments"]), 2)


class Shouting(unittest.TestCase):
    def start(self, a="1 2 3 9", b="5 9 7 8", first="9"):
        g = game(a, b, "4 4 6 6", draws=[first])
        g.draw("a")
        g.discard("a")
        return g

    def test_match_your_own_out_of_turn(self):
        g = self.start()
        seq = g.seq
        self.assertTrue(g.match("a", "a", 3, g.top))
        self.assertEqual(slots(g, "a"), ["1", "2", "3", None])
        self.assertEqual(g.pile, ["9", "9"])
        self.assertEqual((g.on_clock(), g.seq), ("b", seq), "a shout never disturbs the turn")

    def test_no_double_matching(self):
        g = self.start()
        g.match("a", "a", 3, g.top)
        with self.assertRaises(KabomError):
            g.match("b", "b", 1, g.top)
        self.assertEqual(len(g.player("b").held()), 4)

    def test_too_slow_costs_nothing(self):
        g = self.start()
        old = g.top
        g.match("a", "a", 3, old)
        with self.assertRaises(KabomError) as e:
            g.match("b", "b", 1, old)
        self.assertEqual(e.exception.code, "stale")
        self.assertEqual(len(g.player("b").held()), 4)

    def test_wrong_match_shows_the_card_and_costs_one(self):
        g = self.start()
        nxt = g.stock[0]
        self.assertFalse(g.match("b", "b", 0, g.top))
        self.assertEqual(slots(g, "b"), ["5", "9", "7", "8", nxt])
        self.assertEqual(g.events[-1]["v"], "5")
        self.assertNotIn(nxt, json.dumps(g.events[-1]["at"]))
        self.assertEqual(g.pile, ["9"])

    def test_match_somebody_elses_card_and_hand_one_over(self):
        g = self.start()
        self.assertTrue(g.match("c", "b", 1, g.top))
        self.assertEqual(g.on_clock(), "c", "the matcher owes a card before play goes on")
        with self.assertRaises(KabomError):
            g.draw("b")
        with self.assertRaises(KabomError):
            g.mine("a", 0, g.top)
        g.give("c", 3)
        self.assertEqual((slots(g, "b"), slots(g, "c")), (["5", "6", "7", "8"], ["4", "4", "6", None]))
        self.assertEqual(g.on_clock(), "b")
        g.draw("b")

    def test_penalty_fills_the_gap(self):
        g = self.start()
        g.match("a", "a", 3, g.top)
        g.draw("b")
        g.discard("b")
        wrong = next(i for i in g.player("a").held() if slots(g, "a")[i] != g.pile[-1])
        g.match("a", "a", wrong, g.top)
        self.assertEqual(len(slots(g, "a")), 4)
        self.assertEqual(len(g.player("a").held()), 4)

    def test_hand_limit(self):
        g = self.start()
        while len(g.player("b").held()) < MAX_CARDS:
            g.match("b", "b", 0, g.top)
        with self.assertRaises(KabomError):
            g.match("b", "b", 0, g.top)

    def test_mine(self):
        g = self.start(first="0")
        with self.assertRaises(KabomError):
            g.mine("a", 3, g.top)  # a put it there
        g.mine("c", 2, g.top)
        self.assertEqual((slots(g, "c"), g.pile), (["4", "4", "0", "6"], ["6"]))
        self.assertEqual(g.on_clock(), "b")
        self.assertTrue(g.match("c", "c", 3, g.top), "the card you put down can be matched, even by you")

    def test_shouting_moves_the_card_being_peeked_at(self):
        g = game("1 2 3 9", "5 look 7 8", "4 4 6 6", draws=["look"])
        g.draw("a")
        g.use("a")
        g.target("a", "b", 1)
        g.match("b", "b", 1, g.top)
        self.assertTrue(g.view("a")["looked"]["gone"])
        self.assertEqual(g.view("a")["shown"], [])
        self.assertEqual(g.legal_for("a")["do"], ["done"])
        with self.assertRaises(KabomError):
            g.swap("a", 3, "b", 1)
        g.done("a")


class CallingKabom(unittest.TestCase):
    def finish(self, g):
        while g.phase != "lastcall":
            g.draw(g.on_clock())
            g.discard(g.on_clock())
        g.advance()

    def test_everyone_else_gets_one_turn(self):
        g = game("1 1 1 1", "5 9 7 8", "4 4 6 6")
        g.draw("a")
        g.discard("a")
        g.kabom("b")
        self.assertEqual(g.final, ["a"])
        self.assertEqual(g.on_clock(), "c")
        with self.assertRaises(KabomError):
            g.kabom("c")
        self.finish(g)
        self.assertEqual(g.phase, "reveal")

    def test_frozen_cards(self):
        g = game("1 1 1 2", "5 9 7 8", "4 4 6 6", draws=["1"])
        g.kabom("a")
        g.draw("b")
        g.discard("b")
        for bad in (lambda: g.match("c", "a", 0, g.top), lambda: g.match("a", "a", 0, g.top),
                    lambda: g.mine("a", 0, g.top)):
            with self.assertRaises(KabomError):
                bad()
        self.assertFalse(g.legal_for("a")["match"])

    def test_good_call(self):
        g = game("1 1 1 1", "5 9 7 8")
        g.kabom("a")
        self.finish(g)
        self.assertEqual(g.result["winners"], ["a"])
        self.assertEqual([p.score for p in g.players], [4, 29])

    def test_bad_call_pays(self):
        g = game("5 9 7 8", "1 1 1 1", penalty=10)
        g.kabom("a")
        self.finish(g)
        self.assertFalse(g.result["good"])
        self.assertEqual([p.score for p in g.players], [39, 4])

    def test_caller_wins_a_tie(self):
        g = game("1 2 3 4", "1 2 3 4")
        g.kabom("a")
        self.finish(g)
        self.assertEqual((g.result["winners"], g.result["good"]), (["a"], True))

    def test_last_call_allows_one_more_shout(self):
        g = game("1 1 1 1", "5 9 7 8", draws=["9"])
        g.kabom("a")
        g.draw("b")
        g.discard("b")
        self.assertEqual(g.phase, "lastcall")
        self.assertTrue(g.between())
        self.assertFalse(g.all_ready({"a", "b"}))
        g.match("b", "b", 1, g.top)
        g.advance()
        self.assertEqual(g.result["rows"]["b"]["total"], 20)

    def test_no_reveal_while_a_card_is_owed(self):
        g = game("1 1 1 1", "5 9 7 8", "4 4 6 6", draws=["10", "9"])
        g.kabom("a")
        for pid in "bc":
            g.draw(pid)
            g.discard(pid)
        g.match("c", "b", 1, g.top)
        self.assertFalse(g.between())
        self.assertEqual(g.on_clock(), "c")
        g.auto_move()
        self.assertTrue(g.between())
        g.advance()
        self.assertEqual(g.phase, "reveal")


class Leaving(unittest.TestCase):
    def test_on_turn_owing_and_as_caller(self):
        g = game("1 2 3 9", "5 9 7 8", "4 4 6 6", draws=["9"])
        g.draw("a")
        g.discard("a")
        g.match("c", "b", 1, g.top)
        g.remove("c")
        self.assertEqual(g.on_clock(), "b")
        g.kabom("b")
        g.remove("a")
        self.assertEqual((g.phase, g.winners), ("over", ["b"]))

    def test_caller_leaves(self):
        g = game("1 2 3 9", "5 9 7 8", "4 4 6 6")
        g.kabom("a")
        g.remove("a")
        while g.phase != "lastcall":
            g.auto_move()
        g.advance()
        self.assertIsNone(g.result["caller"])
        self.assertEqual(set(g.result["rows"]), {"b", "c"})


class WholeGames(unittest.TestCase):
    def test_random_games_stay_sound(self):
        for seed in range(120):
            rng = random.Random(seed)
            n = rng.randint(2, 10)
            g = Game.start([(f"p{i}", i) for i in range(n)], rng=rng, rounds=2)
            left = False
            for step in range(20000):
                if g.phase == "over":
                    break
                if not left:
                    self.assertEqual(cards_in_play(g), Counter(FULL_DECK), f"seed {seed} step {step}")
                self.check_views(g)
                pid = g.on_clock()
                if rng.random() < .3 and g.phase in ("turn", "drawn", "power", "peeked", "lastcall"):
                    self.shout(g, rng)
                elif pid is None:
                    g.advance(rng)
                elif rng.random() < .001 and len([p for p in g.players if not p.left]) > 2:
                    g.remove(pid)
                    left = True
                elif rng.random() < .1:
                    g.auto_move()
                else:
                    self.act(g, pid, rng)
                if step % 7 == 0:
                    g = Game.from_dict(json.loads(json.dumps(g.to_dict())))
                    g.rng = rng
            self.assertEqual(g.phase, "over", f"seed {seed} never finished")
            self.assertTrue(g.winners)

    def act(self, g, pid, rng):
        me = g.player(pid)
        do = rng.choice(g.legal_for(pid)["do"])
        if do == "kabom" and rng.random() < .9:
            do = "draw"
        others = [(p.id, s) for p in g.players if p.id not in (pid, g.caller) for s in p.held()]
        if do == "keep" or do == "give":
            getattr(g, do)(pid, rng.choice(me.held()))
        elif do == "target":
            owner, s = rng.choice(others + [(pid, s) for s in me.held()])
            g.target(pid, owner, s)
        elif do == "swap":
            if not others or not me.held():
                g.done(pid)
                return
            mine, (owner, s) = rng.choice(me.held()), rng.choice(others)
            if g.phase == "peeked":
                if g.looked["owner"] == pid:
                    mine = g.looked["slot"]
                else:
                    owner, s = g.looked["owner"], g.looked["slot"]
            g.swap(pid, mine, owner, s)
        else:
            getattr(g, do)(pid)

    def shout(self, g, rng):
        p = rng.choice([p for p in g.players if not p.left])
        o = rng.choice([p for p in g.players if not p.left])
        try:
            if rng.random() < .7 and o.held():
                g.match(p.id, o.id, rng.choice(o.held()), g.top)
            elif p.held():
                g.mine(p.id, rng.choice(p.held()), g.top)
        except KabomError:
            pass

    def check_views(self, g):
        """No viewer is sent a face-down card beyond the ones they're allowed to look at."""
        for p in g.players:
            v = g.view(p.id)
            if g.phase in ("reveal", "over"):
                continue
            self.assertNotIn("fairness", v)
            self.assertTrue(all(q["cards"] is None for q in v["players"]))
            if v["shown"]:
                self.assertTrue(g.phase == "memorize" or (g.phase == "peeked" and g.players[g.turn].id == p.id))
            if v["drawn"] is not None:
                self.assertEqual(g.players[g.turn].id, p.id)

    def test_every_shuffle_checks_out(self):
        g = game("1 2 3 9", "5 6 7 8")
        for _ in range(60):
            g.auto_move()
        g.kabom(g.on_clock())
        g.auto_move()
        g.advance()
        v = g.view("a")
        self.assertEqual(len(v["fairness"]), 2)
        for root, f in zip(v["commitments"], v["fairness"]):
            self.assertTrue(fairness.verify(root, f["hashes"], f["revealed"]))


if __name__ == "__main__":
    unittest.main()
