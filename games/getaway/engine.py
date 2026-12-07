"""Getaway: a heist crew, one shared alarm, and everybody's greed.

A game is a few heists. In each heist the crew works through a building one
room at a time (seven rooms, then the vault). Every room shows how much cash
is in it, and everyone still inside picks in secret, all at once:

  Sneak   take one share of the room's cash, making a little noise (1)
  Grab    take two shares, making twice the noise (2)
  Run     leave now with everything in your bag — it's banked, safe forever

The noise of every Sneak and Grab is added to one shared alarm meter. The
alarm is set to trip somewhere in a known range, but nobody knows exactly
where. If the meter reaches it, everyone who stayed in that room is caught
and loses everything they grabbed this heist. Otherwise the room's cash is
split by shares (Grabbers get two). A few rooms have a twist:

  🐕 guard dog   +3 noise on top of the crew's
  ☕ coffee break the guard dozes: the meter drops by 4 before the crew moves
  💎 diamond     goes to whoever grabbed — but only if exactly one person did

Make it through the vault and you walk out with your bag. Most money banked
after the last heist wins.

Each heist's alarm setting and room order are sealed with salted SHA-256
commitments before the first room and revealed when the heist ends, so the
building can't be rigged mid-heist. Pure and clock-free; the room runs the
phase timers.
"""
from __future__ import annotations

from felt import fairness

CHOICES = ("sneak", "grab", "run")
NOISE = {"sneak": 1, "grab": 2, "run": 0}
SHARES = {"sneak": 1, "grab": 2, "run": 0}
ROOMS = 7  # then the vault
DOG_NOISE = 3
COFFEE_CALM = 4
CASH_BASE = (2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 8, 9, 10, 12)  # ×$1,000 per player
EXTRAS = ("dog", "dog", "coffee", "diamond")
VAULT_BASE = 18  # ×$1,000 per player
DIAMOND = 15_000


class GetawayError(Exception):
    pass


def alarm_range(n: int) -> tuple[int, int]:
    """Where the alarm can be set for a crew of ``n`` (tuned by simulation: heists last about five
    rooms, the alarm goes off in roughly half of them, and one in ten reaches the vault)."""
    return 3 * n + 4, 6 * n + 8


def chance(lo: int, hi: int, safe: int, noise: int) -> float:
    """P(alarm ≤ safe + noise), knowing it's somewhere in [lo, hi] and above ``safe``."""
    first = max(lo, safe + 1)
    if first > hi:
        return 1.0
    hits = min(hi, safe + noise) - first + 1
    return max(0.0, min(1.0, hits / (hi - first + 1)))


def money(n: int) -> str:
    return f"${n:,}"


