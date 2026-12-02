import json
import random
import unittest

from felt import match_room
from felt.room import GameError
from games.bluff import room as bluff_mod
from games.bluff.room import Room
from tests.fakes import FakeClock


def make_room(n=3, **settings):
    clock = FakeClock()
    r = Room("BLUF", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(3))
    players = [r.join(f"P{i}") for i in range(n)]
    return r, clock, players


def actor(r):
    return r.match.on_clock()


def send(r, pid, t, **kw):
    g = r.match
    r.dispatch(pid, t, {"seq": g.seq, "round": g.round, **kw})


def hand(r, pid):
    return r.match.player(pid).cards


class BluffRoomBasics(unittest.TestCase):
    def test_start_deals_everyone(self):
        r, _, ps = make_room(5)
        r.start(ps[0].id)
        self.assertEqual([len(hand(r, p.id)) for p in ps], [10] * 5)
        self.assertEqual(r.status, "playing")
        self.assertIsNotNone(actor(r))

    def test_views_never_leak_hands_or_pile(self):
        r, _, ps = make_room(4)
        r.start(ps[0].id)
        a = actor(r)
        send(r, a, "play", cards=hand(r, a)[:2], rank="K")
        pile = r.match.pile[0]["cards"]
        for viewer in ps:
            blob = json.dumps(r.view_for(viewer.id))
            for p in ps:
                if p.id != viewer.id:
                    for c in hand(r, p.id):
                        self.assertNotIn(f'"{c}"', blob)
            for c in pile:
                self.assertNotIn(f'"{c}"', blob)

    def test_moves_stale_guard_and_bad_input(self):
        r, _, ps = make_room(3)
        r.start(ps[0].id)
        a = actor(r)
        old = {"seq": r.match.seq, "round": r.match.round}
        for bad in ({"cards": "As"}, {"cards": []}, {"cards": [1, 2]}, {"cards": ["As"] * 60}, {"cards": ["Ace"]},
                    {"cards": hand(r, a)[:1], "rank": 7}):
            with self.assertRaises(GameError):
                send(r, a, "play", **bad)
        send(r, a, "play", cards=hand(r, a)[:1], rank="9")
        b = actor(r)
        with self.assertRaises(GameError) as e:
            r.dispatch(b, "pass", old)
        self.assertEqual(e.exception.code, "stale")
        with self.assertRaises(GameError):
            send(r, a, "pass")  # not their turn
        send(r, b, "call")
        self.assertEqual(r.match.phase, "reveal")
        self.assertIn("reveal", r.view_for(ps[2].id)["match"])
        self.assertIsNotNone(r.next_round_at)

    def test_reveal_then_next_round(self):
        r, clock, ps = make_room(3)
        r.start(ps[0].id)
        a = actor(r)
        card = hand(r, a)[0]
        send(r, a, "play", cards=[card], rank="9")
        caller = actor(r)
        sizes = {p.id: len(hand(r, p.id)) for p in ps}
        send(r, caller, "call")
        rv = r.match.reveal
        truthful = card[0] == "9"
        self.assertEqual(rv["truthful"], truthful)
        self.assertEqual(rv["taker"], caller if truthful else a)
        self.assertEqual(len(hand(r, rv["taker"])), sizes[rv["taker"]] + 1)
        self.assertIsNone(actor(r), "nobody acts during the reveal")
        clock.advance(bluff_mod.REVEAL_MAX + 0.1)
        self.assertEqual(r.match.phase, "play")
        self.assertIsNone(r.match.rank)
        self.assertEqual(actor(r), a if truthful else caller)

    def test_whole_game_on_timeouts_ranks_everyone(self):
        r, clock, ps = make_room(4, turn_seconds=10)
        r.start(ps[0].id)
        for _ in range(5000):
            if r.status == "over":
                break
            clock.advance(11)
        self.assertEqual(r.status, "over")
        g = r.match
        self.assertEqual(len(g.places), 4)
        self.assertEqual(r.winner_id, g.places[0])
        self.assertEqual(r.players[g.places[0]].wins, 1)
        self.assertEqual(r.players[g.places[-1]].lasts, 1)
        v = r.view_for(ps[1].id)
        self.assertEqual(len(v["match"]["placings"]), 4)
        self.assertIn("fairness", v["match"])
        self.assertTrue(all(p["cards"] is not None for p in v["match"]["players"]), "hands shown at the end")
        r.start(ps[0].id)  # play again
        self.assertEqual(r.game_no, 2)

    def test_first_out_mode(self):
        r, clock, ps = make_room(3, turn_seconds=10, play_to_last=False)
        r.start(ps[0].id)
        for _ in range(5000):
            if r.status == "over":
                break
            clock.advance(11)
        self.assertEqual(len(r.match.places), 1)
        self.assertEqual(sum(p.lasts for p in r.players.values()), 0)

    def test_disconnected_player_gets_grace_then_auto(self):
        r, clock, ps = make_room(3, turn_seconds=0)
        r.start(ps[0].id)
        a = actor(r)
        self.assertIsNone(r.turn_deadline)
        r.disconnect(a)
        self.assertAlmostEqual(r.turn_deadline - clock(), match_room.DISCONNECT_GRACE)
        before = len(hand(r, a))
        clock.advance(match_room.DISCONNECT_GRACE + 0.1)
        self.assertLess(len(hand(r, a)), before, "the table led honestly for them")
        self.assertEqual(r.players[a].away, "disconnected")
        r.connect(a)
        self.assertIsNone(r.players[a].away)

    def test_leaving_mid_game(self):
        r, clock, ps = make_room(3)
        r.start(ps[0].id)
        a = actor(r)
        send(r, a, "play", cards=hand(r, a)[:2], rank="5")
        r.leave(a)  # their play was on top -> round voided
        self.assertIsNone(r.match.rank)
        self.assertEqual(r.match.pile, [])
        self.assertEqual(r.status, "playing")
        host = r.host_id
        target = next(p for p in r.players if p != host)
        r.kick(host, target)
        self.assertEqual(r.status, "over")
        self.assertEqual(r.winner_id, host)
        self.assertEqual(r.match.total_cards(), 52)

    def test_join_mid_game_watches(self):
        r, _, ps = make_room(2)
        r.start(ps[0].id)
        late = r.join("Late")
        v = r.view_for(late.id)
        me = next(p for p in v["players"] if p["id"] == late.id)
        self.assertTrue(me["spectating"])
        self.assertNotIn("legal", v)

    def test_persistence_round_trip(self):
        r, clock, ps = make_room(4, turn_seconds=30)
        r.start(ps[0].id)
        a = actor(r)
        send(r, a, "play", cards=hand(r, a)[:3], rank="J")
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(json.loads(json.dumps(r.to_dict())), clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.match.pile, r.match.pile)
        self.assertEqual(hand(r2, ps[1].id), hand(r, ps[1].id))
        self.assertGreaterEqual(r2.turn_deadline - clock2(), match_room.RESTORE_GRACE - 0.01)
        nxt = actor(r2)
        r2.dispatch(nxt, "call", {"seq": r2.match.seq})
        self.assertEqual(r2.match.phase, "reveal")

    def test_reset_scores(self):
        r, clock, ps = make_room(2, turn_seconds=5)
        r.start(ps[0].id)
        while r.status != "over":
            clock.advance(6)
        r.reset_scores(ps[0].id)
        self.assertTrue(all(p.wins == 0 and p.lasts == 0 for p in r.players.values()))


