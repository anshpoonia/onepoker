"""Cairn: five days in a lost city, for 1 to 4 companies.

Everybody has two scouts, a small deck of cards and a hand of five. A card can be played for
what it does, or put down for the travel symbols in its corner. On your turn you take one
action (send out a scout, settle a warden, buy, play a card, study the stair, or finish for the day) and
as many quick ones as you like. When everyone has finished, night falls: scouts come home,
the wagon is restocked, and the cards you used go under your deck.

What a card, a place or a creature does is a list of steps (see rules.py). Steps wait in
``todo``; those with a choice in them stop there until the player has chosen.

Pure and deterministic given an rng; the room owns the clock. Every public action either
does something legal or raises ``CairnError`` without changing anything.
"""
from __future__ import annotations

import functools
import json
import random
from itertools import combinations

from .rules import (BANNERS, CARDS, CREW, CREW_MAX, SCOUTS, GEAR, GOODS, HAND, MASK_BAG, MASK_HUNG, MASK_KEPT, MASKS, MASKS_AT, PLURAL, RELICS, ROW,
                    START_DECK, START_GOODS, VERSION, WALL, WARDENS, relics_on)
from .world import (DAYS, GORGE_TILES, GORGE, FIND_BAG, FIND_GORGE, FIND_LEDGE, FINDS, GATE_RANK, HIRE, LAMP, LAST, LOG, PANES, CAMPS, SITES, SPOTS,
                    STAIRS, SYMBOLS, LEDGE_TILES, LEDGES, berths, step, ways)

CARD = {**CARDS, "?": ("?", 0, "f", False, [], "")}  # a robot thinking ahead can't tell what it would draw
TILES = {**LEDGE_TILES, **GORGE_TILES, "?": ("?", [], "")}
DEAREST = ("amber", "bronze", "tile", "league", "coin")
CHOICES = ("banish", "trade", "either", "again", "home", "ready", "recruit", "train", "cycle", "borrow")  # answered with choose()
TASKS = ("trek", "settle", "buy", "study")  # answered with the action itself


class CairnError(Exception):
    pass


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def words(d: dict) -> str:
    """{"coin": 2, "tile": 1} -> "2 coins and 1 tile"."""
    out = [plural(n, "card") if k == "cards" else plural(n, "chill") if k == "chill" else plural(n, k, PLURAL[k]) for k, n in d.items() if n]
    return " and ".join([", ".join(out[:-1]), out[-1]]) if len(out) > 1 else "".join(out)


def site_name(site: str, spots: dict | None = None) -> str:
    if site in CAMPS:
        return "the " + CAMPS[site][0]
    tile = spots and spots[site]["tile"]
    if tile and tile != "?":
        return "the " + TILES[tile][0]
    return "a ledge" if site in LEDGES else "the gorge"


def short(need: str, have: str) -> str:
    """Which symbols are still missing. Rope and banner do for fins; the bell does for anything."""
    n = {k: need.count(k) for k in SYMBOLS}
    h = {k: have.count(k) for k in SYMBOLS}
    left = {"B": max(0, n["B"] - h["B"])}
    bells = max(0, h["B"] - n["B"])
    spare = h["f"]
    for k in "rb":
        gap = n[k] - h[k]
        spare += max(0, -gap)
        use = min(max(0, gap), bells)
        bells -= use
        left[k] = max(0, gap) - use
    left["f"] = max(0, n["f"] - spare - bells)
    return "".join(k * left[k] for k in "frbB")


def hire(symbols: str) -> int:
    return HIRE * len(symbols)


def cheaper(cost: dict, n: int) -> dict:
    """A price with n goods taken off, the dearest first."""
    cost = dict(cost)
    for k in DEAREST:
        off = min(n, cost.get(k, 0))
        if off:
            cost[k] -= off
            n -= off
    return {k: v for k, v in cost.items() if v}


def _waste(card: str) -> float:
    """Roughly what's lost by using a card for travel instead of playing it."""
    if card in ("chill", "?"):
        return 0.1
    worth = {"coin": 1.0, "league": 1.0, "tile": 1.4, "bronze": 2.0, "amber": 3.0}
    v = 0.4
    for s in CARD[card][4]:
        v += sum(worth[k] * n for k, n in s[1].items()) if s[0] == "gain" else 1.2 * s[1] if s[0] in ("draw", "banish") else 1.6
    return round(v - (0 if CARD[card][3] else 0.6) - (1.0 if card in RELICS else 0), 2)


WASTE = {k: max(0.1, _waste(k)) for k in CARD}
COIN_WASTE = 1.7  # coins are only spent on a guide when the cards can't do it, or would be a shame to use


class Seat:
    """One company: its goods, cards, people and how far it has got."""

    FIELDS = ("banner", "stock", "deck", "hand", "table", "scouts", "lamp", "log", "crew", "masks", "hooks", "wardens", "panes", "gate", "passed",
              "credit", "perk", "stats")

    def __init__(self, banner: str):
        self.banner = banner
        self.stock = dict.fromkeys(GOODS, 0)
        self.deck: list[str] = []  # the first card is the top one
        self.hand: list[str] = []
        self.table: list[str] = []  # used today
        self.scouts: list[str | None] = [None] * SCOUTS
        self.lamp = ""  # landings on the stair; "" is the head of it
        self.log = ""
        self.crew: list[list] = []  # [who, old hand?, ready?]
        self.masks = 0  # in the chest
        self.hooks: list[int] = []  # where a mask has been hung
        self.wardens: list[list] = []  # [which, favour used?]
        self.panes: list[str] = []
        self.gate: int | None = None  # how many lamps got to the Last Gate before this one
        self.passed = False
        self.credit = ""  # symbols for this turn only
        self.perk: dict[str, int] = {}  # discounts for this turn only
        self.stats = {"found": 0, "treks": 0, "bought": 0}

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.FIELDS}

    @classmethod
    def from_dict(cls, d: dict) -> "Seat":
        s = cls(d["banner"])
        for k in cls.FIELDS:
            setattr(s, k, d[k])
        return s

    def copy(self) -> "Seat":
        # robots do this thousands of times while they think, so it's written for speed
        s = object.__new__(Seat)
        d = s.__dict__
        d.update(self.__dict__)
        for k in ("stock", "deck", "hand", "table", "scouts", "hooks", "panes", "perk", "stats"):
            d[k] = d[k].copy()
        d["crew"] = [c.copy() for c in self.crew]
        d["wardens"] = [w.copy() for w in self.wardens]
        return s

    @property
    def cards(self) -> list[str]:
        return self.deck + self.hand + self.table

    def has(self, cost: dict) -> bool:
        return all(self.stock[k] >= n for k, n in cost.items())


