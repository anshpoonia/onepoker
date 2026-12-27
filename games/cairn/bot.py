"""Robots for Cairn.

A robot tries everything it could do next on a copy of the game, answers whatever choices
follow, and keeps what leaves it best placed. It also looks for goods it could raise first
(a purse, the cook) to afford something it's just short of. The copy has blank decks, so a
robot knows no more than a player in its seat. Skill changes how carefully it chooses.
"""
from __future__ import annotations

import random  # noqa: F401 (kept for callers that seed it)

from .engine import CARD, CHOICES, CairnError, short
from .rules import CARDS, CREW, GEAR, GOODS, RELICS, WALL, WARDENS
from .world import DAYS, GORGE, LAMP, LOG, SPOTS, step

NOISE = (2.0, 0.55, 0.0)  # how far a robot's judgement wanders, by skill
W = {"coin": 0.62, "league": 0.8, "tile": 1.2, "bronze": 1.7, "amber": 2.6, "late": 0.72, "draw": 0.75, "chill": 0.75, "scout": 2.6, "crew": 0.8,
     "deck": 0.34, "guard": 0.8, "ledge": 5.5, "gorge": 8.5, "study": 0.45, "done": 0.3}
TRAVEL = {"f": 0.75, "r": 1.15, "b": 1.15, "B": 1.6, "rr": 1.8, "bb": 1.8}


def worth(steps, k=1.0) -> float:
    """What a list of steps is good for, very roughly."""
    v = 0.0
    for s in steps:
        op = s[0]
        if op == "gain":
            v += sum(W[g] * n for g, n in s[1].items())
        elif op == "draw":
            v += W["draw"] * s[1]
        elif op == "chill":
            v -= 1.6 * s[1]
        elif op == "banish":
            v += 1.1 * s[1]
        elif op == "trade":
            v += max(0.3, 0.8 * (sum(W[g] * n for g, n in s[2].items()) - sum(W[g] * n for g, n in s[1].items())))
        elif op == "either":
            v += max(worth(s[1]), worth(s[2])) + 0.2
        elif op == "trek":
            v += TRAVEL.get(s[1], 1.0) * 0.8 + 0.5 * s[2]
        elif op == "again":
            v += 1.6
        elif op == "home":
            v += 1.9
        elif op in ("settle", "study"):
            v += 0.8 * (s[2] if op == "study" else s[1])
        elif op == "buy":
            v += 0.5 * s[2]
        elif op == "ready":
            v += 0.7
        elif op in ("recruit", "train"):
            v += 2.5
        elif op == "cycle":
            v += 0.35 + 0.6 * (s[1] - 1)
        elif op == "borrow":
            v += 1.2
        elif op == "credit":
            v += TRAVEL[s[1]] * 0.8
        elif op == "perk":
            v += 0.5 * s[2]
        elif op == "per":
            v += sum(W[g] for g in s[2]) * 1.3
        elif op == "extra":
            v += 0.4
    return v * k


EFFECT = {c: worth(CARD[c][4]) + (0.25 if CARD[c][3] else 0) - (W["tile"] if c in RELICS else 0) for c in CARD}
DUTY = {k: (worth(v[1]), worth(v[2])) for k, v in CREW.items()}


def value(g, pid) -> float:
    s = g.seats[pid]
    left = DAYS - g.day  # whole days still to come
    last = left == 0
    v = float(g.score(pid)["total"])
    late = W["late"] if last else 1.0
    v += sum(W[k] * n - (0.05 * n * n if n > 3 else 0) for k, n in s.stock.items()) * late
    # cards in hand: some will pay for journeys, the rest will be played
    idle = 0 if s.passed else s.scouts.count(None)
    go = sorted((TRAVEL.get(CARD[c][2], 0.75) - max(0.0, EFFECT[c] * 0.85) for c in s.hand), reverse=True)
    v += sum(max(0.12, EFFECT[c] * 0.85) for c in s.hand) * (late if not s.passed else 0.5 if not last else 0)
    v += sum(max(0, x) for x in go[:int(1.6 * idle)])
    v += idle * W["scout"]
    # the deck: chills get in the way of everything still to come
    if left:
        deck = s.deck + s.table + s.hand
        v += left * W["deck"] * (sum(max(0.2, EFFECT[c]) + 0.35 * (len(CARD[c][2]) + (CARD[c][2] != "f")) for c in deck if c != "chill")
                                 - W["chill"] * 2.2 * deck.count("chill")) * min(1.0, 7.5 / max(1, len(deck)))
    for who, old, ready in s.crew:
        v += DUTY[who][old] * (W["crew"] * left + (0.9 if ready and not s.passed else 0)) + 0.5
    v += sum(0.75 * worth(WARDENS[w][3]) for w, used in s.wardens if not used) * (late if not (last and s.passed) else 0)
    if s.masks and len(s.hooks) < len(WALL):
        v += 0.3 * min(s.masks, len(WALL) - len(s.hooks)) * (not s.passed)
    # a warden watching one of your scouts is a chill to come, but also points within reach
    for d in s.scouts:
        if d in SPOTS and g.spots[d]["warden"]:
            w = g.spots[d]["warden"]
            v -= W["guard"] + 0.25 * left
            if not s.passed and w != "?":
                v += 0.6 if s.has(WARDENS[w][1]) else 0.2
    # further down the stair is closer to everything below it
    a, b = step(g.stair, s.lamp), step(g.stair, s.log)
    v += W["study"] * (a + b) * (1 if left else 0) + (0.7 if a > b else 0) * (left > 0)
    if s.passed and not last:
        v += W["done"]
    return v


