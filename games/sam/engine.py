"""Sâm (Sâm Lốc) — be the first to get rid of ten cards.

Pure game logic: no I/O and no clocks. One ``Game`` is a match of several
hands, scored in points that always add up to zero. Every public method either
fully applies a legal move or raises ``SamError`` and leaves the state alone.

Rules:
  * 2 to 5 players, ten cards each, the rest set aside unseen. Ranks run
    3 (low) … K, A, 2 (high). Suits never matter.
  * You can put down a single, a pair, a triple, four of a kind, or a run of
    three or more ranks in a row. A 2 can't be in a run (host option: it can
    count low, as in A-2-3).
  * Beat the table with the same kind and size, only higher. Four of a kind
    also "chops" a single 2, and a higher four chops a lower four.
  * Pass and you're out until the table clears. When everyone else has passed,
    whoever played last leads anything they like.
  * Before the first card, anyone may declare **Sâm**: "I'll play all ten and
    nobody will beat me once." The declarer leads. One card on top of theirs
    ends the hand and they pay everybody. If several declare, the one nearest
    the lead (in playing order) gets it.
  * Down to one card? The player just before you has to block with their
    highest single. If they could have stopped you and didn't, they pay for the
    whole table.
  * You can't go out on a 2 (host option).
  * A few hands win on the spot when dealt: a ten-card run, four 2s, ten cards
    of one colour, three triples, or five pairs.

Points (tables differ; these are ours): a loser pays the winner 1 per card
left, or 20 if they never played one, plus 10 for each 2 and 10 for each four
of a kind still held. A chop costs 10 and passes down the line if it is itself
chopped. Sâm, a broken Sâm and an instant win are 20 a head.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

from felt import fairness
from felt.cards import is_full_deck, shuffled_deck

ORDER = "3456789TJQKA2"
VAL = {r: i for i, r in enumerate(ORDER)}
TWO = VAL["2"]
SUIT_ORDER = "scdh"
HAND = 10
MAX_PLAYERS = 5

PER_CARD = 1
NEVER_PLAYED = 20
HELD_TWO = 10
HELD_FOUR = 10
CHOP = 10
JACKPOT = 20  # Sâm made, Sâm broken, instant win: per opponent

SINGLE = {"3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
          "T": "ten", "J": "jack", "Q": "queen", "K": "king", "A": "ace", "2": "two"}
PLURAL = {**{r: f"{w}s" for r, w in SINGLE.items()}, "6": "sixes"}
LABEL = {"T": "10"}


class SamError(Exception):
    """Raised for an illegal move. The game state is unchanged."""


def sort_cards(cards) -> list[str]:
    return sorted(cards, key=lambda c: (VAL[c[0]], SUIT_ORDER.index(c[1])))


def combo(cards, low_run=False) -> dict | None:
    """What these cards are: ``{"kind", "n", "top"}``, or None if they're nothing."""
    n = len(cards)
    ranks = [c[0] for c in cards]
    if n and len(set(ranks)) == 1:
        kind = {1: "single", 2: "pair", 3: "triple", 4: "four"}[n]
        return {"kind": kind, "n": n, "top": VAL[ranks[0]]}
    if n < 3 or len(set(ranks)) != n:
        return None
    spots = [VAL[r] for r in ranks]
    if "2" in ranks:
        if not low_run:
            return None
        spots = [{"A": -2, "2": -1}.get(r, VAL[r]) for r in ranks]
    if max(spots) - min(spots) != n - 1:
        return None
    return {"kind": "run", "n": n, "top": max(spots)}


def beats(new: dict, old: dict | None) -> bool:
    if old is None:
        return True
    if new["kind"] == old["kind"] and new["n"] == old["n"]:
        return new["top"] > old["top"]
    return new["kind"] == "four" and old["kind"] == "single" and old["top"] == TWO


def describe(cards, c: dict) -> str:
    """"a pair of kings", "a run 5–9"."""
    ranks = [x[0] for x in cards]
    if c["kind"] == "run":
        lab = [LABEL.get(r, r) for r in sorted(ranks, key=lambda r: {"A": -2, "2": -1}.get(r, VAL[r])
                                               if "2" in ranks else VAL[r])]
        return f"a run {lab[0]}–{lab[-1]}"
    r = ranks[0]
    if c["kind"] == "single":
        return f"{'an' if r in 'A8' else 'a'} {SINGLE[r]}"
    return {"pair": "a pair of ", "triple": "three ", "four": "four "}[c["kind"]] + PLURAL[r]


