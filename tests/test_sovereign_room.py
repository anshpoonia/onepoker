"""Sovereign room: House picks, the round clock, AI thinking, freezing while away, takeovers, saves, restarts."""
import base64
import gzip
import json
import random
import unittest

from felt.room import GameError
from games.sovereign.engine import Game
from games.sovereign.room import AI_NAMES, REVEAL_MAX, Room
from games.sovereign.rules import HOUSE_IDS, client_rules
from games.sovereign.saves import PART_CHARS
from tests.fakes import FakeClock


def make(n=2, start=True, **settings):
    clock = FakeClock()
    r = Room("SOVR", Room.clean_settings({"ai": 1, "turn_seconds": 60, **settings}), clock=clock, scheduler=clock, rng=random.Random(7))
    events = []
    r.on_event = lambda room, e: events.append(e)
    ps = [r.join(f"P{i}") for i in range(n)]
    if start:
        r.start(ps[0].id)
    return r, clock, ps, events


def pass_all(r, ps):
    for p in ps:
        if r.match.legal_for(p.id):
            r.dispatch(p.id, "lock", {"plan": [], "round": r.match.round})


def finish_reveal(r, clock, ps):
    for p in ps:
        r.dispatch(p.id, "seen", {"round": r.match.round})
    clock.advance(0.2)


def play_round(r, clock, ps):
    pass_all(r, ps)
    clock.advance(6)
    if r.match.phase == "reveal":
        finish_reveal(r, clock, ps)


def upload(r, pid, doc, gz=True, uid="abc"):
    raw = json.dumps(doc).encode()
    text = base64.b64encode(gzip.compress(raw) if gz else raw).decode()
    parts = [text[i:i + PART_CHARS] for i in range(0, len(text), PART_CHARS)]
    for n, data in reversed(list(enumerate(parts))):  # any order will do
        r.dispatch(pid, "loadpart", {"id": uid, "n": n, "of": len(parts), "gz": gz, "data": data})


class Lobby(unittest.TestCase):
    def test_house_picks(self):
        r, _, ps, _ = make(2, start=False, ai=4)
        r.dispatch(ps[0].id, "house", {"house": "cinder"})
        with self.assertRaises(GameError):
            r.dispatch(ps[1].id, "house", {"house": "cinder"})
        for bad in ("dragons", 3, ["vael"], {}):
            with self.assertRaises(GameError):
                r.dispatch(ps[1].id, "house", {"house": bad})
        r.dispatch(ps[0].id, "house", {"house": None})
        r.dispatch(ps[1].id, "house", {"house": "cinder"})
        self.assertEqual(r.view_for(ps[0].id)["room"]["picks"], {ps[1].id: "cinder"})
        r.start(ps[0].id)
        m = r.match
        self.assertEqual(m.houses[m.seat_of(ps[1].id)]["house"], "cinder")
        self.assertEqual(len(m.houses), 6)
        self.assertEqual(len({h["house"] for h in m.houses}), 6)
        self.assertEqual(sum(h["ai"] for h in m.houses), 4)
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "house", {"house": "vael"})

    def test_table_sizes(self):
        r, _, ps, _ = make(1, start=False, ai=0)
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        r.update_settings(ps[0].id, {"ai": 5})
        r.start(ps[0].id)
        self.assertEqual(len(r.match.houses), 6)
        r, _, ps, _ = make(6, ai=5)
        self.assertEqual(len(r.match.houses), 6)
        self.assertFalse(any(h["ai"] for h in r.match.houses))
        self.assertGreaterEqual(len(HOUSE_IDS), Room.MAX_PLAYERS)
        self.assertGreaterEqual(len(AI_NAMES), 5)

    def test_settings(self):
        for bad in ({"turn_seconds": 5}, {"rounds": 10}, {"ai": 6}, {"ai_level": 3}, {"rounds": 99}):
            with self.subTest(bad), self.assertRaises(GameError):
                Room.clean_settings(bad)
        for ok in ({"turn_seconds": 0}, {"rounds": 8}, {"rounds": 16}):
            Room.clean_settings(ok)

    def test_rules_go_only_to_whoever_asks(self):
        r, _, ps, events = make(2, start=False)
        r.dispatch(ps[1].id, "rules", {})
        self.assertEqual((events[-1]["type"], events[-1]["to"]), ("rules", [ps[1].id]))
        self.assertEqual(events[-1]["rules"], client_rules())
        self.assertLess(len(json.dumps(events[-1])), 8000)


