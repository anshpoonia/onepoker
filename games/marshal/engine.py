"""Marshal: a classic game of world conquest, for 2 to 6 armies.

A turn has three parts. **Reinforce**: armies for the territories you hold (a third,
at least three), for whole continents, and for sets of cards. **Attack** as often as
you like: up to three dice against up to two, highest against highest, and the
defender wins ties. **Fortify**: one move between two of your territories. Take at
least one territory in a turn and you draw a card; knock a player out and their cards
are yours.

Three ways to win: take the world, finish a secret mission, or capture every capital.
With only two players, a neutral army holds a third of the map and never attacks.

Pure and deterministic given an rng; the room owns the clock. Every public method
either applies a legal move or raises ``MarshalError`` without changing anything.
"""
from __future__ import annotations

from .world import CONTINENTS, IDS, MEMBERS, NEIGHBOURS, REGIONS, bonus, name

NEUTRAL = "neutral"
START_ARMIES = {2: 40, 3: 35, 4: 30, 5: 25, 6: 20}
KINDS = ("foot", "horse", "cannon")
RISING = (4, 6, 8, 10, 12, 15)  # what each set is worth in turn; five more every time after that
FIXED = {"foot": 4, "horse": 6, "cannon": 8, "mixed": 10}
HAND_LIMIT = 5  # holding this many at the start of a turn, you must trade
WILDS = ("wild1", "wild2")
CARD_KIND = {r: KINDS[i % 3] for i, r in enumerate(IDS)}
GOALS = ("world", "missions", "capitals")
SETUPS = ("claim", "deal", "quick")
ROLL_LOG = 24  # rounds of dice kept from one long battle, for the browsers to show

# Secret missions. "hold": whole continents ("*": one more of your choice);
# "wide": so many territories, each with at least so many armies; "hunt": knock out an army.
MISSIONS = {
    "east": {"hold": ["as", "la"]},
    "south": {"hold": ["as", "oc"]},
    "atlantic": {"hold": ["na", "af"]},
    "pacific": {"hold": ["na", "oc"]},
    "old": {"hold": ["eu", "la", "*"]},
    "monsoon": {"hold": ["af", "oc", "*"]},
    "empire": {"wide": [24, 1]},
    "garrison": {"wide": [18, 2]},
}
_SET_DEFAULT = "empire"  # what a hunt turns into when its target is gone (or is you)


class MarshalError(Exception):
    pass


def armies(n: int) -> str:
    return f"{n} {'army' if n == 1 else 'armies'}"


def kind_of(card: str) -> str:
    return "wild" if card in WILDS else CARD_KIND[card]


def is_set(cards) -> bool:
    kinds = [kind_of(c) for c in cards]
    if len(cards) != 3 or len(set(cards)) != 3:
        return False
    plain = [k for k in kinds if k != "wild"]
    return len(plain) < 3 or len(set(plain)) in (1, 3)


def fixed_value(cards) -> int:
    """What a set is worth when values don't rise. Wild cards stand in for whatever pays best."""
    plain = [k for k in map(kind_of, cards) if k != "wild"]
    if len(set(plain)) == len(plain):  # all different so far: wilds complete the mixed set
        return FIXED["mixed"]
    return FIXED[plain[0]]


def find_sets(hand) -> list[tuple]:
    n = len(hand)
    return [(hand[a], hand[b], hand[c]) for a in range(n) for b in range(a + 1, n) for c in range(b + 1, n)
            if is_set((hand[a], hand[b], hand[c]))]


