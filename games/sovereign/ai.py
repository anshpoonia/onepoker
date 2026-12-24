"""Computer-led Houses.

An AI sees exactly what a player sees: the sky (and so every future
conjunction), the flags, fleets and command charges on the table. It never
looks at anyone's plan or secret ambition, and a Nocturne rival's fleets are
as hidden from it as from you.

It values every world by the conjunctions that world will be part of, builds
the best version of each command it can afford, and locks in the best pair.
"""
from __future__ import annotations

from itertools import combinations

from . import sky
from .rules import (COMMANDS, DOUBLE_AT, FINAL_MULT, FORGE_EXTRA, LENGTHS, MANDATE_POINTS, ORBITS, RESOURCES,
                    STRUCTURES, TURN_COST, tri)

HORIZON = {0: 2, 1: 5, 2: 10}  # how many rounds of future sky each level plans for
FADE = 0.8  # how much a conjunction one round further away counts
NOISE = {0: 1.6, 1: 0.5, 2: 0.2}
IDEAS = {1: 5, 2: 9}  # how many plans to rehearse
SAMPLES = {1: 1, 2: 2}  # …against how many guesses at what the rivals will do
SPITE = {0: 0.1, 1: 0.35, 2: 0.45}  # how much spoiling the leader is worth


class _Mind:
    def __init__(self, g, seat: int, rng=None, public: bool = False):
        self.g, self.seat, self.rng = g, seat, rng
        self.h = g.houses[seat]
        self.level = self.h["level"]
        self.left = g.rounds - g.round_no  # rounds after this one
        self.links = g.links_for(seat)
        self.mine = g.held(seat)
        self.charge = self.h["charge"]
        rivals = [h for h in g.houses if h["seat"] != seat]
        top = max(h["radiance"] for h in rivals)
        self.spite = {h["seat"]: SPITE[self.level] * (1.4 if h["radiance"] == top else 0.6) for h in rivals}
        # when guessing at a rival, its secret ambition stays secret
        self.wants = set(g.mandates) | (set() if public else {self.h["ambition"]})
        self.future = []  # (weight, lines) for each coming round
        for k in range(1, min(HORIZON[self.level], self.left + 1) + 1):
            t = g.round_no + k - 1
            w = FADE ** (k - 1) * (FINAL_MULT if t == g.rounds else 1)
            self.future.append((w, g.sky_lines(g.turned, sky.burned_by(g.rounds, t - 1), k)))
        self.at: dict[int, list] = {}
        for w, lines in self.future:
            for line in lines:
                for wid in line:
                    self.at.setdefault(wid, []).append((w, line))
        self.reach = {h["seat"]: g.links_for(h["seat"]) for h in rivals}
        self.danger = {w["id"]: self._threat(w) for w in self.mine}

    # -------------------------------------------------------- reading the table

    def life(self, w) -> int:
        """Rounds a world will still be worth holding (counting this one)."""
        burns = [r for i, r in enumerate(LENGTHS[self.g.rounds]) if i == w["orbit"]]
        return min([self.g.rounds] + burns) - self.g.round_no + 1

    def _threat(self, w) -> int:
        """The biggest fleet a single rival could land here this round."""
        worst = 0
        for h in self.g.houses:
            if h["seat"] == self.seat:
                continue
            near = sorted((self.g.worlds[v]["ships"] for v in self.reach[h["seat"]][w["id"]]
                           if self.g.worlds[v]["owner"] == h["seat"]), reverse=True)
            worst = max(worst, sum(near[:self.g.sail_reach(h["seat"])]))
        return worst

    def gain(self, w) -> float:
        """What taking (or keeping) this world is worth in radiance."""
        g, v = self.g, 0.0
        extra = 1 + (w["structure"] == "lens")
        for weight, line in self.at.get(w["id"], ()):
            mine = g.strength(self.seat, line)
            base = mine - (extra if w["owner"] == self.seat else 0)
            v += weight * (tri(base + extra) - tri(base))
            if w["owner"] not in (None, self.seat):
                theirs = g.strength(w["owner"], line)
                v += weight * self.spite[w["owner"]] * (tri(theirs) - tri(theirs - extra))
        life = self.life(w)
        v += 0.16 * min(life, 6) * (1.6 if w["kind"] == "throne" else 1) + (0.25 * life if w["structure"] == "siphon" else 0)
        if "hermit" in self.wants and w["orbit"] == ORBITS - 1:
            v += 0.8
        if "warlord" in self.wants and w["owner"] not in (None, self.seat):
            v += 0.8
        if self.h["house"] == "korrin" and w["owner"] not in (None, self.seat):
            v += 2.5
        if self.h["house"] == "cinder" and w["orbit"] == g.burned and w["owner"] != self.seat:
            v += 3 if life <= 2 else 1.5
        if "ashen" in self.wants and w["orbit"] == g.burned and life <= 2:
            v += 1
        return v

    # -------------------------------------------------------- the five commands

    def harvest(self, have):
        g, seat = self.g, self.seat
        need = {r: 1.0 + max(0, 3 - have[r]) * 0.25 - max(0, have[r] - 5) * 0.12 for r in RESOURCES}
        rows = []
        for w in self.mine:
            r, n = g.yield_of(seat, w)
            rows.append((n * max(0.1, need[r]), w["id"]))
        rows.sort(reverse=True)
        rows = rows[:g.harvest_reach(seat)]
        worth = 0.5 if self.left >= 2 else 0.22 if self.left == 1 else 0.05
        if "magnate" in self.wants:
            worth += 0.12
        return sum(v for v, _ in rows) * worth, {"c": "harvest", "worlds": [w for _, w in rows]}

    def sail(self, have, caution: float = 1.0):
        g, options = self.g, []
        spare = {w["id"]: w["ships"] for w in self.mine}
        for w in self.mine:
            for b in self.links[w["id"]]:
                t = g.worlds[b]
                if t["owner"] == self.seat:
                    short = self.danger[b] - t["ships"] - g.guard(t)
                    if short >= 0 and self.gain(t) > 1.5:
                        options.append((0.45 * self.gain(t), w["id"], b, short + 1, 0.0))
                    continue
                value = self.gain(t)
                if t["owner"] is None:
                    crowd = max((sum(1 for v in self.reach[s][b] if g.worlds[v]["owner"] == s and g.worlds[v]["ships"])
                                 for s in self.reach), default=0)
                    options.append((value * (0.95 if not crowd else 0.75), w["id"], b, 1, 0.0))
                    if crowd:
                        options.append((value * 0.95, w["id"], b, 2, 0.15))
                else:
                    foe = g.houses[t["owner"]]
                    wall = t["ships"] + g.guard(t) - (1 if self.h["house"] == "korrin" else 0)
                    fresh = min(foe["charge"]["forge"] + FORGE_EXTRA, foe["stock"]["ore"])
                    options.append((value * (0.62 if fresh else 0.85), w["id"], b, wall + 1, 0.3 * wall))
                    if fresh:
                        options.append((value * 0.8, w["id"], b, wall + 2, 0.3 * wall + 0.2))
        moves, total, used = [], 0.0, {}
        taken = set()
        while len(moves) < g.sail_reach(self.seat):
            best = None
            for value, a, b, n, cost in options:
                if b in taken or n > spare[a] or n < 1:
                    continue
                src = g.worlds[a]
                stay = spare[a] - n + g.guard(src)
                risk = 0.5 * caution * self.gain(src) if self.danger[a] > stay and self.danger[a] <= spare[a] + g.guard(src) else 0
                net = value - cost - risk
                if net > 0.25 + 0.7 * (caution - 1) and (best is None or net > best[0]):
                    best = (net, a, b, n)
            if not best:
                break
            net, a, b, n = best
            # with nothing threatening home, send everyone
            if self.danger[a] == 0 and self.g.worlds[b]["owner"] is not None:
                n = spare[a]
            spare[a] -= n
            taken.add(b)
            moves.append([a, b, n])
            total += net
        return (total, {"c": "sail", "moves": moves}) if moves else None

    def forge(self, have):
        n = min(self.charge["forge"] + FORGE_EXTRA, have["ore"])
        if n < 1 or not self.mine:
            return None
        fleet = sum(w["ships"] for w in self.mine)
        each = 0.85 if fleet < len(self.mine) + 2 else 0.6
        if self.left == 0:
            each = 0.1
        if "admiral" in self.wants:
            each += 0.25
        rows, value = {}, 0.0
        for _ in range(n):
            best = None
            for w in self.mine:
                hold = w["ships"] + rows.get(w["id"], 0) + self.g.guard(w)
                urgent = 0.5 * self.gain(w) if self.danger[w["id"]] >= hold and self.danger[w["id"]] - hold <= n else 0
                front = 0.08 * sum(1 for b in self.links[w["id"]] if self.g.worlds[b]["owner"] != self.seat)
                v = each + min(urgent, 3) / max(1, self.danger[w["id"]] - hold + 1) + front
                if self.life(w) <= 1:
                    v -= 0.6
                if best is None or v > best[0]:
                    best = (v, w["id"])
            rows[best[1]] = rows.get(best[1], 0) + 1
            value += best[0]
        return value, {"c": "forge", "ships": [[w, k] for w, k in rows.items()]}

    def build(self, have):
        g, options = self.g, []
        gates = sum(1 for w in self.mine if w["structure"] == "gate")
        far = len(self.mine)
        for w in self.mine:
            if w["structure"]:
                continue
            life = self.life(w)
            shaky = 0.55 if self.danger[w["id"]] > w["ships"] + g.guard(w) else 1.0
            lens = sum(k * (tri(g.strength(self.seat, ln) + 1) - tri(g.strength(self.seat, ln))) for k, ln in self.at.get(w["id"], ()))
            options.append((lens * 0.9 * shaky, w["id"], "lens"))
            options.append((min(life - 1, 8) * 0.42 * shaky, w["id"], "siphon"))
            if self.danger[w["id"]]:
                options.append((0.45 * self.gain(w), w["id"], "bastion"))
            if life > 3:
                front = sum(1 for b in self.links[w["id"]] if g.worlds[b]["owner"] != self.seat)
                options.append(((0.16 * far + 0.22 * front) * shaky * (0.4 if gates else 1), w["id"], "gate"))
        have, builds, total = dict(have), [], 0.0
        bonus = 0.9 if "architect" in self.wants else 0
        for _ in range(2 if self.charge["raise"] >= DOUBLE_AT else 1):
            best = None
            for value, wid, kind in options:
                cost = g.structure_cost(self.seat, kind)
                if wid in [b[0] for b in builds] or any(have[r] < n for r, n in cost.items()):
                    continue
                net = value + bonus - (0.32 if self.left > 1 else 0.05) * sum(cost.values())
                if net > 0.3 and (best is None or net > best[0]):
                    best = (net, wid, kind, cost)
            if not best:
                break
            total += best[0]
            builds.append([best[1], best[2]])
            for r, n in best[3].items():
                have[r] -= n
        return (total, {"c": "raise", "builds": builds}) if builds else None

    def turn(self, have, moves=()):
        g = self.g
        owners = [w["owner"] for w in g.worlds]
        for a, b, n in moves:
            owners[b] = self.seat
        free = self.h["house"] == "vael"
        if not free and have["gas"] < TURN_COST["gas"]:
            return None
        orbits = [o for o in range(g.burned, ORBITS) if free or any(w["orbit"] == o for w in self.mine)]

        def worth(shift):
            turned = [t + s for t, s in zip(g.turned, shift)]
            total = 0.0
            for k in range(1, min(3, self.left + 1) + 1):
                t = g.round_no + k - 1
                w = 0.75 ** (k - 1) * (FINAL_MULT if t == g.rounds else 1)
                for line in g.sky_lines(turned, sky.burned_by(g.rounds, t - 1), k):
                    total += w * tri(g.strength(self.seat, line, owners))
                    for s, spite in self.spite.items():
                        total -= w * spite * tri(g.strength(s, line, owners))
            return total

        base = worth([0] * ORBITS)
        best = None
        most = 2 if g.turn_reach(self.seat) == 2 and (free or have["gas"] >= 2) else 1
        singles = [[(o, way)] for o in orbits for way in (1, -1)]
        pairs = [list(p) for p in combinations([s[0] for s in singles], 2) if p[0][0] != p[1][0]] if most == 2 else []
        for combo in singles + pairs:
            shift = [0] * ORBITS
            for o, way in combo:
                shift[o] = way
            v = worth(shift) - base - (0 if free else 0.35 * len(combo)) + (0.5 if "clockwright" in self.wants else 0)
            if best is None or v > best[0]:
                best = (v, combo)
        if best is None or best[0] <= 0.4:
            return None
        return best[0] * 0.85, {"c": "turn", "orbits": [[o, way] for o, way in best[1]]}


