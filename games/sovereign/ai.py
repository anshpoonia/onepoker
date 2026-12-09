"""Computer-controlled tribes.

The AI plays by the same rules as everyone else: it only calls the engine's
public actions and only knows what its tribe has explored. Each turn it:

1. deals with diplomacy (makes peace when losing, picks wars it can win),
2. moves units — capture what it's standing on, take good fights, then head
   for a goal (defend a threatened city, grab a village, raid an enemy city,
   loot ruins, explore the unknown),
3. spends gold — training units when it needs them, researching techs that
   pay off for the land it holds, and growing its cities.
"""
from __future__ import annotations

import heapq

from .errors import SovError
from .rules import BUILDS, LAND, PERKS, TECHS, UNITS, WONDERS, trainable_for

AGGRESSION = {0: 0.6, 1: 1.0, 2: 1.3}  # appetite for fights per difficulty
WAR_FROM = {0: 14, 1: 9, 2: 6}  # earliest round an AI starts a war of its own


def _strength(g, pid) -> float:
    return sum((UNITS[u["type"]]["atk"] + UNITS[u["type"]]["def"]) * u["hp"] / u["mhp"]
               for u in g.units.values() if u["owner"] == pid)


def _value(utype) -> float:
    spec = UNITS[utype]
    if spec["cost"]:
        return spec["cost"]
    return {"wolf": 3, "bear": 4, "titan": 10, "champion": 12}.get(utype, 3)


# ------------------------------------------------------------------ diplomacy

def answer(g, pid, other, kind, rng) -> bool:
    """Does AI tribe ``pid`` accept ``other``'s offer of peace / an alliance?"""
    mine, theirs = _strength(g, pid), _strength(g, other)
    if kind == "peace":
        lasted = g.round_no - g.war_since.get("|".join(sorted((pid, other))), 0)
        if mine < theirs * 0.75 or lasted >= 20:
            return True
        return lasted >= 8 and rng.random() < 0.2
    common = any(g.hostile(pid, q) and g.hostile(other, q) for q in g.alive() if q not in (pid, other))
    return common or rng.random() < 0.15


def _diplomacy(g, pid, rng) -> None:
    p = g.players[pid]
    level = p["level"]
    mine = _strength(g, pid)
    for q in g.alive():
        if q == pid:
            continue
        rel = g.relation(pid, q)
        if rel == "war" and mine < _strength(g, q) * 0.5 and rng.random() < 0.25:
            _try(g.propose, pid, q, "peace")
    if g.round_no < WAR_FROM.get(level, 9) or g.army(pid) < max(4, g.army_cap(pid) * 0.5):
        return
    if any(g.hostile(pid, q) for q in g.alive()):
        return  # one war at a time
    my_tiles = [c["tile"] for c in g.my_cities(pid)]
    best = None
    for q in g.alive():
        if q == pid or g.relation(pid, q) != "peace" or q not in p["met"]:
            continue
        near = min((g.hx.dist(a, c["tile"]) for a in my_tiles for c in g.my_cities(q)), default=99)
        if near > 12:
            continue
        ratio = mine / max(1.0, _strength(g, q)) - near * 0.03
        if best is None or ratio > best[0]:
            best = (ratio, q)
    need = 1.15 / AGGRESSION.get(level, 1.0)
    if best and best[0] >= need and rng.random() < 0.3 * AGGRESSION.get(level, 1.0):
        _try(g.declare_war, pid, best[1])


# ------------------------------------------------------------------ city rewards

def pick_perk(g, pid, c, level) -> str:
    opts = PERKS[min(5, level)]
    at_war = any(g.hostile(pid, q) for q in g.alive() if q != pid)
    if level == 2:
        if at_war and g.army(pid) < g.army_cap(pid):
            return "recruits"
        return "workshop"
    if level == 3:
        enemy_near = any(g.hx.dist(c["tile"], o["tile"]) <= 6 for o in g.cities.values()
                         if o["owner"] and o["owner"] != pid)
        if at_war or (enemy_near and c["capital"]):
            return "walls"
        return "granary" if c["pop"] >= 1 else "treasury"
    if level == 4:
        free = sum(1 for t in g.hx.within(c["tile"], 2) if t not in g.terr and (t in g.res or g.terrain[t] in "gfhw"))
        return "borders" if free >= 5 else "guild"
    return "champion" if at_war else "monument"
    return opts[0]  # pragma: no cover


