"""Soot: the canal age and the railway age in one small valley, for 2 to 4 houses.

On your turn you take two actions, and each one costs you a card. Build works, join towns
up, develop better works, sell what your trades have made, borrow, or scout for better
cards. Coal has to reach whoever burns it, iron turns up anywhere, and nobody buys anything
without a beer. Whoever spends least goes first next round.

Each age is scored when the cards run out. Then the canals are filled in, the oldest works
come down, and it all happens again with railways.

Pure and deterministic given an rng; the room owns the clock. Every public action either
does something legal or raises ``SootError`` without changing anything.
"""
from __future__ import annotations

import functools
import json
import random

from .rules import (BUYERS, CANAL, DEAREST, ERAS, HOUSES, LINKS, LOAN, LOAN_COST, RAIL, RAIL_BEER, RAIL_PAIR, SPACES, START_INCOME, START_MARKET,
                    START_MONEY, TILES, TOP_INCOME, VERSION, WORST, buy_price, full_mat, income, sell_price, space_for)
from .world import (ANY_TOWN, ANY_WORKS, BREWHOUSES, HAND, MARKET_WORTH, MARKETS, PLACES, PLOTS, PLOTS_AT, ROUNDS, TOWNS, TRADES, WAYS, WAYS_AT, WORKS,
                    WORKS_CARDS, deck_for, town_of)

MADE_BY = {"coal": "c", "iron": "i"}
HOLDERS = "cib"


class SootError(Exception):
    pass


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def pounds(n: int) -> str:
    return f"−£{-n}" if n < 0 else f"£{n}"


def place(p: str) -> str:
    return PLACES[p][0]


def fits(card: str, w: str, town: str) -> bool | None:
    """Does this card let you build this works here? None: only if it's in your network."""
    if card == ANY_TOWN:
        return town not in BREWHOUSES
    if card in TOWNS:
        return card == town
    if card == ANY_WORKS or w in WORKS_CARDS.get(card, ""):
        return None
    return False


class Seat:
    """One house: its money, its cards and what it still has to build."""

    FIELDS = ("house", "money", "space", "points", "spent", "hand", "mat", "links", "tally", "stats")

    def __init__(self, house: str):
        self.house = house
        self.money = START_MONEY
        self.space = START_INCOME  # where the income marker stands
        self.points = 0
        self.spent = 0  # this round
        self.hand: list[str] = []
        self.mat = full_mat()  # how many of each level are left to build
        self.links = LINKS
        self.tally = {"links": 0, "works": 0, "buyers": 0, "debts": 0}  # where the points came from
        self.stats = {"built": 0, "sold": 0, "loans": 0}

    @property
    def income(self) -> int:
        return income(self.space)

    def next_level(self, w: str) -> int | None:
        """The lowest level still on the mat: always the next one to build."""
        for k, n in enumerate(self.mat[w]):
            if n:
                return k
        return None

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.FIELDS}

    @classmethod
    def from_dict(cls, d: dict) -> "Seat":
        s = cls(d["house"])
        for k in cls.FIELDS:
            setattr(s, k, d[k])
        return s

    def copy(self) -> "Seat":
        s = object.__new__(Seat)
        d = s.__dict__
        d.update(self.__dict__)
        d["hand"] = self.hand.copy()
        d["mat"] = {k: v.copy() for k, v in self.mat.items()}
        d["tally"] = self.tally.copy()
        d["stats"] = self.stats.copy()
        return s


def action(fn):
    """A public action: remembers how things stood (so it can be undone), and does the bookkeeping after."""
    @functools.wraps(fn)
    def run(self, pid, *args, **kw):
        self._need(pid)
        before = json.dumps(self.to_dict()) if self.undoable and pid not in self.bots and pid not in self.gone else None
        turn = self.round
        fn(self, pid, *args, **kw)
        if self.round != turn or self.phase == "over":
            self._back = []
        elif before:
            self._back.append(before)
        self._legal = None
        self.seq += 1
    return run