def instant_win(hand) -> str | None:
    """A dealt hand that wins at once, best first."""
    counts: dict = {}
    for c in hand:
        counts[c[0]] = counts.get(c[0], 0) + 1
    if len(hand) != HAND:
        return None
    if combo(hand):
        return "dragon"
    if counts.get("2") == 4:
        return "twos"
    if len({c[1] in "hd" for c in hand}) == 1:
        return "colour"
    if sum(1 for n in counts.values() if n >= 3) == 3:
        return "triples"
    if sum(n // 2 for n in counts.values()) == 5:
        return "pairs"
    return None


INSTANT_ORDER = ("dragon", "twos", "colour", "triples", "pairs")
INSTANT_TEXT = {"dragon": "a ten-card run", "twos": "four twos", "colour": "ten cards of one colour",
                "triples": "three triples", "pairs": "five pairs"}


@dataclass
class Seat:
    id: str
    seat: int
    cards: list = field(default_factory=list)
    points: int = 0
    delta: int = 0  # this hand
    played: bool = False  # put down at least one card this hand
    said: str | None = None  # "sam" | "no" while declaring
    left: bool = False
    won: int = 0  # hands won


@dataclass
class Game:
    players: list[Seat]
    hands: int = 10
    strict_two: bool = True
    block_rule: bool = True
    instant: bool = True
    low_run: bool = False
    phase: str = "declare"  # declare | play | result | over
    hand: int = 0
    round: int = 0  # one per hold and per trick: stamps every client move
    seq: int = 0
    lead: int = 0
    turn: int | None = None
    table: dict | None = None  # {"pid", "cards", "kind", "n", "top"}
    last: int | None = None
    passed: list = field(default_factory=list)
    actions: list = field(default_factory=list)  # this trick, public
    chop: dict | None = None  # {"from", "to", "n"}: the chop standing in this trick
    declarer: int | None = None
    blame: dict | None = None  # {"pid", "best"}: failed to block the player now on the clock
    result: dict | None = None
    readied: list = field(default_factory=list)
    next_lead: str | None = None
    winners: list = field(default_factory=list)
    deck: list = field(default_factory=list)
    salts: list = field(default_factory=list)
    hashes: list = field(default_factory=list)
    root: str = ""
    log: list = field(default_factory=list)  # drained by the room

    # ---------------------------------------------------------------- setup

    @classmethod
    def start(cls, entrants, rng=None, deck=None, **rules) -> "Game":
        """``entrants`` is a list of ``(pid, seat)``; players sit in seat order."""
        if not 2 <= len(entrants) <= MAX_PLAYERS:
            raise SamError(f"Sâm needs 2 to {MAX_PLAYERS} players")
        players = [Seat(id=pid, seat=seat) for pid, seat in sorted(entrants, key=lambda e: e[1])]
        if len({p.id for p in players}) != len(players):
            raise SamError("Duplicate player")
        g = cls(players=players, **rules)
        g._deal(rng or random.SystemRandom(), deck)
        return g

    def _deal(self, rng, deck=None) -> None:
        deck = list(deck) if deck is not None else shuffled_deck(rng)
        if not is_full_deck(deck):
            raise SamError("Bad deck")
        self.hand += 1
        self.round += 1
        self.seq += 1
        self.deck = deck
        self.salts, self.hashes, self.root = fairness.commit(deck)
        self.result = None
        self.readied = []
        self.declarer = None
        self.blame = None
        self.chop = None
        self.table = None
        self.last = None
        self.turn = None
        self.passed = []
        self.actions = []
        live = self._live()
        for p in self.players:
            p.cards, p.delta, p.played, p.said = [], 0, False, None
        for k in range(HAND * len(live)):
            self.players[live[k % len(live)]].cards.append(deck[k])
        for p in self.players:
            p.cards = sort_cards(p.cards)
        self._log(f"Hand {self.hand} of {self.hands} · ten cards each", kind="hand")
        prev = self.index(self.next_lead)
        if prev is not None and not self.players[prev].left:
            self.lead = prev
        else:
            lowest = sort_cards(self.players[i].cards[0] for i in live)[0]
            self.lead = next(i for i in live if self.players[i].cards[0] == lowest)
            self._log("holds the lowest card and leads", pid=self.players[self.lead].id, kind="system")
        self.phase = "declare"
        if self.instant:
            self._check_instant()

    def _check_instant(self) -> None:
        found = [(INSTANT_ORDER.index(k), step, i) for step, i in enumerate(self._from(self.lead))
                 if (k := instant_win(self.players[i].cards))]
        if not found:
            return
        kind, _, i = min(found)
        name = INSTANT_ORDER[kind]
        w = self.players[i]
        self._log(f"is dealt {INSTANT_TEXT[name]} and wins on the spot!", pid=w.id, kind="win", cards=list(w.cards))
        rows = [self._pay(self.players[j], w, JACKPOT) for j in self._live() if j != i]
        self._settle("instant", w.id, rows, label=INSTANT_TEXT[name])

    # ---------------------------------------------------------------- helpers

    def _log(self, text, kind="action", pid=None, **extra):
        e = {"text": text, "kind": kind}
        if pid:
            e["pid"] = pid
        e.update(extra)
        self.log.append(e)

    def index(self, pid) -> int | None:
        return next((i for i, p in enumerate(self.players) if p.id == pid), None)

    def player(self, pid) -> Seat | None:
        i = self.index(pid)
        return None if i is None else self.players[i]

    def _live(self) -> list[int]:
        return [i for i, p in enumerate(self.players) if not p.left]

    def _from(self, i: int) -> list[int]:
        """Everyone still playing, in turn order starting at ``i``."""
        n = len(self.players)
        return [j for j in ((i + k) % n for k in range(n)) if not self.players[j].left]

    def _next_actor(self, i: int) -> int | None:
        """Next player who hasn't passed this trick (None if that leaves nobody but ``last``)."""
        for j in self._from(i):
            if j != i and j != self.last and self.players[j].id not in self.passed:
                return j
        return None

    def _pay(self, a: Seat, b: Seat, n: int, **why) -> dict:
        a.points -= n
        a.delta -= n
        b.points += n
        b.delta += n
        return {"pid": a.id, "total": n, **why}

    def _ends_on_two(self, hand, cards, c) -> bool:
        return self.strict_two and len(cards) == len(hand) and c["kind"] != "run" and c["top"] == TWO

    def options(self, hand, table) -> list[dict]:
        """Every play worth telling apart (suits don't matter), handiest first."""
        ranks: dict = {}
        for c in sort_cards(hand):
            ranks.setdefault(c[0], []).append(c)
        found = [cards[:n] for cards in ranks.values() for n in range(1, len(cards) + 1)]
        line = (["A", "2"] if self.low_run else []) + list(ORDER[:-1])
        for a in range(len(line)):
            for b in range(a + 3, len(line) + 1):
                span = line[a:b]
                if len(set(span)) != len(span) or any(r not in ranks for r in span):
                    break
                found.append([ranks[r][0] for r in span])
        out = []
        for cards in found:
            c = combo(cards, self.low_run)
            if c and beats(c, table) and not self._ends_on_two(hand, cards, c):
                split = c["kind"] != "run" and len(ranks[cards[0][0]]) != c["n"]
                rank = (c["kind"] == "four", split, -c["n"], c["top"]) if table is None else (
                    c["kind"] == "four", split, c["top"])
                out.append((rank, {"cards": cards, **c}))
        out.sort(key=lambda e: e[0])
        return [o for _, o in out]

    def _best_single(self, i: int) -> int | None:
        """The highest single player ``i`` could put down right now."""
        return max((o["top"] for o in self.options(self.players[i].cards, self.table) if o["kind"] == "single"),
                   default=None)

    def _require_turn(self, pid) -> int:
        if self.phase != "play":
            raise SamError("Hold on — no cards can be played right now")
        i = self.index(pid)
        if i is None or self.players[i].left:
            raise SamError("You're not in this game")
        if i != self.turn:
            raise SamError("It's not your turn")
        return i

    # ---------------------------------------------------------------- holds

    def declare(self, pid, sam: bool) -> None:
        p = self.player(pid)
        if p is None or p.left:
            raise SamError("You're not in this game")
        if self.phase != "declare":
            raise SamError("It's too late to declare")
        if p.said:
            raise SamError("You've already decided")
        p.said = "sam" if sam else "no"

    def ready(self, pid) -> None:
        p = self.player(pid)
        if p is None or p.left:
            raise SamError("You're not in this game")
        if self.phase != "result":
            raise SamError("There's nothing to wait for")
        if pid not in self.readied:
            self.readied.append(pid)

    def all_ready(self, present) -> bool:
        if self.phase == "declare":
            return all(self.player(pid).said for pid in present)
        return all(pid in self.readied for pid in present)

    def advance(self, rng=None) -> None:
        """Leave the declaring round, or a hand's result."""
        if self.phase == "declare":
            self._open_play()
        elif self.phase == "result":
            if self.hand >= self.hands:
                self._finish_match()
            else:
                self._deal(rng or random.SystemRandom())
        else:
            raise SamError("Nothing to continue")

    def _open_play(self) -> None:
        self.phase = "play"
        self.declarer = next((i for i in self._from(self.lead) if self.players[i].said == "sam"), None)
        if self.declarer is not None:
            self.lead = self.declarer
            self._log("declares SÂM! Ten cards, and nobody may beat one of them", pid=self.players[self.lead].id,
                      kind="call")
        self._new_trick(self.lead)

    def _new_trick(self, lead: int) -> None:
        self.round += 1
        self.seq += 1
        self.table = None
        self.last = None
        self.passed = []
        self.actions = []
        self.chop = None
        for i in self._from(lead):
            p = self.players[i]
            if self.options(p.cards, None):
                self.turn = i
                return
            if i == self.declarer:
                self._break_sam(None)
                return
            self._log("has only a 2 left and can't go out on it — the lead moves on", pid=p.id, kind="warn")
        self._log("Only 2s are left, so nobody can go out. The hand is washed out", kind="system")
        self._settle("void", None, [])

    # ---------------------------------------------------------------- moves

    def play(self, pid, cards) -> None:
        i = self._require_turn(pid)
        p = self.players[i]
        if not isinstance(cards, list) or not cards or any(not isinstance(c, str) for c in cards):
            raise SamError("Pick at least one card")
        if len(set(cards)) != len(cards) or any(c not in p.cards for c in cards):
            raise SamError("You don't have those cards")
        c = combo(cards, self.low_run)
        if c is None:
            raise SamError("That isn't a combination — play a single, pair, triple, four of a kind or a run")
        if not beats(c, self.table):
            if c["kind"] == self.table["kind"] and c["n"] == self.table["n"]:
                raise SamError("That isn't high enough")
            raise SamError("Match the kind and number of cards on the table")
        if self._ends_on_two(p.cards, cards, c):
            raise SamError("You can't go out on a 2 at this table")
        best = self._best_single(i)
        slack = c["kind"] == "single" and best is not None and c["top"] < best
        blame, before, chopped = self.blame, self.table, self.last
        self.blame = None
        cards = sort_cards(cards)
        for x in cards:
            p.cards.remove(x)
        p.played = True
        self.table = {"pid": pid, "cards": cards, **c}
        self.actions.append({"pid": pid, "act": "play", "cards": cards})
        self.seq += 1
        self._log(f"plays {describe(cards, c)}", pid=pid, cards=cards)
        if self.declarer is not None and i != self.declarer:
            self._break_sam(i)
            return
        if before is not None and c["kind"] == "four":
            self._chop(chopped, i)
        self.last = i
        if not p.cards:
            blocker = None
            if blame and c["kind"] == "single" and blame["best"] >= c["top"]:
                blocker = blame["pid"]
            self._go_out(i, blocker)
            return
        if len(p.cards) == 1:
            self._log("has ONE card left!", pid=pid, kind="warn")
        self._move_on(i, best if slack else None)

    def pass_turn(self, pid) -> None:
        i = self._require_turn(pid)
        if self.table is None:
            raise SamError("You're leading — play something")
        best = self._best_single(i)  # only a single on the table can be answered with one
        self.blame = None
        self.passed.append(pid)
        self.actions.append({"pid": pid, "act": "pass"})
        self.seq += 1
        self._log("passes", pid=pid, kind="pass")
        self._move_on(i, best)

    def _move_on(self, i: int, slack: int | None) -> None:
        """Next turn. ``slack`` is the single that player ``i`` could have blocked with but didn't."""
        nxt = self._next_actor(i)
        if nxt is None:
            self._new_trick(self.last)
        else:
            self.turn = nxt
        if self.phase != "play" or self.turn is None:
            return
        if self.block_rule and self.declarer is None and slack is not None and self.turn != i \
                and len(self.players[self.turn].cards) == 1:
            self.blame = {"pid": self.players[i].id, "best": slack}

    def _chop(self, loser: int, i: int) -> None:
        """Four of a kind lands on a 2 or on a lower four. A chopped chop is passed down the line."""
        n = CHOP
        if self.chop:
            old = self.chop
            self._pay(self.player(old["to"]), self.player(old["from"]), old["n"])
            n += old["n"]
        a, b = self.players[loser], self.players[i]
        self._pay(a, b, n)
        self.chop = {"from": a.id, "to": b.id, "n": n}
        self._log(f"chops {{{a.id}}} for {n}!", pid=b.id, kind="call")

    # ---------------------------------------------------------------- the end of a hand

    def _bill(self, p: Seat) -> dict:
        held = [c[0] for c in p.cards]
        twos = held.count("2")
        fours = sum(1 for r in set(held) if held.count(r) == 4)
        base = len(p.cards) * PER_CARD if p.played else NEVER_PLAYED
        return {"cards": len(p.cards), "frozen": not p.played, "twos": twos, "fours": fours,
                "due": base + twos * HELD_TWO + fours * HELD_FOUR}

    def _go_out(self, i: int, blocker: str | None) -> None:
        w = self.players[i]
        if self.declarer == i:
            self._log("makes it — SÂM! Nobody could beat a single card", pid=w.id, kind="win")
            self._settle("sam", w.id, [self._pay(self.players[j], w, JACKPOT) for j in self._live() if j != i])
            return
        self._log("is out of cards and wins the hand", pid=w.id, kind="win")
        rows = []
        for j in self._live():
            if j == i:
                continue
            bill = self._bill(self.players[j])
            due = bill.pop("due")
            payer = self.player(blocker) if blocker else self.players[j]
            self._pay(payer, w, due)
            rows.append({"pid": self.players[j].id, "total": due, **bill})
        if blocker:
            self._log("could have blocked the last card and didn't, so they pay for the whole table", pid=blocker,
                      kind="lose")
        self._settle("out", w.id, rows, blamed=blocker)

    def _break_sam(self, blocker: int | None) -> None:
        d = self.players[self.declarer]
        if blocker is None:
            self._log("is stuck with a 2, so the Sâm fails", pid=d.id, kind="lose")
        else:
            self._log(f"breaks {{{d.id}}}'s Sâm!", pid=self.players[blocker].id, kind="lose")
        rows = [{**self._pay(d, self.players[j], JACKPOT), "pid": self.players[j].id}
                for j in self._live() if j != self.declarer]
        self._settle("broken", self.players[blocker].id if blocker is not None else None, rows)

    def _settle(self, kind: str, winner: str | None, rows: list, **extra) -> None:
        self.result = {"kind": kind, "winner": winner, "rows": rows,
                       "declarer": self.players[self.declarer].id if self.declarer is not None else None, **extra}
        if winner:
            self.player(winner).won += 1
        self.next_lead = winner
        self.phase = "result"
        self.turn = None
        self.blame = None
        self.readied = []
        self.round += 1
        self.seq += 1

    def _finish_match(self) -> None:
        self.phase = "over"
        self.turn = None
        self.seq += 1
        live = [self.players[i] for i in self._live()]
        top = max(p.points for p in live) if live else 0
        self.winners = [p.id for p in live if p.points == top]

    # ---------------------------------------------------------- departures

    def remove(self, pid, rng=None) -> bool:
        """A player left. Their cards leave the hand unseen and their points stay as they are."""
        i = self.index(pid)
        if i is None or self.phase == "over" or self.players[i].left:
            return False
        p = self.players[i]
        p.left = True
        p.cards = []
        self.seq += 1
        self.blame = None
        live = self._live()
        if len(live) < 2:
            self._finish_match()
            return True
        if self.lead == i:
            self.lead = self._from(i)[0]
        if self.phase != "play":
            return True
        if self.declarer == i:
            self._log("The Sâm leaves with them — this hand doesn't count", kind="system")
            self._settle("void", None, [])
        elif self.last == i:  # their cards are on top with nobody behind them: clear the table
            self._new_trick(self.turn if self.turn != i else self._from(i)[0])
        elif self.turn == i:
            nxt = self._next_actor(i)
            if nxt is None:
                self._new_trick(self.last if self.last is not None else self._from(i)[0])
            else:
                self.turn = nxt
        return True

    # ---------------------------------------------------------- automation

    def auto_move(self) -> str:
        """For whoever is on the clock: block if we must, otherwise lead low or pass."""
        p = self.players[self.turn]
        if self.table is not None:
            self.pass_turn(p.id)
            return "pass"
        singles = [o for o in self.options(p.cards, None) if o["kind"] == "single"]
        nxt = self._next_actor(self.turn)
        guard = nxt is not None and len(self.players[nxt].cards) == 1
        pick = (max if guard else min)(singles, key=lambda o: o["top"])
        self.play(p.id, pick["cards"])
        return "play"

    # ------------------------------------------------- MatchRoom interface

    @property
    def winner(self):
        return self.winners[0] if self.winners else None

    def on_clock(self):
        return self.players[self.turn].id if self.phase == "play" and self.turn is not None else None

    def between(self) -> bool:
        return self.phase in ("declare", "result")

    def is_playing(self, pid) -> bool:
        p = self.player(pid)
        return p is not None and not p.left

    def has_player(self, pid) -> bool:
        return self.index(pid) is not None

    def legal_for(self, pid):
        i = self.index(pid)
        if self.phase != "play" or i is None or i != self.turn:
            return None
        nxt = self._next_actor(i)
        if nxt is None:
            nxt = self.last
        guard = (self.block_rule and self.declarer is None and nxt is not None and nxt != i
                 and len(self.players[nxt].cards) == 1 and (self.table is None or self.table["kind"] == "single"))
        best = self._best_single(i) if guard else None
        return {
            "lead": self.table is None,
            "pass": self.table is not None,
            "plays": [o["cards"] for o in self.options(self.players[i].cards, self.table)],
            "block": {"pid": self.players[nxt].id, "rank": ORDER[best]} if best is not None else None,
            "seq": self.seq,
            "round": self.round,
        }

    def abort(self) -> None:
        self.phase = "over"
        self.turn = None
        self.winners = []
        self.seq += 1

    def placings(self) -> list[str]:
        return [p.id for p in sorted(self.players, key=lambda p: (p.left, -p.points))]

    # ---------------------------------------------------------------- views

    def fairness_reveal(self) -> dict:
        revealed = [{"pos": i, "card": c, "salt": s} for i, (c, s) in enumerate(zip(self.deck, self.salts))]
        return {"root": self.root, "hashes": list(self.hashes), "revealed": revealed}

    def view(self, viewer=None) -> dict:
        done = self.phase in ("result", "over")
        out = {
            "hand": self.hand,
            "hands": self.hands,
            "round": self.round,
            "seq": self.seq,
            "phase": self.phase,
            "turn": self.on_clock(),
            "lead": self.players[self.lead].id,
            "table": self.table,
            "last": self.players[self.last].id if self.last is not None else None,
            "passed": list(self.passed),
            "actions": list(self.actions),
            "chop": self.chop,
            "declarer": self.players[self.declarer].id if self.declarer is not None else None,
            "result": self.result,
            "ready": list(self.readied),
            "winner": self.winner,
            "winners": list(self.winners),
            "commitment": self.root,
            "players": [{
                "id": p.id,
                "seat": p.seat,
                "count": len(p.cards),
                "points": p.points,
                "delta": p.delta,
                "won": p.won,
                "played": p.played,
                "left": p.left,
                # that someone decided is public; what they decided waits until everyone has
                "decided": p.said is not None,
                "said": p.said if p.id == viewer else None,
                "cards": list(p.cards) if p.id == viewer or done else None,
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


__all__ = ["Game", "SamError", "ORDER", "beats", "combo", "instant_win"]