# ------------------------------------------------------------------ trying things out
def do(g, pid, move) -> None:
    getattr(g, move[0])(pid, *move[1:])


def _try(g, pid, moves, depth=2):
    """Play moves on a copy, answering whatever comes up. (value, position), or None if they weren't legal."""
    t = g.copy()
    bonus = 0.0
    turn = g.round
    try:
        for m in moves:
            if t.todo and m[0] not in ("skip", "choose") and t.todo[0][0] != m[0]:
                _answer_all(t, pid, depth)
            do(t, pid, m)
            if m[0] == "trek" and t.last["kind"] == "find":
                bonus += W["gorge" if m[1] in GORGE else "ledge"]
        if t.round == turn:
            bonus += _answer_all(t, pid, depth)
    except CairnError:
        return None
    return value(t, pid) + bonus, t


def _answer_all(t, pid, depth) -> float:
    bonus = 0.0
    turn = t.round
    for _ in range(24):
        if not t.todo or t.round != turn or t.phase == "over":
            break
        m = answer(t, pid, depth - 1)
        do(t, pid, m)
        if m[0] == "trek" and t.last["kind"] == "find":
            bonus += W["gorge" if m[1] in GORGE else "ledge"]
    return bonus


def options(g, pid) -> list[list]:
    """Every way to answer the step that's waiting."""
    s = g.seats[pid]
    l = g.legal_for(pid)
    st = l["step"]
    op = st[0]
    out: list[list] = []
    if op == "banish":
        seen = set()
        for where, cards in l["options"].items():
            for c in cards:
                if c not in seen:
                    seen.add(c)
                    out.append(["choose", c, "table" if c in l["options"].get("table", ()) else where])
    elif op == "trade":
        out.append(["choose", True])
    elif op == "either":
        out += [["choose", i] for i, ok in enumerate(l["options"]) if ok]
    elif op in ("again", "borrow"):
        out += [["choose", x] for x in l["options"]]
    elif op == "home":
        out += [["choose", i] for i, d in enumerate(s.scouts) if d]
    elif op == "ready":
        out += [["choose", i] for i, c in enumerate(s.crew) if not c[2]]
    elif op == "recruit":
        out += [["choose", i] for i, c in enumerate(g.offer) if c and c != "?"]
    elif op == "train":
        out += [["choose", i] for i, c in enumerate(s.crew) if not c[1]]
    elif op == "cycle":
        out += [["choose", c] for c in dict.fromkeys(s.hand)]
    else:
        out += targets(l)
    return out


def targets(l) -> list[list]:
    """Journeys, wardens, wares and steps that can be paid for as things stand."""
    return ([["trek", h] for h, r in l.get("trek", {}).items() if "pay" in r] + [["settle", h] for h, r in l.get("settle", {}).items() if r["ok"]]
            + [["buy", c] for c, r in l.get("buy", {}).items() if r["ok"]]
            + [["study", r["who"], r["to"]] for r in l.get("study", ()) if r["ok"]])


def answer(g, pid, depth=2) -> list:
    """The best answer to the step that's waiting."""
    ways = options(g, pid)
    if depth <= 0:  # far enough ahead: the first sensible thing will do
        st = g.todo[0]
        if st[0] == "banish":
            return next((m for m in ways if m[1] == "chill"), ["skip"])
        if st[0] == "cycle":
            return min(ways, key=lambda m: EFFECT[m[1]])
        return ways[0] if ways and st[0] in CHOICES else ["skip"]
    base = _try(g, pid, [["skip"]], depth - 1)
    best = (base[0] if base else -1e9, ["skip"])
    for m in ways:
        t = _try(g, pid, [m], depth - 1)
        if t and t[0] > best[0] + 1e-9:
            best = (t[0], m)
    return best[1]


