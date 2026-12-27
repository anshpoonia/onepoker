"""Robots for Soot.

A robot looks at everything it could do next, tries the likeliest ones out on a copy of the
game, and keeps the one that leaves its house best placed, looking one action further ahead
when it still has one. The copy has a blank deck and blank hands for everybody else, so a
robot knows no more than a player in its seat. Skill changes how carefully it chooses.
"""
from __future__ import annotations

import random

from .engine import Game, SootError
from .rules import LOAN_COST, RAIL_PAIR, SPACES, TILES, WORST, income
from .world import ANY_TOWN, ANY_WORKS, MARKETS, PLACES, PLOTS, PLOTS_AT, ROUNDS, TOWNS, TRADES, WAYS, WAYS_AT, town_of

NOISE = (3.2, 1.0, 0.0)  # how far a robot's judgement wanders, by skill
TRIES = (6, 9, 13)  # how many moves it tries out properly
DEEP = (0, 2, 5)  # how many of those it follows with a second one
W = {"tight": 0.197, "easy": 0.28, "flush": 0.115, "later": 0.191, "again": 0.552, "coal": 0.713, "iron": 0.516, "beer": 0.51, "spare": 0.3, "ready": 0.648,
     "dry": 0.55, "far": 0.216, "never": 0.056, "link": 0.55, "spread": 0.575, "mat": 0.174, "card": 0.21}
SOON = 3  # rounds of income that count as money to spend
SEED = random.Random(7)


def future(g: Game) -> int:
    """How many more times money comes in before the end."""
    n = ROUNDS[len(g.order)]
    return (n - g.round_no) + (n if g.era == "canal" else 0)


def purse(money: float, inc: int, turns: int) -> float:
    """What money in hand and money coming in are worth together, in points. The first few pounds matter most."""
    if not turns:
        return money * 0.001 + inc * 0.002
    near = min(turns, SOON)
    have = money + inc * near
    v = have * 1.2 if have < 0 else min(have, 20) * W["tight"] + max(0.0, min(have, 50) - 20) * W["easy"] + max(0.0, have - 50) * W["flush"]
    far = turns - near
    return v * min(1.0, (turns + 1) / 5) + inc * W["later"] * (far - 0.5 * min(far, 4))


def pound(money: float, inc: int, turns: int) -> float:
    """What one more pound is worth."""
    return (purse(money + 6, inc, turns) - purse(money - 6, inc, turns)) / 12


def card_worth(g: Game, pid, card: str, net) -> float:
    """How much a card would be missed."""
    if card in (ANY_TOWN, ANY_WORKS):
        return 3.0
    if card == "?":
        return 0.5
    if card in TOWNS:
        free = sum(1 for at in PLOTS_AT[card] if at not in g.board)
        inside = net is not None and card in net
        return (0.35 + 0.22 * min(free, 3) + (0.0 if inside else 0.35)) if free else 0.1
    s = g.seats[pid]
    best = 0.0
    for w in card:
        k = s.next_level(w)
        if k is not None and (TILES[w][k]["era"] in ("", "c" if g.era == "canal" else "r")):
            best = max(best, {"c": 0.85, "i": 1.2, "b": 1.35, "m": 1.25, "t": 1.2, "g": 1.1}[w])
    return best or 0.25


def groups(g: Game) -> dict[str, int]:
    """Which places are joined up: the same number means there's a way between them."""
    if "tag" not in g._far:
        tag: dict = {}
        for i, p in enumerate(PLACES):
            if p not in tag:
                tag.update(dict.fromkeys(g.reach([p]), i))
        g._far["tag"] = tag
    return g._far["tag"]


