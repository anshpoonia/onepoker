"""Blackjack against the house: the shoe and one round of play.

Pure game logic: no I/O and no clocks. Every public method either fully
applies a legal move or raises ``BlackjackError`` and leaves the state
untouched.

Rules (standard American casino blackjack):
  * A shoe of 1–8 decks, reshuffled once the cut card is reached
    (the host's "penetration"). Cards seen since the shuffle stay seen, so
    card counting works exactly like it does in a casino.
  * Each player bets, then gets two cards face up. The dealer gets one up and
    one face down (the hole card).
  * Dealer shows an ace: insurance is offered (half the bet, pays 2:1).
    Dealer shows an ace or a ten: the dealer peeks, and a dealer blackjack
    ends the round at once (player blackjacks push, everything else loses).
  * Players act in seat order: hit, stand, double (any first two cards, one
    more card), split (two cards of equal value, up to 4 hands, double after
    split allowed; split aces get one card each), and optional late surrender.
  * The dealer then reveals and draws to 17, standing on soft 17 (or hitting
    it, if the host chose H17).
  * Blackjack pays 3:2 (rounded down to whole chips), wins pay 1:1, ties push.
    A 21 made after a split is not a blackjack.
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import asdict, dataclass, field

from felt import fairness
from felt.cards import RANKS, full_deck

HI_LO = {"2": 1, "3": 1, "4": 1, "5": 1, "6": 1, "7": 0, "8": 0, "9": 0, "T": -1, "J": -1, "Q": -1, "K": -1, "A": -1}
DECK_CHOICES = (1, 2, 4, 6, 8)
MAX_HANDS = 4
DEFAULT_RULES = {"h17": False, "surrender": False, "das": True, "max_hands": MAX_HANDS, "bj_num": 3, "bj_den": 2}


class BlackjackError(Exception):
    """Raised for an illegal move. The round is unchanged."""


def points(card: str) -> int:
    r = card[0]
    if r == "A":
        return 1
    if r in "TJQK":
        return 10
    return int(r)


def hand_value(cards) -> tuple[int, bool]:
    """(best total, soft?) — an ace counts 11 when that doesn't bust."""
    total = sum(points(c) for c in cards)
    if any(c[0] == "A" for c in cards) and total + 10 <= 21:
        return total + 10, True
    return total, False


def is_natural(cards, split=False) -> bool:
    return not split and len(cards) == 2 and hand_value(cards)[0] == 21


def pretty(card: str) -> str:
    return ("10" if card[0] == "T" else card[0]) + {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}[card[1]]


# ===================================================================== shoe

@dataclass
class Shoe:
    decks: int
    penetration: int  # percent of the shoe dealt before the cut card
    cards: list
    pos: int = 0
    number: int = 1
    salts: list = field(default_factory=list)
    hashes: list = field(default_factory=list)
    root: str = ""
    composition: dict = field(default_factory=dict)  # rank -> how many of it this shoe started with
    seen: dict = field(default_factory=dict)  # rank -> how many have been shown face up since the shuffle
    retired: list = field(default_factory=list)  # reveals of finished shoes, for the room to publish

    @classmethod
    def fresh(cls, decks: int, penetration: int = 75, rng=None, number: int = 1, exclude=()) -> "Shoe":
        if decks not in DECK_CHOICES:
            raise BlackjackError(f"A shoe has {', '.join(map(str, DECK_CHOICES))} decks")
        cards = full_deck() * decks
        for c in exclude:  # cards still on the table when an emergency shuffle happens
            cards.remove(c)
        (rng or random.SystemRandom()).shuffle(cards)
        salts, hashes, root = fairness.commit(cards)
        comp = Counter(c[0] for c in cards)
        return cls(decks=decks, penetration=penetration, cards=cards, number=number, salts=salts, hashes=hashes,
                   root=root, composition=dict(comp), seen={})

    @property
    def cut(self) -> int:
        return max(1, int(len(self.cards) * self.penetration / 100))

    @property
    def due(self) -> bool:
        return self.pos >= self.cut

    @property
    def remaining(self) -> int:
        return len(self.cards) - self.pos

    def draw(self, in_play=()) -> tuple[str, int, int]:
        """Next card: (card, shoe number, position)."""
        if self.pos >= len(self.cards):  # ran dry mid-round: shuffle everything not on the table
            self.replace(exclude=in_play)
        card = self.cards[self.pos]
        pos = self.pos
        self.pos += 1
        return card, self.number, pos

    def replace(self, rng=None, exclude=()) -> None:
        """Retire this shoe (its full order is published) and start a fresh one."""
        self.retired.append(self.reveal())
        new = Shoe.fresh(self.decks, self.penetration, rng=rng, number=self.number + 1, exclude=exclude)
        retired = self.retired
        self.__dict__.update(new.__dict__)
        self.retired = retired

    def expose(self, card: str) -> None:
        self.seen[card[0]] = self.seen.get(card[0], 0) + 1

    def reveal(self) -> dict:
        return {"number": self.number, "root": self.root, "cards": list(self.cards), "salts": list(self.salts),
                "dealt": self.pos}

    def running_count(self) -> int:
        return sum(HI_LO[r] * n for r, n in self.seen.items())

    def unseen(self) -> dict:
        """What's left from a player's point of view (includes the hole card)."""
        return {r: self.composition.get(r, 0) - self.seen.get(r, 0) for r in RANKS}

    def view(self, helper: bool) -> dict:
        out = {"number": self.number, "decks": self.decks, "size": len(self.cards), "remaining": self.remaining,
               "cut": self.cut, "pos": self.pos, "penetration": self.penetration, "root": self.root}
        if helper:
            unseen = sum(self.unseen().values())
            decks_left = max(0.25, unseen / 52)
            rc = self.running_count()
            out.update({"running": rc, "true": round(rc / decks_left, 1), "unseen": self.unseen()})
        return out

    def to_dict(self) -> dict:
        d = asdict(self)
        d["retired"] = []
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "Shoe":
        return cls(**data)