# ------------------------------------------------------------------ helpers

def _explored(g, pid):
    return g.players[pid]["explored"]


def _field(g, u, sources) -> dict:
    """Rough travel distance (in turns-ish steps) from ``sources`` to every tile ``u`` could cross."""
    pid = u["owner"]
    naval = "naval" in UNITS[u["type"]]["ab"]
    can_sail = g.has(pid, "sailing") or g.tribe(pid) == "tidekin"
    ocean = g.has(pid, "navigation")
    climb = g.has(pid, "climbing")
    ex = _explored(g, pid)
    dist = {}
    heap = []
    for s in sources:
        dist[s] = 0
        heap.append((0, s))
    heapq.heapify(heap)
    while heap:
        d, t = heapq.heappop(heap)
        if dist.get(t) != d:
            continue
        for nb in g.hx.nb[t]:
            ter = g.terrain[nb]
            if ex[nb] != "1":
                step = 2
            elif naval:
                if ter in LAND:
                    if nb not in g.city_at or g.cities[g.city_at[nb]]["owner"] != pid:
                        continue
                    step = 1
                elif ter == "o" and not ocean:
                    continue
                else:
                    step = 1
            else:
                if ter == "m" and not climb:
                    continue
                if ter not in LAND:
                    if not can_sail or (ter == "o" and not ocean):
                        continue
                    step = 2
                else:
                    step = 2 if ter in "fh" else 3 if ter == "m" else 1
            owner = g.owner_of(nb)
            if owner and owner != pid and g.relation(pid, owner) == "peace":
                continue
            nd = d + step
            if nd < dist.get(nb, 1 << 30):
                dist[nb] = nd
                heapq.heappush(heap, (nd, nb))
    return dist


def _try(fn, *args) -> bool:
    try:
        fn(*args)
        return True
    except SovError:
        return False


# ------------------------------------------------------------------ the turn

