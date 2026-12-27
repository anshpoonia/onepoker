"""Colossus: farms, walking machines and one fallen giant, for 1 to 6 players.

On your turn you use one column of your board, never the one you used last time:
its **top** action (March, Drill, Barter or Work), then its **bottom** action (Refit,
Raise, Build or Enlist) if you can pay with goods lying on territories you control.
Workers and goods stay out on the map, where they can be driven off or taken.

The game ends the moment somebody places a sixth star. Coins decide who wins: those
you hold, plus stars, territories and goods, all multiplied by how well you're liked.

Pure and deterministic given an rng; the room owns the clock. Every public method
either applies a legal move or raises ``ColossusError`` without changing anything.
"""
from __future__ import annotations

import random

from .rules import (AMBITIONS, BLUEPRINTS, BOARDS, BOTTOMS, BUILDINGS, COGS, COST_IN, DECK, DIAL, ENCOUNTERS, GIFTS, GOODS,
                    HEART_WORTH, MAX_FAVOUR, MAX_MIGHT, MAX_WORKERS, PEOPLES, PERKS, STARS, STARS_TO_END, SURVEYS, TOPS,
                    VERSION, talents, tier)
from .world import (DOORS, HEART, HEXES, HOMES, MEETINGS, NEXT, POCKETS, RIVERS, SHORE, STATIONS, YIELDS, distance, name)

BLUE = 4  # the column a blueprint adds
FREE = ("refit", "raise", "build", "enlist")
VALLEY = {h: home for home, hs in POCKETS.items() for h in hs}


class ColossusError(Exception):
    pass


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def words(d: dict) -> str:
    """{"coins": 2, "favour": 1} -> "$2 and 1 favour"."""
    out = []
    for k, n in d.items():
        if not n:
            continue
        out.append(f"${n}" if k == "coins" else plural(n, "combat card") if k == "cards" else plural(n, "worker") if k == "workers"
                   else plural(n, "good") + " of any kind" if k == "any" else {"refit": "a free Refit", "raise": "a free walker",
                   "build": "a free building", "enlist": "a free recruit"}[k] if k in FREE else f"{n} {k}")
    return " and ".join([", ".join(out[:-1]), out[-1]]) if len(out) > 1 else "".join(out)


def is_walker(u: str) -> bool:
    return u[0] == "M"


def is_worker(u: str) -> bool:
    return u[0] == "W"


class Seat:
    """One people, their board and everything they own."""

    FIELDS = ("people", "board", "coins", "might", "favour", "hand", "ambitions", "units", "cogs", "taken", "recruits", "gifts",
              "stars", "wins", "last", "blueprint", "haggled", "stats")

    def __init__(self, people: str, board: str):
        b = BOARDS[board]
        self.people, self.board = people, board
        self.coins, self.might, self.favour = b["coins"], PEOPLES[people]["might"], b["favour"]
        self.hand: list[int] = []
        self.ambitions: list[str] = []
        home = PEOPLES[people]["home"]
        # L is the leader, W1–W8 workers, M0–M3 walkers (the number is the talent it teaches)
        self.units: dict[str, str] = {"L": home, "W1": DOORS[home][0], "W2": DOORS[home][1]}
        self.cogs: list[str] = list(COGS)  # still in the top row
        self.taken: dict[str, int] = {b: 0 for b in BOTTOMS}  # cogs moved down onto each bottom action
        self.recruits: list[str] = []  # bottom actions whose recruit has been enlisted
        self.gifts: list[str] = []  # arrival gifts already taken
        self.stars: list[str] = []
        self.wins = 0
        self.last: int | None = None
        self.blueprint: str | None = None
        self.haggled = False
        self.stats = {"won": 0, "lost": 0, "met": 0}

    @property
    def home(self) -> str:
        return PEOPLES[self.people]["home"]

    @property
    def workers(self) -> list[str]:
        return [u for u in self.units if u[0] == "W"]

    @property
    def walkers(self) -> list[str]:
        return [u for u in self.units if u[0] == "M"]

    def talent(self, key: str) -> bool:
        t = talents(self.people)
        return key in t and f"M{t.index(key)}" in self.units

    def column(self, i: int) -> tuple:
        """(top, bottom, cost now, coins) of a column."""
        top = TOPS[i]
        bottom, cost, _slots, coins = BOARDS[self.board]["columns"][top]
        return top, bottom, cost - self.taken[bottom], coins

    def slots(self, bottom: str) -> int:
        """How many more cogs this bottom action can take."""
        return next(c[2] for c in BOARDS[self.board]["columns"].values() if c[0] == bottom) - self.taken[bottom]

    def better(self, cog: str) -> bool:
        return cog not in self.cogs

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.FIELDS}

    @classmethod
    def from_dict(cls, d: dict) -> "Seat":
        s = cls(d["people"], d["board"])
        for k in cls.FIELDS:
            setattr(s, k, d[k])
        return s

    def copy(self) -> "Seat":
        # robots do this thousands of times while they think, so it's written for speed
        s = object.__new__(Seat)
        d = s.__dict__
        d.update(self.__dict__)
        for k in ("hand", "ambitions", "units", "cogs", "taken", "recruits", "gifts", "stars", "stats"):
            d[k] = d[k].copy()
        return s