class Game:
    FIELDS = ("order", "bots", "gone", "era", "round_no", "turn", "phase", "left", "selling", "todo", "debts", "board", "links", "coal", "iron", "stalls", "deck",
              "discard", "round", "seq", "winner", "last", "scores")
    undoable = True

    def __init__(self):
        self.order: list[str] = []  # who goes when this round
        self.seats: dict[str, Seat] = {}
        self.bots: dict[str, int] = {}
        self.gone: list[str] = []
        self.era = "canal"
        self.round_no = 1  # in this age
        self.turn = 0
        self.phase = "act"  # act · over
        self.left = 1  # actions left this turn. Everybody gets just one in the very first round
        self.selling = False  # selling goes on for as long as you like, on one card
        self.todo: list[str] = []  # "develop": a buyer's favour waiting to be used
        self.debts: list[str] = []  # who can't pay what they owe, and has to sell something off
        self.board: dict[str, list] = {}  # plot: [whose, works, level, what's left on it, finished?]
        self.links: dict[str, str] = {}  # way: whose
        self.coal = START_MARKET["coal"]
        self.iron = START_MARKET["iron"]
        self.stalls: dict[str, list] = {}  # market: [[what they buy, beer?], ...]
        self.deck: list[str] = []
        self.discard: list[str] = []
        self.round = 0  # bumps every turn (stale guard)
        self.seq = 0
        self.winner: str | None = None
        self.last: dict | None = None  # the last thing that happened on the map, for everyone to watch
        self.scores: list[dict] = []  # how each age was scored
        self.log: list[dict] = []
        self._rng = None
        self._back: list[str] = []
        self._legal = None
        self._far: dict = {}  # journeys worked out already; thrown away whenever a link changes
        self.minded: set[str] = set()  # people who are away: a robot fills in (the room says who)

    # ------------------------------------------------------------ setting up

    @classmethod
    def start(cls, ids, *, rng, bots=None, houses=None) -> "Game":
        ids = list(ids)
        if not 1 < len(ids) <= len(HOUSES) or len(set(ids)) != len(ids):
            raise SootError("Soot needs 2 to 4 houses")
        g = cls()
        g._rng = rng
        g.bots = {p: k for p, k in (bots or {}).items() if p in ids}
        chosen = {p: k for p, k in (houses or {}).items() if p in ids and k in HOUSES}
        if len(set(chosen.values())) != len(chosen):
            raise SootError("Two of you can't run the same house")
        spare = [k for k in HOUSES if k not in chosen.values()]
        rng.shuffle(spare)
        g.order = list(ids)
        rng.shuffle(g.order)
        for p in g.order:
            g.seats[p] = Seat(chosen.get(p) or spare.pop())
        n = len(ids)
        g.deck = deck_for(n)
        rng.shuffle(g.deck)
        g.discard = [g.deck.pop() for _ in range(n)]  # one each, face down, so nobody can count on every card
        g._deal()
        buyers = list(BUYERS[n])
        rng.shuffle(buyers)
        for m, row in MARKETS.items():
            g.stalls[m] = [[buyers.pop(), True] if n >= row[4] else ["", False] for _ in range(row[3])]
        g._refill_stalls()
        g._say("goes first", pid=g.order[0], kind="system")
        return g

    def _refill_stalls(self) -> None:
        for row in self.stalls.values():
            for stall in row:
                stall[1] = bool(stall[0])

    def _deal(self) -> None:
        for p in self.order:
            self._draw(p)

    def _draw(self, pid) -> None:
        hand = self.seats[pid].hand
        while len(hand) < HAND and self.deck:
            hand.append(self.deck.pop())

    def _dice(self):
        if self._rng is None:
            self._rng = random.Random()
        return self._rng

    # ------------------------------------------------------------ queries

    @property
    def current(self) -> str:
        return self.debts[0] if self.debts else self.order[self.turn]

    @property
    def rounds(self) -> int:
        return ROUNDS[len(self.order)]

    def on_clock(self):
        return None if self.phase == "over" else self.current

    def between(self) -> bool:
        return False

    def advance(self, rng) -> None:
        pass

    def is_playing(self, pid) -> bool:
        return self.phase != "over" and pid in self.seats and pid not in self.gone

    def has_player(self, pid) -> bool:
        return pid in self.seats

    def open_ways(self) -> list[str]:
        """Every way that this age can use and nobody has yet."""
        k = "br" if self.era == "rail" else "bc"
        return [w for w, (_, era) in WAYS.items() if era in k and w not in self.links]

    def network(self, pid) -> set[str] | None:
        """Every place this house can reach: where it has works, and both ends of its links. None: nothing yet, so it can start anywhere."""
        out = {town_of(at) for at, x in self.board.items() if x[0] == pid}
        for w, p in self.links.items():
            if p == pid:
                out.update(WAYS[w][0])
        return out or None

    def reach(self, start, extra=()) -> dict[str, int]:
        """How many links away every place joined up to ``start`` is, over anybody's links."""
        key = (tuple(start), tuple(extra))
        if key in self._far:
            return self._far[key]
        far = self._far[key] = {p: 0 for p in start}
        queue = list(far)
        links = self.links
        for p in queue:
            d = far[p] + 1
            for w in WAYS_AT[p]:
                if w in links or w in extra:
                    for q in WAYS[w][0]:
                        if q not in far:
                            far[q] = d
                            queue.append(q)
        return far

    def _stores(self, w: str, used: dict) -> list[str]:
        return [at for at, x in self.board.items() if x[1] == w and x[3] > used.get(at, 0)]

    def _pick(self, pid, options: list[str], src: list, used: dict) -> str:
        """Which of several works to take from: whatever was asked for, or your own, or the fullest."""
        for at in src:
            if at in options:
                return at
        return min(options, key=lambda at: (self.board[at][0] != pid, -(self.board[at][3] - used.get(at, 0)), at))

    def coal_near(self, start, used=None, extra=()) -> tuple[list[str], bool]:
        """The nearest collieries with coal left (all as near as each other), and whether a market is joined up at all."""
        far = self.reach(start, extra)
        best, out = 999, []
        for at in self._stores("c", used or {}):
            d = far.get(town_of(at), 999)
            if d < best:
                best, out = d, [at]
            elif d == best < 999:
                out.append(at)
        return out, any(m in far for m in MARKETS)

    # A bill says where everything comes from: {"pay": £, "coal": [plots or "market"], "iron": [...], "beer": [...]}

    def _fetch_coal(self, pid, n: int, start, bill: dict, used: dict, src, extra=()) -> None:
        for _ in range(n):
            near, market = self.coal_near(start, used, extra)
            if near:
                at = self._pick(pid, near, src, used)
                used[at] = used.get(at, 0) + 1
                bill["coal"].append(at)
            elif market:
                bought = bill["coal"].count("market")
                bill["pay"] += buy_price("coal", max(0, self.coal - bought))
                bill["coal"].append("market")
            else:
                raise SootError("There's no way to get coal there: it needs a link to a colliery with coal, or to a market")

    def _fetch_iron(self, pid, n: int, bill: dict, used: dict, src) -> None:
        for _ in range(n):
            have = self._stores("i", used)
            if have:
                at = self._pick(pid, have, src, used)
                used[at] = used.get(at, 0) + 1
                bill["iron"].append(at)
            else:
                bought = bill["iron"].count("market")
                bill["pay"] += buy_price("iron", max(0, self.iron - bought))
                bill["iron"].append("market")

    def beers(self, pid, start, extra=()) -> list[str]:
        """Breweries this house can drink from here: any of its own, and other people's if they're joined up."""
        far = None
        out = []
        for at in self._stores("b", {}):
            if self.board[at][0] == pid:
                out.append(at)
            else:
                far = far or self.reach(start, extra)
                if town_of(at) in far:
                    out.append(at)
        return out

    def _fetch_beer(self, pid, n: int, options: list[str], bill: dict, src, stall: str | None = None) -> None:
        """``stall`` ("nor:0") offers the buyer's own beer as well, which comes first unless you say otherwise."""
        used: dict = {}
        for _ in range(n):
            have = [at for at in options if self.board[at][3] > used.get(at, 0)]
            mine = stall if stall and stall not in bill["beer"] else None
            at = next((x for x in src if x in have or x == mine), None) or mine or (self._pick(pid, have, [], used) if have else None)
            if not at:
                raise SootError("There isn't enough beer")
            if at != mine:
                used[at] = used.get(at, 0) + 1
            bill["beer"].append(at)

    # ------------------------------------------------------------ building

    def plot_free(self, pid, w: str, level: int, at: str) -> str | None:
        """Why this works can't stand on this plot, or None if it can."""
        there = self.board.get(at)
        if there:
            if there[1] != w or level <= there[2]:
                return "full"
            if there[0] != pid and (w not in MADE_BY.values() or self._stores(w, {}) or (self.coal if w == "c" else self.iron)):
                return "full"
        town = town_of(at)
        if self.era == "canal" and any(o != at and self.board.get(o, [None])[0] == pid for o in PLOTS_AT[town]):
            return "one"
        if self.era == "canal" and there and there[0] != pid and any(self.board.get(o, [None])[0] == pid for o in PLOTS_AT[town]):
            return "one"
        if not there and len(PLOTS[at]) > 1 and any(PLOTS[o] == w and o not in self.board for o in PLOTS_AT[town]):
            return "single"  # a plot meant only for this has to be used first
        return None

    def bill_for(self, pid, w: str, at: str, src=()) -> dict:
        """What building here takes, whatever card is used. Raises if it can't be done."""
        s = self.seats[pid]
        level = s.next_level(w)
        if level is None:
            raise SootError(f"You've built every {WORKS[w][0].lower()} you have")
        t = TILES[w][level]
        if t["era"] == ("c" if self.era == "rail" else "r"):
            raise SootError("That belongs to the canal age. Develop past it" if self.era == "rail" else "That has to wait for the railways")
        why = self.plot_free(pid, w, level, at)
        if why:
            raise SootError({"full": "Something is standing there already", "one": "In the canal age, you can have only one works in each town",
                             "single": f"There's a plot here just for a {WORKS[w][0].lower()}. Use that first"}[why])
        bill = {"pay": t["money"], "coal": [], "iron": [], "beer": []}
        used: dict = {}
        self._fetch_coal(pid, t["coal"], [town_of(at)], bill, used, src)
        self._fetch_iron(pid, t["iron"], bill, used, src)
        return bill

    def cards_for(self, pid, w: str, town: str, net=False) -> list[str]:
        """Which cards in hand would let this house build this here."""
        if net is False:
            net = self.network(pid)
        inside = net is None or town in net
        return [c for c in dict.fromkeys(self.seats[pid].hand) if (f := fits(c, w, town)) or (f is None and inside)]

    @action
    def build(self, pid, card, works, at, src=None) -> None:
        s = self._begin(pid, card)
        if not isinstance(works, str) or works not in WORKS or not isinstance(at, str) or at not in PLOTS or works not in PLOTS[at]:
            raise SootError("That can't be built there")
        src = self._src(src)
        town = town_of(at)
        ok = fits(card, works, town)
        if ok is False:
            raise SootError("That card won't let you build that there")
        if ok is None:
            net = self.network(pid)
            if net is not None and town not in net:
                raise SootError(f"{place(town)} isn't in your network, so you need its own card")
        bill = self.bill_for(pid, works, at, src)
        self._afford(s, bill)
        level = s.next_level(works)
        t = TILES[works][level]
        self._spend(pid, card)
        self._settle(pid, bill)
        old = self.board.get(at)
        holds = t["holds"] * (RAIL_BEER if works == "b" and self.era == "rail" else 1)
        s.mat[works][level] -= 1
        s.stats["built"] += 1
        self.board[at] = [pid, works, level, holds, False]
        name = f"a level {level + 1} {WORKS[works][0].lower()}" if works not in "itg" else f"level {level + 1} {WORKS[works][0].lower()}"
        over = "" if not old else " over the old one" if old[0] == pid else f" over {{{old[0]}}}'s"
        self._say(f"builds {name} at {place(town)}{over}{self._from(pid, bill)}", pid=pid)
        self.last = {"n": self.seq, "pid": pid, "kind": "build", "at": at, "bill": self._drawn(bill)}
        if works in "ci":
            self._to_market(pid, at)

    def _to_market(self, pid, at: str) -> None:
        """New coal and iron goes straight to the market, as far as there's room. Coal needs a way to get there."""
        x = self.board[at]
        k = "coal" if x[1] == "c" else "iron"
        if k == "coal" and not any(m in MARKETS for m in self.reach([town_of(at)])):
            return
        n = got = 0
        while x[3] and getattr(self, k) < SPACES[k]:
            got += sell_price(k, getattr(self, k))
            setattr(self, k, getattr(self, k) + 1)
            x[3] -= 1
            n += 1
        if n:
            self.seats[pid].money += got
            self._say(f"sells {n} {k} to the market for £{got}", pid=pid)
            self._emptied(at)

    # ------------------------------------------------------------ links

    def link_ok(self, pid, w: str, net, extra=()) -> str | None:
        """Why this house can't join these places up, or None."""
        if w not in WAYS or WAYS[w][1] == ("c" if self.era == "rail" else "r"):
            return "era"
        if w in self.links or w in extra:
            return "full"
        if net is not None and not any(p in net for p in WAYS[w][0]) and not any(p in WAYS[e][0] for e in extra for p in WAYS[w][0]):
            return "far"
        return None

    def link_bill(self, pid, ways: list[str], src=()) -> dict:
        if self.era == "canal":
            return {"pay": CANAL, "coal": [], "iron": [], "beer": []}
        bill = {"pay": RAIL if len(ways) == 1 else RAIL_PAIR, "coal": [], "iron": [], "beer": []}
        used: dict = {}
        for k, w in enumerate(ways):
            self._fetch_coal(pid, 1, WAYS[w][0], bill, used, src, ways[:k + 1])
        if len(ways) == 2:
            self._fetch_beer(pid, 1, self.beers(pid, WAYS[ways[1]][0], ways), bill, src)
        return bill

    @action
    def link(self, pid, card, ways, src=None) -> None:
        """One canal, or one railway, or two railways at once."""
        s = self._begin(pid, card)
        if not isinstance(ways, list) or not 1 <= len(ways) <= 2 or not all(isinstance(w, str) and w in WAYS for w in ways) or len(set(ways)) != len(ways):
            raise SootError("Pick a way between two places")
        if len(ways) == 2 and self.era == "canal":
            raise SootError("Canals are dug one at a time")
        if s.links < len(ways):
            raise SootError("You've no links left in this age")
        src = self._src(src)
        net = self.network(pid)
        for k, w in enumerate(ways):
            why = self.link_ok(pid, w, net, ways[:k])
            if why:
                raise SootError({"era": "No canal can go that way" if self.era == "canal" else "No railway can go that way", "full": "Somebody has joined those up already",
                                 "far": "That doesn't touch your network"}[why])
        bill = self.link_bill(pid, ways, src)
        self._afford(s, bill)
        self._spend(pid, card)
        # the coal for the second one may come over the first, so both go down before anything is paid
        for w in ways:
            self.links[w] = pid
        self._far = {}
        s.links -= len(ways)
        self._settle(pid, bill)
        verb = "digs a canal" if self.era == "canal" else "lays a railway" if len(ways) == 1 else "lays two railways"
        self._say(f"{verb} {', and '.join(self.way_name(w) for w in ways)}{self._from(pid, bill)}", pid=pid)
        self.last = {"n": self.seq, "pid": pid, "kind": "link", "ways": ways, "bill": self._drawn(bill)}

    @staticmethod
    def way_name(w: str) -> str:
        ends = [place(p) for p in WAYS[w][0]]
        return f"from {ends[0]} to {ends[-1]}" + (f" by {ends[1]}" if len(ends) == 3 else "")

    # ------------------------------------------------------------ developing

    def developable(self, s: Seat, picked=()) -> list[str]:
        """Which works could lose their next tile (after the ones picked already)."""
        out = []
        for w, row in s.mat.items():
            left = list(row)
            for _ in range(list(picked).count(w)):
                k = next((i for i, n in enumerate(left) if n), None)
                if k is not None:
                    left[k] -= 1
            k = next((i for i, n in enumerate(left) if n), None)
            if k is not None and TILES[w][k]["skip"]:
                out.append(w)
        return out

    @action
    def develop(self, pid, card, works, src=None) -> None:
        """Give up one or two of your lowest works, for 1 iron each, to get at what's behind them."""
        s = self._begin(pid, card)
        if not isinstance(works, list) or not 1 <= len(works) <= 2 or not all(isinstance(w, str) and w in WORKS for w in works):
            raise SootError("Pick one or two of your works to develop")
        src = self._src(src)
        for k, w in enumerate(works):
            if w not in self.developable(s, works[:k]):
                raise SootError(f"Your next {WORKS[w][0].lower()} can't be skipped" if sum(s.mat[w]) > works[:k].count(w) else f"You have no {WORKS[w][1]} left")
        bill = {"pay": 0, "coal": [], "iron": [], "beer": []}
        self._fetch_iron(pid, len(works), bill, {}, src)
        self._afford(s, bill)
        self._spend(pid, card)
        self._settle(pid, bill)
        for w in works:
            self._skip(s, w)
        self._say(f"develops {self._works_list(works)}{self._from(pid, bill)}", pid=pid)
        self.last = {"n": self.seq, "pid": pid, "kind": "develop", "bill": self._drawn(bill)}

    @staticmethod
    def _works_list(works: list[str]) -> str:
        if len(works) == 2 and works[0] == works[1]:
            return f"two {WORKS[works[0]][1]}"
        return " and ".join(f"{'an' if w == 'i' else 'a'} {WORKS[w][0].lower()}" if w not in "itg" else WORKS[w][0].lower() for w in works)

    @staticmethod
    def _skip(s: Seat, w: str) -> None:
        s.mat[w][s.next_level(w)] -= 1

    @action
    def favour(self, pid, works) -> None:
        """A buyer's favour: one development for nothing."""
        if not self.todo:
            raise SootError("Nobody owes you that")
        s = self.seats[pid]
        if works is not None:
            if not isinstance(works, str) or works not in self.developable(s):
                raise SootError("That can't be skipped")
            self._skip(s, works)
            self._say(f"develops {self._works_list([works])} for nothing", pid=pid)
        self.todo.pop(0)

    # ------------------------------------------------------------ selling

    def buyers(self, pid, at: str) -> list[dict]:
        """Every stall that would take what this works makes: {"stall", "beer": is their own still there?}."""
        x = self.board.get(at)
        if not x or x[0] != pid or x[1] not in TRADES or x[4]:
            return []
        far = self.reach([town_of(at)])
        return [{"stall": f"{m}:{i}", "beer": beer} for m, row in self.stalls.items() if m in far for i, (want, beer) in enumerate(row) if want in ("*", x[1])]

    def sale_bill(self, pid, at: str, stall: str, src=()) -> dict:
        x = self.board[at]
        m, i = stall.split(":")
        bill = {"pay": 0, "coal": [], "iron": [], "beer": []}
        self._fetch_beer(pid, TILES[x[1]][x[2]]["beer"], self.beers(pid, [town_of(at)]), bill, src, stall if self.stalls[m][int(i)][1] else None)
        return bill

    @action
    def sell(self, pid, card, at, stall, src=None) -> None:
        """Sell what one of your trades has made. While you're at it you can sell more, on the same card."""
        if not self.selling:
            s = self._begin(pid, card)
        elif self.todo:
            raise SootError("Finish what you've started first")
        else:
            s = self.seats[pid]
        if not isinstance(at, str) or at not in self.board:
            raise SootError("There's nothing there to sell")
        x = self.board[at]
        if x[0] != pid or x[1] not in TRADES or x[4]:
            raise SootError("There's nothing of yours to sell there")
        options = self.buyers(pid, at)
        if stall not in [b["stall"] for b in options]:
            raise SootError(f"Nobody you can reach from {place(town_of(at))} is buying {WORKS[x[1]][2]}" if not options else "They aren't buying that")
        bill = self.sale_bill(pid, at, stall, self._src(src))
        if not self.selling:
            self._spend(pid, card)
            self.selling = True
        self._say(f"sells {WORKS[x[1]][2]} from {place(town_of(at))} at {place(stall.split(':')[0])}{self._from(pid, bill)}", pid=pid)
        self._settle(pid, bill)
        s.stats["sold"] += 1
        self._finish_works(at)
        self.last = {"n": self.seq, "pid": pid, "kind": "sell", "at": at, "stall": stall, "bill": self._drawn(bill)}
        if stall in bill["beer"]:
            self._bonus(pid, stall.split(":")[0])

    def _bonus(self, pid, market: str) -> None:
        """What comes with a buyer's own beer."""
        kind, n = MARKETS[market][5]
        s = self.seats[pid]
        if kind == "develop":
            if self.developable(s):
                self.todo.append("develop")
        elif kind == "money":
            s.money += n
            self._say(f"gets £{n} from the buyers at {place(market)}", pid=pid)
        elif kind == "income":
            s.space = min(TOP_INCOME, s.space + n)
            self._say(f"makes friends at {place(market)}: income up {n}", pid=pid)
        else:
            s.points += n
            s.tally["buyers"] += n
            self._say(f"impresses the buyers at {place(market)}, for {n} points", pid=pid)

    # ------------------------------------------------------------ money, cards, and doing nothing

    @action
    def loan(self, pid, card) -> None:
        s = self._begin(pid, card)
        if s.income - LOAN_COST < WORST:
            raise SootError("Nobody will lend you any more")
        self._spend(pid, card)
        s.money += LOAN
        s.space = space_for(s.income - LOAN_COST)
        s.stats["loans"] += 1
        self._say(f"borrows £{LOAN}. Income falls to {pounds(s.income)}", pid=pid)
        self.last = {"n": self.seq, "pid": pid, "kind": "loan"}

    @action
    def scout(self, pid, cards) -> None:
        """Three cards for two that can do anything."""
        s = self.seats[pid]
        if not isinstance(cards, list) or len(cards) != 3 or not all(isinstance(c, str) for c in cards):
            raise SootError("Scouting takes three cards")
        self._begin(pid, cards[0])
        if ANY_TOWN in s.hand or ANY_WORKS in s.hand:
            raise SootError("Use the wild card you have first")
        rest = list(s.hand)
        for c in cards:
            if c not in rest:
                raise SootError("You don't have that card")
            rest.remove(c)
        self._spend(pid, cards[0])
        for c in cards[1:]:
            s.hand.remove(c)
            self.discard.append(c)
        s.hand += [ANY_TOWN, ANY_WORKS]
        self._say("scouts the valley, and comes back with a card for any town and a card for any works", pid=pid)
        self.last = {"n": self.seq, "pid": pid, "kind": "scout"}

    @action
    def rest(self, pid, card) -> None:
        self._begin(pid, card)
        self._spend(pid, card)
        self._say("lets an action go by", pid=pid)
        self.last = {"n": self.seq, "pid": pid, "kind": "rest"}

    # ------------------------------------------------------------ shared by the actions

    def _need(self, pid) -> None:
        if self.phase == "over":
            raise SootError("The game is over")
        if pid != self.current:
            raise SootError("It isn't your turn")

    def _begin(self, pid, card) -> Seat:
        """Checks that hold for every action, before anything changes."""
        s = self.seats[pid]
        if self.debts:
            raise SootError("Settle what you owe first")
        if self.todo:
            raise SootError("Finish what you've started first")
        if not self.left:
            raise SootError("You've had your actions. End your turn")
        if not isinstance(card, str) or card not in s.hand:
            raise SootError("Every action takes a card from your hand")
        return s

    @staticmethod
    def _src(src) -> list[str]:
        """Works somebody would rather take coal, iron or beer from. Only a wish: the rules still decide what's possible."""
        if src is None:
            return []
        if not isinstance(src, list) or len(src) > 8 or not all(isinstance(x, str) and len(x) <= 8 for x in src):
            raise SootError("That isn't a place to take it from")
        return src

    @staticmethod
    def _afford(s: Seat, bill: dict) -> None:
        if bill["pay"] > s.money:
            raise SootError(f"That costs £{bill['pay']}, and you have £{s.money}")

    def _spend(self, pid, card: str) -> None:
        """Use a card and an action."""
        s = self.seats[pid]
        s.hand.remove(card)
        if card not in (ANY_TOWN, ANY_WORKS):
            self.discard.append(card)
        self.left -= 1
        self.selling = False

    def _settle(self, pid, bill: dict) -> None:
        """Pay the money, and take the coal, iron and beer from where the bill says."""
        s = self.seats[pid]
        s.money -= bill["pay"]
        s.spent += bill["pay"]
        for k in ("coal", "iron"):
            n = bill[k].count("market")
            setattr(self, k, max(0, getattr(self, k) - n))
        for at in bill["coal"] + bill["iron"] + bill["beer"]:
            if at == "market":
                continue
            if at in self.board:
                self.board[at][3] -= 1
                self._emptied(at)
            else:
                m, i = at.split(":")
                self.stalls[m][int(i)][1] = False

    def _emptied(self, at: str) -> None:
        if not self.board[at][3] and not self.board[at][4]:
            self._finish_works(at)

    def _finish_works(self, at: str) -> None:
        """Everything on it has been used or sold: from now on it scores, and its owner's income goes up."""
        x = self.board[at]
        x[3], x[4] = 0, True
        s = self.seats[x[0]]
        s.space = min(TOP_INCOME, s.space + TILES[x[1]][x[2]]["income"])

    def _from(self, pid, bill: dict) -> str:
        """Whose coal, iron and beer it was, if it wasn't their own."""
        bits = []
        for k in ("coal", "iron", "beer"):
            whose = [self.board[at][0] if at in self.board else at for at in bill[k]]
            for w in dict.fromkeys(whose):
                n = whose.count(w)
                if w == "market":
                    bits.append(f"{n} {k} from the market")
                elif w in self.seats:
                    if w != pid:
                        bits.append(f"{{{w}}}'s {k}" if n == 1 else f"{n} of {{{w}}}'s {k}")
                else:
                    bits.append("the buyer's beer")
        return f", with {' and '.join(bits)}" if bits else ""

    @staticmethod
    def _drawn(bill: dict) -> list[str]:
        """Where things came from, for the picture: ["coal>gre:0", ...]."""
        return [f"{k}>{at}" for k in ("coal", "iron", "beer") for at in bill[k]]

    def _say(self, text: str, pid=None, kind="action") -> None:
        if self.undoable:
            self.log.append({"text": text, "kind": kind, **({"pid": pid} if pid else {})})

    # ------------------------------------------------------------ ending turns, rounds and ages

    @action
    def done(self, pid) -> None:
        if self.debts:
            raise SootError("Settle what you owe first")
        if self.todo:
            raise SootError("Finish what you've started first")
        if self.left:
            raise SootError(f"You still have {plural(self.left, 'action')} to take")
        self._end_turn()

    def undo(self, pid) -> None:
        """Take back the last thing done this turn. Nothing hidden turns up until the turn is over, so anything goes."""
        self._need(pid)
        if not self._back:
            raise SootError("There's nothing to take back")
        back = json.loads(self._back.pop())
        seq = self.seq + 1
        old = Game.from_dict(back)
        for k in self.FIELDS:
            setattr(self, k, getattr(old, k))
        self.seats = old.seats
        self.seq = seq
        self._legal = None
        self._far = {}
        self._say("takes that back", pid=pid)

    def _end_turn(self) -> None:
        self._draw(self.current)
        self.selling = False
        self.round += 1
        self.turn += 1
        if self.turn < len(self.order):
            self._start_turn()
        else:
            self._end_round()

    def _start_turn(self) -> None:
        first = self.era == "canal" and self.round_no == 1
        self.left = min(1 if first else 2, len(self.seats[self.order[self.turn]].hand))

    def _end_round(self) -> None:
        # whoever spent least goes first; a tie stays as it was
        self.order.sort(key=lambda p: self.seats[p].spent)
        for s in self.seats.values():
            s.spent = 0
        self.turn = 0
        last = self.round_no == self.rounds
        if last and self.era == "rail":
            self._finish()
            return
        for p in self.order:
            s = self.seats[p]
            if s.income >= 0 or s.money >= -s.income:
                s.money += s.income
            else:
                self.debts.append(p)
        self.debts = [p for p in self.debts if not self._write_off(p)]
        if not self.debts:
            self._next_round()

    def owes(self, pid) -> int:
        return -self.seats[pid].income

    def sellable(self, pid) -> dict[str, int]:
        """What a house that can't pay could sell off, for half of what it cost."""
        return {at: TILES[x[1]][x[2]]["money"] // 2 for at, x in self.board.items() if x[0] == pid}

    def _write_off(self, pid) -> bool:
        """Pay what's owed if that's possible now, or lose points for the rest if there's nothing left to sell."""
        s = self.seats[pid]
        owed = self.owes(pid)
        if s.money < owed and self.sellable(pid):
            return False
        short = max(0, owed - s.money)
        s.money = max(0, s.money - owed)
        if short:
            lost = min(short, s.points)
            s.points -= lost
            s.tally["debts"] -= lost
            self._say(f"can't pay £{short} of what's owed, and loses {plural(lost, 'point')}", pid=pid, kind="warn")
        return True

    @action
    def liquidate(self, pid, at) -> None:
        """Sell a works off for half of what it cost, to pay a debt."""
        if not self.debts:
            raise SootError("You don't owe anybody anything")
        what = self.sellable(pid)
        if not isinstance(at, str) or at not in what:
            raise SootError("Pick one of your own works")
        s = self.seats[pid]
        x = self.board.pop(at)
        s.money += what[at]
        self._say(f"has to sell {WORKS[x[1]][0].lower()} at {place(town_of(at))} for £{what[at]}", pid=pid, kind="warn")
        self.last = {"n": self.seq, "pid": pid, "kind": "debt", "at": at}
        if self._write_off(pid):
            self.round += 1
            self.debts.pop(0)
            if not self.debts:
                self._next_round()

    def _next_round(self) -> None:
        if self.round_no == self.rounds:
            self._new_age()
        else:
            self.round_no += 1
        self._start_turn()
        kind = "age" if self.era == "rail" and self.round_no == 1 else "round"
        self.last = {"n": self.seq, "pid": None, "kind": kind}
        if kind == "round":
            self._say(f"Round {self.round_no} of {self.rounds}. {{{self.order[0]}}} spent least, and goes first", kind="system")

    def _score_age(self) -> None:
        rows = {}
        for p, s in self.seats.items():
            links, works = self.age_points(p)
            s.points += links + works
            s.tally["links"] += links
            s.tally["works"] += works
            rows[p] = {"links": links, "works": works}
            self._say(f"scores {links} for {'canals' if self.era == 'canal' else 'railways'} and {works} for works: {s.points} in all", pid=p, kind="system")
        self.scores.append({"era": self.era, "rows": rows})

    def _new_age(self) -> None:
        self._score_age()
        self.links = {}
        self._far = {}
        for s in self.seats.values():
            s.links = LINKS
        old = [at for at, x in self.board.items() if x[2] == 0]
        for at in old:
            del self.board[at]
        self._refill_stalls()
        self.era = "rail"
        self.round_no = 1
        self.deck, self.discard = self.discard, []
        self._dice().shuffle(self.deck)
        self._deal()
        self._say(f"The railways are here. The canals are filled in, and {plural(len(old), 'old works comes', 'old works come')} down", kind="system")

    def _finish(self) -> None:
        self._score_age()
        self.phase = "over"
        table = self.table()
        self.winner = table[0]["id"]
        self._say(f"wins with {table[0]['points']} points", pid=self.winner, kind="win")

    # ------------------------------------------------------------ scoring

    def worth_at(self, p: str) -> int:
        """What each link touching this place scores for it."""
        if p in MARKETS:
            return MARKET_WORTH
        return sum(TILES[x[1]][x[2]]["link"] for at in PLOTS_AT[p] if (x := self.board.get(at)) and x[4])

    def age_points(self, pid) -> tuple[int, int]:
        """What this house's links and finished works would score if the age ended now."""
        links = sum(self.worth_at(p) for w, who in self.links.items() if who == pid for p in WAYS[w][0])
        works = sum(TILES[x[1]][x[2]]["points"] for x in self.board.values() if x[0] == pid and x[4])
        return links, works

    def table(self) -> list[dict]:
        rows = [{"id": p, "points": s.points, "income": s.income, "money": s.money, **s.tally} for p, s in self.seats.items()]
        rows.sort(key=lambda r: (-r["points"], -r["income"], -r["money"], self.order.index(r["id"])))
        return rows

    def placings(self) -> list[str]:
        return [r["id"] for r in self.table()]

    # ------------------------------------------------------------ people coming and going

    def remove(self, pid, rng) -> bool:
        """Someone left. A robot runs their house from here on."""
        if not self.is_playing(pid):
            return False
        self._rng = self._rng or rng
        self.gone.append(pid)
        self._back = []
        self.seq += 1
        return True

    def take_over(self, seat, pid) -> None:
        """Someone steps in for a robot: the whole game now knows that house by their id."""
        if self.phase == "over" or not isinstance(seat, str) or seat not in self.seats or pid in self.seats and pid != seat:
            raise SootError("You can't take over that house")
        if seat not in self.bots and seat not in self.gone:
            raise SootError("Somebody is already running it")
        self.bots.pop(seat, None)
        self.gone = [p for p in self.gone if p != seat]
        self.rename(seat, pid)
        self.seq += 1

    def rename(self, seat, pid) -> None:
        """Everywhere the game says ``seat``, it now says ``pid``."""
        def swap(p):
            return pid if p == seat else p
        self.order, self.gone, self.debts = ([swap(p) for p in xs] for xs in (self.order, self.gone, self.debts))
        self.seats = {swap(p): s for p, s in self.seats.items()}
        self.bots = {swap(p): k for p, k in self.bots.items()}
        self.links = {w: swap(p) for w, p in self.links.items()}
        for x in self.board.values():
            x[0] = swap(x[0])
        for age in self.scores:
            age["rows"] = {swap(p): r for p, r in age["rows"].items()}
        if self.last and self.last["pid"] == seat:
            self.last["pid"] = pid
        self.winner = swap(self.winner)
        self._back = []
        self._legal = None

    def abort(self) -> None:
        self.phase = "over"
        self.winner = None
        self.todo = []
        self.debts = []

    def auto_move(self) -> None:
        """Move for whoever is on the clock: a robot properly, somebody who's just slow as harmlessly as possible."""
        from . import bot
        pid = self.on_clock()
        if pid is None:
            return
        if pid in self.bots or pid in self.gone or pid in self.minded:
            bot.play(self, pid, self.bots.get(pid, 1))
        else:  # the whole turn goes by, not just one action of it
            turn = self.round
            while self.phase != "over" and self.round == turn and self.on_clock() == pid:
                bot.stand_in(self, pid)

    # ------------------------------------------------------------ what each player may know

    def spare_first(self, pid) -> list[int]:
        """Places in hand, the card you'd miss least first."""
        from .bot import card_worth
        hand = self.seats[pid].hand
        net = self.network(pid)
        return sorted(range(len(hand)), key=lambda i: (card_worth(self, pid, hand[i], net) + 0.4 * (hand.count(hand[i]) == 1), i))

    def options_build(self, pid, net) -> dict[str, dict]:
        """{works: {plot: [£, cards that would do] or why not}}"""
        s = self.seats[pid]
        out: dict[str, dict] = {}
        cards: dict[tuple, list[str]] = {}
        coal: dict[tuple, object] = {}
        for w in WORKS:
            level = s.next_level(w)
            row = out[w] = {}
            if level is None:
                continue
            t = TILES[w][level]
            if t["era"] == ("c" if self.era == "rail" else "r"):
                continue
            iron = {"pay": 0, "coal": [], "iron": [], "beer": []}
            self._fetch_iron(pid, t["iron"], iron, {}, ())
            for at, kinds in PLOTS.items():
                if w not in kinds:
                    continue
                town = town_of(at)
                why = self.plot_free(pid, w, level, at)
                if why:
                    row[at] = why
                    continue
                if (w, town) not in cards:
                    cards[w, town] = self.cards_for(pid, w, town, net)
                if not cards[w, town]:
                    row[at] = "card"
                    continue
                key = (town, t["coal"])
                if key not in coal:
                    b = {"pay": 0, "coal": [], "iron": [], "beer": []}
                    try:
                        self._fetch_coal(pid, t["coal"], [town], b, {}, ())
                        coal[key] = b["pay"]
                    except SootError:
                        coal[key] = None
                if coal[key] is None:
                    row[at] = "coal"
                    continue
                row[at] = [t["money"] + iron["pay"] + coal[key], cards[w, town]]
        return out

    def options_link(self, pid, net, pairs=True) -> tuple[dict, dict]:
        """({way: £ or why not}, {first way: {second way: £}})"""
        s = self.seats[pid]
        one: dict = {}
        two: dict = {}
        if not s.links:
            return one, two
        for w in self.open_ways():
            if self.link_ok(pid, w, net):
                continue
            try:
                one[w] = self.link_bill(pid, [w])["pay"]
            except SootError:
                one[w] = "coal"
        if pairs and self.era == "rail" and s.links > 1 and s.money >= RAIL_PAIR and any(x[1] == "b" and x[3] for x in self.board.values()):
            for a, cost in one.items():
                if cost == "coal":
                    continue
                row = {}
                for b in self.open_ways():
                    if b != a and not self.link_ok(pid, b, net, [a]):
                        try:
                            row[b] = self.link_bill(pid, [a, b])["pay"]
                        except SootError:
                            pass
                if row:
                    two[a] = row
        return one, two

    def options_sell(self, pid) -> dict[str, dict]:
        """{plot: {"need": beers, "from": breweries that would do, "to": {stall: is the buyer's beer still there?}}}"""
        out = {}
        for at, x in self.board.items():
            if x[0] == pid and x[1] in TRADES and not x[4]:
                need = TILES[x[1]][x[2]]["beer"]
                src = self.beers(pid, [town_of(at)]) if need else []
                have = sum(self.board[b][3] for b in src)
                out[at] = {"need": need, "from": src, "to": {b["stall"]: b["beer"] for b in self.buyers(pid, at)}, "have": have}
        return out

    def legal_for(self, pid) -> dict | None:
        if self.phase == "over" or pid != self.current:
            return None
        if self._legal and self._legal[0] == (self.seq, pid):
            return {**self._legal[1], "undo": len(self._back)}
        s = self.seats[pid]
        if self.debts:
            out = {"kind": "debt", "owes": self.owes(pid), "sell": self.sellable(pid)}
        elif self.todo:
            out = {"kind": "favour", "develop": self.developable(s)}
        else:
            net = self.network(pid)
            out = {"kind": "act", "left": self.left, "selling": self.selling, "net": sorted(net) if net is not None else None}
            if self.left or self.selling:
                out["sell"] = self.options_sell(pid)
            if self.left:
                link, pairs = self.options_link(pid, net)
                iron = []
                for n in (1, 2):
                    b = {"pay": 0, "coal": [], "iron": [], "beer": []}
                    self._fetch_iron(pid, n, b, {}, ())
                    iron.append(b["pay"])
                out.update(build=self.options_build(pid, net), link=link, pairs=pairs, develop=self.developable(s), iron=iron, spare=self.spare_first(pid),
                           loan=s.income - LOAN_COST >= WORST, scout=len(s.hand) >= 3 and ANY_TOWN not in s.hand and ANY_WORKS not in s.hand)
        self._legal = ((self.seq, pid), out)
        return {**out, "undo": len(self._back)}

    def quote(self, pid, msg: dict) -> dict:
        """The exact bill for something half chosen, and where else its coal, iron and beer could come from."""
        self._need(pid)
        src = self._src(msg.get("src"))
        works, at, ways = msg.get("works"), msg.get("at"), msg.get("ways")
        near: list[str] = []
        beers: list[str] = []
        if isinstance(ways, list):
            if not 1 <= len(ways) <= 2 or not all(isinstance(w, str) and w in WAYS for w in ways):
                raise SootError("Pick a way between two places")
            bill = self.link_bill(pid, ways, src)
            if bill["coal"]:
                near = self.coal_near(WAYS[ways[0]][0], None, ways[:1])[0]
            if bill["beer"]:
                beers = self.beers(pid, WAYS[ways[1]][0], ways)
        elif isinstance(works, str) and works in WORKS:
            if not isinstance(at, str) or at not in PLOTS or works not in PLOTS[at]:
                raise SootError("That can't be built there")
            bill = self.bill_for(pid, works, at, src)
            if bill["coal"]:
                near = self.coal_near([town_of(at)])[0]
        elif isinstance(works, list) and 1 <= len(works) <= 2:
            bill = {"pay": 0, "coal": [], "iron": [], "beer": []}
            self._fetch_iron(pid, len(works), bill, {}, src)
        else:
            raise SootError("There's nothing to add up")
        return {**bill, "could": {"coal": near, "iron": self._stores("i", {}) if bill["iron"] else [], "beer": beers}}

    def view(self, pid) -> dict:
        over = self.phase == "over"
        rows = []
        for p in self.order:
            s = self.seats[p]
            links, works = (0, 0) if over else self.age_points(p)
            rows.append({"id": p, "house": s.house, "money": s.money, "space": s.space, "income": s.income, "points": s.points, "now": links + works, "spent": s.spent,
                         "cards": len(s.hand), "mat": s.mat, "links": s.links, "tally": s.tally, "stats": s.stats, "bot": p in self.bots, "gone": p in self.gone})
        out = {
            "phase": self.phase, "turn": None if over else self.current, "era": self.era, "round_no": self.round_no, "rounds": self.rounds, "left": self.left,
            "doing": "debt" if self.debts else "favour" if self.todo else None, "players": rows, "board": self.board, "links": self.links, "coal": self.coal,
            "iron": self.iron, "stalls": self.stalls, "deck": len(self.deck), "seq": self.seq, "round": self.round, "last": self.last, "winner": self.winner,
            "scores": self.scores,
        }
        if pid in self.seats:
            out["hand"] = self.seats[pid].hand
        if over:
            out["table"] = self.table()
        return out

    # ------------------------------------------------------------ saving

    def to_dict(self) -> dict:
        return {"version": VERSION, "seats": {p: s.to_dict() for p, s in self.seats.items()}, **{k: getattr(self, k) for k in self.FIELDS}}

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        if data.get("version") != VERSION:
            raise SootError("That game is from another version")
        g = cls()
        for k in cls.FIELDS:
            setattr(g, k, data[k])
        g.seats = {p: Seat.from_dict(s) for p, s in data["seats"].items()}
        return g

    def copy(self) -> "Game":
        """A quick twin for robots to think with. The deck and other people's hands are blank in it, so nobody can peek."""
        g = object.__new__(Game)
        g.__dict__.update(self.__dict__)
        me = self.on_clock()
        g.seats = {p: s.copy() for p, s in self.seats.items()}
        for p, s in g.seats.items():
            if p != me:
                s.hand = ["?"] * len(s.hand)
        g.order = list(self.order)
        g.todo, g.debts, g.links = list(self.todo), list(self.debts), dict(self.links)
        g.board = {at: x.copy() for at, x in self.board.items()}
        g.stalls = {m: [x.copy() for x in row] for m, row in self.stalls.items()}
        g.deck, g.discard = ["?"] * len(self.deck), ["?"] * len(self.discard)
        g.scores = list(self.scores)
        g.log, g._back, g._rng, g._legal = [], [], None, None
        g.undoable = False
        return g


assert set(ERAS) == {"canal", "rail"} and set(DEAREST) == set(SPACES) == set(MADE_BY)
