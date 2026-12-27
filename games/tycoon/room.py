"""A Tycoon (India edition) table.

``MatchRoom`` supplies the turn clock for whoever's turn it is (every action
restarts it; away players are played for), the scoreboard, pausing and
persistence. This class adds the auction clock — open auctions run until
nobody has bid for a few seconds, blind auctions until everyone has sealed a
bid or time runs out — and routes every command to the engine.
"""
from __future__ import annotations

from felt.match_room import MatchPlayer, MatchRoom
from felt.room import GameError, as_int

from .board import START_CASH, client_board
from .engine import Game, TycoonError, money

OPEN_START = 12.0  # an open auction runs at least this long…
OPEN_EXTEND = 7.0  # …and every bid gives everyone this long to answer
BLIND_SECONDS = 25.0
AUCTION_QUICK = 1.5  # everyone here has bid or folded: close almost at once
PRESENCE = 20.0
_BOARD = client_board()

DEFAULT_SETTINGS = {
    "rules": 0,  # 0 classic · 1 every property is ten shares
    "rounds": 0,
    "turn_seconds": 60,
    "start_cash": START_CASH,
}

_SCHEMA = {
    "rules": (0, 1, "Rules"),
    "rounds": (0, 200, "Round limit"),
    "turn_seconds": (0, 600, "Turn timer"),
    "start_cash": (500, 10_000, "Starting cash"),
}

Player = MatchPlayer


