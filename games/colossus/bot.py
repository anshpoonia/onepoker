"""Robots for Colossus.

A robot looks at every column it may use, tries out the sensible ways to use it on a
copy of the game, and keeps the turn that leaves it best placed. It only judges by what
a player in its seat could see: never by other hands, other ambitions or the order of
a deck. Skill changes how carefully it chooses and how readily it picks a fight.
"""
from __future__ import annotations

import math
from itertools import combinations

from .rules import BLUEPRINTS, BOTTOMS, BUILDINGS, COST_IN, ENCOUNTERS, GIFTS, GOODS, MAX_WORKERS, STARS_TO_END, SURVEYS, talents, tier
from .world import HEART, HEXES, NEXT, SHORE, YIELDS, distance

NOISE = (2.6, 0.7, 0.0)  # how far a robot's judgement wanders, by skill
FIGHTS = (0.0, 0.8, 1.0)  # its taste for battles
WORTH = {"coins": 1.0, "might": 0.75, "favour": 1.1, "cards": 1.0, "workers": 3.0, "iron": 1.1, "peat": 1.1, "timber": 1.1,
         "grain": 1.1, "any": 1.35, "refit": 5.0, "raise": 7.0, "build": 6.0, "enlist": 6.5}


# ---------------------------------------------------------------- what a position is worth
W = {"fav": 0.35, "cog": 2.9, "walk": 5.2, "rec": 4.4, "built": 3.6, "land": 0.8, "goods": 1.25, "work": 1.0, "star": 3.0, "might": 0.5, "goal": 0.75,
     "ready": 0.9, "meet": 4.6, "over": 8.0, "prize": 7.5, "lose": 7.0}


