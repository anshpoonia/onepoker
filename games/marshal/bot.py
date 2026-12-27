"""Robot marshals, and the careful stand-in that plays for people who are away.

A robot looks one attack ahead: what is this territory worth to me, how likely am I to
take it, and how exposed would I be afterwards? It only uses what a player in its seat
could see (never anyone else's cards or mission). One call makes one move, so people
can follow what's happening.
"""
from __future__ import annotations

from functools import lru_cache
from itertools import product

from .engine import CARD_KIND, MISSIONS, NEUTRAL, find_sets
from .world import CONTINENTS, IDS, MEMBERS, NEIGHBOURS, bonus, continent

CAP = 80  # exact up to here; bigger armies are scaled down first, which is close enough for a robot

# sure: how likely an attack must be to work; least: how good an idea it must be; noise: how muddled the
# judgement is; eye: how much continents matter; guard: the share of new armies kept for defence.
# (Making them any more cautious than this ends in stand-offs that never finish.)
SKILLS = {
    0: {"sure": 0.66, "least": 1.0, "noise": 1.4, "eye": 0.5, "guard": 0.15},
    1: {"sure": 0.63, "least": 0.7, "noise": 1.0, "eye": 0.8, "guard": 0.2},
    2: {"sure": 0.58, "least": 0.2, "noise": 0.08, "eye": 1.3, "guard": 0.25},
}


# ------------------------------------------------------------------ the odds

@lru_cache(None)
def _roll(x: int, y: int) -> tuple:
    """Chances of (attacker loses k) for one roll of x dice against y."""
    pairs = min(x, y)
    tally = [0] * (pairs + 1)
    for dice in product(range(1, 7), repeat=x + y):
        a, d = sorted(dice[:x], reverse=True), sorted(dice[x:], reverse=True)
        tally[sum(1 for p, q in zip(a, d) if p <= q)] += 1
    return tuple(t / 6 ** (x + y) for t in tally)


@lru_cache(None)
def _battle(a: int, d: int) -> tuple[float, float]:
    """(chance to win, armies left on average when winning, weighted by that chance)"""
    if d == 0:
        return 1.0, float(a)
    if a <= 1:
        return 0.0, 0.0
    x, y = min(3, a - 1), min(2, d)
    pairs = min(x, y)
    win = left = 0.0
    for k, p in enumerate(_roll(x, y)):
        w, m = _battle(a - k, d - (pairs - k))
        win += p * w
        left += p * m
    return win, left


def odds(a: int, d: int) -> float:
    """Chance that ``a`` armies take a territory held by ``d``, attacking to the end."""
    k = max(1.0, a / CAP, d / CAP)
    return _battle(max(1, round(a / k)), max(1, round(d / k)))[0]


def left_over(a: int, d: int) -> float:
    """How many are left on average when they do."""
    k = max(1.0, a / CAP, d / CAP)
    w, m = _battle(max(1, round(a / k)), max(1, round(d / k)))
    return m / w * k if w else 0.0


# ------------------------------------------------------------------ judging the map

