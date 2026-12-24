"""The sky: where every world is on any round, what's linked, and what lines up.

A world is ``{"id", "name", "kind", "orbit", "mark", ...}`` where ``mark`` is
its hour-mark at the start of the game. ``turned[o]`` is how far orbit ``o``
has moved since then, so a world's mark ``ahead`` rounds from now is
``mark + turned[o] + DRIFT[o] * ahead`` (mod the number of spokes).

The browser mirrors these few functions (``public/js/games/sovereign/sky.js``)
so it can preview any future sky without asking the server; a test checks the
two against each other.
"""
from __future__ import annotations

from .rules import DENSITY, DRIFT, HOME_ORBIT, LENGTHS, LINE_MIN, ORBITS, RESOURCES, SPOKES, WORLD_NAMES


def mark_at(world: dict, turned, spokes: int, ahead: int = 0) -> int:
    o = world["orbit"]
    return (world["mark"] + turned[o] + DRIFT[o] * ahead) % spokes


def gap(a: int, b: int, spokes: int) -> int:
    """Shortest distance between two hour-marks."""
    d = (a - b) % spokes
    return min(d, spokes - d)


def lines(worlds, turned, spokes: int, burned: int, ahead: int = 0) -> list[list[int]]:
    """Every conjunction: lists of world ids sharing a mark, inner orbit first."""
    by_mark: dict[int, list] = {}
    for w in worlds:
        if w["orbit"] >= burned:
            by_mark.setdefault(mark_at(w, turned, spokes, ahead), []).append(w)
    return [[w["id"] for w in sorted(ws, key=lambda w: w["orbit"])]
            for _, ws in sorted(by_mark.items()) if len(ws) >= LINE_MIN]


def links(worlds, turned, spokes: int, burned: int, reach: int = 1) -> dict[int, set]:
    """Which worlds a fleet can sail between right now.

    Along an orbit you reach the next world either way. Between neighbouring
    orbits you reach worlds at most ``reach`` marks apart.
    """
    alive = [w for w in worlds if w["orbit"] >= burned]
    out: dict[int, set] = {w["id"]: set() for w in alive}
    for o in range(burned, ORBITS):
        ring = sorted((w for w in alive if w["orbit"] == o), key=lambda w: mark_at(w, turned, spokes))
        for i, w in enumerate(ring):
            other = ring[(i + 1) % len(ring)]
            if other is not w:
                out[w["id"]].add(other["id"])
                out[other["id"]].add(w["id"])
            for v in alive:
                if v["orbit"] == o + 1 and gap(mark_at(w, turned, spokes), mark_at(v, turned, spokes), spokes) <= reach:
                    out[w["id"]].add(v["id"])
                    out[v["id"]].add(w["id"])
    return out


def burned_by(rounds: int, done: int) -> int:
    """How many orbits the star has swallowed once ``done`` rounds are over."""
    return sum(1 for r in LENGTHS[rounds] if r <= done)


def generate(rng, players: int, rounds: int) -> dict:
    """A fair, interesting sky: thrones evenly spaced on one orbit, every
    resource in reach, one to four conjunctions most rounds, a big finale."""
    spokes = SPOKES[players]
    best = None
    for _ in range(400):
        sky = _attempt(rng, players, spokes)
        cost = _dullness(sky, spokes, rounds)
        if best is None or cost < best[0]:
            best = (cost, sky)
        if cost == 0:
            break
    worlds = best[1]
    names = list(WORLD_NAMES)
    rng.shuffle(names)
    for w, name in zip(worlds, names):
        w["name"] = name
    return {"spokes": spokes, "worlds": worlds}


def _attempt(rng, players: int, spokes: int) -> list[dict]:
    worlds = []
    for o in range(ORBITS):
        want = round(DENSITY[o] * spokes)
        marks = []
        if o == HOME_ORBIT:
            marks = [k * spokes // players for k in range(players)]
        free = [m for m in range(spokes) if m not in marks]
        rng.shuffle(free)
        for m in free:
            if len(marks) >= max(want, players):
                break
            marks.append(m)
        deck = [RESOURCES[(i + o) % 3] for i in range(len(marks))]
        rng.shuffle(deck)
        for i, m in enumerate(marks):
            seat = i if o == HOME_ORBIT and i < players else None
            worlds.append({"id": len(worlds), "orbit": o, "mark": m, "seat": seat,
                           "kind": "throne" if seat is not None else deck[i], "name": ""})
    return worlds


def _dullness(worlds, spokes: int, rounds: int) -> int:
    """0 for a sky worth playing; higher the more rounds are empty or crowded."""
    cost = 0
    scale = spokes / 12
    for t in range(1, rounds + 1):
        n = len(lines(worlds, [0] * ORBITS, spokes, burned_by(rounds, t - 1), t))
        lo, hi = (max(2, round(1.5 * scale)), 9) if t == rounds else (1, round(4 * scale))
        cost += max(0, lo - n) * 3 + max(0, n - hi)
    near = links(worlds, [0] * ORBITS, spokes, 0)
    sizes = [len(near[w["id"]]) for w in worlds if w["seat"] is not None]
    cost += (max(sizes) - min(sizes)) + 2 * max(0, 3 - min(sizes))
    return cost