def value(g, pid) -> float:
    s = g.seats[pid]
    rulers = g.rulers()
    lead = max(len(x.stars) for x in g.seats.values())
    late = min(1.0, max(lead / STARS_TO_END, len(s.stars) / 5))
    # what stars, land and goods will be multiplied by, leaning towards where favour is heading
    f = s.favour
    up = min(2.0, max(0.0, (f - 3) / 6)) if late < 0.8 else (f > 6) + (f > 12) + 0.04 * f
    star, land, pair = 3 + up, 2 + up, 1 + up
    mine = [h for h, p in rulers.items() if p == pid]
    lands = len(mine) + (2 if HEART in mine else 0)
    v = s.coins + 0.0
    v += len(s.stars) * star + (4 - min(4, len(s.stars))) * up * 0.8 + W["star"] * len(s.stars) * (1 - 0.5 * late)
    v += lands * (W["land"] + (land - W["land"]) * late) + max(0, 7 - lands) * up * 0.5 * (1 - late)
    v += (6 - len(s.cogs)) * W["cog"] * (1.15 - 0.6 * late) + len(s.walkers) * W["walk"] * (1.1 - 0.4 * late) + len(s.recruits) * W["rec"] * (1.15 - 0.5 * late)
    # workers: a few are worth a lot; a crowd is dear to keep
    n = len(s.workers)
    v += (0, 0, 4.0, 8.0, 11.0, 13.6, 14.2, 15.4, 15.0)[n] * W["work"] - (0, 0, 0, 0, 0.3, 0.3, 1.0, 1.0, 1.5)[n] * W["over"] * (1 - late)
    v += _near(s.might, 16, "might" in s.stars, W["might"]) + W["fav"] * f + (3.0 * (f - 14) / 4 if 14 < f < 18 else 0)
    v += min(len(s.hand), 5) * 0.7
    if s.blueprint:
        v += 5.0 * (1.2 - late)
    # goods: worth most when they pay for the next thing
    have = g.stores(pid, rulers)
    built = [h for h, b in g.buildings.items() if b[0] == pid]
    room = {"refit": len(s.cogs), "raise": 4 - len(s.walkers), "build": 4 - len(built), "enlist": 4 - len(s.recruits)}
    for i in range(4):
        _, bottom, cost, _coins = s.column(i)
        k = have[COST_IN[bottom]]
        if room[bottom] > 0:
            v += W["goods"] * min(k, cost) + (W["ready"] if k >= cost and s.last != i else 0) + 0.35 * min(max(0, k - cost), cost)
    v += (sum(have.values()) // 2) * pair * (0.2 + 0.8 * late)
    v += W["built"] * len(built) + SURVEYS[g.survey][2][g.survey_count(pid)] * 0.8
    # workers on different kinds of land, and safe
    kinds = set()
    for u, at in s.units.items():
        if at[0] == "H":
            v -= 1.3 if u[0] == "W" else 0.8
        elif u[0] == "W":
            kinds.add(HEXES[at])
    need = {YIELDS[k] for k in kinds if k in YIELDS}
    v += 0.8 * len(need & set(GOODS)) + (1.6 if "worker" in need and n < 5 else 0)
    # somewhere to go for the leader
    at = s.units["L"]
    goals = [distance(at, t) for t in g.tokens]
    if s.blueprint is None and g.blueprints:
        goals.append(distance(at, HEART) * 0.8)
        if at == HEART:
            v += 3.0
    if goals:
        v -= W["goal"] * min(goals)
    if g.ambitions_met(pid):
        v += 7.0
    return v


def _near(n, goal, done, each) -> float:
    return n * each * 0.6 if done else n * each + (0.6 * max(0, n - goal + 5) if n < goal else 4.0)


def _odds(g, pid, h) -> float:
    """A guess at winning a battle on this hex, from what's on the table."""
    s = g.seats[pid]
    foe = next(p for p, u in g.strangers(pid, h) if u[0] != "W")
    f = g.seats[foe]
    mine = min(7, s.might) + sum(sorted(s.hand, reverse=True)[:len(g.fighters(pid, h))]) + g.edge(pid, h, False)
    k = min(len(f.hand), len(g.fighters(foe, h)) - s.talent("ambush"))
    theirs = 0.8 * min(7, f.might) + 2.6 * max(0, k) + g.edge(foe, h, True)
    return 1 / (1 + math.exp(-(mine - theirs) / 2.2))


def _battles(g, pid, skill) -> float:
    """What the battles a march has started are worth."""
    s = g.seats[pid]
    v = 0.0
    for h in g.fights:
        p = _odds(g, pid, h)
        prize = (W["prize"] if s.stars.count("battle") < 2 else 1.0) + 1.0 * sum(g.goods.get(h, {}).values()) + 2.0
        folk = sum(u[0] == "W" for _, u in g.strangers(pid, h))
        v += FIGHTS[skill] * p * (prize - folk * 0.9) - (1 - p) * W["lose"] - 2.4
        if skill == 0:
            v -= 6
    return v


def _meets(g, pid) -> float:
    return W["meet"] * len(g.meets)


# ---------------------------------------------------------------- ways to use a column
def _try(g, fn):
    """Play fn on a copy; the copy, or None if it wasn't legal."""
    from .engine import ColossusError
    t = g.copy()
    try:
        fn(t)
    except ColossusError:
        return None
    return t


def _wanted(g, pid) -> list[str]:
    """Goods in the order a player could use them."""
    s, have = g.seats[pid], g.stores(pid)
    done = {"refit": not s.cogs, "raise": len(s.walkers) == 4, "build": not g.kinds_left(pid), "enlist": len(s.recruits) == 4}
    out = []
    for i in range(4):
        _, bottom, cost, coins = s.column(i)
        short = cost - have[COST_IN[bottom]]
        out.append(((3 if done[bottom] else 0) + (1.5 if short <= 0 else 0.4 * short) + (0.7 if s.last == i else 0) - 0.15 * coins, COST_IN[bottom], max(0, short)))
    out.sort()
    return [k for _, k, n in out for _ in range(max(1, n))]


def _safest(g, pid) -> str | None:
    spots = g.worker_spots(pid)
    rulers = g.rulers()
    return max(spots, key=lambda h: (-sum(rulers.get(n, pid) != pid for n in NEXT[h]), -distance(h, g.seats[pid].home), h), default=None)


def _march(g, pid, skill):
    """The best march found one step at a time, as (moves, position)."""
    here, moves = g, []
    best = value(g, pid) - 1.5 if g.phase == "pick" else value(g, pid) + _battles(g, pid, skill) + _meets(g, pid)
    for _ in range(6):
        found = None
        last = here.march["unit"] if here.march else None
        ways = here.movable(pid)
        units = here.seats[pid].units
        tried = set()
        for u, spots in ways.items():
            at = units[u]
            twin = (u[0], at) if u != last and u != "L" else u
            if twin in tried:
                continue  # one worker is as good as another
            tried.add(twin)
            for to in spots:
                if to == here.seats[pid].home or (u[0] == "W" and to == HEART and len(here.seats[pid].workers) < 4):
                    continue
                foes = here.strangers(pid, to)
                if foes and u[0] != "W" and any(x[0] != "W" for _, x in foes) and skill == 0:
                    continue
                pile = here.goods.get(at) or {}
                stay = [x for x, h in units.items() if h == at and x != u]
                loads = [pile if pile and not stay else {}]
                riders = [None]
                if u[0] == "M" or (u == "L" and here.seats[pid].people == "wind"):
                    crew = [x for x in stay if x[0] == "W"][:3]
                    if crew and to in HEXES and HEXES[to] != "lake":
                        riders.append(crew)
                for r in riders:
                    for load in ([pile] if r and pile and len(r) == len(stay) else loads):
                        t = _try(here, lambda x: x.move(pid, u, to, dict(load), r))
                        if t is None:
                            continue
                        v = value(t, pid) + (_battles(t, pid, skill) + _meets(t, pid) if t.phase == "top" else W["meet"] * (t.phase == "meet") + _late_battle(t, pid, skill))
                        if found is None or v > found[0]:
                            found = (v, ["move", u, to, dict(load), r], t)
        if found is None or found[0] <= best + 0.05:
            break
        best = found[0]
        moves.append(found[1])
        here = found[2]
        if here.phase != "top":
            break
    return best, moves, here


def _late_battle(t, pid, skill) -> float:
    if t.phase != "battle" or t.battle["att"] != pid:
        return 0.0
    t.fights = [t.battle["at"], *t.fights]
    v = _battles(t, pid, skill)
    t.fights = t.fights[1:]
    return v


def _works(g, pid):
    """Good choices of territories to work."""
    s = g.seats[pid]
    sites = g.sites(pid)
    mill = g._has(pid, "mill")
    wanted = _wanted(g, pid)
    first = {k: i for i, k in reversed(list(enumerate(wanted)))}

    def worth(h):
        k = YIELDS[HEXES[h]]
        n = sites[h]
        if k == "worker":
            return min(n, MAX_WORKERS - len(s.workers)) * (3.2 if len(s.workers) < 6 else 1.8)
        return n * (1.7 - 0.12 * first.get(k, 8))
    rest = sorted((h for h in sites if h != mill), key=lambda h: (-worth(h), h))[:4]
    n = min(g.work_limit(s), len(rest))
    picks = [list(c) for c in combinations(rest, n)][:4] if n else [[]]
    if mill in sites:
        picks = [[*c, mill] for c in picks]
    return [c for c in picks if c]


def _bottoms(g, pid, action, free):
    """Ways to take a bottom action."""
    s = g.seats[pid]
    if action == "refit":
        if not s.cogs:
            return [["refit", None, None]] if not free else []
        cogs = [c for c in ("work", "march", "might", "favour", "cards", "wages") if c in s.cogs][:3]
        left = {b: s.slots(b) for b in BOTTOMS if s.slots(b) > 0}
        busy = {"raise": 4 - len(s.walkers), "build": len(g.kinds_left(pid)), "enlist": 4 - len(s.recruits), "refit": len(s.cogs)}
        onto = sorted(left, key=lambda b: (-busy[b], b))[:2]
        return [["refit", c, b] for c in cogs for b in onto]
    if action == "raise":
        if len(s.walkers) == 4:
            return [["raise_walker", None, None]] if not free else []
        spots = sorted(g.worker_spots(pid), key=lambda h: (distance(h, HEART), h))[:2]
        order = [i for i in ((0, 3, 1, 2) if talents(s.people)[1] not in ("caravan", "passes") else (0, 1, 3, 2)) if f"M{i}" not in s.units][:2]
        return [["raise_walker", h, i] for h in spots for i in order]
    if action == "build":
        kinds = g.kinds_left(pid)
        if not kinds:
            return [["build", None, None]] if not free else []
        order = [k for k in ("mill", "smithy", "bell", "depot") if k in kinds][:2]
        return [["build", h, k] for h in g.building_spots(pid)[:7] for k in order]
    if len(s.recruits) == 4:
        return [["enlist", None, None]] if not free else []
    gifts = [k for k in ("coins", "favour", "might", "cards") if k not in s.gifts]
    if s.might >= 14:
        gifts.sort(key=lambda k: k != "might")
    if s.favour >= 16 or (tier(s.favour) != tier(min(18, s.favour + 2))):
        gifts.sort(key=lambda k: k != "favour")
    uses = [b for b in ("enlist", "build", "refit", "raise") if b not in s.recruits]
    return [["enlist", b, gifts[0]] for b in uses[:3]]


def _bottom_worth(g, pid, move, skill=1) -> float:
    """Little extras the position alone doesn't show."""
    kind, a, b = move
    if kind == "refit" and a:
        return {"work": 1.4, "march": 1.1, "might": 0.5, "favour": 0.6, "cards": 0.2, "wages": 0.1}[a]
    if kind == "raise_walker" and b is not None:
        return {"ford": 1.6, "stride": 1.2}.get(talents(g.seats[pid].people)[b], 0.6)
    if kind == "build" and b:
        return {"mill": 1.4, "smithy": 0.9, "bell": 0.5, "depot": 0.4}[b] + (0.5 if YIELDS.get(HEXES[a]) == "worker" and b == "mill" and len(g.seats[pid].workers) >= 8 else 0) * -4
    if kind == "enlist" and a:
        near = [g.seats[p] for p in g.neighbours(pid)]
        return 0.4 + 0.25 * sum(a not in x.recruits for x in near)
    return 0.0


def _best_bottom(g, pid, action, free=False, skill=1):
    """(value, move, position) for the best way to take a bottom action, or None."""
    best = None
    for m in _bottoms(g, pid, action, free):
        t = _try(g, lambda x: do(x, pid, m, free))
        if t is None:
            continue
        v = value(t, pid) + _bottom_worth(g, pid, m)
        if best is None or v > best[0]:
            best = (v, m, t)
    return best


def do(g, pid, move, free=False) -> None:
    """Play one move written as [name, arguments…]."""
    name, *args = move
    if name in ("refit", "raise_walker", "build", "enlist"):
        getattr(g, name)(pid, *args, free=free)
    else:
        getattr(g, name)(pid, *args)


# ---------------------------------------------------------------- a whole turn
def _plan(g, pid, skill) -> list:
    """The best turn found, as a list of moves."""
    s = g.seats[pid]
    cols = g.columns(pid)
    noise = NOISE[skill]
    rng = g._rng
    best = (-1e9, [["rest", min(cols)]])
    for col in cols:
        tops: list[tuple[float, list, object]] = []
        base = (value(g, pid), [], g)
        if col == 0:
            tops.append(_march(g, pid, skill))
            t = _try(g, lambda x: x.wages(pid))
            tops.append((value(t, pid) - 0.4, [["wages"]], t))
        elif col == 1 and s.coins:
            for take in ("might", "cards"):
                t = _try(g, lambda x: x.drill(pid, take))
                if t:
                    tops.append((value(t, pid), [["drill", take]], t))
        elif col == 2 and s.coins:
            spot = _safest(g, pid)
            want = _wanted(g, pid)[:2]
            ways = [["barter", "favour"]] + ([["barter", "goods", want, spot], ["barter", "goods", [want[0]] * 2, spot]] if spot else [])
            for w in ways:
                t = _try(g, lambda x: do(x, pid, w))
                if t:
                    tops.append((value(t, pid), [w], t))
        elif col == 3:
            crew = len(s.workers)
            for at in _works(g, pid):
                born = sum(g.sites(pid)[h] for h in at if HEXES[h] == "village")
                # not every newborn is welcome: past five workers the upkeep bites
                for hands in (None, 5 - crew) if crew <= 5 < crew + born else (None,):
                    t = _try(g, lambda x: x.work(pid, at, hands))
                    if t:
                        tops.append((value(t, pid), [["work", at, hands]], t))
        elif col == 4:
            gain = BLUEPRINTS[s.blueprint][2]
            spots = g.gift_spots(pid)
            goods = (_wanted(g, pid) * 3)[:gain.get("any", 0)] or None
            t = _try(g, lambda x: x.invent(pid, goods, spots[0] if spots else None))
            if t:
                tops.append((value(t, pid) + 1.5 + sum(WORTH[k] * n for k, n in gain.items() if k in ("refit", "raise", "build", "enlist")),
                             [["invent", goods, spots[0] if spots else None]], t))
        action = s.column(col)[1] if col < 4 else None
        for v, moves, t in [*tops, base]:
            total, plan = v, list(moves)
            if action and (not moves or (t.phase == "bottom" and t.current == pid) or t.phase == "top"):
                if t.phase == "top":  # a march still open: close it to see what follows
                    t = _try(t, lambda x: x.skip(pid)) if not (t.fights or t.meets) else None
                if t is not None and (not moves or (t.phase == "bottom" and t.current == pid)):
                    b = _best_bottom(t, pid, action, skill=skill)
                    if b and b[0] > (v if moves else v - 9):
                        total, plan = b[0] + (v - value(t, pid) if moves and t.phase == "bottom" else 0), [*moves, b[1]]
            if not plan:
                continue
            if noise:
                total += rng.gauss(0, noise)
            if total > best[0]:
                best = (total, plan)
    return best[1]


def play(g, pid, skill) -> None:
    """One step for a robot."""
    if g.phase == "battle":
        g.fight(pid, *bid(g, pid, skill))
        return
    if pid == g.current:
        ready = g.ambitions_met(pid)
        if ready:
            g.reveal(pid, ready[0])
            return
    phase = g.phase
    if phase in ("pick", "top", "bottom") and g.plan and g.plan[0] == g.seq and _follow(g, pid):
        return
    if phase == "pick":
        g.plan = [g.seq, _plan(g, pid, skill)]
        _follow(g, pid)
    elif phase == "top":
        _, moves, _ = _march(g, pid, skill)
        g.plan = [g.seq, [*moves, ["skip"]]]
        _follow(g, pid)
    elif phase == "meet":
        _answer(g, pid)
    elif phase == "blueprint":
        g.choose_blueprint(pid, max(g.offer, key=lambda b: (_worth(g, pid, BLUEPRINTS[b][2]) - _worth(g, pid, BLUEPRINTS[b][1]), b)))
    elif phase == "gift":
        b = _best_bottom(g, pid, g.todo[0], free=True)
        if b:
            do(g, pid, b[1], free=True)
        else:
            g.skip(pid)
    else:
        b = _best_bottom(g, pid, g.seats[pid].column(g.col)[1]) if g.then != "done" and g.bottom_ready(pid) else None
        if b and b[0] > value(g, pid) - 6:
            do(g, pid, b[1])
        else:
            g.skip(pid)


def _follow(g, pid) -> bool:
    """Play the next move of the plan, if it still stands."""
    from .engine import ColossusError
    moves, g.plan = g.plan[1], None
    if not moves:
        return False
    # the march ends by itself when everybody has moved, so a move meant for later may be next
    if g.phase == "top" and moves[0][0] not in ("move", "skip"):
        moves = [["skip"], *moves]
    if g.phase == "bottom" and moves[0][0] in ("move", "skip"):
        moves = [m for m in moves if m[0] not in ("move", "skip")] or [["skip"]]
    try:
        do(g, pid, moves[0])
    except ColossusError:
        return False
    if g.phase != "over" and g.current == pid:
        g.plan = [g.seq, moves[1:]]
    return True


def _worth(g, pid, d: dict) -> float:
    s = g.seats[pid]
    v = 0.0
    for k, n in d.items():
        if k in ("refit", "raise", "build", "enlist") and not g.can_do(pid, k):
            continue
        if k == "workers":
            n = min(n, MAX_WORKERS - len(s.workers))
        if k == "might":
            n = min(n, 16 - s.might)
        if k == "favour" and s.favour in (5, 6, 7, 11, 12, 13):
            v += 1.0  # close to a better multiplier, either way
        v += WORTH[k] * n
    return v


def _answer(g, pid) -> None:
    can = g.answers(pid)
    rows = ENCOUNTERS[g.meeting["id"]][3]
    best = max((i for i in range(3) if can[i]), key=lambda i: (_worth(g, pid, rows[i][2]) - _worth(g, pid, rows[i][1]), -i))
    n = rows[best][2].get("any", 0)
    g.meet(pid, best, (_wanted(g, pid) * 5)[:n] or None)


def bid(g, pid, skill) -> tuple[int, list[int]]:
    """How much to put into a battle: enough to beat a fair guess, no more than it's worth."""
    s = g.seats[pid]
    b = g.battle
    foe = b["def"] if pid == b["att"] else b["att"]
    f = g.seats[foe]
    limit = g.card_limit(pid)
    cards = sorted(s.hand, reverse=True)[:limit]
    most = min(7, s.might)
    edge = g.edge(pid, b["at"], pid == b["def"])
    rng = g._rng
    k = g.card_limit(foe)
    guess = min(7, f.might) * rng.uniform(0.45, 1.0) + k * rng.uniform(1.6, 3.6) + g.edge(foe, b["at"], foe == b["def"])
    if skill == 0:
        guess *= rng.uniform(0.5, 1.0)
    need = math.ceil(guess) + (pid == b["def"]) - edge
    if most + sum(cards) < need - 2:  # hopeless: lose cheaply, but still draw a card for trying
        return min(1, most), []
    use: list[int] = []
    for c in sorted(cards):
        if sum(use) + most >= need:
            break
        use.append(c)
    spare = max(0, need - sum(use))
    return min(most, max(spare, 1 if most else 0)), use


def stand_in(g, pid) -> None:
    """For somebody who stepped away: keep their game alive without spending what they've saved."""
    if g.phase == "pick":
        cols = g.columns(pid)
        g.wages(pid) if 0 in cols else g.rest(pid, cols[0])
    elif g.phase == "battle":
        g.fight(pid, *bid(g, pid, 1))
    elif g.phase == "meet":
        n = ENCOUNTERS[g.meeting["id"]][3][0][2].get("any", 0)
        g.meet(pid, 0, (_wanted(g, pid) * 5)[:n] or None)
    elif g.phase == "blueprint" or g.phase == "gift":
        play(g, pid, 1)
    else:
        g.skip(pid)


# names other modules may want
__all__ = ["BUILDINGS", "GIFTS", "bid", "do", "play", "stand_in", "value"]