class Eye:
    """How one robot sees the board this moment."""

    def __init__(self, g, pid, skill):
        self.g, self.pid, self.k = g, pid, SKILLS[skill]
        self.own = g.owner
        self.arm = g.armies
        self.mine = g.lands(pid)
        self.edge = [r for r in self.mine if g.enemies_near(r)]
        self.power = {p: g.strength(p) for p in g.active()}
        self.count = {p: len(g.lands(p)) for p in g.active()}
        self.want = self._wants()

    def _wants(self) -> dict[str, float]:
        """How much each continent appeals: what it pays, how much is ours, how easy it is to hold."""
        want = {}
        for c in CONTINENTS:
            lands = MEMBERS[c]
            ours = sum(1 for r in lands if self.own[r] == self.pid)
            against = sum(self.arm[r] for r in lands if self.own[r] != self.pid)
            gates = sum(1 for r in lands if any(continent(n) != c for n in NEIGHBOURS[r]))
            friendly = sum(self.arm[r] for r in lands if self.own[r] == self.pid)
            want[c] = bonus(c) / gates * (0.35 + ours / len(lands)) * (friendly + 3) / (friendly + against + 3)
        m = self.g.mission_of(self.pid) if self.g.goal == "missions" else None
        if m and m["id"] in MISSIONS and "hold" in MISSIONS[m["id"]]:
            for c in MISSIONS[m["id"]]["hold"]:
                if c != "*":
                    want[c] = want[c] * 1.5 + 0.7
        return want

    def threat(self, r) -> int:
        """The enemies that could fall on this territory."""
        return sum(max(0, self.arm[n] - 1) for n in NEIGHBOURS[r] if self.own[n] not in (self.pid, NEUTRAL, None))

    def worth(self, b) -> float:
        g, pid, them, c = self.g, self.pid, self.own[b], continent(b)
        lands = MEMBERS[c]
        missing = [r for r in lands if self.own[r] != pid]
        v = 1.0 + self.k["eye"] * self.want[c] * 1.2
        if missing == [b]:
            v += self.k["eye"] * (2 + bonus(c))
        if them in self.count:
            if all(self.own[r] == them for r in lands):
                v += self.k["eye"] * bonus(c) * 0.8
            if self.count[them] <= 4 and self.power[them] <= self.power[pid]:
                v += (2 + 1.5 * len(g.hands[them])) / self.count[them]
            if self.power[them] == max(self.power.values()):
                v += 0.5
        else:
            v -= 0.3
        if not g.conquered:
            v += 2.0  # the first one earns a card
        if g.goal == "capitals" and b in g.capitals.values() and g.capitals_shown:
            v += 5
        if g.goal == "missions":
            m = g.mission_of(pid)
            if m["id"] == "hunt" and them == m["target"]:
                v += 2.5
            elif m["id"] in ("empire", "garrison"):
                v += 0.5
        return v

    def attack_score(self, a, b, extra=0) -> tuple[float, float]:
        """(how good an idea, how likely to work) attacking b from a with ``extra`` more armies."""
        have, need = self.arm[a] + extra, self.arm[b]
        p = odds(have, need)
        after = left_over(have, need)
        near = [n for n in NEIGHBOURS[b] if self.own[n] not in (self.pid, NEUTRAL)]
        danger = max((self.arm[n] for n in near if n != a), default=0)
        risk = min(1.6, danger / (after + 1)) * 0.55
        home = 0.0
        if self.g.goal == "capitals" and self.g.capitals.get(self.pid) == a and self.threat(a) > 3:
            home = 1.0
        return p * self.worth(b) - (1 - p) * 1.8 - risk - home, p

    def attacks(self, extra=0):
        """Every sensible attack, best first: (score, chance, from, to)."""
        out = []
        for a in self.edge:
            if self.arm[a] + extra < 2:
                continue
            for b in self.g.enemies_near(a):
                s, p = self.attack_score(a, b, extra)
                if p >= self.k["sure"]:
                    out.append((s, p, a, b))
        out.sort(reverse=True)
        return out


# ------------------------------------------------------------------ one move

def act(g, rng) -> None:
    pid = g.on_clock()
    PHASES[g.phase](g, pid, g.bots.get(pid, 1), rng)


def stand_in(g, rng) -> None:
    """For someone who's away: put armies where they're needed, keep what they have, attack nobody."""
    pid = g.on_clock()
    if g.phase in ("attack", "fortify"):
        g.end_turn(pid)
    elif g.phase == "occupy":
        g.occupy_with(pid, _split(g, pid))
    elif g.phase == "reinforce" and not g.must_trade_now(pid) and g.deploy_left:
        _guard(g, pid, g.deploy_left)
    else:
        PHASES[g.phase](g, pid, 1, rng)