class _Turn:
    def __init__(self, g, pid, rng):
        self.g, self.pid, self.rng = g, pid, rng
        self.p = g.players[pid]
        self.level = self.p["level"]
        self.claimed: set = set()
        self.enemies = [q for q in g.alive() if q != pid and g.hostile(pid, q)]

    # -------------------------------------------------------- units
    def threatened(self) -> list:
        g = self.g
        out = []
        for c in g.my_cities(self.pid):
            for t in g.hx.within(c["tile"], 3):
                uid = g.at.get(t)
                if uid and g.units[uid]["owner"] in self.enemies:
                    out.append(c)
                    break
        return out

    def goals_for(self, u) -> list[int]:
        g, pid = self.g, self.pid
        spec = UNITS[u["type"]]
        ex = _explored(g, pid)
        goals = []
        can_cap = "nocap" not in spec["ab"]
        threatened = [c["tile"] for c in self.threatened() if c["tile"] not in g.at or g.at[c["tile"]] == u["id"]]
        if threatened and "naval" not in spec["ab"] and spec["atk"] > 0:
            near = [t for t in threatened if g.hx.dist(t, u["tile"]) <= 4]
            if near:
                return near
        if can_cap:
            goals = [c["tile"] for c in g.cities.values() if c["owner"] is None and ex[c["tile"]] == "1"
                     and c["tile"] not in self.claimed and not (c["crown"] and c["tile"] in g.at)]
            if self.enemies:
                goals += [c["tile"] for c in g.cities.values() if c["owner"] in self.enemies and ex[c["tile"]] == "1"
                          and c["tile"] not in self.claimed]
            if goals:
                return goals
        if self.enemies and spec["atk"] > 0:
            foes = [x["tile"] for x in g.units.values() if x["owner"] in self.enemies and x["tile"] in g.sight_of(pid)]
            if foes:
                return foes
        ruins = [t for t in g.ruins if ex[t] == "1" and t not in self.claimed]
        if ruins:
            return ruins
        frontier = [t for t in range(g.w * g.h) if ex[t] == "1" and any(ex[n] != "1" for n in g.hx.nb[t])]
        if frontier and ("eyes" in spec["ab"] or self.rng.random() < 0.6):
            return frontier
        return [c["tile"] for c in g.my_cities(pid) if c["tile"] not in g.at or g.at[c["tile"]] == u["id"]]

    def best_attack(self, u):
        g = self.g
        best = None
        for t, pv in g.targets(u).items():
            v = g.units[g.at[t]]
            worth = _value(v["type"])
            mine = _value(u["type"])
            s = (worth + 2) if pv["kill"] else pv["dmg"] / max(1, v["hp"]) * worth
            s -= (mine + 2) if pv["die"] else pv["ret"] / max(1, u["hp"]) * mine * 0.8
            if g.owner_of(t) == self.pid:
                s += 1
            if v["owner"] == "wild" and not pv["kill"] and u["hp"] < u["mhp"] * 0.6:
                s -= 2
            s *= AGGRESSION.get(self.level, 1.0)
            if best is None or s > best[0]:
                best = (s, t)
        if best and best[0] > 0.3:
            return best[1]
        return None

    def act_unit(self, u) -> None:
        g, pid = self.g, self.pid
        uid = u["id"]
        if uid not in g.units or u["fresh"]:
            return
        # capture where it stands
        cid = g.city_at.get(u["tile"])
        if cid and g.capture_block(u, g.cities[cid]) is None:
            _try(g.capture, pid, uid)
            return
        if u["type"] in ("mender", "sage"):
            hurt = any(g.at.get(t) and g.units[g.at[t]]["owner"] == pid and g.units[g.at[t]]["hp"] < g.units[g.at[t]]["mhp"]
                       for t in g.hx.nb[u["tile"]])
            if hurt and _try(g.mend, pid, uid):
                return
        if g.can_promote(u):
            pick = "hardened" if UNITS[u["type"]]["def"] > UNITS[u["type"]]["atk"] else "fierce"
            if pick in u["promos"]:
                pick = "swift" if "swift" not in u["promos"] else "hardened"
            _try(g.promote, pid, uid, pick)
        target = self.best_attack(u)
        if target is not None and _try(g.attack, pid, uid, target):
            if uid not in g.units or not g.can_move(u):
                return
        # hold a threatened city we're already in
        if cid and g.cities[cid]["owner"] == pid and any(c["id"] == cid for c in self.threatened()):
            return
        if not g.can_move(u):
            return
        goals = self.goals_for(u)
        if not goals:
            return
        field = _field(g, u, goals)
        reach = g.reach(u)
        here = field.get(u["tile"], 1 << 30)
        best_t, best_s = None, (here, 0)
        for t in reach:
            d = field.get(t)
            if d is None:
                continue
            danger = sum(1 for n in g.hx.nb[t] if g.at.get(n) and g.units[g.at[n]]["owner"] in self.enemies)
            score = (d + (danger * 2 if u["hp"] < u["mhp"] * 0.5 else 0), -g._def_mult({**u, "tile": t, "fort": False}))
            if score < best_s:
                best_t, best_s = t, score
        if best_t is not None:
            if best_t in [c["tile"] for c in g.cities.values()] or best_t in g.ruins:
                self.claimed.add(best_t)
            elif goals:
                nearest = min(goals, key=lambda x: g.hx.dist(x, best_t))
                self.claimed.add(nearest)
            if _try(g.move, pid, uid, best_t):
                cid = g.city_at.get(best_t)
                if cid and uid in g.units and g.capture_block(u, g.cities[cid]) is None:
                    _try(g.capture, pid, uid)
                    return
                if uid in g.units and g.can_attack(u):
                    t2 = self.best_attack(u)
                    if t2 is not None:
                        _try(g.attack, pid, uid, t2)
        elif u["tile"] in g.ruins:
            return
        if uid in g.units and g.can_pillage(u) and not u["attacked"]:
            _try(g.pillage, pid, uid)

    def move_units(self) -> None:
        g, pid = self.g, self.pid
        units = sorted(g.my_units(pid), key=lambda u: (-UNITS[u["type"]]["rng"], u["id"]))
        for u in units:
            if u["id"] in g.units:
                self.act_unit(u)

    # -------------------------------------------------------- spending
    def tech_wish(self) -> str | None:
        g, pid = self.g, self.pid
        known = set(self.p["techs"])
        mine = [t for t, cid in g.terr.items() if g.cities[cid]["owner"] == pid]
        counts: dict = {}
        for t in mine:
            r = g.res.get(t)
            if r:
                counts[r] = counts.get(r, 0) + 1
            if g.terrain[t] == "f" and t not in g.imp:
                counts["forest"] = counts.get("forest", 0) + 1
        want = {
            "foraging": counts.get("fruit", 0) * 2 + counts.get("grain", 0) * 0.5,
            "hunting": counts.get("game", 0) * 2,
            "fishing": counts.get("fish", 0) * 2,
            "agriculture": counts.get("grain", 0) * 2.5,
            "climbing": counts.get("ore", 0) * 0.8 + 0.5,
            "mining": counts.get("ore", 0) * 2.2,
            "forestry": counts.get("forest", 0) * 0.7,
            "trade": counts.get("lux", 0) * 2.5,
            "riding": 1.2,
            "archery": 1.0 + (2 if self.enemies else 0),
            "bronze": 0.6 + (2 if self.enemies else 0),
            "ironworking": 0.8 + (3 if self.enemies else 0),
            "mathematics": 0.4 + (2 if self.enemies else 0),
            "chivalry": 0.6 + (2 if self.enemies else 0),
            "writing": 1.0,
            "philosophy": 0.4 * len(known) / 4,
            "roads": 0.3 * len(g.my_cities(pid)),
            "sailing": 0.8 + (2 if self.p["tribe"] == "tidekin" else 0),
            "navigation": 0.4,
            "harbors": 0.5,
            "herbalism": 0.5,
            "irrigation": sum(1 for t in mine if g.imp.get(t) == "farm") * 0.8,
            "carpentry": sum(1 for t in mine if g.imp.get(t) == "lumber") * 0.6,
            "smelting": sum(1 for t in mine if g.imp.get(t) == "mine") * 0.8,
            "banking": 0.6,
            "festivals": 0.5,
            "tracking": 0.4,
            "engineering": 0.3 + (1 if self.enemies else 0),
            "cartography": 0.3,
            "statecraft": 0.4,
        }
        best = None
        rich = self.p["gold"] > 40
        for tech in TECHS:
            if tech in known or g.can_research(pid, tech):
                continue
            score = (want.get(tech, 0.3) + (0.5 if rich else 0)) / g.tech_cost(pid, tech)
            if best is None or score > best[0]:
                best = (score, tech)
        if best and (best[0] > 0.04 or rich):
            return best[1]
        return None

    def build_options(self):
        g, pid = self.g, self.pid
        known = set(self.p["techs"])
        out = []
        for tile, cid in g.terr.items():
            c = g.cities[cid]
            if c["owner"] != pid:
                continue
            for kind in g._candidates(tile, []):
                b = BUILDS[kind]
                if b["tech"] not in known or kind == "road":
                    continue
                if g.build_block(pid, tile, kind) not in (None, "Not enough gold"):
                    continue
                pop = b.get("pop", 0)
                gold = b.get("gold", 0) + (1 if kind == "mine" and self.p["tribe"] == "ironpeak" else 0)
                if kind in ("mill", "sawmill"):
                    pop = sum(1 for t in g.hx.nb[tile] if g.imp.get(t) == b["near"] and g.owner_of(t) == pid)
                if kind == "forge":
                    gold = min(3, sum(1 for t in g.hx.nb[tile] if g.imp.get(t) == "mine" and g.owner_of(t) == pid))
                if kind == "market":
                    gold = min(4, sum(1 for t in g.hx.nb[tile] if g.imp.get(t) in BUILDS and g.owner_of(t) == pid))
                if kind == "clear":
                    continue
                if kind == "fort":
                    continue
                value = pop * 1.0 + gold * 2.2
                if value <= 0:
                    continue
                close = 1.3 if c["pop"] + pop >= c["level"] + 1 else 1.0
                out.append((value * close / max(1, b["cost"]), tile, kind))
        out.sort(reverse=True)
        return out

    def train_pick(self, c):
        g, pid = self.g, self.pid
        opts = []
        for ut in trainable_for(self.p["tribe"]):
            if g.train_block(pid, c, ut) is not None:
                continue
            spec = UNITS[ut]
            if "naval" in spec["ab"] and not self.enemies:
                continue
            if ut in ("mender", "sage") and not self.enemies:
                continue
            if "eyes" in spec["ab"] and "nocap" in spec["ab"] and sum(1 for u in g.my_units(pid) if "eyes" in UNITS[u["type"]]["ab"]) >= 1:
                continue
            power = (spec["atk"] * 1.2 + spec["def"]) * spec["hp"] / 10 + spec["mp"] * 0.4
            if not self.enemies and "nocap" not in spec["ab"]:
                power += spec["mp"] * 0.8  # fast village grabbers early on
            if self.enemies and ("siege" in spec["ab"] or spec["rng"] > 1):
                have = sum(1 for u in g.my_units(pid) if UNITS[u["type"]]["rng"] > 1)
                if have < g.army(pid) // 3:
                    power += 4  # bring something to crack walls
            opts.append((power / spec["cost"] + self.rng.random() * 0.05, ut))
        if not opts:
            return None
        opts.sort(reverse=True)
        return opts[0][1]

    def spend(self) -> None:
        g, pid, p = self.g, self.pid, self.p
        ex = _explored(g, pid)
        free_villages = sum(1 for c in g.cities.values() if c["owner"] is None and ex[c["tile"]] == "1")
        capturers = sum(1 for u in g.my_units(pid) if "nocap" not in UNITS[u["type"]]["ab"])
        cap = g.army_cap(pid)
        if self.enemies:
            target = cap
        elif free_villages:
            target = min(cap, max(3, free_villages + 1)) if capturers <= free_villages + 1 else 2
        else:
            target = max(3, int(cap * (0.45 + 0.1 * self.level)))
        target += len(self.threatened()) * 2
        # 1. troops first when under threat or at war
        if self.enemies or self.threatened():
            self.train_round(target)
        # 2. a tech that pays off (or anything, once rich)
        for _ in range(3):
            wish = self.tech_wish()
            if not wish:
                break
            cost = g.tech_cost(pid, wish)
            reserve = 4 if self.enemies else 0
            if p["gold"] < cost + reserve or not _try(g.research, pid, wish):
                break
        # 3. wonders when rich and calm
        if not self.enemies:
            for wid, spec in WONDERS.items():
                if spec["tech"] in p["techs"] and wid not in g.wonders and p["gold"] >= spec["cost"] + 4:
                    spots = [t for t, cid in g.terr.items() if g.cities[cid]["owner"] == pid and g._open_tile(t)]
                    if spots and _try(g.build, pid, spots[0], f"w:{wid}"):
                        break
        # 4. grow cities
        for _ in range(16):
            opts = [o for o in self.build_options() if BUILDS[o[2]]["cost"] <= p["gold"]]
            if not opts:
                break
            _, tile, kind = opts[0]
            if not _try(g.build, pid, tile, kind):
                break
        # 5. troops up to the target
        self.train_round(target)
        # 6. rich and nothing else to buy: feasts
        if "festivals" in p["techs"]:
            for c in sorted(g.my_cities(pid), key=lambda c: c["level"]):
                if p["gold"] >= g.feast_cost(c) * 2 + (8 if self.enemies else 2):
                    _try(g.feast, pid, c["id"])

    def train_round(self, target) -> None:
        g, pid = self.g, self.pid
        front = self.front_tiles()
        cities = sorted(g.my_cities(pid), key=lambda c: min((g.hx.dist(c["tile"], f) for f in front), default=0))
        for c in cities:
            if g.army(pid) >= min(target, g.army_cap(pid)):
                return
            ut = self.train_pick(c)
            if ut:
                _try(g.train, pid, c["id"], ut)

    def front_tiles(self) -> list:
        g = self.g
        return [c["tile"] for c in g.cities.values() if c["owner"] in self.enemies]

    def perks(self) -> None:
        g, pid = self.g, self.pid
        for c in g.my_cities(pid):
            while c["pending"]:
                before = len(c["pending"])
                _try(g.choose, pid, c["id"], pick_perk(g, pid, c, c["pending"][0]))
                if len(c["pending"]) == before:
                    break


def play(g, pid, rng) -> None:
    t = _Turn(g, pid, rng)
    _diplomacy(g, pid, rng)
    t.enemies = [q for q in g.alive() if q != pid and g.hostile(pid, q)]
    t.perks()
    t.move_units()
    t.spend()
    t.perks()