class Chaos(unittest.TestCase):
    def test_chaos(self):
        rng = random.Random(99)
        for trial in range(20):
            clock = FakeClock()
            r = Room("CHAO", Room.clean_settings({"turn_seconds": 15, "play_to_last": rng.random() < 0.5}),
                     clock=clock, scheduler=clock, rng=random.Random(trial))
            names = iter(f"N{i}" for i in range(1000))
            for _ in range(rng.randint(2, 6)):
                r.join(next(names))
            for step in range(500):
                pids = list(r.players)
                roll = rng.random()
                try:
                    if roll < 0.04 and len(pids) < 10:
                        r.join(next(names))
                    elif roll < 0.06 and len(pids) > 1:
                        r.leave(rng.choice(pids))
                    elif roll < 0.07 and len(pids) > 1:
                        r.kick(r.host_id, rng.choice([p for p in pids if p != r.host_id]))
                    elif roll < 0.13 and pids:
                        r.disconnect(rng.choice(pids))
                    elif roll < 0.2 and pids:
                        r.connect(rng.choice(pids))
                    elif roll < 0.26 and r.status != "playing" and r.host_id:
                        r.start(r.host_id)
                    elif roll < 0.28 and r.status == "playing" and r.host_id:
                        r.set_paused(r.host_id, not r.paused)
                    elif roll < 0.29 and r.status == "playing" and r.host_id:
                        r.end_game(r.host_id)
                    elif roll < 0.75 and r.live and actor(r):
                        a = actor(r)
                        legal = r.match.legal_for(a)
                        x = rng.random()
                        if legal["call"] and x < 0.25:
                            send(r, a, "call")
                        elif legal["pass"] and x < 0.6:
                            send(r, a, "pass")
                        else:
                            cards = rng.sample(hand(r, a), rng.randint(1, min(3, len(hand(r, a)))))
                            send(r, a, "play", cards=cards, rank=rng.choice("23456789TJQKA") if legal["lead"] else None)
                    else:
                        clock.advance(rng.choice([1, 3, 8, 16]))
                except GameError:
                    pass
                if r.match:
                    self.assertEqual(r.match.total_cards(), 52)
                if r.live and actor(r) and not r.paused:
                    a = actor(r)
                    self.assertIn(a, r.players, "the player on the clock is still seated")
                    self.assertIn("turn", r._timers)
                if r.live and r.match.between() and not r.paused:
                    self.assertIn("next", r._timers)
                json.dumps(r.to_dict())
                for pid in list(r.players)[:2]:
                    json.dumps(r.view_for(pid))


if __name__ == "__main__":
    unittest.main()
