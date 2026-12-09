"""A Sovereign table.

``PhaseRoom`` supplies the clock: each *slot* of a round (the tribes moving
together) is a phase that ends when its clock runs out or as soon as every
human in it has ended their turn. AI tribes play the instant their slot
starts. This class adds:

* the lobby: each player picks a tribe (and a team, in team games), and the
  host sets how many AI tribes join;
* routing every command to the engine;
* AI takeover: a player who leaves mid-game hands their tribe to the AI;
* a freeze while nobody is around, so a game left overnight doesn't play
  itself (8-hour games get broken up);
* the static rules, sent once to each client that asks (``rules``) instead
  of inside every state snapshot.
"""
from __future__ import annotations

import re

from felt.match_room import MatchPlayer
from felt.phase_room import PhaseRoom
from felt.room import GameError, as_int

from .engine import Game, SovError
from .rules import MAP_SIZES, MAP_TYPES, SIZE_NAMES, TRIBE_IDS, TRIBES, client_rules
from .saves import MAX_ENCODED, MAX_PARTS, PART_CHARS, check_save, decode_upload, filename, make_save, resume_game

RULES = client_rules()
VICTORY = {0: "Conquest", 1: "Crown", 2: "Score"}
AI_LEVELS = {0: "easy", 1: "normal", 2: "hard"}

DEFAULT_SETTINGS = {
    "map_size": 0,
    "map_type": 0,
    "ai": 1,
    "ai_level": 1,
    "victory": 0,
    "rounds": 60,
    "turn_seconds": 120,
    "peace_start": True,
    "teams": 0,
    "wilds": True,
}

_SCHEMA = {
    "map_size": (0, 6, "Map size"),
    "map_type": (0, 3, "Map type"),
    "ai": (0, 7, "AI tribes"),
    "ai_level": (0, 2, "AI level"),
    "victory": (0, 2, "Victory"),
    "rounds": (10, 300, "Round limit"),
    "turn_seconds": (0, 1800, "Turn timer"),
    "peace_start": bool,
    "teams": (0, 4, "Teams"),
    "wilds": bool,
}

Player = MatchPlayer
_PID = re.compile(r"^(ai\d|[0-9a-f]{8})$")
_TRIBE_ID = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
_UPLOAD_ID = re.compile(r"^[a-z0-9]{1,16}$")
_B64 = re.compile(r"^[A-Za-z0-9+/=]*$")