def plan(g, seat: int, rng) -> list:
    """The two commands an AI House locks in this round.

    Easy Houses go with their first instinct. Normal and hard ones also guess
    what each rival will probably do, rehearse their best few ideas against
    that guess, and keep the one that leaves them best placed.
    """
    g = g.seen_by(seat)
    m = _Mind(g, seat, rng)
    if not m.mine:
        return []
    ideas = _ideas(m, NOISE[m.level], (1.0,) if m.level == 0 else (1.0, 2.4))
    if not ideas:
        return []
    if m.level == 0:
        return ideas[0][1]
    guesses = []
    for _ in range(SAMPLES[m.level]):
        guess = {}
        for h in g.houses:
            if h["seat"] != seat:
                rival = _Mind(g, h["seat"], rng, public=True)
                got = _ideas(rival, 0.5, (1.0,)) if rival.mine else []
                guess[h["seat"]] = got[0][1] if got else []
        guesses.append(guess)
    best = None
    for _, cmds in ideas[:IDEAS[m.level]]:
        v = sum(outlook(g.rehearse({**guess, seat: cmds}), seat, m.wants) for guess in guesses)
        if best is None or v > best[0]:
            best = (v, cmds)
    return best[1]


def _ideas(m, noise: float, moods) -> list:
    """Every affordable pair of commands with a rough value, best first. ``moods`` are how cautiously to sail."""
    g, seat = m.g, m.seat
    base = g.income(seat, [])
    reap = m.harvest(base)
    after = g.income(seat, [reap[1]])
    out, seen = [], set()
    for mood in moods:
        sail = m.sail(base, mood)
        moves = sail[1]["moves"] if sail else ()
        for pair in combinations(COMMANDS, 2):
            if mood != moods[0] and "sail" not in pair:
                continue
            have = dict(after if "harvest" in pair else base)
            value, cmds = 0.0, []
            for c in ("harvest", "sail", "raise", "turn", "forge"):  # spend on the dearer things first
                if c not in pair:
                    continue
                got = reap if c == "harvest" else sail if c == "sail" else m.build(have) if c == "raise" \
                    else m.turn(have, moves if "sail" in pair else ()) if c == "turn" else m.forge(have)
                if not got:
                    continue
                v, cmd = got
                value += v + m.rng.random() * noise
                cmds.append(cmd)
                for r, n in _cost(g, seat, cmd).items():
                    have[r] -= n
            # a command left alone grows stronger, so don't waste a freshly used one
            value -= sum(0.25 for c in cmds if m.charge[c["c"]] == 1)
            if cmds and repr(cmds) not in seen:
                seen.add(repr(cmds))
                out.append((value, cmds))
    out.sort(key=lambda x: -x[0])
    return out


