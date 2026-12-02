"""A blackjack table: everyone plays against the house.

Chips, grants, rebuys and cash-outs come from ``felt.chip_room.ChipRoom``.
This class runs the table: the shoe (reshuffled at the cut card, its full
order published for verification when it's retired), the betting window,
the insurance window, the turn clock, and the dealer's paced draw.

Round cycle:  betting → round (insurance → play → dealer) → results → betting …
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from felt.chip_room import ChipPlayer, ChipRoom
from felt.room import GameError, as_int

from .engine import DECK_CHOICES, BlackjackError, Round, Shoe

log = logging.getLogger("felt.blackjack")

MAX_PLAYERS = 7
BET_WINDOW = 15.0  # once someone bets, the rest have this long
ALL_IN_DELAY = 1.2  # everyone has bet (or skipped): deal after this
INSURANCE_WINDOW = 10.0
DEALER_STEP = 0.9
RESULT_DELAY = 4.5
DISCONNECT_GRACE = 15.0
RESTORE_GRACE = 60.0

DEFAULT_SETTINGS = {
    "starting_stack": 1000,
    "decks": 6,
    "min_bet": 10,
    "max_bet": 500,
    "penetration": 75,
    "h17": False,
    "surrender": False,
    "turn_seconds": 20,
    "allow_rebuy": True,
    "odds_help": True,
    "count_help": False,
}

_SCHEMA = {
    "starting_stack": (1, 1_000_000_000, "Starting chips"),
    "decks": (1, 8, "Decks in the shoe"),
    "min_bet": (1, 100_000_000, "Minimum bet"),
    "max_bet": (0, 1_000_000_000, "Maximum bet"),
    "penetration": (50, 90, "Shoe penetration"),
    "turn_seconds": (0, 600, "Turn timer"),
    "h17": bool,
    "surrender": bool,
    "allow_rebuy": bool,
    "odds_help": bool,
    "count_help": bool,
}


@dataclass
class Player(ChipPlayer):
    last_bet: int = 0
    auto_rebet: bool = False
    leaving: bool = False
    missed: int = 0


class Room(ChipRoom):
    GAME = "blackjack"
    TITLE = "Blackjack"
    MAX_PLAYERS = MAX_PLAYERS
    MIN_PLAYERS = 1
    ROUND_WORD = "round"
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Player = Player

    @classmethod
    def validate_settings(cls, s: dict) -> None:
        if s["decks"] not in DECK_CHOICES:
            raise GameError("Pick 1, 2, 4, 6 or 8 decks")
        if s["max_bet"] and s["max_bet"] < s["min_bet"]:
            raise GameError("The maximum bet can't be below the minimum")
        if s["min_bet"] > s["starting_stack"]:
            raise GameError("The minimum bet can't be more than the starting chips")
        if 0 < s["turn_seconds"] < 5:
            raise GameError("Turn timer must be at least 5 seconds (or 0 for no limit)")

    def setup(self) -> None:
        self.shoe: Shoe | None = None
        self.round: Round | None = None
        self.phase = "idle"  # idle | betting | round | results
        self.bets: dict[str, int] = {}
        self.skipped: set[str] = set()
        self.round_no = 0
        self.deal_at: float | None = None
        self.next_at: float | None = None
        self.turn_deadline: float | None = None
        self.turn_started: float | None = None
        self._turn_key = None
        self._turn_base: float | None = None
        self._restore_grace: float | None = None

    # ------------------------------------------------------------ helpers

    @property
    def round_live(self) -> bool:
        return self.phase == "round" and self.round is not None and self.round.phase not in ("done", "void")

    def in_round(self, pid) -> bool:
        return self.round_live and any(s.id == pid for s in self.round.spots)

    def chips_locked(self, p) -> bool:
        return self.in_round(p.id)

    def is_busted(self, p) -> bool:
        return p.stack < self.settings["min_bet"]

    def after_chips(self, p) -> None:
        if self.phase == "betting":
            self._check_bets()

    def _rules(self) -> dict:
        s = self.settings
        return {"h17": s["h17"], "surrender": s["surrender"]}

    def _drain(self) -> None:
        r = self.round
        if r is None:
            return
        for e in r.log:
            pid = e.get("pid")
            text = f"{self._name(pid)} {e['text']}" if pid else e["text"]
            self._log(text, kind=e.get("kind", "action"), pid=pid, cards=e.get("cards"))
        r.log.clear()

    def _publish_shoes(self) -> None:
        if not self.shoe:
            return
        for rv in self.shoe.retired:
            self._emit({"type": "shoe", **rv})
            self._log(f"🔒 Shoe #{rv['number']} retired — its full order is published so anyone can check the deal",
                      kind="fair")
        self.shoe.retired.clear()

    # --------------------------------------------------------- membership

    def on_connect(self, p) -> None:
        if self.phase == "betting":
            self._check_bets()

    def on_disconnect(self, p) -> None:
        if self.phase == "betting":
            self._check_bets()

    def on_leave(self, p, kicked: bool) -> bool:
        self.bets.pop(p.id, None)
        self.skipped.discard(p.id)
        if self.in_round(p.id):
            p.leaving = True
            if not kicked:
                self._log(f"{p.name} will leave after this round", kind="system", pid=p.id)
            if self.round.force_out(p.id):
                self._after_round_change()
            return True
        if self.phase == "betting":
            self._check_bets(exclude=p.id)
        return False

    # ------------------------------------------------------- game control

    def start(self, pid) -> None:
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("The table is already open")
        if self.status == "over":
            raise GameError("Start a new game first")
        if not any(not self.is_busted(p) for p in self.players.values()):
            raise GameError("Nobody has enough chips to bet")
        self.status = "playing"
        self.paused = False
        s = self.settings
        limits = f"bets {s['min_bet']:,}–{s['max_bet']:,}" if s["max_bet"] else f"minimum bet {s['min_bet']:,}"
        self._log(f"Table open! {s['decks']}-deck shoe · {limits}", kind="system")
        self._open_betting()
        self._changed()

    def _shuffle_if_needed(self) -> None:
        s = self.settings
        shoe = self.shoe
        reason = None
        if shoe is None:
            reason = "new"
        elif shoe.decks != s["decks"] or shoe.penetration != s["penetration"]:
            reason = "settings"
        elif shoe.due:
            reason = "cut"
        if reason is None:
            return
        if shoe is None:
            self.shoe = Shoe.fresh(s["decks"], s["penetration"], rng=self.rng)
        else:
            shoe.retired.append(shoe.reveal())
            new = Shoe.fresh(s["decks"], s["penetration"], rng=self.rng, number=shoe.number + 1)
            new.retired = shoe.retired
            self.shoe = new
            self._publish_shoes()
        why = " — the cut card came out" if reason == "cut" else ""
        self._log(f"🔀 Fresh {s['decks']}-deck shoe{why}. The order is locked in before any bet.", kind="hand")

    def _open_betting(self) -> None:
        self.apply_pending()
        for p in list(self.players.values()):
            if p.leaving:
                self._remove(p)
        if self.status != "playing":
            return
        self.next_at = None
        self._shuffle_if_needed()
        self.round = None
        self.phase = "betting"
        self.bets = {}
        self.skipped = set()
        self.deal_at = None
        self._clear_timer("deal")
        cap = self.settings["max_bet"] or None
        for p in self.players.values():
            if p.auto_rebet and p.connected and p.last_bet:
                amount = min(p.last_bet, cap) if cap else p.last_bet
                if self.settings["min_bet"] <= amount <= p.stack:
                    self.bets[p.id] = amount
        self._check_bets()

    def _eligible(self, exclude=None) -> list:
        return [p for p in self.players.values()
                if p.id != exclude and p.connected and not p.leaving and not self.is_busted(p)]

    def _check_bets(self, exclude=None) -> None:
        """Schedule the deal: a window once someone bets, sooner once everyone has decided."""
        if self.phase != "betting" or self.status != "playing":
            return
        if not self.bets:
            self.deal_at = None
            self._clear_timer("deal")
            return
        if self.paused:
            self._clear_timer("deal")
            self.deal_at = None
            return
        now = self.clock()
        decided = set(self.bets) | self.skipped
        everyone = all(p.id in decided for p in self._eligible(exclude))
        target = now + (ALL_IN_DELAY if everyone else BET_WINDOW)
        if self.deal_at is None or target < self.deal_at - 0.01:  # only ever brings the deal closer
            self.deal_at = target
            self._set_timer("deal", target - now, self._deal)

    def _deal(self) -> None:
        self.deal_at = None
        if self.phase != "betting" or self.status != "playing" or self.paused:
            return
        entrants = []
        for pid, bet in self.bets.items():
            p = self.players.get(pid)
            if p and not p.leaving and bet <= p.stack:
                entrants.append((pid, p.seat, p.stack, bet))
        if not entrants:
            self.bets = {}
            self._changed()
            return
        self.round_no += 1
        self.round = Round.start(self.round_no, entrants, self.shoe, self._rules())
        self.phase = "round"
        self.bets = {}
        self.skipped = set()
        self._turn_key = None
        total = sum(e[3] for e in entrants)
        self._log(f"Round {self.round_no} · {len(entrants)} {'hand' if len(entrants) == 1 else 'hands'} · "
                  f"{total:,} on the table", kind="hand")
        self._after_round_change()
        self._changed()

    def _after_round_change(self) -> None:
        self._drain()
        self._publish_shoes()
        r = self.round
        if r is None or self.phase != "round":
            self._sync_timers()
            return
        if r.phase == "done":
            for s in r.spots:
                p = self.players.get(s.id)
                if p is not None:
                    p.stack = s.stack
            self.phase = "results"
            delay = RESULT_DELAY + 0.4 * sum(1 for s in r.spots for h in s.hands if h.result == "blackjack")
            self.next_at = self.clock() + delay
            self._set_timer("next", delay, self._after_results)
        elif r.phase == "dealer":
            if "dealer" not in self._timers:
                self._set_timer("dealer", DEALER_STEP, self._dealer_step)
        self._sync_timers()

    def _dealer_step(self) -> None:
        r = self.round
        if r is None or self.phase != "round" or r.phase != "dealer":
            return
        r.dealer_step()
        self._after_round_change()
        self._changed()

    def _after_results(self) -> None:
        self.next_at = None
        if self.status != "playing" or self.phase != "results":
            return
        if self.paused:
            self._changed()
            return
        self._open_betting()
        self._changed()

    def set_paused(self, pid, paused: bool) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The table isn't open")
        if paused == self.paused:
            return
        self.paused = paused
        if paused:
            self._log("Host paused the table — no new rounds, no turn timer", kind="system")
            if self.phase == "betting":
                self._check_bets()
        else:
            self._turn_key = None
            self._log("Host resumed the table", kind="system")
            if self.phase == "betting":
                self._check_bets()
            elif self.phase == "results" and "next" not in self._timers:
                self.next_at = self.clock() + 1.5
                self._set_timer("next", 1.5, self._after_results)
        self._sync_timers()
        self._changed()

    def end_game(self, pid) -> None:
        self._require_host(pid)
        if self.status != "playing":
            raise GameError("The table isn't open")
        if self.round_live:
            self.round.void()
            for s in self.round.spots:
                p = self.players.get(s.id)
                if p is not None:
                    p.stack = s.stack
            self._log(f"Round {self.round_no} cancelled — all bets returned", kind="system")
        for name in ("turn", "deal", "dealer", "next"):
            self._clear_timer(name)
        self.apply_pending()
        for p in list(self.players.values()):
            if p.leaving:
                self._remove(p)
        self.status = "over"
        self.phase = "idle"
        self.paused = False
        self.bets = {}
        self.deal_at = self.next_at = self.turn_deadline = None
        if self.shoe is not None:  # publish the last shoe so it can be checked too
            self.shoe.retired.append(self.shoe.reveal())
            self._publish_shoes()
            self.shoe = None
        rows = self.standings()
        self.winner_id = rows[0]["id"] if rows and rows[0]["net"] > 0 else None
        house = -sum(r["net"] for r in rows)
        self._log(f"Table closed · the house is {'up' if house >= 0 else 'down'} {abs(house):,}", kind="system")
        self._changed()

    def reset(self, pid) -> None:
        self._require_host(pid)
        if self.status == "playing":
            raise GameError("Close the table first")
        stack = self.reset_chips()
        for p in self.players.values():
            p.last_bet = 0
            p.auto_rebet = False
            p.missed = 0
        self.round = None
        self.round_no = 0
        self.winner_id = None
        self.status = "lobby"
        self.phase = "idle"
        self._log(f"New game — everyone starts with {stack:,}", kind="system")
        self._changed()

    def settings_changed(self, old: dict, new: dict) -> None:
        later = " (from the next round)" if self.status == "playing" else ""
        if (new["decks"], new["penetration"]) != (old["decks"], old["penetration"]):
            self._log(f"Shoe: {new['decks']} decks, cut at {new['penetration']}% — new shoe from the next round",
                      kind="system")
        if (new["min_bet"], new["max_bet"]) != (old["min_bet"], old["max_bet"]):
            cap = f"–{new['max_bet']:,}" if new["max_bet"] else "+"
            self._log(f"Bets: {new['min_bet']:,}{cap}{later}", kind="system")
        if new["h17"] != old["h17"]:
            self._log(("Dealer hits soft 17" if new["h17"] else "Dealer stands on soft 17") + later, kind="system")
        if new["surrender"] != old["surrender"]:
            self._log(("Late surrender allowed" if new["surrender"] else "No surrender") + later, kind="system")
        if new["turn_seconds"] != old["turn_seconds"]:
            t = f"{new['turn_seconds']}s" if new["turn_seconds"] else "off"
            self._log(f"Turn timer: {t}", kind="system")
            self._turn_key = None
            self._sync_timers()
        if new["allow_rebuy"] != old["allow_rebuy"]:
            self._log("Rebuys are " + ("on" if new["allow_rebuy"] else "off"), kind="system")
        if new["starting_stack"] != old["starting_stack"]:
            self._log(f"Buy-in is now {new['starting_stack']:,}", kind="system")
        if new["odds_help"] != old["odds_help"]:
            self._log("Odds & strategy hints " + ("on" if new["odds_help"] else "off"), kind="system")
        if new["count_help"] != old["count_help"]:
            self._log("Count helper " + ("on" if new["count_help"] else "off"), kind="system")

    # ----------------------------------------------------------- commands

    def cmd_start(self, pid, msg):
        self.start(pid)

    def cmd_pause(self, pid, msg):
        self.set_paused(pid, bool(msg.get("value")))

    def cmd_end(self, pid, msg):
        self.end_game(pid)

    def cmd_reset(self, pid, msg):
        self.reset(pid)

    def cmd_bet(self, pid, msg):
        p = self._player(pid)
        if self.status != "playing" or self.phase != "betting":
            raise GameError("Bets are closed — wait for the next round", "stale")
        amount = as_int(msg.get("amount"), "Bet")
        s = self.settings
        if amount == 0:
            self.bets.pop(pid, None)
            self.skipped.add(pid)
        else:
            if amount < s["min_bet"]:
                raise GameError(f"The minimum bet is {s['min_bet']:,}")
            if s["max_bet"] and amount > s["max_bet"]:
                raise GameError(f"The maximum bet is {s['max_bet']:,}")
            if amount > p.stack:
                raise GameError("You don't have that many chips")
            self.bets[pid] = amount
            self.skipped.discard(pid)
            p.last_bet = amount
            p.missed = 0
        self._check_bets()
        self._changed()

    def cmd_rebet(self, pid, msg):
        p = self._player(pid)
        p.auto_rebet = bool(msg.get("value"))
        self._changed()

    def _move(self, pid, msg, fn) -> None:
        self._player(pid)
        r = self.round
        if not self.round_live:
            raise GameError("There's nothing to act on right now", "stale")
        seq, rnd = msg.get("seq"), msg.get("round")
        if (seq is not None and seq != r.seq) or (rnd is not None and rnd != r.number):
            raise GameError("The table moved on — take another look", "stale")
        try:
            fn(r)
        except BlackjackError as e:
            raise GameError(str(e)) from None
        self.players[pid].missed = 0
        self._after_round_change()
        self._changed()

    def cmd_hit(self, pid, msg):
        self._move(pid, msg, lambda r: r.hit(pid))

    def cmd_stand(self, pid, msg):
        self._move(pid, msg, lambda r: r.stand(pid))

    def cmd_double(self, pid, msg):
        self._move(pid, msg, lambda r: r.double(pid))

    def cmd_split(self, pid, msg):
        self._move(pid, msg, lambda r: r.split(pid))

    def cmd_surrender(self, pid, msg):
        self._move(pid, msg, lambda r: r.surrender(pid))

    def cmd_insure(self, pid, msg):
        take = bool(msg.get("value"))
        self._move(pid, {"round": msg.get("round")}, lambda r: r.insure(pid, take))

    # ----------------------------------------------------------- timers

    def _sync_timers(self) -> None:
        r = self.round
        if not self.round_live or r.phase not in ("insurance", "play"):
            self._clear_timer("turn")
            self.turn_deadline = None
            self.turn_started = None
            return
        now = self.clock()
        if r.phase == "insurance":
            key = ("insurance", r.number)
            if key != self._turn_key:
                self._turn_key = key
                self.turn_started = now
                self._turn_base = now + INSURANCE_WINDOW
            deadline = None if self.paused else self._turn_base
        else:
            actor_id = r.on_clock()
            key = (r.number, r.seq, actor_id)
            if key != self._turn_key:
                self._turn_key = key
                self.turn_started = now
                seconds = self.settings["turn_seconds"]
                self._turn_base = now + seconds if seconds else None
            actor = self.players.get(actor_id)
            deadline = None if self.paused else self._turn_base
            if not self.paused and (actor is None or not actor.connected or actor.leaving):
                since = max(self.turn_started, (actor.disconnected_at if actor else None) or now)
                grace = since + (DISCONNECT_GRACE if actor and not actor.leaving else 0.5)
                deadline = grace if deadline is None else min(deadline, grace)
        if deadline is not None and self._restore_grace and deadline < self._restore_grace:
            deadline = self._restore_grace
        self.turn_deadline = deadline
        if deadline is None:
            self._clear_timer("turn")
        else:
            self._set_timer("turn", deadline - now, self._on_turn_timeout)

    def _on_turn_timeout(self) -> None:
        r = self.round
        if not self.round_live:
            return
        if self.turn_deadline is None or self.clock() < self.turn_deadline - 0.05:
            self._sync_timers()
            return
        if r.phase == "insurance":
            r.close_insurance()
        elif r.phase == "play":
            pid = r.on_clock()
            p = self.players.get(pid)
            name = p.name if p else "Someone"
            self._log(f"{name} ran out of time — stands", kind="warn", pid=pid)
            r.stand(pid)
            if p is not None:
                p.missed += 1
                if p.missed >= 2 and p.auto_rebet:
                    p.auto_rebet = False
                    self._log(f"{name} seems to be away — auto-rebet off", kind="system", pid=pid)
        self._after_round_change()
        self._changed()

    # ---------------------------------------------------------------- views

    def waiting_reason(self) -> str | None:
        base = super().waiting_reason()
        if base:
            return base
        if self.phase == "betting" and not any(not self.is_busted(p) for p in self.players.values()):
            return "Everyone's out of chips — rebuy, or the host can add chips"
        return None

    def player_view(self, p) -> dict:
        spot = None
        if self.round is not None and self.phase in ("round", "results"):
            spot = next((s for s in self.round.spots if s.id == p.id), None)
        return {
            **self.chip_view(p, spot.stack if spot and self.round_live else None),
            "bet": self.bets.get(p.id),
            "skipped": p.id in self.skipped,
            "last_bet": p.last_bet,
            "auto_rebet": p.auto_rebet,
            "leaving": p.leaving,
            "in_round": spot is not None,
            "busted": self.is_busted(p) and spot is None,
        }

    def room_view(self) -> dict:
        ms = lambda t: int(t * 1000) if t else None  # noqa: E731
        house = -sum(r["net"] for r in self.standings())
        return {
            "phase": self.phase,
            "round_no": self.round_no,
            "deal_at": ms(self.deal_at),
            "next_at": ms(self.next_at),
            "shoe": self.shoe.view(self.settings["count_help"]) if self.shoe else None,
            "house": house,
        }

    def game_view(self, pid, view: dict) -> None:
        ms = lambda t: int(t * 1000) if t else None  # noqa: E731
        view["round"] = None
        r = self.round
        if r is None:
            return
        rv = r.view()
        rv["deadline"] = ms(self.turn_deadline)
        rv["turn_started"] = ms(self.turn_started)
        view["round"] = rv
        if self.round_live:
            legal = r.legal_for(pid)
            if legal is not None:
                view["legal"] = legal

    # -------------------------------------------------------- persistence

    def dump(self) -> dict:
        return {
            "shoe": self.shoe.to_dict() if self.shoe else None,
            "round": self.round.to_dict() if self.round else None,
            "phase": self.phase,
            "bets": self.bets,
            "skipped": sorted(self.skipped),
            "round_no": self.round_no,
        }

    def load(self, data: dict) -> None:
        self.shoe = Shoe.from_dict(data["shoe"]) if data.get("shoe") else None
        self.round = Round.from_dict(data["round"], self.shoe) if data.get("round") and self.shoe else None
        self.phase = data.get("phase", "idle")
        self.bets = dict(data.get("bets") or {})
        self.skipped = set(data.get("skipped") or [])
        self.round_no = data.get("round_no", 0)
        if self.phase in ("round", "results") and self.round is None:
            self.phase = "idle"

    def on_restore(self, now: float) -> None:
        self._turn_key = None
        if self.status != "playing":
            return
        if self.phase == "betting" or self.phase == "idle":
            self.phase = "betting"
            self.deal_at = None
            self._check_bets()
        elif self.phase == "results":
            self.next_at = now + 3.0
            self._set_timer("next", 3.0, self._after_results)
        elif self.phase == "round":
            if self.round.phase in ("done", "void"):
                self._after_round_change()
                return
            self._restore_grace = now + RESTORE_GRACE
            if self.round.phase == "dealer":
                self._set_timer("dealer", 3.0, self._dealer_step)
            self._sync_timers()
