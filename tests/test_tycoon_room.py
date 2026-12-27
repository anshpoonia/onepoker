import json
import random
import unittest

from felt.room import GameError
from games.tycoon import room as room_mod
from games.tycoon.board import SHARES
from games.tycoon.room import Room
from tests.fakes import FakeClock


def make(n=3, **settings):
    settings.setdefault("rules", 1)  # company rules, unless a test says otherwise
    clock = FakeClock()
    r = Room("TYCO", Room.clean_settings(settings), clock=clock, scheduler=clock, rng=random.Random(4))
    events = []
    r.on_event = lambda room, e: events.append(e)
    ps = [r.join(f"P{i}") for i in range(n)]
    r.start(ps[0].id)
    return r, clock, ps, events


def to_buy(r):
    """Roll until the player on turn lands on something for sale."""
    m = r.match
    for _ in range(40):
        if m.phase == "buy":
            return True
        pid = m.current
        if m.phase == "roll" or (m.phase == "manage" and m.again):
            r.dispatch(pid, "roll", {})
        elif m.phase == "manage":
            r.dispatch(pid, "endturn", {})
        elif m.phase == "debt":
            r.dispatch(pid, "bankrupt", {})
    return False


class Auctions(unittest.TestCase):
    def test_open_auction_clock(self):
        r, clock, ps, _ = make(3, turn_seconds=0)
        self.assertTrue(to_buy(r))
        m = r.match
        lander = m.current
        r.dispatch(lander, "decline", {"mode": "open"})
        self.assertAlmostEqual(r.auction_deadline - clock(), room_mod.OPEN_START)
        clock.advance(10)
        other = next(p.id for p in ps if p.id != lander)
        r.dispatch(other, "bid", {"amount": 40, "auction": m.auction["id"]})
        self.assertAlmostEqual(r.auction_deadline - clock(), room_mod.OPEN_EXTEND, places=3)
        with self.assertRaises(GameError):
            r.dispatch(other, "bid", {"amount": 41, "auction": 999})
        clock.advance(room_mod.OPEN_EXTEND + 0.1)
        self.assertIsNone(m.auction)
        self.assertEqual(m.last_auction["winner"], other)
        self.assertEqual(m.props[str(m.last_auction["prop"])]["shares"], {other: SHARES})

    def test_blind_closes_when_everyone_has_bid(self):
        r, clock, ps, _ = make(3, turn_seconds=0)
        self.assertTrue(to_buy(r))
        m = r.match
        r.dispatch(m.current, "decline", {"mode": "blind"})
        self.assertAlmostEqual(r.auction_deadline - clock(), room_mod.BLIND_SECONDS)
        for p in ps:
            r.dispatch(p.id, "bid", {"amount": 10 + p.seat})
        clock.advance(room_mod.AUCTION_QUICK + 0.1)
        self.assertIsNone(m.auction)
        v = r.view_for(ps[0].id)["match"]["last_auction"]
        self.assertEqual(len(v["bids"]), 3)

    def test_pause_freezes_auction(self):
        r, clock, ps, _ = make(3, turn_seconds=0)
        self.assertTrue(to_buy(r))
        m = r.match
        r.dispatch(m.current, "decline", {"mode": "blind"})
        clock.advance(5)
        r.set_paused(ps[0].id, True)
        clock.advance(300)
        self.assertIsNotNone(m.auction)
        r.set_paused(ps[0].id, False)
        self.assertAlmostEqual(r.auction_deadline - clock(), room_mod.BLIND_SECONDS - 5, places=3)