class Game:
    FIELDS = ("order", "bots", "turn", "phase", "owner", "armies", "pool", "hands", "deck", "discard", "sets",
              "deploy_left", "must_trade", "matched", "conquered", "occupy", "battle", "battle_n", "defence", "out", "goal",
              "missions", "capitals", "capitals_shown", "setup", "chunk", "rising", "linked", "choose_defence", "rounds",
              "round_no", "winner", "won_by", "round", "seq", "placed", "stats", "start_roll", "last_move", "gone")

    def __init__(self):
        self.order: list[str] = []  # turn order
        self.bots: dict[str, int] = {}  # seat -> robot skill (0–2)
        self.turn = 0
        # claim | place | capital | reinforce | attack | occupy | defend | fortify | over
        self.phase = "claim"
        self.owner: dict[str, str | None] = {r: None for r in IDS}
        self.armies: dict[str, int] = {r: 0 for r in IDS}
        self.pool: dict[str, int] = {}  # armies still to be placed before the game begins
        self.hands: dict[str, list[str]] = {}
        self.deck: list[str] = []
        self.discard: list[str] = []
        self.sets = 0  # sets traded so far, by anyone
        self.deploy_left = 0
        self.must_trade = False  # took so many cards from a beaten player that some must go now
        self.matched = False  # already had the two extra armies for a card's territory this turn
        self.conquered = False
        self.occupy: dict | None = None  # {"from", "to", "min", "max"}
        self.battle: dict | None = None  # the last battle, for everyone to watch
        self.battle_n = 0
        self.defence: dict | None = None  # an attack waiting for the defender to pick dice
        self.out: list[dict] = []  # knocked out, in order: {"pid", "by"}
        self.goal = "world"
        self.missions: dict[str, dict] = {}
        self.capitals: dict[str, str] = {}
        self.capitals_shown = False
        self.setup = "claim"
        self.chunk = 1
        self.rising = True
        self.linked = False  # fortify along any chain of your own territories
        self.choose_defence = False
        self.rounds = 0
        self.round_no = 1
        self.winner: str | None = None
        self.won_by: str | None = None
        self.round = 0  # bumps every turn (stale guard)
        self.seq = 0
        self.placed: dict[str, int] = {}  # where the armies of this step went, for the browsers to show
        self.stats: dict[str, dict] = {}
        self.start_roll: dict[str, int] = {}
        self.last_move: dict | None = None
        self.gone: list[str] = []  # players who left; a robot leads their army now
        self.log: list[dict] = []
        self._rng = None

    # ------------------------------------------------------------ setting up

    @classmethod
    def start(cls, ids, *, rng, bots=None, goal="world", setup="claim", chunk=1, rising=True, linked=False,
              choose_defence=False, rounds=0) -> "Game":
        ids = list(ids)
        if not 2 <= len(ids) <= 6 or len(set(ids)) != len(ids):
            raise MarshalError("Marshal needs 2 to 6 armies")
        if goal not in GOALS or setup not in SETUPS:
            raise MarshalError("Unknown game type")
        g = cls()
        g._rng = rng
        g.bots = {p: k for p, k in (bots or {}).items() if p in ids}
        g.goal, g.setup, g.chunk, g.rising, g.linked = goal, setup, chunk, rising, linked
        g.choose_defence, g.rounds = choose_defence, rounds
        g.order = g._roll_for_start(ids)
        g.hands = {p: [] for p in ids}
        g.stats = {p: {"won": 0, "lost": 0, "taken": 0, "beaten": 0} for p in ids}
        two = len(ids) == 2
        g.pool = {p: START_ARMIES[len(ids)] for p in ids}
        if two:
            g.pool[NEUTRAL] = START_ARMIES[2]
            g.setup = setup = "quick" if setup == "quick" else "deal"  # two players always start from a dealt map
        g.deck = list(IDS) + list(WILDS)
        rng.shuffle(g.deck)
        g._say("rolls highest and goes first", pid=g.order[0], kind="system")
        if goal == "missions":
            g._deal_missions(rng)
        if setup != "claim":
            lands = list(IDS)
            rng.shuffle(lands)
            holders = g.order + ([NEUTRAL] if two else [])
            for i, r in enumerate(lands):
                g._settle(holders[i % len(holders)], r)
            g._say("The map is dealt out" + (": a third each, and a third to a neutral army" if two else ""), kind="system")
            if setup == "quick":
                g._scatter(rng)
            g._begin_placing()
        return g

    def _roll_for_start(self, ids) -> list[str]:
        """Highest die starts (ties roll again); play then goes round the table."""
        self.start_roll = {p: self._rng.randint(1, 6) for p in ids}
        best = [p for p in ids if self.start_roll[p] == max(self.start_roll.values())]
        while len(best) > 1:
            again = {p: self._rng.randint(1, 6) for p in best}
            best = [p for p in best if again[p] == max(again.values())]
        k = ids.index(best[0])
        return ids[k:] + ids[:k]

    def _deal_missions(self, rng) -> None:
        pool = [{"id": k} for k in MISSIONS]
        if len(self.order) > 2:
            pool += [{"id": "hunt", "target": p} for p in self.order]
        rng.shuffle(pool)
        for p in self.order:
            card = next(m for m in pool if m.get("target") != p)
            pool.remove(card)
            self.missions[p] = card

    def _settle(self, pid, r) -> None:
        self.owner[r] = pid
        self.armies[r] = 1
        self.pool[pid] -= 1

    def _scatter(self, rng) -> None:
        """Place everyone's armies for them: mostly along borders, a little unevenly."""
        for pid in list(self.pool):
            mine = self.lands(pid)
            edge = [r for r in mine if self.enemies_near(r)] or mine
            while self.pool[pid] > 0:
                self.armies[rng.choice(edge if rng.random() < 0.8 else mine)] += 1
                self.pool[pid] -= 1

    def _begin_placing(self) -> None:
        if any(self.pool[p] > 0 for p in self.order):
            self.phase = "place"
            return
        self._after_placing()

    def _after_placing(self) -> None:
        if self.goal == "capitals" and len(self.capitals) < len(self.order):
            self.phase = "capital"
            self.turn = next(i for i, p in enumerate(self.order) if p not in self.capitals)
            return
        if self.goal == "capitals":
            self.capitals_shown = True
            for p in self.order:
                self._say(f"makes {name(self.capitals[p])} the capital", pid=p, kind="system", region=self.capitals[p])
        self.turn = 0
        self._begin_turn()

    # ------------------------------------------------------------ queries

    @property
    def current(self) -> str:
        return self.order[self.turn]

    def alive(self, pid) -> bool:
        return pid in self.order and all(o["pid"] != pid for o in self.out)

    def active(self) -> list[str]:
        return [p for p in self.order if self.alive(p)]

    def lands(self, pid) -> list[str]:
        return [r for r in IDS if self.owner[r] == pid]

    def strength(self, pid) -> int:
        return sum(self.armies[r] for r in IDS if self.owner[r] == pid)

    def holds(self, pid) -> list[str]:
        return [c for c in CONTINENTS if all(self.owner[r] == pid for r in MEMBERS[c])]

    def enemies_near(self, r) -> list[str]:
        return [n for n in NEIGHBOURS[r] if self.owner[n] != self.owner[r]]

    def income(self, pid) -> dict:
        base = max(3, len(self.lands(pid)) // 3)
        extra = {c: bonus(c) for c in self.holds(pid)}
        return {"land": base, "continents": extra, "total": base + sum(extra.values())}

    def next_set(self) -> int | None:
        if not self.rising:
            return None
        return RISING[self.sets] if self.sets < len(RISING) else RISING[-1] + 5 * (self.sets - len(RISING) + 1)

    def set_value(self, cards) -> int:
        return self.next_set() if self.rising else fixed_value(cards)

    def linked_to(self, r) -> set[str]:
        """Everywhere armies in ``r`` could march through friendly land."""
        pid, seen, todo = self.owner[r], {r}, [r]
        while todo:
            for n in NEIGHBOURS[todo.pop()]:
                if n not in seen and self.owner[n] == pid:
                    seen.add(n)
                    todo.append(n)
        return seen - {r}

    def fortify_targets(self, r) -> set[str]:
        return self.linked_to(r) if self.linked else {n for n in NEIGHBOURS[r] if self.owner[n] == self.owner[r]}

    def can_attack(self, pid) -> bool:
        return any(self.armies[r] > 1 and self.enemies_near(r) for r in self.lands(pid))

    def can_fortify(self, pid) -> bool:
        return any(self.armies[r] > 1 and self.fortify_targets(r) for r in self.lands(pid))

    # ------------------------------------------------------------ MatchRoom interface

    def on_clock(self):
        if self.phase == "over":
            return None
        if self.phase == "defend":
            return self.owner[self.defence["to"]]
        return self.current

    def between(self) -> bool:
        return False

    def advance(self, rng) -> None:
        pass

    def is_playing(self, pid) -> bool:
        return self.phase != "over" and self.alive(pid) and pid not in self.gone

    def has_player(self, pid) -> bool:
        return pid in self.order

    # ------------------------------------------------------------ plumbing

    def _say(self, text, kind="action", pid=None, **extra) -> None:
        e = {"text": text, "kind": kind, **extra}
        if pid:
            e["pid"] = pid
        self.log.append(e)

    def who(self, pid) -> str:
        return "the neutral army" if pid == NEUTRAL else f"{{{pid}}}"

    def _need(self, pid, *phases) -> None:
        if self.phase == "over":
            raise MarshalError("The game is over")
        if pid != self.on_clock():
            raise MarshalError("It's not your turn")
        if self.phase not in phases:
            raise MarshalError("You can't do that right now")

    @staticmethod
    def _region(r) -> str:
        if not isinstance(r, str) or r not in REGIONS:
            raise MarshalError("Pick a territory on the map")
        return r

    @staticmethod
    def _whole(n, what="armies") -> int:
        if isinstance(n, bool) or not isinstance(n, int):
            raise MarshalError(f"That's not a number of {what}")
        return n

    def _puts(self, pid, puts, limit) -> dict[str, int]:
        """Check a {territory: armies} request."""
        if not isinstance(puts, dict) or not puts or len(puts) > len(IDS):
            raise MarshalError("Pick where the armies go")
        out = {}
        for r, n in puts.items():
            if self.owner[self._region(r)] != pid:
                raise MarshalError(f"{name(r)} isn't yours" if pid != NEUTRAL else f"{name(r)} isn't neutral")
            if self._whole(n) < 1:
                raise MarshalError("Place at least one army")
            out[r] = n
        if sum(out.values()) > limit:
            raise MarshalError(f"You have {armies(limit)} to place")
        return out

    def _bump(self) -> None:
        self.seq += 1

    # ------------------------------------------------------------ before the first turn

    def claim(self, pid, r) -> None:
        self._need(pid, "claim")
        if self.owner[self._region(r)] is not None:
            raise MarshalError(f"{name(r)} is taken")
        self._settle(pid, r)
        self.placed = {r: 1}
        self._say(f"claims {name(r)}", pid=pid, region=r)
        self.turn = (self.turn + 1) % len(self.order)
        if all(self.owner.values()):
            self._say("Every territory is claimed. Now for the rest of the armies", kind="system")
            self._begin_placing()
        self._bump()

    def step_size(self, pid) -> int:
        """How many armies this player puts down in one go before the game begins."""
        size = max(2, self.chunk) if NEUTRAL in self.pool else self.chunk
        return min(size, self.pool[pid])

    def neutral_step(self) -> int:
        """Two players also put down the neutral army, a share each time, so it runs out when theirs do."""
        left = self.pool.get(NEUTRAL, 0)
        size = max(2, self.chunk)
        turns = sum(-(-self.pool[p] // size) for p in self.order)
        return -(-left // turns) if left and turns else 0

    def place(self, pid, puts, neutral=None) -> None:
        self._need(pid, "place")
        size, extra = self.step_size(pid), self.neutral_step()
        mine = self._puts(pid, puts, size)
        if sum(mine.values()) != size:
            raise MarshalError(f"Place {armies(size)}")
        theirs = self._puts(NEUTRAL, neutral, extra) if extra else {}
        if sum(theirs.values()) != extra:
            raise MarshalError(f"Also place {extra} for the neutral army")
        for side, spots in ((pid, mine), (NEUTRAL, theirs)):
            for r, n in spots.items():
                self.armies[r] += n
                self.pool[side] -= n
        self.placed = {**mine, **theirs}
        if len(mine) == 1:
            r, n = next(iter(mine.items()))
            self._say(f"puts {armies(n)} in {name(r)}", pid=pid, region=r)
        else:
            self._say(f"places {armies(size)}", pid=pid)
        for _ in self.order:
            self.turn = (self.turn + 1) % len(self.order)
            if self.pool[self.current] > 0:
                break
        else:
            if self.pool.get(NEUTRAL, 0):  # can't happen with equal pools, but never strand an army
                r = self._rng.choice(self.lands(NEUTRAL))
                self.armies[r] += self.pool[NEUTRAL]
                self.pool[NEUTRAL] = 0
            self._after_placing()
        self._bump()

    def pick_capital(self, pid, r) -> None:
        self._need(pid, "capital")
        if self.owner[self._region(r)] != pid:
            raise MarshalError("Your capital has to be one of your own territories")
        self.capitals[pid] = r
        self._say("has chosen a capital, in secret", pid=pid, kind="system")
        self._after_placing()
        self._bump()

    # ------------------------------------------------------------ reinforce

    def _begin_turn(self) -> None:
        pid = self.current
        self.round += 1
        self.phase = "reinforce"
        self.conquered = self.matched = self.must_trade = False
        self.occupy = self.defence = None
        self.placed = {}
        inc = self.income(pid)
        self.deploy_left = inc["total"]
        whole = " and ".join(CONTINENTS[c][0] for c in inc["continents"])
        self._say(f"raises {armies(inc['total'])}" + (f" ({whole} pays {sum(inc['continents'].values())})" if whole else ""), pid=pid)

    def must_trade_now(self, pid) -> bool:
        return self.phase == "reinforce" and pid == self.current and (
            len(self.hands[pid]) >= HAND_LIMIT if not self.must_trade else len(self.hands[pid]) > 4)

    def may_trade(self, pid) -> bool:
        """After a knockout you trade down to four cards, and then you have to stop."""
        return self.phase == "reinforce" and pid == self.current and (not self.must_trade or len(self.hands[pid]) > 4)

    def trade(self, pid, cards) -> None:
        self._need(pid, "reinforce")
        if not self.may_trade(pid):
            raise MarshalError("You're down to four cards, so place your armies now")
        hand = self.hands[pid]
        if not isinstance(cards, list) or len(cards) != 3 or any(not isinstance(c, str) or c not in hand for c in cards):
            raise MarshalError("Pick three of your cards")
        if not is_set(cards):
            raise MarshalError("A set is three alike, or one of each")
        value = self.set_value(cards)
        for c in cards:
            hand.remove(c)
        self.discard += cards
        self.sets += 1
        self.deploy_left += value
        text = f"trades a set of cards for {armies(value)}"
        match = [c for c in cards if c not in WILDS and self.owner[c] == pid]
        if match and not self.matched:
            # the two extra stand on that very territory: the one that needs them most
            r = max(match, key=lambda c: (sum(self.armies[n] for n in self.enemies_near(c)), -self.armies[c]))
            self.armies[r] += 2
            self.matched = True
            self.placed = {r: 2}
            text += f", and 2 more for holding {name(r)}"
        self._say(text, pid=pid, kind="cards")
        self._bump()

    def deploy(self, pid, puts) -> None:
        self._need(pid, "reinforce")
        if self.must_trade_now(pid):
            raise MarshalError("You hold too many cards: trade a set first")
        spots = self._puts(pid, puts, self.deploy_left)
        for r, n in spots.items():
            self.armies[r] += n
            self.deploy_left -= n
        self.placed = spots
        for r, n in spots.items():
            self._say(f"sends {armies(n)} to {name(r)}", pid=pid, region=r)
        if self._check_win(pid):  # reinforcing can finish a garrison mission
            self._bump()
            return
        if self.deploy_left == 0:
            self.phase = "attack"
            self.must_trade = False
            self._skip_ahead()
        self._bump()

    # ------------------------------------------------------------ attack

    def _check_attack(self, pid, a, b) -> None:
        if self.owner[self._region(a)] != pid:
            raise MarshalError("Attack from one of your own territories")
        if self.owner[self._region(b)] == pid:
            raise MarshalError(f"{name(b)} is already yours")
        if b not in NEIGHBOURS[a]:
            raise MarshalError(f"{name(a)} doesn't border {name(b)}")
        if self.armies[a] < 2:
            raise MarshalError("One army always has to stay behind")

    def attack(self, pid, a, b, dice, rng) -> None:
        """One roll of the dice."""
        self._need(pid, "attack")
        self._check_attack(pid, a, b)
        if self._whole(dice, "dice") not in (1, 2, 3):
            raise MarshalError("Roll one, two or three dice")
        if dice >= self.armies[a]:
            raise MarshalError(f"With {armies(self.armies[a])} there you can roll at most {self.armies[a] - 1}")
        if self._defender_picks(b):
            self.defence = {"from": a, "to": b, "dice": dice}
            self.phase = "defend"
            self._bump()
            return
        self._fight(a, b, dice, min(2, self.armies[b]), rng)

    def _defender_picks(self, b) -> bool:
        d = self.owner[b]
        return self.choose_defence and self.armies[b] > 1 and d != NEUTRAL and d not in self.bots and d not in self.gone

    def defend(self, pid, dice, rng) -> None:
        self._need(pid, "defend")
        d = self.defence
        if self._whole(dice, "dice") not in (1, 2) or dice > self.armies[d["to"]]:
            raise MarshalError("Defend with one or two dice")
        self.defence = None
        self.phase = "attack"
        self._fight(d["from"], d["to"], d["dice"], dice, rng)

    def blitz(self, pid, a, b, keep, rng) -> None:
        """Keep rolling the most dice allowed until the territory falls or only ``keep`` armies are left."""
        self._need(pid, "attack")
        self._check_attack(pid, a, b)
        keep = max(1, self._whole(keep))
        if self.armies[a] <= keep:
            raise MarshalError(f"There are only {armies(self.armies[a])} in {name(a)}")
        self._fight(a, b, 3, 2, rng, until=keep)

    def _fight(self, a, b, dice, against, rng, until=None) -> None:
        me, them = self.owner[a], self.owner[b]
        lost = [0, 0]
        rolls = []
        n = 0
        while True:
            x = min(dice, self.armies[a] - 1)
            y = min(against, self.armies[b])
            att = sorted((rng.randint(1, 6) for _ in range(x)), reverse=True)
            dfn = sorted((rng.randint(1, 6) for _ in range(y)), reverse=True)
            for p, q in zip(att, dfn):
                if p > q:
                    self.armies[b] -= 1
                    lost[1] += 1
                else:
                    self.armies[a] -= 1
                    lost[0] += 1
            n += 1
            rolls = (rolls + [[att, dfn]])[-ROLL_LOG:]
            if self.armies[b] == 0 or until is None or self.armies[a] <= until:
                break
        for side, i in ((me, 0), (them, 1)):
            if side in self.stats:
                self.stats[side]["lost"] += lost[i]
                self.stats[side]["won"] += lost[1 - i]
        self.battle_n += 1
        won = self.armies[b] == 0
        self.battle = {"n": self.battle_n, "from": a, "to": b, "att": me, "def": them, "rolls": rolls, "rounds": n,
                       "lost": lost, "won": won}
        cost = f"loses {lost[0]}, {self.who(them)} loses {lost[1]}"
        if won:
            self._say(f"takes {name(b)} from {self.who(them)}" + (f", losing {lost[0]}" if lost[0] else ""), pid=me, kind="take", region=b)
            self._capture(a, b, x, me, them)
        else:
            self._say(f"attacks {name(b)} from {name(a)}: {cost}", pid=me, kind="battle", region=b)
            self._skip_ahead()
        self._bump()

    def _capture(self, a, b, dice, me, them) -> None:
        self.owner[b] = me
        self.conquered = True
        self.stats[me]["taken"] += 1
        self.last_move = None
        top = self.armies[a] - 1
        low = min(dice, top)
        self.armies[a] -= low
        self.armies[b] = low
        if top > low:
            self.occupy = {"from": a, "to": b, "min": low, "max": top}
            self.phase = "occupy"
        beaten = them in self.order and not self.lands(them)
        if beaten:
            self._knock_out(them, me)
        if self._check_win(me):
            return
        if beaten and self.phase != "occupy":
            self._spoils(me)
        elif self.phase == "attack":
            self._skip_ahead()

    def _knock_out(self, pid, by) -> None:
        self.out.append({"pid": pid, "by": by})
        self.stats[by]["beaten"] += 1
        took = self.hands[pid]
        self.hands[by] += took
        self.hands[pid] = []
        self._say(f"knocks {self.who(pid)} out of the game" + (f" and takes {len(took)} card{'s' if len(took) != 1 else ''}" if took else ""),
                  pid=by, kind="out")

    def _spoils(self, pid) -> None:
        """Six cards or more after beating someone: trade down to four or fewer, at once."""
        if len(self.hands[pid]) > HAND_LIMIT:
            self.phase = "reinforce"
            self.must_trade = True
            self.deploy_left = 0
            self._say("holds too many cards and has to trade some now", pid=pid, kind="system")
        else:
            self._skip_ahead()

    def occupy_with(self, pid, n) -> None:
        """Move into the territory just taken. ``n`` counts everyone who goes, dice included."""
        self._need(pid, "occupy")
        o = self.occupy
        if not o["min"] <= self._whole(n) <= o["max"]:
            raise MarshalError(f"Move between {o['min']} and {o['max']}")
        extra = n - o["min"]
        self.armies[o["from"]] -= extra
        self.armies[o["to"]] += extra
        self.last_move = {"from": o["from"], "to": o["to"], "n": n, "at": self.seq}
        self.occupy = None
        self.phase = "attack"
        if self._check_win(pid):  # a garrison mission can be finished by moving in
            self._bump()
            return
        self._spoils(pid)
        self._bump()

    def _skip_ahead(self) -> None:
        """Don't make anyone press a button when there is nothing left they could do."""
        pid = self.current
        if self.phase == "attack" and not self.can_attack(pid):
            self.phase = "fortify"
        if self.phase == "fortify" and not self.can_fortify(pid):
            self._end_turn()

    def stop_attacking(self, pid) -> None:
        self._need(pid, "attack")
        self.phase = "fortify"
        self._skip_ahead()
        self._bump()

    # ------------------------------------------------------------ fortify, and the end of a turn

    def fortify(self, pid, a, b, n) -> None:
        self._need(pid, "attack", "fortify")
        if self.owner[self._region(a)] != pid or self.owner[self._region(b)] != pid or a == b:
            raise MarshalError("Move armies between two of your own territories")
        if b not in self.fortify_targets(a):
            raise MarshalError(f"{name(a)} and {name(b)} aren't {'connected through your land' if self.linked else 'neighbours'}")
        if not 1 <= self._whole(n) < self.armies[a]:
            raise MarshalError("One army always has to stay behind")
        self.armies[a] -= n
        self.armies[b] += n
        self.last_move = {"from": a, "to": b, "n": n, "at": self.seq}
        self._say(f"moves {armies(n)} from {name(a)} to {name(b)}", pid=pid, region=b)
        if not self._check_win(pid):
            self._end_turn()
        self._bump()

    def end_turn(self, pid) -> None:
        self._need(pid, "attack", "fortify")
        self._end_turn()
        self._bump()

    def _end_turn(self) -> None:
        pid = self.current
        if self.conquered:
            if not self.deck:
                self.deck, self.discard = self.discard, []
                self._rng.shuffle(self.deck)
            if self.deck:
                self.hands[pid].append(self.deck.pop())
                self._say("draws a card", pid=pid, kind="cards")
        self._pass_turn()

    def _pass_turn(self) -> None:
        while True:
            self.turn += 1
            if self.turn >= len(self.order):
                self.turn = 0
                self.round_no += 1
                if self.rounds and self.round_no > self.rounds:
                    self.round_no = self.rounds
                    self._count_up()
                    return
            if self.alive(self.current):
                break
        self._begin_turn()

    # ------------------------------------------------------------ winning

    def mission_of(self, pid) -> dict | None:
        """The mission as it stands: hunting someone who's gone (or yourself) becomes a land grab."""
        m = self.missions.get(pid)
        if m is None:
            return None
        if m["id"] == "hunt":
            t = m["target"]
            fell = next((o for o in self.out if o["pid"] == t), None)
            if t == pid or (fell and fell["by"] != pid):
                return {"id": _SET_DEFAULT, "was": t}
        return m

    def mission_done(self, pid) -> bool:
        m = self.mission_of(pid)
        if m is None:
            return False
        if m["id"] == "hunt":
            return any(o["pid"] == m["target"] and o["by"] == pid for o in self.out)
        spec = MISSIONS[m["id"]]
        if "wide" in spec:
            count, each = spec["wide"]
            return sum(1 for r in self.lands(pid) if self.armies[r] >= each) >= count
        held = set(self.holds(pid))
        named = [c for c in spec["hold"] if c != "*"]
        return held.issuperset(named) and len(held) >= len(spec["hold"])

    def _check_win(self, pid) -> bool:
        rivals = [p for p in self.active() if p != pid]
        how = None
        if not rivals:
            how = "world"
        elif self.goal == "missions" and self.mission_done(pid):
            how = "mission"
        elif self.goal == "capitals" and all(self.owner[r] == pid for r in self.capitals.values()):
            how = "capitals"
        if how is None:
            return False
        self._win(pid, how)
        return True

    def _count_up(self) -> None:
        """Out of rounds: most territories wins, then most armies."""
        best = max(self.active(), key=lambda p: (len(self.lands(p)), self.strength(p)))
        self._win(best, "rounds")

    def _win(self, pid, how) -> None:
        self.phase = "over"
        self.occupy = self.defence = None
        self.winner, self.won_by = pid, how
        self.capitals_shown = True
        text = {"world": "rules the world", "mission": "completes a secret mission", "capitals": "holds every capital",
                "rounds": f"holds the most territories after {self.rounds} rounds"}[how]
        self._say(text, pid=pid, kind="win")

    def placings(self) -> list[str]:
        alive = sorted(self.active(), key=lambda p: (p != self.winner, -len(self.lands(p)), -self.strength(p)))
        return alive + [o["pid"] for o in reversed(self.out)]

    # ------------------------------------------------------------ people coming and going

    def remove(self, pid, rng) -> bool:
        """Someone left. A robot leads their army from here on."""
        if not self.alive(pid) or pid in self.gone or self.phase == "over":
            return False
        self.gone.append(pid)
        self.bots.setdefault(pid, 1)
        if self.phase == "defend" and self.on_clock() == pid:
            self.defend(pid, min(2, self.armies[self.defence["to"]]), rng)
        self._bump()
        return True

    def take_over(self, seat, pid) -> None:
        """Someone steps in for a robot: the whole game now knows that army by their id."""
        if self.phase == "over":
            raise MarshalError("The game is over")
        if pid in self.order:
            raise MarshalError("You already lead an army")
        if not isinstance(seat, str) or seat not in self.bots or not self.alive(seat):
            raise MarshalError("That army isn't free")

        def swap(v):
            if isinstance(v, dict):
                return {swap(k): swap(x) for k, x in v.items()}
            if isinstance(v, list):
                return [swap(x) for x in v]
            return pid if v == seat else v
        for k in self.FIELDS:
            setattr(self, k, swap(getattr(self, k)))
        del self.bots[pid]
        self.gone = [p for p in self.gone if p != pid]
        self._bump()

    def abort(self) -> None:
        self.phase = "over"
        self.occupy = self.defence = None
        self.winner = self.won_by = None
        self.capitals_shown = True

    def auto_move(self) -> None:
        from .bot import act, stand_in
        pid = self.on_clock()
        if pid in self.bots:
            act(self, self._rng)
        elif pid:
            stand_in(self, self._rng)

    # ------------------------------------------------------------ views

    def legal_for(self, pid) -> dict | None:
        if self.phase == "over" or pid != self.on_clock():
            return None
        out: dict = {"kind": self.phase}
        if self.phase == "place":
            out["n"], out["neutral"] = self.step_size(pid), self.neutral_step()
        elif self.phase == "reinforce":
            out["n"], out["trade"], out["cards"] = self.deploy_left, self.must_trade_now(pid), self.may_trade(pid)
        elif self.phase == "occupy":
            out.update(self.occupy)
        elif self.phase == "defend":
            out.update(self.defence, most=min(2, self.armies[self.defence["to"]]))
        return out

    def view(self, pid) -> dict:
        over = self.phase == "over"
        rows = []
        for p in self.order:
            alive = self.alive(p)
            rows.append({
                "id": p, "bot": p in self.bots and p not in self.gone, "gone": p in self.gone, "alive": alive,
                "lands": len(self.lands(p)), "armies": self.strength(p), "cards": len(self.hands[p]),
                "income": self.income(p)["total"] if alive else 0, "pool": self.pool.get(p, 0),
                "capital": self.capitals.get(p) if self.capitals_shown or p == pid else None,
                "chose": p in self.capitals, **self.stats[p],
            })
        out = {
            "phase": self.phase, "seq": self.seq, "round": self.round, "round_no": self.round_no, "rounds": self.rounds,
            "turn": self.current, "players": rows, "order": self.order,
            "map": {r: [self.owner[r], self.armies[r]] for r in IDS},
            "deploy": self.deploy_left, "placed": self.placed, "conquered": self.conquered,
            "battle": self.battle, "defence": self.defence, "occupy": self.occupy, "last_move": self.last_move,
            "goal": self.goal, "linked": self.linked, "sets": self.sets, "next_set": self.next_set(),
            "deck": len(self.deck), "winner": self.winner, "won_by": self.won_by, "out": self.out,
            "neutral": NEUTRAL in self.pool, "chunk": self.chunk, "start_roll": self.start_roll,
        }
        if pid in self.hands:
            out["hand"] = [[c, kind_of(c)] for c in self.hands[pid]]
            if self.goal == "missions":
                out["mission"] = self.mission_text(pid)
        if over and self.goal == "missions":
            out["missions"] = {p: {**self.mission_text(p), "done": self.mission_done(p)} for p in self.order}
        return out

    def mission_text(self, pid) -> dict:
        """The mission in pieces the browser can put into words (names of players may change)."""
        m = self.mission_of(pid)
        if m["id"] == "hunt":
            return {"kind": "hunt", "target": m["target"]}
        spec = MISSIONS[m["id"]]
        out = {"kind": "wide", "count": spec["wide"][0], "each": spec["wide"][1]} if "wide" in spec else {"kind": "hold", "continents": spec["hold"]}
        if m.get("was"):
            out["was"] = m["was"]
        return out

    # ------------------------------------------------------------ persistence

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.FIELDS}

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        g = cls()
        for k in cls.FIELDS:
            setattr(g, k, data[k])
        if set(g.owner) != set(IDS) or set(g.armies) != set(IDS):
            raise MarshalError("That game was played on an older map")
        return g