def outlook(g, seat: int, wants) -> float:
    """How well placed a House is on a rehearsed table: its standing now, plus what the coming sky promises."""
    n = len(g.houses)
    score = [float(h["radiance"]) for h in g.houses]
    for k in range(1, min(HORIZON[g.houses[seat]["level"]], g.rounds - g.round_no) + 1):
        t = g.round_no + k
        w = 0.62 * FADE ** (k - 1) * (FINAL_MULT if t == g.rounds else 1)
        for line in g.sky_lines(g.turned, sky.burned_by(g.rounds, t - 1), k):
            for s, p in g.line_points(line).items():
                score[s] += w * p
    left = g.rounds - g.round_no
    for w in g.worlds:
        s = w["owner"]
        if s is None or w["orbit"] < g.burned:
            continue
        ends = LENGTHS[g.rounds]
        life = (ends[w["orbit"]] if w["orbit"] < len(ends) else g.rounds) - g.round_no
        score[s] += 0.14 * min(life, 6) + (0.42 * life if w["structure"] == "siphon" else 0) + 0.45 * min(w["ships"], 4) * min(1, left / 2)
    for h in g.houses:
        s = h["seat"]
        score[s] += sum(min(h["stock"][r], 5) for r in RESOURCES) * min(0.42, 0.14 * left)
        score[s] += 0.16 * sum(h["charge"].values()) * min(1, left / 2)
    for key in wants:
        lead = g.leaders(key)
        if seat in lead:
            score[seat] += (MANDATE_POINTS / len(lead)) * (0.25 + 0.75 * g.round_no / g.rounds)
    rivals = [score[s] for s in range(n) if s != seat]
    return score[seat] - 0.45 * max(rivals) - 0.15 * sum(rivals) / len(rivals)


