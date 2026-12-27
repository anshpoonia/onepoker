"""Tycoon (India edition): a property-trading game with two sets of rules.

The loop is the classic roll-and-move: buy what you land on (or send it to
auction), collect rent, build, trade, and bankrupt everybody else.

**Classic** (``classic=True``) plays the way everyone knows. A property belongs to one
player. Own every city in a state and its rent doubles, and you can build there, evenly,
while the bank's houses last. Mortgage what you own to raise money. When somebody passes on
a property it's auctioned, and a bankrupt player's cities go to whoever finished them off,
or under the hammer. In the data a property still has ten shares; they just never part.

**Company rules** split ownership up:

* **Every property is 10 shares.** Buying from the bank gets you all ten.
* **Rent is a dividend.** Whoever lands pays rent, split among the shareholders
  by how many shares each holds (you never pay rent on your own shares).
* **Raise money without selling out:** float some of your shares at auction
  (open or blind; they always sell to the top bid), sell shares to the bank at
  half their value, or trade them.
* **Shares the bank holds** can be bought back by anyone at full value (half
  price while you're at Sunday Bazaar).
* **Control.** The player with the most shares of a property controls it
  (that's what station and utility rents count). A state (colour group) gets
  a **Chair** once every lot in it is owned and one player holds more than half
  of all its shares. The Chair alone can build — and buildings raise the rent
  every shareholder of that lot collects.
* **Bankrupt?** Your shares go to whoever you owed (or back to the bank).

The game ends when one player is left, or after the round limit, when the
richest player by net worth (cash + the value of their shares) wins.

Pure and deterministic given an rng; the room drives timers and auctions'
deadlines. Every public method either applies a legal move or raises
``TycoonError`` without changing anything.
"""
from __future__ import annotations

import random

from .board import (AUDIT_FINE, AUDIT_SPACE, BOARD_ID, BROKERAGE, BUYABLE, CLASSIC_DECKS, CURRENCY, DECK_NAMES, DECKS, DIVIDEND_PER_SHARE,
                    GROUP_LOTS, GROUPS, GST_MOST, HOUSES, LEVEL_MULT, MARKET_SPACE, MAX_LEVEL, METRO_RENT, METROS, N_SPACES, PROPS, SALARY,
                    SHARES, SPACES, START_CASH, TAX_MIN, TAX_RATE, TOWERS, UTILITIES, UTILITY_MULT, bank_buyback, base_rent, build_cost,
                    interest, mortgage, share_price)

BANK = "bank"
MAX_OPEN_TRADES = 3


class TycoonError(Exception):
    pass


def money(n: int) -> str:
    return f"-{CURRENCY}{-n:,}" if n < 0 else f"{CURRENCY}{n:,}"