class RoundClock(unittest.TestCase):
    def test_a_round_ends_early_once_everyone_is_in(self):
        r, clock, ps, _ = make(2)
        r.dispatch(ps[0].id, "lock", {"plan": [], "round": 0})
        clock.advance(20)
        self.assertEqual(r.match.phase, "plan", "still waiting for P1")
        r.dispatch(ps[1].id, "lock", {"plan": [], "round": 0})
        r.dispatch(ps[1].id, "unlock", {"round": 0})
        clock.advance(5)
        self.assertEqual(r.match.phase, "plan", "changed their mind in time")
        r.dispatch(ps[1].id, "lock", {"plan": [], "round": 0})
        clock.advance(1)
        self.assertEqual(r.match.phase, "reveal")
        r.dispatch(ps[0].id, "seen", {"round": 1})
        clock.advance(5)
        self.assertEqual(r.match.phase, "reveal", "P1 is still watching")
        r.dispatch(ps[1].id, "seen", {"round": 1})
        clock.advance(0.2)
        self.assertEqual((r.match.phase, r.match.round_no), ("plan", 2))

    def test_time_runs_out(self):
        r, clock, ps, _ = make(2)
        clock.advance(59)
        self.assertEqual(r.match.phase, "plan")
        clock.advance(2)
        self.assertEqual(r.match.phase, "reveal")
        clock.advance(REVEAL_MAX + 1)
        self.assertEqual((r.match.phase, r.match.round_no), ("plan", 2), "a stuck browser can't hold the table forever")

    def test_no_time_limit(self):
        r, clock, ps, _ = make(2, turn_seconds=0)
        clock.advance(6 * 3600)
        self.assertEqual((r.match.phase, r.match.round_no), ("plan", 1))
        self.assertGreater(r.view_for(ps[0].id)["match"]["phase_seconds"], 86400)

    def test_ai_houses_think_one_at_a_time(self):
        r, clock, ps, _ = make(1, ai=4)
        locked = lambda: sum(1 for h in r.match.houses if h["ai"] and str(h["seat"]) in r.match.plans)  # noqa: E731
        counts = [locked()]
        for _ in range(6):
            clock.advance(0.4)
            counts.append(locked())
        self.assertEqual(counts[0], 0)
        self.assertEqual(counts[-1], 4)
        self.assertTrue(all(b - a <= 1 for a, b in zip(counts, counts[1:])), counts)

    def test_stale_and_bad_requests(self):
        r, clock, ps, _ = make(2)
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "lock", {"plan": [], "round": 7})
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "lock", {"plan": [{"c": "sail", "moves": [[0, 0, 0]]}], "round": 0})
        for t in ("lock", "offer", "answer", "bank", "takeover", "claim", "loadpart", "seen", "unlock"):
            try:
                r.dispatch(ps[0].id, t, {})
            except GameError:
                pass
        r.dispatch(ps[0].id, "seen", {"round": "x"})
        self.assertEqual(r.match.phase, "plan")

    def test_pause(self):
        r, clock, ps, _ = make(2)
        clock.advance(20)
        r.dispatch(ps[0].id, "pause", {"value": True})
        clock.advance(500)
        self.assertEqual(r.match.phase, "plan")
        r.dispatch(ps[0].id, "pause", {"value": False})
        clock.advance(35)
        self.assertEqual(r.match.phase, "plan")
        clock.advance(10)
        self.assertEqual(r.match.phase, "reveal")

    def test_a_whole_game_and_another(self):
        r, clock, ps, _ = make(2, ai=2, rounds=8)
        for _ in range(8):
            self.assertEqual(r.status, "playing")
            play_round(r, clock, ps)
        self.assertEqual(r.status, "over")
        v = r.view_for(ps[0].id)
        self.assertEqual((v["match"]["phase"], len(v["match"]["history"])), ("over", 8))
        self.assertEqual(sum(p.wins for p in r.players.values()), sum(not r.match.houses[s]["ai"] for s in r.match.winners))
        r.start(ps[0].id)
        self.assertEqual((r.status, r.match.round_no, r.match.burned), ("playing", 1, 0))

    def test_ending_early_crowns_nobody(self):
        r, clock, ps, _ = make(2)
        play_round(r, clock, ps)
        r.dispatch(ps[0].id, "end", {})
        self.assertEqual((r.status, r.match.winners), ("over", []))
        self.assertEqual([p.wins for p in r.players.values()], [0, 0])