def value(g: Game, pid) -> float:
    """How good things look for this house, in points at the end of the game."""
    s = g.seats[pid]
    links, works = g.age_points(pid)
    if g.phase == "over":
        return s.points + s.income * 0.01 + s.money * 0.0001
    turns = future(g)
    canal = g.era == "canal"
    income_now = s.income
    base = purse(s.money, income_now, turns)
    inc = purse(s.money, income_now + 1, turns) - base  # what £1 more a round is worth
    step = 0.5 if s.space < 30 else 0.33 if s.space < 60 else 0.25  # of a pound, for each space the marker moves
    v = float(s.points + links + works) + base + inc * step * 0.7 * (s.space - min(k for k in range(max(0, s.space - 4), s.space + 1) if income(k) == income_now))
    left = g.left + 2 * (g.rounds - g.round_no)  # actions still to come in this age
    if g.order.index(pid) < g.turn:
        left -= g.left
    tag = groups(g)
    markets = {tag[m] for m in MARKETS}
    buyers: dict = {}
    for m, row in g.stalls.items():
        for want, beer in row:
            if want:
                buyers.setdefault(tag[m], []).append((want, beer))
    mine = 0
    others: dict = {}
    for at, x in g.board.items():
        if x[1] == "b" and x[3]:
            if x[0] == pid:
                mine += x[3]
            else:
                t = tag[town_of(at)]
                others[t] = others.get(t, 0) + x[3]
    thirst = 0.6 if canal or left < 2 else 1.3
    casks = []
    for at, x in g.board.items():
        who, w, level, held, done = x
        t = TILES[w][level]
        if who != pid:
            continue
        again = t["points"] * W["again"] if canal and level else 0.0
        if done:
            v += again
            continue
        where = tag[town_of(at)]
        full = t["points"] + again + t["income"] * step * inc + 0.8 * t["link"]
        if w in TRADES:
            wants = [beer for want, beer in buyers.get(where, ()) if want in ("*", w)]
            need = t["beer"]
            thirst += need
            if left < 1 and not (canal and level):
                p = 0.0
            elif wants:
                have = mine + others.get(where, 0) + any(wants)
                p = W["ready"] if have >= need else W["dry"]
            else:
                p = W["far"] if s.links and left > 1 else W["never"]
            if canal and not level and left < 2:
                p *= 0.6
        elif w == "b":
            casks.append((held, full))
            continue
        else:
            size = t["holds"]
            k = W["coal"] if w == "c" else W["iron"]
            if w == "c" and where not in markets:
                k -= 0.1
            p = k + (0.97 - k) * (1 - held / size) ** 0.8
        if left <= 2 and w not in TRADES and not (canal and level):
            p *= 0.7 + 0.15 * left
        v += p * full
    for held, full in sorted(casks, key=lambda c: -c[1]):  # beer is only worth brewing if somebody's going to drink it
        p = W["beer"] if thirst >= held else W["spare"] + (W["beer"] - W["spare"]) * max(0.0, thirst) / held
        thirst -= held
        v += (p if left > 1 or canal else p * 0.4) * full
    # links grow into something as the towns beside them fill up
    if left > 1:
        for w, who in g.links.items():
            if who == pid:
                for p in WAYS[w][0]:
                    if p not in MARKETS:
                        for at in PLOTS_AT[p]:
                            x = g.board.get(at)
                            v += W["link"] * TILES[x[1]][x[2]]["link"] * 0.8 if x and not x[4] else 0.0 if x else W["link"] * 0.55
        reach = {p for w, who in g.links.items() if who == pid for p in WAYS[w][0]} | {town_of(at) for at, x in g.board.items() if x[0] == pid}
        v += W["spread"] * min(6, len(reach))
    # better works to come
    ahead = min(1.0, (turns + 1) / 8)
    for w, row in s.mat.items():
        k = next((i for i, n in enumerate(row) if n), None)
        if k is not None:
            t = TILES[w][k]
            good = t["points"] if not (t["era"] == "c" and not canal) else -2
            v += W["mat"] * good * ahead * (1.3 if w in TRADES else 0.8)
    if s.hand:
        v += W["card"] * sum(3.0 if c[0] == "*" else 0.9 if c not in TOWNS else 0.7 for c in s.hand if c != "?")
    return v


# ------------------------------------------------------------------ what could be done
def _cards(g: Game, pid, net) -> dict[str, float]:
    return {c: card_worth(g, pid, c, net) + (0.25 if g.seats[pid].hand.count(c) == 1 else 0) for c in dict.fromkeys(g.seats[pid].hand)}