# ===================================================================== round

@dataclass
class Hand:
    cards: list
    bet: int
    doubled: bool = False
    split: bool = False
    split_aces: bool = False
    done: bool = False
    surrendered: bool = False
    result: str | None = None  # blackjack | win | push | lose | bust | surrender
    payout: int = 0  # chips returned at settlement, stake included


@dataclass
class Spot:
    id: str
    seat: int
    stack: int  # chips behind (not on the table)
    start: int  # stack before this round's bet
    hands: list
    insurance: int = 0
    insured: bool | None = False  # None while the insurance decision is open
    insurance_payout: int = 0


@dataclass
class Round:
    number: int
    spots: list
    rules: dict
    dealer: list = field(default_factory=list)
    hole: list | None = None  # [shoe, pos] of the face-down card until it's shown
    hole_shown: bool = False
    dealer_bj: bool | None = None
    peeked: bool = False
    phase: str = "deal"  # insurance | play | dealer | done | void
    turn: list | None = None  # [spot index, hand index]
    seq: int = 0
    dealt: list = field(default_factory=list)  # public cards: [shoe, pos, card]
    log: list = field(default_factory=list)
    shoe: Shoe | None = None  # attached by the room; not serialized with the round

    # ------------------------------------------------------------ deal

    @classmethod
    def start(cls, number: int, entrants, shoe: Shoe, rules: dict | None = None) -> "Round":
        """``entrants``: list of (pid, seat, stack, bet). Bets come out of the stacks."""
        if not entrants:
            raise BlackjackError("Nobody has bet")
        spots = []
        for pid, seat, stack, bet in sorted(entrants, key=lambda e: e[1]):
            if isinstance(bet, bool) or not isinstance(bet, int) or not 1 <= bet <= stack:
                raise BlackjackError("Bad bet")
            spots.append(Spot(id=pid, seat=seat, stack=stack - bet, start=stack, hands=[Hand(cards=[], bet=bet)]))
        r = cls(number=number, spots=spots, rules={**DEFAULT_RULES, **(rules or {})}, shoe=shoe)
        for _ in range(2):
            for s in r.spots:
                s.hands[0].cards.append(r._draw())
            if not r.dealer:
                r.dealer.append(r._draw())
            else:
                card, no, pos = r.shoe.draw(r.on_table())
                r.dealer.append(card)
                r.hole = [no, pos]
        r._log(f"Dealer shows {pretty(r.dealer[0])}", kind="hand")
        r._after_deal()
        return r

    def _draw(self) -> str:
        card, no, pos = self.shoe.draw(self.on_table())
        self.dealt.append([no, pos, card])
        self.shoe.expose(card)
        return card

    def on_table(self) -> list:
        return [c for s in self.spots for h in s.hands for c in h.cards] + list(self.dealer)

    def _log(self, text, kind="action", pid=None, **extra):
        e = {"text": text, "kind": kind}
        if pid:
            e["pid"] = pid
        e.update(extra)
        self.log.append(e)

    def _after_deal(self) -> None:
        up = self.dealer[0]
        if up[0] == "A":
            offered = False
            for s in self.spots:
                cost = s.hands[0].bet // 2
                if cost >= 1 and s.stack >= cost:
                    s.insured = None
                    offered = True
            if offered:
                self.phase = "insurance"
                self.seq += 1
                self._log("Insurance is open — it costs half your bet and pays 2:1", kind="system")
                return
            self._peek()
        elif points(up) == 10:
            self._peek()
        else:
            self._begin_play()

    # ------------------------------------------------------------ insurance

    def insure(self, pid, take: bool) -> None:
        s = self._spot(pid)
        if self.phase != "insurance" or s.insured is not None:
            raise BlackjackError("Insurance isn't on offer right now")
        if take:
            cost = s.hands[0].bet // 2
            if cost < 1 or s.stack < cost:
                raise BlackjackError("Not enough chips for insurance")
            s.stack -= cost
            s.insurance = cost
            s.insured = True
            self._log(f"takes insurance ({cost:,})", pid=pid)
        else:
            s.insured = False
        self.seq += 1
        if all(x.insured is not None for x in self.spots):
            self._peek()

    def close_insurance(self) -> None:
        """Insurance window timed out: everyone who didn't answer declines."""
        if self.phase != "insurance":
            return
        for s in self.spots:
            if s.insured is None:
                s.insured = False
        self.seq += 1
        self._peek()

    def _peek(self) -> None:
        self.peeked = True
        self.dealer_bj = is_natural(self.dealer)
        for s in self.spots:
            if s.insurance:
                s.insurance_payout = 3 * s.insurance if self.dealer_bj else 0
        if self.dealer_bj:
            self._show_hole()
            self._log("Dealer has blackjack!", kind="lose")
            self._settle()
            return
        self._log("Dealer checks: no blackjack", kind="system")
        if any(s.insurance for s in self.spots):
            self._log("Insurance bets lose", kind="system")
        self._begin_play()

    def _show_hole(self) -> None:
        if self.hole_shown:
            return
        self.hole_shown = True
        card = self.dealer[1]
        self.dealt.append([*self.hole, card])
        self.shoe.expose(card)
        self.hole = None

    # ------------------------------------------------------------ play

    def _begin_play(self) -> None:
        self.phase = "play"
        for s in self.spots:
            h = s.hands[0]
            if is_natural(h.cards):
                h.done = True
                self._log("has blackjack!", pid=s.id, kind="win")
        self.turn = [0, -1]
        self._advance()

    def _advance(self) -> None:
        """Move the turn to the next unfinished hand, or to the dealer."""
        si, hi = self.turn if self.turn else (0, -1)
        while si < len(self.spots):
            hands = self.spots[si].hands
            hi += 1
            while hi < len(hands):
                h = hands[hi]
                if not h.done and len(h.cards) == 1:  # second card for a split hand
                    h.cards.append(self._draw())
                    if hand_value(h.cards)[0] == 21:
                        h.done = True
                if not h.done:
                    self.turn = [si, hi]
                    self.seq += 1
                    return
                hi += 1
            si += 1
            hi = -1
        self.turn = None
        self.phase = "dealer"
        self.seq += 1

    def _spot(self, pid) -> Spot:
        for s in self.spots:
            if s.id == pid:
                return s
        raise BlackjackError("You're not in this round")

    def _current(self, pid) -> tuple[Spot, Hand]:
        if self.phase != "play" or self.turn is None:
            raise BlackjackError("It's not time to play")
        s = self.spots[self.turn[0]]
        if s.id != pid:
            raise BlackjackError("It's not your turn")
        return s, s.hands[self.turn[1]]

    def _label(self, s: Spot) -> str:
        return f" (hand {self.turn[1] + 1})" if len(s.hands) > 1 else ""

    def can_double(self, s: Spot, h: Hand) -> bool:
        return (len(h.cards) == 2 and not h.split_aces and (not h.split or self.rules["das"])
                and s.stack >= h.bet)

    def can_split(self, s: Spot, h: Hand) -> bool:
        return (len(h.cards) == 2 and points(h.cards[0]) == points(h.cards[1]) and not h.split_aces
                and len(s.hands) < self.rules["max_hands"] and s.stack >= h.bet)

    def can_surrender(self, s: Spot, h: Hand) -> bool:
        return bool(self.rules["surrender"]) and len(s.hands) == 1 and len(h.cards) == 2 and not h.split

    def hit(self, pid) -> None:
        s, h = self._current(pid)
        h.cards.append(self._draw())
        total, _ = hand_value(h.cards)
        label = self._label(s)
        if total > 21:
            h.done = True
            self._log(f"hits{label} and busts with {total}", pid=pid, kind="lose", cards=[h.cards[-1]])
        else:
            self._log(f"hits{label}: {total}", pid=pid, cards=[h.cards[-1]])
            if total == 21:
                h.done = True
        self.seq += 1
        if h.done:
            self._advance()

    def stand(self, pid) -> None:
        s, h = self._current(pid)
        h.done = True
        self._log(f"stands{self._label(s)} on {hand_value(h.cards)[0]}", pid=pid, kind="pass")
        self.seq += 1
        self._advance()

    def double(self, pid) -> None:
        s, h = self._current(pid)
        if not self.can_double(s, h):
            raise BlackjackError("You can't double this hand")
        s.stack -= h.bet
        h.bet *= 2
        h.doubled = True
        h.cards.append(self._draw())
        h.done = True
        total = hand_value(h.cards)[0]
        self._log(f"doubles{self._label(s)} to {h.bet:,} → {total}{' — bust' if total > 21 else ''}", pid=pid,
                  kind="lose" if total > 21 else "action", cards=[h.cards[-1]])
        self.seq += 1
        self._advance()

    def split(self, pid) -> None:
        s, h = self._current(pid)
        if not self.can_split(s, h):
            raise BlackjackError("You can't split this hand")
        s.stack -= h.bet
        aces = h.cards[0][0] == "A"
        first = Hand(cards=[h.cards[0]], bet=h.bet, split=True, split_aces=aces)
        second = Hand(cards=[h.cards[1]], bet=h.bet, split=True, split_aces=aces)
        i = self.turn[1]
        s.hands[i:i + 1] = [first, second]
        self._log(f"splits {pretty(first.cards[0])} {pretty(second.cards[0])}", pid=pid)
        first.cards.append(self._draw())
        if aces:  # one card each on split aces
            second.cards.append(self._draw())
            first.done = second.done = True
        elif hand_value(first.cards)[0] == 21:
            first.done = True
        self.seq += 1
        if first.done:
            self._advance()

    def surrender(self, pid) -> None:
        s, h = self._current(pid)
        if not self.can_surrender(s, h):
            raise BlackjackError("You can't surrender now")
        h.surrendered = True
        h.done = True
        self._log("surrenders — gets half the bet back", pid=pid, kind="pass")
        self.seq += 1
        self._advance()

    # ------------------------------------------------------------ dealer

    def _live(self) -> bool:
        """Does any hand still need the dealer to draw?"""
        for s in self.spots:
            for h in s.hands:
                if not h.surrendered and hand_value(h.cards)[0] <= 21 and not is_natural(h.cards, h.split):
                    return True
        return False

    def dealer_should_hit(self) -> bool:
        total, soft = hand_value(self.dealer)
        return total < 17 or (total == 17 and soft and self.rules["h17"])

    def dealer_step(self) -> bool:
        """One beat of the dealer's turn. Returns True while there's more to do."""
        if self.phase != "dealer":
            return False
        if not self.hole_shown:
            self._show_hole()
            total = hand_value(self.dealer)[0]
            self._log(f"Dealer turns over {pretty(self.dealer[1])}: {total}", kind="street", cards=list(self.dealer))
            self.seq += 1
            return True
        if self._live() and self.dealer_should_hit():
            self.dealer.append(self._draw())
            total = hand_value(self.dealer)[0]
            self._log(f"Dealer draws {pretty(self.dealer[-1])}: {total}{' — bust!' if total > 21 else ''}",
                      kind="street")
            self.seq += 1
            return True
        self._settle()
        return False

    def _settle(self) -> None:
        dealer_total, _ = hand_value(self.dealer)
        dealer_bj = bool(self.dealer_bj) if self.dealer_bj is not None else is_natural(self.dealer)
        num, den = self.rules["bj_num"], self.rules["bj_den"]
        for s in self.spots:
            for h in s.hands:
                total, _ = hand_value(h.cards)
                natural = is_natural(h.cards, h.split)
                if h.surrendered:
                    h.result, h.payout = "surrender", h.bet // 2
                elif total > 21:
                    h.result, h.payout = "bust", 0
                elif natural and dealer_bj:
                    h.result, h.payout = "push", h.bet
                elif natural:
                    h.result, h.payout = "blackjack", h.bet + h.bet * num // den
                elif dealer_bj:
                    h.result, h.payout = "lose", 0
                elif dealer_total > 21 or total > dealer_total:
                    h.result, h.payout = "win", 2 * h.bet
                elif total == dealer_total:
                    h.result, h.payout = "push", h.bet
                else:
                    h.result, h.payout = "lose", 0
                h.done = True
                s.stack += h.payout
            s.stack += s.insurance_payout
            net = s.stack - s.start
            if net > 0:
                self._log(f"wins {net:,}", pid=s.id, kind="win")
            elif net < 0:
                self._log(f"loses {-net:,}", pid=s.id, kind="lose")
            else:
                self._log("pushes", pid=s.id, kind="pass")
        self.phase = "done"
        self.turn = None
        self.seq += 1

    def void(self) -> None:
        """Cancel the round and give every chip back (host ended the game)."""
        for s in self.spots:
            s.stack = s.start
            s.insurance = s.insurance_payout = 0
            for h in s.hands:
                h.result, h.payout = None, 0
        self.phase = "void"
        self.turn = None
        self.seq += 1

    # ------------------------------------------------------------ automation

    def pending_insurance(self) -> list[str]:
        return [s.id for s in self.spots if s.insured is None] if self.phase == "insurance" else []

    def on_clock(self):
        if self.phase == "play" and self.turn is not None:
            return self.spots[self.turn[0]].id
        return None

    def auto_move(self) -> None:
        """Timeout: stand."""
        pid = self.on_clock()
        if pid:
            self.stand(pid)

    def force_out(self, pid) -> bool:
        """A player left or is away: decline insurance and stand everything."""
        s = next((x for x in self.spots if x.id == pid), None)
        if s is None or self.phase in ("done", "void"):
            return False
        changed = False
        if self.phase == "insurance" and s.insured is None:
            self.insure(pid, False)
            changed = True
        if self.phase == "play":
            mine = self.turn is not None and self.spots[self.turn[0]].id == pid
            for h in s.hands:
                if not h.done:
                    if len(h.cards) == 1:  # a split hand still owed its second card
                        h.cards.append(self._draw())
                    h.done = True
                    changed = True
            if changed:
                self.seq += 1
            if mine:
                self.turn = [self.turn[0], len(s.hands) - 1]
                self._advance()
        return changed

    # ------------------------------------------------------------ views

    def legal_for(self, pid) -> dict | None:
        s = next((x for x in self.spots if x.id == pid), None)
        if s is None:
            return None
        if self.phase == "insurance" and s.insured is None:
            h = s.hands[0]
            return {"insurance": h.bet // 2, "even_money": is_natural(h.cards), "seq": self.seq, "round": self.number}
        if self.on_clock() == pid:
            h = s.hands[self.turn[1]]
            return {
                "hand": self.turn[1],
                "hit": True,
                "stand": True,
                "double": self.can_double(s, h),
                "split": self.can_split(s, h),
                "surrender": self.can_surrender(s, h),
                "cost": h.bet,
                "seq": self.seq,
                "round": self.number,
            }
        return None

    def view(self) -> dict:
        shown = list(self.dealer) if self.hole_shown else [self.dealer[0], None] + self.dealer[2:]
        visible = [c for c in shown if c]
        total, soft = hand_value(visible)
        spots = []
        for s in self.spots:
            hands = []
            for h in s.hands:
                t, sf = hand_value(h.cards)
                hands.append({"cards": list(h.cards), "bet": h.bet, "total": t, "soft": sf, "doubled": h.doubled,
                              "split": h.split, "done": h.done, "surrendered": h.surrendered, "result": h.result,
                              "payout": h.payout, "natural": is_natural(h.cards, h.split)})
            spots.append({"id": s.id, "seat": s.seat, "stack": s.stack, "start": s.start, "hands": hands,
                          "insurance": s.insurance, "insured": s.insured, "insurance_payout": s.insurance_payout,
                          "net": s.stack - s.start if self.phase == "done" else None})
        return {
            "number": self.number,
            "phase": self.phase,
            "seq": self.seq,
            "turn": {"pid": self.spots[self.turn[0]].id, "hand": self.turn[1]} if self.turn else None,
            "dealer": {"cards": shown, "total": total, "soft": soft, "hole": not self.hole_shown,
                       "blackjack": bool(self.dealer_bj) and self.hole_shown, "bust": total > 21},
            "spots": spots,
            "dealt": [list(d) for d in self.dealt],
            "peeked": self.peeked,
            "rules": dict(self.rules),
        }

    # ------------------------------------------------------------ persistence

    def to_dict(self) -> dict:
        shoe, self.shoe = self.shoe, None
        try:
            d = asdict(self)
        finally:
            self.shoe = shoe
        d.pop("shoe", None)
        d["log"] = []
        return d

    @classmethod
    def from_dict(cls, data: dict, shoe: Shoe) -> "Round":
        data = dict(data)
        data["spots"] = [Spot(**{**s, "hands": [Hand(**h) for h in s["hands"]]}) for s in data["spots"]]
        return cls(**data, shoe=shoe)
