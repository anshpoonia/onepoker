"""Rooms that play for chips: the shared money ledger for poker, blackjack, …

Everyone sits down with the starting stack. The host can grant chips, players
can rebuy when they're out (if the host allows it), and departures cash out.
The ledger is exact: every chip that entered (buy-ins, rebuys, grants) is
either in a stack, pending for after the current hand, or cashed out, so the
final standings' nets always sum to zero across the players (plus the house,
for house games).

Subclasses tell the ledger when chips are "locked" in a hand in progress
(``chips_locked``); grants made during a hand land when it ends
(``apply_pending``).
"""
from __future__ import annotations

from dataclasses import dataclass

from .room import BasePlayer, BaseRoom, GameError, as_int

MAX_GRANT = 1_000_000_000


@dataclass
class ChipPlayer(BasePlayer):
    stack: int = 0
    buy_in: int = 0
    rebuys: int = 0
    pending_chips: int = 0


class ChipRoom(BaseRoom):
    Player = ChipPlayer
    ROUND_WORD = "hand"  # "Host added 500 chips (after this hand)"

    # ------------------------------------------------------------ hooks

    def chips_locked(self, p) -> bool:
        """True while this player's chips are in play (mid-hand)."""
        return False

    def is_busted(self, p) -> bool:
        return p.stack <= 0

    def after_chips(self, p) -> None:
        """Called when a player's stack grew outside a hand (join, grant, rebuy)."""

    def after_rebuy(self, p) -> None:
        self.after_chips(p)

    # ------------------------------------------------------------ ledger

    def on_join(self, p, adopted: bool = False) -> None:
        stack = self.settings["starting_stack"]
        p.stack = stack
        p.buy_in = stack
        if not adopted:
            self._log(f"{p.name} sat down with {stack:,}", kind="join", pid=p.id)
            self.after_chips(p)

    def departure(self, p) -> tuple[dict, str]:
        total = p.stack + p.pending_chips
        return {"buy_in": p.buy_in, "cash_out": total}, f"{p.name} left with {total:,}"

    def apply_pending(self) -> None:
        for p in self.players.values():
            if p.pending_chips:
                p.stack += p.pending_chips
                p.pending_chips = 0

    def reset_chips(self) -> int:
        stack = self.settings["starting_stack"]
        for p in self.players.values():
            p.stack = stack
            p.buy_in = stack
            p.rebuys = 0
            p.pending_chips = 0
        self.departed = []
        return stack

    def give_chips(self, pid, target, amount) -> None:
        self._require_host(pid)
        p = self._player_target(target)
        amount = as_int(amount)
        if not 1 <= amount <= MAX_GRANT:
            raise GameError(f"Amount must be between 1 and {MAX_GRANT:,}")
        p.buy_in += amount
        if self.chips_locked(p):
            p.pending_chips += amount
            self._log(f"Host added {amount:,} chips for {p.name} (after this {self.ROUND_WORD})", kind="system",
                      pid=p.id)
        else:
            p.stack += amount
            self._log(f"Host added {amount:,} chips for {p.name}", kind="system", pid=p.id)
            self.after_chips(p)
        self._changed()

    def rebuy(self, pid) -> None:
        p = self._player(pid)
        if not self.settings.get("allow_rebuy"):
            raise GameError("Rebuys are turned off — ask the host for chips")
        if self.status == "over":
            raise GameError("The game is over")
        if not self.is_busted(p) or self.chips_locked(p):
            raise GameError("You can only rebuy when you're out of chips")
        amount = self.settings["starting_stack"]
        p.stack += amount
        p.buy_in += amount
        p.rebuys += 1
        self._log(f"{p.name} rebought for {amount:,}", kind="system", pid=pid)
        self.after_rebuy(p)
        self._changed()

    def cmd_give(self, pid, msg):
        self.give_chips(pid, msg.get("target"), msg.get("amount"))

    def cmd_rebuy(self, pid, msg):
        self.rebuy(pid)

    def standings(self) -> list[dict]:
        rows = []
        for p in self.players.values():
            total = p.stack + p.pending_chips
            rows.append({"id": p.id, "name": p.name, "buy_in": p.buy_in, "final": total,
                         "net": total - p.buy_in, "left": False})
        for d in self.departed:
            rows.append({"id": d["id"], "name": d["name"], "buy_in": d["buy_in"], "final": d["cash_out"],
                         "net": d["cash_out"] - d["buy_in"], "left": True})
        rows.sort(key=lambda r: r["net"], reverse=True)
        return rows

    def chip_view(self, p, stack: int | None = None) -> dict:
        return {
            "stack": p.stack if stack is None else stack,
            "buy_in": p.buy_in,
            "net": p.stack + p.pending_chips - p.buy_in,
            "pending_chips": p.pending_chips,
            "rebuys": p.rebuys,
        }