def action(fn):
    """A public action: remembers how things stood (so it can be undone), and does the bookkeeping after."""
    @functools.wraps(fn)
    def run(self, pid, *args, **kw):
        self._need(pid)
        before = json.dumps(self.to_dict()) if self.undoable and pid not in self.bots and pid not in self.gone else None
        turn = self.round
        self._seen = False
        self._tally = {}
        self._where = len(self.log)
        fn(self, pid, *args, **kw)
        self.skips = []
        if self.phase != "over":
            self._run()
        self._report(pid)
        if self.round != turn or self._seen or self.phase == "over":
            self._back = []
        elif before:
            self._back.append(before)
        self.seq += 1
    return run


class Game:
    FIELDS = ("order", "bots", "gone", "stair", "day", "first", "turn", "phase", "mains", "acted", "todo", "wagon", "gear_deck", "relic_deck", "crew_deck",
              "offer", "spots", "ledge_deck", "gorge_deck", "warden_deck", "finds", "panes", "gates", "skips", "round", "seq", "winner", "last")
    undoable = True

    def __init__(self):
        self.order: list[str] = []
        self.seats: dict[str, Seat] = {}
        self.bots: dict[str, int] = {}
        self.gone: list[str] = []
        self.stair = "spiral"
        self.day = 1
        self.first = 0  # who starts the day
        self.turn = 0
        self.phase = "act"  # act · over
        self.mains = 1  # actions left this turn
        self.acted = False
        self.todo: list[list] = []  # steps still to do, the next one first
        self.wagon: dict[str, list] = {"relic": [], "gear": []}  # a bought card leaves None until the turn ends
        self.gear_deck: list[str] = []
        self.relic_deck: list[str] = []
        self.crew_deck: list[str] = []
        self.offer: list[str | None] = []
        self.spots: dict[str, dict] = {}  # {"masks": [...], "tile": None or what was found there, "warden": None or who guards it}
        self.ledge_deck: list[str] = []
        self.gorge_deck: list[str] = []
        self.warden_deck: list[str] = []
        self.finds: dict[str, str] = {}
        self.panes: dict[str, int] = {}
        self.gates = 0
        self.skips: list[str] = []  # who has let a turn go by since anybody last did something
        self.round = 0  # bumps every turn (stale guard)
        self.seq = 0
        self.winner: str | None = None
        self.last: dict | None = None  # the last thing that happened on the map, for everyone to watch
        self.log: list[dict] = []
        self._rng = None
        self._back: list[str] = []  # how the turn stood before each thing done so far
        self._seen = False  # did this action turn over something hidden?
        self._tally: dict[str, int] = {}
        self._where = 0

    # ------------------------------------------------------------ setting up

    @classmethod
    def start(cls, ids, *, rng, bots=None, banners=None, stair=None) -> "Game":
        ids = list(ids)
        if not 1 < len(ids) <= len(BANNERS) or len(set(ids)) != len(ids):
            raise CairnError("Cairn needs 2 to 4 companies")
        g = cls()
        g._rng = rng
        g.bots = {p: k for p, k in (bots or {}).items() if p in ids}
        g.stair = stair if stair in STAIRS else rng.choice(list(STAIRS))
        chosen = {p: k for p, k in (banners or {}).items() if p in ids and k in BANNERS}
        if len(set(chosen.values())) != len(chosen):
            raise CairnError("Two companies can't share a banner")
        spare = [k for k in BANNERS if k not in chosen.values()]
        rng.shuffle(spare)
        k = rng.randrange(len(ids))
        g.order = ids[k:] + ids[:k]

        def shuffled(xs):
            xs = list(xs)
            rng.shuffle(xs)
            return xs
        for i, p in enumerate(g.order):
            s = g.seats[p] = Seat(chosen.get(p) or spare.pop())
            s.stock.update(START_GOODS[i])
            s.deck = shuffled(START_DECK)
            s.hand, s.deck = s.deck[:HAND], s.deck[HAND:]
        g.gear_deck, g.relic_deck, g.crew_deck, g.warden_deck = map(shuffled, (GEAR, RELICS, CREW, WARDENS))
        g.ledge_deck, g.gorge_deck = shuffled(LEDGE_TILES), shuffled(GORGE_TILES)
        bag = shuffled(MASK_BAG)
        g.spots = {h: {"masks": [bag.pop() for _ in range(MASKS_AT[h])], "tile": None, "warden": None} for h in SPOTS}
        finds = shuffled(FIND_BAG)
        g.finds = {at: finds.pop() for at in STAIRS[g.stair]["finds"]}
        g.panes = dict.fromkeys(PANES, len(ids))
        g.offer = [None] * 3
        g._refill()
        g._say("sets out first", pid=g.order[0], kind="system")
        return g

    def _dice(self):
        if self._rng is None:
            self._rng = random.Random()
        return self._rng

    # ------------------------------------------------------------ queries

    @property
    def current(self) -> str:
        return self.order[self.turn]

    @property
    def me(self) -> Seat:
        return self.seats[self.current]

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

    def berth(self, site: str) -> str | None:
        """The travel the next free berth at a site costs, or None if it's full."""
        open_ = berths(site, len(self.order))
        taken = sum(d == site for s in self.seats.values() for d in s.scouts)
        return open_[taken] if taken < len(open_) else None

    def find_cost(self, site: str) -> int:
        """Leagues to pay for a place nobody has found yet; 0 if it's known."""
        if site in CAMPS or self.spots[site]["tile"]:
            return 0
        return FIND_GORGE if site in GORGE else FIND_LEDGE

    def gives(self, site: str) -> list:
        return CAMPS[site][3] if site in CAMPS else TILES[self.spots[site]["tile"]][1]

    def fare(self, s: Seat, need: str, credit: str = "", cards=None) -> dict | None:
        """How to pay for a journey: {"cards", "coins", "credit"}; None if it can't be paid.

        ``credit`` is used first, then symbols saved up this turn, then cards, and a guide is
        hired for whatever is still missing. Without ``cards`` the least useful ones are picked.
        """
        left = short(need, credit)
        used = ""
        for k in sorted(s.credit, key="frbB".index):
            after = short(left, k)
            if len(after) < len(left):
                left, used = after, used + k
        if cards is not None:
            hand = list(s.hand)
            for c in cards:
                if c not in hand:
                    raise CairnError("You don't have that card")
                hand.remove(c)
            miss = short(left, "".join(CARD[c][2] for c in cards))
            for c in set(cards):
                rest = list(cards)
                rest.remove(c)
                if short(left, "".join(CARD[x][2] for x in rest)) == miss:
                    raise CairnError(f"You don't need the {CARD[c][0]} for that")
            return {"cards": list(cards), "coins": hire(miss), "credit": used} if hire(miss) <= s.stock["coin"] else None
        if not left:
            return {"cards": [], "coins": 0, "credit": used}
        best = None
        coins = s.stock["coin"]
        kinds = sorted(s.hand, key=lambda c: (WASTE[c], c))
        for n in range(len(left) + 1):
            for pick in combinations(kinds, n):
                miss = short(left, "".join(CARD[c][2] for c in pick))
                cost = hire(miss)
                if cost > coins:
                    continue
                w = sum(WASTE[c] for c in pick) + cost * COIN_WASTE
                if best is None or w < best[0] - 1e-9:
                    best = (w, pick, cost)
        return best and {"cards": list(best[1]), "coins": best[2], "credit": used}

    def journeys(self, s: Seat, credit: str = "", off: int = 0) -> dict[str, dict]:
        """Every place with a free berth: what it takes to get there, and the easiest way to pay (or what's lacking)."""
        if None not in s.scouts:
            return {}
        out = {}
        seen: dict[str, dict | None] = {}
        for site in SITES:
            need = self.berth(site)
            if need is None:
                continue
            if need not in seen:
                seen[need] = self.fare(s, need, credit)
            find = max(0, self.find_cost(site) - off)
            row = {"need": need, "find": find}
            if find > s.stock["league"]:
                row["no"] = "league"
            elif seen[need] is None:
                row["no"] = "travel"
            else:
                row["pay"] = seen[need]
            out[site] = row
        return out

    def settling(self, s: Seat, off: int = 0) -> dict[str, dict]:
        out = {}
        for site in s.scouts:
            w = site in SPOTS and self.spots[site]["warden"]
            if w and w != "?":
                cost = cheaper(WARDENS[w][1], off + s.perk.get("settle", 0))
                out[site] = {"cost": cost, "ok": s.has(cost)}
        return out

    def price(self, s: Seat, card: str, off: int = 0) -> tuple[str, dict]:
        k = "relic" if card in RELICS else "gear"
        n = max(0, (RELICS if k == "relic" else GEAR)[card][1] - off - s.perk.get(k, 0))
        return k, ({"league" if k == "relic" else "coin": n} if n else {})

    def wares(self, s: Seat, only: str | None = None, off: int = 0) -> dict[str, dict]:
        out = {}
        for k in ("relic", "gear"):
            if only in (None, k):
                for c in self.wagon[k]:
                    if c and c != "?":
                        cost = self.price(s, c, off)[1]
                        out[c] = {"cost": cost, "ok": s.has(cost)}
        return out

    def paths(self, s: Seat, only: str = "any", off: int = 0) -> list[dict]:
        """Steps down the stair, and panes behind the gate."""
        off += s.perk.get("study", 0)
        land = STAIRS[self.stair]["landings"]
        out = []
        for who in ("lamp", "log"):
            if only not in ("any", who):
                continue
            at = getattr(s, who)
            for to in ways(self.stair, at):
                if who == "log" and land[to][0] > step(self.stair, s.lamp):
                    continue
                cost = cheaper(land[to][1], off)
                out.append({"who": who, "to": to, "cost": cost, "ok": s.has(cost)})
        if only != "log" and s.lamp == "gate":
            for k, n in self.panes.items():
                cost = cheaper(PANES[k][1], off)
                if n:
                    out.append({"who": "pane", "to": k, "cost": cost, "ok": s.has(cost)})
        return out

    # ------------------------------------------------------------ can a step do anything?

    def can(self, s: Seat, st: list) -> bool:
        op = st[0]
        if op in ("gain", "chill", "perk", "extra"):
            return True
        if op == "credit":
            return None in s.scouts
        if op == "draw":
            return bool(s.deck)
        if op == "banish":
            return bool(self.banishable(s, st[2]))
        if op == "trade":
            return s.has(st[1])
        if op == "either":
            return any(self.can(s, x) for x in (*st[1], *st[2]))
        if op == "trek":
            return any("pay" in r for r in self.journeys(s, st[1], st[2]).values())
        if op == "again":
            return bool(self.repeats(s, st[1]))
        if op == "home":
            return any(s.scouts)
        if op == "settle":
            return any(r["ok"] for r in self.settling(s, st[1]).values())
        if op == "buy":
            return any(r["ok"] for r in self.wares(s, st[1], st[2]).values())
        if op == "study":
            return any(r["ok"] for r in self.paths(s, st[1], st[2]))
        if op == "ready":
            return any(not c[2] for c in s.crew)
        if op == "recruit":
            return len(s.crew) < CREW_MAX and any(self.offer)
        if op == "train":
            return any(not c[1] for c in s.crew)
        if op == "cycle":
            return bool(s.hand and s.deck)
        if op == "borrow":
            return any(any(self.can(s, x) for x in GEAR[c][5]) for c in self.wagon["gear"] if c and c != "?")
        if op == "per":
            return self._count(s, st[1]) > 0
        raise AssertionError(op)

    def _count(self, s: Seat, what: str) -> int:
        return s.masks + len(s.hooks) if what == "mask" else len(s.wardens) if what == "warden" else (s.hand + s.table).count("chill")

    @staticmethod
    def banishable(s: Seat, scope: str) -> dict[str, list[str]]:
        out = {}
        for k in ("hand", "table"):
            cards = sorted({c for c in getattr(s, k) if c != "?" and (scope == "any" or c == "chill")})
            if cards:
                out[k] = cards
        return out

    def repeats(self, s: Seat, scope: str) -> list[str]:
        """Places that can be used once more."""
        spots = CAMPS if scope == "camp" else sorted({d for d in s.scouts if d})
        return [h for h in spots if any(self.can(s, x) for x in self.gives(h))]

    # ------------------------------------------------------------ plumbing

    def _say(self, text, kind="action", pid=None, **extra) -> None:
        e = {"text": text, "kind": kind, **extra}
        if pid is not None:
            e["pid"] = pid
        self.log.append(e)

    def _report(self, pid) -> None:
        """What an action brought in goes on the end of the line that announced it."""
        got = {k: n for k, n in self._tally.items() if n}
        if not got:
            return
        lines = [e for e in self.log[self._where:] if e.get("pid") == pid and e.get("kind") == "action"]
        if lines:
            lines[-1]["text"] += f" (+{words(got)})"
        else:
            self._say(f"gets {words(got)}", pid=pid)

    def _need(self, pid) -> Seat:
        if self.phase == "over":
            raise CairnError("The game is over")
        if pid not in self.seats:
            raise CairnError("You're not in this game")
        if pid != self.current:
            raise CairnError("It isn't your turn")
        return self.seats[pid]

    def _main(self) -> None:
        """This takes the turn's action."""
        if self.todo:
            raise CairnError("Finish what you've started first")
        if self.mains < 1:
            raise CairnError("You've had your action. End your turn")

    def _spend_main(self) -> None:
        self.mains -= 1
        self.acted = True

    def _task(self, op: str) -> list | None:
        """The step an action answers, or None if it's the turn's action."""
        if self.todo and self.todo[0][0] == op:
            return self.todo[0]
        self._main()
        return None

    def _begin(self, st) -> None:
        if st is None:
            self._spend_main()
        else:
            self.todo.pop(0)

    def _quick(self) -> None:
        if self.todo:
            raise CairnError("Finish what you've started first")

    def _gain(self, s: Seat, what: dict, times: int = 1) -> None:
        for k, n in what.items():
            s.stock[k] += n * times
            self._tally[k] = self._tally.get(k, 0) + n * times

    @staticmethod
    def _pay(s: Seat, cost: dict) -> None:
        if not s.has(cost):
            raise CairnError(f"That costs {words(cost)}")
        for k, n in cost.items():
            s.stock[k] -= n

    def _draw(self, s: Seat, n: int) -> None:
        got, s.deck = s.deck[:n], s.deck[n:]
        if got:
            s.hand += got
            self._seen = True
            self._tally["cards"] = self._tally.get("cards", 0) + len(got)

    def _push(self, steps) -> None:
        self.todo = [list(x) for x in steps] + self.todo

    # ------------------------------------------------------------ steps

    def _run(self) -> None:
        """Do every step up to the next one that needs a decision."""
        s = self.me
        while self.todo:
            st = self.todo[0]
            op = st[0]
            if not self.can(s, st):
                self.todo.pop(0)
                continue
            if op == "either":
                ways_ = [i for i in (1, 2) if any(self.can(s, x) for x in st[i])]
                if len(ways_) == 2:
                    return
                self.todo.pop(0)
                self._push(st[ways_[0]])
                continue
            if op == "ready" and sum(not c[2] for c in s.crew) <= st[1]:
                for c in s.crew:
                    c[2] = True
            elif op == "train" and sum(not c[1] for c in s.crew) == 1:
                self._train(s, next(i for i, c in enumerate(s.crew) if not c[1]))
            elif op == "home" and sum(d is not None for d in s.scouts) == 1:
                self._home(s, next(i for i, d in enumerate(s.scouts) if d))
            elif op == "again" and st[1] == "mine" and len(self.repeats(s, "mine")) == 1:
                h = self.repeats(s, "mine")[0]
                self.todo.pop(0)
                self._again(h)
                continue
            elif op in CHOICES or op in TASKS:
                return
            elif op == "gain":
                self._gain(s, st[1])
            elif op == "draw":
                self._draw(s, st[1])
            elif op == "chill":
                self._chill(s, st[1])
            elif op == "credit":
                s.credit += st[1]
            elif op == "perk":
                s.perk[st[1]] = s.perk.get(st[1], 0) + st[2]
            elif op == "extra":
                self.mains += 1
            elif op == "per":
                self._gain(s, st[2], min(st[3], self._count(s, st[1])))
            self.todo.pop(0)

    def _chill(self, s: Seat, n: int = 1) -> None:
        s.table += ["chill"] * n
        self._tally["chill"] = self._tally.get("chill", 0) + n

    def _train(self, s: Seat, i: int) -> None:
        s.crew[i][1] = True
        s.crew[i][2] = True
        self._say(f"now has an old hand in {CREW[s.crew[i][0]][0]}", pid=self.current)

    def _home(self, s: Seat, i: int) -> None:
        self._say(f"brings a scout home from {site_name(s.scouts[i], self.spots)}", pid=self.current)
        s.scouts[i] = None

    def _again(self, h: str) -> None:
        self._say(f"uses {site_name(h, self.spots)} once more", pid=self.current)
        self.last = {"n": self.seq, "pid": self.current, "kind": "again", "site": h}
        self._push(self.gives(h))

    @action
    def choose(self, pid, pick, where=None) -> None:
        """Answer the step that's waiting."""
        s = self.seats[pid]
        st = self.todo[0] if self.todo else None
        if st is None or st[0] not in CHOICES:
            raise CairnError("There's nothing to choose just now")
        op = st[0]

        def index(n, ok) -> int:
            if not isinstance(pick, int) or isinstance(pick, bool) or not 0 <= pick < n or not ok(pick):
                raise CairnError("Choose one of those on offer")
            return pick
        if op == "banish":
            pile = self.banishable(s, st[2]).get(where) if isinstance(where, str) else None
            if not pile or not isinstance(pick, str) or pick not in pile:
                raise CairnError("Choose a card you hold or have used today")
            getattr(s, where).remove(pick)
            self._say(f"is rid of {'a chill' if pick == 'chill' else 'the ' + CARD[pick][0]}", pid=pid)
            self.todo.pop(0)
            if st[1] > 1:
                self._push([["banish", st[1] - 1, st[2]]])
        elif op == "trade":
            if pick is not True:
                raise CairnError("Say yes, or leave it")
            self._pay(s, st[1])
            self.todo.pop(0)
            self._say(f"swaps {words(st[1])}", pid=pid)
            self._gain(s, st[2])
        elif op == "either":
            i = index(2, lambda i: any(self.can(s, x) for x in st[i + 1]))
            self.todo.pop(0)
            self._push(st[i + 1])
        elif op == "again":
            if not isinstance(pick, str) or pick not in self.repeats(s, st[1]):
                raise CairnError("Choose a place that can be used again")
            self.todo.pop(0)
            self._again(pick)
        elif op == "home":
            i = index(SCOUTS, lambda i: s.scouts[i])
            self.todo.pop(0)
            self._home(s, i)
        elif op == "ready":
            i = index(len(s.crew), lambda i: not s.crew[i][2])
            s.crew[i][2] = True
            self.todo.pop(0)
            if st[1] > 1:
                self._push([["ready", st[1] - 1]])
        elif op == "recruit":
            i = index(len(self.offer), lambda i: self.offer[i])
            who, self.offer[i] = self.offer[i], None
            s.crew.append([who, False, True])
            self.todo.pop(0)
            self._say(f"takes on {CREW[who][0]}", pid=pid)
        elif op == "train":
            i = index(len(s.crew), lambda i: not s.crew[i][1])
            self.todo.pop(0)
            self._train(s, i)
        elif op == "cycle":
            if not isinstance(pick, str) or pick not in s.hand:
                raise CairnError("Choose a card from your hand")
            s.hand.remove(pick)
            s.table.append(pick)
            self.todo.pop(0)
            self._push([["draw", st[1]]])
        else:  # borrow
            if not isinstance(pick, str) or pick not in self.wagon["gear"] or pick == "?":
                raise CairnError("Choose a gear card from the wagon")
            if not any(self.can(s, x) for x in GEAR[pick][5]):
                raise CairnError(f"The {GEAR[pick][0]} wouldn't do anything for you now")
            self.todo.pop(0)
            self._say(f"borrows the {GEAR[pick][0]}", pid=pid)
            self._push(GEAR[pick][5])

    @action
    def skip(self, pid) -> None:
        """Leave the step that's waiting."""
        if not self.todo:
            raise CairnError("There's nothing to leave")
        self.todo.pop(0)

    # ------------------------------------------------------------ the turn's action

    @action
    def trek(self, pid, site, cards=None) -> None:
        s = self.seats[pid]
        if not isinstance(site, str) or site not in SITES:
            raise CairnError("There's no such place")
        if cards is not None and not (isinstance(cards, list) and all(isinstance(c, str) for c in cards)):
            raise CairnError("Those aren't cards")
        st = self._task("trek")
        if None not in s.scouts:
            raise CairnError("Both your scouts are out already")
        need = self.berth(site)
        if need is None:
            raise CairnError("There's no berth free there")
        find = max(0, self.find_cost(site) - (st[2] if st else 0))
        if find > s.stock["league"]:
            raise CairnError(f"Finding that place takes {plural(find, 'league')}")
        pay = self.fare(s, need, st[1] if st else "", cards)
        if pay is None:
            raise CairnError("You can't pay for that journey")
        new = bool(self.find_cost(site))
        self._begin(st)
        for c in pay["cards"]:
            s.hand.remove(c)
            s.table.append(c)
        for k in pay["credit"]:
            s.credit = s.credit.replace(k, "", 1)
        s.stock["coin"] -= pay["coins"]
        s.stock["league"] -= find
        s.scouts[s.scouts.index(None)] = site
        s.stats["treks"] += 1
        self.last = {"n": self.seq, "pid": pid, "kind": "find" if new else "trek", "site": site}
        if not new:
            self._say(f"sends a scout to {site_name(site, self.spots)}", pid=pid, site=site)
            self._push(self.gives(site))
            return
        self._seen = True
        spot = self.spots[site]
        spot["tile"] = (self.gorge_deck if site in GORGE else self.ledge_deck).pop()
        spot["warden"] = self.warden_deck.pop() if self.warden_deck else None
        masks, spot["masks"] = spot["masks"], []
        s.masks += len(masks)
        s.stats["found"] += 1
        guard = spot["warden"]
        self._say(f"finds {site_name(site, self.spots)}{' in the gorge' if site in GORGE else ''}"
                  + (f". {WARDENS[guard][0]} is there" if guard and guard != "?" else ""), pid=pid, site=site)
        self._push([x for m in masks for x in MASKS[m]] + self.gives(site))

    @action
    def settle(self, pid, site) -> None:
        s = self.seats[pid]
        st = self._task("settle")
        row = self.settling(s, st[1] if st else 0).get(site) if isinstance(site, str) else None
        if not row:
            raise CairnError("None of your scouts is with a warden there")
        self._pay(s, row["cost"])
        self._begin(st)
        s.perk.pop("settle", None)
        w, self.spots[site]["warden"] = self.spots[site]["warden"], None
        s.wardens.append([w, False])
        self.last = {"n": self.seq, "pid": pid, "kind": "settle", "site": site, "warden": w}
        self._say(f"settles {WARDENS[w][0]}", pid=pid, site=site)

    @action
    def buy(self, pid, card) -> None:
        s = self.seats[pid]
        st = self._task("buy")
        if not isinstance(card, str) or card == "?" or card not in (*self.wagon["gear"], *self.wagon["relic"]):
            raise CairnError("That isn't on the wagon")
        k, cost = self.price(s, card, st[2] if st else 0)
        if st and st[1] != k:
            raise CairnError(f"This only buys {'gear' if st[1] == 'gear' else 'a relic'}")
        self._pay(s, cost)
        self._begin(st)
        s.perk.pop(k, None)
        self.wagon[k][self.wagon[k].index(card)] = None
        s.stats["bought"] += 1
        self._say(f"buys the {CARD[card][0]}", pid=pid, card=card)
        self.last = {"n": self.seq, "pid": pid, "kind": "buy", "card": card}
        if k == "gear":
            s.deck.append(card)
        else:
            s.table.append(card)
            self._push(CARD[card][4])

    @action
    def play(self, pid, card) -> None:
        s = self.seats[pid]
        if not isinstance(card, str) or card not in s.hand:
            raise CairnError("You don't have that card")
        why = self.unplayable(s, card)
        if why:
            raise CairnError(why)
        if CARD[card][3]:
            self._quick()
        else:
            self._main()
            self._spend_main()
        if card in RELICS:
            self._pay(s, {"tile": 1})
        s.hand.remove(card)
        s.table.append(card)
        self._say(f"plays the {CARD[card][0]}", pid=pid, card=card)
        self._push(CARD[card][4])

    def unplayable(self, s: Seat, card: str) -> str | None:
        """Why a card in hand can't be played for its effect, if it can't."""
        if not CARD[card][4]:
            return "A chill is only good for its fins" if card == "chill" else "That does nothing"
        if card in RELICS and s.stock["tile"] < 1:
            return "Waking a relic costs 1 tile"
        i = s.hand.index(card)  # try it without the card, then put it back where it was
        s.hand.pop(i)
        s.stock["tile"] -= card in RELICS
        try:
            works = any(self.can(s, x) for x in CARD[card][4])
        finally:
            s.hand.insert(i, card)
            s.stock["tile"] += card in RELICS
        return None if works else f"The {CARD[card][0]} wouldn't do anything for you now"

    @action
    def study(self, pid, who, to) -> None:
        s = self.seats[pid]
        st = self._task("study")
        row = next((r for r in self.paths(s, st[1] if st else "any", st[2] if st else 0) if (r["who"], r["to"]) == (who, to)), None)
        if row is None:
            if who == "log" and s.log != "gate" and to in ways(self.stair, s.log):
                raise CairnError("The log can't go further down than the lamp")
            raise CairnError("You can't get there from where you are")
        self._pay(s, row["cost"])
        self._begin(st)
        s.perk.pop("study", None)
        if who == "pane":
            self.panes[to] -= 1
            s.panes.append(to)
            self._say(f"sets a {PANES[to][0].lower()} in the great mosaic", pid=pid)
            return
        setattr(s, who, to)
        n = step(self.stair, to)
        self.last = {"n": self.seq, "pid": pid, "kind": "study", "who": who, "at": to}
        self._say(f"carries the {who} {'down to the Last Gate' if to == 'gate' else f'to step {n}'}", pid=pid)
        steps = (LAMP if who == "lamp" else LOG)[n][0]
        if who == "lamp":
            if to in self.finds:
                steps = [*steps, *FINDS[self.finds.pop(to)][1]]
            if to == "gate":
                s.gate = self.gates
                self.gates += 1
        self._push(steps)

    # ------------------------------------------------------------ quick things

    @action
    def use(self, pid, i) -> None:
        """Send a crew member to do what they do."""
        s = self.seats[pid]
        self._quick()
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(s.crew):
            raise CairnError("There's nobody there")
        who, old, ready = s.crew[i]
        if not ready:
            raise CairnError(f"{CREW[who][0]} has worked today")
        steps = CREW[who][2 if old else 1]
        if not any(self.can(s, x) for x in steps):
            raise CairnError(f"{CREW[who][0]} can't do anything for you now")
        s.crew[i][2] = False
        self._say(f"sends {CREW[who][0]}", pid=pid)
        self._push(steps)

    @action
    def favour(self, pid, i) -> None:
        """Call in what a settled warden owes you."""
        s = self.seats[pid]
        self._quick()
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(s.wardens) or s.wardens[i][1]:
            raise CairnError("Nobody there owes you anything")
        w = s.wardens[i][0]
        if not any(self.can(s, x) for x in WARDENS[w][3]):
            raise CairnError(f"{WARDENS[w][0]} can't do anything for you now")
        s.wardens[i][1] = True
        self._say(f"calls on {WARDENS[w][0]}", pid=pid)
        self._push(WARDENS[w][3])

    @action
    def hang(self, pid, hook) -> None:
        s = self.seats[pid]
        self._quick()
        if not isinstance(hook, int) or isinstance(hook, bool) or not 0 <= hook < len(WALL):
            raise CairnError("There's no such hook")
        if hook in s.hooks:
            raise CairnError("There's a mask there already")
        if not s.masks:
            raise CairnError("You have no mask to hang")
        if not any(self.can(s, x) for x in WALL[hook]):
            raise CairnError("That wouldn't do anything for you now")
        s.masks -= 1
        s.hooks.append(hook)
        self._say("hangs a mask on the wall", pid=pid)
        self._push(WALL[hook])

    # ------------------------------------------------------------ ending turns, days and the game

    @action
    def done(self, pid) -> None:
        if self.todo:
            raise CairnError("Finish what you've started first")
        if not self.acted:
            raise CairnError("Take an action first, or finish for the day")
        self._end_turn()

    @action
    def finish(self, pid) -> None:
        """No more turns until tomorrow."""
        self._main()
        if self.acted:
            raise CairnError("You've had your action. End your turn")
        self.seats[pid].passed = True
        self._say("is done for the day", pid=pid)
        self._end_turn()

    def undo(self, pid) -> None:
        """Take back the last thing done this turn, unless it turned over something hidden."""
        self._need(pid)
        if not self._back:
            raise CairnError("There's nothing to take back")
        back = json.loads(self._back.pop())
        seq = self.seq + 1
        old = Game.from_dict(back)
        for k in self.FIELDS:
            setattr(self, k, getattr(old, k))
        self.seats = old.seats
        self.seq = seq
        self._say("takes that back", pid=pid)

    def _refill(self) -> None:
        """Gaps on the wagon and among the crew are filled when a turn ends."""
        want = relics_on(self.day)
        for k, n, deck in (("relic", want, self.relic_deck), ("gear", ROW - want, self.gear_deck)):
            row = [c for c in self.wagon[k] if c]
            while len(row) < n and deck:
                row.append(deck.pop())
            self.wagon[k] = row
        for i, c in enumerate(self.offer):
            if c is None and self.crew_deck:
                self.offer[i] = self.crew_deck.pop()

    def _end_turn(self) -> None:
        s = self.me
        s.credit, s.perk = "", {}
        self._refill()
        self._next_turn()

    def _next_turn(self) -> None:
        self.round += 1
        self.mains, self.acted, self.todo = 1, False, []
        n = len(self.order)
        for i in range(1, n + 1):
            k = (self.turn + i) % n
            if not self.seats[self.order[k]].passed:
                self.turn = k
                return
        self._night()

    def _night(self) -> None:
        for p in self.order:
            s = self.seats[p]
            cold = sum(1 for d in s.scouts if d in SPOTS and self.spots[d]["warden"])
            if cold:
                s.table += ["chill"] * cold
                self._say(f"had a warden watching {'one scout' if cold == 1 else 'both scouts'}, and catches {plural(cold, 'chill')}", pid=p, kind="warn")
            s.scouts = [None] * SCOUTS
            self._dice().shuffle(s.table)
            s.deck += s.table
            s.table = []
            s.passed = False
            for c in s.crew:
                c[2] = True
        if self.day == DAYS:
            self._finish()
            return
        # the rope moves: the two cards beside it are sold on down the road
        for k, i in (("relic", -1), ("gear", 0)):
            if self.wagon[k]:
                self.wagon[k].pop(i)
        self.day += 1
        self._refill()
        for p in self.order:
            s = self.seats[p]
            n = max(0, HAND - len(s.hand))
            s.hand, s.deck = s.hand + s.deck[:n], s.deck[n:]
        self.first = (self.first + 1) % len(self.order)
        self.turn = self.first
        self.last = {"n": self.seq, "pid": None, "kind": "night"}
        self._say(f"Night falls. Day {self.day} of {DAYS}: {{{self.current}}} sets out first", kind="system")

    def _finish(self) -> None:
        self.phase = "over"
        self.todo = []
        table = self.table()
        self.winner = table[0]["id"]
        self._say(f"wins with {table[0]['total']} points", pid=self.winner, kind="win")

    # ------------------------------------------------------------ scoring

    def score(self, pid) -> dict:
        """What a company would score if the pass closed now."""
        s = self.seats[pid]
        lamp, log = step(self.stair, s.lamp), step(self.stair, s.log)
        out = {
            "stair": (LAMP[lamp][1] if lamp else 0) + (LOG[log][1] if log else 0) + (GATE_RANK[s.gate] if s.gate is not None else 0),
            "panes": sum(PANES[k][2] for k in s.panes),
            "masks": s.masks * MASK_KEPT + len(s.hooks) * MASK_HUNG,
            "wardens": sum(WARDENS[w][2] for w, _ in s.wardens),
            "cards": sum(CARD[c][1] for c in s.cards if c != "chill"),
            "chills": -s.cards.count("chill"),
        }
        out["total"] = sum(out.values())
        return out

    def table(self) -> list[dict]:
        rows = [{"id": p, **self.score(p)} for p in self.order]
        rows.sort(key=lambda r: (-r["total"], -step(self.stair, self.seats[r["id"]].lamp), -step(self.stair, self.seats[r["id"]].log),
                                 -sum(self.seats[r["id"]].stock.values()), self.order.index(r["id"])))
        return rows

    def placings(self) -> list[str]:
        return [r["id"] for r in self.table()]

    # ------------------------------------------------------------ people coming and going

    def remove(self, pid, rng) -> bool:
        """Someone left. A robot leads their company from here on."""
        if not self.is_playing(pid):
            return False
        self._rng = self._rng or rng
        self.gone.append(pid)
        self._back = []
        self.seq += 1
        return True

    def take_over(self, seat, pid) -> None:
        """Someone steps in for a robot: the whole game now knows that company by their id."""
        if self.phase == "over" or not isinstance(seat, str) or seat not in self.seats or pid in self.seats and pid != seat:
            raise CairnError("You can't take over that company")
        if seat not in self.bots and seat not in self.gone:
            raise CairnError("Somebody is already leading it")
        self.bots.pop(seat, None)
        self.gone = [p for p in self.gone if p != seat]
        self.rename(seat, pid)
        self._back = []
        self.seq += 1

    def rename(self, seat, pid) -> None:
        """Everywhere the game says ``seat``, it now says ``pid``."""
        self.order = [pid if p == seat else p for p in self.order]
        self.gone = [pid if p == seat else p for p in self.gone]
        self.skips = [pid if p == seat else p for p in self.skips]
        self.seats = {pid if p == seat else p: s for p, s in self.seats.items()}
        self.bots = {pid if p == seat else p: k for p, k in self.bots.items()}
        if self.last and self.last["pid"] == seat:
            self.last["pid"] = pid
        self._back = []

    def abort(self) -> None:
        self.phase = "over"
        self.winner = None
        self.todo = []

    def auto_move(self) -> None:
        """Move for whoever is on the clock: a robot properly, an absent person as harmlessly as possible."""
        from . import bot
        pid = self.on_clock()
        if pid is None:
            return
        if pid in self.bots or pid in self.gone:
            bot.play(self, pid, self.bots.get(pid, 1))
        else:
            bot.stand_in(self, pid)

    def wait_a_turn(self, pid) -> bool:
        """Let an absent player's turn go by. False if the others are waiting on them, and somebody has to play it."""
        self._need(pid)
        others = any(p != pid and not s.passed for p, s in self.seats.items())
        if self.acted or self.todo or pid in self.skips or not others:
            return False
        self.skips.append(pid)
        self._back = []
        self._say("lets the turn go by", pid=pid)
        self._next_turn()
        self.seq += 1
        return True

    # ------------------------------------------------------------ what each player may know

    def legal_for(self, pid) -> dict | None:
        if self.phase == "over" or pid != self.current:
            return None
        s = self.seats[pid]
        out: dict = {"undo": len(self._back)}
        st = self.todo[0] if self.todo else None
        if st:
            op = st[0]
            out.update(kind="step", step=st)
            if op == "trek":
                out["trek"] = self.journeys(s, st[1], st[2])
            elif op == "settle":
                out["settle"] = self.settling(s, st[1])
            elif op == "buy":
                out["buy"] = self.wares(s, st[1], st[2])
            elif op == "study":
                out["study"] = self.paths(s, st[1], st[2])
            elif op == "banish":
                out["options"] = self.banishable(s, st[2])
            elif op == "again":
                out["options"] = self.repeats(s, st[1])
            elif op == "either":
                out["options"] = [any(self.can(s, x) for x in st[i]) for i in (1, 2)]
            elif op == "borrow":
                out["options"] = [c for c in self.wagon["gear"] if c and any(self.can(s, x) for x in GEAR[c][5])]
            return out
        out.update(kind="act", mains=self.mains, acted=self.acted, play={})
        for c in dict.fromkeys(s.hand):
            why = self.unplayable(s, c)
            if not why and not CARD[c][3] and not self.mains:
                why = "You've had your action this turn"
            out["play"][c] = why or True
        out["crew"] = [i for i, (w, old, ready) in enumerate(s.crew) if ready and any(self.can(s, x) for x in CREW[w][2 if old else 1])]
        out["favours"] = [i for i, (w, used) in enumerate(s.wardens) if not used and any(self.can(s, x) for x in WARDENS[w][3])]
        out["hooks"] = [i for i, x in enumerate(WALL) if s.masks and i not in s.hooks and any(self.can(s, y) for y in x)]
        if self.mains:
            out.update(trek=self.journeys(s), settle=self.settling(s), buy=self.wares(s), study=self.paths(s))
        return out

    def view(self, pid) -> dict:
        over = self.phase == "over"
        rows = []
        for p in self.order:
            s = self.seats[p]
            row = {k: getattr(s, k) for k in ("banner", "stock", "table", "scouts", "lamp", "log", "crew", "masks", "hooks", "wardens", "panes", "gate",
                                              "passed", "credit", "perk", "stats")}
            row.update(id=p, cards=len(s.hand), deck=len(s.deck), bot=p in self.bots, gone=p in self.gone, score=self.score(p))
            rows.append(row)
        out = {
            "phase": self.phase, "turn": None if over else self.current, "day": self.day, "days": DAYS, "first": self.order[self.first], "stair": self.stair,
            "mains": self.mains, "acted": self.acted, "doing": self.todo[0][0] if self.todo else None, "players": rows, "wagon": self.wagon, "offer": self.offer,
            "spots": self.spots, "finds": self.finds, "panes": self.panes, "gates": self.gates, "seq": self.seq, "round": self.round, "last": self.last,
            "winner": self.winner, "left": {"gear": len(self.gear_deck), "relic": len(self.relic_deck)},
        }
        if pid in self.seats:
            s = self.seats[pid]
            out["hand"] = s.hand
            out["pile"] = sorted(s.deck)  # what's in it, but not in what order
        if over:
            out["table"] = self.table()
        return out

    # ------------------------------------------------------------ saving

    def to_dict(self) -> dict:
        return {"version": VERSION, "seats": {p: s.to_dict() for p, s in self.seats.items()}, **{k: getattr(self, k) for k in self.FIELDS}}

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        if data.get("version") != VERSION:
            raise CairnError("That game is from another version")
        g = cls()
        for k in cls.FIELDS:
            setattr(g, k, data[k])
        g.seats = {p: Seat.from_dict(s) for p, s in data["seats"].items()}
        return g

    def copy(self) -> "Game":
        """A quick twin for robots to think with. Every face-down pile in it is blank, so nobody can peek at what comes next."""
        g = object.__new__(Game)
        g.__dict__.update(self.__dict__)
        g.seats = {p: s.copy() for p, s in self.seats.items()}
        for s in g.seats.values():
            s.deck = ["?"] * len(s.deck)
        g.todo = [list(x) for x in self.todo]
        g.wagon = {k: list(v) for k, v in self.wagon.items()}
        g.offer, g.finds, g.panes, g.skips = list(self.offer), dict(self.finds), dict(self.panes), list(self.skips)
        g.spots = {h: dict(x) for h, x in self.spots.items()}
        for k in ("gear_deck", "relic_deck", "crew_deck", "ledge_deck", "gorge_deck", "warden_deck"):
            setattr(g, k, ["?"] * len(getattr(self, k)))
        g.log, g._back, g._rng, g._tally = [], [], None, {}
        g.undoable = False
        return g


assert LAST == max(LAMP) and set(CHOICES) | set(TASKS) | {"gain", "draw", "chill", "credit", "perk", "per", "extra"} >= {
    s[0] for c in CARD.values() for s in c[4]}
