"""End-to-end tests against the real server over real sockets."""
import asyncio
import json
import random
import re
import tempfile
import unittest
from pathlib import Path

from felt import ws as wslib
from felt.app import App
from games import GAMES

ROOT = Path(__file__).resolve().parent.parent


class Client:
    def __init__(self, ws):
        self.ws = ws
        self.msgs = []
        self.fast = []  # fast-lane packets (House of Karts)
        self.state = None
        self.joined = None
        self.changed = asyncio.Event()
        self.task = asyncio.create_task(self._read())

    @classmethod
    async def open(cls, port):
        return cls(await wslib.connect("127.0.0.1", port))

    async def _read(self):
        while True:
            raw = await self.ws.recv()
            if raw is None:
                self.changed.set()
                return
            if raw.startswith("~"):
                self.fast.append(raw)
                self.changed.set()
                continue
            m = json.loads(raw)
            self.msgs.append(m)
            if m["t"] == "state":
                self.state = m
            if m["t"] == "joined":
                self.joined = m
            self.changed.set()

    async def send(self, **msg):
        await self.ws.send(json.dumps(msg))

    async def wait(self, pred, timeout=5.0):
        async def loop():
            while not pred(self):
                self.changed.clear()
                await self.changed.wait()
        await asyncio.wait_for(loop(), timeout)

    def errors(self):
        return [m for m in self.msgs if m["t"] == "error"]

    async def close(self):
        await self.ws.close()
        self.task.cancel()