class Classic(unittest.TestCase):
    def test_it_is_what_you_get(self):
        r, clock, ps, _ = make(3, rules=0, turn_seconds=0)
        self.assertEqual(Room.clean_settings({})["rules"], 0)
        self.assertTrue(r.match.classic and r.view_for(ps[0].id)["match"]["classic"])
        self.assertTrue(to_buy(r))
        r.dispatch(r.match.current, "decline", {})  # there's only one kind of auction
        self.assertEqual(r.match.auction["mode"], "open")

    def test_mortgage_and_back(self):
        r, clock, ps, _ = make(2, rules=0, turn_seconds=0)
        m = r.match
        pid = m.current
        m.props["6"] = {"shares": {pid: SHARES}, "level": 0, "ctrl": pid}
        cash = m.players[pid]["cash"]
        r.dispatch(pid, "mortgage", {"space": 6})
        self.assertEqual(m.players[pid]["cash"], cash + 110)
        for t in ("float", "sellbank", "buybank"):
            with self.assertRaises(GameError):
                r.dispatch(pid, t, {"space": 6, "count": 1, "mode": "open"})
        r.dispatch(pid, "redeem", {"space": 6})
        self.assertEqual(m.players[pid]["cash"], cash - 11)

    def test_a_leaver_is_sold_up_lot_by_lot(self):
        r, clock, ps, _ = make(3, rules=0, turn_seconds=20)
        m = r.match
        gone, other = ps[2].id, ps[0].id
        for i in ("5", "9"):
            m.props[i] = {"shares": {gone: SHARES}, "level": 0, "ctrl": gone}
        r.leave(gone)
        self.assertEqual((m.auction["prop"], m.estate), (5, [9]))
        r.dispatch(other, "bid", {"amount": 30})
        clock.advance(room_mod.OPEN_START + 1)
        self.assertEqual((m.owner(5), m.auction["prop"]), (other, 9))
        clock.advance(room_mod.OPEN_START + 1)
        self.assertIsNone(m.prop(9))
        seq = m.seq
        clock.advance(120)
        self.assertGreater(m.seq, seq)

    def test_away_players_dont_stop_a_whole_game(self):
        r, clock, ps, _ = make(3, rules=0, turn_seconds=5, rounds=6)
        for _ in range(4000):
            if r.status == "over":
                break
            clock.advance(1)
        self.assertEqual(r.status, "over")


class Commands(unittest.TestCase):
    def test_trading_over_commands(self):
        r, clock, ps, events = make(3, turn_seconds=0)
        m = r.match
        m.props["5"] = {"shares": {ps[0].id: SHARES}, "level": 0, "ctrl": ps[0].id}
        r.dispatch(ps[0].id, "offer", {"to": ps[1].id, "give": {"shares": {"5": 4}}, "get": {"cash": 100}})
        self.assertTrue(any(e["type"] == "offer" and e["to"] == [ps[1].id] for e in events))
        t = r.view_for(ps[1].id)["match"]["trades"][0]
        self.assertEqual(r.view_for(ps[2].id)["match"]["trades"], [])
        r.dispatch(ps[1].id, "respond", {"id": t["id"], "accept": True})
        self.assertEqual(m.props["5"]["shares"], {ps[0].id: 6, ps[1].id: 4})
        with self.assertRaises(GameError):
            r.dispatch(ps[1].id, "respond", {"id": t["id"], "accept": True})

    def test_turn_timer_plays_for_you(self):
        r, clock, ps, _ = make(2, turn_seconds=20)
        m = r.match
        first = m.current
        clock.advance(400)
        self.assertGreater(m.round, 0)
        self.assertTrue(any("ran out of time" in e["text"] for e in r.log))
        self.assertTrue(r.players[first].away)

    def test_leave_and_persist(self):
        r, clock, ps, _ = make(3, turn_seconds=30)
        m = r.match
        m.props["9"] = {"shares": {ps[2].id: SHARES}, "level": 0, "ctrl": ps[2].id}
        r.leave(ps[2].id)
        self.assertEqual(m.props["9"]["shares"], {"bank": SHARES})
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(json.loads(json.dumps(r.to_dict())), clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertEqual(r2.match.props, m.props)
        self.assertIsNotNone(r2.match._rng)
        clock2.advance(200)
        json.dumps(r2.view_for(ps[0].id))

    def test_game_saved_on_old_board_resets_to_lobby(self):
        # A save from before the India board (no board id) must not crash the
        # restored room: it goes back to the lobby with everyone still seated.
        r, clock, ps, _ = make(3)
        data = json.loads(json.dumps(r.to_dict()))
        data["match"].pop("board")
        clock2 = FakeClock(clock())
        r2 = Room.from_dict(data, clock=clock2, scheduler=clock2)
        r2.restore()
        self.assertIsNone(r2.match)
        self.assertEqual(r2.status, "lobby")
        self.assertEqual(len(r2.players), 3)
        self.assertTrue(any("board was updated" in e["text"] for e in r2.log))
        clock2.advance(60)
        json.dumps(r2.view_for(ps[0].id))
        for p in r2.players.values():
            p.connected = True  # everyone comes back
        r2.start(r2.host_id)
        self.assertEqual(r2.status, "playing")

    def test_full_game_with_a_round_limit(self):
        r, clock, ps, _ = make(3, turn_seconds=5, rounds=3)
        for _ in range(3000):
            if r.status == "over":
                break
            m = r.match
            if m.auction:
                clock.advance(1)
                continue
            clock.advance(1)
        self.assertEqual(r.status, "over")
        self.assertTrue(any("wins game 1" in e["text"] or "tie for" in e["text"] for e in r.log))


if __name__ == "__main__":
    unittest.main()
