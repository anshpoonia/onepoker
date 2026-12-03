import json
import random
import unittest

from felt import fairness
from games.mafia.engine import AUTO_MAFIA, SKIP, Game, MafiaError, auto_mafia, setup_problem

IDS = [f"{i:08x}" for i in range(1, 17)]


def rigged(roles, **kw):
    """A game with a known role layout, already in night 1."""
    ids = IDS[: len(roles)]
    g = Game.start(ids, mafia=roles.count("mafia"), doctor="doctor" in roles, detective="detective" in roles,
                   rng=random.Random(0))
    g.roles = dict(zip(ids, roles))
    g.salts, g.hashes, g.root = fairness.commit([f"{p}:{g.roles[p]}" for p in ids])
    g.resolve(random.Random(0))  # roles -> night 1
    return g, ids


def night(g, picks, rng=None):
    assert g.phase == "night"
    for pid, target in picks.items():
        g.act(pid, target)
    g.resolve(rng or random.Random(1))


def to_vote(g):
    while g.phase in ("dawn", "day"):
        g.resolve(random.Random(0))
    assert g.phase == "vote", g.phase


def vote(g, votes):
    to_vote(g)
    for pid, target in votes.items():
        g.vote(pid, target)
    g.resolve(random.Random(0))


class Setup(unittest.TestCase):
    def test_auto_counts_and_problems(self):
        self.assertEqual([auto_mafia(n) for n in (4, 6, 7, 10, 11, 14, 15, 16)], [1, 1, 2, 2, 3, 3, 4, 4])
        for n, k in AUTO_MAFIA.items():
            self.assertIsNone(setup_problem(n, k, True, True), n)
        self.assertIn("at least 4", setup_problem(3, 1, True, True))
        self.assertIn("too many", setup_problem(6, 3, True, True))
        self.assertIsNotNone(setup_problem(8, 0, True, True))
        with self.assertRaises(MafiaError):
            Game.start(IDS[:5], mafia=3, rng=random.Random(1))

    def test_deal_and_commitment(self):
        g = Game.start(IDS[:9], mafia=2, rng=random.Random(5))
        roles = sorted(g.roles.values())
        self.assertEqual(roles.count("mafia"), 2)
        self.assertEqual(roles.count("doctor"), 1)
        self.assertEqual(roles.count("detective"), 1)
        self.assertEqual(roles.count("villager"), 5)
        self.assertEqual(g.phase, "roles")
        self.assertEqual(g.mix, {"mafia": 2, "doctor": True, "detective": True, "villager": 5, "total": 9})
        g2 = Game.start(IDS[:6], mafia=1, doctor=False, detective=False, rng=random.Random(5))
        self.assertEqual(sorted(g2.roles.values()).count("villager"), 5)

    def test_role_card_phase_needs_everyone_ready(self):
        g = Game.start(IDS[:4], mafia=1, rng=random.Random(2))
        present = set(IDS[:4])
        self.assertFalse(g.all_in(present))
        for p in IDS[:3]:
            g.set_ready(p, True)
        self.assertFalse(g.all_in(present))
        self.assertTrue(g.all_in(set(IDS[:3])), "someone who isn't here doesn't hold the table up")
        self.assertFalse(g.all_in(set()), "an empty village never fast-forwards")
        g.set_ready(IDS[3], True)
        self.assertTrue(g.all_in(present))
        g.resolve(random.Random(0))
        self.assertEqual((g.phase, g.n), ("night", 1))


