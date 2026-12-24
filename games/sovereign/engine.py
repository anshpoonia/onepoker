"""Sovereign: great Houses fight over the worlds of a dying star.

Pure rules: no clocks, no network. The room drives it.

A round has two phases. In ``plan`` everyone secretly picks two of five
commands and locks them in. ``resolve`` then plays every plan at once, in a
fixed order, and records what happened in ``report`` for the browsers to act
out during the ``reveal`` phase:

  1. Siphons drip, Harvests come in     4. Sails: fleets move, battles
  2. Forges build ships                 5. The heavens turn
  3. Raises build structures            6. Conjunctions score
                                        7. The star swells

There is no luck after the sky is dealt: battles are arithmetic, and the only
unknown is what the other people at the table will do.

Seats are numbered 0..n-1 everywhere inside the engine; only ``houses[i]["pid"]``
knows which person (or AI) sits there, which is what lets a saved game be
resumed by different players.
"""
from __future__ import annotations

import copy
import random

from . import ai as _ai
from . import sky
from .errors import SovError
from .rules import (AMBITION_POINTS, BANK_RATE, BASTION, BROKER_BONUS, CINDER_BURN, COMMANDS, DIM_GIFT, DOUBLE_AT, DRIFT, EXILE_SHIPS, FINAL_MULT,
                    FORGE_EXTRA, HARVEST_EXTRA, HOUSES, KORRIN_RAID, LENGTHS, MANDATE_POINTS, MANDATES, MAX_CHARGE, MILITIA, ORBITS, PICKS,
                    RESOURCES, SHIP_COST, SPOKES, START_CHARGE, START_SHIPS, START_STOCK, STOCK_CAP, STRUCTURES,
                    THRONE_MILITIA, TURN_COST, VERSION, tri)

MAX_OFFERS = 3  # open trade offers per House
MAX_FLEET = 99
FLEET_GUESS = 2  # what an AI House assumes a veiled world holds


