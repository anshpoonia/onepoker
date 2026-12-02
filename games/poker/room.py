"""A Hold'em table: chips, blinds, the hand lifecycle, timers and the ledger.

Seats, host, presence, chat and persistence come from ``felt.room.BaseRoom``.
This class owns everything that happens *between* hands (who is dealt in,
where the button goes, blinds, rebuys, departures) and drives the ``Hand``
engine during a hand (turn timers, auto check/fold, all-in runouts).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from felt.room import BasePlayer, BaseRoom, GameError, as_int
from felt.room import clean_settings as _clean_settings

from felt.cards import shuffled_deck
from .engine import ActionError, Hand
from .evaluator import describe_cards

log = logging.getLogger("felt.poker")

MAX_PLAYERS = 10
DISCONNECT_GRACE = 15.0  # seconds a disconnected player gets on their turn
AWAY_AFTER = 30.0  # disconnected this long at deal time -> sat out
RUNOUT_DELAY = 1.7
UNCONTESTED_DELAY = 2.8
SHOWDOWN_DELAY = 6.0
EXTRA_POT_DELAY = 1.5

DEFAULT_SETTINGS = {
    "starting_stack": 1000,
    "small_blind": 5,
    "big_blind": 10,
    "ante": 0,
    "turn_seconds": 30,
    "allow_rebuy": False,
    "blind_up_minutes": 0,
}

_LIMITS = {
    "starting_stack": (1, 1_000_000_000, "Starting chips"),
    "small_blind": (1, 100_000_000, "Small blind"),
    "big_blind": (1, 200_000_000, "Big blind"),
    "ante": (0, 100_000_000, "Ante"),
    "turn_seconds": (0, 600, "Turn timer"),
    "blind_up_minutes": (0, 240, "Blind increase interval"),
    "allow_rebuy": bool,
}


def _validate(out: dict) -> None:
    if out["big_blind"] < out["small_blind"]:
        raise GameError("The big blind can't be smaller than the small blind")
    if 0 < out["turn_seconds"] < 5:
        raise GameError("Turn timer must be at least 5 seconds (or 0 for no limit)")


def clean_settings(raw, base: dict) -> dict:
    out = _clean_settings(raw, base, _LIMITS)
    _validate(out)
    return out


@dataclass
class Player(BasePlayer):
    stack: int = 0
    buy_in: int = 0
    sitting_out: bool = False
    away: str | None = None  # why they were sat out automatically: "disconnected" | "timeout"
    leaving: bool = False
    missed: int = 0
    rebuys: int = 0
    pending_chips: int = 0


class Room(BaseRoom):
    GAME = "poker"
    TITLE = "Texas Hold'em"
    MAX_PLAYERS = MAX_PLAYERS
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _LIMITS
    Player = Player

    @classmethod
    def validate_settings(cls, settings: dict) -> None:
        _validate(settings)

    def setup(self) -> None:
        self.hand: Hand | None = None
        self.hand_settled = True
        self.hand_no = 0
        self.button_seat: int | None = None
        self.level_started_at: float | None = None
        self.next_hand_at: float | None = None
        self.turn_deadline: float | None = None
        self.turn_started: float | None = None
        self._turn_key = None
        self._turn_base: float | None = None
        self._restore_grace: float | None = None

    # ------------------------------------------------------------ plumbing

    def _drain_hand_log(self) -> None:
        if not self.hand:
            return
        for e in self.hand.log:
            pid = e.get("pid")
            text = f"{self._name(pid)} {e['text']}" if pid else e["text"]
            self._log(text, kind=e.get("kind", "action"), pid=pid, cards=e.get("cards"))
        self.hand.log.clear()

    @property
    def hand_active(self) -> bool:
        return self.hand is not None and self.hand.phase != "complete"

    def in_active_hand(self, pid) -> bool:
        return self.hand_active and self.hand.player(pid) is not None

    def _blinds(self) -> tuple[int, int, int]:
        s = self.settings
        return s["small_blind"], s["big_blind"], s["ante"]

    # --------------------------------------------------------- membership

    def on_join(self, p, adopted: bool = False) -> None:
        stack = self.settings["starting_stack"]
        p.stack = stack
        p.buy_in = stack
        if not adopted:
            self._log(f"{p.name} sat down with {stack:,}", kind="join", pid=p.id)
            self._deal_soon_if_idle()

    def on_connect(self, p) -> None:
        if p.away == "disconnected" and p.sitting_out:
            p.sitting_out = False
            p.away = None
            p.missed = 0
            self._log(f"{p.name} is back", kind="join", pid=p.id)
            self._deal_soon_if_idle()

    def on_leave(self, p, kicked: bool) -> bool:
        if not self.in_active_hand(p.id):
            return False
        p.leaving = True
        if self.hand.force_fold(p.id):
            self._after_hand_change()
        if not kicked:
            self._log(f"{p.name} will leave after this hand", kind="system", pid=p.id)
        return True

    def departure(self, p) -> tuple[dict, str]:
        total = p.stack + p.pending_chips
        return {"buy_in": p.buy_in, "cash_out": total}, f"{p.name} left with {total:,}"

    # ------------------------------------------------------- game control

    def _ready_players(self) -> list[Player]:
        return [p for p in self.players.values() if p.stack > 0 and not p.sitting_out and not p.leaving]

    def start(self, pid) -> None:
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("The game is already running")
        if self.status == "over":
            raise GameError("Start a new game first")
        if len(self._ready_players()) < 2:
            raise GameError("You need at least 2 players to start")
        self.status = "playing"
        self.paused = False
        self.level_started_at = self.clock()
        self.button_seat = None
        sb, bb, _ = self._blinds()
        self._log(f"Game on! Blinds {sb:,}/{bb:,}", kind="system")
        self._start_hand()
        self._changed()

    def set_paused(self, pid, paused: bool) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The game isn't running")
        if paused == self.paused:
            return
        self.paused = paused
        if paused:
            self._log("Host paused the game — no new hands, no turn timer", kind="system")
        else:
            self._turn_key = None  # fresh clock for whoever is to act
            self._log("Host resumed the game", kind="system")
            self._deal_soon_if_idle()
        self._sync_timers()
        self._changed()

    def end_game(self, pid) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The game isn't running")
        if self.hand_active:
            self._log(f"Hand #{self.hand.number} cancelled — all bets returned", kind="system")
            self.hand = None
            self.hand_settled = True
        for p in list(self.players.values()):  # anyone who left mid-hand cashes out now
            if p.pending_chips:
                p.stack += p.pending_chips
                p.pending_chips = 0
            if p.leaving:
                self._remove(p)
        self._game_over()
        self._changed()

    def _game_over(self, winner: Player | None = None) -> None:
        for name in ("turn", "runout", "next"):
            self._clear_timer(name)
        self.turn_deadline = None
        self.next_hand_at = None
        self.status = "over"
        self.paused = False
        if winner is None and self.players:
            winner = max(self.players.values(), key=lambda p: p.stack - p.buy_in)
        self.winner_id = winner.id if winner else None
        if winner and len([p for p in self.players.values() if p.stack > 0]) == 1:
            self._log(f"🏆 {winner.name} has all the chips — game over!", kind="system")
        else:
            self._log("Game over — final standings are in", kind="system")

    def reset(self, pid) -> None:
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("End the current game first")
        stack = self.settings["starting_stack"]
        for p in self.players.values():
            p.stack = stack
            p.buy_in = stack
            p.rebuys = 0
            p.pending_chips = 0
            p.sitting_out = False
            p.away = None
            p.missed = 0
        self.departed = []
        self.hand = None
        self.hand_settled = True
        self.hand_no = 0
        self.button_seat = None
        self.winner_id = None
        self.status = "lobby"
        self._log(f"New game — everyone starts with {stack:,}", kind="system")
        self._changed()

    def settings_changed(self, old: dict, new: dict) -> None:
        if (new["small_blind"], new["big_blind"], new["ante"]) != (old["small_blind"], old["big_blind"], old["ante"]):
            self.level_started_at = self.clock()
            ante = f", ante {new['ante']:,}" if new["ante"] else ""
            when = " from next hand" if self.hand_active else ""
            self._log(f"Blinds set to {new['small_blind']:,}/{new['big_blind']:,}{ante}{when}", kind="system")
        if new["turn_seconds"] != old["turn_seconds"]:
            t = f"{new['turn_seconds']}s" if new["turn_seconds"] else "off"
            self._log(f"Turn timer: {t}", kind="system")
        if new["allow_rebuy"] != old["allow_rebuy"]:
            self._log("Rebuys are " + ("on" if new["allow_rebuy"] else "off"), kind="system")
        if new["starting_stack"] != old["starting_stack"]:
            self._log(f"Buy-in is now {new['starting_stack']:,}", kind="system")
        if new["blind_up_minutes"] != old["blind_up_minutes"]:
            m = new["blind_up_minutes"]
            self.level_started_at = self.clock()
            self._log(f"Blinds double every {m} min" if m else "Blind increases off", kind="system")

    def give_chips(self, pid, target, amount) -> None:
        self._require_host(pid)
        p = self._player_target(target)
        amount = as_int(amount)
        if not 1 <= amount <= 1_000_000_000:
            raise GameError("Amount must be between 1 and 1,000,000,000")
        p.buy_in += amount
        if self.in_active_hand(p.id):
            p.pending_chips += amount
            self._log(f"Host added {amount:,} chips for {p.name} (after this hand)", kind="system", pid=p.id)
        else:
            p.stack += amount
            self._log(f"Host added {amount:,} chips for {p.name}", kind="system", pid=p.id)
            self._deal_soon_if_idle()
        self._changed()

    def rebuy(self, pid) -> None:
        p = self._player(pid)
        if not self.settings["allow_rebuy"]:
            raise GameError("Rebuys are turned off — ask the host for chips")
        if self.status == "over":
            raise GameError("The game is over")
        if p.stack > 0 or self.in_active_hand(pid):
            raise GameError("You can only rebuy when you're out of chips")
        amount = self.settings["starting_stack"]
        p.stack += amount
        p.buy_in += amount
        p.rebuys += 1
        if p.away is None:
            p.sitting_out = False
        self._log(f"{p.name} rebought for {amount:,}", kind="system", pid=pid)
        self._deal_soon_if_idle()
        self._changed()

    def _deal_soon_if_idle(self) -> None:
        """Kick off the next hand if the table is running but idle (e.g. someone
        joined or rebought while there weren't enough players)."""
        if (self.status == "playing" and not self.paused and not self.hand_active
                and "next" not in self._timers):
            self._schedule_next_hand(1.5)

    def sit_out(self, pid, value: bool) -> None:
        p = self._player(pid)
        value = bool(value)
        if p.sitting_out == value:
            return
        p.sitting_out = value
        p.away = None
        p.missed = 0
        if value:
            self._log(f"{p.name} is sitting out" + (" after this hand" if self.in_active_hand(pid) else ""),
                      kind="system", pid=pid)
        else:
            self._log(f"{p.name} is back in", kind="system", pid=pid)
            self._deal_soon_if_idle()
        self._changed()

    def show_cards(self, pid) -> None:
        self._player(pid)
        if not self.hand or self.hand.phase != "complete":
            raise GameError("You can show your cards once the hand is over")
        if not self.hand.show(pid):
            raise GameError("Nothing to show")
        self._drain_hand_log()
        self._changed()

    # ----------------------------------------------------------- commands

    def cmd_act(self, pid, msg):
        self.act(pid, msg.get("action"), msg.get("amount"), msg.get("seq"), msg.get("hand"))

    def cmd_start(self, pid, msg):
        self.start(pid)

    def cmd_give(self, pid, msg):
        self.give_chips(pid, msg.get("target"), msg.get("amount"))

    def cmd_rebuy(self, pid, msg):
        self.rebuy(pid)

    def cmd_pause(self, pid, msg):
        self.set_paused(pid, bool(msg.get("value")))

    def cmd_end(self, pid, msg):
        self.end_game(pid)

    def cmd_reset(self, pid, msg):
        self.reset(pid)

    def cmd_sitout(self, pid, msg):
        self.sit_out(pid, bool(msg.get("value")))

    def cmd_show(self, pid, msg):
        self.show_cards(pid)

    # ------------------------------------------------------- hand lifecycle

    def act(self, pid, action, amount=None, seq=None, hand_no=None) -> None:
        self._player(pid)
        h = self.hand
        if h is None or h.phase != "betting":
            raise GameError("There's nothing to act on right now", "stale")
        if (hand_no is not None and hand_no != h.number) or (seq is not None and seq != h.action_seq):
            raise GameError("The table moved on — check the action and try again", "stale")
        if not isinstance(action, str):
            raise GameError("Unknown action")
        try:
            h.act(pid, action, amount)
        except ActionError as e:
            raise GameError(str(e)) from None
        self.players[pid].missed = 0
        self._after_hand_change()
        self._changed()

    def _schedule_next_hand(self, delay: float) -> None:
        self.next_hand_at = self.clock() + delay
        self._set_timer("next", delay, self._next_hand)

    def _start_hand(self) -> None:
        if self.status != "playing" or self.paused or self.hand_active:
            return
        now = self.clock()
        for p in self.players.values():
            if (not p.connected and p.disconnected_at is not None and now - p.disconnected_at > AWAY_AFTER
                    and not p.sitting_out):
                p.sitting_out = True
                p.away = "disconnected"
                self._log(f"{p.name} is away (disconnected) — sitting out", kind="system", pid=p.id)

        minutes = self.settings["blind_up_minutes"]
        if minutes and self.level_started_at and now - self.level_started_at >= minutes * 60:
            s = self.settings
            s["small_blind"] = min(s["small_blind"] * 2, _LIMITS["small_blind"][1])
            s["big_blind"] = min(s["big_blind"] * 2, _LIMITS["big_blind"][1])
            s["ante"] = min(s["ante"] * 2, _LIMITS["ante"][1])
            self.level_started_at = now
            self._log(f"⏫ Blinds up: {s['small_blind']:,}/{s['big_blind']:,}", kind="system")

        ready = sorted(self._ready_players(), key=lambda p: p.seat)
        if len(ready) < 2:
            self.hand = None
            self.hand_settled = True
            self.next_hand_at = None
            return

        seats = [p.seat for p in ready]
        if self.button_seat is None:
            self.button_seat = self.rng.choice(seats)
        else:
            self.button_seat = next((s for s in seats if s > self.button_seat), seats[0])
        self.hand_no += 1
        sb, bb, ante = self._blinds()
        self.hand = Hand.start(self.hand_no, [(p.id, p.seat, p.stack) for p in ready], self.button_seat,
                               sb, bb, ante, deck=shuffled_deck(self.rng))
        self.hand_settled = False
        self.next_hand_at = None
        self._turn_key = None
        dealer = next(p for p in ready if p.seat == self.button_seat)
        ante_txt = f" · ante {ante:,}" if ante else ""
        self._log(f"Hand #{self.hand_no} · blinds {sb:,}/{bb:,}{ante_txt} · {dealer.name} deals", kind="hand")
        self._after_hand_change()

    def _after_hand_change(self) -> None:
        self._drain_hand_log()
        if self.hand and self.hand.phase == "complete" and not self.hand_settled:
            self._settle_hand()
        self._sync_timers()

    def _settle_hand(self) -> None:
        h = self.hand
        self.hand_settled = True
        start_total = sum(p.start_stack for p in h.players)
        end_total = sum(p.stack for p in h.players)
        if start_total != end_total:  # should be impossible; the fuzz tests guard this
            log.error("room %s hand %s: chip mismatch %s != %s", self.code, h.number, start_total, end_total)
        for hp in h.players:
            p = self.players.get(hp.id)
            if p is not None:
                p.stack = hp.stack
        delay = UNCONTESTED_DELAY
        if h.showdown:
            delay = SHOWDOWN_DELAY + EXTRA_POT_DELAY * max(0, len(h.results) - 1)
        self._schedule_next_hand(delay)

    def _next_hand(self) -> None:
        self.next_hand_at = None
        # Departures, chips granted mid-hand.
        for p in list(self.players.values()):
            if p.pending_chips:
                p.stack += p.pending_chips
                p.pending_chips = 0
            if p.leaving:
                self._remove(p)
        if self.status != "playing":
            self._changed()
            return
        if self.paused:  # keep the last result on the table until the host resumes
            self._changed()
            return
        with_chips = [p for p in self.players.values() if p.stack > 0]
        if len(self.players) >= 2 and len(with_chips) == 1 and not self.settings["allow_rebuy"]:
            self.hand = None
            self._game_over(with_chips[0])
            self._changed()
            return
        self._start_hand()
        self._changed()

    def _sync_timers(self) -> None:
        h = self.hand
        if h is None or h.phase == "complete":
            self._clear_timer("turn")
            self._clear_timer("runout")
            self.turn_deadline = None
            self.turn_started = None
            return
        if h.phase == "runout":
            self._clear_timer("turn")
            self.turn_deadline = None
            self.turn_started = None
            if "runout" not in self._timers:
                self._set_timer("runout", RUNOUT_DELAY, self._on_runout)
            return

        now = self.clock()
        key = (h.number, h.action_seq, h.to_act)
        if key != self._turn_key:
            self._turn_key = key
            self.turn_started = now
            seconds = self.settings["turn_seconds"]
            self._turn_base = now + seconds if seconds else None
        actor = self.players.get(h.players[h.to_act].id)
        deadline = None if self.paused else self._turn_base
        if not self.paused and (actor is None or not actor.connected):
            since = max(self.turn_started, (actor.disconnected_at if actor else None) or now)
            grace = since + DISCONNECT_GRACE
            deadline = grace if deadline is None else min(deadline, grace)
        if deadline is not None and self._restore_grace and deadline < self._restore_grace:
            deadline = self._restore_grace  # everyone gets time to reconnect after a restart
        self.turn_deadline = deadline
        if deadline is None:
            self._clear_timer("turn")
        else:
            self._set_timer("turn", deadline - now, self._on_turn_timeout)

    def _on_turn_timeout(self) -> None:
        h = self.hand
        if h is None or h.phase != "betting":
            return
        if self.turn_deadline is None or self.clock() < self.turn_deadline - 0.05:
            self._sync_timers()
            return
        idx = h.to_act
        hp = h.players[idx]
        p = self.players.get(hp.id)
        legal = h.legal_actions(idx)
        name = p.name if p else "Someone"
        self._log(f"{name} ran out of time", kind="warn", pid=hp.id)
        h.act(hp.id, "check" if legal["check"] else "fold")
        if p is not None:
            p.missed += 1
            if (not p.connected or p.missed >= 2) and not p.sitting_out and not p.leaving:
                p.sitting_out = True
                p.away = "disconnected" if not p.connected else "timeout"
                self._log(f"{name} is sitting out", kind="system", pid=p.id)
        self._after_hand_change()
        self._changed()

    def _on_runout(self) -> None:
        h = self.hand
        if h is None or h.phase != "runout":
            return
        h.runout_step()
        self._after_hand_change()
        self._changed()

    # ---------------------------------------------------------------- views

    def _display_stack(self, p: Player) -> int:
        if self.hand_active:
            hp = self.hand.player(p.id)
            if hp is not None:
                return hp.stack
        return p.stack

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

    def waiting_reason(self) -> str | None:
        base = super().waiting_reason()
        if base or self.status != "playing":
            return base
        if self.hand_active or self.next_hand_at is not None:
            return None
        if len(self.players) < 2:
            return "Waiting for more players"
        with_chips = [p for p in self.players.values() if p.stack > 0]
        if len(with_chips) <= 1:
            if self.settings["allow_rebuy"]:
                return "Waiting for a rebuy — or the host can end the game"
            return "Waiting for players with chips"
        return "Waiting for players to sit in"

    def player_view(self, p: Player) -> dict:
        in_hand = self.in_active_hand(p.id)
        return {
            "stack": self._display_stack(p),
            "sitting_out": p.sitting_out,
            "away": p.away,
            "leaving": p.leaving,
            "buy_in": p.buy_in,
            "net": p.stack + p.pending_chips - p.buy_in,
            "pending_chips": p.pending_chips,
            "rebuys": p.rebuys,
            "in_hand": in_hand,
            "busted": p.stack == 0 and not in_hand,
        }

    def room_view(self) -> dict:
        ms = lambda t: int(t * 1000) if t else None  # noqa: E731
        minutes = self.settings["blind_up_minutes"]
        blind_up_at = None
        if minutes and self.level_started_at and self.status == "playing":
            blind_up_at = ms(self.level_started_at + minutes * 60)
        return {"hand_no": self.hand_no, "next_hand_at": ms(self.next_hand_at), "blind_up_at": blind_up_at}

    def game_view(self, pid, view: dict) -> None:
        ms = lambda t: int(t * 1000) if t else None  # noqa: E731
        view["hand"] = None
        h = self.hand
        if h is None:
            return
        hv = h.view(pid)
        hv["deadline"] = ms(self.turn_deadline)
        hv["turn_started"] = ms(self.turn_started)
        view["hand"] = hv
        hp = h.player(pid)
        if hp is not None:
            if not hp.folded:
                view["my_hand"] = describe_cards(hp.hole + h.board)
            if h.phase == "betting" and h.to_act is not None and h.players[h.to_act].id == pid:
                legal = h.legal_actions(h.to_act)
                legal["seq"] = h.action_seq
                legal["hand"] = h.number
                view["legal"] = legal

    # -------------------------------------------------------- persistence

    def dump(self) -> dict:
        return {
            "hand": self.hand.to_dict() if self.hand else None,
            "hand_settled": self.hand_settled,
            "hand_no": self.hand_no,
            "button_seat": self.button_seat,
            "level_started_at": self.level_started_at,
        }

    def load(self, data: dict) -> None:
        self.hand = Hand.from_dict(data["hand"]) if data.get("hand") else None
        self.hand_settled = data.get("hand_settled", True)
        self.hand_no = data.get("hand_no", 0)
        self.button_seat = data.get("button_seat")
        self.level_started_at = data.get("level_started_at")

    def on_restore(self, now: float) -> None:
        self._turn_key = None
        if self.hand is not None and self.hand.phase == "complete":
            self.hand_settled = True
            self._schedule_next_hand(SHOWDOWN_DELAY)
        elif self.hand is not None:
            self._restore_grace = now + 60
            self._sync_timers()
        elif self.status == "playing":
            self._schedule_next_hand(5.0)