def market(g, seat: int) -> None:
    """Swap a glut of one resource for one the House has run out of."""
    h, rate = g.houses[seat], g.bank_rate(seat)
    rich = max(RESOURCES, key=lambda r: h["stock"][r])
    poor = min(RESOURCES, key=lambda r: h["stock"][r])
    if h["stock"][poor] == 0 and h["stock"][rich] >= rate + 1:
        g.bank(h["pid"], rich, poor)


def _cost(g, seat, cmd) -> dict:
    if cmd["c"] == "forge":
        return {"ore": sum(n for _, n in cmd["ships"])}
    if cmd["c"] == "turn":
        return {} if g.power(seat) == "vael" else {"gas": len(cmd["orbits"])}
    out: dict = {}
    if cmd["c"] == "raise":
        for _, kind in cmd["builds"]:
            for r, n in g.structure_cost(seat, kind).items():
                out[r] = out.get(r, 0) + n
    return out


def idle_plan(g, seat: int) -> list:
    """What happens for someone who ran out of time: their worlds are harvested, nothing risky."""
    m = _Mind(g, seat)
    return [m.harvest(g.houses[seat]["stock"])[1]] if m.mine else []


def likes_trade(g, seat: int, offer: dict) -> bool:
    """Would this AI House take the other side of ``offer``?"""
    stock = g.houses[seat]["stock"]
    if any(stock[r] < n for r, n in offer["get"].items()):
        return False
    price = lambda r: 1.0 + max(0, 3 - stock[r]) * 0.3 - max(0, stock[r] - 4) * 0.12  # noqa: E731
    comes = sum(price(r) * n for r, n in offer["give"].items())
    goes = sum(price(r) * n for r, n in offer["get"].items())
    leader = max(range(len(g.houses)), key=lambda s: g.houses[s]["radiance"])
    margin = 1.45 if offer["from"] == leader and g.houses[leader]["radiance"] >= 15 else 1.15
    return comes >= goes * margin


__all__ = ["plan", "idle_plan", "likes_trade", "STRUCTURES", "MANDATE_POINTS"]
