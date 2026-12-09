"""Sovereign: a hex-map strategy game of tribes, villages, techs and declared wars.

The engine is pure: no clocks, no network. The room drives it through
``resolve`` (the turn clock ran out / everyone ended their turn) and routes
player commands to the action methods below, each of which either changes the
state or raises ``SovError`` with a message for the player.

Turn structure — the heart of the game:

* A *round* gives every tribe one turn. Tribes take their turns in *slots*:
  tribes that aren't at war with each other share a slot and move at the
  same time; two tribes at war never do (the earlier seat goes first). So a
  peaceful table plays fast and simultaneous, and a war becomes a fair duel.
* Diplomacy changes (war declared, peace or alliance agreed) take effect at
  the start of the next round, so nobody is ever ambushed mid-turn.

State uses plain dicts and lists so it serialises straight to JSON.
"""
from __future__ import annotations

import random
import heapq
from collections import deque

from . import ai as _ai
from .errors import SovError
from .hexmap import MapError, generate, hexes
from .rules import (BUILDS, CAPITAL_GOLD, CAPITAL_NAMES, CITY_DEF, COLORS, COUNTER, CROWN_GOLD, CROWN_HOLD,
                    DIFFUSION, FEAST_BASE, FEAST_PER, FLANK_MAX, FLANK_PER, FORT_DEF, FORTIFY, LAIR_GOLD, LAND, MEND_HEAL, MOVE_COST,
                    PERK_INFO, PERKS, PILLAGE_GOLD, POP_BUILDINGS, PROMOTE_AT, PROMOTIONS, RESOURCES, ROAD_STEP,
                    START_GOLD, STRIKE, TECH_BASE, TECHS, TERRAIN_DEF, TERRAIN_NAMES, TRIBES, TRUCE_ROUNDS, UNITS,
                    VERSION, WALLS_DEF, WONDER_SCORE, WONDERS, trainable_for, unit_for)

WILD = "wild"
FX_KEEP = 90
OFFER_ROUNDS = 3
AI_GOLD = {0: -1, 1: 0, 2: 2}


def _key(a: str, b: str) -> str:
    return f"{a}|{b}" if a < b else f"{b}|{a}"