class Night(unittest.TestCase):
    def test_mafia_kill_and_role_reveal(self):
        g, ids = rigged(["mafia", "doctor", "detective", "villager", "villager", "villager"])
        night(g, {ids[0]: ids[4], ids[1]: ids[3], ids[2]: ids[0], ids[3]: ids[0], ids[5]: ids[3]})
        self.assertEqual(g.phase, "dawn")
        self.assertEqual(g.news, {"n": 1, "killed": ids[4], "role": "villager"})
        self.assertFalse(g.is_alive(ids[4]))
        self.assertEqual(g.dead[ids[4]]["how"], "night")
        self.assertTrue(any("was killed" in e["text"] for e in g.log))
        # the detective learned the truth about player 0, privately
        det = g.view(ids[2])["me"]
        self.assertEqual(det["checks"], [{"n": 1, "by": ids[2], "target": ids[0], "mafia": True}])
        self.assertNotIn("checks", g.view(ids[3])["me"])
        # everyone sees the dead player's role; nobody else's
        v = g.view(ids[3])
        roles = {r["id"]: r["role"] for r in v["players"]}
        self.assertEqual(roles[ids[4]], "villager")
        self.assertIsNone(roles[ids[0]])
        self.assertEqual(roles[ids[3]], "villager")  # your own

    def test_doctor_saves_and_cannot_repeat(self):
        g, ids = rigged(["mafia", "doctor", "villager", "villager", "villager", "villager"])
        night(g, {ids[0]: ids[2], ids[1]: ids[2]})
        self.assertEqual(g.news["killed"], None)
        self.assertTrue(g.is_alive(ids[2]))
        self.assertTrue(g.story[-1]["saved"])
        vote(g, {})
        g.resolve(random.Random(0))  # verdict -> night 2
        self.assertNotIn(ids[2], g.targets_for(ids[1]))
        with self.assertRaises(MafiaError) as e:
            g.act(ids[1], ids[2])
        self.assertIn("two nights", str(e.exception))
        g.act(ids[1], ids[1])  # saving yourself is fine
        night(g, {ids[0]: ids[1]})
        self.assertIsNone(g.news["killed"])

    def test_targets(self):
        g, ids = rigged(["mafia", "mafia", "doctor", "detective", "villager", "villager", "villager", "villager"])
        self.assertNotIn(ids[1], g.targets_for(ids[0]))
        self.assertNotIn(ids[0], g.targets_for(ids[0]))
        with self.assertRaises(MafiaError):
            g.act(ids[0], ids[1])
        self.assertIn(ids[2], g.targets_for(ids[2]), "the doctor may save themself")
        self.assertNotIn(ids[3], g.targets_for(ids[3]), "the detective doesn't investigate themself")
        with self.assertRaises(MafiaError):
            g.vote(ids[0], ids[4])  # not voting time
        with self.assertRaises(MafiaError):
            g.act("deadbeef", ids[4])

    def test_mafia_split_picks_and_no_picks(self):
        g, ids = rigged(["mafia", "mafia", "villager", "villager", "villager", "villager", "villager"])
        mafia_view = g.view(ids[0])
        self.assertEqual(mafia_view["me"]["mates"], [ids[1]])
        g.act(ids[0], ids[2])
        self.assertEqual(g.view(ids[1])["me"]["picks"], {ids[0]: ids[2], ids[1]: None})
        self.assertNotIn("picks", g.view(ids[3])["me"])
        g.act(ids[1], ids[3])
        g.resolve(random.Random(4))
        self.assertIn(g.news["killed"], (ids[2], ids[3]), "a split decision kills one of the two")
        vote(g, {})
        g.resolve(random.Random(0))
        night(g, {})
        self.assertEqual(g.news, {"n": 2, "killed": None, "role": None})

    def test_dead_cannot_act(self):
        g, ids = rigged(["mafia", "villager", "villager", "villager", "villager"])
        night(g, {ids[0]: ids[1]})
        vote(g, {})
        g.resolve(random.Random(0))
        with self.assertRaises(MafiaError):
            g.act(ids[1], ids[2])
        self.assertIsNone(g.legal_for(ids[1]))


