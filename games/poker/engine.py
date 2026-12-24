"""Texas Hold'em hand state machine.

Pure game logic: no I/O, no clocks, no randomness except the deck it is given.
One ``Hand`` object plays exactly one hand from blinds to payout. Every public
method either fully applies a legal change or raises ``ActionError`` and leaves
the state untouched.

Rules implemented (standard no-limit cash-game rules):
  * Heads-up: the button posts the small blind and acts first pre-flop, last after.
  * Short blinds/antes post what they can and are all-in.
  * Minimum bet is the big blind; a raise must be at least the previous full
    bet/raise increment. An all-in for less is allowed but is an *incomplete*
    raise: it does not reopen the betting for players who already acted, unless
    incomplete raises add up to a full raise.
  * Uncalled chips are returned at the end of each betting round.
  * Showdown order: the last player to bet or raise on the river shows first
    (if the river was checked through, the first live player left of the button).
    Each later player shows only a hand that ties or beats the best one shown so
    far; worse hands are mucked unseen. If anyone is all-in, every hand is tabled.
  * Side pots are built from each player's total contribution; folded chips
    stay in the pots they reached.
  * Split pots: odd chips go to the winners closest to the left of the button.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from felt import fairness
from felt.cards import is_full_deck, pretty, shuffled_deck
from .evaluator import describe_cards, evaluate

STREETS = ("preflop", "flop", "turn", "river")


class ActionError(Exception):
    """Raised for an illegal action. The hand state is unchanged."""


@dataclass
class HandPlayer:
    id: str
    seat: int
    stack: int  # chips behind (not yet put in)
    start_stack: int
    hole: list = field(default_factory=list)
    hole_pos: list = field(default_factory=list)  # deck positions of the hole cards
    bet: int = 0  # chips put in on the current street
    committed: int = 0  # chips put in this hand (all streets, incl. antes)
    folded: bool = False
    all_in: bool = False
    acted: bool = False  # has made a voluntary action this street
    acted_level: int = 0  # the bet level this player last acted at
    last_action: str | None = None
    shown: bool = False
    won: int = 0
    hand_name: str | None = None
    best5: list = field(default_factory=list)

    @property
    def can_act(self) -> bool:
        return not self.folded and not self.all_in


def compute_pots(contributions) -> list[dict]:
    """Split contributions into a main pot and side pots.

    ``contributions`` is an iterable of ``(player_id, amount, folded)``.
    Returns ``[{"amount": int, "eligible": [player_id, ...]}, ...]`` main pot first.
    Slices nobody live can win (only possible with dead short blinds) are
    flagged with an empty ``eligible`` list and a ``refund`` mapping.
    """
    contributions = [(pid, amt, folded) for pid, amt, folded in contributions if amt > 0]
    levels = sorted({amt for _, amt, _ in contributions})
    pots: list[dict] = []
    prev = 0
    for level in levels:
        shares = {pid: min(amt, level) - min(amt, prev) for pid, amt, _ in contributions}
        amount = sum(shares.values())
        eligible = [pid for pid, amt, folded in contributions if amt >= level and not folded]
        prev = level
        if amount <= 0:
            continue
        if not eligible:
            pots.append({"amount": amount, "eligible": [], "refund": {k: v for k, v in shares.items() if v}})
            continue
        if pots and pots[-1]["eligible"] == eligible:
            pots[-1]["amount"] += amount
        else:
            pots.append({"amount": amount, "eligible": eligible})
    return pots


@dataclass
class Hand:
    number: int
    sb: int
    bb: int
    ante: int
    players: list
    button: int  # index into players
    sb_idx: int = -1
    bb_idx: int = -1
    deck: list = field(default_factory=list)
    deck_pos: int = 0
    salts: list = field(default_factory=list)
    hashes: list = field(default_factory=list)
    root: str = ""
    board: list = field(default_factory=list)
    board_pos: list = field(default_factory=list)
    street: str = "preflop"
    phase: str = "betting"  # betting | runout | complete
    to_act: int | None = None
    current_bet: int = 0
    min_raise: int = 0
    action_seq: int = 0
    pots: list = field(default_factory=list)
    results: list = field(default_factory=list)
    showdown: bool = False
    aggressor: str | None = None  # who made the last bet/raise on the current street
    log: list = field(default_factory=list)  # pending events, drained by the room

    # ------------------------------------------------------------------ setup

    @classmethod
    def start(cls, number, entrants, button_seat, sb, bb, ante=0, deck=None) -> "Hand":
        """Begin a hand. ``entrants`` is an iterable of ``(player_id, seat, stack)``."""
        entrants = sorted(entrants, key=lambda e: e[1])
        if len(entrants) < 2:
            raise ValueError("a hand needs at least two players")
        if len({e[0] for e in entrants}) != len(entrants) or len({e[1] for e in entrants}) != len(entrants):
            raise ValueError("duplicate player or seat")
        if any(not isinstance(e[2], int) or e[2] <= 0 for e in entrants):
            raise ValueError("every entrant needs chips")
        if not (0 < sb <= bb) or ante < 0:
            raise ValueError("invalid blinds")
        players = [HandPlayer(id=pid, seat=seat, stack=stack, start_stack=stack) for pid, seat, stack in entrants]
        button = next((i for i, p in enumerate(players) if p.seat == button_seat), None)
        if button is None:
            raise ValueError("the button must sit on an entrant's seat")
        deck = list(deck) if deck is not None else shuffled_deck()
        if not is_full_deck(deck):
            raise ValueError("deck must contain all 52 cards exactly once")
        salts, hashes, root = fairness.commit(deck)
        hand = cls(number=number, sb=sb, bb=bb, ante=ante, players=players, button=button,
                   deck=deck, salts=salts, hashes=hashes, root=root)
        hand._begin()
        return hand

    def _begin(self) -> None:
        n = len(self.players)
        if n == 2:
            self.sb_idx = self.button
            self.bb_idx = self._idx(self.button + 1)
            first = self.sb_idx
        else:
            self.sb_idx = self._idx(self.button + 1)
            self.bb_idx = self._idx(self.button + 2)
            first = self._idx(self.button + 3)

        if self.ante:
            for p in self.players:
                if self._put(p, self.ante, live=False):
                    p.last_action = "all-in" if p.all_in else None
            self._note(None, f"Antes of {self.ante} posted")
        for idx, amount, label in ((self.sb_idx, self.sb, "SB"), (self.bb_idx, self.bb, "BB")):
            p = self.players[idx]
            posted = self._put(p, amount)
            if posted:
                p.last_action = "all-in" if p.all_in else label
                kind = "small" if label == "SB" else "big"
                self._note(p.id, f"posts {kind} blind {posted}" + (" (all-in)" if p.all_in else ""))
        self.current_bet = self.bb
        self.min_raise = self.bb

        for _ in range(2):
            for k in range(n):
                p = self.players[self._idx(self.button + 1 + k)]
                card, pos = self._draw()
                p.hole.append(card)
                p.hole_pos.append(pos)

        self._refresh_pots()
        self._progress(first)

    # --------------------------------------------------------------- helpers

    def _idx(self, i: int) -> int:
        return i % len(self.players)

    def _draw(self) -> tuple[str, int]:
        pos = self.deck_pos
        self.deck_pos += 1
        return self.deck[pos], pos

    def _note(self, pid, text, **extra) -> None:
        entry = {"pid": pid, "text": text}
        entry.update(extra)
        self.log.append(entry)

    def _put(self, p: HandPlayer, amount: int, live: bool = True) -> int:
        amt = max(0, min(amount, p.stack))
        p.stack -= amt
        p.committed += amt
        if live:
            p.bet += amt
        if p.stack == 0:
            p.all_in = True
        return amt

    def index_of(self, pid) -> int | None:
        for i, p in enumerate(self.players):
            if p.id == pid:
                return i
        return None

    def player(self, pid) -> HandPlayer | None:
        i = self.index_of(pid)
        return None if i is None else self.players[i]

    def _others_can_act(self, p: HandPlayer) -> bool:
        return any(q is not p and q.can_act for q in self.players)

    def _call_level(self, p: HandPlayer) -> int:
        """The bet ``p`` has to match. Normally the current bet, but when every
        opponent is all-in only the chips they actually put in can be called."""
        if self._others_can_act(p):
            return self.current_bet
        facing = max((q.bet for q in self.players if q is not p and not q.folded), default=0)
        return min(self.current_bet, facing)

    def _needs_action(self, p: HandPlayer) -> bool:
        if not p.can_act:
            return False
        if p.bet < self._call_level(p):
            return True
        if p.acted:
            return False
        # Matched but hasn't acted (e.g. the big blind's option): only meaningful
        # if somebody could still respond to a raise.
        return self._others_can_act(p)

    def _find_actor(self, start: int) -> int | None:
        n = len(self.players)
        for k in range(n):
            i = self._idx(start + k)
            if self._needs_action(self.players[i]):
                return i
        return None

    @property
    def live_players(self) -> list[HandPlayer]:
        return [p for p in self.players if not p.folded]

    @property
    def total_pot(self) -> int:
        return sum(p.committed for p in self.players)

    def _refresh_pots(self) -> None:
        """Pots as collected so far (current-street bets are still in front of players)."""
        self.pots = compute_pots((p.id, p.committed - p.bet, p.folded) for p in self.players)

    # ----------------------------------------------------------- flow control

    def _progress(self, start: int) -> None:
        live = self.live_players
        if len(live) == 1:
            self._win_uncontested(live[0])
            return
        nxt = self._find_actor(start)
        if nxt is not None:
            self.to_act = nxt
            return
        self._close_street()

    def _return_uncalled(self) -> None:
        ranked = sorted(self.players, key=lambda p: p.bet, reverse=True)
        top, second = ranked[0], ranked[1]
        excess = top.bet - second.bet
        if excess > 0:
            top.bet -= excess
            top.committed -= excess
            top.stack += excess
            if top.stack > 0:
                top.all_in = False
            self._note(top.id, f"gets {excess} uncalled back")

    def _close_street(self) -> None:
        self._return_uncalled()
        for p in self.players:
            p.bet = 0
            p.acted = False
            p.acted_level = 0
            if p.can_act:
                p.last_action = None
        self.current_bet = 0
        self.min_raise = self.bb
        self.to_act = None
        self._refresh_pots()

        if self.street == "river":
            self._showdown()
            return
        if sum(1 for p in self.players if p.can_act) < 2:
            # Nobody left who can bet: table the hands and run out the board.
            self.phase = "runout"
            for p in self.live_players:
                p.shown = True
            self._note(None, "All in — cards on their backs")
            return
        self._deal_street()
        self.to_act = self._find_actor(self.button + 1)
        if self.to_act is None:  # defensive; cannot happen with 2+ active players
            self._close_street()

    def _deal_street(self) -> None:
        nxt = STREETS[STREETS.index(self.street) + 1]
        self._draw()  # burn
        for _ in range(3 if nxt == "flop" else 1):
            card, pos = self._draw()
            self.board.append(card)
            self.board_pos.append(pos)
        self.street = nxt
        self.aggressor = None
        self.action_seq += 1
        self._note(None, nxt.capitalize(), kind="street", cards=list(self.board))

    def runout_step(self) -> None:
        """Deal the next street of an all-in runout (or settle after the river)."""
        if self.phase != "runout":
            raise ActionError("No runout in progress")
        if self.street == "river":
            self._showdown()
        else:
            self._deal_street()

    def _win_uncontested(self, winner: HandPlayer) -> None:
        self._return_uncalled()
        # The winner can only take from each opponent what they covered; anything
        # above that (e.g. a folded player's dead ante over a tiny all-in) goes back.
        total = 0
        for pot in compute_pots((p.id, p.committed, p.folded) for p in self.players):
            if pot["eligible"]:
                total += pot["amount"]
            else:
                for pid, amt in pot["refund"].items():
                    self.player(pid).stack += amt
                    self._note(pid, f"gets {amt} back")
        winner.stack += total
        winner.won += total
        for p in self.players:
            p.bet = 0
        self.pots = []
        self.results = [{"name": "Pot", "amount": total, "winners": [winner.id], "hand": None}]
        self.phase = "complete"
        self.to_act = None
        self.action_seq += 1
        self._note(winner.id, f"wins {total}", kind="win")

    def _showdown(self) -> None:
        self.phase = "complete"
        self.showdown = True
        self.to_act = None
        self.action_seq += 1
        n = len(self.players)
        scores = {}
        values = {p.id: evaluate(p.hole + self.board) for p in self.live_players}
        for pid, value in values.items():
            scores[pid] = value.score
        tabled = any(p.all_in for p in self.live_players) or all(p.shown for p in self.live_players)
        # Who shows first: the river's last bettor, else the first live player left of the button.
        start = self.index_of(self.aggressor) if self.aggressor else None
        if start is None or self.players[start].folded:
            start = self._idx(self.button + 1)
        best = None
        for k in range(n):
            p = self.players[self._idx(start + k)]
            if p.folded:
                continue
            value = values[p.id]
            if tabled or best is None or value.score >= best:
                best = value.score if best is None else max(best, value.score)
                p.shown = True
                p.hand_name = value.description
                p.best5 = list(value.cards)
                self._note(p.id, f"shows {' '.join(pretty(c) for c in p.hole)} — {value.description}",
                           kind="show", cards=list(p.hole))
            else:
                self._note(p.id, "mucks", kind="action")

        # Seat order starting left of the button, for odd chips.
        order = {self.players[self._idx(self.button + 1 + k)].id: k for k in range(n)}
        pots = compute_pots((p.id, p.committed, p.folded) for p in self.players)
        n_contested = sum(1 for pot in pots if pot["eligible"])
        self.results = []
        contested_idx = 0
        for pot in pots:
            if not pot["eligible"]:
                for pid, amt in pot["refund"].items():
                    self.player(pid).stack += amt
                    self._note(pid, f"gets {amt} back")
                continue
            if n_contested == 1:
                name = "Pot"
            else:
                name = "Main pot" if contested_idx == 0 else f"Side pot {contested_idx}"
            contested_idx += 1
            best = max(scores[pid] for pid in pot["eligible"])
            winners = sorted((pid for pid in pot["eligible"] if scores[pid] == best), key=order.__getitem__)
            share, odd = divmod(pot["amount"], len(winners))
            hand_desc = self.player(winners[0]).hand_name
            self.results.append({"name": name, "amount": pot["amount"], "winners": winners, "hand": hand_desc})
            for k, pid in enumerate(winners):
                amt = share + (1 if k < odd else 0)
                w = self.player(pid)
                w.stack += amt
                w.won += amt
                split = " (split)" if len(winners) > 1 else ""
                label = ""
                if n_contested > 1:
                    label = " from the main pot" if contested_idx == 1 else f" from {name.lower()}"
                self._note(pid, f"wins {amt}{label}{split} with {hand_desc}", kind="win")
        self.pots = []
        for p in self.players:
            p.bet = 0

    # -------------------------------------------------------------- actions

    def legal_actions(self, idx: int) -> dict:
        p = self.players[idx]
        to_call = max(0, self._call_level(p) - p.bet)
        call = min(to_call, p.stack)
        max_to = p.bet + p.stack
        reopened = (not p.acted) or (self.current_bet - p.acted_level >= self.min_raise)
        can_raise = p.stack > to_call and reopened and self._others_can_act(p)
        raise_info = None
        if can_raise:
            min_to = self.bb if self.current_bet == 0 else self.current_bet + self.min_raise
            raise_info = {"min": min(min_to, max_to), "max": max_to}
        return {
            "fold": True,
            "check": to_call == 0,
            "call": call,
            "to_call": to_call,
            "raise": raise_info,
            "bet_or_raise": "bet" if self.current_bet == 0 else "raise",
        }

    def act(self, pid, action: str, amount=None) -> None:
        if self.phase != "betting" or self.to_act is None:
            raise ActionError("No action is expected right now")
        idx = self.to_act
        p = self.players[idx]
        if p.id != pid:
            raise ActionError("It's not your turn")
        legal = self.legal_actions(idx)

        if action == "allin":
            if legal["raise"]:
                action, amount = "raise", legal["raise"]["max"]
            elif legal["call"]:
                action = "call"
            else:
                raise ActionError("You can't go all-in here")

        if action == "fold":
            p.folded = True
            label, text = "fold", "folds"
        elif action == "check":
            if not legal["check"]:
                raise ActionError(f"You can't check — it's {legal['to_call']} to call")
            label, text = "check", "checks"
        elif action == "call":
            if legal["call"] <= 0:
                raise ActionError("There's nothing to call")
            put = self._put(p, legal["call"])
            label = "all-in" if p.all_in else "call"
            text = f"calls {put}" + (" (all-in)" if p.all_in else "")
        elif action in ("bet", "raise"):
            info = legal["raise"]
            if not info:
                raise ActionError("You can't raise right now")
            if isinstance(amount, float) and amount.is_integer():
                amount = int(amount)
            if isinstance(amount, bool) or not isinstance(amount, int):
                raise ActionError("Raise amount must be a whole number")
            if not info["min"] <= amount <= info["max"]:
                raise ActionError(f"Raise must be between {info['min']} and {info['max']}")
            prev = self.current_bet
            self._put(p, amount - p.bet)
            increment = amount - prev
            full = amount >= self.bb if prev == 0 else increment >= self.min_raise
            if full:
                self.min_raise = increment
            self.current_bet = amount
            self.aggressor = p.id
            verb = "bets" if prev == 0 else "raises to"
            label = "all-in" if p.all_in else ("bet" if prev == 0 else "raise")
            text = f"{verb} {amount}" + (" (all-in)" if p.all_in else "")
        else:
            raise ActionError(f"Unknown action: {action!r}")

        p.acted = True
        p.acted_level = self.current_bet
        p.last_action = label
        self.action_seq += 1
        self._note(p.id, text, kind="action")
        self._progress(self._idx(idx + 1))

    def force_fold(self, pid) -> bool:
        """Fold a player out of turn (they left or were removed). All-in players stay in."""
        p = self.player(pid)
        if p is None or self.phase != "betting" or not p.can_act:
            return False
        before = (self.to_act, self.street, self.phase)
        was_turn = self.to_act is not None and self.players[self.to_act] is p
        p.folded = True
        p.last_action = "fold"
        self._note(p.id, "folds", kind="action")
        start = self.to_act if self.to_act is not None else self._idx(self.button + 1)
        if was_turn:
            start = self._idx(start + 1)
        self._progress(start)
        if was_turn or (self.to_act, self.street, self.phase) != before:
            self.action_seq += 1
        return True

    def show(self, pid) -> bool:
        """Voluntarily table your cards once the hand is over."""
        p = self.player(pid)
        if p is None or self.phase != "complete" or p.shown or not p.hole:
            return False
        p.shown = True
        board = self.board if len(self.board) >= 3 else []
        desc = describe_cards(p.hole + board) if board else None
        if board:
            p.hand_name = desc
        self._note(p.id, f"shows {' '.join(pretty(c) for c in p.hole)}" + (f" — {desc}" if desc else ""),
                   kind="show", cards=list(p.hole))
        return True

    # ---------------------------------------------------------------- views

    def fairness_reveal(self) -> dict:
        revealed = [{"pos": pos, "card": self.deck[pos], "salt": self.salts[pos]} for pos in self.board_pos]
        for p in self.players:
            if p.shown:
                revealed += [{"pos": pos, "card": self.deck[pos], "salt": self.salts[pos]} for pos in p.hole_pos]
        return {"root": self.root, "hashes": list(self.hashes), "revealed": revealed}

    def view(self, viewer=None) -> dict:
        """Everything ``viewer`` may see. Hidden cards are never included."""
        players = []
        for p in self.players:
            visible = p.shown or p.id == viewer
            players.append({
                "id": p.id,
                "seat": p.seat,
                "stack": p.stack,
                "bet": p.bet,
                "committed": p.committed,
                "folded": p.folded,
                "all_in": p.all_in,
                "last_action": p.last_action,
                "cards": list(p.hole) if visible else None,
                "shown": p.shown,
                "won": p.won,
                "hand_name": p.hand_name if p.shown else None,
                "best5": list(p.best5) if p.shown else [],
            })
        out = {
            "number": self.number,
            "street": self.street,
            "phase": self.phase,
            "board": list(self.board),
            "pots": [{"amount": pot["amount"], "eligible": pot["eligible"]} for pot in self.pots if pot["eligible"]],
            "total_pot": self.total_pot,
            "current_bet": self.current_bet,
            "min_raise": self.min_raise,
            "sb": self.sb,
            "bb": self.bb,
            "ante": self.ante,
            "to_act": self.players[self.to_act].id if self.to_act is not None else None,
            "button": self.players[self.button].id,
            "sb_player": self.players[self.sb_idx].id,
            "bb_player": self.players[self.bb_idx].id,
            "action_seq": self.action_seq,
            "results": self.results,
            "showdown": self.showdown,
            "players": players,
            "commitment": self.root,
        }
        if self.phase == "complete":
            out["fairness"] = self.fairness_reveal()
        return out

    # -------------------------------------------------------- serialization

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Hand":
        data = dict(data)
        data["players"] = [HandPlayer(**p) for p in data["players"]]
        return cls(**data)
