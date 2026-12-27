import json
import random
import unittest

from felt.room import GameError
from games.sam import room as sam_mod
from games.sam.room import Room
from tests.fakes import FakeClock


def make_room(n=3, seed=3, **settings):
    clock = FakeClock()
    r = Room("SAMM", Room.clean_settings({"instant": False, **settings}), clock=clock, scheduler=clock,
             rng=random.Random(seed))
    return r, clock, [r.join(f"P{i}") for i in range(n)]


def send(r, pid, t, **kw):
    r.dispatch(pid, t, {"seq": r.match.seq, "round": r.match.round, **kw})


def nobody_declares(r, ps):
    for p in ps:
        send(r, p.id, "declare", sam=False)


class SamRoom(unittest.TestCase):
    def test_play_opens_as_soon_as_everyone_has_decided(self):
        r, _, ps = make_room()
        r.start(ps[0].id)
        self.assertEqual(r.match.phase, "declare")
        self.assertIsNotNone(r.next_round_at)
        nobody_declares(r, ps[:2])
        self.assertEqual(r.match.phase, "declare")
        send(r, ps[2].id, "declare", sam=False)
        self.assertEqual(r.match.phase, "play")
        self.assertIsNone(r.next_round_at)
        self.assertIsNotNone(r.turn_deadline)

    def test_silence_means_no(self):
        r, clock, ps = make_room()
        r.start(ps[0].id)
        send(r, ps[1].id, "declare", sam=True)
        clock.advance(sam_mod.DECLARE_DELAY + 0.1)
        self.assertEqual(r.match.phase, "play")
        self.assertEqual(r.match.on_clock(), ps[1].id)

    def test_table_does_not_wait_for_someone_who_is_gone(self):
        r, _, ps = make_room()
        r.start(ps[0].id)
        r.disconnect(ps[2].id)
        nobody_declares(r, ps[:2])
        self.assertEqual(r.match.phase, "play")

    def test_views_never_leak_hands(self):
        r, _, ps = make_room(4)
        r.start(ps[0].id)
        nobody_declares(r, ps)
        for viewer in ps:
            blob = json.dumps(r.view_for(viewer.id))
            for p in ps:
                if p.id != viewer.id:
                    for c in r.match.player(p.id).cards:
                        self.assertNotIn(f'"{c}"', blob)

    def test_bad_input_and_stale_moves(self):
        r, _, ps = make_room()
        r.start(ps[0].id)
        for bad in (None, 1, "yes"):
            with self.assertRaises(GameError):
                send(r, ps[0].id, "declare", sam=bad)
        nobody_declares(r, ps)
        a = r.match.on_clock()
        old = {"seq": r.match.seq, "round": r.match.round}
        for bad in ("3s", [], [1], ["3s"] * 11, ["Ace"]):
            with self.assertRaises(GameError):
                send(r, a, "play", cards=bad)
        send(r, a, "play", cards=r.view_for(a)["legal"]["plays"][0])
        with self.assertRaises(GameError) as e:
            r.dispatch(r.match.on_clock(), "pass", old)
        self.assertEqual(e.exception.code, "stale")

    def test_result_waits_for_ready_or_the_clock(self):
        r, clock, ps = make_room(2)
        r.start(ps[0].id)
        nobody_declares(r, ps)
        r.match._go_out(0, None)
        r._after_change()
        self.assertIn("fairness", r.view_for(ps[0].id)["match"])
        send(r, ps[0].id, "ready")
        self.assertEqual(r.match.phase, "result")
        send(r, ps[1].id, "ready")
        self.assertEqual((r.match.phase, r.match.hand), ("declare", 2))
        clock.advance(sam_mod.DECLARE_DELAY - 1)
        self.assertEqual(r.match.phase, "declare", "the new hold has its full time")
        clock.advance(1.2)
        self.assertEqual(r.match.phase, "play")

    def test_whole_game_on_timeouts(self):
        r, clock, ps = make_room(4, hands=3, turn_seconds=10)
        r.start(ps[0].id)
        for _ in range(4000):
            if r.status == "over":
                break
            clock.advance(5)
        self.assertEqual(r.status, "over")
        self.assertEqual(sum(p.points for p in r.match.players), 0)
        self.assertEqual({p.id for p in r.players.values() if p.wins}, set(r.match.winners))
        self.assertEqual(len(r.view_for(ps[1].id)["match"]["placings"]), 4)
        r.start(ps[0].id)
        self.assertEqual(r.game_no, 2)

    def test_pause_and_resume_a_hold(self):
        r, clock, ps = make_room()
        r.start(ps[0].id)
        r.set_paused(ps[0].id, True)
        clock.advance(100)
        self.assertEqual(r.match.phase, "declare")
        r.set_paused(ps[0].id, False)
        clock.advance(sam_mod.DECLARE_DELAY - 1)
        self.assertEqual(r.match.phase, "declare")
        clock.advance(2)
        self.assertEqual(r.match.phase, "play")

    def test_restart_mid_hand(self):
        r, clock, ps = make_room()
        r.start(ps[0].id)
        nobody_declares(r, ps)
        again = Room.from_dict(json.loads(json.dumps(r.to_dict())), clock=clock, scheduler=clock, rng=random.Random(1))
        again.restore()
        self.assertEqual(again.match.on_clock(), r.match.on_clock())
        self.assertEqual(again.view_for(ps[0].id)["match"]["players"], r.view_for(ps[0].id)["match"]["players"])

    def test_leaving_down_to_one_ends_the_game(self):
        r, _, ps = make_room(3)
        r.start(ps[0].id)
        r.leave(ps[1].id)
        self.assertEqual(r.match.phase, "declare")
        r.leave(ps[2].id)
        self.assertEqual(r.status, "over")


if __name__ == "__main__":
    unittest.main()
