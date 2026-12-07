import json
import random
import unittest

from felt.room import GameError
from games.inkling import room as ink_mod
from games.inkling.room import Room
from tests.fakes import FakeClock


def make_room(n=3, seed=5, **settings):
    clock = FakeClock()
    r = Room("INKY", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(seed))
    events = []
    r.on_event = lambda room, e: events.append(e)
    players = [r.join(f"P{i}") for i in range(n)]
    return r, clock, players, events


def started(n=3, **settings):
    r, clock, ps, events = make_room(n, **settings)
    r.start(ps[0].id)
    return r, clock, ps, events


def choose(r, word="giraffe", level="medium"):
    m = r.match
    m.options[0] = {"word": word, "level": level}
    r.dispatch(m.artist, "pick", {"index": 0, "round": m.round})
    assert m.phase == "draw"


def texts(r, pid=None):
    log = r.view_for(pid)["log"] if pid else r.log
    return [e["text"] for e in log]


class Flow(unittest.TestCase):
    def test_settings_and_custom_words(self):
        r, clock, ps, _ = make_room(2, custom_words="Sam dancing, chai break, office party")
        self.assertEqual(r.view_for(ps[0].id)["room"]["custom_count"], 3)
        r.update_settings(ps[0].id, {"custom_words": "", "custom_only": True})
        with self.assertRaises(GameError):
            r.start(ps[0].id)
        r.update_settings(ps[0].id, {"custom_only": False})
        r.start(ps[0].id)
        with self.assertRaises(GameError):
            Room.clean_settings({"custom_words": 5})
        self.assertEqual(Room.clean_settings({"custom_words": "  a,\n b  "})["custom_words"], "a, b")

    def test_choose_timeout_picks_for_you(self):
        r, clock, ps, _ = started()
        m = r.match
        self.assertEqual(m.phase, "choose")
        self.assertEqual(r.view_for(m.artist)["legal"]["kind"], "pick")
        clock.advance(ink_mod.CHOOSE_SECONDS + 0.1)
        self.assertEqual(m.phase, "draw")
        self.assertIsNotNone(m.word)

    def test_turn_ends_early_when_everyone_gets_it(self):
        r, clock, ps, _ = started(3)
        m = r.match
        choose(r)
        for p in m.guessers():
            clock.advance(1)
            r.dispatch(p, "chat", {"text": "giraffe"})
        self.assertEqual(m.phase, "draw")
        clock.advance(ink_mod.QUICK["draw"] + 0.1)
        self.assertEqual(m.phase, "reveal")
        self.assertIn("Everyone got it", texts(r)[-1])
        clock.advance(ink_mod.REVEAL_SECONDS + 0.1)
        self.assertEqual((m.phase, m.artist), ("choose", ps[1].id))

    def test_full_game_and_winner(self):
        r, clock, ps, _ = started(2, rounds=2, draw_seconds=30)
        for _ in range(200):
            if r.status == "over":
                break
            m = r.match
            if m.phase == "draw" and m.artist == ps[0].id and not m.solved:
                r.dispatch(ps[1].id, "chat", {"text": m.word})
            clock.advance(1.0)
        self.assertEqual(r.status, "over")
        self.assertEqual(r.players[ps[1].id].wins, 1)
        self.assertIn("wins game 1", texts(r)[-1])
        st = {row["id"]: row for row in r.standings()}
        self.assertGreater(st[ps[1].id]["points"], 0)

    def test_hints_appear_over_time_and_pause(self):
        r, clock, ps, _ = started(3, draw_seconds=100)
        m = r.match
        choose(r, "elephant")
        guesser = m.guessers()[0]
        clock.advance(49)
        self.assertEqual(m.revealed, [])
        clock.advance(1.5)
        self.assertEqual(len(m.revealed), 1)
        r.set_paused(ps[0].id, True)
        clock.advance(500)
        self.assertEqual(len(m.revealed), 1)
        r.set_paused(ps[0].id, False)
        clock.advance(25)
        self.assertEqual(len(m.revealed), 2)
        mask = r.view_for(guesser)["match"]["mask"]
        self.assertEqual(sum(ch != "_" for ch in mask), 2)