class Game:
    _FIELDS = ("rounds", "spokes", "worlds", "houses", "turned", "burned", "round_no", "round", "phase", "plans",
               "offers", "offer_n", "mandates", "report", "winners", "winner", "end_reason", "history")

    def __init__(self):
        self.rounds = 12
        self.spokes = 12
        self.worlds: list[dict] = []  # index == id
        self.houses: list[dict] = []
        self.turned = [0] * ORBITS
        self.burned = 0
        self.round_no = 1
        self.round = 0  # bumps on every phase change (the room's stale-request guard)
        self.phase = "plan"  # plan | reveal | over
        self.plans: dict[str, list] = {}  # seat (as text) -> locked commands
        self.offers: list[dict] = []
        self.offer_n = 0
        self.mandates: list[str] = []
        self.report: dict | None = None
        self.winners: list[int] = []
        self.winner = None
        self.end_reason: str | None = None
        self.history: list[list[int]] = []  # radiance after each round
        self.log: list[dict] = []
        self.acks: set = set()  # who has finished watching the reveal
        self._memo: dict = {}  # sky lookups shared by everyone planning on the same sky

    # ================================================================ setup

    @classmethod
    def start(cls, entrants: list[dict], *, rng, rounds: int = 12) -> "Game":
        """``entrants``: [{"pid", "name", "house", "ai", "level"}] in seat order."""
        n = len(entrants)
        if n not in SPOKES:
            raise SovError("Sovereign is for 2 to 6 Houses")
        if rounds not in LENGTHS:
            raise SovError("Pick one of the offered game lengths")
        g = cls()
        g.rounds = rounds
        world = sky.generate(rng, n, rounds)
        g.spokes = world["spokes"]
        for w in world["worlds"]:
            seat = w.pop("seat")
            g.worlds.append({**w, "owner": seat, "ships": START_SHIPS if seat is not None else 0, "structure": None})
        deck = list(MANDATES)
        rng.shuffle(deck)
        g.mandates = deck[:2]
        for i, e in enumerate(entrants):
            g.houses.append({
                "seat": i, "pid": e["pid"], "name": e["name"], "house": e["house"], "ai": bool(e.get("ai")),
                "level": int(e.get("level", 1)), "left": False, "radiance": 0, "stock": dict(START_STOCK),
                "charge": {c: START_CHARGE for c in COMMANDS}, "ambition": deck[2 + i],
                "tally": {"captured": 0, "burned": 0, "turns": 0, "lines": 0, "battles": 0}, "last": [], "bonus": [],
            })
        g._say(f"✦ The star is dying. {n} Houses, {rounds} rounds, one throne", kind="system")
        return g

    # ================================================================ small helpers

    def _say(self, text: str, kind: str = "info") -> None:
        self.log.append({"text": text, "kind": kind})

    def seat_of(self, pid) -> int | None:
        for h in self.houses:
            if h["pid"] == pid:
                return h["seat"]
        return None

    def power(self, seat: int) -> str:
        return self.houses[seat]["house"]

    def held(self, seat: int) -> list[dict]:
        return [w for w in self.worlds if w["owner"] == seat and w["orbit"] >= self.burned]

    def alive(self, wid) -> bool:
        return isinstance(wid, int) and not isinstance(wid, bool) and 0 <= wid < len(self.worlds) \
            and self.worlds[wid]["orbit"] >= self.burned

    def links_for(self, seat: int) -> dict[int, set]:
        """Worlds this House's fleets can sail between (Gates and House powers included)."""
        near = self.sky_links(2 if self.power(seat) == "thessal" else 1)
        mine = self.held(seat)
        if not any(w["structure"] == "gate" for w in mine):
            return near
        out = {k: set(v) for k, v in near.items()}
        for g in mine:
            if g["structure"] == "gate":  # a Gate is open to and from everywhere else you hold
                for w in mine:
                    if w is not g:
                        out[g["id"]].add(w["id"])
                        out[w["id"]].add(g["id"])
        return out

    def sky_links(self, reach: int) -> dict[int, set]:
        key = ("links", tuple(self.turned), self.burned, reach)
        if key not in self._memo:
            self._memo[key] = sky.links(self.worlds, self.turned, self.spokes, self.burned, reach)
        return self._memo[key]

    def sky_lines(self, turned, burned: int, ahead: int) -> list[list[int]]:
        key = ("lines", tuple(turned), burned, ahead)
        if key not in self._memo:
            self._memo[key] = sky.lines(self.worlds, turned, self.spokes, burned, ahead)
        return self._memo[key]

    def guard(self, w: dict) -> int:
        """Strength a world adds to its owner's defence on top of ships."""
        if w["owner"] is None:
            return 0
        return MILITIA + (BASTION if w["structure"] == "bastion" else 0) + (THRONE_MILITIA if w["kind"] == "throne" else 0) \
            + (1 if self.power(w["owner"]) == "ismere" else 0)

    def yield_of(self, seat: int, w: dict, stock: dict | None = None) -> tuple[str, int]:
        """What one harvest of a world pays: (resource, amount). The orbit nearest the star pays double."""
        amount = 2 if w["orbit"] == self.burned else 1
        if w["kind"] == "throne":
            return self.scarcest(stock or self.houses[seat]["stock"]), amount
        return w["kind"], amount

    @staticmethod
    def scarcest(stock: dict) -> str:
        return min(RESOURCES, key=lambda r: (stock[r], RESOURCES.index(r)))

    def harvest_reach(self, seat: int) -> int:
        return self.houses[seat]["charge"]["harvest"] + HARVEST_EXTRA

    def sail_reach(self, seat: int) -> int:
        return self.houses[seat]["charge"]["sail"] + (1 if self.power(seat) == "thessal" else 0)

    def turn_reach(self, seat: int) -> int:
        return 2 if self.houses[seat]["charge"]["turn"] >= DOUBLE_AT else 1

    def structure_cost(self, seat: int, kind: str) -> dict:
        if kind == "lens" and self.power(seat) == "halcyon":
            return {"ice": 1}
        return STRUCTURES[kind]["cost"]

    def bank_rate(self, seat: int) -> int:
        return 2 if self.power(seat) == "orsa" else BANK_RATE

    # ================================================================ scoring the sky

    def strength(self, seat: int, line: list[int], owners=None, lenses=None) -> int:
        n = 0
        for wid in line:
            w = self.worlds[wid]
            if (owners[wid] if owners else w["owner"]) == seat:
                n += 1 + (1 if (lenses[wid] if lenses else w["structure"] == "lens") else 0)
        return n

    def line_points(self, line: list[int], mult: int = 1) -> dict[int, int]:
        out = {}
        for h in self.houses:
            s = self.strength(h["seat"], line)
            if s:
                out[h["seat"]] = tri(s) * mult
        return out

    def mandate_scores(self, key: str) -> list[int]:
        out = []
        for h in self.houses:
            held = self.held(h["seat"])
            if key == "warlord":
                v = h["tally"]["captured"]
            elif key == "architect":
                v = sum(1 for w in held if w["structure"])
            elif key == "magnate":
                v = sum(h["stock"].values())
            elif key == "hermit":
                v = sum(1 for w in held if w["orbit"] == ORBITS - 1)
            elif key == "admiral":
                v = sum(w["ships"] for w in held)
            elif key == "ashen":
                v = h["tally"]["burned"]
            elif key == "collector":
                v = min(sum(1 for w in held if w["kind"] == r) for r in RESOURCES)
            else:
                v = h["tally"]["turns"]
            out.append(v)
        return out

    def leaders(self, key: str) -> list[int]:
        scores = self.mandate_scores(key)
        top = max(scores)
        return [i for i, v in enumerate(scores) if v == top and v > 0]

    # ================================================================ planning

    def check_plan(self, seat: int, commands) -> dict:
        """Validate a plan; returns the resources it spends beyond what it harvests.

        Raises SovError with a message for the player if anything is illegal.
        """
        if not isinstance(commands, list) or len(commands) > PICKS:
            raise SovError(f"Pick up to {PICKS} commands")
        names = [c.get("c") if isinstance(c, dict) else None for c in commands]
        if any(n not in COMMANDS for n in names):
            raise SovError("Unknown command")
        if len(set(names)) != len(names):
            raise SovError("Pick two different commands")
        h = self.houses[seat]
        spend = {r: 0 for r in RESOURCES}
        for c in commands:
            getattr(self, f"_check_{c['c']}")(seat, h["charge"][c["c"]], c, spend)
        have = self.income(seat, commands)
        for r in RESOURCES:
            if spend[r] > have[r]:
                raise SovError(f"That needs {spend[r]} {r}, and you'll only have {have[r]}")
        return spend

    def income(self, seat: int, commands) -> dict:
        """The stock a House can spend this round: what it holds, plus siphons and its own harvest."""
        have = dict(self.houses[seat]["stock"])
        for w in self.held(seat):
            if w["structure"] == "siphon":
                r, _ = self.yield_of(seat, w, have)
                have[r] = min(STOCK_CAP, have[r] + 1)
        for c in commands:
            if c["c"] == "harvest":
                for wid in c["worlds"]:
                    r, n = self.yield_of(seat, self.worlds[wid], have)
                    have[r] = min(STOCK_CAP, have[r] + n)
                for _ in range(BROKER_BONUS if self.power(seat) == "orsa" else 0):
                    r = self.scarcest(have)
                    have[r] = min(STOCK_CAP, have[r] + 1)
        return have

    def _mine(self, seat, wid) -> dict:
        if not self.alive(wid) or self.worlds[wid]["owner"] != seat:
            raise SovError("That's not one of your worlds")
        return self.worlds[wid]

    @staticmethod
    def _rows(c, key, width) -> list:
        rows = c.get(key)
        if not isinstance(rows, list) or len(rows) > 40:
            raise SovError("That order doesn't make sense")
        for row in rows:
            if width and (not isinstance(row, list) or len(row) != width):
                raise SovError("That order doesn't make sense")
        return rows

    @staticmethod
    def _count(n, lo=1, hi=MAX_FLEET) -> int:
        if isinstance(n, bool) or not isinstance(n, int) or not lo <= n <= hi:
            raise SovError("That number doesn't work")
        return n

    def _check_harvest(self, seat, charge, c, spend):
        worlds = self._rows(c, "worlds", 0)
        for wid in worlds:
            self._mine(seat, wid)
        if len(set(worlds)) != len(worlds):
            raise SovError("You can harvest each world once")
        if not 1 <= len(worlds) <= self.harvest_reach(seat):
            raise SovError(f"Harvest 1 to {self.harvest_reach(seat)} worlds")

    def _check_forge(self, seat, charge, c, spend):
        rows = self._rows(c, "ships", 2)
        total = 0
        for wid, n in rows:
            self._mine(seat, wid)
            total += self._count(n)
        if len({r[0] for r in rows}) != len(rows) or not 1 <= total <= charge + FORGE_EXTRA:
            raise SovError(f"Forge 1 to {charge + FORGE_EXTRA} ships")
        for r, n in SHIP_COST.items():
            spend[r] += n * total

    def _check_sail(self, seat, charge, c, spend):
        rows = self._rows(c, "moves", 3)
        most = self.sail_reach(seat)
        if not 1 <= len(rows) <= most:
            raise SovError(f"Sail 1 to {most} fleets")
        links = self.links_for(seat)
        out: dict[int, int] = {}
        seen = set()
        for a, b, n in rows:
            self._mine(seat, a)
            if not self.alive(b) or b not in links[a]:
                raise SovError("Those worlds aren't linked right now")
            if (a, b) in seen:
                raise SovError("Send one fleet per route")
            seen.add((a, b))
            out[a] = out.get(a, 0) + self._count(n)
        for a, n in out.items():
            if n > self.worlds[a]["ships"]:
                raise SovError(f"{self.worlds[a]['name']} only has {self.worlds[a]['ships']} ships")

    def _check_raise(self, seat, charge, c, spend):
        rows = self._rows(c, "builds", 2)
        most = 2 if charge >= DOUBLE_AT else 1
        if not 1 <= len(rows) <= most or len({r[0] for r in rows if isinstance(r[0], int)}) != len(rows):
            raise SovError(f"Raise {'1 or 2 structures' if most == 2 else '1 structure'}")
        for wid, kind in rows:
            w = self._mine(seat, wid)
            if not isinstance(kind, str) or kind not in STRUCTURES:
                raise SovError("Unknown structure")
            if w["structure"] == kind:
                raise SovError(f"{w['name']} already has that")
            for r, n in self.structure_cost(seat, kind).items():
                spend[r] += n

    def _check_turn(self, seat, charge, c, spend):
        rows = self._rows(c, "orbits", 2)
        most = self.turn_reach(seat)
        orbits = [r[0] for r in rows]
        if not 1 <= len(rows) <= most or any(isinstance(o, bool) or not isinstance(o, int) for o in orbits) \
                or len(set(orbits)) != len(orbits):
            raise SovError(f"Turn {'1 or 2 orbits' if most == 2 else '1 orbit'}")
        for o, way in rows:
            if not self.burned <= o < ORBITS or type(way) is not int or way not in (1, -1):
                raise SovError("That orbit can't be turned")
            if self.power(seat) != "vael":
                if not any(w["orbit"] == o for w in self.held(seat)):
                    raise SovError("You can only turn an orbit where you hold a world")
                for r, n in TURN_COST.items():
                    spend[r] += n

    def _planner(self, pid) -> int:
        seat = self.seat_of(pid)
        if seat is None:
            raise SovError("You're not leading a House in this game")
        if self.phase != "plan":
            raise SovError("Wait for the round to finish playing out")
        return seat

    def lock(self, pid, commands) -> None:
        seat = self._planner(pid)
        self.check_plan(seat, commands)
        self.plans[str(seat)] = commands

    def unlock(self, pid) -> None:
        self.plans.pop(str(self._planner(pid)), None)

    def thinkers(self) -> list[int]:
        """AI Houses that haven't settled on a plan yet."""
        return [h["seat"] for h in self.houses if h["ai"] and str(h["seat"]) not in self.plans] if self.phase == "plan" else []

    def think(self, rng) -> None:
        """Let one AI House make up its mind."""
        for s in self.thinkers()[:1]:
            _ai.market(self, s)
            self.plans[str(s)] = _ai.plan(self, s, rng)

    # ================================================================ trading

    @staticmethod
    def _bundle(raw) -> dict:
        if not isinstance(raw, dict):
            raise SovError("Say what you're trading")
        out = {}
        for r, n in raw.items():
            if r not in RESOURCES or isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= STOCK_CAP:
                raise SovError("That trade doesn't work")
            if n:
                out[r] = n
        return out

    def _can_part_with(self, seat: int, give: dict) -> bool:
        """May this House hand over ``give`` and still pay for a plan it has already locked?"""
        stock = self.houses[seat]["stock"]
        if any(stock[r] < n for r, n in give.items()):
            return False
        plan = self.plans.get(str(seat))
        if not plan:
            return True
        for r, n in give.items():
            stock[r] -= n
        try:
            self.check_plan(seat, plan)
            return True
        except SovError:
            return False
        finally:
            for r, n in give.items():
                stock[r] += n

    def offer(self, pid, to, give, get) -> int:
        seat = self._planner(pid)
        give, get = self._bundle(give), self._bundle(get)
        if not give or not get or set(give) & set(get):
            raise SovError("Offer something for something else")
        if to is not None and (isinstance(to, bool) or not isinstance(to, int) or not 0 <= to < len(self.houses) or to == seat):
            raise SovError("Pick who to trade with")
        if not self._can_part_with(seat, give):
            raise SovError("You can't spare that")
        if sum(1 for o in self.offers if o["from"] == seat) >= MAX_OFFERS:
            raise SovError(f"You already have {MAX_OFFERS} open offers")
        self.offer_n += 1
        o = {"id": self.offer_n, "from": seat, "to": to, "give": give, "get": get}
        self.offers.append(o)
        for h in self.houses:  # AI Houses answer at once
            if h["ai"] and o in self.offers and h["seat"] != seat and to in (None, h["seat"]) \
                    and _ai.likes_trade(self, h["seat"], o):
                self._trade(o, h["seat"])
        return o["id"]

    def answer(self, pid, offer_id, accept: bool) -> None:
        seat = self._planner(pid)
        o = next((x for x in self.offers if x["id"] == offer_id), None)
        if o is None:
            raise SovError("That offer is gone")
        if o["from"] == seat or (not accept and o["to"] == seat):
            self.offers.remove(o)  # withdraw my own, or turn down one meant for me
            return
        if o["to"] not in (None, seat):
            raise SovError("That offer isn't for you")
        if not accept:
            return
        if not self._can_part_with(seat, o["get"]):
            raise SovError("You can't spare that")
        if not self._can_part_with(o["from"], o["give"]):
            self.offers.remove(o)
            raise SovError("They no longer have that to give")
        self._trade(o, seat)

    def _trade(self, o: dict, taker: int) -> None:
        if not (self._can_part_with(taker, o["get"]) and self._can_part_with(o["from"], o["give"])):
            return
        a, b = self.houses[o["from"]], self.houses[taker]
        for r, n in o["give"].items():
            a["stock"][r] -= n
            b["stock"][r] = min(STOCK_CAP, b["stock"][r] + n)
        for r, n in o["get"].items():
            b["stock"][r] -= n
            a["stock"][r] = min(STOCK_CAP, a["stock"][r] + n)
        self.offers = [x for x in self.offers if x is not o]
        words = lambda d: " + ".join(f"{n} {r}" for r, n in d.items())  # noqa: E731
        self._say(f"🤝 {a['name']} trades {words(o['give'])} to {b['name']} for {words(o['get'])}", kind="good")
        self._drop_broken_offers()

    def _drop_broken_offers(self) -> None:
        self.offers = [o for o in self.offers if self._can_part_with(o["from"], o["give"])]

    def bank(self, pid, give, get) -> None:
        seat = self._planner(pid)
        if give not in RESOURCES or get not in RESOURCES or give == get:
            raise SovError("Swap one resource for another")
        rate = self.bank_rate(seat)
        if not self._can_part_with(seat, {give: rate}):
            raise SovError(f"The bank wants {rate} {give} for that")
        stock = self.houses[seat]["stock"]
        stock[give] -= rate
        stock[get] = min(STOCK_CAP, stock[get] + 1)
        self._drop_broken_offers()

    # ================================================================ resolving a round

    def resolve(self, rng=None) -> None:
        """End the current phase: play the round out, or move on to the next one."""
        rng = rng or random.Random()
        if self.phase == "plan":
            self._play_round(rng)
        elif self.phase == "reveal":
            self.acks.clear()
            self.round += 1
            if self.report and self.report.get("final"):
                self.phase = "over"
                self._crown()
            else:
                self.round_no += 1
                self.phase = "plan"

    def _play_round(self, rng) -> None:
        plans = {}
        self._memo.clear()
        for h in self.houses:
            s = h["seat"]
            plan = self.plans.get(str(s))
            if plan is None:
                plan = _ai.plan(self, s, rng) if h["ai"] else _ai.idle_plan(self, s)
            try:
                self.check_plan(s, plan)
            except SovError:  # the world never changes mid-plan, so this can only be a bug: lose the turn, not the game
                plan = []
            plans[s] = plan
        rep = self._carry_out(plans)
        self.history.append([h["radiance"] for h in self.houses])
        self.report = rep
        self.plans = {}
        self.offers = []
        self.phase = "reveal"
        self.round += 1
        self._memo.clear()

    def _carry_out(self, plans) -> dict:
        """Play everyone's plans, in order, and return what happened."""
        rep = {"round": self.round_no, "before": self._snapshot(), "plans": {str(s): p for s, p in plans.items()},
               "drips": [], "harvest": [], "forge": [], "raise": [], "moves": [], "battles": [], "turns": [],
               "spin": [0] * ORBITS, "lines": [], "burned": [], "escapes": [], "exiles": [], "final": False}
        by = {c: [(s, next(x for x in p if x["c"] == c)) for s, p in plans.items() if any(x["c"] == c for x in p)]
              for c in COMMANDS}
        self._do_income(plans, rep)
        for s, c in by["forge"]:
            for wid, n in c["ships"]:
                self._pay(s, {r: k * n for r, k in SHIP_COST.items()})
                self.worlds[wid]["ships"] += n
                rep["forge"].append([s, wid, n])
        for s, c in by["raise"]:
            for wid, kind in c["builds"]:
                self._pay(s, self.structure_cost(s, kind))
                self.worlds[wid]["structure"] = kind
                rep["raise"].append([s, wid, kind])
        self._do_sails(by["sail"], rep)
        self._do_turns(by["turn"], rep)
        self._do_lines(rep)
        self._do_charges(plans)
        self._do_star(rep)
        self._do_exiles(rep)
        self._do_gift(rep)
        rep["final"] = self.round_no >= self.rounds
        return rep

    def seen_by(self, seat: int) -> "Game":
        """The table as one House sees it, for the AI: a Nocturne rival's fleets are only a guess."""
        veiled = {h["seat"] for h in self.houses if h["house"] == "nocturne" and h["seat"] != seat}
        if not veiled:
            return self
        g = copy.copy(self)
        g.worlds = [{**w, "ships": FLEET_GUESS} if w["owner"] in veiled else w for w in self.worlds]
        return g

    def rehearse(self, plans: dict[int, list]) -> "Game":
        """A throwaway copy of the table after everyone plays ``plans``. The AI thinks with this."""
        g = Game()
        g.rounds, g.spokes, g.round_no, g.burned, g.turned = self.rounds, self.spokes, self.round_no, self.burned, list(self.turned)
        g.worlds = [dict(w) for w in self.worlds]
        g.houses = [{**h, "stock": dict(h["stock"]), "charge": dict(h["charge"]), "tally": dict(h["tally"])} for h in self.houses]
        g.mandates, g._memo = self.mandates, self._memo
        g._carry_out({s: self._legal_part(g, s, p) for s, p in plans.items()})
        return g

    @staticmethod
    def _legal_part(g, seat, plan) -> list:
        try:
            g.check_plan(seat, plan)
            return plan
        except SovError:
            return []

    def _snapshot(self) -> dict:
        """What the browsers need to act the round out from its starting position."""
        return {"turned": list(self.turned), "burned": self.burned, "radiance": [h["radiance"] for h in self.houses],
                "worlds": [[w["owner"], w["ships"], w["structure"]] for w in self.worlds]}

    def _pay(self, seat: int, cost: dict) -> None:
        for r, n in cost.items():
            self.houses[seat]["stock"][r] -= n

    def _do_income(self, plans, rep) -> None:
        for h in self.houses:
            s, stock = h["seat"], h["stock"]
            for w in self.held(s):
                if w["structure"] == "siphon":
                    r, _ = self.yield_of(s, w)
                    stock[r] = min(STOCK_CAP, stock[r] + 1)
                    rep["drips"].append([s, w["id"], r])
            for c in plans[s]:
                if c["c"] == "harvest":
                    for wid in c["worlds"]:
                        r, n = self.yield_of(s, self.worlds[wid])
                        stock[r] = min(STOCK_CAP, stock[r] + n)
                        rep["harvest"].append([s, wid, r, n])
                    for _ in range(BROKER_BONUS if h["house"] == "orsa" else 0):
                        r = self.scarcest(stock)
                        stock[r] = min(STOCK_CAP, stock[r] + 1)
                        rep["harvest"].append([s, c["worlds"][-1], r, 1])

    def _do_sails(self, sails, rep) -> None:
        arriving: dict[int, dict[int, int]] = {}
        for s, c in sails:
            for a, b, n in c["moves"]:
                self.worlds[a]["ships"] -= n
                arriving.setdefault(b, {})[s] = arriving.get(b, {}).get(s, 0) + n
                rep["moves"].append([s, a, b, n])
        for wid in sorted(arriving):
            self._land(self.worlds[wid], arriving[wid], rep)

    def _land(self, w: dict, fleets: dict[int, int], rep) -> None:
        owner, guard = w["owner"], self.guard(w)
        ships = dict(fleets)
        if owner is not None:
            ships[owner] = ships.get(owner, 0) + w["ships"]
        rivals = [s for s in ships if s != owner]
        if not rivals:
            w["ships"] = ships[owner]
            return
        # what each side brings beyond its ships: the world's own guard, or a Korrin raider's edge
        edge = {s: guard if s == owner else (1 if owner is not None and self.power(s) == "korrin" else 0) for s in ships}
        force = {s: n + edge[s] for s, n in ships.items()}
        if owner is not None:
            force.setdefault(owner, guard)
        top = max(force.values())
        best = [s for s, f in force.items() if f == top]
        second = max((f for s, f in force.items() if s != best[0]), default=0)
        fought = len(force) > 1 and (second > 0 or len(rivals) > 1)
        if len(best) > 1:  # a tie wipes out every ship there; the flag doesn't change
            w["ships"] = 0
            winner = owner
        else:
            winner = best[0]
            w["ships"] = max(0, ships.get(winner, 0) - max(0, second - edge.get(winner, 0)))
        if winner is not None and winner != owner:
            w["owner"] = winner
            h = self.houses[winner]
            if owner is not None:
                h["tally"]["captured"] += 1
                if h["house"] == "korrin":
                    h["radiance"] += KORRIN_RAID
        if fought or (owner is not None and winner != owner):
            for s in force:
                self.houses[s]["tally"]["battles"] += 1
            rep["battles"].append({"world": w["id"], "force": {str(s): f for s, f in force.items()}, "owner": owner,
                                   "winner": winner, "tie": len(best) > 1, "left": w["ships"], "guard": guard})
            a = self.houses
            if len(best) > 1:
                self._say(f"💥 {w['name']}: a dead heat. Every ship is lost", kind="fight")
            elif winner == owner:
                self._say(f"🛡️ {a[owner]['name']} holds {w['name']}", kind="fight")
            elif owner is not None:
                self._say(f"⚔️ {a[winner]['name']} takes {w['name']} from {a[owner]['name']}", kind="fight")

    def _do_turns(self, turns, rep) -> None:
        push = [0] * ORBITS
        for s, c in turns:
            for o, way in c["orbits"]:
                if self.power(s) != "vael":
                    self._pay(s, TURN_COST)
                push[o] += way
                self.houses[s]["tally"]["turns"] += 1
                rep["turns"].append([s, o, way])
        for o in range(ORBITS):
            spin = max(-1, min(1, push[o]))  # rival pushes cancel out; one extra mark at most
            self.turned[o] += DRIFT[o] + spin
            rep["spin"][o] = spin

    def _do_lines(self, rep) -> None:
        mult = FINAL_MULT if self.round_no >= self.rounds else 1
        gained = [0] * len(self.houses)
        for line in self.sky_lines(self.turned, self.burned, 0):
            pts = self.line_points(line, mult)
            rep["lines"].append({"worlds": line, "points": {str(s): p for s, p in pts.items()}})
            for s, p in pts.items():
                self.houses[s]["radiance"] += p
                self.houses[s]["tally"]["lines"] += 1
                gained[s] += p
        for s, p in enumerate(gained):
            if p:
                self._say(f"✨ {self.houses[s]['name']} gathers {p} radiance", kind="win" if p >= 10 else "good")

    def _do_charges(self, plans) -> None:
        for h in self.houses:
            used = {c["c"] for c in plans[h["seat"]]}
            h["last"] = [c for c in COMMANDS if c in used]
            for c in COMMANDS:
                h["charge"][c] = 1 if c in used else min(MAX_CHARGE, h["charge"][c] + 1)

    def _do_star(self, rep) -> None:
        if self.round_no not in LENGTHS[self.rounds]:
            return
        orbit = self.burned
        for w in self.worlds:
            if w["orbit"] != orbit:
                continue
            if w["owner"] is not None:
                h = self.houses[w["owner"]]
                h["tally"]["burned"] += 1
                if h["house"] == "cinder":
                    h["radiance"] += CINDER_BURN
                    near = [v for v in self.held(w["owner"]) if v["orbit"] > orbit]
                    if near and w["ships"]:
                        here = sky.mark_at(w, self.turned, self.spokes)
                        to = min(near, key=lambda v: (v["orbit"], sky.gap(here, sky.mark_at(v, self.turned, self.spokes), self.spokes), v["id"]))
                        to["ships"] += w["ships"]
                        rep["escapes"].append([w["owner"], w["id"], to["id"], w["ships"]])
            rep["burned"].append(w["id"])
            w["owner"], w["ships"], w["structure"] = None, 0, None
        self.burned += 1
        self._say(f"🔥 The star swells and swallows orbit {orbit + 1}", kind="system")

    def _do_exiles(self, rep) -> None:
        for h in self.houses:
            if self.held(h["seat"]):
                continue
            free = [w for w in self.worlds if w["orbit"] >= self.burned]
            w = min(free, key=lambda w: (w["owner"] is not None, w["ships"] + self.guard(w), -w["orbit"], w["id"]))
            w["owner"], w["ships"] = h["seat"], EXILE_SHIPS
            rep["exiles"].append([h["seat"], w["id"]])
            self._say(f"🌑 {h['name']} has lost everything, and returns from exile at {w['name']}", kind="system")

    def _do_gift(self, rep) -> None:
        """The dimmest House (alone in last place) is helped along, so nobody is out of it early."""
        rep["gift"] = None
        low = min(h["radiance"] for h in self.houses)
        last = [h for h in self.houses if h["radiance"] == low]
        if len(last) != 1 or not DIM_GIFT:
            return
        stock = last[0]["stock"]
        r = self.scarcest(stock)
        stock[r] = min(STOCK_CAP, stock[r] + DIM_GIFT)
        rep["gift"] = [last[0]["seat"], r, DIM_GIFT]

    # ================================================================ the end

    def _crown(self) -> None:
        for key, pts, who in [(k, MANDATE_POINTS, None) for k in self.mandates] + \
                [(h["ambition"], AMBITION_POINTS, h["seat"]) for h in self.houses]:
            lead = self.leaders(key)
            if who is not None:
                lead = [who] if who in lead else []
            for s in lead:
                share = pts if who is not None else -(-pts // len(lead))
                self.houses[s]["radiance"] += share
                self.houses[s]["bonus"].append([key, share, who is not None])
        rank = self.placings_seats()
        top = self.houses[rank[0]]
        self.winners = [s for s in rank if self._rank_key(s) == self._rank_key(rank[0])]
        self.winner = self.houses[self.winners[0]]["pid"]
        names = " & ".join(self.houses[s]["name"] for s in self.winners)
        self.end_reason = f"{top['radiance']} radiance"
        self._say(f"👑 {names} {'are' if len(self.winners) > 1 else 'is'} Sovereign, with {top['radiance']} radiance", kind="win")

    def _rank_key(self, s: int):
        return -self.houses[s]["radiance"], -len(self.held(s)), -sum(w["ships"] for w in self.held(s))

    def placings_seats(self) -> list[int]:
        return sorted(range(len(self.houses)), key=lambda s: (self._rank_key(s), s))

    def abort(self) -> None:
        self.phase = "over"
        self.round += 1
        self.winners = []
        self.winner = None
        self.end_reason = "ended early"

    # ================================================================ people coming and going

    def remove(self, pid, rng=None) -> bool:
        """Someone left: the AI leads their House from here."""
        seat = self.seat_of(pid)
        if seat is None or self.houses[seat]["ai"]:
            return False
        h = self.houses[seat]
        h["ai"], h["left"], h["pid"] = True, True, f"ai{seat}"
        self.plans.pop(str(seat), None)
        return True

    def take_over(self, seat, pid, name) -> None:
        """A watcher takes the reins of an AI House."""
        if self.phase == "over" or isinstance(seat, bool) or not isinstance(seat, int) or not 0 <= seat < len(self.houses):
            raise SovError("Pick a House")
        h = self.houses[seat]
        if self.seat_of(pid) is not None:
            raise SovError("You already lead a House")
        if not h["ai"]:
            raise SovError(f"{h['name']} already leads that House")
        h.update(ai=False, left=False, pid=pid, name=name)

    # ================================================================ room protocol

    def on_clock(self):
        return None

    def between(self) -> bool:
        return False

    def is_playing(self, pid) -> bool:
        seat = self.seat_of(pid)
        return seat is not None and not self.houses[seat]["ai"]

    def has_player(self, pid) -> bool:
        return self.seat_of(pid) is not None

    def all_in(self, present) -> bool:
        for h in self.houses:
            if h["ai"] or h["pid"] not in present:
                continue
            if self.phase == "plan" and str(h["seat"]) not in self.plans:
                return False
            if self.phase == "reveal" and h["seat"] not in self.acks:
                return False
        return True

    def ack(self, pid) -> None:
        seat = self.seat_of(pid)
        if seat is not None and self.phase == "reveal":
            self.acks.add(seat)

    def legal_for(self, pid):
        seat = self.seat_of(pid)
        if self.phase == "plan" and seat is not None and not self.houses[seat]["ai"] and str(seat) not in self.plans:
            return {"kind": "plan", "round": self.round}
        return None

    def placings(self) -> list[str]:
        return [self.houses[s]["pid"] for s in self.placings_seats()]

    # ================================================================ views

    def view(self, viewer) -> dict:
        me = self.seat_of(viewer)
        over = self.phase == "over"
        hide = lambda s: s is not None and s != me and not over and self.houses[s]["house"] == "nocturne"  # noqa: E731
        worlds = [[w["id"], w["name"], w["kind"], w["orbit"], w["mark"], w["owner"], -1 if hide(w["owner"]) else w["ships"],
                   w["structure"]] for w in self.worlds]
        houses = []
        for h in self.houses:
            row = {k: h[k] for k in ("seat", "pid", "name", "house", "ai", "left", "radiance", "stock", "charge", "tally", "last", "bonus")}
            row["locked"] = str(h["seat"]) in self.plans
            if h["seat"] == me or over:
                row["ambition"] = h["ambition"]
            houses.append(row)
        out = {
            "v": VERSION, "phase": self.phase, "round": self.round, "round_no": self.round_no, "rounds": self.rounds,
            "spokes": self.spokes, "turned": self.turned, "burned": self.burned, "swallow": list(LENGTHS[self.rounds]),
            "worlds": worlds, "houses": houses, "me": -1 if me is None else me, "mandates": self.mandates,
            "standing": {k: self._masked_standing(k, me, over) for k in self.mandates},
            "offers": [o for o in self.offers if me is not None and (o["to"] in (None, me) or o["from"] == me)],
            "winners": self.winners, "end_reason": self.end_reason, "history": self.history,
        }
        if me is not None:
            out["plan"] = self.plans.get(str(me))
            out["ambition_lead"] = me in self.leaders(self.houses[me]["ambition"])
        if self.phase == "reveal" and self.report:
            out["report"] = self._report_for(me)
        return out

    def _masked_standing(self, key: str, me, over: bool) -> list[int]:
        scores = self.mandate_scores(key)
        if key == "admiral" and not over:
            scores = [-1 if h["house"] == "nocturne" and h["seat"] != me else v for h, v in zip(self.houses, scores)]
        return scores

    def _report_for(self, me) -> dict:
        """The round as this player may see it: a Nocturne rival's fleet sizes stay veiled outside battle."""
        veiled = {h["seat"] for h in self.houses if h["house"] == "nocturne" and h["seat"] != me}
        if not veiled:
            return self.report
        r = dict(self.report)
        r["before"] = {**r["before"], "worlds": [[o, -1 if o in veiled else n, st] for o, n, st in r["before"]["worlds"]]}
        r["forge"] = [[s, w, -1 if s in veiled else n] for s, w, n in r["forge"]]
        r["moves"] = [[s, a, b, -1 if s in veiled else n] for s, a, b, n in r["moves"]]
        r["escapes"] = [[s, a, b, -1 if s in veiled else n] for s, a, b, n in r["escapes"]]
        r["battles"] = [{**b, "left": -1 if b["winner"] in veiled else b["left"]} for b in r["battles"]]
        r["plans"] = {s: [{"c": c["c"]} if int(s) in veiled else c for c in p] for s, p in r["plans"].items()}
        return r

    # ================================================================ persistence

    def to_dict(self) -> dict:
        return {"version": VERSION, **{k: getattr(self, k) for k in self._FIELDS}, "acks": sorted(self.acks)}

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        if data.get("version") != VERSION:
            raise SovError("That game was saved by a different version of Sovereign")
        g = cls()
        for k in cls._FIELDS:
            setattr(g, k, data[k])
        g.acks = set(data.get("acks") or [])
        return g


__all__ = ["Game", "SovError", "HOUSES"]