# ------------------------------------------------------------------ choosing what to do
def _sources(g, pid, l) -> list[tuple[dict, list]]:
    """Quick ways to raise goods: ({goods}, move)."""
    s = g.seats[pid]
    out = []

    def add(steps, move):
        got: dict[str, int] = {}
        for x in steps:
            if x[0] == "gain":
                for k, n in x[1].items():
                    got[k] = got.get(k, 0) + n
        if got:
            out.append((got, move))
    for c, ok in l["play"].items():
        if ok is True and CARD[c][3]:
            for _ in range(s.hand.count(c)):
                add(CARD[c][4], ["play", c])
    for i in l["crew"]:
        add(CREW[s.crew[i][0]][2 if s.crew[i][1] else 1], ["use", i])
    for i in l["favours"]:
        add(WARDENS[s.wardens[i][0]][3], ["favour", i])
    for i in l["hooks"][:1] if s.masks else ():
        add(WALL[i], ["hang", i])
    return out


def _raise(g, pid, cost: dict, sources) -> list | None:
    """Quick moves that together cover a price, cheapest first; None if they can't."""
    s = g.seats[pid]
    need = {k: n - s.stock[k] for k, n in cost.items() if n > s.stock[k]}
    out: list = []
    pool = list(sources)
    while need:
        k = next(iter(need))
        i = next((i for i, (got, _) in enumerate(pool) if got.get(k)), None)
        if i is None or len(out) >= 4:
            return None
        got, move = pool.pop(i)
        out.append(move)
        for g_, n in got.items():
            if g_ in need:
                need[g_] -= n
                if need[g_] <= 0:
                    del need[g_]
    return out


def plans(g, pid, skill=2) -> list[list[list]]:
    """Things worth considering: each a short run of moves, the first of which is played now."""
    s = g.seats[pid]
    l = g.legal_for(pid)
    out = [[["play", c]] for c, ok in l["play"].items() if ok is True]
    out += [[["use", i]] for i in l["crew"]] + [[["favour", i]] for i in l["favours"]] + [[["hang", i]] for i in l["hooks"]]
    if not g.mains:
        return out
    out += [[m] for m in targets(l)]
    if skill:
        src = _sources(g, pid, l)
        short_of = ([(["buy", c], r["cost"]) for c, r in l["buy"].items() if not r["ok"]] + [(["settle", h], r["cost"]) for h, r in l["settle"].items() if not r["ok"]]
                    + [(["study", r["who"], r["to"]], r["cost"]) for r in l["study"] if not r["ok"]]
                    + [(["trek", h], {"league": r["find"]}) for h, r in l["trek"].items() if r.get("no") == "league"])
        for m, cost in short_of:
            first = _raise(g, pid, cost, src)
            if first:
                out.append([*first, m])
        # the ferryman and friends: a symbol for this turn, then somewhere to go with it
        for i in l["crew"]:
            who, old, _ = s.crew[i]
            c = next((x[1] for x in CREW[who][2 if old else 1] if x[0] == "credit"), None)
            if c and None in s.scouts:
                for h, r in l["trek"].items():
                    if r.get("no") != "league" and short(r["need"], c) != r["need"]:
                        out.append([["use", i], ["trek", h]])
    return out


def play(g, pid, skill) -> None:
    """One step for a robot."""
    if g.todo:
        do(g, pid, answer(g, pid, 2 if skill else 1))
        return
    plan = getattr(g, "plan", None)
    g.plan = None
    if plan and plan[0] == g.seq and plan[1] and g.current == pid:
        try:
            do(g, pid, plan[1][0])
            g.plan = (g.seq, plan[1][1:])
            return
        except CairnError:
            pass
    rng = g._dice()
    noise = NOISE[skill]
    here = value(g, pid)
    best, pick = -1e9, None
    for moves in plans(g, pid, skill):
        t = _try(g, pid, moves)
        if not t:
            continue
        v = t[0] - here + (rng.gauss(0, noise) if noise else 0)
        if v > best:
            best, pick = v, moves
    if g.acted:
        if pick and best > 0.05:
            _start(g, pid, pick)
        else:
            g.done(pid)
        return
    rest = g.copy()
    rest.seats[pid].passed = True
    stop = value(rest, pid) - here
    if pick and best > stop:
        _start(g, pid, pick)
    else:
        g.finish(pid)


def _start(g, pid, moves) -> None:
    do(g, pid, moves[0])
    g.plan = (g.seq, moves[1:]) if len(moves) > 1 else None


def stand_in(g, pid) -> None:
    """For somebody who stepped away: let their turns go by, and only play for them when everyone else is waiting."""
    if g.todo:
        play(g, pid, 1)
    elif g.acted:
        g.done(pid)
    elif not g.wait_a_turn(pid):
        play(g, pid, 1)


assert set(GOODS) <= set(W) and len(LAMP) == len(LOG)
assert set(EFFECT) >= set(CARDS) >= set(GEAR)
__all__ = ["answer", "play", "stand_in", "value"]
