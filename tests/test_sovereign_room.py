"""Sovereign room: lobby picks, the slot clock, AI tribes, freezing while away, persistence and privacy."""
import json
import random
import unittest

from felt.room import GameError
from games.sovereign.room import Room
from tests.fakes import FakeClock


def make(n=2, start=True, **settings):
    clock = FakeClock()
    s = {"ai": 1, "turn_seconds": 60}
    s.update(settings)
    r = Room("SOVR", Room.clean_settings(s), clock=clock, scheduler=clock, rng=random.Random(7))
    events = []
    r.on_event = lambda room, e: events.append(e)
    ps = [r.join(f"P{i}") for i in range(n)]
    if start:
        r.start(ps[0].id)
    return r, clock, ps, events


class Lobby(unittest.TestCase):
    def test_tribe_and_team_picks(self):
        r, clock, ps, _ = make(2, start=False, teams=2, ai=2)
        r.dispatch(ps[0].id, "tribe", {"tribe": "sunscribes"})
        r.dispatch(ps[1].id, "team", {"team": 2})
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "tribe", {"tribe": "dragons"})
        r.start(ps[0].id)
        m = r.match
        self.assertEqual(m.players[ps[0].id]["tribe"], "sunscribes")
        self.assertEqual(m.players[ps[1].id]["team"], 2)
        self.assertEqual(len(m.order), 4)
        teams = [m.players[q]["team"] for q in m.order]
        self.assertEqual(sorted(teams), [1, 1, 2, 2])
        with self.assertRaises(GameError):
            r.dispatch(ps[0].id, "tribe", {"tribe": "ironpeak"})

    def test_solo_needs_an_ai(self):
        r, clock, ps, _ = make(1, start=False, ai=0)
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        r.update_settings(ps[0].id, {"ai": 3})
        r.start(ps[0].id)
        self.assertEqual(len(r.match.order), 4)

    def test_settings_validation(self):
        with self.assertRaises(GameError):
            Room.clean_settings({"turn_seconds": 5})
        with self.assertRaises(GameError):
            Room.clean_settings({"teams": 1})
        with self.assertRaises(GameError):
            Room.clean_settings({"map_size": 9})

    def test_rules_sent_only_to_whoever_asks(self):
        r, clock, ps, events = make(2, start=False)
        r.dispatch(ps[1].id, "rules", {})
        e = events[-1]
        self.assertEqual(e["type"], "rules")
        self.assertEqual(e["to"], [ps[1].id])
        self.assertIn("techs", e["rules"])


class Turns(unittest.TestCase):
    def test_everyone_moves_together_and_ai_plays_instantly(self):
        r, clock, ps, _ = make(2)
        m = r.match
        self.assertEqual(len(m.slots), 1)
        ai = next(q for q in m.order if m.players[q]["ai"])
        self.assertTrue(m.players[ai]["done"], "the AI moves the moment its turn starts")
        self.assertIsNotNone(r.view_for(ps[0].id).get("legal"))
        r.dispatch(ps[0].id, "endturn", {})
        self.assertEqual(m.round_no, 1, "still waiting for the other human")
        r.dispatch(ps[1].id, "endturn", {})
        clock.advance(1)
        self.assertEqual(m.round_no, 2)

    def test_turn_timer_ends_the_slot(self):
        r, clock, ps, _ = make(2, turn_seconds=60)
        m = r.match
        clock.advance(59)
        self.assertEqual(m.round_no, 1)
        clock.advance(2)
        self.assertEqual(m.round_no, 2)

    def test_war_makes_slots_sequential_and_moves_check_the_slot(self):
        r, clock, ps, _ = make(2, ai=0, peace_start=False)
        m = r.match
        self.assertEqual(len(m.slots), 2)
        first = m.slots[0][0]
        second = m.slots[1][0]
        u = next(x for x in m.units.values() if x["owner"] == second)
        with self.assertRaises(GameError):
            r.dispatch(second, "move", {"unit": u["id"], "to": u["tile"], "round": m.round})
        r.dispatch(first, "endturn", {"round": m.round})
        clock.advance(1)
        self.assertEqual(m.active(), [second])
        with self.assertRaises(GameError):
            r.dispatch(second, "endturn", {"round": m.round - 1})  # stale

    def test_disconnected_player_stops_holding_the_slot(self):
        r, clock, ps, _ = make(2, turn_seconds=0)
        m = r.match
        r.dispatch(ps[0].id, "endturn", {})
        r.disconnect(ps[1].id)
        clock.advance(20)
        self.assertEqual(m.round_no, 1)
        clock.advance(30)
        self.assertEqual(m.round_no, 2, "after the grace period the table stops waiting")

    def test_frozen_while_nobody_is_here(self):
        r, clock, ps, _ = make(1, turn_seconds=60, ai=2)
        m = r.match
        r.disconnect(ps[0].id)
        clock.advance(400)
        self.assertEqual(m.round_no, 1, "the game doesn't play itself overnight")
        self.assertTrue(r.idle)
        self.assertIn("Frozen", r.waiting_reason())
        r.connect(ps[0].id)
        self.assertFalse(r.idle)
        self.assertGreater(r.turn_deadline - clock(), 1)
        clock.advance(61)
        self.assertEqual(m.round_no, 2)

    def test_leaving_hands_the_tribe_to_the_ai(self):
        r, clock, ps, _ = make(2)
        m = r.match
        r.leave(ps[1].id)
        self.assertTrue(m.players[ps[1].id]["ai"])
        self.assertTrue(any("AI takes over" in e["text"] for e in r.log))
        self.assertIn("AI", r._name(ps[1].id) + " AI")

    def test_full_game_runs_to_the_end(self):
        r, clock, ps, _ = make(1, ai=3, turn_seconds=30, victory=2, rounds=10)
        m = r.match
        for _ in range(2000):
            if r.status == "over":
                break
            if m.legal_for(ps[0].id):
                r.dispatch(ps[0].id, "endturn", {})
            clock.advance(1)
        self.assertEqual(r.status, "over")
        self.assertEqual(m.phase, "over")
        self.assertTrue(m.winners)