class Game:
    def __init__(self):
        self.ids: list[str] = []
        self.banked: dict[str, int] = {}
        self.bags: dict[str, int] = {}
        self.inside: list[str] = []
        self.heists = 5
        self.heist = 0
        self.crew = 0  # crew size when the heist began (sets the cash and the alarm range)
        self.rooms: list[dict] = []  # this heist's rooms, the vault last
        self.room_no = 0
        self.card: dict | None = None
        self.meter = 0
        self.safe = 0  # the highest the meter has been without tripping the alarm
        self.lo = 0
        self.hi = 0
        self.alarm = 0
        self.choices: dict[str, str] = {}
        self.phase = "choose"  # choose | reveal | summary | over
        self.round = 0
        self.seq = 0
        self.last: dict | None = None  # what happened in the room just played
        self.heist_over = False
        self.outcome: dict | None = None  # how the heist ended
        self.history: list[dict] = []
        self.seal: dict = {}
        self.winners: list[str] = []
        self.winner: str | None = None
        self.log: list[dict] = []

    # ------------------------------------------------------------ setup

    @classmethod
    def start(cls, ids, *, heists: int = 5, rng) -> "Game":
        ids = list(ids)
        if len(ids) < 2:
            raise GetawayError("Getaway needs at least 2 players")
        g = cls()
        g.ids = ids
        g.banked = {p: 0 for p in ids}
        g.heists = heists
        g._new_heist(rng)
        return g

    def _build_rooms(self, rng) -> list[dict]:
        n = self.crew
        cash = rng.sample(CASH_BASE, ROOMS)
        extras = rng.sample(EXTRAS, 3)
        slots = rng.sample(range(ROOMS), 3)
        rooms = [{"kind": "room", "cash": c * 1000 * n, "extra": None} for c in cash]
        for slot, extra in zip(slots, extras):
            rooms[slot]["extra"] = extra
            if extra == "dog":
                rooms[slot]["cash"] = rooms[slot]["cash"] * 3 // 2  # the dog guards something worth having
        rooms.append({"kind": "vault", "cash": VAULT_BASE * 1000 * n, "extra": None})
        return rooms

    def _new_heist(self, rng) -> None:
        self.heist += 1
        self.inside = list(self.ids)
        self.bags = {p: 0 for p in self.ids}
        self.crew = len(self.ids)
        self.lo, self.hi = alarm_range(self.crew)
        self.alarm = rng.randint(self.lo, self.hi)
        self.rooms = self._build_rooms(rng)
        self.meter = 0
        self.safe = 0
        self.room_no = 0
        self.heist_over = False
        self.outcome = None
        self._seal()
        self._say(f"🚐 Heist {self.heist} of {self.heists} — the alarm is set somewhere between "
                  f"{self.lo} and {self.hi}", kind="hand")
        self._next_room()

    def _seal(self) -> None:
        """Commit to the alarm setting and the room order before anyone moves."""
        items = [f"alarm:{self.alarm}"] + [_card_code(r) for r in self.rooms]
        salts, hashes, root = fairness.commit(items)
        self.seal = {"root": root, "hashes": hashes, "salts": salts, "items": items}

    def _next_room(self) -> None:
        self.room_no += 1
        self.card = self.rooms[self.room_no - 1]
        self.choices = {}
        self.last = None
        self._set_phase("choose")

    # ------------------------------------------------------------ queries

    def all_in(self, present) -> bool:
        if self.phase != "choose":
            return False
        here = [p for p in self.inside if p in present]
        return all(p in self.choices for p in here)

    def odds(self) -> dict:
        """Chance the alarm trips this room if everyone still inside sneaks / grabs."""
        n = len(self.inside)
        extra = DOG_NOISE if self.card and self.card.get("extra") == "dog" else 0
        base = max(0, self.meter - COFFEE_CALM) if self.card and self.card.get("extra") == "coffee" else self.meter
        return {
            "sneak": round(chance(self.lo, self.hi, self.safe, base - self.safe + n + extra), 3),
            "grab": round(chance(self.lo, self.hi, self.safe, base - self.safe + 2 * n + extra), 3),
        }

    # MatchRoom / PhaseRoom interface
    def on_clock(self):
        return None

    def between(self) -> bool:
        return False

    def advance(self, rng) -> None:
        pass

    def auto_move(self) -> None:
        pass

    def is_playing(self, pid) -> bool:
        return self.phase != "over" and pid in self.ids

    def has_player(self, pid) -> bool:
        return pid in self.ids

    # ------------------------------------------------------------ moves

    def _bump(self) -> None:
        self.seq += 1

    def _set_phase(self, phase) -> None:
        self.phase = phase
        self.round += 1
        self._bump()

    def choose(self, pid, choice) -> None:
        if self.phase != "choose":
            raise GetawayError("Wait for the next room")
        if pid not in self.ids:
            raise GetawayError("You're not on this crew")
        if pid not in self.inside:
            raise GetawayError("You're already out of the building")
        if choice not in CHOICES:
            raise GetawayError("Sneak, grab or run?")
        if self.choices.get(pid) == choice:
            return
        self.choices[pid] = choice
        self._bump()

    def resolve(self, rng, present=None) -> None:
        if self.phase == "choose":
            self._play_room()
        elif self.phase == "reveal":
            if self.heist_over:
                self._end_heist()
            else:
                self._next_room()
        elif self.phase == "summary":
            if self.heist >= self.heists:
                self._finish()
            else:
                self._new_heist(rng)

    def _play_room(self) -> None:
        card = self.card
        picks = {p: self.choices.get(p, "run") for p in self.inside}  # too slow (or gone): you bolt for the door
        timed_out = [p for p in self.inside if p not in self.choices]
        runners = [p for p in self.inside if picks[p] == "run"]
        stayers = [p for p in self.inside if picks[p] != "run"]
        for p in runners:
            self.banked[p] += self.bags[p]
        before = self.meter
        if card.get("extra") == "coffee":
            self.meter = max(0, self.meter - COFFEE_CALM)
        noise = sum(NOISE[picks[p]] for p in stayers)
        if card.get("extra") == "dog" and stayers:
            noise += DOG_NOISE
        self.meter += noise
        caught = bool(stayers) and self.meter >= self.alarm
        gains: dict[str, int] = {}
        diamond_to = None
        lost: dict[str, int] = {}
        if caught:
            for p in stayers:
                lost[p] = self.bags[p]
                self.bags[p] = 0
        elif stayers:
            self.safe = max(self.safe, self.meter)
            shares = sum(SHARES[picks[p]] for p in stayers)
            per = card["cash"] // shares
            for p in stayers:
                gains[p] = per * SHARES[picks[p]]
                self.bags[p] += gains[p]
            grabbers = [p for p in stayers if picks[p] == "grab"]
            if card.get("extra") == "diamond" and len(grabbers) == 1:
                diamond_to = grabbers[0]
                self.bags[diamond_to] += DIAMOND
                gains[diamond_to] += DIAMOND
        vault = card["kind"] == "vault"
        self.inside = [] if caught else [p for p in stayers if not vault]
        if vault and not caught:
            for p in stayers:
                self.banked[p] += self.bags[p]
        self.last = {
            "room": self.room_no, "card": dict(card), "picks": picks, "timed_out": timed_out,
            "noise": noise, "before": before, "meter": self.meter, "caught": caught,
            "gains": gains, "lost": lost, "diamond": diamond_to, "escaped": runners,
            "vault_done": vault and not caught and bool(stayers),
        }
        self.heist_over = caught or vault or not self.inside
        self._narrate(picks, runners, stayers, caught, gains, lost, diamond_to, vault)
        self._set_phase("reveal")

    def _narrate(self, picks, runners, stayers, caught, gains, lost, diamond_to, vault) -> None:
        card = self.card
        where = "the vault" if vault else f"room {self.room_no}"
        if runners:
            names = ", ".join(f"{{{p}}}" for p in runners)
            self._say(f"🏃 {names} ran from {where}", kind="system")
        if not stayers:
            return
        grabs = [p for p in stayers if picks[p] == "grab"]
        if caught:
            names = ", ".join(f"{{{p}}}" for p in stayers)
            total = sum(lost.values())
            self._say(f"🚨 ALARM in {where}! {names} caught — {money(total)} lost", kind="warn")
            return
        grab_txt = f" · grabbed: {', '.join(f'{{{p}}}' for p in grabs)}" if grabs else ""
        self._say(f"💰 {money(card['cash'])} split in {where}{grab_txt} · meter {self.meter}", kind="action")
        if diamond_to:
            self._say(f"💎 grabbed the diamond alone (+{money(DIAMOND)})", pid=diamond_to, kind="win")
        elif card.get("extra") == "diamond":
            self._say("💎 The diamond was dropped — " + ("nobody grabbed it" if not grabs else "too many hands"),
                      kind="system")
        if vault:
            names = ", ".join(f"{{{p}}}" for p in stayers)
            self._say(f"🏁 {names} cracked the vault and got away!", kind="win")

    def _end_heist(self) -> None:
        caught = bool(self.last and self.last["caught"])
        self.outcome = {
            "heist": self.heist, "alarm": self.alarm, "lo": self.lo, "hi": self.hi, "caught": caught,
            "rooms": self.room_no, "meter": self.meter,
            "banked": {p: self.bags[p] for p in self.ids if not (caught and p in self.last["lost"])},
        }
        self.history.append({**self.outcome, "seal": {
            "root": self.seal["root"], "hashes": list(self.seal["hashes"]),
            "revealed": [{"pos": i, "value": v, "salt": s}
                         for i, (v, s) in enumerate(zip(self.seal["items"], self.seal["salts"]))],
        }})
        verdict = "tripped" if caught else "never went off"
        self._say(f"🔓 Heist {self.heist} over — the alarm was set at {self.alarm} and {verdict}", kind="system")
        self.inside = []
        self._set_phase("summary")

    def _finish(self) -> None:
        top = max((self.banked.get(p, 0) for p in self.ids), default=0)
        self.winners = [p for p in self.ids if self.banked.get(p, 0) == top] if self.ids else []
        self.winner = self.winners[0] if self.winners else None
        self.phase = "over"
        self.round += 1
        self._bump()

    def abort(self) -> None:
        self.winners = []
        self.winner = None
        self.phase = "over"
        self.round += 1
        self._bump()

    def placings(self) -> list[str]:
        return sorted(self.ids, key=lambda p: -self.banked.get(p, 0))

    # ------------------------------------------------------------ people

    def add(self, pid) -> None:
        """Late arrivals join the crew from the next heist."""
        if pid in self.ids or self.phase == "over":
            return
        self.ids.append(pid)
        self.banked[pid] = 0
        self.bags[pid] = 0
        self._bump()

    def remove(self, pid, rng=None) -> bool:
        if pid not in self.ids or self.phase == "over":
            return False
        self.ids.remove(pid)
        self.inside = [p for p in self.inside if p != pid]
        self.choices.pop(pid, None)
        self._bump()
        if len(self.ids) < 2:
            self._finish()
        return True

    def _say(self, text, kind="action", pid=None) -> None:
        e = {"text": text, "kind": kind}
        if pid:
            e["pid"] = pid
        self.log.append(e)

    # ------------------------------------------------------------ views

    def legal_for(self, pid) -> dict | None:
        if self.phase != "choose" or pid not in self.inside:
            return None
        return {"round": self.round, "seq": self.seq, "kind": "choose", "current": self.choices.get(pid)}

    def view(self, viewer=None) -> dict:
        reveal = self.phase in ("reveal", "summary", "over")
        players = []
        for p in self.ids:
            row = {"id": p, "banked": self.banked.get(p, 0), "bag": self.bags.get(p, 0),
                   "inside": p in self.inside, "ready": p in self.choices}
            players.append(row)
        out = {
            "phase": self.phase,
            "round": self.round,
            "seq": self.seq,
            "heist": self.heist,
            "heists": self.heists,
            "room_no": self.room_no,
            "rooms": ROOMS + 1,
            "card": self.card,
            "meter": self.meter,
            "safe": self.safe,
            "lo": self.lo,
            "hi": self.hi,
            "players": players,
            "inside": list(self.inside),
            "odds": self.odds() if self.phase == "choose" else None,
            "last": self.last if reveal else None,
            "outcome": self.outcome if self.phase in ("summary", "over") else None,
            "history": [{k: v for k, v in h.items() if k != "seal"} for h in self.history],
            "seal": self.seal["root"],
            "winners": list(self.winners),
            "crew": self.crew,
        }
        if viewer in self.choices and self.phase == "choose":
            out["mine"] = self.choices[viewer]
        if self.phase in ("summary", "over") and self.history:
            out["proof"] = self.history[-1]["seal"]
        return out

    # ------------------------------------------------------------ persistence

    _FIELDS = ("ids", "banked", "bags", "inside", "heists", "heist", "crew", "rooms", "room_no", "card", "meter",
               "safe", "lo", "hi", "alarm", "choices", "phase", "round", "seq", "last", "heist_over", "outcome",
               "history", "seal", "winners", "winner")

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self._FIELDS}

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        g = cls()
        for k in cls._FIELDS:
            if k in data:
                setattr(g, k, data[k])
        return g


def _card_code(r: dict) -> str:
    return f"{r['kind']}:{r['cash']}:{r.get('extra') or '-'}"