async def http_get(port, path, headers=""):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"GET {path} HTTP/1.1\r\nHost: x\r\n{headers}\r\n".encode())
    await writer.drain()
    data = await reader.read()
    writer.close()
    head, _, body = data.partition(b"\r\n\r\n")
    return int(head.split()[1]), head.decode(), body


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = App(ROOT / "public", self.tmp.name, games=GAMES)
        await self.app.start("127.0.0.1", 0)
        self.port = self.app.port
        self.clients = []

    async def asyncTearDown(self):
        for c in self.clients:
            try:
                await c.close()
            except Exception:
                pass
        await self.app.stop()
        self.tmp.cleanup()

    async def client(self):
        c = await Client.open(self.port)
        self.clients.append(c)
        return c

    async def table(self, n=3, **settings):
        host = await self.client()
        await host.send(t="create", name="Host", settings={"starting_stack": 500, "small_blind": 5, "big_blind": 10, **settings})
        await host.wait(lambda c: c.joined and c.state)
        code = host.joined["room"]
        others = []
        for i in range(n - 1):
            c = await self.client()
            await c.send(t="join", room=code.lower(), name=f"Guest{i}")
            await c.wait(lambda c: c.joined and c.state)
            others.append(c)
        await host.wait(lambda c: len(c.state["players"]) == n)
        return code, host, others

    async def test_static_files_and_health(self):
        status, head, body = await http_get(self.port, "/")
        self.assertEqual(status, 200)
        self.assertIn(b"<!doctype html>", body.lower())
        status, head, body = await http_get(self.port, "/js/app.js", "Accept-Encoding: gzip\r\n")
        self.assertEqual(status, 200)
        self.assertIn("Content-Encoding: gzip", head)
        status, _, body = await http_get(self.port, "/healthz")
        self.assertEqual(json.loads(body)["ok"], True)
        for bad in ("/../server.py", "/..%2fserver.py", "/nope.html", "/js/../../server.py"):
            status, _, _ = await http_get(self.port, bad)
            self.assertEqual(status, 404, bad)

    async def test_full_hand_over_the_wire_without_leaks(self):
        code, host, others = await self.table(3)
        everyone = [host, *others]
        await host.send(t="start")
        rng = random.Random(3)
        for _ in range(300):
            await asyncio.sleep(0.01)
            st = host.state
            if st["hand"] and st["hand"]["phase"] == "complete":
                break
            for c in everyone:
                if c.state.get("legal"):
                    legal = c.state["legal"]
                    action = rng.choice(["call", "check"]) if not legal["check"] else "check"
                    if not legal["check"] and legal["call"] == 0:
                        action = "fold"
                    await c.send(t="act", action=action if not legal["check"] else "check",
                                 seq=legal["seq"], hand=legal["hand"])
                    await c.wait(lambda cc, s=legal["seq"]: not cc.state.get("legal") or cc.state["legal"]["seq"] != s)
                    break
        await host.wait(lambda c: c.state["hand"]["phase"] == "complete", timeout=10)
        # Nobody ever received someone else's hidden hole cards.
        for c in everyone:
            mine = c.joined["pid"]
            for m in c.msgs:
                if m["t"] != "state" or not m["hand"]:
                    continue
                for p in m["hand"]["players"]:
                    if p["id"] != mine and not p["shown"]:
                        self.assertIsNone(p["cards"])
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])

    async def test_bad_requests_get_errors_not_crashes(self):
        c = await self.client()
        await c.ws.send("this is not json")
        await c.send(t="join", room="ZZZZ", name="x")
        await c.send(t="act", action="call")
        await c.send(t="create", name="", settings={})
        await c.send(t="create", name="A", settings={"small_blind": -50})
        await c.wait(lambda cc: len(cc.errors()) >= 5)
        codes = [e.get("code") for e in c.errors()]
        self.assertIn("no_room", codes)
        self.assertIn("no_seat", codes)
        # Still alive and usable afterwards.
        await c.send(t="create", name="A", settings={})
        await c.wait(lambda cc: cc.joined)

    async def test_out_of_turn_and_stale_actions_rejected(self):
        code, host, others = await self.table(3)
        await host.send(t="start")
        await host.wait(lambda c: c.state["hand"] is not None)
        everyone = [host, *others]
        actor = next(c for c in everyone if c.state.get("legal"))
        bystander = next(c for c in everyone if c is not actor)
        await bystander.send(t="act", action="call", seq=0, hand=1)
        await bystander.wait(lambda c: c.errors())
        legal = actor.state["legal"]
        await actor.send(t="act", action="call", seq=legal["seq"], hand=legal["hand"])
        await actor.send(t="act", action="call", seq=legal["seq"], hand=legal["hand"])
        await actor.wait(lambda c: c.errors())
        self.assertEqual(actor.errors()[-1]["code"], "stale")

    async def test_reconnect_resumes_seat(self):
        code, host, (guest,) = await self.table(2)
        pid, token = guest.joined["pid"], guest.joined["token"]
        await guest.close()
        await host.wait(lambda c: not next(p for p in c.state["players"] if p["id"] == pid)["connected"])
        again = await self.client()
        await again.send(t="resume", room=code, token=token)
        await again.wait(lambda c: c.joined and c.state)
        self.assertEqual(again.joined["pid"], pid)
        await host.wait(lambda c: next(p for p in c.state["players"] if p["id"] == pid)["connected"])
        # A bad token is refused.
        bad = await self.client()
        await bad.send(t="resume", room=code, token="nope")
        await bad.wait(lambda c: c.errors())
        self.assertEqual(bad.errors()[0]["code"], "no_seat")

    async def test_second_tab_replaces_first(self):
        code, host, (guest,) = await self.table(2)
        tab2 = await self.client()
        await tab2.send(t="resume", room=code, token=guest.joined["token"])
        await tab2.wait(lambda c: c.joined)
        await guest.wait(lambda c: any(m["t"] == "replaced" for m in c.msgs))

    async def test_kick_and_leave(self):
        code, host, (a, b) = await self.table(3)
        await host.send(t="kick", target=a.joined["pid"])
        await a.wait(lambda c: any(m["t"] == "kicked" for m in c.msgs))
        await b.send(t="leave")
        await b.wait(lambda c: any(m["t"] == "left" for m in c.msgs))
        await host.wait(lambda c: len(c.state["players"]) == 1)
        self.assertEqual(len([r for r in host.state["standings"] if r["left"]]), 2)

    async def test_reactions_and_chat(self):
        code, host, (guest,) = await self.table(2)
        await guest.send(t="react", emoji="🔥")
        await host.wait(lambda c: any(m["t"] == "event" and m["emoji"] == "🔥" for m in c.msgs))
        await guest.send(t="chat", text="  nice   hand  \u0000")
        await host.wait(lambda c: any(e["kind"] == "chat" and e["text"] == "nice hand" for e in c.state["log"]))

    async def test_oversized_message_closes_connection(self):
        c = await self.client()
        await c.ws.send("x" * 20000)
        await asyncio.wait_for(c.task, 3)
        self.assertTrue(c.ws.closed)

    async def test_restart_restores_tables(self):
        code, host, (guest,) = await self.table(2)
        await host.send(t="start")
        await host.wait(lambda c: c.state["hand"] is not None)
        token = guest.joined["token"]
        for c in self.clients:
            await c.close()
        self.clients = []
        await self.app.stop()
        self.app = App(ROOT / "public", self.tmp.name, games=GAMES)
        await self.app.start("127.0.0.1", 0)
        self.port = self.app.port
        again = await self.client()
        await again.send(t="resume", room=code, token=token)
        await again.wait(lambda c: c.state and c.state["hand"])
        self.assertEqual(again.state["hand"]["number"], 1)
        self.assertEqual(again.joined["pid"], guest.joined["pid"])


    async def dice_table(self, n=3, **settings):
        host = await self.client()
        await host.send(t="create", game="dice", name="Host", settings={"turn_seconds": 0, **settings})
        await host.wait(lambda c: c.joined and c.state)
        code = host.joined["room"]
        others = []
        for i in range(n - 1):
            c = await self.client()
            await c.send(t="join", room=code, name=f"Guest{i}")
            await c.wait(lambda c: c.joined and c.state)
            others.append(c)
        await host.wait(lambda c: len(c.state["players"]) == n)
        return code, host, others

    async def test_dice_round_over_the_wire_without_leaks(self):
        code, host, others = await self.dice_table(3)
        everyone = [host, *others]
        self.assertEqual(host.state["game"], "dice")
        await host.send(t="start")
        await host.wait(lambda c: c.state["match"] is not None)
        for step in range(30):
            await asyncio.wait_for(asyncio.gather(*(c.wait(lambda cc: cc.state.get("match")) for c in everyone)), 5)
            if host.state["match"]["phase"] == "reveal":
                break
            actor = None
            for c in everyone:
                await c.wait(lambda cc: cc.state["match"]["seq"] >= host.state["match"]["seq"])
                if c.state.get("legal"):
                    actor = c
            self.assertIsNotNone(actor)
            legal = actor.state["legal"]
            if step >= 3 and legal["liar"]:
                await actor.send(t="liar", seq=legal["seq"], round=legal["round"])
            else:
                face = next(f for f in "65432" if legal["min"][f])
                await actor.send(t="bid", q=legal["min"][face], face=int(face), seq=legal["seq"], round=legal["round"])
            await host.wait(lambda c, s=legal["seq"]: c.state["match"]["seq"] > s)
        await host.wait(lambda c: c.state["match"]["phase"] == "reveal")
        self.assertIn("fairness", host.state["match"])
        # During bidding nobody ever saw anyone else's dice.
        for c in everyone:
            mine = c.joined["pid"]
            for m in c.msgs:
                if m["t"] != "state" or not m.get("match") or m["match"]["phase"] != "bidding":
                    continue
                for p in m["match"]["players"]:
                    if p["id"] != mine:
                        self.assertIsNone(p["dice"])
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])

    async def test_switching_games_keeps_everyone_seated(self):
        code, host, (guest,) = await self.table(2)
        self.assertEqual(host.state["game"], "poker")
        await guest.send(t="switch", game="dice")
        await guest.wait(lambda c: c.errors())
        await host.send(t="switch", game="chess")
        await host.wait(lambda c: c.errors())
        self.assertEqual(host.errors()[-1]["code"], "no_game")
        await host.send(t="switch", game="dice", settings={"start_dice": 3})
        await guest.wait(lambda c: c.state["game"] == "dice")
        await host.wait(lambda c: c.state["game"] == "dice")
        self.assertEqual(guest.state["room"]["code"], code)
        self.assertEqual(guest.state["room"]["settings"]["start_dice"], 3)
        self.assertEqual(len(guest.state["players"]), 2)
        await host.send(t="start")
        await guest.wait(lambda c: c.state["match"] and c.state["match"]["total"] == 6)
        before = len(host.errors())
        await host.send(t="switch", game="poker")  # not while a game is running
        await host.wait(lambda c: len(c.errors()) > before)
        self.assertEqual(host.errors()[-1]["for"], "switch")
        await host.send(t="end")
        await host.wait(lambda c: c.state["room"]["status"] == "over")
        await host.send(t="switch", game="poker")
        await guest.wait(lambda c: c.state["game"] == "poker")
        self.assertEqual(guest.state["players"][0]["stack"], 1000)
        # Seats survive the switch: the guest's token still resumes.
        again = await self.client()
        await again.send(t="resume", room=code, token=guest.joined["token"])
        await again.wait(lambda c: c.joined and c.state and c.state["game"] == "poker")

    async def test_create_rejects_unknown_game_and_bad_dice_settings(self):
        c = await self.client()
        await c.send(t="create", game="nope", name="A")
        await c.send(t="create", game="dice", name="A", settings={"start_dice": 99})
        await c.wait(lambda cc: len(cc.errors()) >= 2)
        await c.send(t="create", game="dice", name="A", settings={"start_dice": 2})
        await c.wait(lambda cc: cc.joined and cc.state)
        self.assertEqual(c.state["room"]["settings"]["start_dice"], 2)

    async def test_restart_restores_dice_mid_round(self):
        code, host, (guest,) = await self.dice_table(2)
        await host.send(t="start")
        await guest.wait(lambda c: c.state["match"] is not None)
        my_dice = next(p for p in guest.state["match"]["players"] if p["id"] == guest.joined["pid"])["dice"]
        token = guest.joined["token"]
        for c in self.clients:
            await c.close()
        self.clients = []
        await self.app.stop()
        self.app = App(ROOT / "public", self.tmp.name, games=GAMES)
        await self.app.start("127.0.0.1", 0)
        self.port = self.app.port
        again = await self.client()
        await again.send(t="resume", room=code, token=token)
        await again.wait(lambda c: c.state and c.state.get("match"))
        mine = next(p for p in again.state["match"]["players"] if p["id"] == guest.joined["pid"])["dice"]
        self.assertEqual(mine, my_dice)


    async def test_bluff_over_the_wire_without_leaks(self):
        host = await self.client()
        await host.send(t="create", game="bluff", name="Host", settings={"turn_seconds": 0})
        await host.wait(lambda c: c.joined and c.state)
        code = host.joined["room"]
        others = []
        for i in range(2):
            c = await self.client()
            await c.send(t="join", room=code, name=f"Guest{i}")
            await c.wait(lambda c: c.joined and c.state)
            others.append(c)
        everyone = [host, *others]
        await host.wait(lambda c: len(c.state["players"]) == 3)
        await host.send(t="start")
        await host.wait(lambda c: c.state["match"] is not None)
        hands = {}
        called = False
        for step in range(12):
            await asyncio.wait_for(asyncio.gather(*(c.wait(
                lambda cc: cc.state.get("match") and cc.state["match"]["seq"] >= host.state["match"]["seq"])
                for c in everyone)), 5)
            m = host.state["match"]
            if m["phase"] != "play":
                break
            actor = next(c for c in everyone if c.state.get("legal"))
            legal = actor.state["legal"]
            mine = next(p for p in actor.state["match"]["players"] if p["id"] == actor.joined["pid"])["cards"]
            hands[actor.joined["pid"]] = mine
            stamp = {"seq": legal["seq"], "round": legal["round"]}
            if legal["call"] and step >= 3:
                await actor.send(t="call", **stamp)
                called = True
            elif legal["pass"] and step % 2:
                await actor.send(t="pass", **stamp)
            else:
                await actor.send(t="play", cards=mine[:1], rank="A" if legal["lead"] else None, **stamp)
            await host.wait(lambda c, s=legal["seq"]: c.state["match"]["seq"] > s)
            if called:
                break
        self.assertTrue(called)
        await host.wait(lambda c: c.state["match"]["phase"] == "reveal")
        self.assertIn("cards", host.state["match"]["reveal"])
        # Nobody ever saw anyone else's hand.
        for c in everyone:
            mine = c.joined["pid"]
            for msg in c.msgs:
                if msg["t"] != "state" or not msg.get("match") or msg["match"]["phase"] == "over":
                    continue
                for p in msg["match"]["players"]:
                    if p["id"] != mine:
                        self.assertIsNone(p["cards"])
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])

    async def new_table(self, game, guests, **settings):
        host = await self.client()
        await host.send(t="create", game=game, name="Host", settings=settings)
        await host.wait(lambda c: c.joined and c.state)
        everyone = [host]
        for i in range(guests):
            c = await self.client()
            await c.send(t="join", room=host.joined["room"], name=f"Guest{i}")
            await c.wait(lambda c: c.joined and c.state)
            everyone.append(c)
        await host.wait(lambda c: len(c.state["players"]) == guests + 1)
        await host.send(t="start")
        for c in everyone:
            await c.wait(lambda cc: cc.state["match"] is not None)
        return everyone

    async def test_sam_over_the_wire(self):
        everyone = await self.new_table("sam", 2, turn_seconds=0, instant=False)
        for c in everyone:
            await c.send(t="declare", sam=False, round=c.state["match"]["round"])
        for c in everyone:
            await c.wait(lambda cc: cc.state["match"]["phase"] == "play")
        for _ in range(12):
            actor = next(c for c in everyone if c.state.get("legal"))
            legal = actor.state["legal"]
            stamp = {"seq": legal["seq"], "round": legal["round"]}
            if legal["plays"]:
                await actor.send(t="play", cards=legal["plays"][0], **stamp)
            else:
                await actor.send(t="pass", **stamp)
            for c in everyone:
                await c.wait(lambda cc, s=legal["seq"]: cc.state["match"]["seq"] > s)
            if everyone[0].state["match"]["phase"] != "play":
                break
        for c in everyone:
            for msg in c.msgs:
                if msg["t"] == "state" and msg.get("match") and msg["match"]["phase"] in ("declare", "play"):
                    self.assertTrue(all(p["cards"] is None for p in msg["match"]["players"] if p["id"] != c.joined["pid"]))
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])

    async def test_kabom_over_the_wire(self):
        everyone = await self.new_table("kabom", 2, turn_seconds=0)
        for c in everyone:
            self.assertEqual({s["owner"] for s in c.state["match"]["shown"]}, {c.joined["pid"]})
            await c.send(t="ready", round=1)
        for c in everyone:
            await c.wait(lambda cc: cc.state["match"]["phase"] == "turn")
        actor = next(c for c in everyone if c.state["legal"]["do"])
        others = [c for c in everyone if c is not actor]
        stamp = {k: actor.state["legal"][k] for k in ("seq", "round")}
        await actor.send(t="draw", **stamp)
        await actor.wait(lambda c: c.state["match"]["drawn"] is not None)
        await others[0].wait(lambda c: c.state["match"]["holding"])
        self.assertIsNone(others[0].state["match"]["drawn"])
        await actor.send(t="discard", seq=actor.state["legal"]["seq"], round=1)
        for c in everyone:
            await c.wait(lambda cc: cc.state["match"]["top"])
        # both of the others want the same card: one gets it, the other is only told they were slow
        top = others[0].state["match"]["top"]["n"]
        for c in others:
            await c.send(t="mine", slot=0, top=top, round=1)
        for c in everyone:
            await c.wait(lambda cc: cc.state["match"]["top"]["n"] > top)
        await asyncio.sleep(0.1)
        self.assertEqual(sorted(len(c.errors()) for c in others), [0, 1])
        self.assertTrue(all(len(p["slots"]) == 4 for p in actor.state["match"]["players"]))

    async def test_switch_dice_to_bluff(self):
        code, host, others = await self.dice_table(3)
        await host.send(t="switch", game="bluff", settings={"play_to_last": False})
        for c in [host, *others]:
            await c.wait(lambda cc: cc.state["game"] == "bluff")
        self.assertFalse(host.state["room"]["settings"]["play_to_last"])
        await host.send(t="start")
        await others[0].wait(lambda c: c.state["match"] is not None)
        me = next(p for p in others[0].state["match"]["players"] if p["id"] == others[0].joined["pid"])
        self.assertEqual(len(me["cards"]), 17)


    async def test_blackjack_round_over_the_wire(self):
        host = await self.client()
        await host.send(t="create", game="blackjack", name="Host", settings={"decks": 1, "turn_seconds": 0})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        everyone = [host, guest]
        await host.send(t="start")
        await host.wait(lambda c: c.state["room"]["phase"] == "betting")
        await host.send(t="bet", amount=50)
        await guest.send(t="bet", amount=20)
        await host.wait(lambda c: c.state["round"] is not None, timeout=6)
        for _ in range(40):
            st = host.state
            if st["room"]["phase"] != "round":
                break
            rd = st["round"]
            moved = False
            for c in everyone:
                legal = c.state.get("legal")
                if not legal:
                    continue
                if "insurance" in legal:
                    await c.send(t="insure", value=False, round=legal["round"])
                else:
                    await c.send(t="stand", seq=legal["seq"], round=legal["round"])
                moved = True
                break
            await host.wait(lambda c, s=rd["seq"], ph=st["room"]["phase"]:
                            c.state["room"]["phase"] != ph or (c.state["round"] and c.state["round"]["seq"] != s),
                            timeout=6)
        await host.wait(lambda c: c.state["room"]["phase"] == "results", timeout=8)
        hole = host.state["round"]["dealer"]["cards"][1]
        # The hole card never appeared before the dealer turned it over.
        for c in everyone:
            for m in c.msgs:
                if m["t"] == "state" and m.get("round") and m["round"]["dealer"]["hole"]:
                    self.assertNotIn(f'"{hole}"', json.dumps(m["round"]))
        await host.send(t="end")
        await guest.wait(lambda c: any(m["t"] == "event" and m.get("type") == "shoe" for m in c.msgs))
        self.assertEqual(guest.state["room"]["status"], "over")
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])


    async def test_bridge_with_robots_over_the_wire(self):
        host = await self.client()
        await host.send(t="create", game="bridge", name="Host", settings={"turn_seconds": 0})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        everyone = [host, guest]
        await host.wait(lambda c: c.state["room"]["seats"][0] == guest.joined["pid"])  # North: partners
        self.assertEqual(host.state["room"]["seats"][2], host.joined["pid"])  # South
        await host.send(t="start")
        await host.wait(lambda c: c.state.get("match") is not None)
        moves = 0
        for _ in range(400):
            if moves >= 12 or host.state["match"]["phase"] not in ("auction", "play"):
                break
            acted = False
            for c in everyone:
                legal = c.state.get("legal")
                if not legal:
                    continue
                hint = c.state.get("hint") or {}
                if legal["kind"] == "call":
                    await c.send(t="call", call=hint.get("call", "P"), seq=legal["seq"], round=legal["round"])
                else:
                    await c.send(t="play", card=hint.get("card", legal["cards"][0]), seq=legal["seq"],
                                 round=legal["round"])
                moves += 1
                acted = True
                await c.wait(lambda cc, s=legal["seq"]: not cc.state.get("legal") or cc.state["legal"]["seq"] != s)
                break
            if not acted:
                await asyncio.sleep(0.3)
        self.assertGreater(moves, 0)
        for c in everyone:
            mine = c.joined["pid"]
            for m in c.msgs:
                if m["t"] != "state" or not m.get("match") or m["match"]["phase"] not in ("auction", "play"):
                    continue
                d = m["match"]["deal"]
                for i, h in enumerate(d["hands"]):
                    if m["match"]["seats"][i]["id"] != mine and not (d["dummy_shown"] and i == d["dummy"]):
                        self.assertIsNone(h["cards"])
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])


    async def test_mafia_night_over_the_wire_without_leaks(self):
        host = await self.client()
        await host.send(t="create", game="mafia", name="Host", settings={"night_seconds": 15})
        await host.wait(lambda c: c.joined and c.state)
        everyone = [host]
        for i in range(5):
            c = await self.client()
            await c.send(t="join", room=host.joined["room"], name=f"Guest{i}")
            await c.wait(lambda c: c.joined and c.state)
            everyone.append(c)
        await host.wait(lambda c: len(c.state["players"]) == 6)
        await host.send(t="start")
        for c in everyone:
            await c.wait(lambda cc: (cc.state.get("legal") or {}).get("kind") == "ready")
            await c.send(t="ready", value=True, round=c.state["legal"]["round"])
        for c in everyone:
            await c.wait(lambda cc: (cc.state.get("legal") or {}).get("kind") == "act")
        mafia = [c for c in everyone if c.state["match"]["me"]["role"] == "mafia"]
        self.assertEqual(len(mafia), 1)
        await mafia[0].send(t="chat", text="nobody suspects a thing")
        await mafia[0].wait(lambda cc: any(e.get("ch") == "mafia" for e in cc.state["log"]))
        for c in everyone:
            legal = c.state["legal"]
            await c.send(t="act", target=legal["targets"][0], round=legal["round"])
        await host.wait(lambda c: c.state["match"]["phase"] == "dawn", timeout=8)
        await asyncio.sleep(0.2)
        for c in everyone:
            mine = c.joined["pid"]
            for m in c.msgs:
                if m["t"] != "state" or not m.get("match"):
                    continue
                mv = m["match"]
                me = mv.get("me") or {}
                for row in mv["players"]:
                    if row["role"] is None or row["id"] == mine or not row["alive"] or mv["sees_all"]:
                        continue
                    self.assertEqual((me.get("role"), row["role"]), ("mafia", "mafia"), "only Mafia see each other")
                for e in m["log"]:
                    if e.get("ch") == "mafia":
                        self.assertTrue(me.get("role") == "mafia" or mv["sees_all"])
                self.assertNotIn("fairness", mv)
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])


    async def test_inkling_over_the_wire(self):
        host = await self.client()
        await host.send(t="create", game="inkling", name="Host", settings={"draw_seconds": 60})
        await host.wait(lambda c: c.joined and c.state)
        everyone = [host]
        for i in range(2):
            c = await self.client()
            await c.send(t="join", room=host.joined["room"], name=f"Guest{i}")
            await c.wait(lambda c: c.joined and c.state)
            everyone.append(c)
        await host.wait(lambda c: len(c.state["players"]) == 3)
        await host.send(t="start")
        await host.wait(lambda c: (c.state.get("legal") or {}).get("kind") == "pick")
        legal = host.state["legal"]
        word = legal["options"][0]["word"]
        await host.send(t="pick", index=0, round=legal["round"])
        await host.wait(lambda c: (c.state.get("legal") or {}).get("kind") == "draw")
        turn = host.state["legal"]["turn"]
        await host.send(t="draw", turn=turn, ops=[[0, 1, 2, 100, 100, 120, 130]])
        await host.send(t="draw", turn=turn, ops=[[1, 140, 150]])
        a, b = everyone[1], everyone[2]
        for c in (a, b):
            await c.wait(lambda cc: sum(1 for m in cc.msgs if m["t"] == "event" and m.get("type") == "ink") == 2)
        self.assertFalse(any(m.get("type") == "ink" for m in host.msgs), "the artist doesn't get an echo")
        await b.send(t="sketch")
        await b.wait(lambda cc: any(m.get("type") == "sketch" for m in cc.msgs))
        self.assertEqual(next(m for m in b.msgs if m.get("type") == "sketch")["ops"],
                         [[0, 1, 2, 100, 100, 120, 130], [1, 140, 150]])
        await asyncio.sleep(0.1)
        self.assertFalse(any(m.get("type") == "sketch" for m in a.msgs), "syncs go only to who asked")
        await a.send(t="chat", text=word)
        await a.wait(lambda cc: cc.state["match"]["word"] == word)
        await b.wait(lambda cc: cc.state["match"]["solved"] == 1)
        # b hasn't solved it: nothing b received may contain the word
        pattern = re.compile(rf"\b{re.escape(word.lower())}\b")
        for m in b.msgs:
            self.assertIsNone(pattern.search(json.dumps(m).lower()), word)
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])


    async def test_getaway_choices_stay_secret_over_the_wire(self):
        host = await self.client()
        await host.send(t="create", game="getaway", name="Host", settings={"choose_seconds": 30})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        await host.wait(lambda c: len(c.state["players"]) == 2)
        await host.send(t="start")
        await host.wait(lambda c: (c.state.get("legal") or {}).get("kind") == "choose")
        rnd = host.state["legal"]["round"]
        await host.send(t="pick", choice="grab", round=rnd)
        await host.wait(lambda c: c.state["match"].get("mine") == "grab")
        await guest.wait(lambda c: any(p["ready"] for p in c.state["match"]["players"]))
        for m in guest.msgs:
            if m["t"] == "state" and m.get("match") and m["match"]["phase"] == "choose":
                self.assertNotIn("grab", json.dumps(m["match"]["players"]))
                self.assertNotIn("mine", m["match"])
                self.assertNotIn("alarm", m["match"])
        await guest.send(t="pick", choice="sneak", round=rnd)
        await guest.wait(lambda c: c.state["match"]["phase"] == "reveal", timeout=5)
        self.assertEqual(guest.state["match"]["last"]["picks"][host.joined["pid"]], "grab")
        self.assertTrue(all(not c.errors() for c in (host, guest)), [c.errors() for c in (host, guest)])


    async def test_tycoon_sealed_bids_and_private_offers(self):
        host = await self.client()
        await host.send(t="create", game="tycoon", name="Host", settings={"turn_seconds": 0, "rules": 1})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        third = await self.client()
        await third.send(t="join", room=host.joined["room"], name="Third")
        await third.wait(lambda c: c.joined and c.state)
        await host.wait(lambda c: len(c.state["players"]) == 3)
        await host.send(t="start")
        everyone = (host, guest, third)
        lander = None
        for _ in range(60):
            await asyncio.sleep(0.05)
            for c in everyone:
                legal = (c.state or {}).get("legal") or {}
                if legal.get("kind") != "turn":
                    continue
                ph = legal["phase"]
                if ph == "buy":
                    lander = c
                    break
                await c.send(t="roll" if ph == "roll" or legal.get("again") else ("endturn" if ph == "manage" else "bankrupt"))
                await c.wait(lambda cc, s=legal["seq"]: (cc.state.get("legal") or {}).get("seq") != s, timeout=3)
            if lander:
                break
        self.assertIsNotNone(lander)
        await lander.send(t="decline", mode="blind")
        bidder = next(c for c in everyone if c is not lander)
        await bidder.wait(lambda c: (c.state.get("legal") or {}).get("kind") == "bid")
        await bidder.send(t="bid", amount=137)
        await bidder.wait(lambda c: c.state["match"]["auction"] and c.state["match"]["auction"].get("mine") == 137)
        await lander.wait(lambda c: bidder.joined["pid"] in c.state["match"]["auction"]["submitted"])
        for m in lander.msgs:
            if m["t"] == "state" and m.get("match") and m["match"].get("auction"):
                self.assertNotIn("137", json.dumps(m["match"]["auction"]))
        other = next(c for c in everyone if c not in (lander, bidder))
        await bidder.send(t="offer", to=other.joined["pid"], give={"cash": 5}, get={})
        await other.wait(lambda c: len(c.state["match"]["trades"]) == 1)
        await asyncio.sleep(0.1)
        self.assertEqual(lander.state["match"]["trades"], [])
        self.assertTrue(any(m["t"] == "event" and m.get("type") == "offer" for m in other.msgs))
        self.assertFalse(any(m["t"] == "event" and m.get("type") == "offer" for m in lander.msgs))
        self.assertTrue(all(not c.errors() for c in everyone), [c.errors() for c in everyone])


    async def test_sovereign_over_the_wire_keeps_plans_secret(self):
        host = await self.client()
        await host.send(t="create", game="sovereign", name="Host", settings={"ai": 1, "turn_seconds": 0, "rounds": 8})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        await guest.send(t="house", house="nocturne")
        await guest.send(t="rules")
        await guest.wait(lambda c: any(m["t"] == "event" and m.get("type") == "rules" for m in c.msgs))
        self.assertFalse(any(m["t"] == "event" and m.get("type") == "rules" for m in host.msgs))
        await host.send(t="start")
        await host.wait(lambda c: c.state["match"] and c.state.get("legal"))
        await guest.wait(lambda c: c.state["match"] and c.state.get("legal"))
        gm = guest.state["match"]
        me = gm["me"]
        self.assertEqual(gm["houses"][me]["house"], "nocturne")
        home = next(w[0] for w in gm["worlds"] if w[5] == me)
        self.assertEqual({w[6] for w in host.state["match"]["worlds"] if w[5] == me}, {-1})
        # the guest locks in: the host learns that much and nothing more
        await guest.send(t="lock", plan=[{"c": "harvest", "worlds": [home]}, {"c": "raise", "builds": [[home, "bastion"]]}], round=gm["round"])
        await host.wait(lambda c: c.state["match"]["houses"][me]["locked"])
        self.assertNotIn("bastion", json.dumps(host.state["match"]))
        await host.send(t="lock", plan=[], round=gm["round"])
        for c in (host, guest):
            await c.wait(lambda c: c.state["match"]["phase"] == "reveal", timeout=6)
            self.assertIn([me, home, "bastion"], c.state["match"]["report"]["raise"])  # who moves first is random
        for c in (host, guest):
            await c.send(t="seen", round=c.state["match"]["round"])
        await host.wait(lambda c: c.state["match"]["phase"] == "plan" and c.state["match"]["round_no"] == 2, timeout=5)
        self.assertTrue(all(not c.errors() for c in (host, guest)), [c.errors() for c in (host, guest)])

    async def test_a_race_over_the_wire(self):
        from games.karts import room as kr
        kr_grid, kr.GRID_SECONDS = kr.GRID_SECONDS, 0.4
        self.addCleanup(setattr, kr, "GRID_SECONDS", kr_grid)
        host = await self.client()
        await host.send(t="create", game="karts", name="Host", settings={"mode": 0, "track": 1, "robots": 3, "heats": 1, "laps": 1})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        await guest.ws.send("~0:0,0,0,0,0,0,0,0,0,0")  # nothing on: ignored
        await host.send(t="start")
        for c in (host, guest):
            await c.wait(lambda c: c.state["match"] and c.state["match"]["phase"] == "load")
            await c.send(t="loaded", heat=1)
            await c.send(t="clock", c=5)
            await c.wait(lambda c: any(m.get("type") == "clock" for m in c.msgs))
        await host.wait(lambda c: c.state["match"]["phase"] == "race")
        karts = host.state["match"]["karts"]
        gk = next(k["k"] for k in karts if k["pid"] == guest.joined["pid"])
        self.assertEqual(sum(k["owner"] == host.joined["pid"] for k in karts), 2)
        # where the guest is reaches everyone; where the guest says somebody else is reaches nobody
        packet = f"{gk}:100,200,-300,0,0,1500,0,0,40,0"
        await guest.ws.send("~" + packet)
        await host.wait(lambda c: ("~" + packet) in c.fast)
        await guest.ws.send(f"~{(gk + 1) % 3}:1,1,1,0,0,0,0,0,0,0")
        for junk in ("~", "~~~", "~" + "x" * 3000, "~{}", "~\u0000", "~\U0001f3ce"):
            await guest.ws.send(junk)
        # a flood is thinned out, not punished
        for i in range(300):
            await guest.ws.send(f"~{gk}:{i},0,0,0,0,0,0,0,0,0")
        await asyncio.sleep(0.4)
        self.assertLess(len(host.fast), 12)
        self.assertTrue(all(p.startswith((f"~{gk}:", "~0:", "~1:", "~2:")) and p.count(":") == 1 for p in host.fast))
        await asyncio.sleep(1.3)
        await guest.send(t="go", heat=1, ev=[["g", gk, 1, 1.6]])
        await host.wait(lambda c: any(m.get("type") == "karts" and m["ev"][0][:3] == ["g", gk, 1] for m in c.msgs))
        self.assertFalse(host.errors() + guest.errors())
        await guest.close()

        async def awake():
            while True:
                await host.ws.send("~")
                await asyncio.sleep(0.5)
        beat = asyncio.create_task(awake())
        self.addCleanup(beat.cancel)
        await host.wait(lambda c: any(e[0] == "o" and set(e[1]) == {host.joined["pid"]} for m in c.msgs if m.get("type") == "karts" for e in m["ev"]), timeout=8)

    async def test_a_war_over_the_wire_keeps_missions_and_cards_secret(self):
        from games.marshal import room as mr
        pace, mr.PACE = mr.PACE, {k: 0.02 for k in mr.PACE}  # robots in a hurry
        self.addCleanup(setattr, mr, "PACE", pace)
        host = await self.client()
        await host.send(t="create", game="marshal", name="Host", settings={"goal": 1, "setup": 2, "robots": 2, "turn_seconds": 0, "defence": True})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        await guest.send(t="colour", colour=3)
        await host.wait(lambda c: guest.joined["pid"] in c.state["room"]["colours"])
        both = {c.joined["pid"]: c for c in (host, guest)}
        await host.send(t="start")
        await asyncio.gather(*(c.wait(lambda c: c.state["match"]) for c in both.values()))
        self.assertEqual(host.state["room"]["colours"][guest.joined["pid"]], 3)
        turns = 0
        while turns < 2:  # each of us plays one turn; the robots play theirs
            await host.wait(lambda c: c.state["match"]["turn"] in both and c.state["match"]["phase"] == "reinforce", timeout=20)
            pid = host.state["match"]["turn"]
            c = both[pid]
            await c.wait(lambda c: (c.state.get("legal") or {}).get("kind") == "reinforce")
            m = c.state["match"]
            home = next(r for r, (o, _) in m["map"].items() if o == pid)
            await c.send(t="deploy", puts={home: c.state["legal"]["n"]}, seq=m["seq"], round=m["round"])
            await c.wait(lambda c: c.state["match"]["phase"] != "reinforce")
            m = c.state["match"]
            await c.send(t="endturn", seq=m["seq"], round=m["round"])
            await host.wait(lambda c, k=m["round"]: c.state["match"]["round"] > k)
            turns += 1
        for c in both.values():
            for m in c.msgs:
                if m["t"] == "state" and m.get("match"):
                    self.assertNotIn("missions", m["match"])
                    self.assertIn(m["match"]["mission"]["kind"], ("hunt", "wide", "hold"))
                    self.assertTrue(all(isinstance(p["cards"], int) for p in m["match"]["players"]))
        self.assertFalse(host.errors() + guest.errors())


    async def test_colossus_over_the_wire_keeps_cards_and_ambitions_secret(self):
        from games.colossus import room as cr
        pace, cr.PACE = cr.PACE, {k: 0.02 for k in cr.PACE}  # robots in a hurry
        self.addCleanup(setattr, cr, "PACE", pace)
        host = await self.client()
        await host.send(t="create", game="colossus", name="Host", settings={"robots": 2, "turn_seconds": 0})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        await guest.send(t="people", people="wind")
        await host.wait(lambda c: guest.joined["pid"] in c.state["room"]["picks"])
        both = {c.joined["pid"]: c for c in (host, guest)}
        await host.send(t="start")
        await asyncio.gather(*(c.wait(lambda c: c.state["match"]) for c in both.values()))
        self.assertEqual(next(p["people"] for p in host.state["match"]["players"] if p["id"] == guest.joined["pid"]), "wind")
        for _ in range(6):  # three turns each; the robots play theirs
            await host.wait(lambda c: c.state["match"]["turn"] in both and c.state["match"]["phase"] == "pick", timeout=20)
            m = host.state["match"]
            mine, other = both[m["turn"]], next(c for p, c in both.items() if p != m["turn"])
            await mine.wait(lambda c, k=m["seq"]: c.state["match"]["seq"] >= k and (c.state.get("legal") or {}).get("kind") == "pick")
            self.assertIsNone(other.state.get("legal"))
            col = mine.state["legal"]["cols"][0]
            was = len(other.errors())
            await other.send(t="rest", col=col, seq=m["seq"], round=m["round"])  # not their turn
            await other.wait(lambda c, k=was: len(c.errors()) > k)
            await mine.send(t="rest", col=col, seq=m["seq"], round=m["round"])
            await host.wait(lambda c, k=m["round"]: c.state["match"]["round"] > k)
        # leaving in the middle of your own turn hands it to a robot at once
        while True:
            await host.wait(lambda c: c.state["match"]["turn"] in both and c.state["match"]["phase"] == "pick", timeout=20)
            m = host.state["match"]
            if m["turn"] == guest.joined["pid"]:
                break
            await host.send(t="rest", col=host.state["legal"]["cols"][0], seq=m["seq"], round=m["round"])
            await host.wait(lambda c, k=m["round"]: c.state["match"]["round"] > k)
        k = m["round"]
        await guest.send(t="leave")
        await host.wait(lambda c: c.state["match"]["round"] > k, timeout=20)
        for c in both.values():
            states = [m for m in c.msgs if m["t"] == "state" and m.get("match")]
            self.assertGreater(len(states), 10)
            for s in states:
                m = s["match"]
                self.assertFalse({"discard", "encounters", "ambitions"} & set(m))
                self.assertTrue(isinstance(m["deck"], int) and isinstance(m["blueprints"], int))
                for p in m["players"]:
                    self.assertIsInstance(p["cards"], int)
                    self.assertNotIn("hand", p)
                    self.assertEqual("ambitions" in p, p["id"] == s["me"], "an ambition got out")

    async def test_soot_over_the_wire_keeps_hands_and_the_deck_secret(self):
        from games.soot import room as sr
        pace, sr.PACE = sr.PACE, {k: 0.01 for k in sr.PACE}  # robots in a hurry
        self.addCleanup(setattr, sr, "PACE", pace)
        host = await self.client()
        await host.send(t="create", game="soot", name="Host", settings={"robots": 1, "turn_seconds": 0})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        await guest.send(t="house", house="pell")
        await host.wait(lambda c: guest.joined["pid"] in c.state["room"]["picks"])
        both = {c.joined["pid"]: c for c in (host, guest)}
        await host.send(t="start")
        await asyncio.gather(*(c.wait(lambda c: c.state["match"]) for c in both.values()))
        self.assertEqual(next(p["house"] for p in host.state["match"]["players"] if p["id"] == guest.joined["pid"]), "pell")

        async def turn():
            await host.wait(lambda c: c.state["match"]["turn"] in both, timeout=20)
            m = host.state["match"]
            mine, other = both[m["turn"]], next(c for p, c in both.items() if p != m["turn"])
            await mine.wait(lambda c, k=m["seq"]: c.state["match"]["seq"] >= k and c.state.get("legal"))
            return m, mine, other

        async def act(c, **msg):
            now = c.state["match"]
            await c.send(seq=now["seq"], round=now["round"], **msg)
            await c.wait(lambda c, k=now["seq"]: c.state["match"]["seq"] > k)
        for _ in range(6):
            m, mine, other = await turn()
            self.assertIsNone(other.state.get("legal"))
            was = len(other.errors())
            await other.send(t="rest", card=other.state["match"]["hand"][0], seq=m["seq"], round=m["round"])  # not their turn
            await other.wait(lambda c, k=was: len(c.errors()) > k)
            hand = list(mine.state["match"]["hand"])
            now = mine.state["match"]
            await mine.send(t="ask", key="k", works=["c"], seq=now["seq"], round=now["round"])  # a price, for their eyes only
            await mine.wait(lambda c: any(e["t"] == "event" and e.get("type") == "bill" or e.get("type") == "bill" for e in c.msgs))
            self.assertNotIn('"bill"', json.dumps(other.msgs[-3:]).replace('"bill":', ""))
            await act(mine, t="rest", card=hand[0])
            self.assertEqual(mine.state["legal"]["undo"], 1)
            await act(mine, t="undo")
            self.assertEqual(mine.state["match"]["hand"], hand)
            while mine.state["legal"]["left"]:
                await act(mine, t="rest", card=mine.state["match"]["hand"][0])
            await act(mine, t="done")
        # leaving in the middle of your own turn hands it to a robot at once
        while True:
            m, mine, other = await turn()
            if mine is guest:
                break
            while mine.state["legal"]["left"]:
                await act(mine, t="rest", card=mine.state["match"]["hand"][0])
            await act(mine, t="done")
        await guest.send(t="leave")
        await host.wait(lambda c, k=m["seq"]: c.state["match"]["seq"] > k + 1, timeout=20)
        for c in both.values():
            states = [m for m in c.msgs if m["t"] == "state" and m.get("match")]
            self.assertGreater(len(states), 10)
            for s in states:
                self.assertIsInstance(s["match"]["deck"], int)
                self.assertNotIn("discard", s["match"])
                self.assertTrue(all("hand" not in p for p in s["match"]["players"]))

    async def test_cairn_over_the_wire_keeps_hands_and_decks_secret(self):
        from games.cairn import room as fr
        pace, fr.PACE = fr.PACE, {k: 0.01 for k in fr.PACE}  # robots in a hurry
        self.addCleanup(setattr, fr, "PACE", pace)
        host = await self.client()
        await host.send(t="create", game="cairn", name="Host", settings={"robots": 1, "turn_seconds": 0})
        await host.wait(lambda c: c.joined and c.state)
        guest = await self.client()
        await guest.send(t="join", room=host.joined["room"], name="Guest")
        await guest.wait(lambda c: c.joined and c.state)
        await guest.send(t="banner", banner="finch")
        await host.wait(lambda c: guest.joined["pid"] in c.state["room"]["picks"])
        both = {c.joined["pid"]: c for c in (host, guest)}
        await host.send(t="start")
        await asyncio.gather(*(c.wait(lambda c: c.state["match"]) for c in both.values()))
        self.assertEqual(next(p["banner"] for p in host.state["match"]["players"] if p["id"] == guest.joined["pid"]), "finch")

        async def turn():
            await host.wait(lambda c: c.state["match"]["turn"] in both, timeout=20)
            m = host.state["match"]
            mine, other = both[m["turn"]], next(c for p, c in both.items() if p != m["turn"])
            await mine.wait(lambda c, k=m["seq"]: c.state["match"]["seq"] >= k and c.state.get("legal"))
            return m, mine, other
        for _ in range(6):
            m, mine, other = await turn()
            self.assertIsNone(other.state.get("legal"))
            was = len(other.errors())
            await other.send(t="finish", seq=m["seq"], round=m["round"])  # not their turn
            await other.wait(lambda c, k=was: len(c.errors()) > k)
            l = mine.state["legal"]
            card = next((c for c in ("purse", "chain") if l.get("play", {}).get(c) is True), None)
            if card:  # play a quick card and take it back again
                await mine.send(t="play", card=card, seq=m["seq"], round=m["round"])
                await mine.wait(lambda c, k=m["seq"]: c.state["match"]["seq"] > k)
                now = mine.state["match"]
                self.assertEqual(mine.state["legal"]["undo"], 1)
                await mine.send(t="undo", seq=now["seq"], round=now["round"])
                await mine.wait(lambda c, k=now["seq"]: c.state["match"]["seq"] > k)
                self.assertEqual(mine.state["match"]["hand"], m["hand"] if mine is host else mine.state["match"]["hand"])
            now = mine.state["match"]
            await mine.send(t="finish", seq=now["seq"], round=now["round"])
            await host.wait(lambda c, k=m["round"]: c.state["match"]["round"] > k)
        # leaving in the middle of your own turn hands it to a robot at once
        while True:
            m, mine, other = await turn()
            if mine is guest:
                break
            await mine.send(t="finish", seq=m["seq"], round=m["round"])
            await host.wait(lambda c, k=m["round"]: c.state["match"]["round"] > k)
        await guest.send(t="leave")
        await host.wait(lambda c, k=m["seq"]: c.state["match"]["seq"] > k + 1, timeout=20)
        for c in both.values():
            states = [m for m in c.msgs if m["t"] == "state" and m.get("match")]
            self.assertGreater(len(states), 10)
            for s in states:
                text = json.dumps(s)
                self.assertFalse(any(k in text for k in ("gear_deck", "relic_deck", "crew_deck", "ledge_deck", "gorge_deck", "warden_deck")))
                for p in s["match"]["players"]:
                    self.assertFalse({"hand", "pile"} & set(p))
                    self.assertTrue(isinstance(p["cards"], int) and isinstance(p["deck"], int))

if __name__ == "__main__":
    unittest.main()
