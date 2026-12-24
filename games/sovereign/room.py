"""A Sovereign table.

``PhaseRoom`` supplies the clock: ``plan`` lasts until everyone has locked in
(or time runs out), ``reveal`` until every browser has finished acting the
round out. This class adds:

* the lobby, where each player picks a House;
* AI Houses, which think one at a time during the planning phase so a small
  server never has to do it all at once;
* handing a House to the AI when its player leaves, and back to anyone who
  wants to take it over;
* a freeze while nobody is around, and save files.

The server never draws, animates or previews anything. It stores plans, plays
a round out in a few milliseconds and sends a few kilobytes; the browsers do
the rest.
"""
from __future__ import annotations

import re

from felt.match_room import MatchPlayer
from felt.phase_room import PhaseRoom
from felt.room import GameError, as_int

from .engine import Game, SovError
from .rules import HOUSE_IDS, HOUSES, LENGTHS, client_rules
from .saves import MAX_ENCODED, MAX_PARTS, PART_CHARS, check_save, decode_upload, filename, make_save, resume_game

RULES = client_rules()
AI_NAMES = ("Oberon", "Isolde", "Caspian", "Rhea", "Lucan", "Mirelle")
REVEAL_MAX = 30.0  # the longest the table waits for a slow browser to finish the show
THINK_FIRST, THINK_NEXT = 0.8, 0.35  # AI Houses lock in one by one, not all at once

DEFAULT_SETTINGS = {"rounds": 12, "ai": 2, "ai_level": 1, "turn_seconds": 120}
_SCHEMA = {
    "rounds": (min(LENGTHS), max(LENGTHS), "Game length"),
    "ai": (0, 5, "AI Houses"),
    "ai_level": (0, 2, "AI level"),
    "turn_seconds": (0, 900, "Planning time"),
}

Player = MatchPlayer
_UPLOAD_ID = re.compile(r"[a-z0-9]{1,16}")
_B64 = re.compile(r"[A-Za-z0-9+/=]*")


