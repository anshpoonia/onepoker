"""Hex geometry and the world generator.

The map is a rectangle of pointy-top hexes in "odd-r" offset layout: tile
``i`` sits at column ``i % w``, row ``i // w``, and odd rows are nudged half a
hex to the right. Distances use cube coordinates.

``generate`` builds a fresh world for a list of tribes: land and sea shaped by
the map type, terrain, fair capital sites (spread out, each with a guaranteed
set of resources nearby and a little home terrain for its tribe), villages to
capture, resources, ruins, beast lairs and — in Crown games — the Crown in the
middle.
"""
from __future__ import annotations

import math
from collections import deque

from .rules import AUTO_SIZE, LAND, MAP_SIZES, SIZE_MAX_TRIBES, SIZE_NAMES, TRIBES, village_name


class MapError(Exception):
    pass


# ------------------------------------------------------------------ geometry

class Hex:
    def __init__(self, w: int, h: int):
        self.w, self.h, self.n = w, h, w * h
        self.xy = [(i % w, i // w) for i in range(self.n)]
        self.cube = []
        for x, y in self.xy:
            q = x - (y - (y & 1)) // 2
            self.cube.append((q, y))
        self.nb: list[list[int]] = []
        for x, y in self.xy:
            if y & 1:
                cand = ((x, y - 1), (x + 1, y - 1), (x - 1, y), (x + 1, y), (x, y + 1), (x + 1, y + 1))
            else:
                cand = ((x - 1, y - 1), (x, y - 1), (x - 1, y), (x + 1, y), (x - 1, y + 1), (x, y + 1))
            self.nb.append([cy * w + cx for cx, cy in cand if 0 <= cx < w and 0 <= cy < h])
        self._within: dict = {}

    def dist(self, a: int, b: int) -> int:
        q1, r1 = self.cube[a]
        q2, r2 = self.cube[b]
        dq, dr = q1 - q2, r1 - r2
        return (abs(dq) + abs(dr) + abs(dq + dr)) // 2

    def within(self, i: int, r: int) -> list[int]:
        """Every tile at distance ≤ r from ``i`` (including ``i``), nearest first."""
        key = (i, r)
        got = self._within.get(key)
        if got is None:
            seen = {i}
            out = [i]
            frontier = [i]
            for _ in range(r):
                nxt = []
                for t in frontier:
                    for u in self.nb[t]:
                        if u not in seen:
                            seen.add(u)
                            out.append(u)
                            nxt.append(u)
                frontier = nxt
            got = self._within[key] = out
        return got

    def ring(self, i: int, r: int) -> list[int]:
        return [t for t in self.within(i, r) if self.dist(i, t) == r]


_HEX_CACHE: dict = {}


def hexes(w: int, h: int) -> Hex:
    key = (w, h)
    if key not in _HEX_CACHE:
        _HEX_CACHE[key] = Hex(w, h)
    return _HEX_CACHE[key]


# ------------------------------------------------------------------ noise

def _value_noise(rng, w, h, cell):
    gw, gh = int(w / cell) + 3, int(h / cell) + 3
    grid = [[rng.random() for _ in range(gw)] for _ in range(gh)]
    out = []
    for i in range(w * h):
        x, y = i % w, i // w
        fx = (x + (0.5 if y & 1 else 0.0)) / cell
        fy = y * 0.866 / cell
        x0, y0 = int(fx), int(fy)
        tx, ty = fx - x0, fy - y0
        tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
        a = grid[y0][x0] * (1 - tx) + grid[y0][x0 + 1] * tx
        b = grid[y0 + 1][x0] * (1 - tx) + grid[y0 + 1][x0 + 1] * tx
        out.append(a * (1 - ty) + b * ty)
    return out


def _noise(rng, w, h, scales=((6.0, 1.0), (3.0, 0.5), (1.6, 0.25))):
    total = [0.0] * (w * h)
    for cell, amp in scales:
        layer = _value_noise(rng, w, h, cell)
        for i, v in enumerate(layer):
            total[i] += v * amp
    norm = sum(a for _, a in scales)
    return [v / norm for v in total]


def _quantile(values, q):
    s = sorted(values)
    return s[min(len(s) - 1, max(0, int(q * len(s))))]


# ------------------------------------------------------------------ generation

def size_for(size: int, tribes: int) -> int:
    if size:
        return size
    return AUTO_SIZE.get(tribes, 5 if tribes > 8 else 2)


def check_size(size: int, tribes: int) -> None:
    s = size_for(size, tribes)
    if tribes > SIZE_MAX_TRIBES[s]:
        raise MapError(f"A {SIZE_NAMES[s]} map fits at most {SIZE_MAX_TRIBES[s]} tribes — pick a bigger map")


def _landmasses(hx: Hex, terrain):
    comp = [-1] * hx.n
    sizes = []
    for i in range(hx.n):
        if terrain[i] not in LAND or comp[i] >= 0:
            continue
        cid = len(sizes)
        comp[i] = cid
        q = deque([i])
        n = 0
        while q:
            t = q.popleft()
            n += 1
            for u in hx.nb[t]:
                if comp[u] < 0 and terrain[u] in LAND:
                    comp[u] = cid
                    q.append(u)
        sizes.append(n)
    return comp, sizes


def _shape(rng, hx: Hex, map_type: int, tribes: int):
    """Elevation per tile; land is everything above a quantile chosen per map type."""
    w, h = hx.w, hx.h
    base = _noise(rng, w, h)
    cx, cy = (w - 1) / 2, (h - 1) / 2
    elev = []
    if map_type == 1 or map_type == 3:  # Pangaea / Highlands: one big landmass
        for i, v in enumerate(base):
            x, y = hx.xy[i]
            d = math.hypot((x - cx) / (w / 2), (y - cy) / (h / 2))
            elev.append(v * 0.75 - d * d * 0.55)
        land = 0.62 if map_type == 1 else 0.7
    elif map_type == 2:  # Archipelago: lots of islands
        count = max(tribes + 2, hx.n // 26)
        centers = [(rng.uniform(1, w - 2), rng.uniform(1, h - 2), rng.uniform(1.4, 2.6)) for _ in range(count)]
        for i, v in enumerate(base):
            x, y = hx.xy[i]
            best = max(math.exp(-((x - px) ** 2 + (y - py) ** 2) / (2 * r * r)) for px, py, r in centers)
            elev.append(best * 0.8 + v * 0.35)
        land = 0.38
    else:  # Continents: a few big landmasses
        k = max(2, min(5, (tribes + 1) // 2 + 1))
        centers = []
        for _ in range(k):
            for _ in range(30):
                p = (rng.uniform(w * 0.18, w * 0.82), rng.uniform(h * 0.18, h * 0.82))
                if all(math.hypot(p[0] - q[0], p[1] - q[1]) > min(w, h) / (k + 0.5) for q in centers):
                    break
            centers.append(p)
        rad = min(w, h) / (1.5 + k * 0.35)
        for i, v in enumerate(base):
            x, y = hx.xy[i]
            best = max(math.exp(-((x - px) ** 2 + (y - py) ** 2) / (2 * rad * rad)) for px, py in centers)
            elev.append(best * 0.7 + v * 0.45)
        land = 0.5
    return elev, land


def generate(rng, *, tribes: list[str], size: int = 0, map_type: int = 0, wilds: bool = True,
             crown: bool = False) -> dict:
    """Make a world. ``tribes`` lists each player's tribe in seat order."""
    n_tribes = len(tribes)
    check_size(size, n_tribes)
    s = size_for(size, n_tribes)
    w, h = MAP_SIZES[s]
    last_error = None
    for _ in range(12):  # a rare unlucky world (capitals crammed together) is simply rerolled
        try:
            return _generate_once(rng, hexes(w, h), tribes, map_type, wilds, crown, s)
        except MapError as e:
            last_error = e
    raise last_error


def _generate_once(rng, hx: Hex, tribes, map_type, wilds, crown, size_key):
    n = hx.n
    elev, land_share = _shape(rng, hx, map_type, len(tribes))
    cut = _quantile(elev, 1 - land_share)
    is_land = [e > cut for e in elev]

    # terrain on land: mountains and hills by elevation, forests by moisture
    land_elev = sorted(e for e, l in zip(elev, is_land) if l)
    hi_m = 0.84 if map_type == 3 else 0.9
    hi_h = 0.66 if map_type == 3 else 0.76
    m_cut = land_elev[int(len(land_elev) * hi_m)] if land_elev else 1
    h_cut = land_elev[int(len(land_elev) * hi_h)] if land_elev else 1
    wet = _noise(rng, hx.w, hx.h, ((4.0, 1.0), (2.0, 0.5)))
    land_wet = sorted(v for v, l in zip(wet, is_land) if l)
    f_cut = land_wet[int(len(land_wet) * 0.66)] if land_wet else 1
    terrain = []
    for i in range(n):
        if not is_land[i]:
            terrain.append("o")
        elif elev[i] >= m_cut:
            terrain.append("m")
        elif elev[i] >= h_cut:
            terrain.append("h")
        elif wet[i] >= f_cut:
            terrain.append("f")
        else:
            terrain.append("g")

    # capitals: spread out over the bigger landmasses
    comp, sizes = _landmasses(hx, terrain)
    edge = 1 if hx.w <= 14 else 2
    cand = [i for i in range(n) if terrain[i] in "gfh" and sizes[comp[i]] >= 12
            and edge <= hx.xy[i][0] < hx.w - edge and edge <= hx.xy[i][1] < hx.h - edge]
    if len(cand) < len(tribes):
        raise MapError("Not enough land for every tribe")
    caps = [rng.choice(cand)]
    while len(caps) < len(tribes):
        scored = sorted(cand, key=lambda t: -min(hx.dist(t, c) for c in caps))
        top = scored[:max(1, len(scored) // 25)]
        caps.append(rng.choice(top))
    min_gap = 3 if size_key <= 1 else 4
    for a in range(len(caps)):
        for b in range(a + 1, len(caps)):
            if hx.dist(caps[a], caps[b]) < min_gap:
                raise MapError("Capitals too close")
    # farthest-point sampling picked the order; shuffle which tribe gets which site
    order = list(range(len(caps)))
    rng.shuffle(order)
    caps = [caps[k] for k in order]

    # tribe home terrain
    for tile, tribe in zip(caps, tribes):
        _home_terrain(rng, hx, terrain, tile, TRIBES[tribe]["bias"])

    # water depth: shallow near land
    for i in range(n):
        if terrain[i] in "wo":
            terrain[i] = "o"
    for i in range(n):
        if terrain[i] == "o":
            near = any(terrain[u] in LAND for u in hx.nb[i])
            if near:
                terrain[i] = "w"
    for i in range(n):
        if terrain[i] == "o" and any(terrain[u] == "w" for u in hx.nb[i]) and rng.random() < 0.3:
            terrain[i] = "w"

    taken_names: set = set()
    cities = []
    for k, (tile, tribe) in enumerate(zip(caps, tribes)):
        cities.append({"tile": tile, "seat": k, "name": None})
    occupied = set(caps)

    # villages
    land_tiles = [i for i in range(n) if terrain[i] in LAND]
    want = max(len(tribes) * 2, len(land_tiles) // 11)
    pool = [i for i in land_tiles if terrain[i] != "m"]
    rng.shuffle(pool)
    villages = []
    for t in pool:
        if len(villages) >= want:
            break
        if all(hx.dist(t, c) >= 3 for c in occupied):
            villages.append(t)
            occupied.add(t)
    for t in villages:
        cities.append({"tile": t, "seat": None, "name": village_name(rng, taken_names)})

    # the Crown
    crown_tile = None
    if crown:
        center = (hx.h // 2) * hx.w + hx.w // 2
        best = sorted(range(n), key=lambda t: (hx.dist(t, center), t))
        for t in best:
            if all(hx.dist(t, c) >= 4 for c in caps) and all(hx.dist(t, v) >= 2 for v in villages):
                crown_tile = t
                break
        if crown_tile is None:
            crown_tile = best[0]
        if terrain[crown_tile] not in LAND or terrain[crown_tile] == "m":
            terrain[crown_tile] = "g"
        for u in hx.nb[crown_tile]:  # a small island at least, reachable by sea
            if terrain[u] == "o":
                terrain[u] = "w"
        if crown_tile in villages:
            villages.remove(crown_tile)
            cities = [c for c in cities if c["tile"] != crown_tile]
        occupied.add(crown_tile)

    # resources
    res: dict[int, str] = {}
    for i in range(n):
        if i in occupied:
            continue
        r = rng.random()
        t = terrain[i]
        if t == "g":
            got = "fruit" if r < 0.13 else "grain" if r < 0.27 else "lux" if r < 0.30 else None
        elif t == "f":
            got = "game" if r < 0.22 else "fruit" if r < 0.27 else "lux" if r < 0.29 else None
        elif t == "h":
            got = "ore" if r < 0.25 else "lux" if r < 0.28 else None
        elif t == "m":
            got = "ore" if r < 0.3 else None
        elif t == "w":
            got = "fish" if r < 0.2 else None
        else:
            got = None
        if got:
            res[i] = got
    for tile, tribe in zip(caps, tribes):
        _fair_start(rng, hx, terrain, res, tile, tribe, occupied)
    for t in villages:
        _village_food(rng, hx, terrain, res, t, occupied)

    # ruins and lairs
    ruins, lairs = [], {}
    if wilds:
        spots = [i for i in land_tiles if i not in occupied and terrain[i] != "m" and i not in res]
        rng.shuffle(spots)
        want_r = max(2, len(land_tiles) // 30)
        want_l = max(1, len(land_tiles) // 40)
        for t in spots:
            if len(ruins) >= want_r:
                break
            if all(hx.dist(t, c) >= 3 for c in caps) and all(hx.dist(t, x) >= 2 for x in villages + ruins):
                ruins.append(t)
        for t in spots:
            if len(lairs) >= want_l:
                break
            if t in ruins:
                continue
            if all(hx.dist(t, c) >= 4 for c in caps) and all(hx.dist(t, x) >= 2 for x in villages + ruins + list(lairs)):
                lairs[t] = "bear" if rng.random() < 0.4 else "wolf"
    return {"w": hx.w, "h": hx.h, "terrain": "".join(terrain), "res": res, "cities": cities,
            "ruins": ruins, "lairs": lairs, "crown": crown_tile}


def _home_terrain(rng, hx: Hex, terrain, tile, bias):
    near = [t for t in hx.within(tile, 3) if t != tile and terrain[t] in LAND]
    for t in near:
        r = rng.random()
        cur = terrain[t]
        if bias == "hills" and cur in "gf" and r < 0.3:
            terrain[t] = "h" if hx.dist(tile, t) < 3 or r < 0.2 else "m"
        elif bias == "plains" and cur in "fh" and r < 0.65:
            terrain[t] = "g"
        elif bias == "forest" and cur in "gh" and r < 0.55:
            terrain[t] = "f"
        elif bias == "rugged" and cur == "g":
            terrain[t] = "f" if r < 0.3 else "h" if r < 0.5 else cur
    terrain[tile] = "g"
    for t in hx.nb[tile]:  # no mountain walls or deep sea right next to a capital
        if terrain[t] == "m":
            terrain[t] = "h"
    if bias == "coast" and not any(terrain[t] not in LAND for t in hx.nb[tile]):
        ring = list(hx.nb[tile])
        rng.shuffle(ring)
        for t in ring[:2]:
            terrain[t] = "w"


def _fair_start(rng, hx: Hex, terrain, res, tile, tribe, occupied):
    """Guarantee every capital a similar spread of food within reach."""
    start = TRIBES[tribe]["tech"]
    first = {"foraging": "fruit", "hunting": "game", "fishing": "fish"}.get(start)
    ring1 = [t for t in hx.nb[tile] if t not in occupied]
    ring2 = [t for t in hx.ring(tile, 2) if t not in occupied]
    for t in ring1:  # clear the slate next to the capital, then lay out a fair set
        res.pop(t, None)
    rng.shuffle(ring1)
    plan = [first or rng.choice(("fruit", "game")), rng.choice(("fruit", "game", "fish")), rng.choice(("grain", "ore", "fish"))]
    if tribe == "hearthbound":
        plan[2] = "grain"
    if tribe == "tidekin":
        plan[1] = "fish"
    for want in plan:
        for choice in (want, "fruit", "game", "grain"):
            spot = _spot_for(hx, terrain, res, ring1, choice)
            if spot is not None:
                res[spot] = choice
                break
    have2 = sum(1 for t in ring2 if t in res)
    extra = ["fruit", "game", "grain", "ore", "fish"]
    rng.shuffle(extra)
    if TRIBES[tribe]["bias"] == "lux":
        extra.insert(0, "lux")
    for want in extra:
        if have2 >= 3:
            break
        spot = _spot_for(hx, terrain, res, ring2, want)
        if spot is not None:
            res[spot] = want
            have2 += 1


def _spot_for(hx, terrain, res, tiles, want):
    """A tile among ``tiles`` that can hold resource ``want`` (reshaping terrain if needed)."""
    fits = {"fruit": "gf", "game": "f", "grain": "g", "ore": "hm", "fish": "w", "lux": "gfh"}[want]
    for t in tiles:
        if t not in res and terrain[t] in fits:
            return t
    for t in tiles:
        if t in res:
            continue
        cur = terrain[t]
        if want == "fish":
            if cur in "wo":
                terrain[t] = "w"
                return t
            continue
        if cur in LAND:
            terrain[t] = {"fruit": "g", "game": "f", "grain": "g", "ore": "h", "lux": "g"}[want]
            return t
    return None


def _village_food(rng, hx, terrain, res, tile, occupied):
    near = [t for t in hx.nb[tile] if t not in occupied]
    if sum(1 for t in near if t in res) >= 2:
        return
    rng.shuffle(near)
    for want in ("fruit", "game", "grain", "fish"):
        if sum(1 for t in near if t in res) >= 2:
            break
        spot = _spot_for(hx, terrain, res, [t for t in near if terrain[t] != "o"], want)
        if spot is not None:
            res[spot] = want