class Room(MatchRoom):
    GAME = "tycoon"
    TITLE = "Tycoon"
    MAX_PLAYERS = 8
    MIN_PLAYERS = 2
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTINGS_SCHEMA = _SCHEMA
    Engine = Game
    ENGINE_ERRORS = (TycoonError,)
    LEFT_TEXT = "{name} left — everything they owned goes back to the bank"

    def setup(self) -> None:
        super().setup()
        self.auction_deadline: float | None = None
        self._auction_key = None
        self._auction_frozen: float | None = None

    # ------------------------------------------------------------ MatchRoom hooks

    def new_match(self, players):
        try:
            g = Game.start([p.id for p in players], rng=self.rng, rounds=self.settings["rounds"],
                           cash=self.settings["start_cash"], classic=self.settings["rules"] == 0)
        except TycoonError as e:
            raise GameError(str(e)) from None
        g._rng = self.rng
        return g

    def load(self, data: dict) -> None:
        try:
            super().load(data)
        except TycoonError:
            # A game saved on an older board cannot continue on this one: keep the
            # room and its people, and send them back to the lobby.
            self.match = None
            self.game_no = data.get("game_no", 0)
            if self.status in ("playing", "over"):
                self.status = "lobby"
                self._log("The board was updated, so the game in progress was reset. Start a new one!", kind="system")
        if self.match is not None:
            self.match._rng = self.rng

    def started_text(self) -> str:
        r = self.settings["rounds"]
        return f"{len(self.match.order)} tycoons · {'classic rules' if self.match.classic else 'company rules'} · " + (f"{r} rounds" if r else "until one is left")

    def match_winners(self, m) -> list:
        return [p for p in (m.winners if m else []) if p in self.players]

    def win_text(self, winners: list) -> str | None:
        if not winners:
            return None
        m = self.match
        names = " and ".join(self._name(w) for w in winners)
        worth = m.net_worth(winners[0]) if m else 0
        return f"🏆 {names} {'tie for' if len(winners) > 1 else 'wins'} game {self.game_no} — net worth {money(worth)}"

    def match_player_view(self, p, playing: bool) -> dict:
        m = self.match
        if m is None or self.status == "lobby" or p.id not in m.players:
            return {}
        return {"worth": m.net_worth(p.id), "cash": m.players[p.id]["cash"]}

    def settings_changed(self, old: dict, new: dict) -> None:
        super().settings_changed(old, new)
        if new["rounds"] != old["rounds"]:
            r = new["rounds"]
            self._log("Game length: " + (f"{r} rounds" if r else "until one tycoon is left")
                      + (" (from the next game)" if self.live else ""), kind="system")
        if new["start_cash"] != old["start_cash"]:
            self._log(f"Starting cash: {money(new['start_cash'])}" + (" (from the next game)" if self.live else ""),
                      kind="system")

    # ------------------------------------------------------------ the auction clock

    def present_ids(self) -> set:
        now = self.clock()
        return {p.id for p in self.players.values()
                if not p.away and (p.connected or (p.disconnected_at and now - p.disconnected_at < PRESENCE))}

    def _sync_timers(self) -> None:
        super()._sync_timers()
        m = self.match
        a = m.auction if self.live and m is not None else None
        if a is None:
            self._clear_timer("auction")
            self.auction_deadline = None
            self._auction_key = None
            self._auction_frozen = None
            return
        now = self.clock()
        if self._auction_key != a["id"]:
            self._auction_key = a["id"]
            self.auction_deadline = now + (OPEN_START if a["mode"] == "open" else BLIND_SECONDS)
            self._auction_frozen = None
        if self.paused:
            if self._auction_frozen is None and self.auction_deadline:
                self._auction_frozen = max(3.0, self.auction_deadline - now)
            self._clear_timer("auction")
            self.auction_deadline = None
            return
        if self._auction_frozen is not None:
            self.auction_deadline = now + self._auction_frozen
            self._auction_frozen = None
        if self.auction_deadline is None:
            self.auction_deadline = now + OPEN_EXTEND
        if m.auction_settled(self.present_ids()):
            self.auction_deadline = min(self.auction_deadline, now + AUCTION_QUICK)
        self._set_timer("auction", self.auction_deadline - now, self._on_auction_timeout)

    def _on_auction_timeout(self) -> None:
        m = self.match
        if not self.live or m.auction is None or self.paused:
            return
        if self.auction_deadline is None or self.clock() < self.auction_deadline - 0.05:
            self._sync_timers()
            return
        m.close_auction(self.rng)
        self._turn_key = None
        self._after_change()
        self._changed()

    # ------------------------------------------------------------ commands

    def _do(self, pid, fn) -> None:
        self._player(pid)
        m = self.match
        if not self.live:
            raise GameError("The game isn't running", "stale")
        try:
            fn(m)
        except TycoonError as e:
            raise GameError(str(e)) from None
        self._acted(pid)
        self._after_change()
        self._changed()

    @staticmethod
    def _space(msg) -> int:
        return as_int(msg.get("space"), "Property")

    def cmd_roll(self, pid, msg):
        self._do(pid, lambda m: m.roll(pid, self.rng))

    def cmd_buy(self, pid, msg):
        self._do(pid, lambda m: m.buy(pid))

    def cmd_decline(self, pid, msg):
        self._do(pid, lambda m: m.decline(pid, msg.get("mode")))

    def cmd_endturn(self, pid, msg):
        self._do(pid, lambda m: m.end_turn(pid))

    def cmd_fine(self, pid, msg):
        self._do(pid, lambda m: m.pay_fine(pid))

    def cmd_usepass(self, pid, msg):
        self._do(pid, lambda m: m.use_pass(pid))

    def cmd_paydebt(self, pid, msg):
        self._do(pid, lambda m: m.pay_debt(pid, self.rng))

    def cmd_bankrupt(self, pid, msg):
        self._do(pid, lambda m: m.go_bankrupt(pid))

    def cmd_build(self, pid, msg):
        idx = self._space(msg)
        self._do(pid, lambda m: m.build(pid, idx))

    def cmd_demolish(self, pid, msg):
        idx = self._space(msg)
        self._do(pid, lambda m: m.demolish(pid, idx))

    def cmd_mortgage(self, pid, msg):
        idx = self._space(msg)
        self._do(pid, lambda m: m.mortgage(pid, idx))

    def cmd_redeem(self, pid, msg):
        idx = self._space(msg)
        self._do(pid, lambda m: m.redeem(pid, idx))

    def cmd_sellbank(self, pid, msg):
        idx, k = self._space(msg), as_int(msg.get("count"), "Shares")
        self._do(pid, lambda m: m.sell_to_bank(pid, idx, k))

    def cmd_buybank(self, pid, msg):
        idx, k = self._space(msg), as_int(msg.get("count"), "Shares")
        self._do(pid, lambda m: m.buy_from_bank(pid, idx, k))

    def cmd_float(self, pid, msg):
        idx, k = self._space(msg), as_int(msg.get("count"), "Shares")
        self._do(pid, lambda m: m.float_shares(pid, idx, k, msg.get("mode")))

    def cmd_bid(self, pid, msg):
        amount = as_int(msg.get("amount"), "Bid")
        m = self.match
        aid = msg.get("auction")
        if self.live and m.auction is not None and aid is not None and aid != m.auction["id"]:
            raise GameError("That auction is over", "stale")
        self._do(pid, lambda m: m.bid(pid, amount))
        if self.live and m.auction is not None and m.auction["mode"] == "open" and self.auction_deadline:
            self.auction_deadline = max(self.auction_deadline, self.clock() + OPEN_EXTEND)
            self._sync_timers()

    def cmd_fold(self, pid, msg):
        self._do(pid, lambda m: m.fold_bid(pid))

    def cmd_offer(self, pid, msg):
        to = msg.get("to")
        give, get = msg.get("give") or {}, msg.get("get") or {}
        self._do(pid, lambda m: m.propose(pid, to, give, get))
        p = self.players.get(to)
        if p:
            self._emit({"type": "offer", "from": pid, "to": [to]})

    def cmd_respond(self, pid, msg):
        tid = as_int(msg.get("id"), "Offer")
        self._do(pid, lambda m: m.respond(pid, tid, bool(msg.get("accept"))))

    def cmd_withdraw(self, pid, msg):
        tid = as_int(msg.get("id"), "Offer")
        self._do(pid, lambda m: m.cancel_trade(pid, tid))

    # ------------------------------------------------------------ views

    def room_view(self) -> dict:
        out = super().room_view()
        out["auction_deadline"] = int(self.auction_deadline * 1000) if self.auction_deadline else None
        if self.match is None:
            out["board"] = _BOARD  # so the lobby can show the city
        return out

    def game_view(self, pid, view: dict) -> None:
        super().game_view(pid, view)
        if view.get("match") is not None:
            view["match"]["board"] = _BOARD

    def standings(self) -> list[dict]:
        rows = super().standings()
        m = self.match
        if m is not None and self.status != "lobby":
            for r in rows:
                if r["id"] in m.players:
                    r["worth"] = m.net_worth(r["id"])
        return rows

