"""Contract bridge: one game of Chicago (4 deals by default).

Pure game logic: no I/O, no clocks. Seats hold a player id or a robot id
("bot:0".."bot:3"); robots (and anyone who times out) are played by
``bot.py``, which only ever sees what that seat may see.

A deal: auction → declarer's left-hand opponent leads → dummy goes face up
→ declarer plays both hands → 13 tricks → scored. Passed-out deals are
re-dealt by the same dealer (Chicago). After the last deal the side with
more points wins the game.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

from felt import fairness
from felt.cards import shuffled_deck

from . import bot
from .rules import (SEAT_NAMES, auction_state, call_text, contract_of, contract_text, legal_calls, legal_cards,
                    partner, score, side, sort_hand, trick_winner, vulnerability)


class BridgeError(Exception):
    """Raised for an illegal call or card. Nothing changes."""


def bot_id(seat: int) -> str:
    return f"bot:{seat}"


def is_bot(pid) -> bool:
    return isinstance(pid, str) and pid.startswith("bot:")


@dataclass
class Deal:
    number: int  # deal number within the game (1..deals)
    dealer: int
    vul: list
    hands: list  # remaining cards per seat
    original: list  # as dealt
    deck: list
    salts: list
    hashes: list
    root: str
    calls: list = field(default_factory=list)  # {"seat", "call"}
    contract: dict | None = None
    turn: int = 0
    trick: list = field(default_factory=list)  # {"seat", "card"}
    tricks: list = field(default_factory=list)  # {"leader", "cards": [...], "winner"}
    won: list = field(default_factory=lambda: [0, 0])  # tricks by side (NS, EW)
    dummy_shown: bool = False
    result: dict | None = None

    @property
    def declarer(self):
        return self.contract["declarer"] if self.contract else None

    @property
    def dummy(self):
        return partner(self.contract["declarer"]) if self.contract else None


@dataclass
class Match:
    seat_ids: list  # 4 ids: player ids or robots
    deals: int = 4
    first_dealer: int = 0
    phase: str = "auction"  # auction | play | between | over
    deal: Deal | None = None
    deal_no: int = 0
    round: int = 0  # bumps on every deal, re-deals included
    seq: int = 0
    totals: list = field(default_factory=lambda: [0, 0])
    history: list = field(default_factory=list)
    winner: str | None = None
    winner_side: int | None = None
    log: list = field(default_factory=list)

    # ---------------------------------------------------------------- setup

    @classmethod
    def start(cls, seat_ids, deals=4, rng=None, first_dealer=None) -> "Match":
        if len(seat_ids) != 4:
            raise BridgeError("Bridge needs four seats")
        rng = rng or random.SystemRandom()
        m = cls(seat_ids=list(seat_ids), deals=deals,
                first_dealer=rng.randrange(4) if first_dealer is None else first_dealer)
        m._new_deal(rng)
        return m

    def _new_deal(self, rng, redeal: bool = False, deck=None) -> None:
        if not redeal:
            self.deal_no += 1
        self.round += 1
        dealer = (self.first_dealer + self.deal_no - 1) % 4
        deck = list(deck) if deck is not None else shuffled_deck(rng)
        hands = [[] for _ in range(4)]
        for pos, card in enumerate(deck):  # one at a time, starting left of the dealer
            hands[(dealer + 1 + pos) % 4].append(card)
        hands = [sort_hand(h) for h in hands]
        salts, hashes, root = fairness.commit(deck)
        self.deal = Deal(number=self.deal_no, dealer=dealer, vul=vulnerability(self.deal_no, dealer), hands=hands,
                         original=[list(h) for h in hands], deck=deck, salts=salts, hashes=hashes, root=root,
                         turn=dealer)
        self.phase = "auction"
        self.seq += 1
        v = self.deal.vul
        vul = "both sides" if all(v) else "nobody" if not any(v) else ("North–South" if v[0] else "East–West")
        again = " (re-deal)" if redeal else ""
        self._log(f"Deal {self.deal_no} of {self.deals}{again} · {SEAT_NAMES[dealer]} deals · vulnerable: {vul}",
                  kind="hand")

    def _log(self, text, kind="action", pid=None, **extra):
        e = {"text": text, "kind": kind}
        if pid:
            e["pid"] = pid
        e.update(extra)
        self.log.append(e)

    # ---------------------------------------------------------------- seats

    def seat_of(self, pid):
        for i, s in enumerate(self.seat_ids):
            if s == pid:
                return i
        return None

    def controller(self, seat: int) -> int:
        """Declarer plays the dummy's cards."""
        d = self.deal
        if self.phase == "play" and d.contract and seat == d.dummy:
            return d.declarer
        return seat

    def on_clock(self):
        if self.phase not in ("auction", "play"):
            return None
        return self.seat_ids[self.controller(self.deal.turn)]

    def _actor(self, pid) -> int:
        if self.phase not in ("auction", "play"):
            raise BridgeError("Hold on — the deal is being scored")
        if self.on_clock() != pid:
            raise BridgeError("It's not your turn")
        return self.deal.turn

    def visible(self, seat: int | None) -> dict:
        """Hands a seat may look at: its own, and the dummy once it's face up."""
        d = self.deal
        out = {}
        if seat is not None:
            out[seat] = d.hands[seat]
        if d.dummy_shown:
            out[d.dummy] = d.hands[d.dummy]
        return out

    # ---------------------------------------------------------------- auction

    def call(self, pid, call) -> None:
        seat = self._actor(pid)
        if self.phase != "auction":
            raise BridgeError("The auction is over")
        if call not in legal_calls(self.deal.calls, seat):
            raise BridgeError("That call isn't allowed here")
        d = self.deal
        d.calls.append({"seat": seat, "call": call})
        verb = {"P": "passes", "X": "doubles", "XX": "redoubles"}.get(call, f"bids {call_text(call)}")
        self._log(verb, pid=pid, kind="pass" if call == "P" else "call")
        self.seq += 1
        state = auction_state(d.calls)
        if state == "passed":
            d.result = {"passed": True, "score": [0, 0]}
            self.phase = "between"
            self._log("All four passed — the same dealer re-deals", kind="street")
        elif state == "done":
            d.contract = contract_of(d.calls)
            d.turn = (d.declarer + 1) % 4
            self.phase = "play"
            need = d.contract["level"] + 6
            self._log(f"Contract: {contract_text(d.contract)} — needs {need} tricks", kind="street")
        else:
            d.turn = (seat + 1) % 4

    # ---------------------------------------------------------------- play

    def play(self, pid, card) -> None:
        seat = self._actor(pid)
        if self.phase != "play":
            raise BridgeError("The auction isn't over yet")
        d = self.deal
        hand = d.hands[seat]
        if not isinstance(card, str) or card not in hand:
            raise BridgeError("That card isn't in the hand")
        if card not in legal_cards(hand, d.trick):
            raise BridgeError("You must follow suit")
        hand.remove(card)
        d.trick.append({"seat": seat, "card": card})
        if not d.dummy_shown and not d.tricks:
            d.dummy_shown = True
            self._log(f"Opening lead by {SEAT_NAMES[seat]}; {SEAT_NAMES[d.dummy]}'s hand goes face up as dummy",
                      kind="system")
        self.seq += 1
        if len(d.trick) == 4:
            w = trick_winner(d.trick, d.contract["strain"])["seat"]
            d.tricks.append({"leader": d.trick[0]["seat"], "cards": d.trick, "winner": w})
            d.won[side(w)] += 1
            d.trick = []
            d.turn = w
            if len(d.tricks) == 13:
                self._score_deal()
        else:
            d.turn = (seat + 1) % 4

    def _score_deal(self) -> None:
        d = self.deal
        k = d.contract
        decl_side = side(k["declarer"])
        made = d.won[decl_side]
        pts = score(k["level"], k["strain"], k["doubled"], d.vul[decl_side], made)
        sc = [0, 0]
        if pts >= 0:
            sc[decl_side] = pts
        else:
            sc[1 - decl_side] = -pts
        self.totals[0] += sc[0]
        self.totals[1] += sc[1]
        need = k["level"] + 6
        diff = made - need
        verdict = "made it exactly" if diff == 0 else f"made {diff} overtrick{'s' if diff != 1 else ''}" if diff > 0 \
            else f"went down {-diff}"
        d.result = {"passed": False, "tricks": made, "need": need, "score": sc, "diff": diff}
        self.history.append({"deal": d.number, "dealer": d.dealer, "vul": d.vul, "contract": dict(k),
                             "tricks": made, "score": sc})
        self._log(f"{contract_text(k)}: {made} tricks — {verdict}. "
                  f"{'North–South' if sc[0] else 'East–West'} +{max(sc):,}", kind="win")
        self.phase = "between"
        self.seq += 1

    def advance(self, rng=None) -> None:
        if self.phase != "between":
            raise BridgeError("Nothing to continue")
        rng = rng or random.SystemRandom()
        passed = bool(self.deal.result and self.deal.result.get("passed"))
        if not passed and self.deal_no >= self.deals:
            self.phase = "over"
            ns, ew = self.totals
            self.winner_side = 0 if ns > ew else 1 if ew > ns else None
            if self.winner_side is not None:
                self.winner = next((p for i, p in enumerate(self.seat_ids)
                                    if side(i) == self.winner_side and not is_bot(p)), None)
            self.seq += 1
            return
        self._new_deal(rng, redeal=passed)

    # ---------------------------------------------------------- robots & departures

    def auto_move(self) -> None:
        """The robot (or a timed-out player's stand-in) makes this move."""
        d = self.deal
        seat = d.turn
        pid = self.on_clock()
        if self.phase == "auction":
            c, _ = bot.choose_call(d.hands[seat], seat, d.calls)
            self.call(pid, c)
        elif self.phase == "play":
            self.play(pid, bot.choose_card(self._bot_view(seat)))

    def _bot_view(self, seat: int) -> dict:
        d = self.deal
        ctrl = self.controller(seat)
        return {"seat": seat, "hand": list(d.hands[seat]), "visible": self.visible(ctrl), "trick": list(d.trick),
                "tricks": list(d.tricks), "strain": d.contract["strain"], "declarer": d.declarer, "dummy": d.dummy}

    def hint(self, pid) -> dict | None:
        """What the robot would do in this player's shoes (only their own information)."""
        if self.on_clock() != pid:
            return None
        d = self.deal
        seat = d.turn
        if self.phase == "auction":
            c, why = bot.choose_call(d.hands[seat], seat, d.calls)
            return {"call": c, "why": why}
        return {"card": bot.choose_card(self._bot_view(seat))}

    def remove(self, pid, rng=None) -> bool:
        i = self.seat_of(pid)
        if i is None:
            return False
        self.seat_ids[i] = bot_id(i)
        self.seq += 1
        return True

    def sit(self, pid, seat: int) -> None:
        old = self.seat_of(pid)
        if old is not None:
            self.seat_ids[old] = bot_id(old)
        self.seat_ids[seat] = pid
        self.seq += 1

    # ------------------------------------------------- MatchRoom interface

    def between(self) -> bool:
        return self.phase == "between"

    def is_playing(self, pid) -> bool:
        return self.seat_of(pid) is not None

    def has_player(self, pid) -> bool:
        return self.seat_of(pid) is not None

    def legal_for(self, pid):
        if self.on_clock() != pid:
            return None
        d = self.deal
        if self.phase == "auction":
            return {"kind": "call", "seat": d.turn, "calls": legal_calls(d.calls, d.turn), "seq": self.seq,
                    "round": self.round}
        return {"kind": "play", "seat": d.turn, "cards": legal_cards(d.hands[d.turn], d.trick), "seq": self.seq,
                "round": self.round}

    def abort(self) -> None:
        self.phase = "over"
        self.winner = None
        self.winner_side = None
        self.seq += 1

    def placings(self) -> list:
        return [p for p in self.seat_ids if not is_bot(p)]

    # ---------------------------------------------------------------- views

    def view(self, viewer=None) -> dict:
        d = self.deal
        me = self.seat_of(viewer)
        reveal_all = self.phase in ("between", "over")
        vis = self.visible(me)
        hands = []
        for i in range(4):
            cards = None
            if reveal_all:
                cards = list(d.original[i])
            elif i in vis:
                cards = list(d.hands[i])
            hands.append({"count": len(d.hands[i]), "cards": cards})
        explained = bot.explain_all(d.calls)
        out = {
            "phase": self.phase,
            "seq": self.seq,
            "round": self.round,
            "deals": self.deals,
            "deal_no": self.deal_no,
            "me": me,
            "seats": [{"id": p, "bot": is_bot(p)} for p in self.seat_ids],
            "totals": list(self.totals),
            "history": list(self.history),
            "winner_side": self.winner_side,
            "deal": {
                "number": d.number,
                "dealer": d.dealer,
                "vul": list(d.vul),
                "calls": [{**c, "why": w} for c, w in zip(d.calls, explained)],
                "contract": dict(d.contract) if d.contract else None,
                "declarer": d.declarer,
                "dummy": d.dummy,
                "dummy_shown": d.dummy_shown,
                "turn": d.turn if self.phase in ("auction", "play") else None,
                "trick": list(d.trick),
                "last_trick": d.tricks[-1] if d.tricks else None,
                "tricks_played": len(d.tricks),
                "won": list(d.won),
                "hands": hands,
                "result": d.result,
                "commitment": d.root,
            },
        }
        if reveal_all:
            out["deal"]["played"] = [t["cards"] for t in d.tricks]
            out["deal"]["fairness"] = {"root": d.root, "hashes": list(d.hashes),
                                       "revealed": [{"pos": i, "card": c, "salt": s}
                                                    for i, (c, s) in enumerate(zip(d.deck, d.salts))]}
        return out

    # ---------------------------------------------------------- persistence

    def to_dict(self) -> dict:
        d = asdict(self)
        d["log"] = []
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "Match":
        data = dict(data)
        data["deal"] = Deal(**data["deal"]) if data.get("deal") else None
        return cls(**data)