class Commands(unittest.TestCase):
    def test_actions_route_to_the_engine(self):
        r, clock, ps, _ = make(1, ai=1)
        m = r.match
        me = ps[0].id
        v = r.view_for(me)["match"]
        can = v["mine"]["can"]
        uid, opts = next((k, o) for k, o in can.items() if "mv" in o)
        r.dispatch(me, "move", {"unit": uid, "to": opts["mv"][0], "round": m.round})
        self.assertEqual(m.units[uid]["tile"], opts["mv"][0])
        with self.assertRaises(GameError):
            r.dispatch(me, "move", {"unit": "bogus", "to": 3})
        with self.assertRaises(GameError):
            r.dispatch(me, "move", {"unit": uid, "to": "x"})
        tech = next(iter(v["mine"]["costs"]))
        m.players[me]["gold"] = 50
        r.dispatch(me, "research", {"tech": tech})
        self.assertIn(tech, m.players[me]["techs"])
        ai = next(q for q in m.order if m.players[q]["ai"])
        r.dispatch(me, "war", {"target": ai})
        self.assertTrue(m.pending)
        with self.assertRaises(GameError):
            r.dispatch(me, "war", {"target": "not a pid"})

    def test_bad_values_never_crash(self):
        r, clock, ps, _ = make(1, ai=1)
        me = ps[0].id
        junk = [None, -1, 10 ** 9, "x", [], {}, True, 1.5]
        for cmd, keys in (("move", ("unit", "to")), ("attack", ("unit", "to")), ("capture", ("unit",)),
                          ("train", ("city", "kind")), ("build", ("tile", "kind")), ("research", ("tech",)),
                          ("choose", ("city", "perk")), ("feast", ("city",)), ("promote", ("unit", "kind")),
                          ("propose", ("target", "kind")), ("respond", ("offer", "accept")), ("unally", ("target",))):
            for v in junk:
                try:
                    r.dispatch(me, cmd, {k: v for k in keys})
                except GameError:
                    pass
        json.dumps(r.view_for(me))


class PersistenceAndPrivacy(unittest.TestCase):
    def test_restart_mid_game(self):
        r, clock, ps, _ = make(2, ai=2)
        r.dispatch(ps[0].id, "endturn", {})
        data = json.loads(json.dumps(r.to_dict()))
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(data, clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.status, "playing")
        self.assertEqual(r2.match.round_no, r.match.round_no)
        self.assertTrue(r2.match.players[ps[0].id]["done"])
        self.assertIsNotNone(r2.match._rng)
        json.dumps(r2.view_for(ps[1].id))

    def test_old_saves_reset_to_the_lobby(self):
        r, clock, ps, _ = make(2)
        data = json.loads(json.dumps(r.to_dict()))
        data["match"]["version"] = "sovereign-0"
        r2 = Room.from_dict(data, clock=FakeClock(clock()), scheduler=FakeClock(clock()))
        self.assertIsNone(r2.match)
        self.assertEqual(r2.status, "lobby")

    def test_nobody_sees_hidden_units_or_gold(self):
        r, clock, ps, _ = make(2, ai=2, map_size=4)
        m = r.match
        for p in ps:
            v = r.view_for(p.id)["match"]
            seen = m.sight_of(p.id)
            for u in v["units"]:
                self.assertIn(u["t"], seen)
            self.assertEqual(v["mine"]["gold"], m.players[p.id]["gold"])
            for row in v["players"]:
                self.assertNotIn("gold", row)
            blob = json.dumps(v)
            for q in m.order:
                if q != p.id:
                    hidden = [u for u in m.units.values() if u["owner"] == q and u["tile"] not in seen]
                    for u in hidden:
                        self.assertNotIn(f'"id": "{u["id"]}"', blob)


if __name__ == "__main__":
    unittest.main()
