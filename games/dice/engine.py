"""Liar's Dice match state machine.

Pure game logic: no I/O and no clocks. Randomness comes from the ``rng`` it is
given. One ``Match`` plays a whole game, round after round, until one player
has dice left. Every public method either fully applies a legal change or
raises ``DiceError`` and leaves the state untouched.

Rules:
  * Everyone starts with the same number of dice and rolls them secretly
    under a cup at the start of every round.
  * Players take turns clockwise. On your turn you either raise the bid
    ("seven 4s": at least seven dice on the whole table show a 4) or call the
    last bid a lie.
  * A raise is a higher quantity of any face, or the same quantity of a
    higher face.
  * With wild ones (default), 1s count toward every other face. Bidding 1s
    halves the quantity needed (rounded up); leaving 1s for another face
    needs more than double (2q + 1). You can't open a round on 1s.
  * "Liar!": every cup is lifted. If the bid holds, the caller loses a die;
    otherwise the bidder does.
  * "Spot on!" (optional): you claim the bid is exactly right. If it is you
    win back a die (never above the starting count); if not, you lose one.
  * Whoever lost a die starts the next round (or the next player on, if they
    just went out). A player with no dice is out. Last cup standing wins.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

from felt import fairness

FACES = (1, 2, 3, 4, 5, 6)
FACE_WORDS = {1: "ones", 2: "twos", 3: "threes", 4: "fours", 5: "fives", 6: "sixes"}


class DiceError(Exception):
    """Raised for an illegal move. The match state is unchanged."""


def bid_text(q: int, face: int) -> str:
    return f"{q} × {face}" if q != 1 else f"one {face}"


def describe_bid(q: int, face: int) -> str:
    return f"{q} {FACE_WORDS[face]}" if q != 1 else f"a single {face}"


@dataclass
class Cup:
    id: str
    seat: int
    count: int  # dice left
    dice: list = field(default_factory=list)  # this round's roll (empty when out)
    out: bool = False
    out_round: int | None = None  # round they were knocked out (for placings)


@dataclass
class Match:
    players: list[Cup]
    start_dice: int
    wild_ones: bool = True
    spot_on: bool = True
    round: int = 0
    phase: str = "bidding"  # bidding | reveal | over
    turn: int | None = None  # index into players
    bid: list | None = None  # [quantity, face]
    bidder: int | None = None
    bids: list = field(default_factory=list)  # this round: {"pid", "q", "face"}
    seq: int = 0  # bumps on every state change a client could act on
    starter: int = 0  # who opens the next round
    result: dict | None = None  # last reveal
    winner: str | None = None
    salts: list = field(default_factory=list)
    hashes: list = field(default_factory=list)
    root: str = ""
    order: list = field(default_factory=list)  # pids committed this round, in hash order
    log: list = field(default_factory=list)  # drained by the room
    voided: int = 0  # rounds re-rolled because someone left

    # ---------------------------------------------------------------- setup

    @classmethod
    def start(cls, entrants, start_dice=5, wild_ones=True, spot_on=True, rng=None, first: int | None = None):
        """``entrants`` is a list of ``(pid, seat)``. Players sit in seat order."""
        if len(entrants) < 2:
            raise DiceError("Need at least 2 players")
        if not 1 <= start_dice <= 20:
            raise DiceError("Bad number of dice")
        rng = rng or random.SystemRandom()
        players = [Cup(id=pid, seat=seat, count=start_dice) for pid, seat in sorted(entrants, key=lambda e: e[1])]
        if len({p.id for p in players}) != len(players):
            raise DiceError("Duplicate player")
        m = cls(players=players, start_dice=start_dice, wild_ones=wild_ones, spot_on=spot_on)
        m.starter = first if first is not None else rng.randrange(len(players))
        m._new_round(rng)
        return m

    def _new_round(self, rng) -> None:
        self.round += 1
        self.phase = "bidding"
        self.bid = None
        self.bidder = None
        self.bids = []
        self.result = None
        for p in self.players:
            p.dice = sorted(rng.randint(1, 6) for _ in range(p.count)) if not p.out else []
        live = [p for p in self.players if not p.out]
        self.order = [p.id for p in live]
        items = [f"{p.id}:{''.join(map(str, p.dice))}" for p in live]
        self.salts, self.hashes, self.root = fairness.commit(items)
        self.turn = self._next_live(self.starter, include_self=True)
        self.seq += 1
        self._log(f"Round {self.round} · {self.total_dice()} dice on the table", kind="hand")

    # ---------------------------------------------------------------- helpers

    def _log(self, text, kind="action", pid=None, **extra):
        e = {"text": text, "kind": kind}
        if pid:
            e["pid"] = pid
        e.update(extra)
        self.log.append(e)

    def index(self, pid) -> int | None:
        for i, p in enumerate(self.players):
            if p.id == pid:
                return i
        return None

    def player(self, pid) -> Cup | None:
        i = self.index(pid)
        return None if i is None else self.players[i]

    def live(self) -> list[Cup]:
        return [p for p in self.players if not p.out]

    def total_dice(self) -> int:
        return sum(p.count for p in self.players if not p.out)

    def _next_live(self, i: int, include_self=False) -> int | None:
        n = len(self.players)
        for k in range(0 if include_self else 1, n + 1):
            j = (i + k) % n
            if not self.players[j].out:
                return j
        return None

    def counts_for(self, face: int) -> bool:
        return self.wild_ones and face != 1

    def matching(self, dice, face: int) -> int:
        return sum(1 for d in dice if d == face or (self.counts_for(face) and d == 1))

    def actual(self, face: int) -> int:
        return sum(self.matching(p.dice, face) for p in self.players if not p.out)

    # ---------------------------------------------------------------- bids

    def min_quantity(self, face: int) -> int | None:
        """Smallest legal quantity for ``face`` right now (None if impossible)."""
        total = self.total_dice()
        if self.bid is None:
            if self.wild_ones and face == 1 and total > 0:
                # Can't open on 1s while they're wild — except when nothing else is possible.
                return None
            q = 1
        else:
            bq, bf = self.bid
            if not self.wild_ones or (bf != 1 and face != 1):
                q = bq if face > bf else bq + 1
            elif bf != 1 and face == 1:
                q = -(-bq // 2)  # ceil(bq / 2)
            elif bf == 1 and face == 1:
                q = bq + 1
            else:  # from 1s to another face
                q = 2 * bq + 1
        return q if q <= total else None

    def is_legal_bid(self, q: int, face: int) -> bool:
        mq = self.min_quantity(face)
        return mq is not None and mq <= q <= self.total_dice()

    def legal(self, idx: int) -> dict:
        has_bid = self.bid is not None
        return {
            "min": {str(f): self.min_quantity(f) for f in FACES},
            "max": self.total_dice(),
            "liar": has_bid,
            "spot": has_bid and self.spot_on,
            "seq": self.seq,
            "round": self.round,
        }

    def _require_turn(self, pid) -> int:
        if self.phase != "bidding":
            raise DiceError("The round is over")
        idx = self.index(pid)
        if idx is None or self.players[idx].out:
            raise DiceError("You're not in this game")
        if idx != self.turn:
            raise DiceError("It's not your turn")
        return idx

    def bid_on(self, pid, q, face) -> None:
        idx = self._require_turn(pid)
        if isinstance(q, bool) or isinstance(face, bool) or not isinstance(q, int) or not isinstance(face, int):
            raise DiceError("A bid is a quantity and a face")
        if face not in FACES:
            raise DiceError("Pick a face from 1 to 6")
        if not 1 <= q <= self.total_dice():
            raise DiceError(f"There are only {self.total_dice()} dice on the table")
        if not self.is_legal_bid(q, face):
            mq = self.min_quantity(face)
            if self.bid is None and face == 1 and self.wild_ones:
                raise DiceError("You can't open on 1s while they're wild")
            if mq is None:
                raise DiceError(f"You can't bid on {FACE_WORDS[face]} any more")
            raise DiceError(f"Bid at least {describe_bid(mq, face)}")
        self.bid = [q, face]
        self.bidder = idx
        self.bids.append({"pid": pid, "q": q, "face": face})
        self._log(f"bids {describe_bid(q, face)}", pid=pid, bid=[q, face])
        self.turn = self._next_live(idx)
        self.seq += 1

    def challenge(self, pid) -> dict:
        idx = self._require_turn(pid)
        if self.bid is None:
            raise DiceError("There's no bid to challenge yet")
        q, face = self.bid
        actual = self.actual(face)
        bidder = self.players[self.bidder]
        caller = self.players[idx]
        holds = actual >= q
        loser = caller if holds else bidder
        self._log(f"calls {{{bidder.id}}} a liar!", pid=pid, kind="call")
        return self._resolve("liar", caller, bidder, actual, loser=loser, success=not holds)

    def call_spot_on(self, pid) -> dict:
        idx = self._require_turn(pid)
        if not self.spot_on:
            raise DiceError("Spot-on calls are turned off")
        if self.bid is None:
            raise DiceError("There's no bid yet")
        q, face = self.bid
        actual = self.actual(face)
        caller = self.players[idx]
        bidder = self.players[self.bidder]
        exact = actual == q
        self._log("calls it spot on!", pid=pid, kind="call")
        if exact:
            return self._resolve("spot", caller, bidder, actual, gainer=caller, success=True)
        return self._resolve("spot", caller, bidder, actual, loser=caller, success=False)

    def _resolve(self, kind, caller: Cup, bidder: Cup, actual: int, *, loser: Cup | None = None,
                 gainer: Cup | None = None, success: bool) -> dict:
        q, face = self.bid
        dice = {p.id: list(p.dice) for p in self.players if not p.out}
        delta_pid = None
        delta = 0
        if loser is not None:
            loser.count -= 1
            delta_pid, delta = loser.id, -1
            if loser.count <= 0:
                loser.count = 0
                loser.out = True
                loser.out_round = self.round
        elif gainer is not None:
            if gainer.count < self.start_dice:
                gainer.count += 1
                delta_pid, delta = gainer.id, 1
            else:
                delta_pid, delta = gainer.id, 0
        self.result = {
            "kind": kind,
            "caller": caller.id,
            "bidder": bidder.id,
            "bid": [q, face],
            "actual": actual,
            "success": success,
            "pid": delta_pid,
            "delta": delta,
            "out": bool(loser is not None and loser.out),
            "dice": dice,
            "wild": self.counts_for(face),
        }
        self.phase = "reveal"
        self.turn = None
        self.seq += 1
        wild = " (counting wild 1s)" if self.counts_for(face) else ""
        if actual == 0:
            found = f"There were no {FACE_WORDS[face]}{wild}"
        elif actual == 1:
            found = f"There was only one {face}{wild}"
        else:
            found = f"There were {actual} {FACE_WORDS[face]}{wild}"
        self._log(f"{found} — the bid was {describe_bid(q, face)}", kind="street", bid=[actual, face])
        if delta < 0:
            self._log("loses a die" + (" and is out!" if self.result["out"] else ""), pid=delta_pid, kind="lose")
        elif delta > 0:
            self._log("nailed it and wins a die back!", pid=delta_pid, kind="win")
        else:
            self._log("nailed it! (already at full dice)", pid=delta_pid, kind="win")
        # Who opens next round.
        if loser is not None:
            li = self.index(loser.id)
            self.starter = li if not loser.out else self._next_live(li)
        else:
            self.starter = self.index(caller.id)
        if len(self.live()) == 1:
            self.winner = self.live()[0].id
        return self.result

    def next_round(self, rng) -> None:
        if self.phase != "reveal":
            raise DiceError("The round isn't over")
        if self.winner is not None or len(self.live()) <= 1:
            self.phase = "over"
            self.turn = None
            if self.winner is None and self.live():
                self.winner = self.live()[0].id
            self.seq += 1
            return
        self._new_round(rng)

    # ---------------------------------------------------------- departures

    def remove(self, pid, rng) -> bool:
        """A player left or was removed. Their dice leave the game; a round in
        progress is voided and re-rolled so nobody is cheated by a half-played
        round. Returns True if the match changed."""
        idx = self.index(pid)
        if idx is None or self.players[idx].out or self.phase == "over":
            return False
        p = self.players[idx]
        p.out = True
        p.count = 0
        p.dice = []
        p.out_round = self.round
        if len(self.live()) <= 1:
            if self.live():
                self.winner = self.live()[0].id
            self.phase = "over"
            self.turn = None
            self.seq += 1
            return True
        if self.phase == "bidding":
            self.voided += 1
            self.starter = idx if self.turn == idx else self.turn
            self.starter = self._next_live(self.starter, include_self=True)
            self._log("Round voided — re-rolling", kind="system")
            self._new_round(rng)
        else:  # reveal: just make sure the next round doesn't start with them
            if self.starter == idx:
                self.starter = self._next_live(idx)
            self.seq += 1
        return True

    # ---------------------------------------------------------- automation

    def auto_move(self) -> str:
        """A sensible move for whoever is on the clock (timeout / away)."""
        idx = self.turn
        cup = self.players[idx]
        if self.bid is not None:
            q, face = self.bid
            mine = self.matching(cup.dice, face)
            unknown = self.total_dice() - len(cup.dice)
            p = (1 / 3) if self.counts_for(face) else (1 / 6)
            expected = mine + unknown * p
            if q > expected + 0.75:
                self.challenge(cup.id)
                return "liar"
        # Cheapest legal raise on the face we hold most of (ties: higher face).
        best = None
        for face in FACES:
            mq = self.min_quantity(face)
            if mq is None:
                continue
            mine = self.matching(cup.dice, face)
            key = (mine - mq, face)
            if best is None or key > best[0]:
                best = (key, mq, face)
        if best is None:
            self.challenge(cup.id)
            return "liar"
        self.bid_on(cup.id, best[1], best[2])
        return "bid"

    # ------------------------------------------------- MatchRoom interface

    def on_clock(self):
        return self.players[self.turn].id if self.phase == "bidding" and self.turn is not None else None

    def between(self) -> bool:
        return self.phase == "reveal"

    def advance(self, rng) -> None:
        self.next_round(rng)

    def is_playing(self, pid) -> bool:
        cup = self.player(pid)
        return cup is not None and not cup.out

    def has_player(self, pid) -> bool:
        return self.player(pid) is not None

    def legal_for(self, pid):
        idx = self.index(pid)
        if self.phase != "bidding" or idx is None or idx != self.turn:
            return None
        return self.legal(idx)

    def abort(self) -> None:
        self.phase = "over"
        self.turn = None
        self.winner = None
        self.seq += 1

    def dice_in_reveal(self) -> int:
        return sum(len(d) for d in (self.result or {}).get("dice", {}).values())

    # ---------------------------------------------------------------- views

    def placings(self) -> list[str]:
        """Player ids from winner to first out."""
        def key(p: Cup):
            return (0 if not p.out else 1, -(p.out_round or 0) if p.out else -p.count)
        return [p.id for p in sorted(self.players, key=key)]

    def fairness_reveal(self) -> dict:
        revealed = []
        for pos, pid in enumerate(self.order):
            p = self.player(pid)
            dice = (self.result or {}).get("dice", {}).get(pid)
            if p is None or dice is None:
                continue
            revealed.append({"pos": pos, "value": f"{pid}:{''.join(map(str, dice))}", "salt": self.salts[pos]})
        return {"root": self.root, "hashes": list(self.hashes), "revealed": revealed}

    def view(self, viewer=None) -> dict:
        reveal = self.phase in ("reveal", "over") and self.result is not None
        players = []
        for i, p in enumerate(self.players):
            row = {"id": p.id, "seat": p.seat, "count": p.count, "out": p.out, "dice": None}
            if p.id == viewer and not p.out:
                row["dice"] = list(p.dice)
            if reveal and p.id in self.result["dice"]:
                row["dice"] = list(self.result["dice"][p.id])
            players.append(row)
        out = {
            "round": self.round,
            "phase": self.phase,
            "turn": self.players[self.turn].id if self.turn is not None else None,
            "bid": {"q": self.bid[0], "face": self.bid[1], "pid": self.players[self.bidder].id} if self.bid else None,
            "bids": list(self.bids),
            "total": self.total_dice(),
            "start_dice": self.start_dice,
            "wild_ones": self.wild_ones,
            "spot_on": self.spot_on,
            "players": players,
            "result": self.result,
            "winner": self.winner,
            "seq": self.seq,
            "commitment": self.root,
        }
        if reveal:
            out["fairness"] = self.fairness_reveal()
        return out

    # ---------------------------------------------------------- persistence

    def to_dict(self) -> dict:
        d = asdict(self)
        d["log"] = []
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "Match":
        data = dict(data)
        data["players"] = [Cup(**p) for p in data["players"]]
        return cls(**data)