def moves(g: Game, pid) -> list[tuple[float, tuple]]:
    """Everything worth a thought, with a first guess at how good it is."""
    s = g.seats[pid]
    net = g.network(pid)
    out: list[tuple[float, tuple]] = []
    worth = _cards(g, pid, net)
    spare = min(worth, key=worth.get) if worth else None
    turns = future(g)
    now = pound(s.money, s.income, turns)
    inc = purse(s.money, s.income + 1, turns) - purse(s.money, s.income, turns)
    canal = g.era == "canal"
    if g.left or g.selling:
        for at, o in g.options_sell(pid).items():
            x = g.board[at]
            t = TILES[x[1]][x[2]]
            for stall, beer in o["to"].items():
                if o["have"] + beer >= o["need"]:
                    bonus = {"develop": 1.5, "money": 6 * now, "income": inc, "points": 4}[MARKETS[stall.split(":")[0]][5][0]] if beer and o["need"] else 0
                    out.append((12 + t["points"] * 1.5 + bonus, ("sell", spare or "", at, stall)))
    if not g.left or spare is None:
        return out
    tag = groups(g)
    markets = {tag[m] for m in MARKETS}
    buyers = {(tag[m], want) for m, row in g.stalls.items() for want, _ in row if want}
    for w, row in g.options_build(pid, net).items():
        level = s.next_level(w)
        if level is None:
            continue
        t = TILES[w][level]
        for at, o in row.items():
            if isinstance(o, str) or o[0] > s.money:
                continue
            card = min(o[1], key=worth.get)
            here = tag[town_of(at)]
            guess = t["points"] * (1.8 if canal and level else 1.0) * 0.6 + t["income"] * 0.45 * inc - o[0] * now - worth[card]
            if w in TRADES:
                guess += 3 if (here, w) in buyers or (here, "*") in buyers else -1
            elif w == "c":
                guess += 1.5 + 0.25 * (SPACES["coal"] - g.coal) if here in markets else 0.0
            elif w == "i":
                guess += 2.5 + 0.35 * (SPACES["iron"] - g.iron)
            else:
                held = sum(x[3] for x in g.board.values() if x[0] == pid and x[1] == "b")
                dry = sum(TILES[x[1]][x[2]]["beer"] for x in g.board.values() if x[0] == pid and x[1] in TRADES and not x[4])
                guess += 4 if dry >= held else 0.5 if held < 2 else -3
            guess += sum(1.2 * t["link"] for k in WAYS_AT[town_of(at)] if g.links.get(k) == pid)
            if len(PLOTS[at]) > 1:
                guess -= 0.2
            if at in g.board:
                guess -= 2.5
            out.append((guess, ("build", card, w, at)))
    one, _ = g.options_link(pid, net, pairs=False)

    def end_worth(k):
        v = 0.0
        for p in WAYS[k][0]:
            v += g.worth_at(p) + (0.0 if p in MARKETS else sum(0.45 if at not in g.board else 0.9 if not g.board[at][4] else 0 for at in PLOTS_AT[p]))
            v += 0.8 if net is not None and p not in net else 0
        joined = {tag[p] for p in WAYS[k][0]}
        if len(joined) > 1:  # does it bring a buyer to something that's waiting?
            for at, x in g.board.items():
                if x[0] == pid and x[1] in TRADES and not x[4] and tag[town_of(at)] in joined:
                    here = tag[town_of(at)]
                    if not ((here, x[1]) in buyers or (here, "*") in buyers) and any((j, x[1]) in buyers or (j, "*") in buyers for j in joined):
                        v += 5
        return v
    ends = {k: end_worth(k) for k in one}
    for k, cost in one.items():
        if cost != "coal" and cost <= s.money:
            out.append((ends[k] * 0.8 - cost * now - worth[spare] - 0.5, ("link", spare, [k])))
    if g.era == "rail" and s.links > 1 and s.money >= RAIL_PAIR:
        seen = set()
        firsts = sorted((k for k, cost in one.items() if cost != "coal"), key=lambda k: -ends[k])[:4]
        for a in firsts:
            more = [b for b in g.open_ways() if b != a and not g.link_ok(pid, b, net, [a])]
            for b in more:
                if b not in ends:
                    ends[b] = end_worth(b)
            for b in sorted(more, key=lambda k: -ends[k])[:4]:
                if frozenset((a, b)) in seen:
                    continue
                seen.add(frozenset((a, b)))
                try:
                    cost = g.link_bill(pid, [a, b])["pay"]
                except SootError:
                    continue
                if cost <= s.money:
                    out.append(((ends[a] + ends[b]) * 0.8 - cost * now - worth[spare] - 1.5, ("link", spare, [a, b])))
    can = g.developable(s)
    if can and turns > 1:
        gain = {}
        for w in can:
            k = s.next_level(w)
            rest = [i for i, n in enumerate(s.mat[w]) if n]
            more = TILES[w][rest[1]] if s.mat[w][k] == 1 and len(rest) > 1 else TILES[w][k]
            stuck = 2.5 if TILES[w][k]["era"] == "c" and not canal else 0
            gain[w] = 0.3 * (more["points"] - TILES[w][k]["points"]) + stuck + (0.4 if w in TRADES else 0)
        best = sorted(can, key=lambda w: -gain[w])
        for w in best[:3]:
            out.append((gain[w] - 1.2, ("develop", spare, [w])))
            for w2 in best[:3]:
                if w2 >= w and w2 in g.developable(s, [w]):
                    out.append((gain[w] + (gain[w2] if w2 != w else gain[w] + 0.4) - 1.6, ("develop", spare, [w, w2])))
    if s.income - LOAN_COST >= WORST and turns > 2 and s.money < 45:
        out.append((purse(s.money + 30, s.income - LOAN_COST, turns) - purse(s.money, s.income, turns), ("loan", spare)))
    if len(s.hand) >= 3 and ANY_TOWN not in s.hand and ANY_WORKS not in s.hand and g.round_no < g.rounds:
        order = sorted(range(len(s.hand)), key=lambda i: worth[s.hand[i]])
        lost = [s.hand[i] for i in order[:3]]
        out.append((2.2 - sum(worth[c] for c in lost), ("scout", lost)))
    out.append((-2.0, ("rest", spare)))
    return out