class Game:
    _FIELDS = ("w", "h", "terrain", "roads", "cities", "units", "players", "order", "rel", "pending", "offers",
               "truce", "ruins", "lairs", "wonders", "crown", "crown_holder", "crown_since", "settings", "round_no",
               "slots", "slot_i", "round", "phase", "winners", "winner", "end_reason", "fx", "fx_n", "next_uid",
               "next_cid", "offer_n", "seq", "res", "imp", "terr", "eliminated", "war_since")
    _INT_KEYED = ("res", "imp", "terr", "lairs")

    def __init__(self):
        self.w = self.h = 0
        self.terrain: list[str] = []
        self.res: dict[int, str] = {}
        self.imp: dict[int, str] = {}
        self.roads: list[int] = []
        self.terr: dict[int, str] = {}
        self.cities: dict[str, dict] = {}
        self.units: dict[str, dict] = {}
        self.players: dict[str, dict] = {}
        self.order: list[str] = []
        self.rel: dict[str, str] = {}
        self.pending: list[dict] = []
        self.offers: list[dict] = []
        self.truce: dict[str, int] = {}
        self.ruins: list[int] = []
        self.lairs: dict[int, str] = {}
        self.wonders: dict[str, int] = {}
        self.crown: str | None = None
        self.crown_holder: str | None = None
        self.crown_since: int | None = None
        self.settings: dict = {}
        self.round_no = 0
        self.slots: list[list[str]] = []
        self.slot_i = 0
        self.round = 0  # bumps every time the active slot changes (the room's stale guard)
        self.phase = "play"
        self.winners: list[str] = []
        self.winner: str | None = None
        self.end_reason: str | None = None
        self.fx: list[dict] = []
        self.fx_n = 0
        self.next_uid = 1
        self.next_cid = 1
        self.offer_n = 0
        self.seq = 0
        self.eliminated: list[str] = []
        self.war_since: dict[str, int] = {}
        self.log: list[dict] = []
        self._rng = None
        self._reindex()

    # ================================================================ setup

    @classmethod
    def start(cls, entrants: list[dict], *, rng=None, size: int = 0, map_type: int = 0, victory: int = 0,
              rounds: int = 60, peace_start: bool = True, wilds: bool = True, teams: int = 0) -> "Game":
        """``entrants``: [{id, name, tribe, ai, level, team}] in seat order."""
        rng = rng or random.Random()
        if len(entrants) < 2:
            raise SovError("You need at least two tribes — add an AI tribe or wait for a friend")
        if len(entrants) > 8:
            raise SovError("At most 8 tribes can play")
        g = cls()
        g._rng = rng
        g.settings = {"size": size, "map_type": map_type, "victory": victory, "rounds": rounds,
                      "peace_start": peace_start, "wilds": wilds, "teams": teams,
                      "humans": sum(1 for e in entrants if not e.get("ai"))}
        people = list(entrants)
        if teams:
            # teammates sit together so a team always shares a slot
            by_team: dict[int, list] = {}
            for e in people:
                by_team.setdefault(e.get("team") or 1, []).append(e)
            groups = list(by_team.values())
            rng.shuffle(groups)
            for grp in groups:
                rng.shuffle(grp)
            people = [e for grp in groups for e in grp]
        else:
            rng.shuffle(people)
        try:
            world = generate(rng, tribes=[e["tribe"] for e in people], size=size, map_type=map_type,
                             wilds=wilds, crown=victory == 1)
        except MapError as e:
            raise SovError(str(e)) from None
        g.w, g.h = world["w"], world["h"]
        g.terrain = list(world["terrain"])
        g.res = dict(world["res"])
        g._reindex()
        for seat, e in enumerate(people):
            g.add_player(e["id"], e["name"], e["tribe"], ai=bool(e.get("ai")), level=int(e.get("level", 1)),
                         team=e.get("team") if teams else None)
        # relations
        for a in g.order:
            for b in g.order:
                if a < b:
                    pa, pb = g.players[a], g.players[b]
                    if teams and pa["team"] == pb["team"]:
                        g.rel[_key(a, b)] = "ally"
                    else:
                        g.rel[_key(a, b)] = "peace" if peace_start else "war"
        # cities (capitals first so they claim their land before any neighbour)
        for c in sorted(world["cities"], key=lambda c: c["seat"] is None):
            seat = c["seat"]
            owner = g.order[seat] if seat is not None else None
            name = CAPITAL_NAMES[g.players[owner]["tribe"]] if owner else c["name"]
            g.add_city(c["tile"], owner, name=name, capital=owner is not None)
        if world["crown"] is not None:
            g.crown = g.add_city(world["crown"], None, name="The Crown", level=3, crown=True)["id"]
        # starting units: a warrior and a scout by the capital
        for pid in g.order:
            p = g.players[pid]
            cap = g.cities[p["capital"]]
            g._spawn(pid, "warrior", cap["tile"], fresh=False)
            spot = g._free_near(cap["tile"], land=True)
            if spot is not None:
                g._spawn(pid, unit_for(p["tribe"], "scout"), spot, fresh=False)
        # the wilds
        g.ruins = list(world["ruins"])
        for tile, beast in world["lairs"].items():
            g.lairs[tile] = beast
            g._spawn(WILD, beast, tile, fresh=False)
        if g.crown:
            g._spawn(WILD, "titan", g.cities[g.crown]["tile"], fresh=False)
        g._say(f"👑 A new age begins — {len(g.order)} tribes on a {world['w']}×{world['h']} world", kind="system")
        g._new_round(rng)
        return g

    def add_player(self, pid, name, tribe, *, ai=False, level=1, team=None) -> dict:
        p = {"id": pid, "name": name, "tribe": tribe, "seat": len(self.order), "ai": ai, "level": level, "team": team,
             "alive": True, "gold": START_GOLD + (4 if tribe == "goldmarch" else 0), "techs": [TRIBES[tribe]["tech"]],
             "capital": None, "kills": 0, "explored": "0" * (self.w * self.h), "met": [], "done": False,
             "left": False, "score_bonus": 0}
        self.players[pid] = p
        self.order.append(pid)
        return p

    def add_city(self, tile, owner=None, *, name=None, level=1, capital=False, crown=False) -> dict:
        cid = self._new_cid()
        c = {"id": cid, "tile": tile, "name": name or f"City {cid}", "owner": owner, "level": level, "pop": 0,
             "capital": capital, "radius": 1, "perks": [], "bonus": 0, "walls": crown, "lookout": crown,
             "trained": False, "crown": crown, "pending": [], "since": 0}
        self.cities[cid] = c
        self.city_at[tile] = cid
        if owner:
            if capital:
                self.players[owner]["capital"] = cid
            self._claim(c, 1)
        return c

    def _reindex(self) -> None:
        self.hx = hexes(self.w, self.h) if self.w else None
        self.at = {u["tile"]: uid for uid, u in self.units.items()}
        self.city_at = {c["tile"]: cid for cid, c in self.cities.items()}
        self.road_set = set(self.roads)
        self._vis = {}

    def _new_cid(self) -> str:
        cid = f"c{self.next_cid}"
        self.next_cid += 1
        return cid

    # ================================================================ small helpers

    def _say(self, text: str, kind: str = "action", pid: str | None = None, **extra) -> None:
        e = {"text": text, "kind": kind}
        if pid and pid in self.players and not self.players[pid]["ai"]:
            e["pid"] = pid
        e.update(extra)
        self.log.append(e)

    def name(self, pid) -> str:
        if pid == WILD:
            return "The wilds"
        p = self.players.get(pid)
        return p["name"] if p else "Someone"

    def _fx(self, kind: str, tiles: list[int], **data) -> None:
        self.fx_n += 1
        self.fx.append({"n": self.fx_n, "k": kind, "tiles": tiles, **data})
        if len(self.fx) > FX_KEEP:
            del self.fx[: len(self.fx) - FX_KEEP]

    def has(self, pid, tech) -> bool:
        p = self.players.get(pid)
        return bool(p) and tech in p["techs"]

    def tribe(self, pid):
        p = self.players.get(pid)
        return p["tribe"] if p else None

    def relation(self, a, b) -> str:
        if a == b:
            return "self"
        if a == WILD or b == WILD:
            return "war"
        if a is None or b is None:
            return "neutral"
        return self.rel.get(_key(a, b), "war")

    def hostile(self, a, b) -> bool:
        return a != b and a is not None and b is not None and self.relation(a, b) == "war"

    def friendly(self, a, b) -> bool:
        return a == b or self.relation(a, b) == "ally"

    def owner_of(self, tile):
        cid = self.terr.get(tile)
        return self.cities[cid]["owner"] if cid else None

    def city_of_tile(self, tile):
        cid = self.terr.get(tile)
        return self.cities[cid] if cid else None

    def my_cities(self, pid) -> list[dict]:
        return [c for c in self.cities.values() if c["owner"] == pid]

    def my_units(self, pid) -> list[dict]:
        return [u for u in self.units.values() if u["owner"] == pid]

    def alive(self) -> list[str]:
        return [pid for pid in self.order if self.players[pid]["alive"]]

    def active(self) -> list[str]:
        if self.phase != "play" or not self.slots or self.slot_i >= len(self.slots):
            return []
        return [pid for pid in self.slots[self.slot_i] if self.players[pid]["alive"]]

    def army_cap(self, pid) -> int:
        return sum(c["level"] + 1 for c in self.my_cities(pid))

    def army(self, pid) -> int:
        return sum(1 for u in self.units.values() if u["owner"] == pid)

    def stat(self, u, key):
        base = UNITS[u["type"]][key]
        if key == "atk":
            return base + u.get("atk_b", 0)
        return base

    def max_mp(self, u) -> int:
        spec = UNITS[u["type"]]
        pid = u["owner"]
        tribe = self.tribe(pid)
        if u.get("emb"):
            mp = 3 + (1 if tribe == "tidekin" else 0)
        else:
            mp = spec["mp"]
            if tribe == "windriders" and "mounted" in spec["ab"]:
                mp += 1
        if (u.get("emb") or "naval" in spec["ab"]) and self._wonder_owner("lighthouse") == pid:
            mp += 1
        mp += u.get("mp_b", 0)
        return mp * 2

    def sight(self, u) -> int:
        spec = UNITS[u["type"]]
        r = max(2 if "eyes" in spec["ab"] else 1, spec["rng"])  # you see at least as far as you shoot
        if self.terrain[u["tile"]] in "hm":
            r += 1
        if self.has(u["owner"], "tracking"):
            r += 1
        if (u.get("emb") or "naval" in spec["ab"]) and self.has(u["owner"], "cartography"):
            r += 1
        return r

    def _wonder_owner(self, wid):
        tile = self.wonders.get(wid)
        return self.owner_of(tile) if tile is not None else None

    def _free_near(self, tile, land=True):
        for t in self.hx.within(tile, 2):
            if t == tile or t in self.at:
                continue
            if land and self.terrain[t] not in LAND:
                continue
            if land and self.terrain[t] == "m":
                continue
            return t
        return None

    def _spawn(self, owner, utype, tile, fresh=True) -> dict:
        uid = f"u{self.next_uid}"
        self.next_uid += 1
        spec = UNITS[utype]
        u = {"id": uid, "type": utype, "owner": owner, "tile": tile, "hp": spec["hp"], "mhp": spec["hp"],
             "atk_b": 0, "mp_b": 0, "kills": 0, "promos": [], "mp": 0, "moved": False, "attacked": False,
             "acted": False, "fort": False, "emb": False, "fresh": fresh, "steps": 0, "start": tile, "rested": False}
        u["mp"] = 0 if fresh else self.max_mp(u)
        self.units[uid] = u
        self.at[tile] = uid
        self._vis = {}
        return u

    def _kill(self, u) -> None:
        self.units.pop(u["id"], None)
        if self.at.get(u["tile"]) == u["id"]:
            del self.at[u["tile"]]
        self._vis = {}

    def _move_unit(self, u, tile) -> None:
        if self.at.get(u["tile"]) == u["id"]:
            del self.at[u["tile"]]
        u["tile"] = tile
        self.at[tile] = u["id"]
        self._vis = {}

    # ================================================================ territory & sight

    def _claim(self, c, radius) -> None:
        for t in self.hx.within(c["tile"], radius):
            if t not in self.terr:
                self.terr[t] = c["id"]
        self.terr[c["tile"]] = c["id"]
        self._vis = {}

    def sight_of(self, pid) -> set:
        """Tiles ``pid`` (and its allies) can see right now."""
        got = self._vis.get(pid)
        if got is not None:
            return got
        friends = [q for q in self.order if q == pid or self.relation(pid, q) == "ally"]
        seen = set()
        for q in friends:
            seen |= self._own_sight(q)
        self._vis[pid] = seen
        return seen

    def _own_sight(self, pid) -> set:
        seen = set()
        for u in self.units.values():
            if u["owner"] == pid:
                seen.update(self.hx.within(u["tile"], self.sight(u)))
        for c in self.cities.values():
            if c["owner"] == pid:
                r = c["radius"] + 1 + (2 if c["lookout"] else 0)
                seen.update(self.hx.within(c["tile"], r))
        return seen

    def _explore(self, pid, tiles) -> None:
        p = self.players.get(pid)
        if not p:
            return
        ex = p["explored"]
        if all(ex[t] == "1" for t in tiles):
            return
        arr = bytearray(ex, "ascii")
        for t in tiles:
            arr[t] = 49
        p["explored"] = arr.decode("ascii")

    def _refresh(self, pid) -> None:
        """After ``pid`` acts: explore what it now sees, and meet whoever is in view."""
        if pid not in self.players:
            return
        seen = self._own_sight(pid)
        self._explore(pid, seen)
        p = self.players[pid]
        met = set(p["met"])
        for t in seen:
            uid = self.at.get(t)
            other = self.units[uid]["owner"] if uid else None
            cid = self.city_at.get(t)
            for o in (other, self.cities[cid]["owner"] if cid else None):
                if o and o != pid and o != WILD and o not in met:
                    met.add(o)
                    q = self.players[o]
                    if pid not in q["met"]:
                        q["met"].append(pid)
        p["met"] = sorted(met)

    def explored_by(self, pid) -> bytearray:
        """Explored tiles, merged with allies' maps."""
        p = self.players.get(pid)
        if not p:
            return bytearray(b"1" * (self.w * self.h))
        arr = bytearray(p["explored"], "ascii")
        for q in self.order:
            if q != pid and self.relation(pid, q) == "ally":
                other = self.players[q]["explored"]
                for i, ch in enumerate(other):
                    if ch == "1":
                        arr[i] = 49
        return arr

    # ================================================================ economy

    def tech_cost(self, pid, tech) -> int:
        p = self.players[pid]
        tier = TECHS[tech]["tier"]
        n = max(1, len(self.my_cities(pid)))
        cost = TECH_BASE[tier] + tier * (n - 1)
        off = 0.0
        if p["tribe"] == "sunscribes":
            off += 0.2
        if "philosophy" in p["techs"]:
            off += 0.15
        if self._wonder_owner("hall") == pid:
            off += 0.15
        if any(tech in self.players[q]["techs"] for q in p["met"] if q in self.players):
            off += DIFFUSION
        off = min(0.5, off)
        return max(1, int(cost * (1 - off) + 0.5))

    def can_research(self, pid, tech) -> str | None:
        if tech not in TECHS:
            return "Unknown tech"
        p = self.players[pid]
        if tech in p["techs"]:
            return "Already known"
        req = TECHS[tech]["req"]
        if req and req not in p["techs"]:
            return f"Needs {TECHS[req]['name']}"
        return None

    def _connected_cities(self, pid) -> set:
        p = self.players[pid]
        cap = self.cities.get(p["capital"]) if p["capital"] else None
        if not cap or not self.has(pid, "roads"):
            return set()
        own_city_tiles = {c["tile"] for c in self.my_cities(pid)}
        net = self.road_set | own_city_tiles
        seen = {cap["tile"]}
        q = deque([cap["tile"]])
        while q:
            t = q.popleft()
            for u in self.hx.nb[t]:
                if u in net and u not in seen and self.terrain[u] in LAND:
                    seen.add(u)
                    q.append(u)
        return {self.city_at[t] for t in seen if t in own_city_tiles}

    def besieged(self, c) -> bool:
        uid = self.at.get(c["tile"])
        return bool(uid) and self.hostile(self.units[uid]["owner"], c["owner"])

    def income_parts(self, pid) -> dict:
        p = self.players[pid]
        linked = self._connected_cities(pid)
        parts = {"cities": 0, "buildings": 0, "other": 0}
        mine_bonus = 1 if p["tribe"] == "ironpeak" else 0
        for c in self.my_cities(pid):
            if self.besieged(c):
                continue
            g = c["level"] + c["bonus"]
            if c["capital"]:
                g += CAPITAL_GOLD + (1 if p["tribe"] == "goldmarch" else 0) + (1 if "writing" in p["techs"] else 0)
            elif c["id"] in linked:
                g += 1
            if c["crown"]:
                g += CROWN_GOLD
            parts["cities"] += g
        for tile, kind in self.imp.items():
            if self.owner_of(tile) != pid:
                continue
            c = self.city_of_tile(tile)
            if c and self.besieged(c):
                continue
            if kind == "mine":
                parts["buildings"] += 1 + mine_bonus
            elif kind == "trade":
                parts["buildings"] += 2
            elif kind == "harbor":
                parts["buildings"] += 1
            elif kind == "forge":
                n = sum(1 for t in self.hx.nb[tile] if self.imp.get(t) == "mine" and self.owner_of(t) == pid)
                parts["buildings"] += min(3, n)
            elif kind == "market":
                n = sum(1 for t in self.hx.nb[tile] if self.imp.get(t) in POP_BUILDINGS and self.owner_of(t) == pid)
                parts["buildings"] += min(4, n)
        if "statecraft" in p["techs"]:
            parts["other"] += sum(1 for q in self.alive() if q != pid and self.relation(pid, q) in ("peace", "ally"))
        if self._wonder_owner("bazaar") == pid:
            parts["other"] += 4
        if p["ai"]:
            parts["other"] += AI_GOLD.get(p["level"], 0)
        return parts

    def income(self, pid) -> int:
        return max(0, sum(self.income_parts(pid).values()))

    def score(self, pid) -> int:
        p = self.players[pid]
        cities = self.my_cities(pid)
        s = sum(c["level"] * 10 for c in cities)
        s += len(p["techs"]) * 5
        s += sum(1 for t, cid in self.terr.items() if self.cities[cid]["owner"] == pid)
        s += sum(WONDER_SCORE for w in self.wonders if self._wonder_owner(w) == pid)
        s += p["kills"] * 2 + p["score_bonus"]
        return s

    def _grow(self, c, n) -> None:
        if c["owner"] is None or n <= 0:
            return
        c["pop"] += n
        while c["pop"] >= c["level"] + 1:
            c["pop"] -= c["level"] + 1
            c["level"] += 1
            c["pending"].append(c["level"])
            self._say(f"🎉 {c['name']} grows to level {c['level']}", kind="good", pid=c["owner"])
            self._fx("lvl", [c["tile"]], city=c["id"], lv=c["level"])

    # ================================================================ movement

    def _passable(self, u, tile, frm) -> str | None:
        """Can ``u`` step from ``frm`` onto ``tile`` (ignoring move points)? None = yes, else why not."""
        pid = u["owner"]
        spec = UNITS[u["type"]]
        t = self.terrain[tile]
        naval = "naval" in spec["ab"]
        cid = self.city_at.get(tile)
        if naval:
            if t in LAND:
                if not cid or self.cities[cid]["owner"] != pid:
                    return "Ships stay on water (or in your own coastal cities)"
            elif t == "o" and not self.has(pid, "navigation"):
                return "The open ocean needs Navigation"
        else:
            if t == "m" and not self.has(pid, "climbing"):
                return "Mountains need Climbing"
            if t not in LAND:
                if not (self.has(pid, "sailing") or self.tribe(pid) == "tidekin"):
                    return "Crossing water needs Sailing"
                if t == "o" and not self.has(pid, "navigation"):
                    return "The open ocean needs Navigation"
        # borders of a tribe at peace are closed
        owner = self.owner_of(tile)
        if owner and owner != pid and self.relation(pid, owner) == "peace" and self.owner_of(frm) != owner:
            return f"{self.name(owner)}'s borders are closed while you're at peace"
        if cid:
            co = self.cities[cid]["owner"]
            if co and co != pid and not self.hostile(pid, co):
                return "That's a friendly city"
        return None

    def _step_cost(self, u, frm, to) -> int | None:
        """Move-point cost of one step (None means "all that's left": embarking or landing)."""
        spec = UNITS[u["type"]]
        tf, tt = self.terrain[frm], self.terrain[to]
        if "naval" in spec["ab"]:
            return 2
        if (tf in LAND) != (tt in LAND):
            if self.city_at.get(frm) is not None and tt not in LAND:
                return None
            return None
        if tt not in LAND:
            return 2
        on_road = lambda x: x in self.road_set or x in self.city_at  # noqa: E731
        if on_road(frm) and on_road(to):
            return ROAD_STEP
        if tt == "f" and (self.tribe(u["owner"]) == "greenwardens"):
            return 2
        return MOVE_COST[tt]

    def _zoc(self, u, tile) -> bool:
        if {"slip", "unstoppable"} & set(UNITS[u["type"]]["ab"]):
            return False
        pid = u["owner"]
        for t in self.hx.nb[tile]:
            uid = self.at.get(t)
            if uid and self.hostile(pid, self.units[uid]["owner"]):
                return True
        return False

    def can_move(self, u) -> bool:
        if u["fresh"] or u["mp"] <= 0 or "beast" in UNITS[u["type"]]["ab"]:
            return False
        if u["attacked"] and "skirmish" not in UNITS[u["type"]]["ab"]:
            return False
        return True

    def reach(self, u) -> dict:
        """{tile: (mp_left, prev_tile)} for every tile ``u`` can end its move on."""
        best = self._search(u)
        return {t: v for t, v in best.items() if t != u["tile"] and t not in self.at}

    def _search(self, u) -> dict:
        if not self.can_move(u):
            return {}
        start = u["tile"]
        full = u["mp"] >= self.max_mp(u) and not u["moved"]
        best = {start: (u["mp"], None)}
        heap = [(-u["mp"], start)]
        while heap:
            neg, t = heapq.heappop(heap)
            mp = -neg
            if best.get(t, (-1,))[0] != mp:
                continue
            if mp <= 0:
                continue
            if t != start and self._zoc(u, t):
                continue
            for nb in self.hx.nb[t]:
                occ = self.at.get(nb)
                if occ:
                    other = self.units[occ]
                    if not self.friendly(u["owner"], other["owner"]):
                        continue
                if self._passable(u, nb, t):
                    continue
                cost = self._step_cost(u, t, nb)
                if cost is None:
                    left = 0
                elif cost <= mp:
                    left = mp - cost
                elif full and t == start:
                    left = 0
                else:
                    continue
                if (self.terrain[nb] in LAND) != (self.terrain[t] in LAND) and "naval" not in UNITS[u["type"]]["ab"]:
                    left = 0  # embarking or landing takes the rest of the turn
                if self._zoc(u, nb):
                    left = 0
                if left > best.get(nb, (-1,))[0]:
                    best[nb] = (left, t)
                    heapq.heappush(heap, (-left, nb))
        return best

    @staticmethod
    def _path(best, start, to) -> list[int]:
        path = [to]
        cur = to
        while cur != start and len(path) < 200:
            prev = best.get(cur, (0, None))[1]
            if prev is None:
                break
            path.append(prev)
            cur = prev
        return list(reversed(path))

    # ================================================================ combat

    def _def_mult(self, u) -> float:
        tile = u["tile"]
        pid = u["owner"]
        t = self.terrain[tile]
        spec = UNITS[u["type"]]
        if u.get("emb") or "naval" in spec["ab"] or t not in LAND:
            m = 1.0
        else:
            m = TERRAIN_DEF[t]
            if t == "f" and (self.tribe(pid) == "greenwardens" or self.has(pid, "tracking")):
                m = 1.5
        cid = self.city_at.get(tile)
        if cid:
            c = self.cities[cid]
            if c["owner"] == pid or (c["owner"] is None and pid == WILD):
                m = max(m, WALLS_DEF if c["walls"] else CITY_DEF)
        elif self.imp.get(tile) == "fort" and self.owner_of(tile) == pid:
            m = max(m, FORT_DEF)
        if self.tribe(pid) == "ironpeak" and t in "hm":
            m *= 1.25
        if pid != WILD and self.owner_of(tile) == pid and self._wonder_owner("citadel") == pid:
            m *= 1.25
        if u["fort"]:
            m *= FORTIFY
        return m

    def _def_value(self, u) -> float:
        d = UNITS[u["type"]]["def"]
        if u.get("emb") and self.tribe(u["owner"]) != "tidekin":
            d = 1
        return d

    @staticmethod
    def _hpf(hp, mhp) -> float:
        return 0.5 + 0.5 * max(0, hp) / mhp

    def preview(self, a, d) -> dict:
        """What attacking ``d`` with ``a`` would do: damage dealt, damage taken back, kills."""
        sa, sd = UNITS[a["type"]], UNITS[d["type"]]
        base_a = self.stat(a, "atk") * self._hpf(a["hp"], a["mhp"])
        A = base_a
        friends = 0
        for t in self.hx.nb[d["tile"]]:
            uid = self.at.get(t)
            if uid and uid != a["id"]:
                o = self.units[uid]["owner"]
                if self.friendly(a["owner"], o) and UNITS[self.units[uid]["type"]]["atk"] > 0:
                    friends += 1
        A *= 1 + FLANK_PER * min(FLANK_MAX, friends)
        if "charge" in sa["ab"] and a["steps"] >= 2:
            A *= 1.5
        if "frenzy" in sa["ab"] and a["hp"] * 2 <= a["mhp"]:
            A *= 1.5
        if "siege" in sa["ab"] and (d["tile"] in self.city_at or self.imp.get(d["tile"]) == "fort"):
            A *= 1.5
        if "brace" in sa["ab"] and "mounted" in sd["ab"]:
            A *= 2
        dmult = self._def_mult(d)
        brace = 2 if ("brace" in sd["ab"] and "mounted" in sa["ab"]) else 1
        D = self._def_value(d) * self._hpf(d["hp"], d["mhp"]) * dmult * brace
        dmg = int(STRIKE * A / (A + D) + 0.5) if A > 0 else 0
        dmg = max(1 if A > 0 else 0, dmg)
        kill = dmg >= d["hp"]
        ret = 0
        dist = self.hx.dist(a["tile"], d["tile"])
        if not kill and dist <= sd["rng"] and self._def_value(d) > 0:
            hp2 = d["hp"] - dmg
            D2 = self._def_value(d) * self._hpf(hp2, d["mhp"]) * dmult * brace
            ret = int(COUNTER * D2 / (base_a + D2) + 0.5)
        return {"dmg": dmg, "ret": ret, "kill": kill, "die": ret >= a["hp"]}

    def can_attack(self, u) -> bool:
        spec = UNITS[u["type"]]
        if u["fresh"] or u["attacked"] or self.stat(u, "atk") <= 0 or u.get("emb") or "beast" in spec["ab"]:
            return False
        if "setup" in spec["ab"] and u["moved"]:
            return False
        return True

    def targets(self, u) -> dict:
        """{tile: preview} for every enemy ``u`` can attack right now."""
        if not self.can_attack(u):
            return {}
        pid = u["owner"]
        rng = UNITS[u["type"]]["rng"]
        seen = self.sight_of(pid) if pid in self.players else None
        out = {}
        for t in self.hx.within(u["tile"], rng):
            uid = self.at.get(t)
            if not uid or t == u["tile"]:
                continue
            d = self.units[uid]
            if not self.hostile(pid, d["owner"]):
                continue
            if seen is not None and t not in seen:
                continue
            out[t] = self.preview(u, d)
        return out

    def _resolve_attack(self, a, d) -> None:
        pid = a["owner"]
        pv = self.preview(a, d)
        at_tile, df_tile = a["tile"], d["tile"]
        d["hp"] -= pv["dmg"]
        a["attacked"] = True
        a["acted"] = True
        a["fort"] = False
        if "skirmish" not in UNITS[a["type"]]["ab"]:
            a["mp"] = 0
        killed = d["hp"] <= 0
        advanced = False
        died = False
        if killed:
            self._on_kill(a, d)
            if UNITS[a["type"]]["rng"] == 1 and self.hx.dist(at_tile, df_tile) == 1 and df_tile not in self.at:
                if not self._passable(a, df_tile, at_tile) and (self.terrain[df_tile] in LAND) == (self.terrain[at_tile] in LAND):
                    self._move_unit(a, df_tile)
                    advanced = True
                    self._enter_tile(a)
        elif pv["ret"]:
            a["hp"] -= pv["ret"]
            if a["hp"] <= 0:
                died = True
                self._on_kill(d, a)
        self._fx("atk", [at_tile, df_tile], a=a["id"], d=d["id"], ak=a["type"], dk=d["type"], dmg=pv["dmg"],
                 ret=0 if killed else pv["ret"], kill=killed, die=died, adv=advanced,
                 ao=self._seat(a["owner"]), do=self._seat(d["owner"]))
        what = UNITS[d["type"]]["name"]
        if killed:
            self._say(f"⚔️ {self.name(pid)}'s {UNITS[a['type']]['name']} destroys {self.name(d['owner'])}'s {what}",
                      kind="fight", pid=pid)
        elif died:
            self._say(f"⚔️ {self.name(pid)}'s {UNITS[a['type']]['name']} falls attacking {self.name(d['owner'])}'s {what}",
                      kind="fight", pid=pid)
        if pid in self.players:
            self._refresh(pid)

    def _seat(self, pid):
        p = self.players.get(pid)
        return p["seat"] if p else -1

    def _on_kill(self, killer, victim) -> None:
        kp = killer["owner"]
        self._kill(victim)
        killer["kills"] += 1
        if kp in self.players:
            p = self.players[kp]
            p["kills"] += 1
            if p["tribe"] == "frostfang":
                p["gold"] += 2
            if victim["owner"] == WILD and victim["tile"] in self.lairs:
                del self.lairs[victim["tile"]]
                p["gold"] += LAIR_GOLD
                self._say(f"🏆 {p['name']} clears a beast lair (+{LAIR_GOLD} gold)", kind="good", pid=kp)

    # ================================================================ turn flow

    def _new_round(self, rng) -> None:
        self.round_no += 1
        # diplomacy agreed last round takes effect now
        for ch in self.pending:
            a, b = ch["a"], ch["b"]
            if not (self.players[a]["alive"] and self.players[b]["alive"]):
                continue
            self.rel[_key(a, b)] = ch["to"]
            if ch["to"] == "war":
                self.war_since[_key(a, b)] = self.round_no
            if ch["to"] == "peace":
                self.truce[_key(a, b)] = self.round_no + TRUCE_ROUNDS
            self._fx("rel", [], a=self._seat(a), b=self._seat(b), to=ch["to"])
        self.pending = []
        self._vis = {}
        self.offers = [o for o in self.offers if self.round_no - o["round"] <= OFFER_ROUNDS
                       and self.relation(o["from"], o["to"]) == ("war" if o["kind"] == "peace" else "peace")]
        if self._check_round_victory():
            return
        alive = self.alive()
        slot_of: dict[str, int] = {}
        for i, pid in enumerate(alive):
            s = 0
            for q in alive[:i]:
                if self.hostile(pid, q):
                    s = max(s, slot_of[q] + 1)
            slot_of[pid] = s
        n = max(slot_of.values()) + 1 if slot_of else 0
        self.slots = [[pid for pid in alive if slot_of[pid] == k] for k in range(n)]
        self.slot_i = 0
        self._start_slot(rng)

    def _start_slot(self, rng) -> None:
        self.round += 1
        self.seq += 1
        act = self.active()
        for pid in act:
            self._begin_turn(pid)
        for pid in act:
            if self.players[pid]["ai"] and self.phase == "play":
                self._ai_turn(pid, rng)

    def _ai_turn(self, pid, rng) -> None:
        try:
            _ai.play(self, pid, rng)
        except SovError:
            pass
        p = self.players[pid]
        if p["alive"]:
            self._auto_end(pid)

    def _begin_turn(self, pid) -> None:
        p = self.players[pid]
        p["done"] = False
        gain = self.income(pid)
        p["gold"] += gain
        heal_extra = (1 if "herbalism" in p["techs"] else 0) + (2 if self._wonder_owner("grove") == pid else 0)
        for u in self.my_units(pid):
            rested = not u["acted"] and not u["fresh"]
            if rested and u["hp"] < u["mhp"]:
                amt = 2 + heal_extra
                owner = self.owner_of(u["tile"])
                if owner == pid:
                    amt += 2
                    cid = self.city_at.get(u["tile"])
                    if cid and self.cities[cid]["owner"] == pid:
                        amt += 2
                u["hp"] = min(u["mhp"], u["hp"] + amt)
            u["fort"] = rested
            u["rested"] = rested
            u["acted"] = u["moved"] = u["attacked"] = u["fresh"] = False
            u["steps"] = 0
            u["start"] = u["tile"]
            u["mp"] = self.max_mp(u)
        for c in self.my_cities(pid):
            c["trained"] = False
            c["feasted"] = False
        self._refresh(pid)
        self.seq += 1

    def _auto_end(self, pid) -> None:
        p = self.players[pid]
        for c in self.my_cities(pid):
            while c["pending"]:
                lv = c["pending"][0]
                self._apply_perk(pid, c, _ai.pick_perk(self, pid, c, lv))
        p["done"] = True

    def all_in(self, present) -> bool:
        for pid in self.active():
            p = self.players[pid]
            if not p["ai"] and pid in present and not p["done"]:
                return False
        return True

    def resolve(self, rng) -> None:
        """End the current slot (anyone who hasn't ended their turn has it ended for them)."""
        if self.phase != "play":
            return
        for pid in self.active():
            if not self.players[pid]["done"]:
                self._auto_end(pid)
        self._next_slot(rng)

    def _next_slot(self, rng) -> None:
        if self.phase != "play":
            return
        self.slot_i += 1
        while self.slot_i < len(self.slots) and not self.active():
            self.slot_i += 1
        if self.slot_i >= len(self.slots):
            self._end_round(rng)
            if self.phase == "play":
                self._new_round(rng)
        else:
            self._start_slot(rng)

    def maybe_advance(self, rng) -> None:
        """Move on at once if the current slot has nobody left to wait for (AI-only, or everyone done)."""
        guard = 0
        while self.phase == "play" and guard < 64 and all(self.players[p]["done"] for p in self.active()):
            if any(not self.players[p]["ai"] for p in self.active()):
                break  # a human finished: the room's quick timer moves on
            self.resolve(rng)
            guard += 1

    def _end_round(self, rng) -> None:
        # beasts lash out at anything next to them
        for u in list(self.units.values()):
            if u["owner"] != WILD or u["id"] not in self.units:
                continue
            prey = []
            for t in self.hx.nb[u["tile"]]:
                uid = self.at.get(t)
                if uid and self.units[uid]["owner"] != WILD:
                    prey.append(self.units[uid])
            if prey:
                d = min(prey, key=lambda x: (x["hp"], x["id"]))
                u["attacked"] = False
                u["fresh"] = False
                self._resolve_attack(u, d)
                u["attacked"] = False
                self._check_alive(d["owner"])

    # ================================================================ victory

    def _check_round_victory(self) -> bool:
        v = self.settings.get("victory", 0)
        if v == 1 and self.crown:
            c = self.cities[self.crown]
            if c["owner"] and c["owner"] == self.crown_holder and self.round_no - self.crown_since >= CROWN_HOLD:
                self._finish(self._side_of(c["owner"]), f"held the Crown for {CROWN_HOLD} rounds")
                return True
        if v == 2 and self.round_no > self.settings.get("rounds", 60):
            self._finish_by_score(f"after {self.settings['rounds']} rounds")
            return True
        return False

    def _side_of(self, pid) -> list[str]:
        team = self.players[pid]["team"]
        if team:
            return [q for q in self.order if self.players[q]["team"] == team]
        return [q for q in self.alive() if q == pid or self.relation(pid, q) == "ally"]

    def _finish_by_score(self, reason) -> None:
        alive = self.alive()
        if self.settings.get("teams"):
            totals: dict = {}
            for q in self.order:
                totals[self.players[q]["team"]] = totals.get(self.players[q]["team"], 0) + self.score(q)
            best = max(totals.values())
            winners = [q for q in self.order if totals[self.players[q]["team"]] == best]
        else:
            best = max(self.score(q) for q in alive)
            winners = [q for q in alive if self.score(q) == best]
        self._finish(winners, reason)

    def _check_over(self) -> bool:
        if self.phase != "play":
            return True
        alive = self.alive()
        if self.settings.get("humans") and not any(not self.players[q]["ai"] for q in alive):
            self._finish_by_score("outlasted every human tribe")
            return True
        if len(alive) <= 1 or all(self.relation(a, b) == "ally" for a in alive for b in alive if a != b):
            winners = self._side_of(alive[0]) if alive else []
            self._finish(winners, "conquered the world" if len(alive) <= 1 else "rule the world together")
            return True
        return False

    def _finish(self, winners, reason) -> None:
        self.phase = "over"
        self.winners = list(winners)
        self.winner = winners[0] if winners else None
        self.end_reason = reason
        self.slots = []
        self.seq += 1
        self.round += 1
        if winners:
            names = " & ".join(self.name(w) for w in winners)
            self._say(f"👑 {names} {reason}!", kind="win")

    def _check_alive(self, pid) -> None:
        p = self.players.get(pid)
        if not p or not p["alive"]:
            return
        if self.my_cities(pid):
            return
        p["alive"] = False
        p["done"] = True
        self.eliminated.append(pid)
        for u in self.my_units(pid):
            self._kill(u)
        self.offers = [o for o in self.offers if pid not in (o["from"], o["to"])]
        self._say(f"💀 {p['name']}'s tribe has fallen", kind="system")
        self._fx("fall", [], seat=p["seat"])
        self._check_over()

    def abort(self) -> None:
        self.phase = "over"
        self.winners = []
        self.winner = None
        self.end_reason = "ended early"
        self.slots = []
        self.round += 1

    # ================================================================ guards

    def _actor(self, pid) -> dict:
        if self.phase != "play":
            raise SovError("The game is over")
        p = self.players.get(pid)
        if not p or not p["alive"]:
            raise SovError("You're not leading a tribe in this game")
        if pid not in self.active():
            raise SovError("It's not your turn")
        if p["done"]:
            raise SovError("You've ended your turn")
        return p

    def _my_unit(self, pid, uid) -> dict:
        u = self.units.get(uid) if isinstance(uid, str) else None
        if not u or u["owner"] != pid:
            raise SovError("That's not your unit")
        return u

    def _my_city(self, pid, cid) -> dict:
        c = self.cities.get(cid) if isinstance(cid, str) else None
        if not c or c["owner"] != pid:
            raise SovError("That's not your city")
        return c

    def _tile(self, t) -> int:
        if isinstance(t, bool) or not isinstance(t, int) or not 0 <= t < self.w * self.h:
            raise SovError("No such tile")
        return t

    # ================================================================ unit actions

    def move(self, pid, uid, to) -> None:
        self._actor(pid)
        u = self._my_unit(pid, uid)
        to = self._tile(to)
        if not self.can_move(u):
            raise SovError("That unit can't move any more this turn")
        best = self._search(u)
        if to == u["tile"] or to not in best or to in self.at:
            raise SovError("It can't get there this turn")
        start = u["tile"]
        path = self._path(best, start, to)
        left = best[to][0]
        was_land = self.terrain[start] in LAND
        self._move_unit(u, to)
        u["mp"] = left
        u["moved"] = True
        u["acted"] = True
        u["fort"] = False
        u["steps"] += max(1, len(path) - 1)
        if "naval" not in UNITS[u["type"]]["ab"]:
            u["emb"] = self.terrain[to] not in LAND
            if was_land and u["emb"] or (not was_land and not u["emb"]):
                u["mp"] = 0
        self._fx("move", path, u=u["id"], k=u["type"], o=self._seat(pid))
        self._enter_tile(u)
        self._refresh(pid)
        self.seq += 1

    def _enter_tile(self, u) -> None:
        """Ruins pay out to whoever steps on them."""
        tile = u["tile"]
        pid = u["owner"]
        if tile not in self.ruins or pid not in self.players:
            return
        self.ruins.remove(tile)
        rng = self._rng or random.Random()
        p = self.players[pid]
        roll = rng.random()
        if roll < 0.35:
            p["gold"] += 10
            what = "a buried treasure (+10 gold)"
        elif roll < 0.55:
            options = [t for t in TECHS if self.can_research(pid, t) is None]
            if options:
                tech = min(options, key=lambda t: (TECHS[t]["tier"], rng.random()))
                p["techs"].append(tech)
                self._on_learn(pid, tech)
                what = f"ancient scrolls: {TECHS[tech]['name']}"
            else:
                p["gold"] += 10
                what = "a buried treasure (+10 gold)"
        elif roll < 0.75:
            spot = self._free_near(tile, land=True)
            if spot is not None:
                self._spawn(pid, "swordsman", spot, fresh=True)
                what = "a lost legion — a Swordsman joins you"
            else:
                p["gold"] += 10
                what = "a buried treasure (+10 gold)"
        elif roll < 0.9:
            self._explore(pid, self.hx.within(tile, 6))
            what = "an old map of the lands around"
        else:
            cap = self.cities.get(p["capital"]) if p["capital"] else None
            if cap:
                self._grow(cap, 3)
                what = f"wandering settlers (+3 pop in {cap['name']})"
            else:
                p["gold"] += 10
                what = "a buried treasure (+10 gold)"
        self._say(f"🏺 {p['name']} explores ruins and finds {what}", kind="good", pid=pid)
        self._fx("ruin", [tile])

    def attack(self, pid, uid, target) -> None:
        self._actor(pid)
        u = self._my_unit(pid, uid)
        target = self._tile(target)
        if not self.can_attack(u):
            raise SovError("That unit can't attack right now")
        if target not in self.targets(u):
            raise SovError("Nothing to attack there")
        d = self.units[self.at[target]]
        victim = d["owner"]
        self._resolve_attack(u, d)
        if victim in self.players:
            self._check_alive(victim)
        self.seq += 1

    def capture(self, pid, uid) -> None:
        self._actor(pid)
        u = self._my_unit(pid, uid)
        cid = self.city_at.get(u["tile"])
        if not cid:
            raise SovError("There's no city here")
        c = self.cities[cid]
        why = self.capture_block(u, c)
        if why:
            raise SovError(why)
        old = c["owner"]
        p = self.players[pid]
        c["owner"] = pid
        c["since"] = self.round_no
        c["trained"] = True
        u["acted"] = True
        u["attacked"] = True
        u["mp"] = 0
        u["fort"] = False
        if old is None:
            self._claim(c, c["radius"])
            bonus = (1 if p["tribe"] == "hearthbound" else 0) + (1 if self._wonder_owner("terraces") == pid else 0)
            self._say(f"🏳️ {p['name']} takes {'the Crown' if c['crown'] else c['name']}", kind="good", pid=pid)
            if bonus:
                self._grow(c, bonus)
        else:
            self._say(f"🔥 {p['name']} captures {c['name']} from {self.name(old)}", kind="fight", pid=pid)
            if p["tribe"] == "frostfang":
                p["gold"] += 5
            c["pending"] = []
            if c["capital"]:
                c["capital"] = False
                rest = self.my_cities(old)
                if rest:
                    best = max(rest, key=lambda x: (x["level"], x["pop"], x["id"]))
                    best["capital"] = True
                    self.players[old]["capital"] = best["id"]
                else:
                    self.players[old]["capital"] = None
        if c["crown"]:
            self.crown_holder = pid
            self.crown_since = self.round_no
            self._say(f"👑 {p['name']} holds the Crown! Keep it for {CROWN_HOLD} rounds to win", kind="win", pid=pid)
        if not p["capital"] or p["capital"] not in self.cities or self.cities[p["capital"]]["owner"] != pid:
            c["capital"] = True
            p["capital"] = cid
        self._fx("cap", [c["tile"]], city=cid, o=self._seat(pid))
        self._vis = {}
        self._refresh(pid)
        if old:
            self._check_alive(old)
        self._check_over()
        self.seq += 1

    def capture_block(self, u, c) -> str | None:
        pid = u["owner"]
        if c["owner"] == pid:
            return "It's already yours"
        if "nocap" in UNITS[u["type"]]["ab"] or u.get("emb"):
            return "This unit can't capture cities"
        if u["fresh"] or u["attacked"]:
            return "This unit has already acted"
        if c["owner"] is not None:
            if not self.hostile(pid, c["owner"]):
                return "You're not at war with them"
            if u["moved"] or u["start"] != u["tile"]:
                return "Hold the city until your next turn to capture it"
        return None

    def mend(self, pid, uid) -> None:
        self._actor(pid)
        u = self._my_unit(pid, uid)
        amt = MEND_HEAL.get(u["type"])
        if not amt:
            raise SovError("Only Menders can heal")
        if u["fresh"] or u["attacked"]:
            raise SovError("That unit has already acted")
        healed = 0
        for t in self.hx.nb[u["tile"]]:
            uid2 = self.at.get(t)
            if uid2 and self.friendly(pid, self.units[uid2]["owner"]):
                v = self.units[uid2]
                gain = min(amt, v["mhp"] - v["hp"])
                if gain > 0:
                    v["hp"] += gain
                    healed += 1
        if not healed:
            raise SovError("Nobody next to it needs healing")
        u["attacked"] = True
        u["acted"] = True
        u["mp"] = 0
        self._fx("mend", [u["tile"]], u=u["id"])
        self.seq += 1

    def promote(self, pid, uid, kind) -> None:
        self._actor(pid)
        u = self._my_unit(pid, uid)
        if kind not in PROMOTIONS:
            raise SovError("Unknown promotion")
        if not self.can_promote(u):
            raise SovError("This unit hasn't earned a promotion yet")
        if kind in u["promos"]:
            raise SovError("It already has that one")
        u["promos"].append(kind)
        if kind == "hardened":
            u["mhp"] += 5
            u["hp"] = u["mhp"]
        elif kind == "fierce":
            u["atk_b"] += 1
        elif kind == "swift":
            u["mp_b"] += 1
            u["mp"] += 2
        self._say(f"⭐ {self.name(pid)}'s {UNITS[u['type']]['name']} becomes {PROMOTIONS[kind]['name']}", pid=pid)
        self.seq += 1

    def can_promote(self, u) -> bool:
        k = len(u["promos"])
        return k < len(PROMOTE_AT) and u["kills"] >= PROMOTE_AT[k] and "beast" not in UNITS[u["type"]]["ab"]

    def disband(self, pid, uid) -> None:
        self._actor(pid)
        u = self._my_unit(pid, uid)
        self._kill(u)
        self._say(f"{self.name(pid)} disbands a {UNITS[u['type']]['name']}", pid=pid)
        self.seq += 1

    def pillage(self, pid, uid) -> None:
        self._actor(pid)
        u = self._my_unit(pid, uid)
        if not self.can_pillage(u):
            raise SovError("Nothing to pillage here")
        tile = u["tile"]
        kind = self.imp.pop(tile, None)
        if tile in self.road_set:
            self.road_set.discard(tile)
            self.roads = sorted(self.road_set)
        gain = PILLAGE_GOLD * (2 if self.tribe(pid) == "frostfang" else 1)
        self.players[pid]["gold"] += gain
        u["attacked"] = u["acted"] = True
        u["mp"] = 0
        name = BUILDS[kind]["name"] if kind in BUILDS else "road"
        self._say(f"🔥 {self.name(pid)} pillages a {name.lower()} (+{gain} gold)", kind="fight", pid=pid)
        self._fx("pil", [tile])
        self.seq += 1

    def can_pillage(self, u) -> bool:
        tile = u["tile"]
        if u["fresh"] or u["attacked"] or u.get("emb") or "naval" in UNITS[u["type"]]["ab"]:
            return False
        kind = self.imp.get(tile)
        if not (kind in BUILDS or tile in self.road_set) or (kind and kind.startswith("w:")):
            return False
        if tile in self.city_at:
            return False
        owner = self.owner_of(tile)
        return owner is not None and self.hostile(u["owner"], owner)

    # ================================================================ city & empire actions

    def train(self, pid, cid, utype) -> None:
        p = self._actor(pid)
        c = self._my_city(pid, cid)
        why = self.train_block(pid, c, utype)
        if why:
            raise SovError(why)
        cost = UNITS[utype]["cost"]
        p["gold"] -= cost
        c["trained"] = True
        u = self._spawn(pid, utype, c["tile"], fresh=True)
        self._fx("train", [c["tile"]], u=u["id"], k=utype, o=p["seat"])
        self._refresh(pid)
        self.seq += 1

    def train_block(self, pid, c, utype) -> str | None:
        p = self.players[pid]
        if utype not in trainable_for(p["tribe"]):
            return "Your tribe can't train that"
        spec = UNITS[utype]
        if spec["tech"] and spec["tech"] not in p["techs"]:
            return f"Needs {TECHS[spec['tech']]['name']}"
        if c["trained"]:
            return "This city already trained a unit this turn"
        if c["tile"] in self.at:
            return "The city tile is occupied"
        if "naval" in spec["ab"] and not any(self.terrain[t] == "w" for t in self.hx.nb[c["tile"]]):
            return "Ships need a coastal city"
        if self.army(pid) >= self.army_cap(pid):
            return "Your army is at its limit — grow your cities"
        if p["gold"] < spec["cost"]:
            return "Not enough gold"
        return None

    def research(self, pid, tech) -> None:
        p = self._actor(pid)
        why = self.can_research(pid, tech) if isinstance(tech, str) else "Unknown tech"
        if why:
            raise SovError(why)
        cost = self.tech_cost(pid, tech)
        if p["gold"] < cost:
            raise SovError("Not enough gold")
        p["gold"] -= cost
        p["techs"].append(tech)
        self._on_learn(pid, tech)
        self._say(f"📜 {p['name']} discovers {TECHS[tech]['name']}", pid=pid)
        self.seq += 1

    def _on_learn(self, pid, tech) -> None:
        if tech == "cartography":
            coast = [t for t in range(self.w * self.h) if self.terrain[t] not in LAND
                     and any(self.terrain[u] in LAND for u in self.hx.nb[t])]
            self._explore(pid, coast)
        self._vis = {}

    def build(self, pid, tile, kind) -> None:
        p = self._actor(pid)
        tile = self._tile(tile)
        why = self.build_block(pid, tile, kind)
        if why:
            raise SovError(why)
        if kind.startswith("w:"):
            wid = kind[2:]
            spec = WONDERS[wid]
            p["gold"] -= spec["cost"]
            self.imp[tile] = kind
            self.wonders[wid] = tile
            self._say(f"🏛️ {p['name']} completes the {spec['name']}!", kind="win", pid=pid)
            self._fx("wonder", [tile], w=wid)
            if wid == "terraces":
                for c in self.my_cities(pid):
                    self._grow(c, 1)
            self.seq += 1
            return
        b = BUILDS[kind]
        c = self.city_of_tile(tile)
        p["gold"] -= b["cost"]
        pop = b.get("pop", 0)
        if b["kind"] == "harvest":
            self.res.pop(tile, None)
        elif b["kind"] == "clear":
            self.terrain[tile] = "g"
            self.res.pop(tile, None)
            p["gold"] += b["gain"]
        elif b["kind"] == "road":
            self.road_set.add(tile)
            self.roads = sorted(self.road_set)
        else:
            if b["on"] in RESOURCES:
                self.res.pop(tile, None)
            self.imp[tile] = kind
            near = b.get("near")
            if near:
                pop = sum(1 for t in self.hx.nb[tile] if self.imp.get(t) == near and self.owner_of(t) == pid) \
                    if kind in ("mill", "sawmill") else 0
            if kind == "farm":
                pop += sum(1 for t in self.hx.nb[tile] if self.imp.get(t) == "mill" and self.owner_of(t) == pid)
            if kind == "lumber":
                pop += sum(1 for t in self.hx.nb[tile] if self.imp.get(t) == "sawmill" and self.owner_of(t) == pid)
        if c and pop:
            self._grow(c, pop)
        self._fx("build", [tile], b=kind)
        self.seq += 1

    def build_block(self, pid, tile, kind) -> str | None:
        p = self.players[pid]
        if not isinstance(kind, str):
            return "Unknown building"
        if kind.startswith("w:"):
            wid = kind[2:]
            spec = WONDERS.get(wid)
            if not spec:
                return "Unknown wonder"
            if spec["tech"] not in p["techs"]:
                return f"Needs {TECHS[spec['tech']]['name']}"
            if wid in self.wonders:
                return "Someone already built it"
            if self.owner_of(tile) != pid:
                return "Build wonders inside your borders"
            if not self._open_tile(tile):
                return "Wonders need an empty land tile"
            if p["gold"] < spec["cost"]:
                return "Not enough gold"
            return None
        b = BUILDS.get(kind)
        if not b:
            return "Unknown building"
        if b["tech"] not in p["techs"]:
            return f"Needs {TECHS[b['tech']]['name']}"
        uid = self.at.get(tile)
        if uid and self.hostile(pid, self.units[uid]["owner"]):
            return "An enemy is standing there"
        owner = self.owner_of(tile)
        t = self.terrain[tile]
        if kind == "road":
            if t not in LAND or tile in self.city_at:
                return "Roads go on land"
            if tile in self.road_set:
                return "There's already a road"
            if owner not in (None, pid):
                return "You can't build roads in someone else's land"
            if owner is None and not self._explored(pid, tile):
                return "Explore there first"
        else:
            if owner != pid:
                return "That's outside your borders"
            if tile in self.city_at:
                return "Not on a city"
            on = b["on"]
            if on in RESOURCES:
                if self.res.get(tile) != on:
                    return f"Needs {RESOURCES[on]['name'].lower()} on the tile"
                if tile in self.imp:
                    return "Something's built there already"
            elif on == "forest":
                if t != "f" or tile in self.imp:
                    return "Needs an empty forest"
                if kind == "lumber" and tile in self.res:
                    return "Hunt the game here first (or clear the forest)"
            elif on == "open":
                if not self._open_tile(tile):
                    return "Needs an empty land tile (no resource, not a mountain)"
            elif on == "shallow":
                if t != "w" or tile in self.imp or tile in self.res:
                    return "Needs empty shallow water"
            if b.get("near") and not any(self.imp.get(x) == b["near"] and self.owner_of(x) == pid for x in self.hx.nb[tile]):
                return f"Must be next to a {BUILDS[b['near']]['name'].lower()}"
            if b.get("one"):
                c = self.city_of_tile(tile)
                if any(self.imp.get(x) == kind and self.terr.get(x) == c["id"] for x in self.hx.within(c["tile"], 2)):
                    return f"{c['name']} already has a {b['name'].lower()}"
        if p["gold"] < b["cost"]:
            return "Not enough gold"
        return None

    def _open_tile(self, tile) -> bool:
        return (self.terrain[tile] in "gfh" and tile not in self.res and tile not in self.imp
                and tile not in self.city_at and tile not in self.ruins)

    def _explored(self, pid, tile) -> bool:
        p = self.players.get(pid)
        return bool(p) and p["explored"][tile] == "1"

    def feast_cost(self, c) -> int:
        return FEAST_BASE + FEAST_PER * c["level"]

    def feast_block(self, pid, c) -> str | None:
        if "festivals" not in self.players[pid]["techs"]:
            return "Feasts need Festivals"
        if c.get("feasted"):
            return "This city already feasted this turn"
        if self.players[pid]["gold"] < self.feast_cost(c):
            return "Not enough gold"
        return None

    def feast(self, pid, cid) -> None:
        p = self._actor(pid)
        c = self._my_city(pid, cid)
        why = self.feast_block(pid, c)
        if why:
            raise SovError(why)
        p["gold"] -= self.feast_cost(c)
        c["feasted"] = True
        self._fx("feast", [c["tile"]], city=cid)
        self._grow(c, 1)
        self.seq += 1

    def choose(self, pid, cid, perk) -> None:
        self._actor(pid)
        c = self._my_city(pid, cid)
        if not c["pending"]:
            raise SovError("Nothing to choose here")
        opts = PERKS[min(5, c["pending"][0])]
        if perk not in opts:
            raise SovError("Pick one of the offered rewards")
        self._apply_perk(pid, c, perk)
        self.seq += 1

    def _apply_perk(self, pid, c, perk) -> None:
        c["pending"].pop(0)
        c["perks"].append(perk)
        p = self.players[pid]
        if perk == "workshop":
            c["bonus"] += 1
        elif perk == "guild":
            c["bonus"] += 2
        elif perk == "monument":
            c["bonus"] += 3
            p["score_bonus"] += 20
        elif perk == "lookout":
            c["lookout"] = True
        elif perk == "walls":
            c["walls"] = True
        elif perk == "treasury":
            p["gold"] += 6
        elif perk == "granary":
            self._grow(c, 2)
        elif perk == "borders":
            c["radius"] = 2
            self._claim(c, 2)
        elif perk in ("recruits", "champion"):
            utype = "warrior" if perk == "recruits" else "champion"
            spot = c["tile"] if c["tile"] not in self.at else self._free_near(c["tile"], land=True)
            if spot is not None:
                self._spawn(pid, utype, spot, fresh=True)
            else:
                p["gold"] += 3
        self._say(f"{PERK_INFO[perk]['icon']} {c['name']} chooses {PERK_INFO[perk]['name']}", pid=pid)
        self._refresh(pid)

    def end_turn(self, pid) -> None:
        self._actor(pid)
        self._auto_end(pid)
        self.seq += 1

    # ================================================================ diplomacy

    def _other(self, pid, target) -> dict:
        if pid not in self.players or not self.players[pid]["alive"]:
            raise SovError("You're not leading a tribe in this game")
        if self.phase != "play":
            raise SovError("The game is over")
        q = self.players.get(target) if isinstance(target, str) else None
        if not q or target == pid or not q["alive"]:
            raise SovError("No such tribe")
        return q

    def _has_pending(self, a, b) -> bool:
        return any({ch["a"], ch["b"]} == {a, b} for ch in self.pending)

    def declare_war(self, pid, target) -> None:
        q = self._other(pid, target)
        k = _key(pid, target)
        rel = self.rel.get(k)
        if rel == "war":
            raise SovError("You're already at war")
        if rel == "ally":
            raise SovError("Break the alliance first")
        if self._has_pending(pid, target):
            raise SovError("Something's already agreed for next round")
        if self.truce.get(k, 0) > self.round_no:
            raise SovError(f"You signed peace recently — the truce holds until round {self.truce[k]}")
        self.pending.append({"a": pid, "b": target, "to": "war"})
        self.offers = [o for o in self.offers if {o["from"], o["to"]} != {pid, target}]
        self._say(f"⚔️ {self.name(pid)} declares war on {q['name']}! Fighting starts next round", kind="fight")
        self._fx("war", [], a=self._seat(pid), b=q["seat"])
        self.seq += 1

    def propose(self, pid, target, kind) -> None:
        q = self._other(pid, target)
        if kind not in ("peace", "alliance"):
            raise SovError("Propose peace or an alliance")
        rel = self.relation(pid, target)
        if kind == "peace" and rel != "war":
            raise SovError("You're not at war")
        if kind == "alliance" and rel != "peace":
            raise SovError("Make peace before an alliance")
        if self._has_pending(pid, target):
            raise SovError("Something's already agreed for next round")
        if any(o["from"] == pid and o["to"] == target for o in self.offers):
            raise SovError("You've already proposed — wait for an answer")
        back = next((o for o in self.offers if o["from"] == target and o["to"] == pid and o["kind"] == kind), None)
        if back:
            self.respond(pid, back["id"], True)
            return
        self.offer_n += 1
        offer = {"id": self.offer_n, "from": pid, "to": target, "kind": kind, "round": self.round_no}
        self.offers.append(offer)
        self._say(f"🕊️ {self.name(pid)} proposes {'peace' if kind == 'peace' else 'an alliance'} to {q['name']}",
                  kind="system")
        if q["ai"]:
            yes = _ai.answer(self, target, pid, kind, self._rng or random.Random())
            self.respond(target, offer["id"], yes)
        self.seq += 1

    def respond(self, pid, offer_id, accept) -> None:
        if self.phase != "play":
            raise SovError("The game is over")
        o = next((x for x in self.offers if x["id"] == offer_id), None)
        if not o or o["to"] != pid:
            raise SovError("That offer is gone")
        self.offers.remove(o)
        if accept:
            to = "peace" if o["kind"] == "peace" else "ally"
            self.pending.append({"a": o["from"], "b": o["to"], "to": to})
            word = "peace" if to == "peace" else "an alliance"
            self._say(f"🤝 {self.name(o['to'])} and {self.name(o['from'])} agree to {word} — from next round",
                      kind="good")
        else:
            self._say(f"✋ {self.name(o['to'])} turns down {self.name(o['from'])}'s offer", kind="system")
        self.seq += 1

    def break_alliance(self, pid, target) -> None:
        q = self._other(pid, target)
        if self.relation(pid, target) != "ally":
            raise SovError("You're not allies")
        if self.players[pid]["team"] and self.players[pid]["team"] == q["team"]:
            raise SovError("Teammates stay allies")
        if self._has_pending(pid, target):
            raise SovError("Something's already agreed for next round")
        self.pending.append({"a": pid, "b": target, "to": "peace"})
        self._say(f"💔 {self.name(pid)} ends the alliance with {q['name']} (from next round)", kind="system")
        self.seq += 1

    # ================================================================ players leaving

    def remove(self, pid, rng=None) -> bool:
        p = self.players.get(pid)
        if not p or not p["alive"] or p["ai"]:
            return False
        p["ai"] = True
        p["left"] = True
        p["level"] = 1
        if pid in self.active() and not p["done"]:
            self._ai_turn(pid, rng or self._rng or random.Random())
        self.seq += 1
        return True

    def resume(self, rng) -> None:
        """After loading a save: AI tribes whose turn it is (now including any
        unclaimed human tribes) play it out."""
        self._rng = rng
        for pid in self.active():
            p = self.players[pid]
            if p["ai"] and not p["done"]:
                self._ai_turn(pid, rng)
        self._vis = {}

    # ================================================================ room protocol

    def on_clock(self):
        return None

    def between(self) -> bool:
        return False

    def is_playing(self, pid) -> bool:
        p = self.players.get(pid)
        return bool(p) and p["alive"] and not p["ai"]

    def has_player(self, pid) -> bool:
        return pid in self.players

    def legal_for(self, pid):
        p = self.players.get(pid)
        if self.phase == "play" and p and p["alive"] and not p["ai"] and pid in self.active() and not p["done"]:
            return {"kind": "turn", "round": self.round}
        return None

    def placings(self) -> list[str]:
        return sorted(self.order, key=lambda q: (q not in self.winners, not self.players[q]["alive"], -self.score(q)))

    # ================================================================ views

    def view(self, viewer) -> dict:
        n = self.w * self.h
        p = self.players.get(viewer)
        omniscient = p is None or not p["alive"] or self.phase == "over"
        if omniscient:
            seen = set(range(n))
            ex = bytearray(b"1" * n)
        else:
            seen = self.sight_of(viewer)
            ex = self.explored_by(viewer)
        terrain = "".join(self.terrain[i] if ex[i] == 49 else " " for i in range(n))
        vis = "".join("1" if i in seen else "0" for i in range(n))
        own = []
        for i in range(n):
            if ex[i] == 49 and i in self.terr:
                o = self.cities[self.terr[i]]["owner"]
                own.append(str(self.players[o]["seat"]) if o else ".")
            else:
                own.append(".")
        cities = []
        for c in self.cities.values():
            if ex[c["tile"]] != 49:
                continue
            row = {"id": c["id"], "t": c["tile"], "n": c["name"], "o": self._seat(c["owner"]) if c["owner"] else -1,
                   "lv": c["level"], "cap": c["capital"], "walls": c["walls"], "crown": c["crown"]}
            if c["owner"] == viewer or omniscient:
                row.update({"pop": c["pop"], "need": c["level"] + 1, "r": c["radius"], "tr": c["trained"],
                            "feast": self.feast_cost(c), "fed": bool(c.get("feasted")),
                            "pend": [list(PERKS[min(5, lv)]) for lv in c["pending"]], "perks": c["perks"],
                            "bonus": c["bonus"], "sieged": self.besieged(c)})
            cities.append(row)
        units = []
        for u in self.units.values():
            if u["tile"] not in seen:
                continue
            row = {"id": u["id"], "t": u["tile"], "o": self._seat(u["owner"]), "k": u["type"], "hp": u["hp"],
                   "mhp": u["mhp"], "vet": len(u["promos"]), "emb": u["emb"]}
            if u["owner"] == viewer:
                row.update({"mp": u["mp"], "mmp": self.max_mp(u), "acted": u["acted"], "att": u["attacked"],
                            "mv": u["moved"], "fresh": u["fresh"], "kills": u["kills"], "promos": u["promos"],
                            "fort": u["fort"], "atkb": u["atk_b"]})
            units.append(row)
        out = {
            "v": VERSION, "phase": self.phase, "round": self.round, "round_no": self.round_no,
            "rounds": self.settings.get("rounds", 0) if self.settings.get("victory") == 2 else 0,
            "victory": self.settings.get("victory", 0), "teams": self.settings.get("teams", 0),
            "slot": self.slot_i, "slots": [[self._seat(q) for q in s] for s in self.slots],
            "active": [self._seat(q) for q in self.active()],
            "done": [self._seat(q) for q in self.active() if self.players[q]["done"]],
            "w": self.w, "h": self.h, "terrain": terrain, "vis": vis, "own": "".join(own),
            "res": {str(t): r for t, r in self.res.items() if ex[t] == 49},
            "imp": {str(t): k for t, k in self.imp.items() if ex[t] == 49},
            "roads": [t for t in self.roads if ex[t] == 49],
            "ruins": [t for t in self.ruins if ex[t] == 49],
            "lairs": [t for t in self.lairs if ex[t] == 49],
            "cities": cities, "units": units,
            "players": [self._public(q, viewer) for q in self.order],
            "pending": [{"a": self._seat(ch["a"]), "b": self._seat(ch["b"]), "to": ch["to"]} for ch in self.pending],
            "wonders": {w: (self._seat(self._wonder_owner(w)) if self._wonder_owner(w) else -1) for w in self.wonders},
            "fx": self._fx_for(seen, omniscient),
            "fx_n": self.fx_n,
            "winners": [self._seat(w) for w in self.winners], "end_reason": self.end_reason,
            "me": self._seat(viewer) if p else -1,
        }
        if self.crown:
            c = self.cities[self.crown]
            out["crown"] = {"t": c["tile"] if ex[c["tile"]] == 49 else None, "holder": self._seat(self.crown_holder) if c["owner"] else -1,
                            "since": self.crown_since, "need": CROWN_HOLD}
        if p and p["alive"]:
            out["mine"] = self._private(viewer)
        return out

    def _fx_for(self, seen, omniscient) -> list:
        out = []
        for f in self.fx:
            if omniscient or not f["tiles"]:
                out.append(f)
            elif any(t in seen for t in f["tiles"]):
                out.append({**f, "tiles": [t for t in f["tiles"] if t in seen]} if f["k"] == "move" else f)
        return out

    def _public(self, q, viewer) -> dict:
        p = self.players[q]
        row = {"id": q, "name": p["name"], "tribe": p["tribe"], "seat": p["seat"], "ai": p["ai"], "left": p["left"],
               "alive": p["alive"], "score": self.score(q), "cities": len(self.my_cities(q)),
               "techs": len(p["techs"]), "team": p["team"], "rel": self.relation(viewer, q) if viewer in self.players else None,
               "done": p["done"], "met": viewer in p["met"] or q == viewer, "truce": self.truce.get(_key(viewer, q), 0) if viewer in self.players and viewer != q else 0}
        return row

    def _private(self, pid) -> dict:
        p = self.players[pid]
        mine = {
            "gold": p["gold"], "income": self.income(pid), "parts": self.income_parts(pid), "techs": p["techs"],
            "costs": {t: self.tech_cost(pid, t) for t in TECHS if self.can_research(pid, t) is None},
            "army": self.army(pid), "cap": self.army_cap(pid), "met": [self._seat(q) for q in p["met"]],
            "offers": [{"id": o["id"], "from": self._seat(o["from"]), "to": self._seat(o["to"]), "kind": o["kind"]}
                       for o in self.offers if pid in (o["from"], o["to"])],
            "can": {}, "train": {}, "builds": {},
        }
        my_turn = pid in self.active() and not p["done"] and self.phase == "play"
        if my_turn:
            for u in self.my_units(pid):
                r = self.reach(u)
                tg = self.targets(u)
                c = self.city_at.get(u["tile"])
                cap = bool(c) and self.capture_block(u, self.cities[c]) is None
                entry = {}
                if r:
                    entry["mv"] = sorted(r)
                if tg:
                    entry["atk"] = [[t, v["dmg"], v["ret"], v["kill"], v["die"]] for t, v in sorted(tg.items())]
                if cap:
                    entry["cap"] = True
                if self.can_pillage(u):
                    entry["pil"] = True
                if u["type"] in MEND_HEAL and not u["fresh"] and not u["attacked"]:
                    entry["mend"] = True
                if self.can_promote(u):
                    entry["promo"] = [k for k in PROMOTIONS if k not in u["promos"]]
                if entry:
                    mine["can"][u["id"]] = entry
            for c in self.my_cities(pid):
                opts = {}
                for ut in trainable_for(p["tribe"]):
                    why = self.train_block(pid, c, ut)
                    spec = UNITS[ut]
                    if spec["tech"] and spec["tech"] not in p["techs"]:
                        continue
                    if "naval" in spec["ab"] and not any(self.terrain[t] == "w" for t in self.hx.nb[c["tile"]]):
                        continue
                    opts[ut] = why
                mine["train"][c["id"]] = opts
            known = set(p["techs"])
            wonders = [f"w:{w}" for w, spec in WONDERS.items() if spec["tech"] in known and w not in self.wonders]
            for tile, cid in self.terr.items():
                if self.cities[cid]["owner"] != pid:
                    continue
                kinds = [k for k in self._candidates(tile, wonders) if k.startswith("w:") or BUILDS[k]["tech"] in known]
                kinds = [k for k in kinds if self._buildable_ignoring_gold(pid, tile, k)]
                if kinds:
                    mine["builds"][str(tile)] = kinds
        return mine

    def _candidates(self, tile, wonders) -> list[str]:
        t = self.terrain[tile]
        if tile in self.city_at:
            return []
        out = []
        r = self.res.get(tile)
        if r:
            out += [k for k, b in BUILDS.items() if b["on"] == r]
        if t == "f" and tile not in self.imp:
            out += ["lumber", "clear"]
        if self._open_tile(tile):
            out += ["mill", "sawmill", "forge", "market", "temple", "fort"] + wonders
        if t == "w" and tile not in self.imp and not r:
            out.append("harbor")
        if t in LAND and tile not in self.road_set:
            out.append("road")
        return out

    def _buildable_ignoring_gold(self, pid, tile, kind) -> bool:
        why = self.build_block(pid, tile, kind)
        return why is None or why == "Not enough gold"

    # ================================================================ persistence

    def to_dict(self) -> dict:
        out = {"version": VERSION}
        for k in self._FIELDS:
            v = getattr(self, k)
            if k in self._INT_KEYED:
                v = {str(t): x for t, x in v.items()}
            out[k] = v
        out["terrain"] = "".join(self.terrain)
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        if data.get("version") != VERSION:
            raise SovError("That game was saved by an older version of Sovereign")
        g = cls()
        for k in cls._FIELDS:
            if k in data:
                v = data[k]
                if k in cls._INT_KEYED:
                    v = {int(t): x for t, x in v.items()}
                setattr(g, k, v)
        g.terrain = list(data["terrain"])
        g._reindex()
        return g


__all__ = ["Game", "SovError", "WILD", "TERRAIN_NAMES"]