class Guessing(unittest.TestCase):
    def test_right_answers_are_never_shown(self):
        r, clock, ps, _ = started(4)
        m = r.match
        choose(r, "giraffe")
        a, b, c = m.guessers()
        r.dispatch(a, "chat", {"text": "horse?"})
        clock.advance(1)
        r.dispatch(a, "chat", {"text": "girafe"})
        clock.advance(1)
        r.dispatch(b, "chat", {"text": "a GIRAFFE"})
        self.assertIn("horse?", texts(r))
        self.assertIn("girafe", texts(r), "near misses are still public guesses")
        self.assertNotIn("a GIRAFFE", texts(r))
        self.assertIn("“girafe” is close!", texts(r, a))
        self.assertNotIn("“girafe” is close!", texts(r, c))
        self.assertTrue(any("You got it" in t for t in texts(r, b)))
        self.assertTrue(any("guessed it" in t for t in texts(r, c)))
        for pid in (a, c):
            self.assertNotIn("giraffe", json.dumps(r.view_for(pid)).lower())
        # solvers talk among themselves
        clock.advance(1)
        r.dispatch(b, "chat", {"text": "that neck lol"})
        self.assertIn("that neck lol", texts(r, m.artist))
        self.assertIn("that neck lol", texts(r, b))
        self.assertNotIn("that neck lol", texts(r, a))
        self.assertNotIn("that neck lol", texts(r))
        # the artist can't type the answer
        with self.assertRaises(GameError):
            r.dispatch(m.artist, "chat", {"text": "it's a g i r a f f e"})
        clock.advance(1)
        r.dispatch(m.artist, "chat", {"text": "long neck!"})
        self.assertIn("long neck!", texts(r))
        # after the turn the word is public, the solvers' chat stays theirs
        clock.advance(200)
        self.assertNotIn("that neck lol", texts(r, a))
        self.assertIn("that neck lol", texts(r, b))

    def test_faster_is_worth_more(self):
        r, clock, ps, _ = started(3, draw_seconds=100)
        m = r.match
        choose(r, "kite", "easy")
        a, b = m.guessers()
        clock.advance(10)
        r.dispatch(a, "chat", {"text": "kite"})
        clock.advance(60)
        r.dispatch(b, "chat", {"text": "kite"})
        self.assertEqual(m.solved[a]["pts"], 325)  # 50 + 250 * .9 + 50
        self.assertEqual(m.solved[b]["pts"], 150)  # 50 + 250 * .3 + 25


class Drawing(unittest.TestCase):
    def test_ink_goes_to_everyone_else(self):
        r, clock, ps, events = started(3)
        m = r.match
        with self.assertRaises(GameError):
            r.dispatch(m.artist, "draw", {"turn": m.turn, "ops": [[4]]})  # still choosing
        choose(r)
        before = r.version
        r.dispatch(m.artist, "draw", {"turn": m.turn, "ops": [[0, 1, 2, 100, 100, 110, 120]]})
        r.dispatch(m.artist, "draw", {"turn": m.turn, "ops": [[1, 130, 140], [3]]})
        self.assertEqual(r.version, before, "ink doesn't trigger full snapshots")
        inks = [e for e in events if e["type"] == "ink"]
        self.assertEqual([e["from"] for e in inks], [0, 1])
        self.assertTrue(all(e["skip"] == m.artist for e in inks))
        with self.assertRaises(GameError):
            r.dispatch(m.guessers()[0], "draw", {"turn": m.turn, "ops": [[4]]})
        with self.assertRaises(GameError):
            r.dispatch(m.artist, "draw", {"turn": m.turn - 1, "ops": [[4]]})
        with self.assertRaises(GameError):
            r.dispatch(m.artist, "draw", {"turn": m.turn, "ops": [[0, 99, 0, 1, 1]]})
        # someone reconnecting asks for the whole thing
        r.dispatch(ps[2].id, "sketch", {})
        r.dispatch(ps[2].id, "sketch", {})  # throttled
        sketches = [e for e in events if e["type"] == "sketch"]
        self.assertEqual(len(sketches), 1)
        self.assertEqual(sketches[0]["to"], [ps[2].id])
        self.assertEqual(len(sketches[0]["ops"]), 3)
        self.assertEqual(r.view_for(ps[2].id)["match"]["sketch"], {"turn": m.turn, "n": 3})