def _claim(g, pid, skill, rng) -> None:
    free = [r for r in IDS if g.owner[r] is None]
    k = SKILLS[skill]

    def score(r):
        c = continent(r)
        lands = MEMBERS[c]
        mine = sum(1 for x in lands if g.owner[x] == pid)
        rivals = max((sum(1 for x in lands if g.owner[x] == q) for q in g.order if q != pid), default=0)
        gates = sum(1 for x in lands if any(continent(n) != c for n in NEIGHBOURS[x]))
        s = k["eye"] * (bonus(c) / gates + 2.2 * mine / len(lands))
        s += 0.35 * sum(1 for n in NEIGHBOURS[r] if g.owner[n] == pid)
        if rivals and rivals >= len(lands) - 2:
            s += 1.5  # don't let anyone start with a whole continent
        return s + rng.random() * (0.2 + k["noise"])
    g.claim(pid, max(free, key=score))


def _needs(g, pid) -> list[tuple[float, str]]:
    eye = Eye(g, pid, g.bots.get(pid, 1))
    out = []
    for r in eye.edge or eye.mine:
        c = continent(r)
        held = all(g.owner[x] == pid for x in MEMBERS[c])
        gap = eye.threat(r) * (1.0 if held else 0.6) + 1 - g.armies[r]
        out.append((gap + eye.want[c] * 3 + (4 if held else 0) + (6 if g.capitals.get(pid) == r else 0), r))
    return sorted(out, reverse=True)


def _place(g, pid, skill, rng) -> None:
    k = SKILLS[skill]
    n, extra = g.step_size(pid), g.neutral_step()
    needs = _needs(g, pid)
    r = max(needs, key=lambda t: t[0] - 1.1 * max(0, g.armies[t[1]] - 4) + rng.random() * (1 + 3 * k["noise"]))[1]
    neutral = None
    if extra:
        # build up the neutral army where it bothers the other player, not us
        other = next(p for p in g.order if p != pid)
        spots = g.lands(NEUTRAL)
        best = max(spots, key=lambda s: sum((g.owner[x] == other) - 1.3 * (g.owner[x] == pid) for x in NEIGHBOURS[s])
                   - 0.4 * g.armies[s] + rng.random())
        neutral = {best: extra}
    g.place(pid, {r: n}, neutral)


def _capital(g, pid, skill, rng) -> None:
    eye = Eye(g, pid, skill)
    g.pick_capital(pid, max(eye.mine, key=lambda r: (g.armies[r] - 0.8 * eye.threat(r) - 1.5 * len(g.enemies_near(r)), rng.random())))


def _reinforce(g, pid, skill, rng) -> None:
    sets = find_sets(g.hands[pid])
    if sets and (g.must_trade_now(pid) or (skill > 0 and not g.must_trade)):
        # prefer sets that show our own land, and hold on to wild cards
        def value(s):
            return g.set_value(s) + (2 if any(c in g.owner and g.owner[c] == pid for c in s) else 0) - 1.5 * sum(c not in CARD_KIND for c in s)
        g.trade(pid, list(max(sets, key=value)))
        return
    n = g.deploy_left
    eye = Eye(g, pid, skill)
    guard = 0
    if skill and any(continent(r) in g.holds(pid) for r in eye.edge):
        guard = int(n * eye.k["guard"])
    if guard:
        r = _needs(g, pid)[0][1]
        if g.armies[r] < eye.threat(r) * 1.1:
            g.deploy(pid, {r: guard})
            return
    plans = eye.attacks(extra=n)
    if plans:
        best = max(plans, key=lambda t: t[0] + rng.random() * eye.k["noise"])
        g.deploy(pid, {best[2]: n})
    else:
        _guard(g, pid, n)