class Game:
    FIELDS = ("order", "bots", "turn", "phase", "col", "goods", "buildings", "tokens", "deck", "discard", "blueprints", "offer",
              "march", "fights", "meets", "battle", "battle_n", "todo", "then", "encounters", "meeting", "survey", "rounds",
              "round_no", "winner", "round", "seq", "last_move", "last_yield", "result", "gone", "met_n")

    def __init__(self):
        self.order: list[str] = []
        self.seats: dict[str, Seat] = {}
        self.bots: dict[str, int] = {}
        self.turn = 0
        # pick: choose a column · top: finish its top action (march) · battle · meet · blueprint · gift: a free action
        # bottom · over
        self.phase = "pick"
        self.col: int | None = None  # the column in use this turn
        self.goods: dict[str, dict[str, int]] = {}  # hex -> goods lying there
        self.buildings: dict[str, list] = {}  # hex -> [pid, kind]
        self.tokens: list[str] = list(MEETINGS)  # where there's still somebody to meet
        self.deck: list[int] = []
        self.discard: list[int] = []
        self.blueprints: list[str] = []  # what's left inside the Colossus
        self.offer: list[str] = []
        self.march: dict | None = None  # {"left", "moved", "unit", "steps", "long"}
        self.fights: list[str] = []  # hexes with a battle to come
        self.meets: list[str] = []  # hexes with an encounter to come
        self.battle: dict | None = None  # {"n", "at", "att", "def", "bids": {pid: {"might", "cards"}}, "notes"}
        self.battle_n = 0
        self.todo: list[str] = []  # free actions still to take
        self.then = "bottom"  # what follows once battles, encounters and free actions are done
        self.encounters: list[str] = []
        self.meeting: dict | None = None  # {"id", "at"}
        self.survey = "shore"
        self.rounds = 0
        self.round_no = 1
        self.winner: str | None = None
        self.round = 0  # bumps every turn (stale guard)
        self.seq = 0
        self.last_move: dict | None = None
        self.last_yield: dict | None = None
        self.result: dict | None = None  # the last battle's outcome, for everyone to watch
        self.met_n = 0
        self.gone: list[str] = []
        self.log: list[dict] = []
        self._rng = None
        self._payout = None
        self.plan: list | None = None  # a robot's plan for its turn: [seq it holds at, moves left]

    # ------------------------------------------------------------ setting up

    @classmethod
    def start(cls, ids, *, rng, bots=None, peoples=None, boards=None, rounds=0) -> "Game":
        ids = list(ids)
        if not 1 < len(ids) <= 6 or len(set(ids)) != len(ids):
            raise ColossusError("Colossus needs 2 to 6 players")
        g = cls()
        g._rng = rng
        g.rounds = rounds
        g.bots = {p: k for p, k in (bots or {}).items() if p in ids}
        chosen = {p: k for p, k in (peoples or {}).items() if p in ids and k in PEOPLES}
        if len(set(chosen.values())) != len(chosen):
            raise ColossusError("Two players can't lead the same nation")
        spare = [k for k in PEOPLES if k not in chosen.values()]
        rng.shuffle(spare)
        mats = list(BOARDS)
        rng.shuffle(mats)
        for p in ids:
            g.seats[p] = Seat(chosen.get(p) or spare.pop(), (boards or {}).get(p) or mats.pop())
        first = min(ids, key=lambda p: BOARDS[g.seats[p].board]["order"])
        # play goes round the map, like people sitting at a table
        ring = sorted(ids, key=lambda p: g.seats[p].home)
        k = ring.index(first)
        g.order = ring[k:] + ring[:k]
        g.deck = list(DECK)
        rng.shuffle(g.deck)
        g.blueprints = list(BLUEPRINTS)
        rng.shuffle(g.blueprints)
        g.blueprints = g.blueprints[:len(ids) + 1]
        g.encounters = list(ENCOUNTERS)
        rng.shuffle(g.encounters)
        g.survey = rng.choice(list(SURVEYS))
        secrets = list(AMBITIONS)
        rng.shuffle(secrets)
        for p in g.order:
            s = g.seats[p]
            s.ambitions = [secrets.pop(), secrets.pop()]
            for _ in range(PEOPLES[s.people]["cards"]):
                s.hand.append(g._draw())
        g._say("has the first turn", pid=g.order[0], kind="system")
        g._begin_turn()
        return g

    def _dice(self):
        if self._rng is None:
            self._rng = random.Random()
        return self._rng

    def _draw(self) -> int | None:
        if not self.deck:
            self.deck, self.discard = self.discard, []
            self._dice().shuffle(self.deck)
        return self.deck.pop() if self.deck else None

    # ------------------------------------------------------------ queries

    @property
    def current(self) -> str:
        return self.order[self.turn]

    @property
    def me(self) -> Seat:
        return self.seats[self.current]

    def who_is_at(self, h: str) -> dict[str, list[str]]:
        """{pid: [units]} standing on a hex."""
        out = {}
        for p, s in self.seats.items():
            here = [u for u, at in s.units.items() if at == h]
            if here:
                out[p] = here
        return out

    def ruler(self, h: str) -> str | None:
        """Who controls a territory: whoever stands there, or else whoever has a building there."""
        fallback = None
        for p, s in self.seats.items():
            for u, at in s.units.items():
                if at == h:
                    if u[0] != "W":
                        return p
                    fallback = fallback or p
        if fallback is None and h in self.buildings:
            return self.buildings[h][0]
        return fallback

    def rulers(self) -> dict[str, str]:
        """The whole map at once (much quicker than asking hex by hex)."""
        out = {h: b[0] for h, b in self.buildings.items()}
        big = {}
        for p, s in self.seats.items():
            for u, at in s.units.items():
                if at[0] != "H":
                    if u[0] == "W":
                        out[at] = p
                    else:
                        big[at] = p
        out.update(big)
        return out

    def lands(self, pid) -> list[str]:
        return [h for h, p in self.rulers().items() if p == pid]

    def stores(self, pid, rulers=None) -> dict[str, int]:
        """All the goods a player could spend right now."""
        out = dict.fromkeys(GOODS, 0)
        rulers = rulers or self.rulers()
        for h, g in self.goods.items():
            if rulers.get(h) == pid:
                for k, n in g.items():
                    out[k] += n
        return out

    def neighbours(self, pid) -> list[str]:
        """The players to your left and right."""
        i, n = self.order.index(pid), len(self.order)
        left, right = self.order[(i + 1) % n], self.order[i - 1]
        return [left] if left == right else [left, right]

    def taken_by_others(self, pid) -> set[str]:
        """Every place where somebody else is standing."""
        return {at for p, s in self.seats.items() if p != pid for at in s.units.values()}

    def strangers(self, pid, h) -> list[tuple[str, str]]:
        """Units of other players on a hex, as (pid, unit) pairs."""
        return [(p, u) for p, s in self.seats.items() if p != pid for u, at in s.units.items() if at == h]

    # ------------------------------------------------------------ the room's interface

    def on_clock(self):
        if self.phase == "over":
            return None
        if self.phase == "battle":
            b = self.battle
            left = [p for p in (b["att"], b["def"]) if p not in b["bids"]]
            # both choose at once; a robot doesn't keep anybody waiting
            return next((p for p in left if p in self.bots or p in self.gone), left[0] if left else None)
        return self.current

    def between(self) -> bool:
        return False

    def advance(self, rng) -> None:
        """Nothing is held between turns."""

    def is_playing(self, pid) -> bool:
        return pid in self.seats and pid not in self.gone and pid not in self.bots and self.phase != "over"

    def has_player(self, pid) -> bool:
        return pid in self.seats and pid not in self.gone

    # ------------------------------------------------------------ helpers

    def _say(self, text, kind="action", pid=None, **extra) -> None:
        e = {"text": text, "kind": kind, **extra}
        if pid is not None:
            e["pid"] = pid
        self.log.append(e)

    def _need(self, pid, *phases) -> Seat:
        if self.phase == "over":
            raise ColossusError("The game is over")
        if pid != self.on_clock() and not (self.phase == "battle" and self.battle and pid in (self.battle["att"], self.battle["def"])
                                           and pid not in self.battle["bids"]):
            raise ColossusError("It isn't your turn")
        if self.phase not in phases:
            raise ColossusError({
                "top": "Finish your march first", "battle": "There's a battle to settle first", "meet": "Answer the encounter first",
                "blueprint": "Choose a blueprint first", "gift": "Use what you were given first", "bottom": "You've used your top action",
            }.get(self.phase, "Pick a column first"))
        return self.seats[pid]

    @staticmethod
    def _whole(n, what="number") -> int:
        if not isinstance(n, int) or isinstance(n, bool):
            raise ColossusError(f"That isn't a {what}")
        return n

    @staticmethod
    def _hex(h) -> str:
        if not isinstance(h, str) or h not in HEXES:
            raise ColossusError("That isn't on the map")
        return h

    def _bump(self) -> None:
        self.seq += 1

    def _put(self, h: str, good: str, n: int) -> None:
        if n:
            g = self.goods.setdefault(h, {})
            g[good] = g.get(good, 0) + n
            if g[good] <= 0:
                del g[good]
            if not g:
                del self.goods[h]

    def _gain(self, pid, what: dict) -> dict:
        """Coins, might, favour and cards; returns what was really gained."""
        s = self.seats[pid]
        got = {}
        for k, n in what.items():
            if k == "coins":
                s.coins += n
                got[k] = n
            elif k == "might":
                got[k] = min(n, MAX_MIGHT - s.might)
                s.might += got[k]
            elif k == "favour":
                got[k] = min(n, MAX_FAVOUR - s.favour)
                s.favour += got[k]
            elif k == "cards":
                got[k] = 0
                for _ in range(n):
                    c = self._draw()
                    if c is not None:
                        s.hand.append(c)
                        got[k] += 1
        self._stars(pid)
        return got

    def _lose_favour(self, pid, n) -> int:
        s = self.seats[pid]
        n = min(n, s.favour)
        s.favour -= n
        return n

    # ------------------------------------------------------------ stars, and the end

    def _star(self, pid, key) -> None:
        s = self.seats[pid]
        if self.phase == "over" or (key != "battle" and key in s.stars) or (key == "battle" and s.stars.count("battle") >= 2):
            return
        s.stars.append(key)
        self._say(f"earns a star: {STARS[key].lower()} ({len(s.stars)} of {STARS_TO_END})", pid=pid, kind="star")
        if len(s.stars) >= STARS_TO_END:
            self._finish()

    def _stars(self, pid) -> None:
        s = self.seats[pid]
        if not s.cogs:
            self._star(pid, "refit")
        if len(s.walkers) == 4:
            self._star(pid, "raise")
        if len(s.recruits) == 4:
            self._star(pid, "enlist")
        if len(s.workers) == MAX_WORKERS:
            self._star(pid, "workers")
        if s.favour >= MAX_FAVOUR:
            self._star(pid, "favour")
        if s.might >= MAX_MIGHT:
            self._star(pid, "might")
        if sum(1 for b in self.buildings.values() if b[0] == pid) == 4:
            self._star(pid, "build")

    def _finish(self) -> None:
        self.phase = "over"
        self.march = self.battle = self.meeting = None
        self.fights, self.meets, self.todo, self.offer = [], [], [], []
        table = self.table()
        self.winner = table[0]["id"]
        self._say(f"wins with ${table[0]['total']}", pid=self.winner, kind="win")

    def score(self, pid, rulers=None) -> dict:
        """What a player's position is worth if the game ended now."""
        s = self.seats[pid]
        per_star, per_land, per_pair = tier(s.favour)
        rulers = rulers or self.rulers()
        lands = sum(HEART_WORTH if h == HEART else 1 for h, p in rulers.items() if p == pid)
        goods = sum(self.stores(pid, rulers).values())
        built = self.survey_count(pid)
        row = {"id": pid, "coins": s.coins, "stars": len(s.stars), "lands": lands, "goods": goods, "built": built,
               "per": [per_star, per_land, per_pair], "from_stars": per_star * len(s.stars), "from_lands": per_land * lands,
               "from_goods": per_pair * (goods // 2), "from_survey": SURVEYS[self.survey][2][built]}
        row["total"] = row["coins"] + row["from_stars"] + row["from_lands"] + row["from_goods"] + row["from_survey"]
        return row

    def table(self) -> list[dict]:
        """Everyone's score, best first. Ties go to favour, then stars, then might."""
        rulers = self.rulers()
        rows = [self.score(p, rulers) for p in self.order]
        return sorted(rows, key=lambda r: (-r["total"], -self.seats[r["id"]].favour, -r["stars"], -self.seats[r["id"]].might,
                                           self.order.index(r["id"])))

    def survey_count(self, pid) -> int:
        mine = [h for h, b in self.buildings.items() if b[0] == pid]
        k = self.survey
        if k == "shore":
            return sum(h in SHORE for h in mine)
        if k == "rails":
            return sum(h in STATIONS or any(n in STATIONS for n in NEXT[h]) for h in mine)
        if k == "variety":
            return len({HEXES[h] for h in mine})
        if k == "middle":
            return sum(distance(h, HEART) <= 2 for h in mine)
        if k == "beyond":
            return sum(h not in POCKETS[self.seats[pid].home] for h in mine)
        return max(self._clusters(mine), default=0)

    @staticmethod
    def _clusters(hexes) -> list[int]:
        left, out = set(hexes), []
        while left:
            todo, n = [left.pop()], 0
            while todo:
                n += 1
                near = [x for x in NEXT[todo.pop()] if x in left]
                left.difference_update(near)
                todo += near
            out.append(n)
        return out

    def placings(self) -> list[str]:
        return [r["id"] for r in self.table()]

    # ------------------------------------------------------------ whose turn, which column

    def _begin_turn(self) -> None:
        self.round += 1
        self.phase = "pick"
        self.col = None
        self.march = self.meeting = None
        self.fights, self.meets, self.todo, self.offer = [], [], [], []
        self.then = "bottom"
        self.me.haggled = False

    def _end_turn(self) -> None:
        if self.phase == "over":
            return
        self.me.last = self.col
        self.turn += 1
        if self.turn == len(self.order):
            self.turn = 0
            self.round_no += 1
            if self.rounds and self.round_no > self.rounds:
                self.round_no = self.rounds
                self._say(f"Round {self.rounds} is done, and so is the game", kind="system")
                self._finish()
                return
        self._begin_turn()

    def columns(self, pid) -> list[int]:
        """The columns a player may use now: any but the last one, unless they're stubborn."""
        s = self.seats[pid]
        return [i for i in range(4 + bool(s.blueprint)) if i != s.last or s.people == "high"]

    def _use(self, pid, col) -> Seat:
        """Check that a column may be used this turn."""
        s = self.seats[pid]
        if col not in self.columns(pid):
            raise ColossusError("You used that column last turn")
        return s

    def _top(self, pid, action) -> Seat:
        self._need(pid, "pick")
        return self._use(pid, TOPS.index(action))

    def _after_top(self) -> None:
        """Top action done. Move on to whatever the turn still holds."""
        if self.phase == "over":
            return
        if self.fights:
            self._start_battle()
            return
        me = self.current
        while self.meets:
            h = self.meets.pop(0)
            greeters = [u for u, at in self.me.units.items() if at == h and (u == "L" or (u[0] == "W" and self.me.people == "thorn"))]
            if h in self.tokens and greeters:
                self._start_meeting(h)
                return
        if self.me.blueprint is None and self.me.units["L"] == HEART and self.blueprints:
            self.phase = "blueprint"
            self.offer = list(self.blueprints)
            return
        while self.todo:
            if self.can_do(me, self.todo[0]):
                self.phase = "gift"
                return
            self._say(f"has no use for {words({self.todo.pop(0): 1})}", pid=me)
        if self.col == BLUE and self.then == "bottom":
            self.then = "end"
            self._start_march(1, long=True)
            if self.movable(me):
                return
            self.march = None
        self.phase = "bottom"
        if self.then == "end":
            self.then = "done"
        if (self.then == "done" or not self.bottom_ready(me)) and not self.ambitions_met(me):
            self._end_turn()

    def skip(self, pid) -> None:
        """Pass on whatever is being offered: the top action, a free action, the bottom action."""
        if self.phase == "pick":
            raise ColossusError("Pick a column first")
        self._need(pid, "top", "gift", "bottom")
        if self.phase == "top":
            self._end_march()
        elif self.phase == "gift":
            self.todo.pop(0)
            self._after_top()
        else:
            self._end_turn()
        self._bump()

    def rest(self, pid, col) -> None:
        """Use a column without doing anything in it: a wasted turn, but sometimes all there is."""
        self._need(pid, "pick")
        self._use(pid, self._whole(col, "column"))
        self.col = col
        self._say("lets the turn go by", pid=pid)
        self._end_turn()
        self._bump()

    @staticmethod
    def _afford(s: Seat, cost: dict) -> None:
        """Check coins, might and favour before anything is touched."""
        if any(getattr(s, k) < n for k, n in cost.items()):
            raise ColossusError(f"That costs {words(cost)}")

    @staticmethod
    def _pay_simple(s: Seat, cost: dict) -> None:
        for k, n in cost.items():
            setattr(s, k, getattr(s, k) - n)

    # ------------------------------------------------------------ march

    def reach(self, pid, unit, rulers=None, others=None) -> list[str]:
        """Where a unit could go in a single step."""
        s = self.seats[pid]
        at = s.units[unit]
        big = unit[0] != "W"
        out: list[str] = []
        if at in HOMES:
            out += DOORS[at]
        else:
            ford = PEOPLES[s.people]["ford"] if big and s.talent("ford") else ()
            for n in NEXT[at]:
                if frozenset((at, n)) in RIVERS and HEXES[n] not in ford:
                    continue
                out.append(n)
            rails = self._rails(s, pid, big, rulers)
            if at in rails:
                out += rails
        if big:
            if s.talent("caravan") and (at in HOMES or HEXES[at] == "village"):
                own = rulers or self.rulers()
                spots = [h for h in own if own[h] == pid and HEXES[h] == "village"]
                if at in HOMES or at in spots:
                    out += [*spots, s.home]
            if s.talent("shortcut") and at in HEXES and HEXES[at] == "woods":
                own = rulers or self.rulers()
                out += [h for h in HEXES if HEXES[h] == "woods" and own.get(h, pid) == pid]
        ferry = big and s.talent("ferry")
        if not big and others is None:
            others = self.taken_by_others(pid)
        seen = {at}
        good = []
        for h in out:
            if h in seen or (HEXES.get(h) == "lake" and not ferry):
                continue
            seen.add(h)
            if not big and h in others:
                continue  # workers don't walk into other people's territory
            good.append(h)
        return good

    def _rails(self, s: Seat, pid, big, rulers) -> list[str]:
        out = list(STATIONS) + [h for h, b in self.buildings.items() if b == [pid, "depot"] and h not in STATIONS]
        if big and s.talent("passes"):
            own = rulers or self.rulers()
            out += [h for h in own if own[h] == pid and HEXES[h] == "hills" and h not in out]
        return out

    def _stride(self, s: Seat, unit, long) -> int:
        return (2 if long else 1) + (1 if unit[0] != "W" and s.talent("stride") else 0)

    def _may_move(self, pid, unit) -> bool:
        s, m = self.seats[pid], self.march
        if s.units[unit] in self.fights:
            return False
        if m is None:
            return 0 in self.columns(pid)
        return m["steps"] > 0 if unit == m["unit"] else m["left"] > 0 and unit not in m["moved"]

    def movable(self, pid) -> dict[str, list[str]]:
        """{unit: [hexes]} for the march as it stands."""
        if self.phase == "pick":
            if 0 not in self.columns(pid):
                return {}
            left, moved, last, steps, long = 2 + self.seats[pid].better("march"), [], None, 0, False
        elif self.march:
            m = self.march
            left, moved, last, steps, long = m["left"], m["moved"], m["unit"], m["steps"], m["long"]
        else:
            return {}
        rulers, others = self.rulers(), self.taken_by_others(pid)
        out, same = {}, {}
        for u, at in self.seats[pid].units.items():
            if u == last:
                if steps <= 0:
                    continue
            elif u in moved or left <= 0:
                continue
            if at in self.fights:
                continue  # facing an enemy: nobody leaves until that's settled
            twin = (u[0] == "W", at)  # one worker can go exactly where the next one can
            if twin not in same:
                same[twin] = self.reach(pid, u, rulers, others)
            if same[twin]:
                out[u] = same[twin]
        return out

    def _start_march(self, n, long=False) -> None:
        self.phase = "top"
        self.march = {"left": n, "moved": [], "unit": None, "steps": 0, "long": long}

    def move(self, pid, unit, to, goods=None, riders=None) -> None:
        """One step of a march. The same unit may carry on for free while it has strides left."""
        s = self._need(pid, "pick", "top")
        fresh = self.phase == "pick"
        if fresh:
            self._use(pid, 0)
        if not isinstance(unit, str) or unit not in s.units:
            raise ColossusError("You have no such unit out there")
        if not isinstance(to, str) or (to not in HEXES and to != s.home):
            raise ColossusError("That isn't on the map")
        if not self._may_move(pid, unit):
            raise ColossusError("That unit can't move any more")
        if to not in self.reach(pid, unit):
            raise ColossusError(f"It can't get to {name(to)} in one step")
        at = s.units[unit]
        load = self._load(at, goods)
        riders = self._riders(s, unit, at, riders)
        # ---- everything is legal: go
        if fresh:
            self.col = 0
            self._start_march(2 + s.better("march"))
        m = self.march
        if m["unit"] != unit:
            m["left"] -= 1
            m["moved"].append(unit)
            m["unit"] = unit
            m["steps"] = self._stride(s, unit, m["long"])
        m["steps"] -= 1
        for u in (unit, *riders):
            s.units[u] = to
        if to in HOMES:
            load = {}  # goods stay on the map
        for k, n in load.items():
            self._put(at, k, -n)
            self._put(to, k, n)
        self.last_move = {"n": self.seq + 1, "pid": pid, "unit": unit, "riders": riders, "from": at, "to": to, "goods": load}
        self._arrive(pid, unit, to)
        if self.phase != "over":
            spent = m["steps"] <= 0 and (m["left"] <= 0 or len(m["moved"]) == len(s.units))
            if spent or not self.movable(pid):
                self._end_march()
        self._bump()

    def _load(self, at, goods) -> dict[str, int]:
        if goods in (None, {}):
            return {}
        if not isinstance(goods, dict) or any(k not in GOODS for k in goods):
            raise ColossusError("Those aren't goods")
        here = self.goods.get(at, {})
        out = {}
        for k, n in goods.items():
            if self._whole(n) < 0 or n > here.get(k, 0):
                raise ColossusError(f"There isn't that much {k} here")
            if n:
                out[k] = n
        return out

    def _riders(self, s: Seat, unit, at, riders) -> list[str]:
        if riders in (None, []):
            return []
        if not isinstance(riders, list) or len(riders) > MAX_WORKERS or any(not isinstance(r, str) for r in riders):
            raise ColossusError("Those aren't workers")
        if not (is_walker(unit) or (unit == "L" and s.people == "wind")):
            raise ColossusError("Only walkers can carry workers")
        if len(set(riders)) != len(riders) or any(not is_worker(r) or s.units.get(r) != at for r in riders):
            raise ColossusError("Those workers aren't here")
        return list(riders)

    def _arrive(self, pid, unit, to) -> None:
        """Whatever a unit walks into."""
        s = self.seats[pid]
        others = self.strangers(pid, to)
        if others and unit[0] != "W":
            if any(u[0] != "W" for _, u in others):
                if to not in self.fights:
                    self.fights.append(to)
                self.march["steps"] = 0
            else:
                self._drive_off(pid, to)
        if to in self.tokens and (unit == "L" or s.people == "thorn") and to not in self.meets:
            self.meets.append(to)
            if unit == "L":
                self.march["steps"] = 0

    def _drive_off(self, pid, h) -> None:
        """Everyone else's workers on a hex go home, and it costs the goodwill you'd expect."""
        n = 0
        for p, u in self.strangers(pid, h):
            self.seats[p].units[u] = self.seats[p].home
            n += 1
            whose = p
        if not n:
            return
        lost = 0 if self.seats[pid].talent("order") else self._lose_favour(pid, n)
        self._say(f"drives {plural(n, 'worker')} of {{{whose}}} off {name(h)}" + (f" and loses {lost} favour" if lost else ""),
                  pid=pid, kind="battle", hex=h)

    def _end_march(self) -> None:
        m, self.march = self.march, None
        if m["moved"] or m["long"]:
            if m["moved"]:
                self._say(f"marches with {plural(len(m['moved']), 'unit')}", pid=self.current)
        self._after_top()

    def wages(self, pid) -> None:
        """Instead of marching: stay put and earn."""
        s = self._top(pid, "march")
        self.col = 0
        n = 1 + s.better("wages")
        self._gain(pid, {"coins": n})
        self._say(f"stays put and earns ${n}", pid=pid)
        self._after_top()
        self._bump()

    # ------------------------------------------------------------ drill, barter, work

    def _has(self, pid, kind) -> str | None:
        return next((h for h, b in self.buildings.items() if b == [pid, kind]), None)

    def drill(self, pid, take) -> None:
        s = self._top(pid, "drill")
        if take not in ("might", "cards"):
            raise ColossusError("Drill for might, or for combat cards")
        self._afford(s, {"coins": 1})
        self.col = 1
        s.coins -= 1
        what = {"might": 2 + s.better("might")} if take == "might" else {"cards": 1 + s.better("cards")}
        if self._has(pid, "bell"):
            what["favour"] = 1
        self._say(f"drills: {words(self._gain(pid, what)) or 'nothing more to gain'}", pid=pid)
        self._after_top()
        self._bump()

    def _placing(self, pid, goods, at, n) -> list[tuple[str, str]]:
        """Check n goods of choice, each put down where one of your workers stands."""
        spots = self.worker_spots(pid)
        if not isinstance(goods, list) or len(goods) != n or any(g not in GOODS for g in goods if isinstance(g, str)) \
                or any(not isinstance(g, str) for g in goods):
            raise ColossusError(f"Choose {plural(n, 'good')}")
        if isinstance(at, str):
            at = [at] * n
        if not isinstance(at, list) or len(at) != n or any(not isinstance(h, str) or h not in spots for h in at):
            raise ColossusError("Goods go where one of your workers stands")
        return list(zip(goods, at))

    def worker_spots(self, pid) -> list[str]:
        s = self.seats[pid]
        return sorted({at for u, at in s.units.items() if u[0] == "W" and at in HEXES and HEXES[at] != "lake"})

    def barter(self, pid, take, goods=None, at=None) -> None:
        s = self._top(pid, "barter")
        if take not in ("goods", "favour"):
            raise ColossusError("Barter for two goods, or for favour")
        self._afford(s, {"coins": 1})
        puts = self._placing(pid, goods, at, 2) if take == "goods" else []
        self.col = 2
        s.coins -= 1
        for g, h in puts:
            self._put(h, g, 1)
        if puts:
            self._say(f"barters for {' and '.join(g for g, _ in puts)}", pid=pid)
            self.last_yield = {"n": self.seq + 1, "pid": pid, "at": {h: 1 for _, h in puts}}
        else:
            got = self._gain(pid, {"favour": 1 + s.better("favour")})
            self._say(f"barters for {words(got) or 'nothing more to gain'}", pid=pid)
        if self._has(pid, "smithy"):
            self._gain(pid, {"might": 1})
        self._after_top()
        self._bump()

    def work_cost(self, s: Seat) -> dict:
        """The more workers there are out, the more it takes to keep them going."""
        n = len(s.workers)
        return {k: 1 for k, least in (("might", 4), ("favour", 6), ("coins", 8)) if n >= least}

    def sites(self, pid) -> dict[str, int]:
        """Every territory a player's workers could work, and what it would yield."""
        s = self.seats[pid]
        out: dict[str, int] = {}
        for u, at in s.units.items():
            if u[0] == "W" and HEXES.get(at) in YIELDS:
                out[at] = out.get(at, 0) + 1
        mill = self._has(pid, "mill")
        if mill and HEXES[mill] in YIELDS and self.ruler(mill) == pid:
            out[mill] = out.get(mill, 0) + 1
        return out

    def work_limit(self, s: Seat) -> int:
        return 2 + s.better("work")

    def work(self, pid, at, hands=None) -> None:
        """Work up to two territories (three with the cog moved), and the mill on top of that."""
        s = self._top(pid, "work")
        sites = self.sites(pid)
        if not isinstance(at, list) or not at or any(not isinstance(h, str) or h not in sites for h in at) or len(set(at)) != len(at):
            raise ColossusError("Choose territories where your workers stand")
        mill = self._has(pid, "mill")
        if len([h for h in at if h != mill]) > self.work_limit(s):
            raise ColossusError(f"You can work {plural(self.work_limit(s), 'territory', 'territories')} at a time")
        if hands is not None and self._whole(hands) < 0:
            raise ColossusError("That isn't a number of workers")
        cost = self.work_cost(s)
        self._afford(s, cost)
        self.col = 3
        self._pay_simple(s, cost)
        got: dict[str, int] = {}
        yields: dict[str, int] = {}
        room = MAX_WORKERS - len(s.workers)
        if hands is not None:
            room = min(room, hands)
        for h in at:
            n = sites[h]
            kind = YIELDS[HEXES[h]]
            if kind == "worker":
                n = min(n, room)
                room -= n
                self._add_workers(s, h, n)
            else:
                self._put(h, kind, n)
            if n:
                got[kind] = got.get(kind, 0) + n
                yields[h] = n
        self.last_yield = {"n": self.seq + 1, "pid": pid, "at": yields}
        if s.people == "reed" and any(h in SHORE for h in at):
            self._gain(pid, {"might": 1})
        said = words({"workers" if k == "worker" else k: n for k, n in got.items()}) or "nothing"
        self._say(f"works the land for {said}" + (f", at a cost of {words(cost)}" if cost else ""), pid=pid)
        self._stars(pid)
        self._after_top()
        self._bump()

    def _add_workers(self, s: Seat, h, n) -> int:
        free = [f"W{i}" for i in range(1, MAX_WORKERS + 1) if f"W{i}" not in s.units][:n]
        for u in free:
            s.units[u] = h
        return len(free)

    # ------------------------------------------------------------ the blueprint's own action

    def invent(self, pid, goods=None, at=None) -> None:
        """The top action of a blueprint: pay once, gain once."""
        s = self._need(pid, "pick")
        if s.blueprint is None:
            raise ColossusError("You have no blueprint")
        self._use(pid, BLUE)
        title, cost, gain = BLUEPRINTS[s.blueprint]
        self._afford(s, cost)
        puts = self._gift_goods(pid, gain, goods, at)
        self.col = BLUE
        self._pay_simple(s, cost)
        self._say(f"starts up the {title.lower()}" + (f" for {words(cost)}" if cost else "") + f": {words(gain)}", pid=pid)
        self._receive(pid, gain, puts)
        self._after_top()
        self._bump()

    def ride(self, pid) -> None:
        """Go straight to a blueprint's bottom action, the long march."""
        s = self._need(pid, "pick")
        if s.blueprint is None:
            raise ColossusError("You have no blueprint")
        self._use(pid, BLUE)
        self.col = BLUE
        self._after_top()
        self._bump()

    def _gift_goods(self, pid, gain, goods, at) -> list[tuple[str, str]]:
        """Where the goods in a gain will lie: next to a worker, or at the leader's feet."""
        fixed = [k for k in GOODS for _ in range(gain.get(k, 0))]
        free = gain.get("any", 0)
        if not fixed and not free and not gain.get("workers"):
            return []
        spots = self.gift_spots(pid)
        if at is None and spots:
            at = spots[0]
        if not spots or not isinstance(at, str) or at not in spots:
            raise ColossusError("Choose where it should be put down")
        if free:
            if not isinstance(goods, list) or len(goods) != free or any(not isinstance(g, str) or g not in GOODS for g in goods):
                raise ColossusError(f"Choose {plural(free, 'good')}")
            fixed += goods
        return [(g, at) for g in fixed] or [("", at)]

    def gift_spots(self, pid) -> list[str]:
        if self.phase == "meet" and self.meeting:
            return [self.meeting["at"]]
        spots = self.worker_spots(pid)
        return spots or [h for h in self.lands(pid) if HEXES[h] != "lake"]

    def _receive(self, pid, gain, puts) -> None:
        s = self.seats[pid]
        if puts and gain.get("workers"):
            self._add_workers(s, puts[0][1], gain["workers"])
        for g, h in puts:
            if g:
                self._put(h, g, 1)
        if puts:
            self.last_yield = {"n": self.seq + 1, "pid": pid, "at": {puts[0][1]: len([g for g, _ in puts if g]) + gain.get("workers", 0)}}
        self._gain(pid, {k: n for k, n in gain.items() if k in ("coins", "might", "favour", "cards")})
        if self.phase != "over":
            for k in FREE:
                self.todo += [k] * gain.get(k, 0)

    # ------------------------------------------------------------ battles

    def fighters(self, pid, h) -> list[str]:
        return [u for u, at in self.seats[pid].units.items() if at == h and u[0] != "W"]

    def card_limit(self, pid) -> int:
        """One combat card for each leader or walker in the battle."""
        b = self.battle
        n = len(self.fighters(pid, b["at"]))
        if pid == b["def"] and self.seats[b["att"]].talent("ambush"):
            n -= 1
        return max(0, min(n, len(self.seats[pid].hand)))

    def edge(self, pid, h, defending) -> int:
        """Strength that doesn't have to be paid for."""
        s = self.seats[pid]
        n = 0
        if s.talent("mist") and (h in SHORE or HEXES[h] == "lake"):
            n += 2
        if s.talent("dugin") and defending:
            n += 3
        return n

    def _start_battle(self) -> None:
        while self.fights:
            h = self.fights.pop(0)
            me = self.current
            foe = next((p for p, u in self.strangers(me, h) if u[0] != "W"), None)
            if foe and self.fighters(me, h):
                break
        else:
            self._after_top()
            return
        self.battle_n += 1
        notes = []
        for p, q in ((me, foe), (foe, me)):
            s, t = self.seats[p], self.seats[q]
            if s.talent("press"):
                n = min(1, t.might)
                t.might -= n
                self._gain(p, {"might": 1})
                notes.append([p, "press", n])
            if s.talent("signal"):
                self._gain(p, {"cards": 1})
                notes.append([p, "signal", 1])
        if self.phase == "over":
            return
        self.phase = "battle"
        self.battle = {"n": self.battle_n, "at": h, "att": me, "def": foe, "bids": {}, "notes": notes}
        self._say(f"attacks {{{foe}}} at {name(h)}", pid=me, kind="battle", hex=h)

    def fight(self, pid, might, cards) -> None:
        """Dial might and slip combat cards behind it. Nobody sees anything until both are in."""
        s = self._need(pid, "battle")
        might = self._whole(might, "number")
        if not 0 <= might <= min(DIAL, s.might):
            raise ColossusError(f"Choose between 0 and {min(DIAL, s.might)}")
        if not isinstance(cards, list) or any(not isinstance(c, int) or isinstance(c, bool) for c in cards):
            raise ColossusError("Those aren't combat cards")
        hand = list(s.hand)
        for c in cards:
            if c not in hand:
                raise ColossusError("You don't have that card")
            hand.remove(c)
        if len(cards) > self.card_limit(pid):
            raise ColossusError(f"You can play {plural(self.card_limit(pid), 'card')} here")
        b = self.battle
        b["bids"][pid] = {"might": might, "cards": sorted(cards, reverse=True)}
        if len(b["bids"]) == 2:
            self._settle()
        self._bump()

    def _settle(self) -> None:
        b, self.battle = self.battle, None
        self.phase = "top"  # anything won below may be a sixth star, and that ends it on the spot
        h, att, dfn = b["at"], b["att"], b["def"]
        sides = {}
        for p in (att, dfn):
            bid, s = b["bids"][p], self.seats[p]
            extra = self.edge(p, h, p == dfn)
            sides[p] = {"might": bid["might"], "cards": bid["cards"], "edge": extra, "total": bid["might"] + sum(bid["cards"]) + extra}
            s.might -= bid["might"]
            for c in bid["cards"]:
                s.hand.remove(c)
                self.discard.append(c)
        won = att if sides[att]["total"] >= sides[dfn]["total"] else dfn
        lost = dfn if won == att else att
        self.result = {"n": b["n"], "at": h, "att": att, "def": dfn, "sides": sides, "winner": won, "notes": b["notes"]}
        w, x = self.seats[won], self.seats[lost]
        w.stats["won"] += 1
        w.wins += 1
        x.stats["lost"] += 1
        self._say(f"beats {{{lost}}} at {name(h)}, {sides[won]['total']} to {sides[lost]['total']}", pid=won, kind="take", hex=h)
        # the losers go; workers who were caught up in it go with them
        back = self._refuge(lost, h)
        workers = 0
        for u, at in x.units.items():
            if at == h:
                workers += u[0] == "W"
                x.units[u] = back
        if workers and won == att and not w.talent("order"):
            n = self._lose_favour(won, workers)
            if n:
                self._say(f"loses {n} favour for driving off {plural(workers, 'worker')}", pid=won)
        self._star(won, "battle")
        if self.phase == "over":
            return
        if sides[lost]["might"] or sides[lost]["cards"]:
            self._gain(lost, {"cards": 1})
        if w.people == "ember" and sides[won]["might"]:
            self._gain(won, {"might": (sides[won]["might"] + 1) // 2})
        if w.talent("ransom"):
            self._gain(won, {"coins": 3})
        self._after_top()

    def _refuge(self, pid, h) -> str:
        s = self.seats[pid]
        if s.talent("scatter"):
            own = [x for x in self.lands(pid) if x != h and HEXES[x] != "lake" and not self.strangers(pid, x)]
            if own:
                return min(own, key=lambda x: (distance(x, h), x))
        return s.home

    # ------------------------------------------------------------ encounters and blueprints

    def _start_meeting(self, h) -> None:
        self.tokens.remove(h)
        if not self.encounters:
            self.encounters = list(ENCOUNTERS)
            self._dice().shuffle(self.encounters)
        self.meeting = {"id": self.encounters.pop(), "at": h}
        self.phase = "meet"
        self.met_n += 1
        self.me.stats["met"] += 1
        self._say(f"meets somebody at {name(h)}: {ENCOUNTERS[self.meeting['id']][0]}", pid=self.current, kind="meet", hex=h)

    def answers(self, pid) -> list[bool]:
        """Which of an encounter's three answers can be afforded."""
        s = self.seats[pid]
        return [all(getattr(s, k) >= n for k, n in pay.items()) for _, pay, _ in ENCOUNTERS[self.meeting["id"]][3]]

    def meet(self, pid, option, goods=None) -> None:
        s = self._need(pid, "meet")
        if self._whole(option, "choice") not in (0, 1, 2):
            raise ColossusError("Choose one of the three")
        said, pay, gain = ENCOUNTERS[self.meeting["id"]][3][option]
        if not self.answers(pid)[option]:
            raise ColossusError(f"That costs {words(pay)}")
        puts = self._gift_goods(pid, gain, goods, self.meeting["at"])
        self._pay_simple(s, pay)
        self.meeting = None
        self._say(f"chooses “{said}”: {words(gain)}" + (f" for {words(pay)}" if pay else ""), pid=pid, kind="meet")
        self._receive(pid, gain, puts)
        self._after_top()
        self._bump()

    def choose_blueprint(self, pid, which) -> None:
        s = self._need(pid, "blueprint")
        if not isinstance(which, str) or which not in self.offer:
            raise ColossusError("Choose one of the blueprints")
        s.blueprint = which
        self.blueprints.remove(which)
        self.offer = []
        self._say(f"climbs into the Colossus and brings out a blueprint: {BLUEPRINTS[which][0]}", pid=pid, kind="star")
        self._after_top()
        self._bump()

    # ------------------------------------------------------------ bottom actions

    def can_do(self, pid, action) -> bool:
        """Is there anything left for this action to do (cost aside)?"""
        s = self.seats[pid]
        if action == "refit":
            return bool(s.cogs)
        if action == "raise":
            return len(s.walkers) < 4 and bool(self.worker_spots(pid))
        if action == "build":
            return bool(self.building_spots(pid)) and len(self.kinds_left(pid)) > 0
        return len(s.recruits) < 4

    def kinds_left(self, pid) -> list[str]:
        have = {b[1] for b in self.buildings.values() if b[0] == pid}
        return [k for k in BUILDINGS if k not in have]

    def building_spots(self, pid) -> list[str]:
        return [h for h in self.worker_spots(pid) if h not in self.buildings and h != HEART]

    def missing(self, pid, col, stores=None) -> int:
        """How many goods short a player is for a column's bottom action, after haggling."""
        s = self.seats[pid]
        _top, bottom, cost, _coins = s.column(col)
        have = (stores or self.stores(pid))[COST_IN[bottom]]
        short = max(0, cost - have)
        if short and s.people == "lamp" and not s.haggled and s.coins > 0:
            short -= 1
        return short

    def bottom_ready(self, pid) -> bool:
        return self.col is not None and self.col < 4 and not self.missing(pid, self.col)

    def _bottom(self, pid, action, free) -> Seat:
        """Check that this bottom action may be taken now; ``free`` when it was a gift."""
        s = self._need(pid, *(("gift",) if free else ("pick", "bottom")))
        if free:
            if self.todo[0] != action:
                raise ColossusError(f"You were given {words({self.todo[0]: 1})}")
            return s
        col = next(i for i in range(4) if s.column(i)[1] == action)
        if self.phase == "pick":
            self._use(pid, col)
        elif col != self.col:
            raise ColossusError("That's in another column")
        if self.missing(pid, col):
            raise ColossusError(f"You need {s.column(col)[2]} {COST_IN[action]} on territories you control")
        return s

    def _plan_payment(self, pid, action, pay) -> tuple[dict[str, int], int]:
        """Where each good comes from: as asked, or from the most exposed territories first."""
        s = self.seats[pid]
        col = next(i for i in range(4) if s.column(i)[1] == action)
        cost, good = s.column(col)[2], COST_IN[action]
        rulers = self.rulers()
        piles = {h: g[good] for h, g in self.goods.items() if g.get(good) and rulers.get(h) == pid}
        bought = max(0, cost - sum(piles.values()))
        need = cost - bought
        if pay not in (None, {}):
            if not isinstance(pay, dict) or any(h not in piles or self._whole(n) < 0 or n > piles[h] for h, n in pay.items()) \
                    or sum(pay.values()) != need:
                raise ColossusError(f"Choose {need} {good} from territories you control")
            return {h: n for h, n in pay.items() if n}, bought

        def exposed(h):
            guards = sum(1 for u, at in s.units.items() if at == h)
            danger = sum(1 for n in NEXT[h] if rulers.get(n, pid) != pid)
            return (guards - danger, -distance(h, s.home), h)
        out = {}
        for h in sorted(piles, key=exposed):
            n = min(need, piles[h])
            if n:
                out[h] = n
                need -= n
        return out, bought

    def _next_after_bottom(self, free) -> None:
        if self.phase != "over":
            if free:
                self.phase = "top"
                self._after_top()
            elif self.ambitions_met(self.current):
                self.phase, self.then = "bottom", "done"  # one last chance to show it
            else:
                self._end_turn()
        self._bump()

    def _bottom_open(self) -> None:
        if self.phase == "bottom" and self.then == "done":
            raise ColossusError("You've used your bottom action")

    def refit(self, pid, cog, onto, pay=None, free=False) -> None:
        """Move a cog down: its top action gets stronger, a bottom action gets cheaper."""
        self._bottom_open()
        s = self._bottom(pid, "refit", free)
        idle = not s.cogs and cog is None  # nothing left to move, but the coins are still good
        if not idle:
            if not isinstance(cog, str) or cog not in s.cogs:
                raise ColossusError("Choose a cog from your top row")
            if not isinstance(onto, str) or onto not in BOTTOMS or s.slots(onto) < 1:
                raise ColossusError("That action can't take another cog")
        plan = None if free else self._plan_payment(pid, "refit", pay)
        self._settle_up(pid, "refit", free, plan)
        if not idle:
            s.cogs.remove(cog)
            s.taken[onto] += 1
        self._say("refits" + (f": better {cog}, cheaper {onto}" if not idle else ""), pid=pid)
        self._wrap(pid, free)

    def raise_walker(self, pid, at, talent, pay=None, free=False) -> None:
        """Put a walker down beside one of your workers. All of your big units learn its talent."""
        self._bottom_open()
        s = self._bottom(pid, "raise", free)
        idle = len(s.walkers) == 4 and at is None
        if not idle:
            if at not in self.worker_spots(pid) if isinstance(at, str) else True:
                raise ColossusError("A walker is raised where one of your workers stands")
            if self._whole(talent, "talent") not in range(4) or f"M{talent}" in s.units:
                raise ColossusError("Choose a talent you haven't learnt yet")
        plan = None if free else self._plan_payment(pid, "raise", pay)
        self._settle_up(pid, "raise", free, plan)
        if not idle:
            s.units[f"M{talent}"] = at
            self.last_yield = {"n": self.seq + 1, "pid": pid, "at": {at: 1}}
            self._say(f"raises a {PEOPLES[s.people]['walker']} at {name(at)}: {self.talent_name(s, talent)}", pid=pid, hex=at, kind="take")
        else:
            self._say("oils the walkers", pid=pid)
        self._wrap(pid, free)

    @staticmethod
    def talent_name(s: Seat, i: int) -> str:
        key = talents(s.people)[i]
        return {"ford": "Ford", "stride": "Long stride"}.get(key) or PEOPLES[s.people]["talents"][key][0]

    def build(self, pid, at, kind, pay=None, free=False) -> None:
        self._bottom_open()
        self._bottom(pid, "build", free)
        idle = not self.kinds_left(pid) and at is None
        if not idle:
            if not isinstance(at, str) or at not in self.building_spots(pid):
                raise ColossusError("Build where one of your workers stands and nothing is built yet")
            if not isinstance(kind, str) or kind not in self.kinds_left(pid):
                raise ColossusError("Choose a building you haven't built yet")
        plan = None if free else self._plan_payment(pid, "build", pay)
        self._settle_up(pid, "build", free, plan)
        if not idle:
            self.buildings[at] = [pid, kind]
            self._say(f"builds a {BUILDINGS[kind][0].lower()} at {name(at)}", pid=pid, hex=at, kind="take")
        else:
            self._say("mends the roofs", pid=pid)
        self._wrap(pid, free)

    def enlist(self, pid, onto, gift, pay=None, free=False) -> None:
        """Take a recruit off a bottom action: a gift now, and a small reward every time that action is used near you."""
        self._bottom_open()
        s = self._bottom(pid, "enlist", free)
        idle = len(s.recruits) == 4 and onto is None
        if not idle:
            if not isinstance(onto, str) or onto not in BOTTOMS or onto in s.recruits:
                raise ColossusError("Choose a bottom action that still has its recruit")
            if not isinstance(gift, str) or gift not in GIFTS or gift in s.gifts:
                raise ColossusError("Choose a gift you haven't had yet")
        plan = None if free else self._plan_payment(pid, "enlist", pay)
        self._settle_up(pid, "enlist", free, plan)
        if not idle:
            s.recruits.append(onto)
            s.gifts.append(gift)
            self._gain(pid, GIFTS[gift])
            self._say(f"enlists a recruit for {onto.title()}, who brings {words(GIFTS[gift])}", pid=pid)
        else:
            self._say("buys the recruits supper", pid=pid)
        self._wrap(pid, free)

    # A bottom action pays, does its work, and only then pays out. (A new recruit already counts.)
    def _settle_up(self, pid, action, free, plan) -> None:
        s = self.seats[pid]
        self._payout = None
        if free:
            self.todo.pop(0)
            return
        col = next(i for i in range(4) if s.column(i)[1] == action)
        sources, bought = plan
        for h, n in sources.items():
            self._put(h, COST_IN[action], -n)
        if bought:
            s.coins -= bought
            s.haggled = True
        if self.phase == "pick":
            self.col = col
        self._payout = (action, s.column(col)[3])

    def _wrap(self, pid, free) -> None:
        payout, self._payout = self._payout, None
        self._stars(pid)
        if payout and self.phase != "over":
            action, coins = payout
            if coins:
                self._gain(pid, {"coins": coins})
            for p in (pid, *self.neighbours(pid)):
                if self.phase != "over" and action in self.seats[p].recruits:
                    self._gain(p, PERKS[action])
        self._next_after_bottom(free)

    # ------------------------------------------------------------ ambitions

    def ambitions_met(self, pid) -> list[str]:
        s = self.seats[pid]
        if "ambition" in s.stars:
            return []
        return [a for a in s.ambitions if self.met(pid, a)]

    def met(self, pid, a) -> bool:
        s = self.seats[pid]
        lands = self.lands(pid)
        kinds = [HEXES[h] for h in lands]
        if a == "terminus":
            return sum(h in STATIONS for h in lands) >= 3
        if a == "lakeside":
            return sum(h in SHORE for h in lands) >= 5
        if a == "breadbasket":
            return self.stores(pid)["grain"] >= 9
        if a == "stockpile":
            return min(self.stores(pid).values()) >= 3
        if a == "quiet":
            return s.favour >= 13 and not s.wins
        if a == "feared":
            return s.might >= 13 and s.favour <= 3
        if a == "giant":
            return HEART in lands and sum(h in NEXT[HEART] for h in lands) >= 2
        if a == "crowd":
            spots = [at for u, at in s.units.items() if u[0] == "W" and at in HEXES]
            return any(spots.count(h) >= 5 for h in spots)
        if a == "spread":
            return len(lands) >= 12
        if a == "guests":
            return sum(VALLEY.get(h, s.home) != s.home for h in lands) >= 3
        if a == "engineer":
            return len(s.cogs) <= 1 and not s.walkers
        if a == "pilgrim":
            return HEART in lands and not s.walkers
        if a == "landlord":
            return kinds.count("village") >= 3
        if a == "ironroad":
            return len({s.units[u] for u in s.walkers if s.units[u] in STATIONS or HEXES.get(s.units[u]) == "lake"}) >= 3
        if a == "herd":
            spots = [s.units[u] for u in s.walkers if s.units[u] in HEXES]
            return any(spots.count(h) >= 3 for h in spots)
        if a == "purse":
            return s.coins >= 20 and not sum(self.stores(pid).values())
        if a == "watch":
            return len(s.hand) >= 8
        if a == "mason":
            return max(self._clusters([h for h, b in self.buildings.items() if b[0] == pid]), default=0) >= 3
        if a == "farflung":
            return VALLEY.get(s.units["L"], s.home) != s.home
        if a == "hermit":
            return max(kinds.count("hills"), kinds.count("woods")) >= 4
        return False

    def reveal(self, pid, which) -> None:
        """Show a secret ambition you've reached, on your own turn."""
        s = self.seats.get(pid)
        if s is None or self.phase in ("over", "battle") or pid != self.current:
            raise ColossusError("Reveal an ambition on your own turn")
        if not isinstance(which, str) or which not in s.ambitions or "ambition" in s.stars:
            raise ColossusError("That isn't one of your ambitions")
        if not self.met(pid, which):
            raise ColossusError("You haven't reached that yet")
        self._say(f"reveals an ambition: {AMBITIONS[which][0]}", pid=pid, kind="star")
        s.ambitions = [which]
        self._star(pid, "ambition")
        if self.phase == "bottom" and (self.then == "done" or not self.bottom_ready(pid)):
            self._end_turn()
        self._bump()

    # ------------------------------------------------------------ people coming and going

    def remove(self, pid, rng) -> bool:
        """Someone left. A robot leads their people from here on."""
        if not self.is_playing(pid):
            return False
        self._rng = self._rng or rng
        self.gone.append(pid)
        self._bump()
        return True

    def take_over(self, seat, pid) -> None:
        """Someone steps in for a robot: the whole game now knows that people by their id."""
        if self.phase == "over" or not isinstance(seat, str) or seat not in self.seats or pid in self.seats and pid != seat:
            raise ColossusError("You can't take over that nation")
        if seat not in self.bots and seat not in self.gone:
            raise ColossusError("Somebody is already leading them")
        self.bots.pop(seat, None)
        self.gone = [p for p in self.gone if p != seat]
        self.rename(seat, pid)
        self._bump()

    def rename(self, seat, pid) -> None:
        """Everywhere the game says ``seat``, it now says ``pid``."""
        def swap(v):
            if isinstance(v, dict):
                return {swap(k): swap(x) for k, x in v.items()}
            if isinstance(v, (list, tuple)):
                return [swap(x) for x in v]
            return pid if v == seat else v

        self.seats = {swap(p): s for p, s in self.seats.items()}
        for k in ("order", "bots", "buildings", "battle", "last_move", "last_yield", "result", "gone"):
            setattr(self, k, swap(getattr(self, k)))
        self.plan = None

    def abort(self) -> None:
        self.phase = "over"
        self.winner = None
        self.march = self.battle = self.meeting = None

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

    # ------------------------------------------------------------ what each player may know

    def legal_for(self, pid) -> dict | None:
        if self.phase == "over" or pid not in self.seats:
            return None
        s = self.seats[pid]
        if self.phase == "battle":
            b = self.battle
            if pid not in (b["att"], b["def"]) or pid in b["bids"]:
                return None
            return {"kind": "battle", "max": min(DIAL, s.might), "cards": self.card_limit(pid), "edge": self.edge(pid, b["at"], pid == b["def"])}
        if pid != self.current:
            return None
        out = {"kind": self.phase, "ambitions": self.ambitions_met(pid)}
        if self.phase in ("pick", "top"):
            out["moves"] = self.movable(pid)
        if self.phase == "top":
            out["march"] = self.march
        if self.phase == "pick":
            stores = self.stores(pid)
            out["cols"] = self.columns(pid)
            out["sites"] = self.sites(pid)
            out["limit"] = self.work_limit(s)
            out["upkeep"] = self.work_cost(s)
            out["short"] = [self.missing(pid, i, stores) for i in range(4)]
        if self.phase == "bottom":
            out["ready"] = self.then != "done" and self.bottom_ready(pid)
            out["done"] = self.then == "done"
        if self.phase == "gift":
            out["gift"] = self.todo[0]
        if self.phase in ("pick", "bottom", "gift"):
            out["spots"] = self.worker_spots(pid)
            out["lots"] = self.building_spots(pid)
            out["gifts"] = self.gift_spots(pid)
        if self.phase == "meet":
            out["can"] = self.answers(pid)
        if self.phase == "blueprint":
            out["offer"] = self.offer
        return out

    def view(self, pid) -> dict:
        rulers = self.rulers()
        over = self.phase == "over"
        rows = []
        for p in self.order:
            s = self.seats[p]
            row = {"id": p, "people": s.people, "board": s.board, "coins": s.coins, "might": s.might, "favour": s.favour,
                   "cards": len(s.hand), "units": s.units, "cogs": s.cogs, "taken": s.taken, "recruits": s.recruits, "gifts": s.gifts,
                   "stars": s.stars, "last": s.last, "blueprint": s.blueprint, "stores": self.stores(p, rulers),
                   "lands": sum(1 for q in rulers.values() if q == p), "bot": p in self.bots, "gone": p in self.gone,
                   "score": self.score(p, rulers)["total"], "stats": s.stats}
            if p == pid or over:
                row["ambitions"] = s.ambitions
                row["met"] = [a for a in s.ambitions if not over and self.met(p, a)]
            rows.append(row)
        b = self.battle
        battle = None
        if b:
            battle = {k: b[k] for k in ("n", "at", "att", "def", "notes")}
            battle["in"] = list(b["bids"])
            battle["limits"] = {p: self.card_limit(p) for p in (b["att"], b["def"])}
            battle["edges"] = {p: self.edge(p, b["at"], p == b["def"]) for p in (b["att"], b["def"])}
            if pid in b["bids"]:
                battle["mine"] = b["bids"][pid]
        out = {
            "phase": self.phase, "turn": self.current if not over else None, "col": self.col, "seq": self.seq, "round": self.round,
            "round_no": self.round_no, "rounds": self.rounds, "players": rows, "goods": self.goods, "buildings": self.buildings,
            "tokens": self.tokens, "rulers": rulers, "battle": battle, "result": self.result, "last_move": self.last_move,
            "last_yield": self.last_yield, "survey": self.survey, "deck": len(self.deck), "blueprints": len(self.blueprints),
            "winner": self.winner, "met_n": self.met_n,
        }
        if self.meeting:
            out["meeting"] = self.meeting
        if self.phase == "gift":
            out["gift"] = self.todo[0]
        if pid in self.seats:
            out["hand"] = sorted(self.seats[pid].hand)
        if over:
            out["table"] = self.table()
        return out

    # ------------------------------------------------------------ saving

    def to_dict(self) -> dict:
        return {"version": VERSION, "seats": {p: s.to_dict() for p, s in self.seats.items()},
                **{k: getattr(self, k) for k in self.FIELDS}}

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        if data.get("version") != VERSION:
            raise ColossusError("That game is from another version")
        g = cls()
        for k in cls.FIELDS:
            setattr(g, k, data[k])
        g.seats = {p: Seat.from_dict(s) for p, s in data["seats"].items()}
        return g

    def copy(self) -> "Game":
        """A quick twin for robots to think with. Its deck is blank, so nobody can peek at what comes next."""
        g = object.__new__(Game)
        for k in self.FIELDS:
            v = getattr(self, k)
            t = type(v)
            setattr(g, k, v.copy() if t in (list, dict) else v)
        g.goods = {h: x.copy() for h, x in self.goods.items()}
        if self.march:
            g.march = {**self.march, "moved": self.march["moved"].copy()}
        if self.battle:
            g.battle = {**self.battle, "bids": self.battle["bids"].copy()}
        g.seats = {p: s.copy() for p, s in self.seats.items()}
        g.deck, g.discard = [3] * len(self.deck), [3] * len(self.discard)
        g.log = []
        g._rng = g.plan = None
        g._payout = None
        return g
