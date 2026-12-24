"""Randomized stress test: thousands of hands with random (legal and illegal)
actions, checking the engine's invariants after every single step."""
import json
import random
import unittest

from felt import fairness
from games.poker.engine import ActionError, Hand


def check_invariants(tc, h, total):
    if h.phase == "complete":
        tc.assertEqual(sum(p.stack for p in h.players), total, "chips must be conserved")
        tc.assertIsNone(h.to_act)
    else:
        tc.assertEqual(sum(p.stack + p.committed for p in h.players), total, "chips must be conserved")
        for p in h.players:
            tc.assertEqual(p.all_in, p.stack == 0, "all-in flag must match an empty stack")
            tc.assertLessEqual(p.bet, h.current_bet if h.current_bet else p.bet)
    for p in h.players:
        tc.assertGreaterEqual(p.stack, 0)
        tc.assertGreaterEqual(p.bet, 0)
        tc.assertLessEqual(p.bet, p.committed)
    if h.phase == "betting":
        tc.assertIsNotNone(h.to_act)
        tc.assertTrue(h.players[h.to_act].can_act)
        tc.assertTrue(h._needs_action(h.players[h.to_act]))
        tc.assertGreaterEqual(len(h.live_players), 2)
    tc.assertLessEqual(len(h.board), 5)


def check_payout(tc, h):
    for p in h.players:
        if p.folded:
            tc.assertEqual(p.won, 0, "folded players never win")
        cap = sum(min(q.committed, p.committed) for q in h.players)
        tc.assertLessEqual(p.won, cap, "nobody can win more than they could cover")
    if h.showdown:
        tc.assertEqual(len(h.board), 5)
        from games.poker.evaluator import evaluate
        scores = {p.id: evaluate(p.hole + h.board).score for p in h.live_players}
        best = max(scores.values())
        tabled = any(p.all_in for p in h.live_players)
        for p in h.live_players:
            if scores[p.id] == best:
                tc.assertGreater(p.won, 0, "the best hand always wins part of the main pot")
            if p.won:
                tc.assertTrue(p.shown and p.best5, "a hand has to be shown to win")
            if tabled:
                tc.assertTrue(p.shown, "with someone all-in, every hand is tabled")
            if not p.shown:
                tc.assertFalse(p.best5)
                tc.assertIsNone(p.hand_name)
                tc.assertLess(scores[p.id], best, "only a beaten hand is mucked")
        reveal = h.fairness_reveal()
        tc.assertTrue(fairness.verify(reveal["root"], reveal["hashes"], reveal["revealed"]))


def random_hand(rng, number=1):
    n = rng.randint(2, 10)
    bb = rng.choice([2, 10, 20, 50])
    sb = rng.choice([bb // 2, bb]) or 1
    ante = rng.choice([0, 0, 0, 1, bb // 4])
    stacks = [rng.choice([rng.randint(1, bb * 3), rng.randint(bb, bb * 200)]) for _ in range(n)]
    seats = sorted(rng.sample(range(10), n))
    entrants = [(f"p{i}", seat, stacks[i]) for i, seat in enumerate(seats)]
    button = rng.choice(seats)
    return Hand.start(number, entrants, button, sb, bb, ante, deck=None), sum(stacks)


def play(tc, rng, h, total):
    steps = 0
    check_invariants(tc, h, total)
    while h.phase != "complete":
        steps += 1
        tc.assertLess(steps, 1000, "hand must terminate")
        if rng.random() < 0.05:
            h = Hand.from_dict(json.loads(json.dumps(h.to_dict())))
        if h.phase == "runout":
            h.runout_step()
            check_invariants(tc, h, total)
            continue
        idx = h.to_act
        p = h.players[idx]
        legal = h.legal_actions(idx)
        roll = rng.random()
        if roll < 0.02:
            h.force_fold(rng.choice(h.players).id)
            check_invariants(tc, h, total)
            continue
        if roll < 0.06:
            snapshot = json.dumps(h.to_dict())
            bad = rng.choice([
                lambda: h.act("nobody", "call"),
                lambda: h.act(p.id, "raise", (legal["raise"] or {"min": 5})["min"] - 1),
                lambda: h.act(p.id, "raise", p.stack + p.bet + 1),
                lambda: h.act(p.id, "check") if not legal["check"] else h.act(p.id, "dance"),
                lambda: h.act(p.id, "raise", "100"),
            ])
            with tc.assertRaises(ActionError):
                bad()
            tc.assertEqual(json.dumps(h.to_dict()), snapshot)
            continue
        options = ["check" if legal["check"] else "call"] * 3
        if legal["to_call"]:
            options.append("fold")
        if legal["raise"]:
            options += ["raise", "raise", "allin"]
        choice = rng.choice(options)
        if choice == "raise":
            lo, hi = legal["raise"]["min"], legal["raise"]["max"]
            h.act(p.id, "raise", rng.choice([lo, hi, rng.randint(lo, hi)]))
        else:
            h.act(p.id, choice)
        check_invariants(tc, h, total)
    check_payout(tc, h)
    return h


class Fuzz(unittest.TestCase):
    def test_random_hands(self):
        rng = random.Random(1234)
        for i in range(3000):
            h, total = random_hand(rng, i)
            with self.subTest(hand=i):
                play(self, rng, h, total)

    def test_full_sessions_until_one_player_has_everything(self):
        rng = random.Random(99)
        for session in range(40):
            n = rng.randint(2, 9)
            stacks = {f"p{i}": rng.randint(50, 400) for i in range(n)}
            seats = {pid: i for i, pid in enumerate(stacks)}
            total = sum(stacks.values())
            button = None
            for number in range(1, 2000):
                alive = sorted((pid for pid, st in stacks.items() if st > 0), key=seats.get)
                if len(alive) < 2:
                    break
                alive_seats = [seats[pid] for pid in alive]
                button = next((s for s in alive_seats if button is None or s > button), alive_seats[0])
                h = Hand.start(number, [(pid, seats[pid], stacks[pid]) for pid in alive], button, 5, 10)
                h = play(self, rng, h, sum(stacks[pid] for pid in alive))
                for p in h.players:
                    stacks[p.id] = p.stack
                self.assertEqual(sum(stacks.values()), total)
            self.assertEqual(sum(1 for st in stacks.values() if st > 0), 1, f"session {session} should finish")


if __name__ == "__main__":
    unittest.main()
