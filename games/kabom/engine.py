"""Kabom — keep the lowest four cards you can't look at.

Pure game logic: no I/O and no clocks. One ``Game`` is a match of several
rounds; the lowest total score wins. Every public method either fully applies
a legal move or raises ``KabomError`` and leaves the state untouched.

Rules:
  * 2 to 10 players and a 56-card deck: four each of 1–10, two 0s, two −1s and
    twelve action cards (four Peek, four Swap, four Peek & Swap).
  * Everyone gets four cards face down in a 2×2 grid and looks at their bottom
    two, once.
  * On your turn draw a card, then put it in place of one of yours (the old
    card goes face up on the pile) or discard it. An action card can be used
    on the turn you draw it: Peek at any one card; Swap one of yours for
    someone else's, both blind; or Peek & Swap: look first, then decide.
  * Any time, on anybody's turn, first come first served:
      MATCH  a card with the same face as the top of the pile goes on top of
             it. Use one of yours, or somebody else's and then hand them one
             of your own. Get it wrong and you draw a penalty card. A card
             that arrived by a match can't be matched again.
      MINE   take the top of the pile in place of one of your cards, which
             goes on the pile. Not a card you put there yourself.
  * At the start of your turn you can call KABOM instead of drawing. Your
    cards freeze: nobody can touch them, and you can't match or mine. Everyone
    else gets one more turn, there's a last moment to shout, and all cards
    flip.
  * Numbers count their value, action cards 11. Lowest total wins the round.

House rules, where the published ones are silent: a caller who isn't lowest
adds a penalty (10 by default); a caller who ties for lowest wins the round
alone; an empty draw pile is refilled by shuffling the pile under its top card.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

from felt import fairness

POWERS = ("peek", "swap", "look")  # look = Peek & Swap
POWER_NAME = {"peek": "Peek", "swap": "Swap", "look": "Peek & Swap"}
FULL_DECK = tuple([str(n) for n in range(1, 11)] * 4 + list(POWERS) * 4 + ["0", "0", "-1", "-1"])
MAX_PLAYERS = 10
START_CARDS = 4
BOTTOM = (2, 3)  # the two you get to see
MAX_CARDS = 10  # hold this many and you can't risk another match
POWER_POINTS = 11
TURN_PHASES = ("turn", "drawn", "power", "peeked")
SHOUT_PHASES = (*TURN_PHASES, "lastcall")
EVENTS_KEPT = 10


class KabomError(Exception):
    """Raised for an illegal move. The game state is unchanged."""

    def __init__(self, message, code="bad_request"):
        super().__init__(message)
        self.code = code


def points(v: str) -> int:
    return POWER_POINTS if v in POWERS else int(v)


def face(v: str) -> str:
    return POWER_NAME[v] if v in POWERS else v.replace("-", "−")


@dataclass
class Seat:
    id: str
    seat: int
    slots: list = field(default_factory=list)  # a card face, or None where one was matched away
    score: int = 0
    left: bool = False

    def held(self) -> list[int]:
        return [i for i, v in enumerate(self.slots) if v is not None]


@dataclass
class Game:
    players: list[Seat]
    rounds: int = 3
    penalty: int = 10
    phase: str = "memorize"  # memorize | turn | drawn | power | peeked | lastcall | reveal | over
    round: int = 0
    seq: int = 0  # bumps with the turn, never for a shout, so shouts don't restart anyone's clock
    turn: int | None = None
    opener: int = 0
    drawn: str | None = None
    power: str | None = None
    looked: dict | None = None  # {"owner", "slot", "v", "gone"}: the card being peeked at
    giving: dict | None = None  # {"pid", "to", "slot"}: a matcher owes somebody a card
    stock: list = field(default_factory=list)  # next card first
    pile: list = field(default_factory=list)  # top card last
    top: int = 0  # counts every change of the top card: a shout names the card it's about
    top_by: str | None = None
    top_open: bool = False  # may still be matched
    caller: str | None = None
    final: list = field(default_factory=list)  # pids who still get a last turn
    readied: list = field(default_factory=list)
    result: dict | None = None
    history: list = field(default_factory=list)  # {pid: points} per round
    winners: list = field(default_factory=list)
    events: list = field(default_factory=list)  # the latest public happenings, for the table to show
    event_n: int = 0
    packs: list = field(default_factory=list)  # every shuffle this round: {"deck", "salts", "hashes", "root"}
    log: list = field(default_factory=list)  # drained by the room

    rng = random.SystemRandom()  # not a field: never saved

    # ---------------------------------------------------------------- setup

    @classmethod
    def start(cls, entrants, rng=None, deck=None, **rules) -> "Game":
        """``entrants`` is a list of ``(pid, seat)``; players sit in seat order."""
        if not 2 <= len(entrants) <= MAX_PLAYERS:
            raise KabomError(f"Kabom needs 2 to {MAX_PLAYERS} players")
        players = [Seat(id=pid, seat=seat) for pid, seat in sorted(entrants, key=lambda e: e[1])]
        if len({p.id for p in players}) != len(players):
            raise KabomError("Duplicate player")
        g = cls(players=players, **rules)
        if rng is not None:
            g.rng = rng
        g.opener = g.rng.randrange(len(players))
        g._deal(deck)
        return g

    def _shuffled(self, cards) -> list[str]:
        """Shuffle and commit: every order of the deck is sealed before anyone draws from it."""
        deck = list(cards)
        self.rng.shuffle(deck)
        return self._seal(deck)

    def _seal(self, deck) -> list[str]:
        salts, hashes, root = fairness.commit(deck)
        self.packs.append({"deck": list(deck), "salts": salts, "hashes": hashes, "root": root})
        return list(deck)

    def _deal(self, deck=None) -> None:
        if deck is not None and sorted(deck) != sorted(FULL_DECK):
            raise KabomError("Bad deck")
        self.round += 1
        self.seq += 1
        self.packs = []
        self.stock = self._seal(deck) if deck is not None else self._shuffled(FULL_DECK)
        self.pile, self.top_by, self.top_open = [], None, False
        self.top += 1
        self.caller, self.final, self.readied = None, [], []
        self.result = self.drawn = self.power = self.looked = self.giving = None
        self.events = []
        self.turn = None
        for p in self.players:
            p.slots = []
        for _ in range(START_CARDS):
            for i in self._from(self.opener):
                self.players[i].slots.append(self.stock.pop(0))
        self.phase = "memorize"
        self._log(f"Round {self.round} of {self.rounds} · memorise your bottom two cards", kind="hand")

    # ---------------------------------------------------------------- helpers

    def _log(self, text, kind="action", pid=None, **extra):
        e = {"text": text, "kind": kind}
        if pid:
            e["pid"] = pid
        e.update(extra)
        self.log.append(e)

    def _event(self, kind, pid, **extra):
        self.event_n += 1
        self.events.append({"n": self.event_n, "kind": kind, "pid": pid, **extra})
        del self.events[:-EVENTS_KEPT]

    def index(self, pid) -> int | None:
        return next((i for i, p in enumerate(self.players) if p.id == pid), None)

    def player(self, pid) -> Seat | None:
        i = self.index(pid)
        return None if i is None else self.players[i]

    def _from(self, i: int) -> list[int]:
        """Everyone still playing, in turn order starting at ``i``."""
        n = len(self.players)
        return [j for j in ((i + k) % n for k in range(n)) if not self.players[j].left]

    def _in_game(self, pid) -> Seat:
        p = self.player(pid)
        if p is None or p.left:
            raise KabomError("You're not in this game")
        return p

    def _require_turn(self, pid, *phases) -> Seat:
        p = self._in_game(pid)
        if self.phase not in TURN_PHASES or self.turn is None or self.players[self.turn].id != pid:
            raise KabomError("It's not your turn")
        if self.giving:
            raise KabomError("Hold on — a matched card is being replaced")
        if self.phase not in phases:
            raise KabomError({"turn": "Draw a card first", "drawn": "Decide what to do with the card you drew",
                              "power": "Use your action card, or skip it",
                              "peeked": "Finish looking first"}[self.phase])
        return p

    @staticmethod
    def _slot(p: Seat, slot, whose="That") -> int:
        if isinstance(slot, bool) or not isinstance(slot, int) or not 0 <= slot < len(p.slots) \
                or p.slots[slot] is None:
            raise KabomError(f"{whose} card isn't there any more" if whose == "That" else "Pick one of your cards")
        return slot

    def _target(self, owner) -> Seat:
        p = self.player(owner) if isinstance(owner, str) else None
        if p is None or p.left:
            raise KabomError("Pick a card on the table")
        if p.id == self.caller:
            raise KabomError("Those cards are frozen")
        return p

    def _set(self, p: Seat, slot: int, v: str | None) -> str | None:
        """Change the card in a slot; whoever was peeking at it is now looking at an old card."""
        old = p.slots[slot]
        p.slots[slot] = v
        while len(p.slots) > START_CARDS and p.slots[-1] is None:
            p.slots.pop()
        if self.looked and self.looked["owner"] == p.id and self.looked["slot"] == slot:
            self.looked["gone"] = True
        return old

    def _add(self, p: Seat, v: str) -> int:
        """Give a player one more card, in the first gap. Returns the slot."""
        slot = next((i for i, x in enumerate(p.slots) if x is None), None)
        if slot is None:
            p.slots.append(v)
            return len(p.slots) - 1
        p.slots[slot] = v
        return slot

    def _put(self, v: str, pid, open_=True) -> None:
        self.pile.append(v)
        self.top += 1
        self.top_by = pid
        self.top_open = open_

    def _take(self) -> str | None:
        """The next card of the draw pile, reshuffling the pile under its top card if we ran out."""
        if not self.stock and len(self.pile) > 1:
            under, self.pile = self.pile[:-1], self.pile[-1:]
            self.stock = self._shuffled(under)
            self._event("shuffle", None)
            self._log("The draw pile ran out — the discards are shuffled back in", kind="system")
        return self.stock.pop(0) if self.stock else None

    # ---------------------------------------------------------------- holds

    def ready(self, pid) -> None:
        self._in_game(pid)
        if self.phase not in ("memorize", "reveal"):
            raise KabomError("There's nothing to wait for", "stale")
        if pid not in self.readied:
            self.readied.append(pid)

    def all_ready(self, present) -> bool:
        return self.phase in ("memorize", "reveal") and all(pid in self.readied for pid in present)

    def advance(self, rng=None) -> None:
        """Leave the memorising, the last call or the reveal."""
        if rng is not None:
            self.rng = rng
        if self.phase == "memorize":
            self.readied = []
            self._start_turn(self._from(self.opener)[0])
        elif self.phase == "lastcall" and not self.giving:
            self._score()
        elif self.phase == "reveal":
            if self.round >= self.rounds:
                self._finish_match()
            else:
                self.opener = self._from(self.opener + 1)[0]
                self._deal()
        else:
            raise KabomError("Nothing to continue")

    # ---------------------------------------------------------------- turns

    def _start_turn(self, i: int) -> None:
        self.turn = i
        self.phase = "turn"
        self.drawn = self.power = self.looked = None
        self.seq += 1

    def _end_turn(self) -> None:
        i = self.turn
        self.drawn = self.power = self.looked = None
        if self.caller is None:
            self._start_turn(self._from(i + 1)[0])
        elif self.final:
            self._start_turn(self.index(self.final.pop(0)))
        else:
            self.phase = "lastcall"
            self.turn = None
            self.seq += 1
            self._log("Last call! Anyone can still shout before the cards flip", kind="street")

    def draw(self, pid) -> None:
        self._require_turn(pid, "turn")
        v = self._take()
        if v is None:  # every card is in somebody's hand
            self._log("finds nothing left to draw", pid=pid, kind="pass")
            self._end_turn()
            return
        self.drawn = v
        self.phase = "drawn"
        self.seq += 1
        self._event("draw", pid)

    def kabom(self, pid) -> None:
        self._require_turn(pid, "turn")
        if self.caller:
            raise KabomError("Somebody already called it — this is your last turn")
        self.caller = pid
        self.final = [self.players[j].id for j in self._from(self.turn) if self.players[j].id != pid]
        self._event("kabom", pid)
        self._log("calls KABOM! Their cards freeze and everyone else gets one more turn", pid=pid, kind="call")
        self._end_turn()

    def keep(self, pid, slot) -> None:
        """Put the drawn card in place of one of yours."""
        p = self._require_turn(pid, "drawn")
        slot = self._slot(p, slot, "Your")
        old = self._set(p, slot, self.drawn)
        self._put(old, pid)
        self._event("keep", pid, slot=slot, v=old)
        self._log(f"keeps the card and discards {face(old)}", pid=pid)
        self._end_turn()

    def discard(self, pid) -> None:
        self._require_turn(pid, "drawn")
        v = self.drawn
        self._put(v, pid)
        self._event("discard", pid, v=v)
        self._log(f"discards {face(v)}", pid=pid)
        self._end_turn()

    def _rivals(self, pid) -> list[Seat]:
        return [p for p in self.players if not p.left and p.id not in (pid, self.caller) and p.held()]

    def can_use(self, pid) -> bool:
        v = self.drawn
        mine = bool(self.player(pid).held())
        if v == "swap":
            return mine and bool(self._rivals(pid))
        return v in POWERS and (mine or bool(self._rivals(pid)))

    def use(self, pid) -> None:
        self._require_turn(pid, "drawn")
        if self.drawn not in POWERS:
            raise KabomError("That isn't an action card")
        if not self.can_use(pid):
            raise KabomError("There's no card to use it on")
        v = self.drawn
        self.drawn = None
        self.power = v
        self.phase = "power"
        self.seq += 1
        self._put(v, pid)
        self._event("use", pid, v=v)
        self._log(f"uses {face(v)}", pid=pid, kind="street")

    def target(self, pid, owner, slot) -> None:
        """Peek, or the first half of Peek & Swap: choose the card to look at."""
        self._require_turn(pid, "power")
        if self.power == "swap":
            raise KabomError("Swap is blind — pick one of yours and one of theirs")
        p = self._target(owner)
        slot = self._slot(p, slot)
        self.looked = {"owner": p.id, "slot": slot, "v": p.slots[slot], "gone": False}
        self.phase = "peeked"
        self.seq += 1
        self._event("peek", pid, owner=p.id, slot=slot)
        self._log("looks at one of their own cards" if p.id == pid else f"looks at one of {{{p.id}}}'s cards", pid=pid)

    def swap(self, pid, slot, owner, oslot) -> None:
        """Swap one of yours for someone else's: blind, or after a Peek & Swap look."""
        me = self._require_turn(pid, "power", "peeked")
        if self.power == "peek" or (self.phase == "power" and self.power != "swap"):
            raise KabomError("Pick a card to look at first" if self.power == "look" else "Peek only looks")
        them = self._target(owner)
        if them.id == pid:
            raise KabomError("Swap with somebody else")
        slot, oslot = self._slot(me, slot, "Your"), self._slot(them, oslot)
        if self.phase == "peeked":
            seen = (self.looked["owner"], self.looked["slot"])
            if self.looked["gone"]:
                raise KabomError("The card you looked at has moved")
            if seen not in ((pid, slot), (them.id, oslot)):
                raise KabomError("The swap has to include the card you looked at")
        me.slots[slot], them.slots[oslot] = them.slots[oslot], me.slots[slot]
        self._event("swap", pid, slot=slot, owner=them.id, oslot=oslot)
        self._log(f"swaps a card with {{{them.id}}}", pid=pid, kind="street")
        self._end_turn()

    def done(self, pid) -> None:
        """Finish a peek, or skip an action card that was already played."""
        self._require_turn(pid, "power", "peeked")
        self._end_turn()

    # ---------------------------------------------------------------- shouts

    def _shout(self, pid, top) -> Seat:
        p = self._in_game(pid)
        if self.phase not in SHOUT_PHASES:
            raise KabomError("There's nothing to shout about right now", "stale")
        if pid == self.caller:
            raise KabomError("You called KABOM — your cards are frozen")
        if self.giving:
            raise KabomError("Hold on — a matched card is being replaced", "stale")
        if top != self.top or not self.pile:
            raise KabomError("Too slow — the pile moved on", "stale")
        return p

    def match(self, pid, owner, slot, top) -> bool:
        """MATCH! Returns whether it was right."""
        me = self._shout(pid, top)
        if not self.top_open:
            raise KabomError("That card has already been matched")
        if len(me.held()) >= MAX_CARDS:
            raise KabomError("You're holding too many cards to risk another one")
        p = self._target(owner)
        slot = self._slot(p, slot)
        v = p.slots[slot]
        whose = "" if p.id == pid else f" with one of {{{p.id}}}'s cards"
        if v != self.pile[-1]:
            extra = self._take()
            at = self._add(me, extra) if extra is not None else None
            self._event("miss", pid, owner=p.id, slot=slot, v=v, at=at)
            self._log(f"shouts MATCH{whose}, but it's {face(v)}" + (" — one penalty card" if at is not None else ""),
                      pid=pid, kind="lose")
            return False
        self._set(p, slot, None)
        self._put(v, pid, open_=False)
        self._event("match", pid, owner=p.id, slot=slot, v=v)
        self._log(f"MATCHES the {face(v)}{whose}!", pid=pid, kind="call")
        if p.id != pid and me.held():
            self.giving = {"pid": pid, "to": p.id, "slot": slot}
        return True

    def give(self, pid, slot) -> None:
        """After matching somebody else's card: hand them one of yours."""
        me = self._in_game(pid)
        if not self.giving or self.giving["pid"] != pid:
            raise KabomError("You don't owe anyone a card")
        slot = self._slot(me, slot, "Your")
        them, at = self.player(self.giving["to"]), self.giving["slot"]
        self.giving = None
        v = self._set(me, slot, None)
        if at < len(them.slots) and them.slots[at] is None:
            them.slots[at] = v
        else:
            at = self._add(them, v)
        self._event("give", pid, slot=slot, owner=them.id, oslot=at)
        self._log(f"hands {{{them.id}}} a card", pid=pid)

    def mine(self, pid, slot, top) -> None:
        """MINE! Take the top of the pile in place of one of your cards."""
        me = self._shout(pid, top)
        if self.top_by == pid:
            raise KabomError("You can't take back a card you put there")
        slot = self._slot(me, slot, "Your")
        v = self.pile.pop()
        old = self._set(me, slot, v)
        self._put(old, pid)
        self._event("mine", pid, slot=slot, v=v, out=old)
        self._log(f"calls MINE, takes the {face(v)} and discards {face(old)}", pid=pid, kind="call")

    # ---------------------------------------------------------------- scoring

    def _score(self) -> None:
        live = [p for p in self.players if not p.left]
        totals = {p.id: sum(points(v) for v in p.slots if v is not None) for p in live}
        low = min(totals.values())
        winners = [pid for pid, t in totals.items() if t == low]
        called = self.caller in totals
        good = called and totals[self.caller] == low
        if good:
            winners = [self.caller]
        rows = {}
        for p in live:
            extra = self.penalty if p.id == self.caller and not good else 0
            p.score += totals[p.id] + extra
            rows[p.id] = {"total": totals[p.id], "penalty": extra, "score": p.score}
        self.history.append({pid: r["total"] + r["penalty"] for pid, r in rows.items()})
        self.result = {"rows": rows, "winners": winners, "caller": self.caller if called else None, "good": good}
        self.phase = "reveal"
        self.turn = None
        self.readied = []
        self.seq += 1
        self._event("reveal", None)
        if called:
            self._log("called it and has the lowest cards!" if good
                      else f"called it with {totals[self.caller]}, but the lowest is {low}"
                      + (f" — {self.penalty} penalty points" if self.penalty else ""),
                      pid=self.caller, kind="win" if good else "lose")
        for pid in winners:
            self._log(f"wins round {self.round} with {totals[pid]}", pid=pid, kind="win")

    def _finish_match(self) -> None:
        self.phase = "over"
        self.turn = None
        self.giving = None
        self.seq += 1
        live = [p for p in self.players if not p.left]
        low = min((p.score for p in live), default=0)
        self.winners = [p.id for p in live if p.score == low]

    # ---------------------------------------------------------- departures

    def remove(self, pid, rng=None) -> bool:
        """A player left. Their cards leave the game unseen."""
        i = self.index(pid)
        if i is None or self.phase == "over" or self.players[i].left:
            return False
        p = self.players[i]
        p.left = True
        p.slots = []
        self.final = [x for x in self.final if x != pid]
        if self.giving and pid in (self.giving["pid"], self.giving["to"]):
            self.giving = None
        if self.looked and self.looked["owner"] == pid:
            self.looked["gone"] = True
        if len([q for q in self.players if not q.left]) < 2:
            self._finish_match()
            return True
        if self.turn == i:
            self._end_turn()
        return True

    # ---------------------------------------------------------- automation

    def auto_move(self) -> str:
        """For whoever is on the clock: never gamble with their cards."""
        pid = self.on_clock()
        if self.giving:
            self.give(pid, self.rng.choice(self.player(pid).held()))
            return "give"
        if self.phase == "turn":
            self.draw(pid)
        if self.phase == "drawn" and self.on_clock() == pid:
            self.discard(pid)
            return "discard"
        if self.phase in ("power", "peeked") and self.on_clock() == pid:
            self.done(pid)
        return "done"

    # ------------------------------------------------- MatchRoom interface

    @property
    def winner(self):
        return self.winners[0] if self.winners else None

    def on_clock(self):
        if self.giving:
            return self.giving["pid"]
        return self.players[self.turn].id if self.phase in TURN_PHASES and self.turn is not None else None

    def between(self) -> bool:
        return self.phase in ("memorize", "reveal") or (self.phase == "lastcall" and not self.giving)

    def is_playing(self, pid) -> bool:
        p = self.player(pid)
        return p is not None and not p.left

    def has_player(self, pid) -> bool:
        return self.index(pid) is not None

    def legal_for(self, pid):
        """What this player could do right now: their turn, and anything they could shout."""
        if not self.is_playing(pid) or self.phase not in SHOUT_PHASES:
            return None
        p = self.player(pid)
        free = pid != self.caller and not self.giving and bool(self.pile)
        mine = self.turn is not None and self.players[self.turn].id == pid and not self.giving
        out = {
            "do": None,
            "match": free and self.top_open and len(p.held()) < MAX_CARDS,
            "mine": free and self.top_by != pid and bool(p.held()),
            "top": self.top,
            "seq": self.seq,
            "round": self.round,
        }
        if self.giving and self.giving["pid"] == pid:
            out["do"] = ["give"]
        elif mine and self.phase == "turn":
            out["do"] = ["draw"] + ([] if self.caller else ["kabom"])
        elif mine and self.phase == "drawn":
            out["do"] = (["keep"] if p.held() else []) + ["discard"] + (["use"] if self.can_use(pid) else [])
        elif mine and self.phase == "power":
            out["do"] = ["swap" if self.power == "swap" else "target", "done"]
        elif mine and self.phase == "peeked":
            look = self.looked
            ok = self.power == "look" and not look["gone"] and p.held() and (look["owner"] != pid or self._rivals(pid))
            out["do"] = (["swap"] if ok else []) + ["done"]
        return out

    def abort(self) -> None:
        self.phase = "over"
        self.turn = None
        self.giving = None
        self.winners = []
        self.seq += 1

    def placings(self) -> list[str]:
        return [p.id for p in sorted(self.players, key=lambda p: (p.left, p.score))]

    # ---------------------------------------------------------------- views

    def fairness_reveal(self) -> list[dict]:
        return [{"root": k["root"], "hashes": list(k["hashes"]),
                 "revealed": [{"pos": i, "value": v, "salt": s} for i, (v, s) in enumerate(zip(k["deck"], k["salts"]))]}
                for k in self.packs]

    def _shown_to(self, viewer) -> list[dict]:
        """Face-down cards this viewer may see right now."""
        p = self.player(viewer)
        if p is None or p.left:
            return []
        if self.phase == "memorize" and viewer not in self.readied:
            return [{"owner": viewer, "slot": s, "v": p.slots[s]} for s in BOTTOM if p.slots[s] is not None]
        if self.phase == "peeked" and self.players[self.turn].id == viewer and not self.looked["gone"]:
            return [{k: self.looked[k] for k in ("owner", "slot", "v")}]
        return []

    def view(self, viewer=None) -> dict:
        done = self.phase in ("reveal", "over")
        turn = self.players[self.turn].id if self.turn is not None else None
        out = {
            "round": self.round,
            "rounds": self.rounds,
            "penalty": self.penalty,
            "seq": self.seq,
            "phase": self.phase,
            "turn": turn,
            "drawn": self.drawn if viewer is not None and viewer == turn else None,
            "holding": self.drawn is not None,
            "power": self.power,
            "looked": {k: self.looked[k] for k in ("owner", "slot", "gone")} if self.looked else None,
            "giving": self.giving,
            "stock": len(self.stock),
            "pile": len(self.pile),
            "top": {"v": self.pile[-1], "n": self.top, "by": self.top_by, "open": self.top_open} if self.pile else None,
            "caller": self.caller,
            "final": list(self.final),
            "ready": list(self.readied),
            "shown": self._shown_to(viewer),
            "events": list(self.events),
            "result": self.result,
            "history": list(self.history),
            "winner": self.winner,
            "winners": list(self.winners),
            "commitments": [k["root"] for k in self.packs],
            "players": [{
                "id": p.id,
                "seat": p.seat,
                "score": p.score,
                "left": p.left,
                "slots": [v is not None for v in p.slots],
                "cards": list(p.slots) if done else None,
            } for p in self.players],
        }
        if done:
            out["fairness"] = self.fairness_reveal()
        return out

    # ---------------------------------------------------------- persistence

    def to_dict(self) -> dict:
        d = asdict(self)
        d["log"] = []
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        data = dict(data)
        data["players"] = [Seat(**p) for p in data["players"]]
        return cls(**data)


__all__ = ["Game", "KabomError", "FULL_DECK", "points"]