class Room(PhaseRoom):
    GAME = "sovereign"
    TITLE = "Sovereign"
    MAX_PLAYERS = 6
    MIN_PLAYERS = 1
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (SovError,)
    LEFT_TEXT = "{name} left. An AI leads their House now"
    QUICK = {"plan": 0.6, "reveal": 0.1}
    PRESENCE_GRACE = 45.0
    IDLE_TTL = 3 * 86400  # a paused game survives a few days with nobody connected (while the server stays up)

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        if settings["rounds"] not in LENGTHS:
            raise GameError("Pick one of the offered game lengths")
        if 0 < settings["turn_seconds"] < 20:
            raise GameError("Planning time must be at least 20 seconds (or 0 for no limit)")

    def setup(self) -> None:
        super().setup()
        self.picks: dict[str, str] = {}
        self.idle = False
        self.saved: dict | None = None  # an uploaded save waiting to be resumed: {"doc", "info"}
        self.claims: dict[int, str] = {}  # seat in the save -> room player taking it
        self.last_saved: int | None = None
        self.resumed_from: int | None = None
        self._upload: dict | None = None

    # ------------------------------------------------------------ the clock

    def phase_seconds(self, phase: str) -> float:
        if phase == "reveal":
            return REVEAL_MAX
        return float(self.settings["turn_seconds"]) or 7 * 86400.0

    def resolve_phase(self, m) -> None:
        m.resolve(self.rng)

    def _someone_here(self) -> bool:
        now = self.clock()
        return any(self.match.is_playing(p.id) and (p.connected or (
            p.disconnected_at is not None and now - p.disconnected_at < self.PRESENCE_GRACE)) for p in self.players.values())

    def _sync_timers(self) -> None:
        self.idle = False
        if self.live and not self.paused and not self._someone_here():
            # nobody who plays is around: freeze the clock, exactly like a pause
            self.idle = self.paused = True
            try:
                super()._sync_timers()
            finally:
                self.paused = False
            self._clear_timer("think")
            return
        super()._sync_timers()
        if self.live and not self.paused and self.match.phase == "plan" and "think" not in self._timers \
                and self.match.thinkers():
            self._set_timer("think", THINK_FIRST, self._think)

    def _think(self) -> None:
        m = self.match
        if not self.live or self.paused or self.idle or m.phase != "plan":
            return
        m.think(self.rng)
        if m.thinkers():
            self._set_timer("think", THINK_NEXT, self._think)
        self._after_change()
        self._changed()

    def _finish(self) -> None:
        self._clear_timer("think")
        super()._finish()

    def _drain(self) -> None:  # the engine writes whole sentences, names included
        if self.match:
            for e in self.match.log:
                self._log(e["text"], kind=e["kind"])
            self.match.log.clear()

    # ------------------------------------------------------------ the match

    def new_match(self, players):
        self._phase_key = None
        if self.saved:
            return self._resume(players)
        self.resumed_from = self.last_saved = None
        s = self.settings
        n_ai = min(s["ai"], self.MAX_PLAYERS - len(players))
        if len(players) + n_ai < 2:
            raise GameError("Add at least one AI House in the settings, or wait for a friend")
        free = [h for h in HOUSE_IDS if h not in self.picks.values()]
        self.rng.shuffle(free)
        entrants = [{"pid": p.id, "name": p.name, "house": self.picks.get(p.id) or free.pop(), "ai": False} for p in players]
        names = list(AI_NAMES)
        self.rng.shuffle(names)
        entrants += [{"pid": f"ai{k}", "name": names[k], "house": free.pop(), "ai": True, "level": s["ai_level"]}
                     for k in range(n_ai)]
        self.rng.shuffle(entrants)
        try:
            return Game.start(entrants, rng=self.rng, rounds=s["rounds"])
        except SovError as e:
            raise GameError(str(e)) from None

    def _resume(self, players):
        names = {p.id: p.name for p in players}
        claims = {seat: pid for seat, pid in self.claims.items() if pid in names}
        if not claims:
            raise GameError("Someone has to claim a House in the saved game first")
        g = resume_game(self.saved["doc"], claims, names)
        self.settings.update(rounds=g.rounds, ai=sum(1 for h in g.houses if h["ai"]))
        self.resumed_from, self.last_saved = g.round_no, None
        self.saved, self.claims = None, {}
        return g

    def participants(self, seated: list) -> list:
        return [p for p in seated if self.match.has_player(p.id)]

    def started_text(self) -> str:
        m = self.match
        if self.resumed_from:
            return f"resumed from a save at round {self.resumed_from}"
        return f"{len(m.houses)} Houses · {m.rounds} rounds"

    def match_winners(self, m) -> list:
        return [m.houses[s]["pid"] for s in (m.winners if m else []) if not m.houses[s]["ai"]]

    def win_text(self, winners: list) -> str | None:
        return None  # the engine announces the Sovereign itself

    def match_player_view(self, p, playing: bool) -> dict:
        return {"house": self.picks.get(p.id)}

    def on_leave(self, p, kicked: bool) -> bool:
        self.picks.pop(p.id, None)
        self.claims = {s: q for s, q in self.claims.items() if q != p.id}
        return super().on_leave(p, kicked)

    def room_view(self) -> dict:
        out = super().room_view()
        out.update(picks=dict(self.picks), idle=self.idle, last_saved=self.last_saved,
                   save={**self.saved["info"], "claims": {str(s): p for s, p in self.claims.items()}} if self.saved else None)
        return out

    def waiting_reason(self) -> str | None:
        return "Frozen until a player comes back" if self.idle and self.live else super().waiting_reason()

    def settings_changed(self, old: dict, new: dict) -> None:
        if new["turn_seconds"] != old["turn_seconds"]:
            self._log(f"Planning time: {new['turn_seconds']}s" if new["turn_seconds"] else "Planning time: no limit", kind="system")
            self._phase_key = None
            self._sync_timers()

    # ------------------------------------------------------------ persistence

    def dump(self) -> dict:
        return {**super().dump(), "picks": self.picks, "saved": self.saved, "last_saved": self.last_saved,
                "claims": {str(s): p for s, p in self.claims.items()}, "resumed_from": self.resumed_from}

    def load(self, data: dict) -> None:
        try:
            super().load(data)
        except (SovError, KeyError, TypeError):
            # a game from an older Sovereign can't go on: keep the room and its people
            self.match = None
            self.game_no = data.get("game_no", 0)
            if self.status in ("playing", "over"):
                self.status = "lobby"
                self._log("Sovereign was rebuilt, so the game in progress was reset. Start a new one!", kind="system")
        for k in ("rounds", "ai", "ai_level", "turn_seconds"):  # settings from an older Sovereign may not fit
            lo, hi, _ = _SCHEMA[k]
            if not lo <= self.settings.get(k, -1) <= hi or (k == "rounds" and self.settings[k] not in LENGTHS):
                self.settings[k] = DEFAULT_SETTINGS[k]
        self.settings = {k: self.settings[k] for k in DEFAULT_SETTINGS}
        self.picks = {p: h for p, h in (data.get("picks") or {}).items() if h in HOUSES}
        saved = data.get("saved")
        self.saved = saved if isinstance(saved, dict) and "houses" in (saved.get("info") or {}) else None
        self.claims = {int(s): p for s, p in (data.get("claims") or {}).items()} if self.saved else {}
        self.last_saved = data.get("last_saved")
        self.resumed_from = data.get("resumed_from")

    # ------------------------------------------------------------ lobby

    def cmd_rules(self, pid, msg):
        self._emit({"type": "rules", "rules": RULES, "to": [pid]})

    def cmd_house(self, pid, msg):
        if self.status == "playing":
            raise GameError("Pick your House before the game starts")
        house = msg.get("house")
        if house is None:
            self.picks.pop(pid, None)
        elif not isinstance(house, str) or house not in HOUSES:
            raise GameError("Unknown House")
        elif any(h == house and p != pid for p, h in self.picks.items()):
            raise GameError(f"House {HOUSES[house]['name']} is taken")
        else:
            self.picks[pid] = house
        self._changed()

    # ------------------------------------------------------------ playing

    def cmd_lock(self, pid, msg):
        self.phase_move(pid, msg, lambda m: m.lock(pid, msg.get("plan")))

    def cmd_unlock(self, pid, msg):
        self.phase_move(pid, msg, lambda m: m.unlock(pid))

    def cmd_offer(self, pid, msg):
        self.phase_move(pid, msg, lambda m: m.offer(pid, msg.get("to"), msg.get("give"), msg.get("get")))

    def cmd_answer(self, pid, msg):
        self.phase_move(pid, msg, lambda m: m.answer(pid, msg.get("id"), msg.get("yes") is True))

    def cmd_bank(self, pid, msg):
        self.phase_move(pid, msg, lambda m: m.bank(pid, msg.get("give"), msg.get("get")))

    def cmd_seen(self, pid, msg):
        """This browser has finished acting the round out."""
        if self.live and self.match.phase == "reveal" and msg.get("round") == self.match.round:
            self.match.ack(pid)
            self._after_change()

    def cmd_takeover(self, pid, msg):
        p = self._player(pid)

        def go(m):
            m.take_over(msg.get("seat"), pid, p.name)
            self._log(f"{p.name} takes command of House {HOUSES[m.houses[msg['seat']]['house']]['name']}", kind="join", pid=pid)
        self.phase_move(pid, {}, go)

    # ------------------------------------------------------------ save & load

    def cmd_save(self, pid, msg):
        self._require_host(pid)
        if not self.live:
            raise GameError("There's no game running to save")
        try:
            doc = make_save(self.code, self.match)
        except SovError as e:
            raise GameError(str(e)) from None
        self.last_saved = doc["game"]["round_no"]
        self._emit({"type": "save", "file": doc, "name": filename(doc), "to": [pid]})
        self._log(f"💾 {self._name(pid)} saved the game (round {self.last_saved})", kind="system")
        self._changed()

    def cmd_loadpart(self, pid, msg):
        """One piece of an uploaded save (the server takes at most 8 KB per message)."""
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("End the current game before loading a save")
        uid, data = msg.get("id"), msg.get("data")
        of, n = as_int(msg.get("of"), "Part count"), as_int(msg.get("n"), "Part")
        if not (isinstance(uid, str) and _UPLOAD_ID.fullmatch(uid) and isinstance(data, str) and len(data) <= PART_CHARS
                and _B64.fullmatch(data)):
            raise GameError("The upload got scrambled. Try again")
        if not (1 <= of <= MAX_PARTS and 0 <= n < of):
            raise GameError("That file is too big to be a Sovereign save")
        up = self._upload
        if not up or (up["id"], up["of"], up["pid"]) != (uid, of, pid):
            up = self._upload = {"id": uid, "of": of, "pid": pid, "gz": bool(msg.get("gz")), "parts": {}}
        up["parts"][n] = data
        if sum(map(len, up["parts"].values())) > MAX_ENCODED:
            self._upload = None
            raise GameError("That file is too big to be a Sovereign save")
        if len(up["parts"]) < of:
            return
        self._upload = None
        try:
            doc = decode_upload([up["parts"][k] for k in range(of)], up["gz"])
            info = check_save(doc)
        except SovError as e:
            raise GameError(str(e)) from None
        self.saved, self.claims = {"doc": doc, "info": info}, {}
        for h in info["houses"]:  # friends usually come back under the same names
            p = next((q for q in self.players.values() if q.name.lower() == h["name"].lower()
                      and q.id not in self.claims.values()), None)
            if p and h["human"]:
                self.claims[h["seat"]] = p.id
        self._log(f"📂 {self._name(pid)} loaded a saved game (round {info['round']} of {info['rounds']}). Claim your House", kind="system")
        self._changed()

    def cmd_claim(self, pid, msg):
        if self.status == "playing" or not self.saved:
            raise GameError("There's no saved game to join")
        seat = msg.get("seat")
        rest = {s: p for s, p in self.claims.items() if p != pid}
        if seat is not None:
            seat = as_int(seat, "House")
            if not 0 <= seat < len(self.saved["info"]["houses"]):
                raise GameError("Pick a House")
            if seat in rest:
                raise GameError(f"{self._name(rest[seat])} already claimed that House")
            rest[seat] = pid
        self.claims = rest
        self._changed()

    def cmd_dropsave(self, pid, msg):
        self._require_host(pid)
        self.saved, self.claims = None, {}
        self._changed()