class ComingAndGoing(unittest.TestCase):
    def connected(self, **kw):
        r, clock, ps, ev = make(2, start=False, **kw)
        for p in ps:
            r.connect(p.id)
        r.start(ps[0].id)
        return r, clock, ps, ev

    def test_the_game_freezes_when_everyone_is_gone(self):
        r, clock, ps, _ = self.connected()
        r.disconnect(ps[0].id)
        r.disconnect(ps[1].id)
        clock.advance(3000)
        self.assertEqual((r.match.phase, r.match.round_no), ("plan", 1))
        self.assertTrue(r.idle)
        r.connect(ps[1].id)
        self.assertFalse(r.idle)
        self.assertGreater(r.time_left(), 5)
        r.dispatch(ps[1].id, "lock", {"plan": [], "round": 0})
        clock.advance(3)
        self.assertEqual(r.match.phase, "reveal", "nobody waits for someone who has been away that long")

    def test_a_short_drop_is_waited_for(self):
        r, clock, ps, _ = self.connected(turn_seconds=0)
        r.disconnect(ps[0].id)
        r.dispatch(ps[1].id, "lock", {"plan": [], "round": 0})
        clock.advance(20)
        self.assertEqual(r.match.phase, "plan")
        clock.advance(30)
        self.assertEqual(r.match.phase, "reveal")

    def test_leaving_hands_the_house_to_an_ai_and_back(self):
        r, clock, ps, _ = self.connected()
        seat = r.match.seat_of(ps[1].id)
        r.leave(ps[1].id)
        self.assertTrue(r.match.houses[seat]["ai"])
        clock.advance(5)
        self.assertIn(str(seat), r.match.plans, "the AI takes it from there")
        back = r.join("Back")
        self.assertIsNone(r.view_for(back.id).get("legal"))
        self.assertEqual(r.view_for(back.id)["match"]["me"], -1)
        with self.assertRaises(GameError):
            r.dispatch(back.id, "takeover", {"seat": r.match.seat_of(ps[0].id)})
        with self.assertRaises(GameError):
            r.dispatch(back.id, "takeover", {"seat": "x"})
        r.dispatch(back.id, "takeover", {"seat": seat})
        self.assertEqual(r.match.houses[seat]["name"], "Back")
        r.dispatch(back.id, "unlock", {"round": 0})
        self.assertTrue(r.view_for(back.id)["legal"])

    def test_restart_mid_round(self):
        r, clock, ps, _ = self.connected()
        r.dispatch(ps[0].id, "house", {"house": None}) if r.status != "playing" else None
        r.dispatch(ps[0].id, "lock", {"plan": [], "round": 0})
        data = json.loads(json.dumps(r.to_dict()))
        clock2 = FakeClock(clock.t + 60)
        q = Room.from_dict(data, clock=clock2, scheduler=clock2, rng=random.Random(1))
        q.restore()
        self.assertEqual(q.match.to_dict(), r.match.to_dict())
        for p in ps:
            q.connect(p.id)
        q.dispatch(ps[1].id, "lock", {"plan": [], "round": 0})
        clock2.advance(60)
        self.assertEqual(q.match.phase, "reveal")

    def test_a_room_from_the_old_sovereign_survives(self):
        r, clock, ps, _ = self.connected()
        data = json.loads(json.dumps(r.to_dict()))
        data["match"] = {"version": "sovereign-3", "units": [], "tiles": []}
        data["settings"] = {"ai": 3, "turn_seconds": 90, "map_size": 2, "teams": 0, "mode": "x"}
        data["picks"] = {ps[0].id: "sunscribes", ps[1].id: "vael"}
        q = Room.from_dict(data, clock=clock, scheduler=clock, rng=random.Random(1))
        self.assertEqual((q.status, q.match, len(q.players)), ("lobby", None, 2))
        self.assertEqual(q.picks, {ps[1].id: "vael"})
        self.assertEqual(q.settings["rounds"], 12)
        q.start(ps[0].id)
        self.assertEqual(q.status, "playing")


