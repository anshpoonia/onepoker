import json
import random
import unittest

from felt.room import GameError
from games.mafia import room as mafia_mod
from games.mafia.room import Room
from tests.fakes import FakeClock


def make_room(n=6, seed=3, **settings):
    clock = FakeClock()
    r = Room("MAFI", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
    players = [r.join(f"P{i}") for i in range(n)]
    return r, clock, players


def started(n=6, seed=3, **settings):
    r, clock, ps = make_room(n, seed, **settings)
    r.start(ps[0].id)
    return r, clock, ps


def by_role(r, role):
    return [p for p in r.match.ids if r.match.roles[p] == role]


def everyone_ready(r):
    m = r.match
    for p in m.living():
        r.dispatch(p, "ready", {"value": True, "round": m.round})


def to_night(r, clock):
    everyone_ready(r)
    clock.advance(mafia_mod.QUICK["roles"] + 0.1)
    assert r.match.phase == "night", r.match.phase


def log_texts(r):
    return [e["text"] for e in r.log]


class Lobby(unittest.TestCase):
    def test_needs_four(self):
        r, _, ps = make_room(3)
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        r.join("P3")
        r.start(ps[0].id)
        self.assertEqual(r.match.phase, "roles")

    def test_mix_and_too_many_mafia(self):
        r, _, ps = make_room(7)
        self.assertEqual(r.view_for(ps[0].id)["room"]["mix"], "2 Mafia, Doctor, Detective, 3 Villagers")
        r.update_settings(ps[0].id, {"mafia": 4})
        with self.assertRaises(GameError) as e:
            r.start(ps[0].id)
        self.assertIn("too many", str(e.exception))
        r.update_settings(ps[0].id, {"mafia": 1, "doctor": False})
        r.start(ps[0].id)
        self.assertEqual(r.match.mix["villager"], 5)
        self.assertIn("1 Mafia, Detective, 5 Villagers", log_texts(r)[-2])


class PhaseClock(unittest.TestCase):
    def test_full_cycle_with_timers(self):
        r, clock, ps = started(6, night_seconds=40, day_seconds=60, vote_seconds=30)
        m = r.match
        self.assertAlmostEqual(r.turn_deadline - clock(), mafia_mod.ROLES_SECONDS)
        clock.advance(mafia_mod.ROLES_SECONDS + 0.1)
        self.assertEqual(m.phase, "night")
        self.assertAlmostEqual(r.turn_deadline - clock(), 40, delta=0.2)
        clock.advance(40.1)
        self.assertEqual(m.phase, "dawn")
        clock.advance(mafia_mod.DAWN_SECONDS + 0.1)
        self.assertEqual(m.phase, "day")
        clock.advance(60.1)
        self.assertEqual(m.phase, "vote")
        clock.advance(30.1)
        self.assertEqual(m.phase, "verdict")
        clock.advance(mafia_mod.VERDICT_SECONDS + 0.1)
        self.assertEqual((m.phase, m.n), ("night", 2))
        v = r.view_for(ps[0].id)
        self.assertEqual(v["match"]["phase_seconds"], 40)
        self.assertIsNotNone(v["match"]["deadline"])

    def test_phases_end_early_once_everyone_is_done(self):
        r, clock, ps = started(6)
        m = r.match
        to_night(r, clock)
        for p in m.living()[:-1]:
            r.dispatch(p, "act", {"target": m.legal_for(p)["targets"][0], "round": m.round})
        self.assertFalse(r.view_for(ps[0].id)["match"]["quick"])
        last = m.living()[-1]
        r.dispatch(last, "act", {"target": m.legal_for(last)["targets"][0], "round": m.round})
        self.assertTrue(r.view_for(ps[0].id)["match"]["quick"])
        clock.advance(mafia_mod.QUICK["night"] + 0.1)
        self.assertEqual(m.phase, "dawn")
        clock.advance(mafia_mod.DAWN_SECONDS + 0.1)
        everyone_ready(r)
        clock.advance(1.1)
        self.assertEqual(m.phase, "vote")
        for p in m.living():
            r.dispatch(p, "vote", {"target": "skip", "round": m.round})
        clock.advance(mafia_mod.QUICK["vote"] - 1)
        self.assertEqual(m.phase, "vote", "a few seconds to change your mind")
        clock.advance(1.2)
        self.assertEqual(m.phase, "verdict")
        self.assertIn("the town chose to skip", log_texts(r)[-1])

    def test_absent_players_stop_holding_the_night_after_a_grace(self):
        r, clock, ps = started(6)
        m = r.match
        to_night(r, clock)
        gone = m.living()[-1]
        r.disconnect(gone)
        for p in m.living():
            if p != gone:
                r.dispatch(p, "act", {"target": m.legal_for(p)["targets"][0], "round": m.round})
        clock.advance(5)
        self.assertEqual(m.phase, "night", "still inside their grace period")
        clock.advance(mafia_mod.PRESENCE_GRACE - 5 + mafia_mod.QUICK["night"] + 0.2)
        self.assertEqual(m.phase, "dawn")

    def test_stale_round_is_rejected(self):
        r, clock, ps = started(5)
        m = r.match
        old = m.round
        to_night(r, clock)
        p = m.living()[0]
        with self.assertRaises(GameError) as e:
            r.dispatch(p, "act", {"target": m.legal_for(p)["targets"][0], "round": old})
        self.assertEqual(e.exception.code, "stale")
        with self.assertRaises(GameError):
            r.dispatch(p, "vote", {"target": "skip"})
        with self.assertRaises(GameError):
            r.dispatch(p, "act", {"target": 7})

    def test_pause_freezes_the_clock(self):
        r, clock, ps = started(5, day_seconds=100)
        m = r.match
        to_night(r, clock)
        clock.advance(46)
        clock.advance(mafia_mod.DAWN_SECONDS + 0.1)
        self.assertEqual(m.phase, "day")
        clock.advance(30)
        left = r.turn_deadline - clock()
        self.assertGreater(left, 60)
        r.set_paused(ps[0].id, True)
        self.assertIsNone(r.turn_deadline)
        clock.advance(500)
        self.assertEqual(m.phase, "day")
        r.set_paused(ps[0].id, False)
        self.assertAlmostEqual(r.turn_deadline - clock(), left, delta=0.01)
        clock.advance(left + 0.1)
        self.assertEqual(m.phase, "vote")


class Chat(unittest.TestCase):
    def test_channels(self):
        r, clock, ps = started(7, seed=11)
        m = r.match
        mafia = by_role(r, "mafia")
        town = [p for p in m.ids if p not in mafia]
        spectator = r.join("Late")
        to_night(r, clock)
        # night: the town is asleep, the Mafia whisper
        with self.assertRaises(GameError) as e:
            r.dispatch(town[0], "chat", {"text": "hello?"})
        self.assertIn("asleep", str(e.exception))
        r.dispatch(mafia[0], "chat", {"text": "let's get the quiet one"})
        self.assertNotIn("let's get the quiet one", log_texts(r), "whispers never touch the public log")
        texts = lambda pid: [e["text"] for e in r.view_for(pid)["log"]]  # noqa: E731
        self.assertIn("let's get the quiet one", texts(mafia[1]))
        self.assertNotIn("let's get the quiet one", texts(town[0]))
        self.assertNotIn("let's get the quiet one", texts(spectator.id))
        self.assertEqual(r.view_for(mafia[0])["chat"]["channels"], ["mafia"])
        self.assertEqual(r.view_for(town[0])["chat"]["channels"], [])
        with self.assertRaises(GameError):
            r.dispatch(spectator.id, "chat", {"text": "can I play"})
        # the Mafia kill a townie, who becomes a ghost and can read the whispers
        victim = town[0]
        for p in mafia:
            r.dispatch(p, "act", {"target": victim, "round": m.round})
        clock.advance(46)
        self.assertFalse(m.is_alive(victim))
        self.assertIn("let's get the quiet one", texts(victim))
        clock.advance(r.match.view(None)["n"] and mafia_mod.DAWN_SECONDS + 0.1)
        self.assertEqual(m.phase, "day")
        clock.advance(1)
        r.dispatch(victim, "chat", {"text": "it was them!!"})
        self.assertNotIn("it was them!!", log_texts(r), "the dead go to the ghost channel")
        self.assertNotIn("it was them!!", texts(town[1]))
        self.assertNotIn("it was them!!", texts(mafia[0]))
        with self.assertRaises(GameError):
            r.react(victim, "😱")
        # daytime: town chat is public; the Mafia can still whisper
        r.dispatch(town[1], "chat", {"text": "who did it"})
        self.assertIn("who did it", log_texts(r))
        clock.advance(1)
        r.dispatch(mafia[0], "chat", {"text": "act natural", "ch": "mafia"})
        self.assertNotIn("act natural", texts(town[1]))
        self.assertEqual(r.view_for(mafia[0])["chat"]["channels"], ["town", "mafia"])
        clock.advance(1)
        r.dispatch(town[1], "chat", {"text": "sneaky", "ch": "mafia"})  # not theirs: lands in town
        self.assertIn("sneaky", log_texts(r))
        # once it's over everyone reads everything
        r.end_game(ps[0].id)
        for pid in (town[1], spectator.id):
            self.assertIn("act natural", texts(pid))
            self.assertIn("it was them!!", texts(pid))
        ids = [e["id"] for e in r.view_for(town[1])["log"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(ids), len(set(ids)))
        r.chat(spectator.id, "gg")
        self.assertIn("gg", log_texts(r))


class People(unittest.TestCase):
    def test_leaving_reveals_and_can_end_the_game(self):
        r, clock, ps = started(4, seed=5)
        m = r.match
        mafia = by_role(r, "mafia")[0]
        r.leave(mafia)
        self.assertEqual(r.status, "over")
        self.assertEqual(m.winner_side, "town")
        self.assertTrue(any("was Mafia" in t for t in log_texts(r)))
        self.assertTrue(any("The Town wins" in t for t in log_texts(r)))
        winners = [p for p in r.players.values()]
        self.assertTrue(all(p.wins == 1 and p.town_wins == 1 for p in winners))

    def test_kicked_player_dies(self):
        r, clock, ps = started(6, seed=8)
        m = r.match
        town = [p for p in m.ids if m.roles[p] != "mafia" and p != ps[0].id]
        r.kick(ps[0].id, town[0])
        self.assertFalse(m.is_alive(town[0]))
        self.assertEqual(m.dead[town[0]]["how"], "left")
        self.assertEqual(r.status, "playing")

    def test_late_joiner_watches(self):
        r, clock, ps = started(5)
        late = r.join("Late")
        v = r.view_for(late.id)
        self.assertNotIn("me", v["match"])
        self.assertNotIn("legal", v)
        row = next(p for p in v["players"] if p["id"] == late.id)
        self.assertTrue(row["spectating"])
        self.assertTrue(all(x["role"] is None for x in v["match"]["players"]))

    def test_mafia_win_credits_the_mafia(self):
        r, clock, ps = started(4, seed=2)
        m = r.match
        mafia = by_role(r, "mafia")[0]
        to_night(r, clock)
        victim = next(p for p in m.living() if p != mafia)
        r.dispatch(mafia, "act", {"target": victim, "round": m.round})
        clock.advance(46 + mafia_mod.DAWN_SECONDS + 151)
        self.assertEqual(m.phase, "vote")
        target = next(p for p in m.living() if p != mafia)
        for p in m.living():
            r.dispatch(p, "vote", {"target": target if p != target else mafia, "round": m.round})
        clock.advance(10)
        self.assertEqual(r.status, "over")
        self.assertEqual(m.winner_side, "mafia")
        self.assertEqual(r.players[mafia].mafia_wins, 1)
        self.assertEqual(sum(p.wins for p in r.players.values()), 1)
        st = {row["id"]: row for row in r.standings()}
        self.assertEqual(st[mafia]["mafia_wins"], 1)


class Persistence(unittest.TestCase):
    def test_round_trip(self):
        r, clock, ps = started(6)
        m = r.match
        to_night(r, clock)
        mafia = by_role(r, "mafia")[0]
        r.dispatch(mafia, "chat", {"text": "psst"})
        r.dispatch(mafia, "act", {"target": m.legal_for(mafia)["targets"][0], "round": m.round})
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(json.loads(json.dumps(r.to_dict())), clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.match.actions, m.actions)
        self.assertEqual(r2.whispers, r.whispers)
        self.assertGreaterEqual(r2.turn_deadline - clock2(), 45 - 0.1)
        clock2.advance(30)
        self.assertEqual(r2.match.phase, "night", "everyone gets a minute to reconnect after a restart")
        clock2.advance(31)
        self.assertEqual(r2.match.phase, "dawn")
        self.assertEqual(r2.match.news["killed"], m.actions[mafia])


class Chaos(unittest.TestCase):
    def test_chaos(self):
        rng = random.Random(17)
        for trial in range(12):
            clock = FakeClock()
            r = Room("CHAO", Room.clean_settings({"night_seconds": 20, "day_seconds": 25, "vote_seconds": 15}),
                     clock=clock, scheduler=clock, rng=random.Random(trial))
            names = iter(f"N{i}" for i in range(1000))
            for _ in range(rng.randint(3, 9)):
                r.join(next(names))
            for step in range(900):
                pids = list(r.players)
                roll = rng.random()
                try:
                    if roll < 0.03 and len(pids) < 16:
                        r.join(next(names))
                    elif roll < 0.045 and len(pids) > 1:
                        r.leave(rng.choice(pids))
                    elif roll < 0.07 and pids:
                        r.disconnect(rng.choice(pids))
                    elif roll < 0.1 and pids:
                        r.connect(rng.choice(pids))
                    elif roll < 0.14 and r.status != "playing" and r.host_id:
                        r.start(r.host_id)
                    elif roll < 0.15 and r.status == "playing" and r.host_id:
                        r.set_paused(r.host_id, not r.paused)
                    elif roll < 0.153 and r.status == "playing" and r.host_id:
                        r.end_game(r.host_id)
                    elif roll < 0.2 and pids:
                        r.dispatch(rng.choice(pids), "chat", {"text": f"msg {step}", "ch": rng.choice(["town", "mafia", "dead", None])})
                    elif roll < 0.65 and r.live:
                        pid = rng.choice(pids)
                        legal = r.match.legal_for(pid)
                        if legal:
                            if legal["kind"] == "ready":
                                r.dispatch(pid, "ready", {"value": True, "round": legal["round"]})
                            elif legal["kind"] == "act":
                                r.dispatch(pid, "act", {"target": rng.choice(legal["targets"]), "round": legal["round"]})
                            else:
                                r.dispatch(pid, "vote", {"target": rng.choice(legal["targets"]), "round": legal["round"]})
                    else:
                        clock.advance(rng.choice([0.5, 1.2, 3, 9, 31]))
                except GameError:
                    pass
                if r.live and not r.paused:
                    self.assertIn("turn", r._timers, "a live village always has a phase clock")
                if r.live:
                    m = r.match
                    mafia = len(m.living_mafia())
                    self.assertGreater(mafia, 0)
                    self.assertLess(mafia, len(m.living()) - mafia)
                json.dumps(r.to_dict())
                for pid in list(r.players)[:3]:
                    v = r.view_for(pid)
                    json.dumps(v)
                    if r.live:
                        m = r.match
                        for row in v["match"]["players"]:
                            if row["role"] and m.is_alive(row["id"]) and row["id"] != pid:
                                self.assertTrue(m.sees_all(pid) or m.roles.get(pid) == "mafia" == row["role"])
                        for e in v["log"]:
                            if e.get("ch"):
                                self.assertIn(e["ch"], r.visible_channels(pid))


if __name__ == "__main__":
    unittest.main()