class People(unittest.TestCase):
    def test_late_joiner_plays_this_round(self):
        r, clock, ps, _ = started(2, rounds=1)
        m = r.match
        late = r.join("Late")
        self.assertIn(late.id, m.ids)
        self.assertIn(late.id, m.queue)
        choose(r)
        r.dispatch(late.id, "chat", {"text": "giraffe"})
        self.assertIn(late.id, m.solved)

    def test_absent_artist_is_skipped(self):
        r, clock, ps, _ = started(3)
        m = r.match
        artist = m.artist
        r.disconnect(artist)
        clock.advance(ink_mod.CHOOSE_SECONDS + 0.1)
        self.assertEqual(m.phase, "draw", "15s isn't long enough to count as gone: their word is auto-picked")
        clock.advance(r.PRESENCE_GRACE - ink_mod.CHOOSE_SECONDS + ink_mod.QUICK["draw"] + 0.2)
        self.assertEqual((m.phase, m.ended_by), ("reveal", "artist_away"))
        self.assertEqual(m.history[-1]["artist"], artist)
        clock.advance(ink_mod.REVEAL_SECONDS + 0.1)
        self.assertNotEqual(m.artist, artist)

    def test_artist_leaving_ends_the_turn(self):
        r, clock, ps, _ = started(3)
        m = r.match
        choose(r)
        artist = m.artist
        r.leave(artist)
        self.assertEqual((m.phase, m.ended_by), ("reveal", "artist_left"))
        self.assertTrue(any("The artist left" in t for t in texts(r)))

    def test_down_to_one_player_ends_the_game(self):
        r, clock, ps, _ = started(2)
        r.leave(ps[1].id)
        self.assertEqual(r.status, "over")


class Persistence(unittest.TestCase):
    def test_round_trip(self):
        r, clock, ps, _ = started(3)
        m = r.match
        choose(r)
        r.dispatch(m.artist, "draw", {"turn": m.turn, "ops": [[0, 1, 2, 100, 100]]})
        r.dispatch(m.guessers()[0], "chat", {"text": "giraffe"})
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(json.loads(json.dumps(r.to_dict())), clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.match.ops, m.ops)
        self.assertEqual(r2.match.solved, m.solved)
        self.assertEqual(r2.whispers, r.whispers)
        clock2.advance(200)
        self.assertNotEqual(r2.match.turn, m.turn)


class Chaos(unittest.TestCase):
    def test_chaos(self):
        rng = random.Random(23)
        for trial in range(10):
            clock = FakeClock()
            r = Room("CHAO", Room.clean_settings({"rounds": rng.randint(1, 2), "draw_seconds": 30,
                                                  "custom_words": "alpha, beta, gamma" if trial % 2 else ""}),
                     clock=clock, scheduler=clock, rng=random.Random(trial))
            r.on_event = lambda room, e: None
            names = iter(f"N{i}" for i in range(1000))
            for _ in range(rng.randint(2, 6)):
                r.join(next(names))
            for step in range(800):
                pids = list(r.players)
                roll = rng.random()
                try:
                    if roll < 0.03 and len(pids) < 12:
                        r.join(next(names))
                    elif roll < 0.045 and len(pids) > 1:
                        r.leave(rng.choice(pids))
                    elif roll < 0.07 and pids:
                        r.disconnect(rng.choice(pids))
                    elif roll < 0.1 and pids:
                        r.connect(rng.choice(pids))
                    elif roll < 0.13 and r.status != "playing" and r.host_id:
                        r.start(r.host_id)
                    elif roll < 0.14 and r.status == "playing" and r.host_id:
                        r.set_paused(r.host_id, not r.paused)
                    elif roll < 0.143 and r.status == "playing" and r.host_id:
                        r.end_game(r.host_id)
                    elif roll < 0.5 and r.live:
                        m = r.match
                        pid = rng.choice(pids)
                        if m.phase == "choose" and pid == m.artist:
                            r.dispatch(pid, "pick", {"index": rng.randrange(len(m.options)), "round": m.round})
                        elif m.phase == "draw" and pid == m.artist:
                            r.dispatch(pid, "draw", {"turn": m.turn, "ops": [[0, 1, 1, rng.randint(0, 1000), rng.randint(0, 750)]]})
                        elif m.phase == "draw":
                            r.dispatch(pid, "chat", {"text": m.word if rng.random() < 0.3 else "hmm"})
                        else:
                            r.dispatch(pid, "sketch", {})
                    else:
                        clock.advance(rng.choice([0.6, 1.5, 4, 16]))
                except GameError:
                    pass
                if r.live and not r.paused:
                    self.assertIn("turn", r._timers)
                json.dumps(r.to_dict())
                if r.live and r.match.word:
                    m = r.match
                    for pid in list(r.players)[:3]:
                        v = json.dumps(r.view_for(pid))
                        if not m.knows(pid):
                            self.assertIsNone(r.view_for(pid)["match"]["word"])
                            self.assertNotIn(f"\u201c{m.word}\u201d", v)


if __name__ == "__main__":
    unittest.main()