class Day(unittest.TestCase):
    def setUp(self):
        self.g, self.ids = rigged(["mafia", "mafia", "doctor", "detective", "villager", "villager",
                                   "villager", "villager", "villager"])
        night(self.g, {})  # a quiet night

    def test_most_votes_is_out(self):
        g, ids = self.g, self.ids
        vote(g, {ids[2]: ids[0], ids[3]: ids[0], ids[4]: ids[0], ids[0]: ids[5], ids[1]: ids[5], ids[6]: SKIP})
        self.assertEqual(g.phase, "verdict")
        self.assertEqual(g.verdict["out"], ids[0])
        self.assertEqual(g.verdict["role"], "mafia")
        self.assertEqual(g.verdict["why"], "most")
        self.assertEqual(g.verdict["tally"][0], {"target": ids[0], "voters": [ids[2], ids[3], ids[4]]})
        self.assertFalse(g.is_alive(ids[0]))

    def test_tie_and_skip_save_everyone(self):
        g, ids = self.g, self.ids
        vote(g, {ids[2]: ids[0], ids[3]: ids[0], ids[0]: ids[5], ids[1]: ids[5]})
        self.assertEqual((g.verdict["out"], g.verdict["why"]), (None, "tie"))
        self.assertEqual(sorted(g.verdict["leaders"]), sorted([ids[0], ids[5]]))
        g.resolve(random.Random(0))
        night(g, {})
        vote(g, {ids[2]: ids[0], ids[3]: ids[0], ids[4]: SKIP, ids[5]: SKIP})
        self.assertEqual((g.verdict["out"], g.verdict["why"]), (None, "skip"))
        g.resolve(random.Random(0))
        night(g, {})
        vote(g, {})
        self.assertEqual(g.verdict["why"], "silence")
        self.assertEqual(len(g.living()), 9)

    def test_votes_are_public_and_changeable(self):
        g, ids = self.g, self.ids
        to_vote(g)
        g.vote(ids[4], ids[0])
        g.vote(ids[4], ids[1])
        self.assertEqual(g.view(None)["votes"], {ids[4]: ids[1]})
        with self.assertRaises(MafiaError):
            g.vote(ids[4], ids[4])
        with self.assertRaises(MafiaError):
            g.vote(ids[4], "nobody00")
        legal = g.legal_for(ids[4])
        self.assertEqual(legal["kind"], "vote")
        self.assertIn(SKIP, legal["targets"])
        self.assertNotIn(ids[4], legal["targets"])

    def test_ready_to_vote(self):
        g, ids = self.g, self.ids
        g.resolve(random.Random(0))  # dawn -> day
        self.assertEqual(g.phase, "day")
        present = set(ids)
        for p in ids:
            g.set_ready(p, True)
        self.assertTrue(g.all_in(present))
        g.set_ready(ids[0], False)
        self.assertFalse(g.all_in(present))
        self.assertEqual(g.legal_for(ids[1])["kind"], "ready")


class Winning(unittest.TestCase):
    def test_town_wins_by_voting_out_the_last_mafia(self):
        g, ids = rigged(["mafia", "doctor", "villager", "villager", "villager"])
        night(g, {ids[0]: ids[2], ids[1]: ids[2]})
        vote(g, {ids[1]: ids[0], ids[3]: ids[0], ids[4]: ids[0], ids[0]: ids[3]})
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winner_side, "town")
        self.assertEqual(g.placings(), [ids[1], ids[2], ids[3], ids[4]])
        self.assertEqual(g.verdict["out"], ids[0], "the verdict that ended it stays on screen")

    def test_mafia_wins_at_parity(self):
        g, ids = rigged(["mafia", "villager", "villager", "villager"])
        night(g, {ids[0]: ids[1]})
        self.assertEqual(g.phase, "dawn")  # 1 v 2
        vote(g, {ids[0]: ids[2], ids[3]: ids[2]})
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winner_side, "mafia")
        self.assertEqual(g.placings(), [ids[0]])

    def test_mafia_wins_after_a_night_kill(self):
        g, ids = rigged(["mafia", "mafia", "villager", "villager", "villager"])
        night(g, {ids[0]: ids[2], ids[1]: ids[2]})
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winner_side, "mafia")
        self.assertEqual(g.news["killed"], ids[2], "the fatal night's news is kept")

    def test_leaving_kills_and_reveals(self):
        g, ids = rigged(["mafia", "doctor", "detective", "villager", "villager", "villager"])
        g.act(ids[0], ids[3])
        g.act(ids[4], ids[3])
        self.assertTrue(g.remove(ids[3]))
        self.assertNotIn(ids[0], g.actions, "picks on someone who left are cleared")
        self.assertNotIn(ids[4], g.actions)
        self.assertFalse(g.is_alive(ids[3]))
        self.assertEqual(g.dead[ids[3]]["how"], "left")
        self.assertTrue(g.log[-1]["text"].startswith("was "))
        self.assertFalse(g.remove(ids[3]), "already gone")
        night(g, {})
        to_vote(g)
        g.vote(ids[1], ids[0])
        g.vote(ids[0], ids[1])
        self.assertTrue(g.remove(ids[0]))
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winner_side, "town")

    def test_everyone_gone_is_no_contest(self):
        g, ids = rigged(["mafia", "villager", "villager", "villager"])
        g.remove(ids[1])
        g.remove(ids[2])
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winner_side, "mafia")
        g2, ids2 = rigged(["mafia", "villager", "villager", "villager"])
        g2.abort()
        self.assertEqual((g2.phase, g2.winner_side, g2.placings()), ("over", None, []))