class Saves(unittest.TestCase):
    def saved(self, rounds=2):
        r, clock, ps, events = make(2, ai=1)
        for _ in range(rounds):
            play_round(r, clock, ps)
        r.dispatch(ps[0].id, "save", {})
        return r, clock, ps, events

    def test_save_goes_to_the_host_only(self):
        r, _, ps, events = self.saved()
        e = events[-1]
        self.assertEqual((e["type"], e["to"], e["name"]), ("save", [ps[0].id], "sovereign-SOVR-round3.json"))
        self.assertLess(len(json.dumps(e["file"])), 30_000)
        with self.assertRaises(GameError):
            r.dispatch(ps[1].id, "save", {})
        r.dispatch(ps[0].id, "end", {})
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "save", {})

    def test_load_claim_and_go_on(self):
        for gz in (True, False):
            r, _, ps, events = self.saved()
            doc, old = events[-1]["file"], r.match
            q, clock, qs, _ = make(3, start=False)  # P0 and P1 come back under the same names, P2 is new
            with self.assertRaises(GameError):
                upload(q, qs[1].id, doc, gz)
            upload(q, qs[0].id, doc, gz)
            info = q.view_for(qs[0].id)["room"]["save"]
            self.assertEqual((info["round"], info["rounds"], len(info["houses"])), (3, 12, 3))
            self.assertEqual(info["claims"], {str(old.seat_of(ps[0].id)): qs[0].id, str(old.seat_of(ps[1].id)): qs[1].id})
            ai_seat = next(h["seat"] for h in old.houses if h["ai"])
            with self.assertRaises(GameError):
                q.dispatch(qs[2].id, "claim", {"seat": old.seat_of(ps[0].id)})
            with self.assertRaises(GameError):
                q.dispatch(qs[2].id, "claim", {"seat": 9})
            q.dispatch(qs[2].id, "claim", {"seat": ai_seat})
            q.dispatch(qs[1].id, "claim", {"seat": None})
            q.start(qs[0].id)
            m = q.match
            self.assertEqual((m.round_no, m.worlds, m.history), (3, old.worlds, old.history))
            self.assertEqual([h["stock"] for h in m.houses], [h["stock"] for h in old.houses])
            self.assertEqual(m.seat_of(qs[2].id), ai_seat)
            self.assertTrue(m.houses[old.seat_of(ps[1].id)]["ai"], "an unclaimed House is led by the AI")
            self.assertIsNone(q.saved)
            clock.advance(400)
            self.assertGreater(q.match.round_no, 3)

    def test_someone_has_to_claim_a_house(self):
        r, _, ps, events = self.saved()
        q, _, qs, _ = make(1, start=False)
        upload(q, qs[0].id, events[-1]["file"])
        q.dispatch(qs[0].id, "claim", {"seat": None})
        with self.assertRaises(GameError):
            q.start(qs[0].id)
        q.dispatch(qs[0].id, "dropsave", {})
        with self.assertRaises(GameError):
            q.dispatch(qs[0].id, "claim", {"seat": 0})
        q.start(qs[0].id)
        self.assertEqual(q.match.round_no, 1)

    def test_not_while_playing(self):
        r, _, ps, events = self.saved()
        with self.assertRaises(GameError):
            upload(r, ps[0].id, events[-1]["file"])

    def test_bad_uploads(self):
        q, _, qs, _ = make(1, start=False)
        pid = qs[0].id
        good = {"id": "abc", "n": 0, "of": 1, "gz": False, "data": "AAAA"}
        for change in ({"id": "../x"}, {"id": 5}, {"n": 1}, {"n": -1}, {"of": 0}, {"of": 9999}, {"data": "<b>"}, {"data": None},
                       {"data": "A" * (PART_CHARS + 1)}, {}):
            with self.subTest(change), self.assertRaises(GameError):
                q.dispatch(pid, "loadpart", {**good, **change})
        self.assertIsNone(q.saved)
        self.assertIsNone(q._upload)

    def test_a_loaded_save_survives_a_restart(self):
        r, clock, ps, events = self.saved()
        q, _, qs, _ = make(2, start=False)
        upload(q, qs[0].id, events[-1]["file"])
        again = Room.from_dict(json.loads(json.dumps(q.to_dict())), clock=clock, scheduler=clock, rng=random.Random(1))
        self.assertEqual(again.claims, q.claims)
        again.start(qs[0].id)
        self.assertEqual(again.match.round_no, 3)


class Light(unittest.TestCase):
    """The free server only ever does a few milliseconds of work and sends a few kilobytes."""

    def test_views_are_small_even_with_six_houses(self):
        r, clock, ps, _ = make(6, rounds=16)
        biggest = 0
        while r.status == "playing":
            for p in ps:
                biggest = max(biggest, len(json.dumps(r.view_for(p.id)["match"])))
            play_round(r, clock, ps)
        self.assertLess(biggest, 16_000)
        self.assertIsInstance(r.match, Game)


if __name__ == "__main__":
    unittest.main()
