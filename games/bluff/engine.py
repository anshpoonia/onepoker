"""Bluff — the card game of shameless lying (a cousin of "Bullshit" / "Cheat").

Pure game logic: no I/O and no clocks. One ``Game`` plays one whole game.
Every public method either fully applies a legal move or raises
``BluffError`` and leaves the state untouched.

Rules (as played in India):
  * The whole deck is dealt out evenly. Whatever doesn't divide evenly is put
    aside face down, unseen, for the whole game (5 players: 10 cards each and
    2 hidden).
  * Whoever holds the ace of spades leads first. If it's among the hidden
    cards, a random player leads.
  * The leader puts down any number of cards face down and names a rank
    ("three sevens"). They may be lying.
  * Play goes clockwise. On your turn you can put down more cards claiming the
    same rank, pass, or call "Bluff!" on the most recent play.
  * Pass once and you're out of the playing for the rest of that round: when
    your turn comes back you can only call "Bluff!" or pass again. (Otherwise
    you could pass early and sneak in late, since the last player to put
    cards down leads the next round.)
  * Bluff called: the challenged cards are flipped. If they were all the
    claimed rank, the caller picks up the whole pile and the honest player
    leads next. If not, the liar picks up the pile and the caller leads next.
  * If everyone passes all the way round to whoever played last, the pile is
    discarded unseen and that player leads a fresh round with any rank.
  * Empty your hand to get out. Your final play still has to survive: you're
    out once someone plays on top of it, everyone passes it round, or a bluff
    call shows it was honest. Caught lying, you pick up the pile instead.
  * Either the first player out wins, or play continues until one player is
    left holding cards (finishing order gives the placings).
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import asdict, dataclass, field

from felt import fairness
from felt.cards import RANK_VALUE, RANKS, SUITS, is_full_deck, shuffled_deck

PLURAL = {"2": "twos", "3": "threes", "4": "fours", "5": "fives", "6": "sixes", "7": "sevens", "8": "eights",
          "9": "nines", "T": "tens", "J": "jacks", "Q": "queens", "K": "kings", "A": "aces"}
SINGLE = {"2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight",
          "9": "nine", "T": "ten", "J": "jack", "Q": "queen", "K": "king", "A": "ace"}
ORDINAL = {1: "1st", 2: "2nd", 3: "3rd"}
ACE_OF_SPADES = "As"


class BluffError(Exception):
    """Raised for an illegal move. The game state is unchanged."""


def claim_text(n: int, rank: str) -> str:
    return f"one {SINGLE[rank]}" if n == 1 else f"{n} {PLURAL[rank]}"


def ordinal(n: int) -> str:
    return ORDINAL.get(n, f"{n}th")


def sort_cards(cards) -> list[str]:
    return sorted(cards, key=lambda c: (RANK_VALUE[c[0]], SUITS.index(c[1])))


@dataclass
class Seat:
    id: str
    seat: int
    cards: list = field(default_factory=list)
    place: int | None = None  # finishing position (1 = first out)
    left: bool = False


@dataclass
class Game:
    players: list[Seat]
    play_to_last: bool = True
    phase: str = "play"  # play | reveal | over
    turn: int | None = None  # index of the player to act
    rank: str | None = None  # the rank everyone claims this round (None: the leader picks)
    pile: list = field(default_factory=list)  # this round's plays: {"pid", "cards", "rank"}
    actions: list = field(default_factory=list)  # this round, public: {"pid", "act", "n"?, "rank"?}
    last: int | None = None  # index of whoever made the latest play
    passes: int = 0  # consecutive passes since the latest play
    passed: list = field(default_factory=list)  # pids who passed this round: they may only call or pass now
    round: int = 0
    seq: int = 0
    reveal: dict | None = None  # the latest bluff call, while it's on display
    lead_next: int | None = None
    places: list = field(default_factory=list)  # pids in finishing order
    winner: str | None = None
    hidden: list = field(default_factory=list)  # leftover cards dealt to nobody
    burned: int = 0  # cards discarded unseen after full circles of passes
    gone: int = 0  # cards that left the game with departing players
    first: str | None = None
    ace_led: bool = True  # False if the ace of spades was hidden and the leader was drawn at random
    deck: list = field(default_factory=list)
    salts: list = field(default_factory=list)
    hashes: list = field(default_factory=list)
    root: str = ""
    log: list = field(default_factory=list)  # drained by the room

    # ---------------------------------------------------------------- setup

    @classmethod
    def start(cls, entrants, play_to_last=True, rng=None, deck=None) -> "Game":
        """``entrants`` is a list of ``(pid, seat)``; players sit in seat order."""
        n = len(entrants)
        if not 2 <= n <= 26:
            raise BluffError("Bluff needs 2 to 26 players")
        rng = rng or random.SystemRandom()
        deck = list(deck) if deck is not None else shuffled_deck(rng)
        if not is_full_deck(deck):
            raise BluffError("Bad deck")
        players = [Seat(id=pid, seat=seat) for pid, seat in sorted(entrants, key=lambda e: e[1])]
        if len({p.id for p in players}) != n:
            raise BluffError("Duplicate player")
        per = 52 // n
        dealt = per * n
        for pos in range(dealt):  # deal one at a time, round the table
            players[pos % n].cards.append(deck[pos])
        for p in players:
            p.cards = sort_cards(p.cards)
        salts, hashes, root = fairness.commit(deck)
        g = cls(players=players, play_to_last=play_to_last, hidden=deck[dealt:], deck=deck,
                salts=salts, hashes=hashes, root=root)
        holder = next((i for i, p in enumerate(players) if ACE_OF_SPADES in p.cards), None)
        g.ace_led = holder is not None
        lead = holder if holder is not None else rng.randrange(n)
        g.first = players[lead].id
        hidden = f" · {len(g.hidden)} hidden" if g.hidden else ""
        g._log(f"Dealt {per} cards each{hidden}", kind="system")
        if g.ace_led:
            g._log("has the A♠ and leads", pid=g.first, kind="system")
        else:
            g._log("The A♠ is among the hidden cards — {" + g.first + "} was drawn to lead", kind="system")
        g._new_round(lead)
        return g

    def _new_round(self, lead: int) -> None:
        self.round += 1
        self.phase = "play"
        self.rank = None
        self.pile = []
        self.actions = []
        self.last = None
        self.passes = 0
        self.passed = []
        self.reveal = None
        self.lead_next = None
        self.turn = lead
        self.seq += 1
        self._log(f"Round {self.round} · {{{self.players[lead].id}}} leads", kind="hand")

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

    def player(self, pid) -> Seat | None:
        i = self.index(pid)
        return None if i is None else self.players[i]

    def _in_game(self, i: int) -> bool:
        p = self.players[i]
        return not p.left and p.place is None

    def _can_turn(self, i: int) -> bool:
        return self._in_game(i) and len(self.players[i].cards) > 0

    def _pending(self, i: int | None) -> bool:
        """Out of cards, but their last play could still be challenged."""
        return i is not None and self._in_game(i) and not self.players[i].cards

    def _next_turn(self, i: int, include_self: bool = False) -> int | None:
        n = len(self.players)
        for k in range(0 if include_self else 1, n + 1):
            j = (i + k) % n
            if self._can_turn(j):
                return j
        return None

    def _responders(self) -> int:
        return sum(1 for j in range(len(self.players)) if self._can_turn(j) and j != self.last)

    def _callable(self) -> bool:
        return (self.phase == "play" and self.last is not None and bool(self.pile)
                and not self.players[self.last].left)

    def pile_count(self) -> int:
        return sum(len(p["cards"]) for p in self.pile)

    def total_cards(self) -> int:
        return (sum(len(p.cards) for p in self.players) + self.pile_count() + len(self.hidden)
                + self.burned + self.gone)

    def _require_turn(self, pid) -> int:
        if self.phase != "play":
            raise BluffError("Hold on — the round is being settled")
        idx = self.index(pid)
        if idx is None or not self._in_game(idx):
            raise BluffError("You're not in this game")
        if idx != self.turn:
            raise BluffError("It's not your turn")
        return idx

    def legal(self, idx: int) -> dict:
        passed = self.players[idx].id in self.passed
        return {
            "lead": self.rank is None,
            "rank": self.rank,
            "max": 0 if passed else len(self.players[idx].cards),
            "play": not passed,
            "passed": passed,
            "call": self._callable() and self.last != idx,
            "pass": self.rank is not None,
            "seq": self.seq,
            "round": self.round,
        }

    # ---------------------------------------------------------------- moves

    def play(self, pid, cards, rank=None) -> None:
        idx = self._require_turn(pid)
        hand = self.players[idx].cards
        if not isinstance(cards, list) or not cards:
            raise BluffError("Pick at least one card to put down")
        if any(not isinstance(c, str) for c in cards) or len(set(cards)) != len(cards):
            raise BluffError("Those cards don't make sense")
        if any(c not in hand for c in cards):
            raise BluffError("You don't have those cards")
        if self.rank is not None and pid in self.passed:
            raise BluffError("You passed this round — now you can only call bluff or pass")
        if self.rank is None:
            if rank not in PLURAL:
                raise BluffError("Say which rank you're putting down")
        else:
            if rank is not None and rank != self.rank:
                raise BluffError(f"This round is {PLURAL[self.rank]} — you can only claim {PLURAL[self.rank]}")
            rank = self.rank
        prev = self.last
        for c in cards:
            hand.remove(c)
        self.rank = rank
        self.pile.append({"pid": pid, "cards": list(cards), "rank": rank})
        self.actions.append({"pid": pid, "act": "play", "n": len(cards), "rank": rank})
        self._log(f"puts down {claim_text(len(cards), rank)}", pid=pid, claim=[len(cards), rank])
        if prev is not None and prev != idx and self._pending(prev):
            self._finish(prev)  # someone played on top: their last play stands
        self.last = idx
        self.passes = 0
        self.seq += 1
        if not hand:
            self._log("is down to zero cards — will anyone call it?", pid=pid, kind="warn")
        if self._check_over():
            return
        self.turn = self._next_turn(idx)
        if self.turn is None:  # nobody left who could respond
            self._close_round()

    def pass_turn(self, pid) -> None:
        idx = self._require_turn(pid)
        if self.rank is None:
            raise BluffError("You're leading — put down at least one card")
        self.passes += 1
        if pid not in self.passed:
            self.passed.append(pid)
        self.actions.append({"pid": pid, "act": "pass"})
        self._log("passes", pid=pid, kind="pass")
        self.seq += 1
        if self.passes >= self._responders():
            self._close_round()
            return
        self.turn = self._next_turn(idx)

    def call_bluff(self, pid) -> dict:
        idx = self._require_turn(pid)
        if not self._callable():
            raise BluffError("There's nothing to call")
        if self.last == idx:
            raise BluffError("You can't call your own play")
        play = self.pile[-1]
        accused = self.last
        liar = self.players[accused]
        truthful = all(c[0] == play["rank"] for c in play["cards"])
        taker = idx if truthful else accused
        everything = [c for p in self.pile for c in p["cards"]]
        self.players[taker].cards = sort_cards(self.players[taker].cards + everything)
        self.reveal = {
            "caller": pid,
            "player": liar.id,
            "cards": list(play["cards"]),
            "rank": play["rank"],
            "truthful": truthful,
            "taker": self.players[taker].id,
            "count": len(everything),
        }
        self._log(f"calls bluff on {{{liar.id}}}!", pid=pid, kind="call")
        verdict = "told the truth" if truthful else "was bluffing!"
        self._log(f"{verdict} — claimed {claim_text(len(play['cards']), play['rank'])}:", pid=liar.id,
                  kind="street", cards=list(play["cards"]))
        self._log(f"picks up {len(everything)} card{'s' if len(everything) != 1 else ''}", pid=self.players[taker].id,
                  kind="lose")
        self.pile = []
        self.rank = None
        self.last = None
        self.passes = 0
        if truthful and self._pending(accused):
            self._finish(accused)
            lead = self._next_turn(accused)
        else:
            lead = accused if truthful else idx
        self.lead_next = lead
        self.phase = "reveal"
        self.turn = None
        self.seq += 1
        return self.reveal

    def _close_round(self) -> None:
        n = self.pile_count()
        L = self.last
        self.burned += n
        self._log(f"Everyone passed — {n} card{'s' if n != 1 else ''} go to the discard pile, unseen", kind="street")
        self.pile = []
        self.rank = None
        self.passes = 0
        if self._pending(L):
            self._finish(L)
        self.last = None
        if self._check_over():
            return
        if L is not None:
            lead = L if self._can_turn(L) else self._next_turn(L)
        else:
            lead = self._next_turn(self.turn or 0, include_self=True)
        self._new_round(lead)

    def advance(self, rng=None) -> None:
        """Leave the bluff-call reveal and start the next round."""
        if self.phase != "reveal":
            raise BluffError("Nothing to continue")
        self.phase = "play"
        if self._check_over():
            return
        lead = self.lead_next
        if lead is None:
            lead = self._next_turn(0, include_self=True)
        elif not self._can_turn(lead):
            lead = self._next_turn(lead)
        self._new_round(lead)

    def _finish(self, i: int) -> None:
        p = self.players[i]
        p.place = len(self.places) + 1
        self.places.append(p.id)
        self._log(f"is out of cards — finishes {ordinal(p.place)}!", pid=p.id, kind="win")

    def _check_over(self) -> bool:
        remaining = [i for i in range(len(self.players)) if self._in_game(i)]
        if len(remaining) > 1 and (self.play_to_last or not self.places):
            return False
        if len(remaining) == 1 and not self._pending(remaining[0]):
            self._finish_last(remaining[0])
        elif len(remaining) == 1:
            self._finish(remaining[0])
        self.phase = "over"
        self.turn = None
        self.winner = self.places[0] if self.places else None
        self.seq += 1
        return True

    def _finish_last(self, i: int) -> None:
        p = self.players[i]
        p.place = len(self.places) + 1
        self.places.append(p.id)
        if p.place > 1:
            self._log(f"is left holding {len(p.cards)} card{'s' if len(p.cards) != 1 else ''} — last place",
                      pid=p.id, kind="lose")

    # ---------------------------------------------------------- departures

    def remove(self, pid, rng=None) -> bool:
        """A player left. Their cards leave the game (unseen)."""
        idx = self.index(pid)
        if idx is None or self.phase == "over" or not self._in_game(idx):
            return False
        p = self.players[idx]
        self.gone += len(p.cards)
        p.cards = []
        p.left = True
        self.seq += 1
        if self.phase == "reveal":
            if self.lead_next == idx:
                self.lead_next = self._next_turn(idx)
            return True
        if self.last == idx:  # their play is on top and can't be challenged any more: void the round
            n = self.pile_count()
            self.burned += n
            self.pile = []
            self.rank = None
            self.last = None
            self.passes = 0
            if n:
                self._log(f"The pile ({n} card{'s' if n != 1 else ''}) is discarded", kind="street")
            if self._check_over():
                return True
            lead = self.turn if self.turn is not None and self.turn != idx and self._can_turn(self.turn) \
                else self._next_turn(idx)
            self._new_round(lead)
            return True
        if self._check_over():
            return True
        if self.turn == idx:
            self.turn = self._next_turn(idx)
        if self.rank is not None and self.last is not None and self.passes >= self._responders():
            self._close_round()
        elif self.turn is None:
            self._close_round()
        return True

    # ---------------------------------------------------------- automation

    def auto_move(self) -> str:
        """A safe move for whoever is on the clock: lead honestly with the rank
        we hold most of, otherwise pass."""
        idx = self.turn
        p = self.players[idx]
        if self.rank is None:
            counts = Counter(c[0] for c in p.cards)
            rank = max(counts, key=lambda r: (counts[r], -RANK_VALUE[r]))
            self.play(p.id, [c for c in p.cards if c[0] == rank], rank)
            return "play"
        self.pass_turn(p.id)
        return "pass"

    # ------------------------------------------------- MatchRoom interface

    def on_clock(self):
        return self.players[self.turn].id if self.phase == "play" and self.turn is not None else None

    def between(self) -> bool:
        return self.phase == "reveal"

    def is_playing(self, pid) -> bool:
        i = self.index(pid)
        return i is not None and self._in_game(i)

    def has_player(self, pid) -> bool:
        return self.index(pid) is not None

    def legal_for(self, pid):
        idx = self.index(pid)
        if self.phase != "play" or idx is None or idx != self.turn:
            return None
        return self.legal(idx)

    def abort(self) -> None:
        self.phase = "over"
        self.turn = None
        self.winner = None
        self.seq += 1

    def placings(self) -> list[str]:
        placed = [p for p in self.players if p.place is not None]
        rest = [p for p in self.players if p.place is None]
        placed.sort(key=lambda p: p.place)
        rest.sort(key=lambda p: (p.left, len(p.cards)))
        return [p.id for p in placed + rest]

    # ---------------------------------------------------------------- views

    def fairness_reveal(self) -> dict:
        revealed = [{"pos": i, "card": c, "salt": s} for i, (c, s) in enumerate(zip(self.deck, self.salts))]
        return {"root": self.root, "hashes": list(self.hashes), "revealed": revealed}

    def view(self, viewer=None) -> dict:
        players = []
        for p in self.players:
            players.append({
                "id": p.id,
                "seat": p.seat,
                "count": len(p.cards),
                "place": p.place,
                "left": p.left,
                "cards": list(p.cards) if p.id == viewer or self.phase == "over" else None,
            })
        out = {
            "round": self.round,
            "phase": self.phase,
            "turn": self.players[self.turn].id if self.turn is not None else None,
            "rank": self.rank,
            "actions": list(self.actions),
            "passed": list(self.passed),
            "pile": self.pile_count(),
            "last": self.players[self.last].id if self.last is not None else None,
            "reveal": self.reveal,
            "places": list(self.places),
            "winner": self.winner,
            "seq": self.seq,
            "players": players,
            "hidden_count": len(self.hidden),
            "burned": self.burned,
            "first": self.first,
            "ace_led": self.ace_led,
            "play_to_last": self.play_to_last,
            "commitment": self.root,
        }
        if self.phase == "over":
            out["hidden"] = list(self.hidden)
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


__all__ = ["Game", "BluffError", "PLURAL", "SINGLE", "RANKS", "claim_text"]