class Views(unittest.TestCase):
    def test_secrecy(self):
        g, ids = rigged(["mafia", "mafia", "doctor", "detective", "villager", "villager", "villager", "villager"])
        for viewer in ids + [None, "spectate"]:
            v = g.view(viewer)
            json.dumps(v)
            self.assertNotIn("story", v)
            self.assertNotIn("fairness", v)
            self.assertNotIn("night_moves", v)
            for row in v["players"]:
                if row["role"] is None:
                    continue
                ok = row["id"] == viewer or (g.roles.get(viewer) == "mafia" and row["role"] == "mafia")
                self.assertTrue(ok, (viewer, row))
        self.assertIsNone(g.legal_for("spectate"))
        # a ghost sees everything
        g.act(ids[0], ids[4])
        g.act(ids[1], ids[4])
        g.act(ids[5], ids[0])
        g.resolve(random.Random(0))
        ghost = g.view(ids[4])
        self.assertTrue(ghost["sees_all"])
        self.assertTrue(all(r["role"] for r in ghost["players"]))
        self.assertIn("checks", ghost)
        self.assertFalse(g.view(ids[5])["sees_all"])

    def test_night_moves_for_ghosts_only(self):
        g, ids = rigged(["mafia", "villager", "villager", "villager", "villager", "villager"])
        night(g, {ids[0]: ids[1]})
        vote(g, {})
        g.resolve(random.Random(0))
        g.act(ids[0], ids[2])
        self.assertEqual(g.view(ids[1])["night_moves"], {ids[0]: ids[2]})
        self.assertNotIn("night_moves", g.view(ids[3]))
        self.assertEqual(g.view(ids[3])["acted"], 1)

    def test_end_reveals_story_and_proves_the_deal(self):
        g, ids = rigged(["mafia", "doctor", "detective", "villager", "villager"])
        night(g, {ids[0]: ids[3], ids[1]: ids[1], ids[2]: ids[0], ids[4]: ids[0]})
        vote(g, {ids[1]: ids[0], ids[2]: ids[0], ids[4]: ids[0], ids[0]: ids[1]})
        v = g.view(None)
        self.assertEqual(v["winner_side"], "town")
        self.assertTrue(all(r["role"] for r in v["players"]))
        kinds = [s["kind"] for s in v["story"]]
        self.assertEqual(kinds, ["night", "day"])
        self.assertEqual(v["story"][0]["check"], {"target": ids[0], "mafia": True})
        self.assertEqual(v["story"][0]["hunch"], (ids[0], 1))
        f = v["fairness"]
        self.assertTrue(fairness.verify(f["root"], f["hashes"], f["revealed"]))
        self.assertEqual(f["root"], g.root)
        self.assertEqual([r["value"] for r in f["revealed"]], [f"{p}:{g.roles[p]}" for p in ids])

    def test_persistence(self):
        g, ids = rigged(["mafia", "doctor", "detective", "villager", "villager", "villager"])
        g.act(ids[0], ids[4])
        g2 = Game.from_dict(json.loads(json.dumps(g.to_dict())))
        self.assertEqual(g2.view(ids[0]), g.view(ids[0]))
        night(g2, {ids[1]: ids[4]})
        self.assertIsNone(g2.news["killed"])


class RandomGames(unittest.TestCase):
    def test_random_games_always_finish_cleanly(self):
        rng = random.Random(9)
        outcomes = {"town": 0, "mafia": 0}
        for trial in range(300):
            n = rng.randint(4, 16)
            g = Game.start(IDS[:n], mafia=auto_mafia(n), doctor=rng.random() < 0.8, detective=rng.random() < 0.8,
                           rng=rng)
            for _ in range(400):
                if g.phase == "over":
                    break
                for p in list(g.living()):
                    legal = g.legal_for(p)
                    if legal is None or rng.random() < 0.15:
                        continue
                    if legal["kind"] == "ready":
                        g.set_ready(p, True)
                    elif legal["kind"] == "act":
                        g.act(p, rng.choice(legal["targets"]))
                    elif legal["kind"] == "vote":
                        g.vote(p, rng.choice(legal["targets"]))
                if rng.random() < 0.01:
                    g.remove(rng.choice(g.ids))
                g.resolve(rng)
                mafia = len(g.living_mafia())
                if g.phase != "over":
                    self.assertGreater(mafia, 0)
                    self.assertLess(mafia, len(g.living()) - mafia)
            self.assertEqual(g.phase, "over", trial)
            if g.winner_side:
                outcomes[g.winner_side] += 1
            json.dumps(g.view(None))
        self.assertGreater(outcomes["town"], 5)
        self.assertGreater(outcomes["mafia"], 20)


if __name__ == "__main__":
    unittest.main()