def do(g: Game, pid, move) -> None:
    getattr(g, move[0])(pid, *move[1:])


def _after(g: Game, pid, move) -> Game | None:
    t = g.copy()
    try:
        do(t, pid, move)
        while t.todo and t.phase != "over":
            t.favour(pid, favourite(t, pid))
    except SootError:
        return None
    return t


def favourite(g: Game, pid) -> str | None:
    """Which works to develop when it's free."""
    s = g.seats[pid]
    best, top = None, 0.0
    for w in g.developable(s):
        k = s.next_level(w)
        rest = [i for i, n in enumerate(s.mat[w]) if n]
        gain = (TILES[w][rest[1]]["points"] - TILES[w][k]["points"] if len(rest) > 1 else -3) * (1 if s.mat[w][k] == 1 else 0.4)
        gain += 4 if TILES[w][k]["era"] == "c" and g.era == "rail" else 0
        if gain > top:
            best, top = w, gain
    return best


def choose(g: Game, pid, skill: int = 1, rng=SEED) -> tuple:
    """The robot's next move: (command, arguments...)."""
    if g.debts:
        what = g.sellable(pid)
        owed = g.owes(pid) - g.seats[pid].money
        return ("liquidate", min(what, key=lambda at: (what[at] < owed, TILES[g.board[at][1]][g.board[at][2]]["points"] * (1 + g.board[at][4]), what[at])))
    if g.todo:
        return ("favour", favourite(g, pid))
    options = moves(g, pid)
    if not g.left and not options:
        return ("done",)
    options.sort(key=lambda x: -x[0])
    kinds: dict = {}
    picked = []
    for guess, m in options:  # the likeliest few, but never all of one kind
        n = kinds.get(m[0], 0)
        if len(picked) < TRIES[skill] and n < TRIES[skill] * 0.6 or n == 0:
            kinds[m[0]] = n + 1
            picked.append(m)
    noise = NOISE[skill]
    base = value(g, pid)
    tried = []
    for m in picked:
        t = _after(g, pid, m)
        if t is not None:
            tried.append((value(t, pid) + (rng.gauss(0, noise) if noise else 0), m, t))
    if not tried:
        return ("done",) if not g.left else ("rest", g.seats[pid].hand[0])
    tried.sort(key=lambda x: -x[0])
    if g.left > 1:
        best = None
        for k, (v, m, t) in enumerate(tried):
            if k < DEEP[skill] and t.left:
                more = sorted(moves(t, pid), key=lambda x: -x[0])[:5]
                for _, m2 in more:
                    t2 = _after(t, pid, m2)
                    if t2 is not None:
                        v = max(v, value(t2, pid))
            if best is None or v > best[0]:
                best = (v, m)
            if k >= DEEP[skill]:
                break
        return best[1]
    if not g.left and tried[0][0] <= base:  # nothing more worth selling
        return ("done",)
    return tried[0][1]


def play(g: Game, pid, skill: int = 1) -> None:
    """Make one move."""
    try:
        do(g, pid, choose(g, pid, skill))
    except SootError:
        stand_in(g, pid)


def stand_in(g: Game, pid) -> None:
    """For somebody whose time ran out: finish what's begun, and let the rest go by."""
    if g.debts:
        do(g, pid, choose(g, pid, 1))
    elif g.todo:
        g.favour(pid, favourite(g, pid))
    elif g.left:
        g.rest(pid, g.seats[pid].hand[g.spare_first(pid)[0]])
    else:
        g.done(pid)