class Room(PhaseRoom):
    GAME = "sovereign"
    TITLE = "Sovereign"
    MAX_PLAYERS = 8
    MIN_PLAYERS = 1
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (SovError,)
    LEFT_TEXT = "{name} left — an AI takes over their tribe"
    QUICK = {"play": 0.6}
    PRESENCE_GRACE = 45.0
    IDLE_TTL = 3 * 86400  # a long game survives a few days with nobody connected (while the server stays up)

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        t = settings.get("turn_seconds", 0)
        if 0 < t < 20:
            raise GameError("Turn timer must be at least 20 seconds (or 0 for no limit)")
        if settings.get("teams") == 1:
            raise GameError("Teams must be 0 (free-for-all) or 2–4")

    def setup(self) -> None:
        super().setup()
        self.picks: dict[str, str] = {}
        self.team_picks: dict[str, int] = {}
        self.idle = False
        self.saved: dict | None = None  # an uploaded save waiting to be resumed: {"doc", "info"}
        self.claims: dict[str, str] = {}  # tribe id in the save -> room player taking it over
        self.last_saved: int | None = None
        self.resumed_from: int | None = None
        self._upload: dict | None = None

    # ------------------------------------------------------------ phases

    def phase_seconds(self, phase: str) -> float:
        t = self.settings.get("turn_seconds", 0)
        return float(t) if t else 7 * 86400.0

    def resolve_phase(self, m) -> None:
        m.resolve(self.rng)

    def _someone_here(self) -> bool:
        m = self.match
        now = self.clock()
        for p in self.players.values():
            if m is not None and not m.is_playing(p.id):
                continue
            if p.connected or (p.disconnected_at is not None and now - p.disconnected_at < self.PRESENCE_GRACE):
                return True
        return False

    def _sync_timers(self) -> None:
        if self.live and not self.paused and not self._someone_here():
            # nobody who plays is around: freeze the clock like a pause
            self.idle = True
            self.paused = True
            try:
                super()._sync_timers()
            finally:
                self.paused = False
            return
        self.idle = False
        super()._sync_timers()

    def _drain(self) -> None:
        m = self.match
        if not m:
            return
        for e in m.log:
            extra = {k: v for k, v in e.items() if k not in ("text", "kind", "pid")}
            self._log(e["text"], kind=e.get("kind", "action"), pid=e.get("pid"), **extra)
        m.log.clear()

    def _name(self, pid) -> str:
        m = self.match
        if m is not None and pid in getattr(m, "players", {}):
            return m.players[pid]["name"]
        return super()._name(pid)

    # ------------------------------------------------------------ the match

    def new_match(self, players):
        self._phase_key = None
        if self.saved:
            return self._resume(players)
        self.resumed_from = None
        s = self.settings
        humans = list(players)
        n_ai = max(0, min(s["ai"], 8 - len(humans)))
        if len(humans) + n_ai < 2:
            raise GameError("Add at least one AI tribe in the settings (or wait for a friend)")
        teams = s["teams"]
        used = [self.picks.get(p.id) for p in humans if self.picks.get(p.id) in TRIBES]
        free = [t for t in TRIBE_IDS if t not in used]
        self.rng.shuffle(free)
        entrants = []
        counts = {k: 0 for k in range(1, teams + 1)}
        for i, p in enumerate(humans):
            tribe = self.picks.get(p.id)
            if tribe not in TRIBES:
                tribe = free.pop() if free else self.rng.choice(TRIBE_IDS)
            team = None
            if teams:
                team = self.team_picks.get(p.id)
                if team not in counts:
                    team = min(counts, key=lambda k: (counts[k], k))
                counts[team] += 1
            entrants.append({"id": p.id, "name": p.name, "tribe": tribe, "ai": False, "level": 1, "team": team})
        for k in range(n_ai):
            tribe = free.pop() if free else self.rng.choice(TRIBE_IDS)
            team = None
            if teams:
                team = min(counts, key=lambda t: (counts[t], t))
                counts[team] += 1
            entrants.append({"id": f"ai{k + 1}", "name": f"{TRIBES[tribe]['name']} AI", "tribe": tribe, "ai": True,
                             "level": s["ai_level"], "team": team})
        if teams and sum(1 for v in counts.values() if v) < 2:
            raise GameError("Team games need at least two teams with someone on them")
        try:
            g = Game.start(entrants, rng=self.rng, size=s["map_size"], map_type=s["map_type"], victory=s["victory"],
                           rounds=s["rounds"], peace_start=s["peace_start"], wilds=s["wilds"], teams=teams)
        except SovError as e:
            raise GameError(str(e)) from None
        g._rng = self.rng
        return g

    def _resume(self, players):
        here = {p.id: p.name for p in players}
        claims = {tid: pid for tid, pid in self.claims.items() if pid in here}
        if not claims:
            raise GameError("Claim a tribe in the saved game before resuming (tap “This is me”)")
        try:
            g = resume_game(self.saved["doc"], claims, here, self.rng)
        except SovError as e:
            raise GameError(str(e)) from None
        g._rng = self.rng
        st = g.settings
        size = next((k for k, v in MAP_SIZES.items() if v == (g.w, g.h)), self.settings["map_size"])
        self.settings.update(map_size=size, victory=st.get("victory", 0), rounds=st.get("rounds", 60),
                             teams=st.get("teams", 0), peace_start=st.get("peace_start", True),
                             wilds=st.get("wilds", True), map_type=st.get("map_type", 0),
                             ai=sum(1 for p in g.players.values() if p["ai"]))
        self.resumed_from = g.round_no
        self.saved = None
        self.claims = {}
        return g

    def participants(self, seated: list) -> list:
        return [p for p in seated if self.match is not None and self.match.has_player(p.id)]

    def load(self, data: dict) -> None:
        try:
            super().load(data)
        except SovError:
            self.match = None
            self.game_no = data.get("game_no", 0)
            if self.status in ("playing", "over"):
                self.status = "lobby"
                self._log("Sovereign was updated, so the game in progress was reset. Start a new one!", kind="system")
        if self.match is not None:
            self.match._rng = self.rng
        self.picks = dict(data.get("picks") or {})
        self.team_picks = {k: int(v) for k, v in (data.get("team_picks") or {}).items()}
        self.saved = data.get("saved")
        self.claims = dict(data.get("claims") or {})
        self.last_saved = data.get("last_saved")
        self.resumed_from = data.get("resumed_from")

    def dump(self) -> dict:
        out = super().dump()
        out["picks"] = self.picks
        out["team_picks"] = self.team_picks
        out["saved"] = self.saved
        out["claims"] = self.claims
        out["last_saved"] = self.last_saved
        out["resumed_from"] = self.resumed_from
        return out

    def started_text(self) -> str:
        s = self.settings
        m = self.match
        if self.resumed_from:
            return f"Resumed from a save at round {self.resumed_from} · {len(m.order)} tribes · {m.w}×{m.h}"
        bits = [f"{len(m.order)} tribes", f"{m.w}×{m.h} {MAP_TYPES[s['map_type']]}", VICTORY[s["victory"]]]
        if s["victory"] == 2:
            bits[-1] += f" after {s['rounds']} rounds"
        if s["teams"]:
            bits.append(f"{s['teams']} teams")
        bits.append("peace until war is declared" if s["peace_start"] else "everyone at war")
        return " · ".join(bits)

    def match_winners(self, m) -> list:
        return [p for p in (m.winners if m else []) if p in self.players]

    def win_text(self, winners: list) -> str | None:
        return None  # the engine announces the winner itself

    def match_player_view(self, p, playing: bool) -> dict:
        m = self.match
        if m is not None and p.id in m.players:
            mp = m.players[p.id]
            return {"tribe": mp["tribe"], "alive": mp["alive"]}
        return {"tribe": self.picks.get(p.id)}

    def room_view(self) -> dict:
        out = super().room_view()
        out["picks"] = dict(self.picks)
        out["team_picks"] = dict(self.team_picks)
        out["idle"] = self.idle
        out["size_names"] = SIZE_NAMES
        out["save"] = {**self.saved["info"], "claims": dict(self.claims)} if self.saved else None
        out["last_saved"] = self.last_saved
        return out

    def waiting_reason(self) -> str | None:
        if self.idle and self.live:
            return "Frozen until a player comes back"
        return super().waiting_reason()

    def settings_changed(self, old: dict, new: dict) -> None:
        if new["turn_seconds"] != old["turn_seconds"]:
            t = f"{new['turn_seconds']}s" if new["turn_seconds"] else "no limit"
            self._log(f"Turn timer: {t}", kind="system")
            self._phase_key = None
            self._sync_timers()
        later = " (from the next game)" if self.live else ""
        if new["ai"] != old["ai"]:
            self._log(f"AI tribes: {new['ai']}{later}", kind="system")

    # ------------------------------------------------------------ lobby

    def cmd_tribe(self, pid, msg):
        self._player(pid)
        if self.status == "playing":
            raise GameError("Pick your tribe before the game starts")
        tribe = msg.get("tribe")
        if tribe in (None, "random"):
            self.picks.pop(pid, None)
        elif tribe in TRIBES:
            self.picks[pid] = tribe
        else:
            raise GameError("Unknown tribe")
        self._changed()

    def cmd_team(self, pid, msg):
        self._player(pid)
        if self.status == "playing":
            raise GameError("Pick your team before the game starts")
        team = as_int(msg.get("team"), "Team")
        if not 0 <= team <= 4:
            raise GameError("Pick a team from 1 to 4")
        if team:
            self.team_picks[pid] = team
        else:
            self.team_picks.pop(pid, None)
        self._changed()

    def on_leave(self, p, kicked: bool) -> bool:
        self.claims = {t: q for t, q in self.claims.items() if q != p.id}
        return super().on_leave(p, kicked)

    # ------------------------------------------------------------ save & load

    def cmd_save(self, pid, msg):
        self._require_host(pid)
        m = self.match
        if not self.live:
            raise GameError("There's no game running to save")
        names = {p.id: p.name for p in self.players.values()}
        doc = make_save(self.code, self.settings, m, names)
        self.last_saved = m.round_no
        self._emit({"type": "save", "file": doc, "name": filename(doc), "to": [pid]})
        self._log(f"💾 {self._name(pid)} saved the game (round {m.round_no})", kind="system")
        self._changed()

    def cmd_loadpart(self, pid, msg):
        """One piece of an uploaded save (the server takes at most 8 KB per message)."""
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("End the current game before loading a save")
        uid, n, of, data = msg.get("id"), msg.get("n"), msg.get("of"), msg.get("data")
        if not (isinstance(uid, str) and _UPLOAD_ID.match(uid) and isinstance(data, str) and len(data) <= PART_CHARS
                and _B64.match(data)):
            raise GameError("The upload got scrambled — try again")
        of = as_int(of, "Part count")
        n = as_int(n, "Part")
        if not (1 <= of <= MAX_PARTS and 0 <= n < of):
            raise GameError("That file is too big to be a Sovereign save")
        up = self._upload
        if not up or up["id"] != uid or up["of"] != of or up["pid"] != pid:
            up = self._upload = {"id": uid, "of": of, "pid": pid, "gz": bool(msg.get("gz")), "parts": {}, "size": 0}
        if n not in up["parts"]:
            up["size"] += len(data)
        up["parts"][n] = data
        if up["size"] > MAX_ENCODED:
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
        self.saved = {"doc": doc, "info": info}
        self.claims = {}
        taken = set()
        for t in info["tribes"]:  # friends usually come back under the same names
            if not t["alive"]:
                continue
            p = next((q for q in self.players.values() if q.name.lower() == t["name"].lower() and q.id not in taken), None)
            if p:
                self.claims[t["id"]] = p.id
                taken.add(p.id)
        self._log(f"📂 {self._name(pid)} loaded a saved game: round {info['round']}, {len(info['tribes'])} tribes. "
                  "Claim your tribe, then the host resumes it", kind="system")
        self._changed()

    def cmd_claim(self, pid, msg):
        self._player(pid)
        if self.status == "playing" or not self.saved:
            raise GameError("There's no saved game to claim a tribe in")
        tid = msg.get("tribe")
        if tid is None:
            self.claims = {t: q for t, q in self.claims.items() if q != pid}
            self._changed()
            return
        if not isinstance(tid, str) or not _TRIBE_ID.match(tid):
            raise GameError("Pick a tribe")
        tribe = next((t for t in self.saved["info"]["tribes"] if t["id"] == tid), None)
        if not tribe:
            raise GameError("Pick a tribe")
        if not tribe["alive"]:
            raise GameError("That tribe has fallen")
        holder = self.claims.get(tid)
        if holder and holder != pid and holder in self.players:
            raise GameError(f"{self._name(holder)} already claimed that tribe")
        self.claims = {t: q for t, q in self.claims.items() if q != pid}
        self.claims[tid] = pid
        self._changed()

    def cmd_dropsave(self, pid, msg):
        self._require_host(pid)
        if self.saved:
            self.saved = None
            self.claims = {}
            self._log("The saved game was put away", kind="system")
            self._changed()

    def cmd_rules(self, pid, msg):
        self._player(pid)
        self._emit({"type": "rules", "rules": RULES, "to": [pid]})

    # ------------------------------------------------------------ moves

    @staticmethod
    def _uid(msg, key="unit"):
        v = msg.get(key)
        if not isinstance(v, str) or not re.fullmatch(r"[uc]\d{1,6}", v):
            raise GameError("Pick a unit or city")
        return v

    @staticmethod
    def _target(msg):
        v = msg.get("target")
        if not isinstance(v, str) or not _PID.match(v):
            raise GameError("Pick a tribe")
        return v

    def _do(self, pid, msg, fn):
        self.phase_move(pid, msg, fn)

    def _diplo(self, pid, fn):
        self._player(pid)
        m = self.match
        if not self.live:
            raise GameError("The game isn't running", "stale")
        try:
            fn(m)
        except SovError as e:
            raise GameError(str(e)) from None
        self._after_change()
        self._changed()

    def cmd_move(self, pid, msg):
        uid, to = self._uid(msg), as_int(msg.get("to"), "Tile")
        self._do(pid, msg, lambda m: m.move(pid, uid, to))

    def cmd_attack(self, pid, msg):
        uid, to = self._uid(msg), as_int(msg.get("to"), "Tile")
        self._do(pid, msg, lambda m: m.attack(pid, uid, to))

    def cmd_capture(self, pid, msg):
        uid = self._uid(msg)
        self._do(pid, msg, lambda m: m.capture(pid, uid))

    def cmd_mend(self, pid, msg):
        uid = self._uid(msg)
        self._do(pid, msg, lambda m: m.mend(pid, uid))

    def cmd_promote(self, pid, msg):
        uid, kind = self._uid(msg), msg.get("kind")
        self._do(pid, msg, lambda m: m.promote(pid, uid, kind))

    def cmd_disband(self, pid, msg):
        uid = self._uid(msg)
        self._do(pid, msg, lambda m: m.disband(pid, uid))

    def cmd_pillage(self, pid, msg):
        uid = self._uid(msg)
        self._do(pid, msg, lambda m: m.pillage(pid, uid))

    def cmd_train(self, pid, msg):
        cid, kind = self._uid(msg, "city"), msg.get("kind")
        self._do(pid, msg, lambda m: m.train(pid, cid, kind))

    def cmd_choose(self, pid, msg):
        cid, perk = self._uid(msg, "city"), msg.get("perk")
        self._do(pid, msg, lambda m: m.choose(pid, cid, perk))

    def cmd_feast(self, pid, msg):
        cid = self._uid(msg, "city")
        self._do(pid, msg, lambda m: m.feast(pid, cid))

    def cmd_research(self, pid, msg):
        tech = msg.get("tech")
        self._do(pid, msg, lambda m: m.research(pid, tech))

    def cmd_build(self, pid, msg):
        tile, kind = as_int(msg.get("tile"), "Tile"), msg.get("kind")
        self._do(pid, msg, lambda m: m.build(pid, tile, kind))

    def cmd_endturn(self, pid, msg):
        self._do(pid, msg, lambda m: m.end_turn(pid))

    def cmd_war(self, pid, msg):
        target = self._target(msg)
        self._diplo(pid, lambda m: m.declare_war(pid, target))

    def cmd_propose(self, pid, msg):
        target, kind = self._target(msg), msg.get("kind")
        self._diplo(pid, lambda m: m.propose(pid, target, kind))

    def cmd_respond(self, pid, msg):
        offer = as_int(msg.get("offer"), "Offer")
        accept = bool(msg.get("accept"))
        self._diplo(pid, lambda m: m.respond(pid, offer, accept))

    def cmd_unally(self, pid, msg):
        target = self._target(msg)
        self._diplo(pid, lambda m: m.break_alliance(pid, target))