class Game:
    def __init__(self):
        self.order: list[str] = []  # turn order (seat order)
        self.players: dict[str, dict] = {}
        self.props: dict[str, dict] = {}  # str(space) -> {"shares": {holder: n}, "level": int, "ctrl": pid}
        self.turn = 0
        self.phase = "roll"  # roll | buy | manage | debt | over
        self.again = False  # rolled doubles: roll again after this move
        self.doubles = 0
        self.dice = [1, 1]
        self.dice_n = 0
        self.card: dict | None = None
        self.card_n = 0
        self.debt: dict | None = None  # {"amount", "to": {holder: amount}, "reason"}
        self.pending_buy: int | None = None
        self.market = False  # Sunday Bazaar this turn: bank shares at half price
        self.auction: dict | None = None
        self.auction_n = 0
        self.last_auction: dict | None = None
        self.trades: list[dict] = []
        self.trade_n = 0
        self.decks: dict[str, list[str]] = {}
        self.round_no = 1
        self.rounds = 0  # 0 = play until one player is left
        self.out: list[str] = []  # bankrupt, in order
        self.winners: list[str] = []
        self.winner: str | None = None
        self.round = 0  # bumps every turn (stale guard)
        self.seq = 0
        self.classic = False
        self.estate: list[int] = []  # a bankrupt player's cities, waiting to be auctioned (classic)
        self.log: list[dict] = []

    # ------------------------------------------------------------ setup

    @classmethod
    def start(cls, ids, *, rng, rounds: int = 0, cash: int = START_CASH, classic: bool = False) -> "Game":
        ids = list(ids)
        if not 2 <= len(ids) <= 8:
            raise TycoonError("Tycoon needs 2 to 8 players")
        g = cls()
        g.order = ids
        g.players = {p: {"id": p, "cash": cash, "pos": 0, "audit": False, "tries": 0, "passes": 0,
                         "bankrupt": False} for p in ids}
        g.rounds = rounds
        g.classic = classic
        for deck, cards in DECKS.items():
            pile = [c["id"] for c in cards]
            rng.shuffle(pile)
            g.decks[deck] = pile
        g._say(f"🇮🇳 Tycoon India is open for business — {money(cash)} each, salary {money(SALARY)}", kind="system")
        if classic:  # highest roll goes first; ties roll again
            left = list(ids)
            while len(left) > 1:
                rolls = {p: rng.randint(1, 6) + rng.randint(1, 6) for p in left}
                left = [p for p in left if rolls[p] == max(rolls.values())]
            g.turn = ids.index(left[0])
            g._say("rolls highest and goes first", pid=left[0], kind="system")
        return g

    # ------------------------------------------------------------ queries

    @property
    def current(self) -> str:
        return self.order[self.turn]

    def active(self) -> list[str]:
        return [p for p in self.order if not self.players[p]["bankrupt"]]

    def prop(self, idx) -> dict | None:
        return self.props.get(str(idx))

    def held(self, pid, idx) -> int:
        pr = self.prop(idx)
        return pr["shares"].get(pid, 0) if pr else 0

    def owner(self, idx) -> str | None:
        """Whose property it is, in classic rules."""
        pr = self.prop(idx)
        return next(iter(pr["shares"])) if pr else None

    def bank_stock(self) -> tuple[int, int]:
        """Houses and towers the bank still has (classic)."""
        levels = [pr["level"] for pr in self.props.values()]
        return HOUSES - sum(n for n in levels if n < MAX_LEVEL), TOWERS - levels.count(MAX_LEVEL)

    def built_in(self, group: int) -> bool:
        return any(self.prop(i) and self.prop(i)["level"] for i in GROUP_LOTS[group])

    def chair(self, group: int) -> str | None:
        lots = GROUP_LOTS[group]
        if any(self.prop(i) is None for i in lots):
            return None
        if self.classic:  # all of it, or nothing
            owners = {self.owner(i) for i in lots}
            return owners.pop() if len(owners) == 1 and BANK not in owners else None
        totals: dict[str, int] = {}
        for i in lots:
            for h, n in self.prop(i)["shares"].items():
                if h != BANK:
                    totals[h] = totals.get(h, 0) + n
        if not totals:
            return None
        best = max(totals, key=lambda h: totals[h])
        return best if totals[best] * 2 > SHARES * len(lots) else None

    def rent(self, idx, dice_total: int) -> int:
        sp = SPACES[idx]
        pr = self.prop(idx)
        if pr is None or pr.get("mortgaged"):
            return 0
        if sp["kind"] == "lot":
            base = base_rent(sp["price"])
            if pr["level"] == 0:
                return base * (2 if self.chair(sp["group"]) else 1)
            return base * LEVEL_MULT[pr["level"]]
        ctrl = pr["ctrl"]
        if sp["kind"] == "metro":
            count = sum(1 for m in METROS if self.prop(m) and self.prop(m)["ctrl"] == ctrl) if ctrl else 1
            return METRO_RENT[max(1, count) - 1]
        both = ctrl is not None and all(self.prop(u) and self.prop(u)["ctrl"] == ctrl for u in UTILITIES)
        return dice_total * UTILITY_MULT[1 if both else 0]

    def value(self, idx) -> int:
        """What the whole property is worth: its price plus what's been built on it."""
        sp = SPACES[idx]
        pr = self.prop(idx)
        level = pr["level"] if pr else 0
        if pr and pr.get("mortgaged"):
            return sp["price"] - mortgage(sp["price"])
        return sp["price"] + (level * build_cost(sp["price"]) if sp["kind"] == "lot" else 0)

    def net_worth(self, pid) -> int:
        p = self.players[pid]
        total = p["cash"]
        for key, pr in self.props.items():
            n = pr["shares"].get(pid, 0)
            if n:
                total += self.value(int(key)) * n // SHARES
        return total

    def shares_of(self, pid) -> int:
        return sum(pr["shares"].get(pid, 0) for pr in self.props.values())

    # MatchRoom interface
    def on_clock(self):
        if self.phase == "over" or self.auction is not None:
            return None
        return self.current

    def between(self) -> bool:
        return False

    def advance(self, rng) -> None:
        pass

    def is_playing(self, pid) -> bool:
        return self.phase != "over" and pid in self.players and not self.players[pid]["bankrupt"]

    def has_player(self, pid) -> bool:
        return pid in self.players

    # ------------------------------------------------------------ plumbing

    def _bump(self) -> None:
        self.seq += 1

    def _say(self, text, kind="action", pid=None, **extra) -> None:
        e = {"text": text, "kind": kind, **extra}
        if pid:
            e["pid"] = pid
        self.log.append(e)

    def _need_turn(self, pid, phases=None) -> dict:
        if self.phase == "over":
            raise TycoonError("The game is over")
        if self.auction is not None:
            raise TycoonError("Wait for the auction to finish")
        if pid != self.current:
            raise TycoonError("It's not your turn")
        if phases and self.phase not in phases:
            raise TycoonError("You can't do that right now")
        return self.players[pid]

    def _need_prop(self, idx) -> dict:
        if not isinstance(idx, int) or isinstance(idx, bool) or not 0 <= idx < N_SPACES \
                or SPACES[idx]["kind"] not in BUYABLE:
            raise TycoonError("That isn't a property")
        pr = self.prop(idx)
        if pr is None:
            raise TycoonError("Nobody owns that yet")
        return pr

    @staticmethod
    def _count(k, label="shares") -> int:
        if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= SHARES:
            raise TycoonError(f"Pick between 1 and {SHARES} {label}")
        return k

    def _move_shares(self, idx, frm, to, k) -> None:
        sh = self.prop(idx)["shares"]
        sh[frm] -= k
        if sh[frm] <= 0:
            del sh[frm]
        sh[to] = sh.get(to, 0) + k
        self._recount(idx)

    def _recount(self, idx) -> None:
        pr = self.prop(idx)
        holders = {h: n for h, n in pr["shares"].items() if h != BANK and n > 0}
        if not holders:
            pr["ctrl"] = None
            return
        top = max(holders.values())
        tied = [p for p in self.order if holders.get(p) == top]
        if pr["ctrl"] not in tied:
            pr["ctrl"] = tied[0]

    def _pay(self, frm: str, to: dict) -> None:
        """Move cash: ``to`` maps holders (or the bank) to amounts. ``frm`` may be the bank."""
        total = sum(to.values())
        if frm != BANK:
            self.players[frm]["cash"] -= total
        for h, amt in to.items():
            if h != BANK and h in self.players:
                self.players[h]["cash"] += amt

    # ------------------------------------------------------------ the turn

    def _roll_dice(self, rng) -> tuple[int, int]:
        a, b = rng.randint(1, 6), rng.randint(1, 6)
        self.dice = [a, b]
        self.dice_n += 1
        return a, b

    def roll(self, pid, rng) -> None:
        p = self._need_turn(pid, ("roll", "manage"))
        if self.phase == "manage" and not self.again:
            raise TycoonError("You've rolled — end your turn")
        a, b = self._roll_dice(rng)
        self._bump()
        if p["audit"]:
            self._audit_roll(pid, a, b, rng)
            return
        if a == b:
            self.doubles += 1
            if self.doubles == 3:
                self._say(f"rolls {a}+{b} — a third double in a row! Off to Audit", pid=pid, kind="warn")
                self._send_to_audit(pid)
                return
        self.again = a == b
        self._say(f"rolls {a}+{b}" + (" — doubles!" if a == b else ""), pid=pid, kind="roll", dice=[a, b])
        self._advance(pid, a + b, rng)

    def _advance(self, pid, steps, rng) -> None:
        p = self.players[pid]
        before = p["pos"]
        p["pos"] = (before + steps) % N_SPACES
        if steps > 0 and p["pos"] < before:
            p["cash"] += SALARY
            self._say(f"passes Payday: +{money(SALARY)}", pid=pid, kind="win")
        self._land(pid, rng)

    def _land(self, pid, rng, depth=0) -> None:
        p = self.players[pid]
        idx = p["pos"]
        sp = SPACES[idx]
        kind = sp["kind"]
        self.phase = "manage"
        if kind in BUYABLE:
            pr = self.prop(idx)
            if pr is None:
                self.pending_buy = idx
                self.phase = "buy"
                return
            rent = self.rent(idx, sum(self.dice))
            if pr.get("mortgaged") and self.owner(idx) != pid:
                self._say(f"lands on {sp['name']}: mortgaged, so no rent", pid=pid, kind="system")
            to = self._rent_split(idx, rent, pid)
            if not to:
                return
            total = sum(to.values())
            if total:
                self._say(f"pays {money(total)} rent on {sp['name']}", pid=pid, kind="rent", space=idx)
                self._charge(pid, to, f"rent on {sp['name']}")
        elif kind == "card":
            self._draw(pid, sp["deck"], rng, depth)
        elif kind == "exchange" and self.classic:
            self._say(f"pays {money(BROKERAGE)} brokerage on Dalal Street", pid=pid, kind="rent")
            self._charge(pid, {BANK: BROKERAGE}, "brokerage")
        elif kind == "market" and self.classic:
            self._say("spends the day at Sunday Bazaar. Nothing to pay", pid=pid, kind="system")
        elif kind == "exchange":
            n = self.shares_of(pid)
            amt = n * DIVIDEND_PER_SHARE
            p["cash"] += amt
            if n:
                self._say(f"cashes a dividend on Dalal Street: {n} shares × {money(DIVIDEND_PER_SHARE)} = {money(amt)}",
                          pid=pid, kind="win")
            else:
                self._say("walks down Dalal Street — no shares, no dividend", pid=pid, kind="system")
        elif kind == "tax":
            amt = max(TAX_MIN, int(p["cash"] * TAX_RATE))
            if self.classic:
                amt = min(GST_MOST, amt)
            self._say(f"pays {money(amt)} at the GST Office", pid=pid, kind="rent")
            self._charge(pid, {BANK: amt}, "GST")
        elif kind == "market":
            self.market = True
            self._say("hits Sunday Bazaar — bank-held shares are half price this turn", pid=pid, kind="system")
        elif kind == "busted":
            self._say("gets an Income Tax raid! Off to Audit", pid=pid, kind="warn")
            self._send_to_audit(pid)

    def _rent_split(self, idx, rent, payer) -> dict:
        pr = self.prop(idx)
        out: dict[str, int] = {}
        given = 0
        for h, n in pr["shares"].items():
            part = rent * n // SHARES
            given += part
            if h != payer and part:
                out[h] = out.get(h, 0) + part
        rest = rent - given
        if rest:
            who = pr["ctrl"] if pr["ctrl"] and pr["ctrl"] != payer else next(
                (h for h in sorted(out, key=lambda h: -out[h]) if h != BANK), None)
            if who:
                out[who] = out.get(who, 0) + rest
        return out

    def _send_to_audit(self, pid) -> None:
        p = self.players[pid]
        p["pos"] = AUDIT_SPACE
        p["audit"] = True
        p["tries"] = 0
        self.again = False
        self.doubles = 0
        self.phase = "manage"

    def _audit_roll(self, pid, a, b, rng) -> None:
        p = self.players[pid]
        if a == b:
            p["audit"] = False
            self.again = False
            self._say(f"rolls {a}+{b} — doubles! Walks out of Audit", pid=pid, kind="roll", dice=[a, b])
            self._advance(pid, a + b, rng)
            return
        p["tries"] += 1
        if p["tries"] < 3:
            self._say(f"rolls {a}+{b} — still under Audit", pid=pid, kind="roll", dice=[a, b])
            self.phase = "manage"
            self.again = False
            return
        self._say(f"rolls {a}+{b} — third try, pays the {money(AUDIT_FINE)} fine and leaves", pid=pid,
                  kind="roll", dice=[a, b])
        p["audit"] = False
        self.again = False
        if p["cash"] >= AUDIT_FINE:
            p["cash"] -= AUDIT_FINE
            self._advance(pid, a + b, rng)
        else:
            self.debt = {"amount": AUDIT_FINE, "to": {BANK: AUDIT_FINE}, "reason": "the Audit fine",
                         "then": a + b}
            self.phase = "debt"

    def pay_fine(self, pid) -> None:
        p = self._need_turn(pid, ("roll",))
        if not p["audit"]:
            raise TycoonError("You're not under Audit")
        if p["cash"] < AUDIT_FINE:
            raise TycoonError(f"The fine is {money(AUDIT_FINE)} — raise some cash first")
        p["cash"] -= AUDIT_FINE
        p["audit"] = False
        self._say(f"pays the {money(AUDIT_FINE)} fine and leaves Audit", pid=pid, kind="system")
        self._bump()

    def use_pass(self, pid) -> None:
        p = self._need_turn(pid, ("roll",))
        if not p["audit"]:
            raise TycoonError("You're not under Audit")
        if p["passes"] < 1:
            raise TycoonError("You don't have an Audit pass")
        p["passes"] -= 1
        p["audit"] = False
        self._say("shows an Audit pass and walks out", pid=pid, kind="system")
        self._bump()

    def buy(self, pid) -> None:
        p = self._need_turn(pid, ("buy",))
        idx = self.pending_buy
        price = SPACES[idx]["price"]
        if p["cash"] < price:
            raise TycoonError(f"You need {money(price)} — raise cash or send it to auction")
        p["cash"] -= price
        self.props[str(idx)] = {"shares": {pid: SHARES}, "level": 0, "ctrl": pid}
        self.pending_buy = None
        self.phase = "manage"
        self._say(f"buys {SPACES[idx]['name']} for {money(price)}", pid=pid, kind="buy", space=idx)
        self._bump()

    def decline(self, pid, mode) -> None:
        self._need_turn(pid, ("buy",))
        if self.classic:
            mode = "open"
        if mode not in ("open", "blind"):
            raise TycoonError("Open or blind auction?")
        idx = self.pending_buy
        self.pending_buy = None
        self.phase = "manage"
        self._start_auction(idx, SHARES, None, mode, pid)

    def end_turn(self, pid) -> None:
        self._need_turn(pid, ("manage",))
        if self.again:
            raise TycoonError("You rolled doubles — roll again")
        self._next_turn()

    def _next_turn(self) -> None:
        self.again = False
        self.doubles = 0
        self.market = False
        self.pending_buy = None
        self.debt = None
        if self._check_over():
            return
        n = len(self.order)
        start = self.turn
        for k in range(1, n + 1):
            j = (start + k) % n
            if not self.players[self.order[j]]["bankrupt"]:
                if j <= start:
                    self.round_no += 1
                self.turn = j
                break
        if self.rounds and self.round_no > self.rounds:
            self.round_no = self.rounds
            self._finish("rounds")
            return
        self.phase = "roll"
        self.round += 1
        self._bump()

    # ------------------------------------------------------------ cards

    def _draw(self, pid, deck, rng, depth) -> None:
        pile = self.decks[deck]
        cid = pile.pop(0)
        card = next(c for c in (CLASSIC_DECKS if self.classic else DECKS)[deck] if c["id"] == cid)
        if card["do"] != "pass":
            pile.append(cid)
        self.card_n += 1
        self.card = {"deck": deck, "id": cid, "text": card["text"], "n": self.card_n, "pid": pid}
        self._say(f"draws {DECK_NAMES[deck]}: {card['text']}", pid=pid, kind="card")
        self._apply(pid, card, rng, depth)

    def _apply(self, pid, card, rng, depth) -> None:
        p = self.players[pid]
        do = card["do"]
        if do == "money":
            if card["n"] >= 0:
                p["cash"] += card["n"]
            else:
                self._charge(pid, {BANK: -card["n"]}, "the card")
        elif do == "each":
            others = [q for q in self.active() if q != pid]
            if card["n"] >= 0:
                for q in others:
                    self._charge(q, {pid: card["n"]}, "the card")
            else:
                self._charge(pid, {q: -card["n"] for q in others}, "the card")
        elif do == "dividend_all":
            for q in self.active():
                self.players[q]["cash"] += self.shares_of(q) * card["n"]
        elif do == "per_share":
            amt = self.shares_of(pid) * card["n"]
            if amt > 0:
                p["cash"] += amt
            elif amt < 0:
                self._charge(pid, {BANK: -amt}, "the card")
        elif do == "per_control":
            n = sum(1 for pr in self.props.values() if pr["ctrl"] == pid)
            p["cash"] += n * card["n"]
        elif do == "chair_bonus":
            n = sum(1 for g in GROUP_LOTS if self.chair(g) == pid)
            p["cash"] += n * card["n"]
        elif do == "market":
            if pid == self.current:
                self.market = True
        elif do == "sebi":
            mine = [int(k) for k, pr in self.props.items() if pr["shares"].get(pid)]
            if mine:
                i = max(mine, key=lambda i: (self.value(i), i))
                self._move_shares(i, pid, BANK, 1)
                p["cash"] += bank_buyback(SPACES[i]["price"])
                self._say(f"sells 1 share of {SPACES[i]['name']} to the bank (+{money(bank_buyback(SPACES[i]['price']))})",
                          pid=pid, kind="system")
        elif do == "per_district":
            n = sum(1 for g, lots in GROUP_LOTS.items() if any(self.held(pid, i) for i in lots))
            p["cash"] += n * card["n"]
        elif do == "per_building":
            amt = 0
            for g, lots in GROUP_LOTS.items():
                if self.chair(g) == pid:
                    for i in lots:
                        lvl = self.prop(i)["level"]
                        amt += card["tower"] if lvl == MAX_LEVEL else card["house"] * lvl
            if amt:
                self._charge(pid, {BANK: amt}, "the inspectors")
        elif do == "per_chair":
            n = sum(1 for g in GROUP_LOTS if self.chair(g) == pid)
            if n:
                self._charge(pid, {BANK: n * card["n"]}, "the renovations")
        elif do == "pass":
            p["passes"] += 1
        elif do == "audit":
            self._send_to_audit(pid)
        elif do == "lottery":
            a, b = rng.randint(1, 6), rng.randint(1, 6)
            p["cash"] += 10 * (a + b)
            self._say(f"scratches {a}+{b}: +{money(10 * (a + b))}", pid=pid, kind="win")
        elif do in ("move_to", "nearest", "move_by") and depth < 3:
            if do == "move_to":
                target = card["to"]
            elif do == "nearest":
                pool = METROS if card["kind"] == "metro" else UTILITIES
                target = min(pool, key=lambda i: (i - p["pos"]) % N_SPACES)
            else:
                target = (p["pos"] + card["n"]) % N_SPACES
            before = p["pos"]
            p["pos"] = target
            if do != "move_by" and target <= before:
                p["cash"] += SALARY
                self._say(f"passes Payday: +{money(SALARY)}", pid=pid, kind="win")
            if self.phase != "debt":
                self._land(pid, rng, depth + 1)

    # ------------------------------------------------------------ paying up

    def _charge(self, pid, to: dict, reason: str) -> bool:
        """Make ``pid`` pay. The player on turn who can't afford it goes into debt
        (and can sell, float or trade to cover it); anyone else is liquidated."""
        p = self.players[pid]
        total = sum(to.values())
        if p["cash"] >= total:
            self._pay(pid, to)
            return True
        if pid == self.current and self.phase != "over":
            self.debt = {"amount": total, "to": dict(to), "reason": reason}
            self.phase = "debt"
            self._say(f"owes {money(total)} for {reason} — raise the cash or go bankrupt", pid=pid, kind="warn")
            return False
        self._liquidate(pid, total)
        if p["cash"] >= total:
            self._pay(pid, to)
            return True
        self._bankrupt(pid, to)
        return False

    def pay_debt(self, pid, rng=None) -> None:
        p = self._need_turn(pid, ("debt",))
        d = self.debt
        if p["cash"] < d["amount"]:
            raise TycoonError(f"You still need {money(d['amount'] - p['cash'])} more")
        self._pay(pid, d["to"])
        self._say(f"pays {money(d['amount'])}", pid=pid, kind="rent")
        self.debt = None
        self.phase = "manage"
        if d.get("then"):
            self._advance(pid, d["then"], rng)
        self._bump()

    def go_bankrupt(self, pid) -> None:
        self._need_turn(pid, ("debt",))
        self._bankrupt(pid, self.debt["to"])
        self._bump()

    def _liquidate(self, pid, need) -> None:
        """Raise cash automatically: tear down buildings in states they chair,
        then sell shares to the bank (or mortgage, in classic rules), cheapest properties first."""
        p = self.players[pid]
        if self.classic:
            while p["cash"] < need:
                built = [i for i in PROPS if self.prop(i) and self.owner(i) == pid and self.prop(i)["level"]]
                if not built:
                    break
                self._take_down(pid, max(built, key=lambda i: (self.prop(i)["level"], -SPACES[i]["price"])))
            for i in sorted(PROPS, key=lambda i: SPACES[i]["price"]):
                if p["cash"] < need and self.prop(i) and self.owner(i) == pid and not self.prop(i).get("mortgaged"):
                    self.prop(i)["mortgaged"] = True
                    p["cash"] += mortgage(SPACES[i]["price"])
            if p["cash"] >= need:
                self._say(f"sold buildings and mortgaged property to raise {money(need)}", pid=pid, kind="system")
            return
        for g in sorted(GROUP_LOTS, key=lambda g: -len(GROUP_LOTS[g])):
            if self.chair(g) != pid:
                continue
            for i in GROUP_LOTS[g]:
                while p["cash"] < need and self.prop(i)["level"] > 0:
                    self.prop(i)["level"] -= 1
                    p["cash"] += build_cost(SPACES[i]["price"]) // 2
        for i in sorted(PROPS, key=lambda i: SPACES[i]["price"]):
            while p["cash"] < need and self.held(pid, i) > 0:
                self._move_shares(i, pid, BANK, 1)
                p["cash"] += bank_buyback(SPACES[i]["price"])
        if p["cash"] >= need:
            self._say(f"sold assets to the bank to raise {money(need)}", pid=pid, kind="system")

    def _bankrupt(self, pid, to: dict) -> None:
        p = self.players[pid]
        creditors = {h: a for h, a in to.items() if h != BANK and h in self.players and not self.players[h]["bankrupt"]}
        heir = max(creditors, key=lambda h: creditors[h]) if creditors else None
        if self.classic:  # buildings go back to the bank at half price before anything changes hands
            for i in PROPS:
                if self.prop(i) and self.owner(i) == pid and self.prop(i)["level"]:
                    p["cash"] += self.prop(i)["level"] * (build_cost(SPACES[i]["price"]) // 2)
                    self.prop(i)["level"] = 0
        if heir:
            self.players[heir]["cash"] += max(0, p["cash"])
            self.players[heir]["passes"] += p["passes"]
        for key in list(self.props):
            n = self.props[key]["shares"].get(pid, 0)
            if n and self.classic and not heir:
                self._to_auction(int(key))
            elif n:
                self._move_shares(int(key), pid, heir or BANK, n)
                if heir and self.props[key].get("mortgaged"):  # the new owner owes the interest straight away
                    h = self.players[heir]
                    h["cash"] -= min(h["cash"], interest(SPACES[int(key)]["price"]))
        p["cash"] = 0
        p["passes"] = 0
        p["bankrupt"] = True
        p["audit"] = False
        self.out.append(pid)
        self.trades = [t for t in self.trades if pid not in (t["from"], t["to"])]
        self._say(f"is bankrupt! Everything goes to {'{' + heir + '}' if heir else 'the bank'}", pid=pid, kind="lose")
        if pid == self.current:
            self.debt = None
            self.phase = "manage"
            self.again = False
            self._next_turn()
        else:
            self._check_over()
        self._next_lot()

    def _to_auction(self, idx) -> None:
        """A property comes back to the bank with nobody to inherit it: it'll be auctioned."""
        del self.props[str(idx)]
        self.estate.append(idx)

    def _next_lot(self) -> None:
        if self.phase == "over":
            self.estate = []
        elif self.estate and self.auction is None:
            idx = self.estate.pop(0)
            self._start_auction(idx, SHARES, None, "open", None)

    # ------------------------------------------------------------ mortgages (classic)

    def _own_whole(self, pid, idx) -> dict:
        if not self.classic:
            raise TycoonError("There are no mortgages in this game: sell or float shares instead")
        pr = self._need_prop(idx)
        if self.owner(idx) != pid:
            raise TycoonError("That isn't yours")
        return pr

    def mortgage(self, pid, idx) -> None:
        p = self._need_turn(pid, ("roll", "buy", "manage", "debt"))
        pr = self._own_whole(pid, idx)
        sp = SPACES[idx]
        if pr.get("mortgaged"):
            raise TycoonError("That's mortgaged already")
        if sp["kind"] == "lot" and self.built_in(sp["group"]):
            raise TycoonError(f"Sell every building in {GROUPS[sp['group']]['name']} first")
        pr["mortgaged"] = True
        p["cash"] += mortgage(sp["price"])
        self._say(f"mortgages {sp['name']} (+{money(mortgage(sp['price']))})", pid=pid, kind="system", space=idx)
        self._bump()

    def redeem(self, pid, idx) -> None:
        p = self._need_turn(pid, ("roll", "buy", "manage", "debt"))
        pr = self._own_whole(pid, idx)
        if not pr.get("mortgaged"):
            raise TycoonError("That isn't mortgaged")
        cost = mortgage(SPACES[idx]["price"]) + interest(SPACES[idx]["price"])
        if p["cash"] < cost:
            raise TycoonError(f"Paying it off costs {money(cost)}")
        p["cash"] -= cost
        del pr["mortgaged"]
        self._say(f"pays off the mortgage on {SPACES[idx]['name']} ({money(cost)})", pid=pid, kind="buy", space=idx)
        self._bump()

    def _take_down(self, pid, idx) -> None:
        """Sell one building. If the bank has too few houses to swap for a tower, the whole tower goes."""
        pr = self.prop(idx)
        half = build_cost(SPACES[idx]["price"]) // 2
        steps = 1
        if self.classic and pr["level"] == MAX_LEVEL:
            steps = 1 + max(0, MAX_LEVEL - 1 - max(0, self.bank_stock()[0]))
        pr["level"] -= steps
        self.players[pid]["cash"] += half * steps

    # ------------------------------------------------------------ building & the bank

    def build(self, pid, idx) -> None:
        p = self._need_turn(pid, ("roll", "buy", "manage", "debt"))
        pr = self._need_prop(idx)
        sp = SPACES[idx]
        if sp["kind"] != "lot":
            raise TycoonError("You can only build in cities")
        if self.chair(sp["group"]) != pid:
            raise TycoonError(f"Own every city in {GROUPS[sp['group']]['name']} to build there" if self.classic
                              else f"Only the Chair of {GROUPS[sp['group']]['name']} can build — hold over half its shares")
        if pr["level"] >= MAX_LEVEL:
            raise TycoonError("There's already a tower here")
        if self.classic:
            lots = GROUP_LOTS[sp["group"]]
            if any(self.prop(i).get("mortgaged") for i in lots):
                raise TycoonError("Pay off every mortgage in the state first")
            if pr["level"] > min(self.prop(i)["level"] for i in lots):
                raise TycoonError("Build evenly: the other cities here need one first")
            houses, towers = self.bank_stock()
            if pr["level"] == MAX_LEVEL - 1 and towers < 1:
                raise TycoonError("The bank has no towers left")
            if pr["level"] < MAX_LEVEL - 1 and houses < 1:
                raise TycoonError("The bank has no houses left")
        cost = build_cost(sp["price"])
        if p["cash"] < cost:
            raise TycoonError(f"Building costs {money(cost)}")
        p["cash"] -= cost
        pr["level"] += 1
        what = "a tower" if pr["level"] == MAX_LEVEL else f"house {pr['level']}"
        self._say(f"builds {what} on {sp['name']} ({money(cost)})", pid=pid, kind="buy", space=idx)
        self._bump()

    def demolish(self, pid, idx) -> None:
        p = self._need_turn(pid, ("roll", "buy", "manage", "debt"))
        pr = self._need_prop(idx)
        sp = SPACES[idx]
        if sp["kind"] != "lot" or pr["level"] == 0:
            raise TycoonError("Nothing built there")
        if self.chair(sp["group"]) != pid:
            raise TycoonError("That isn't yours" if self.classic else "Only the state's Chair can sell its buildings")
        if self.classic and pr["level"] < max(self.prop(i)["level"] for i in GROUP_LOTS[sp["group"]]):
            raise TycoonError("Sell evenly: start with the most built-up city here")
        before = p["cash"]
        self._take_down(pid, idx)
        refund = p["cash"] - before
        self._say(f"sells a building on {sp['name']} back to the bank (+{money(refund)})", pid=pid, kind="system")
        self._bump()

    def _no_shares(self) -> None:
        if self.classic:
            raise TycoonError("Properties aren't split into shares in classic rules")

    def sell_to_bank(self, pid, idx, k) -> None:
        p = self._need_turn(pid, ("roll", "buy", "manage", "debt"))
        self._no_shares()
        self._need_prop(idx)
        k = self._count(k)
        if self.held(pid, idx) < k:
            raise TycoonError("You don't hold that many shares")
        each = bank_buyback(SPACES[idx]["price"])
        self._move_shares(idx, pid, BANK, k)
        p["cash"] += each * k
        self._say(f"sells {k} share{'s' if k != 1 else ''} of {SPACES[idx]['name']} to the bank (+{money(each * k)})",
                  pid=pid, kind="system")
        self._bump()

    def buy_from_bank(self, pid, idx, k) -> None:
        p = self._need_turn(pid, ("roll", "manage"))
        self._no_shares()
        self._need_prop(idx)
        k = self._count(k)
        if self.held(BANK, idx) < k:
            raise TycoonError("The bank doesn't hold that many shares")
        each = self.bank_price(idx)
        if p["cash"] < each * k:
            raise TycoonError(f"That costs {money(each * k)}")
        p["cash"] -= each * k
        self._move_shares(idx, BANK, pid, k)
        self._say(f"buys {k} share{'s' if k != 1 else ''} of {SPACES[idx]['name']} from the bank ({money(each * k)})",
                  pid=pid, kind="buy")
        self._bump()

    def bank_price(self, idx) -> int:
        each = share_price(SPACES[idx]["price"])
        return (each + 1) // 2 if self.market else each

    # ------------------------------------------------------------ auctions

    def float_shares(self, pid, idx, k, mode) -> None:
        self._need_turn(pid, ("roll", "buy", "manage", "debt"))
        self._no_shares()
        self._need_prop(idx)
        k = self._count(k)
        if self.held(pid, idx) < k:
            raise TycoonError("You don't hold that many shares")
        if mode not in ("open", "blind"):
            raise TycoonError("Open or blind auction?")
        self._start_auction(idx, k, pid, mode, pid)

    def _start_auction(self, idx, k, seller, mode, by) -> None:
        self.auction_n += 1
        eligible = [p for p in self.active() if p != seller]
        self.auction = {"id": self.auction_n, "prop": idx, "shares": k, "seller": seller, "mode": mode,
                        "high": None, "bids": {}, "out": [], "eligible": eligible, "by": by}
        what = SPACES[idx]["name"] if k == SHARES and seller is None else \
            f"{k} share{'s' if k != 1 else ''} of {SPACES[idx]['name']}"
        style = "an open" if mode == "open" else "a blind"
        if by is None:
            self._say(f"The bank auctions {SPACES[idx]['name']}", kind="system")
        elif seller is None:
            self._say(f"passes on {SPACES[idx]['name']} — the bank holds {style} auction", pid=by, kind="system")
        else:
            self._say(f"floats {what} in {style} auction", pid=by, kind="system")
        self._bump()

    def bid(self, pid, amount) -> None:
        a = self.auction
        if a is None:
            raise TycoonError("There's no auction running")
        if pid not in a["eligible"] or self.players[pid]["bankrupt"]:
            raise TycoonError("You can't bid in this auction")
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
            raise TycoonError("Bids are whole dollars")
        if amount > self.players[pid]["cash"]:
            raise TycoonError(f"You only have {money(self.players[pid]['cash'])}")
        if a["mode"] == "open":
            floor = a["high"]["amount"] + 1 if a["high"] else 1
            if amount < floor:
                raise TycoonError(f"Bid at least {money(floor)}")
            a["high"] = {"pid": pid, "amount": amount}
            if pid in a["out"]:
                a["out"].remove(pid)
            self._say(f"bids {money(amount)}", pid=pid, kind="bid")
        else:
            a["bids"][pid] = amount
        self._bump()

    def fold_bid(self, pid) -> None:
        a = self.auction
        if a is None or pid not in a["eligible"]:
            raise TycoonError("There's no auction for you")
        if a["mode"] == "open":
            if a["high"] and a["high"]["pid"] == pid:
                raise TycoonError("You're the top bidder")
            if pid not in a["out"]:
                a["out"].append(pid)
        else:
            a["bids"][pid] = 0
        self._bump()

    def auction_settled(self, present) -> bool:
        """Has everyone here had their say, so the auction can close early?"""
        a = self.auction
        if a is None:
            return False
        here = [p for p in a["eligible"] if p in present and not self.players[p]["bankrupt"]]
        if a["mode"] == "blind":
            return bool(here) and all(p in a["bids"] for p in here)
        leader = a["high"]["pid"] if a["high"] else None
        waiting = [p for p in here if p != leader and p not in a["out"]]
        return not waiting and (leader is not None or bool(here))

    def close_auction(self, rng) -> None:
        a = self.auction
        if a is None:
            return
        idx, k, seller = a["prop"], a["shares"], a["seller"]
        name = SPACES[idx]["name"]
        winner, price = None, 0
        bids = {}
        if a["mode"] == "open":
            if a["high"] and self.players[a["high"]["pid"]]["cash"] >= a["high"]["amount"]:
                winner, price = a["high"]["pid"], a["high"]["amount"]
        else:
            bids = {p: b for p, b in a["bids"].items() if b > 0 and self.players[p]["cash"] >= b
                    and not self.players[p]["bankrupt"]}
            if bids:
                top = max(bids.values())
                tied = sorted(p for p, b in bids.items() if b == top)
                winner = tied[0] if len(tied) == 1 else rng.choice(tied)
                price = top
        result = {"id": a["id"], "prop": idx, "shares": k, "seller": seller, "mode": a["mode"], "winner": winner,
                  "price": price, "bids": dict(a["bids"]) if a["mode"] == "blind" else None}
        self.auction = None
        self.last_auction = result
        what = name if seller is None and k == SHARES else f"{k} share{'s' if k != 1 else ''} of {name}"
        if winner is None:
            if seller is None:
                self._say(f"No bids — {name} stays with the bank", kind="system")
            else:
                self._say(f"No bids for {what} — the shares stay put", kind="system")
        else:
            self.players[winner]["cash"] -= price
            if seller is None:
                self.props[str(idx)] = {"shares": {winner: SHARES}, "level": 0, "ctrl": winner}
            else:
                self.players[seller]["cash"] += price
                self._move_shares(idx, seller, winner, k)
            self._say(f"wins {what} for {money(price)}", pid=winner, kind="buy", space=idx)
            if a["mode"] == "blind" and len(a["bids"]) > 1:
                shown = ", ".join(f"{{{p}}} {money(b)}" for p, b in sorted(a["bids"].items(), key=lambda x: -x[1]) if b)
                self._say(f"Sealed bids: {shown}", kind="system")
        self._bump()
        self._next_lot()

    # ------------------------------------------------------------ trading

    def _check_side(self, pid, side) -> dict:
        if not isinstance(side, dict):
            raise TycoonError("Bad offer")
        cash = side.get("cash", 0) or 0
        if isinstance(cash, bool) or not isinstance(cash, int) or cash < 0:
            raise TycoonError("Cash must be a whole number")
        if cash > self.players[pid]["cash"]:
            raise TycoonError(f"{self._who(pid)} doesn't have {money(cash)}")
        passes = side.get("passes", 0) or 0
        if isinstance(passes, bool) or not isinstance(passes, int) or not 0 <= passes <= self.players[pid]["passes"]:
            raise TycoonError("Not enough Audit passes")
        shares = {}
        raw = side.get("shares") or {}
        if not isinstance(raw, dict) or len(raw) > 30:
            raise TycoonError("Bad offer")
        for key, k in raw.items():
            try:
                idx = int(key)
            except (TypeError, ValueError):
                raise TycoonError("Bad offer") from None
            self._need_prop(idx)
            k = self._count(k)
            if self.held(pid, idx) < k:
                raise TycoonError(f"Not enough shares of {SPACES[idx]['name']}")
            if self.classic:
                if k != SHARES:
                    raise TycoonError("Trade whole properties")
                if SPACES[idx]["kind"] == "lot" and self.built_in(SPACES[idx]["group"]):
                    raise TycoonError(f"Sell every building in {GROUPS[SPACES[idx]['group']]['name']} before trading {SPACES[idx]['name']}")
            shares[str(idx)] = k
        return {"cash": cash, "shares": shares, "passes": passes}

    @staticmethod
    def _who(pid) -> str:
        return "{" + pid + "}"

    def propose(self, pid, to, give, get) -> dict:
        if self.phase == "over":
            raise TycoonError("The game is over")
        if pid not in self.players or self.players[pid]["bankrupt"]:
            raise TycoonError("You're out of the game")
        if to == pid or to not in self.players or self.players[to]["bankrupt"]:
            raise TycoonError("Pick someone still in the game")
        if sum(1 for t in self.trades if t["from"] == pid) >= MAX_OPEN_TRADES:
            raise TycoonError(f"You can have {MAX_OPEN_TRADES} offers out at once")
        give = self._check_side(pid, give)
        get = self._check_side(to, get)
        if not (give["cash"] or give["shares"] or give["passes"] or get["cash"] or get["shares"] or get["passes"]):
            raise TycoonError("Put something in the deal")
        self.trade_n += 1
        t = {"id": self.trade_n, "from": pid, "to": to, "give": give, "get": get}
        self.trades.append(t)
        self._bump()
        return t

    def _find_trade(self, tid) -> dict:
        t = next((t for t in self.trades if t["id"] == tid), None)
        if t is None:
            raise TycoonError("That offer is gone")
        return t

    def respond(self, pid, tid, accept: bool) -> None:
        t = self._find_trade(tid)
        if pid != t["to"]:
            raise TycoonError("That offer isn't for you")
        if not accept:
            self.trades.remove(t)
            self._say(f"turns down {{{t['from']}}}'s offer", pid=pid, kind="system")
            self._bump()
            return
        if self.auction is not None:
            raise TycoonError("Wait for the auction to finish")
        if self.phase == "over":
            raise TycoonError("The game is over")
        try:
            give = self._check_side(t["from"], t["give"])
            get = self._check_side(t["to"], t["get"])
        except TycoonError as e:
            raise TycoonError(f"The deal no longer works: {e}") from None
        a, b = t["from"], t["to"]
        # whoever takes on a mortgaged property owes the bank its interest there and then
        due = {to: sum(interest(SPACES[int(k)]["price"]) for k in side["shares"] if self.prop(int(k)).get("mortgaged")) for to, side in ((b, give), (a, get))}
        for who, take, lose in ((a, get, give), (b, give, get)):
            if self.players[who]["cash"] + take["cash"] - lose["cash"] < due[who]:
                raise TycoonError(f"{self._who(who)} needs {money(due[who])} for the interest on the mortgages")
        for who, n in due.items():
            self.players[who]["cash"] -= n
        for frm, to, side in ((a, b, give), (b, a, get)):
            self.players[frm]["cash"] -= side["cash"]
            self.players[to]["cash"] += side["cash"]
            self.players[frm]["passes"] -= side["passes"]
            self.players[to]["passes"] += side["passes"]
            for key, k in side["shares"].items():
                self._move_shares(int(key), frm, to, k)
        self.trades.remove(t)
        self._say(f"and {{{b}}} make a deal: {self._describe(give)} ⇄ {self._describe(get)}", pid=a, kind="deal")
        self._bump()

    def cancel_trade(self, pid, tid) -> None:
        t = self._find_trade(tid)
        if pid != t["from"]:
            raise TycoonError("That isn't your offer")
        self.trades.remove(t)
        self._bump()

    @staticmethod
    def _describe(side) -> str:
        bits = []
        for key, k in side["shares"].items():
            name = SPACES[int(key)]["name"]
            bits.append(name if k == SHARES else f"{k}/{SHARES} of {name}")
        if side["passes"]:
            bits.append(f"{side['passes']} Audit pass{'es' if side['passes'] > 1 else ''}")
        if side["cash"]:
            bits.append(money(side["cash"]))
        return " + ".join(bits) or "nothing"

    # ------------------------------------------------------------ people & the end

    def remove(self, pid, rng=None) -> bool:
        """Someone left: they're out, and what they held goes back to the bank."""
        if pid not in self.players or self.players[pid]["bankrupt"] or self.phase == "over":
            return False
        if self.auction is not None:
            a = self.auction
            if a["seller"] == pid:
                self.auction = None
            else:
                if a["high"] and a["high"]["pid"] == pid:
                    a["high"] = None
                a["bids"].pop(pid, None)
                if pid in a["eligible"]:
                    a["eligible"].remove(pid)
        was_turn = pid == self.current and self.auction is None
        self._say("leaves the city", pid=pid, kind="system")
        p = self.players[pid]
        for key in list(self.props):
            n = self.props[key]["shares"].get(pid, 0)
            if n and self.classic:
                self._to_auction(int(key))
            elif n:
                self._move_shares(int(key), pid, BANK, n)
        p["bankrupt"] = True
        p["cash"] = 0
        self.out.append(pid)
        self.trades = [t for t in self.trades if pid not in (t["from"], t["to"])]
        if was_turn or pid == self.current:
            self.debt = None
            self.pending_buy = None
            self.phase = "manage"
            self.again = False
            self._next_turn()
        else:
            self._check_over()
        self._next_lot()
        self._bump()
        return True

    def _check_over(self) -> bool:
        if self.phase == "over":
            return True
        alive = self.active()
        if len(alive) <= 1:
            self._finish("last")
            return True
        return False

    def _finish(self, why) -> None:
        alive = self.active()
        if why == "last" and alive:
            self.winners = alive[:1]
            self._say(f"🏆 {{{alive[0]}}} is the last tycoon standing!", kind="win")
        elif alive:
            worth = {p: self.net_worth(p) for p in alive}
            top = max(worth.values())
            self.winners = [p for p in alive if worth[p] == top]
            names = " and ".join(f"{{{p}}}" for p in self.winners)
            self._say(f"🏁 Round limit reached — {names} {'tie' if len(self.winners) > 1 else 'wins'} with a net "
                      f"worth of {money(top)}", kind="win")
        self.winner = self.winners[0] if self.winners else None
        self.phase = "over"
        self.auction = None
        self.trades = []
        self.round += 1
        self._bump()

    def abort(self) -> None:
        self.winners = []
        self.winner = None
        self.phase = "over"
        self.auction = None
        self.trades = []
        self.round += 1
        self._bump()

    def placings(self) -> list[str]:
        alive = sorted(self.active(), key=lambda p: -self.net_worth(p))
        return alive + list(reversed(self.out))

    # ------------------------------------------------------------ automation

    def auto_move(self, rng=None) -> str:
        """A safe move for a player who's away or out of time."""
        rng = rng or getattr(self, "_rng", None) or random.Random()
        pid = self.current
        p = self.players[pid]
        if self.phase == "roll":
            if p["audit"] and p["passes"]:
                self.use_pass(pid)
            elif p["audit"] and p["cash"] >= AUDIT_FINE:
                self.pay_fine(pid)
            self.roll(pid, rng)
            return "roll"
        if self.phase == "buy":
            self.decline(pid, "open")
            return "auction"
        if self.phase == "manage":
            if self.again:
                self.roll(pid, rng)
                return "roll"
            self.end_turn(pid)
            return "end"
        if self.phase == "debt":
            self._liquidate(pid, self.debt["amount"])
            if p["cash"] >= self.debt["amount"]:
                self.pay_debt(pid, rng)
                return "pay"
            self.go_bankrupt(pid)
            return "bankrupt"
        return "none"

    # ------------------------------------------------------------ views

    def legal_for(self, pid):
        if self.phase == "over" or pid not in self.players or self.players[pid]["bankrupt"]:
            return None
        if self.auction is not None:
            a = self.auction
            if pid in a["eligible"]:
                return {"kind": "bid", "auction": a["id"], "seq": self.seq, "round": self.round}
            return None
        if pid != self.current:
            return None
        out = {"kind": "turn", "phase": self.phase, "seq": self.seq, "round": self.round, "again": self.again}
        if self.phase == "buy":
            out["price"] = SPACES[self.pending_buy]["price"]
        if self.phase == "debt":
            out["owe"] = self.debt["amount"]
            out["reason"] = self.debt["reason"]
        return out

    def view(self, viewer=None) -> dict:
        players = []
        for pid in self.order:
            p = self.players[pid]
            players.append({**{k: p[k] for k in ("id", "cash", "pos", "audit", "tries", "passes", "bankrupt")},
                            "worth": self.net_worth(pid), "shares": self.shares_of(pid)})
        props = {}
        for key, pr in self.props.items():
            idx = int(key)
            props[key] = {"shares": dict(pr["shares"]), "level": pr["level"], "ctrl": pr["ctrl"],
                          "rent": self.rent(idx, 7) if SPACES[idx]["kind"] != "utility" else None}
            if pr.get("mortgaged"):
                props[key]["mortgaged"] = True
        auction = None
        if self.auction is not None:
            a = self.auction
            auction = {k: a[k] for k in ("id", "prop", "shares", "seller", "mode", "high", "out", "eligible", "by")}
            auction["submitted"] = sorted(a["bids"])
            if viewer in a["bids"]:
                auction["mine"] = a["bids"][viewer]
        return {
            "phase": self.phase,
            "turn": self.current,
            "order": list(self.order),
            "players": players,
            "props": props,
            "chairs": {str(g): self.chair(g) for g in GROUP_LOTS},
            "dice": list(self.dice),
            "dice_n": self.dice_n,
            "again": self.again,
            "card": self.card,
            "debt": {k: v for k, v in self.debt.items() if k != "then"} if self.debt else None,
            "pending_buy": self.pending_buy,
            "market": self.market,
            "auction": auction,
            "last_auction": self.last_auction,
            "trades": [t for t in self.trades if viewer in (t["from"], t["to"])],
            "round_no": self.round_no,
            "rounds": self.rounds,
            "winners": list(self.winners),
            "round": self.round,
            "seq": self.seq,
            "classic": self.classic,
            **({"stock": list(self.bank_stock()), "estate": len(self.estate)} if self.classic else {}),
        }

    # ------------------------------------------------------------ persistence

    _FIELDS = ("order", "players", "props", "turn", "phase", "again", "doubles", "dice", "dice_n", "card", "card_n",
               "debt", "pending_buy", "market", "auction", "auction_n", "last_auction", "trades", "trade_n", "decks",
               "round_no", "rounds", "out", "winners", "winner", "round", "seq", "classic", "estate")

    def to_dict(self) -> dict:
        return {"board": BOARD_ID, **{k: getattr(self, k) for k in self._FIELDS}}

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        if data.get("board") != BOARD_ID:
            raise TycoonError("That game was saved on a different board")
        g = cls()
        for k in cls._FIELDS:
            if k in data:
                setattr(g, k, data[k])
        return g