def _guard(g, pid, n) -> None:
    """Spread armies over the borders that need them most."""
    arm = dict(g.armies)
    eye = Eye(g, pid, 1)
    spots = eye.edge or eye.mine
    puts: dict[str, int] = {}
    pay = {r: 1 + eye.want[continent(r)] + 2 * (g.capitals.get(pid) == r) for r in spots}
    danger = {r: eye.threat(r) for r in spots}
    for _ in range(n):
        r = max(spots, key=lambda r: pay[r] * (danger[r] + 1) / (arm[r] + 1))
        arm[r] += 1
        puts[r] = puts.get(r, 0) + 1
    g.deploy(pid, puts)


def _attack(g, pid, skill, rng) -> None:
    eye = Eye(g, pid, skill)
    plans = [(s + rng.random() * eye.k["noise"] * 0.5, p, a, b) for s, p, a, b in eye.attacks()]
    plans = [t for t in plans if t[0] > eye.k["least"]]
    if not plans:
        g.stop_attacking(pid)
        return
    _, p, a, b = max(plans)
    keep = 1
    if p < 0.9 and g.armies[a] > 5:  # give up a losing battle before the army is gone
        keep = 3
    g.blitz(pid, a, b, keep, rng)


def _split(g, pid) -> int:
    """How many to march into the territory just taken."""
    o = g.occupy
    eye = Eye(g, pid, 1)
    back, front = eye.threat(o["from"]), eye.threat(o["to"])
    if not g.enemies_near(o["from"]):
        return o["max"]
    if not g.enemies_near(o["to"]):
        return o["min"]
    total = g.armies[o["from"]] + o["min"]
    want = round(total * (front + 1) / (front + back + 2))
    return max(o["min"], min(o["max"], want))


def _occupy(g, pid, skill, rng) -> None:
    o = g.occupy
    if skill:  # keep the spearhead together if it still has somewhere to go
        ahead = [n for n in g.enemies_near(o["to"]) if odds(o["max"], g.armies[n]) > 0.7]
        held = continent(o["from"]) in g.holds(pid) and g.enemies_near(o["from"])
        if ahead and not held:
            stay = 1 if skill == 2 or not g.enemies_near(o["from"]) else min(2, g.armies[o["from"]])
            g.occupy_with(pid, max(o["min"], min(o["max"], g.armies[o["from"]] + o["min"] - stay)))
            return
    g.occupy_with(pid, _split(g, pid))


def _distance(g, pid) -> dict[str, int]:
    """Steps from each of our territories to the nearest border."""
    far = {r: 0 for r in g.lands(pid) if g.enemies_near(r)}
    todo = list(far)
    for r in todo:
        for n in NEIGHBOURS[r]:
            if n not in far and g.owner[n] == pid:
                far[n] = far[r] + 1
                todo.append(n)
    return far


def _fortify(g, pid, skill, rng) -> None:
    far = _distance(g, pid)
    eye = Eye(g, pid, skill)
    best = (0.9, None, None, 0)
    for a in eye.mine:
        spare = g.armies[a] - 1
        if spare < 1 or g.capitals.get(pid) == a:
            continue
        for b in g.fortify_targets(a):
            if far.get(a, 9) > 0:  # deep behind the lines: march everyone towards a border
                gain = spare * (1 if far.get(b, 9) < far.get(a, 9) else 0) * (1.0 + 0.05 * eye.threat(b)) - 0.3 * far.get(b, 9)
                n = spare
            else:
                n = spare - max(0, eye.threat(a) - 1)
                gain = n * 0.5 if n > 1 and eye.threat(b) > g.armies[b] and far.get(b, 9) == 0 else 0
            if gain > best[0]:
                best = (gain, a, b, n)
    if best[1] is None or (skill == 0 and rng.random() < 0.5):
        g.end_turn(pid)
    else:
        g.fortify(pid, best[1], best[2], best[3])


def _defend(g, pid, skill, rng) -> None:
    g.defend(pid, min(2, g.armies[g.defence["to"]]), rng)


PHASES = {"claim": _claim, "place": _place, "capital": _capital, "reinforce": _reinforce, "attack": _attack,
          "occupy": _occupy, "fortify": _fortify, "defend": _defend}
