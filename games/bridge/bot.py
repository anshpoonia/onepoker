"""Bridge robots: a small natural bidding system, plain-English explanations
of every call, and sensible card play.

The same code fills empty seats, plays for people who are away, and powers
the "suggested bid / card" hints, so everything here only ever looks at what
that seat may legally see: its own hand, the dummy once it's face up, and the
cards already played.

The bidding system (what the explanations describe):
  Opening   1♣/1♦ 12–21 HCP (3+ ♣ / 4+ ♦) · 1♥/1♠ 12–21 HCP, 5+ cards
            1NT 15–17 balanced · 2NT 20–21 balanced
            2 of a suit: weak, 5–10 HCP, 6 cards · 3 of a suit: weak, 7 cards
  Responses raise partner's major with 3+ (6–9 → 2, 10–12 → 3, 13+ → game)
            new suit at the 1 level 6+ HCP, at the 2 level 10+ HCP (forcing)
            1NT 6–9 · 2NT 11–12 · 3NT 13–15 balanced
  Over 1NT  2 of a suit = sign-off · 2NT invite · 3NT to play · 3♥/3♠ 5+ cards, game force
  Defence   overcall 8–16 HCP with 5+ cards · 1NT overcall 15–18 balanced
            takeout double 12+ HCP, short in their suit
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .rules import (NAME, SYMBOL, beats, bid_index, cheapest, is_bid, is_game, last_bid, legal_calls, legal_cards,
                    partner, rank, side, suit, trick_winner)
from .rules import hcp as count_hcp
from .rules import lengths as count_lengths

MAJORS = "SH"


def sym(strain: str) -> str:
    return SYMBOL[strain]


# ===================================================================== hand evaluation

class Eval:
    def __init__(self, cards):
        self.cards = list(cards)
        self.hcp = count_hcp(cards)
        self.len = count_lengths(cards)
        shape = sorted(self.len.values(), reverse=True)
        self.balanced = shape in ([4, 3, 3, 3], [4, 4, 3, 2], [5, 3, 3, 2])
        self.longest = max("SHDC", key=lambda s: (self.len[s], "CDHS".index(s)))
        two = shape[0] + shape[1]
        self.rule20 = self.hcp + two >= 20

    def support_points(self, trump: str) -> int:
        extra = 0
        for s, n in self.len.items():
            if s != trump:
                extra += {0: 5, 1: 3, 2: 1}.get(n, 0)
        return self.hcp + extra

    def dist_points(self) -> int:
        return self.hcp + sum(max(0, n - 4) for n in self.len.values())


# ===================================================================== what calls mean

@dataclass
class Meaning:
    text: str
    lo: int = 0
    hi: int = 37
    suits: dict = field(default_factory=dict)  # strain -> at least this many cards
    balanced: bool = False
    kind: str = "natural"  # pass | opening | response | rebid | overcall | takeout | penalty | ...
    forcing: bool = False


def _n(strain: str) -> str:
    return NAME[strain]


def describe(prev, seat: int, call: str) -> Meaning:
    """What ``call`` by ``seat`` means after the calls in ``prev``."""
    bids = [(c["seat"], c["call"]) for c in prev if is_bid(c["call"])]
    if call == "P":
        return Meaning("Pass", kind="pass", hi=37)
    if call == "XX":
        return Meaning("Redouble — confident the doubled contract makes", kind="redouble")
    if call == "X":
        lb_seat, lb = bids[-1]
        ours = [b for b in bids if side(b[0]) == side(seat)]
        if not ours and int(lb[0]) <= 2 and lb[1] != "N":
            return Meaning(f"Takeout double — 12+ HCP, short in {_n(lb[1])}, asks partner to pick a suit",
                           lo=12, kind="takeout")
        return Meaning("Penalty double — expects to beat their contract", kind="penalty")

    level, strain = int(call[0]), call[1]
    s = _n(strain)
    if not bids:  # ---------------------------------------------------- opening
        if call == "1N":
            return Meaning("Opening 1NT — 15–17 HCP, balanced", 15, 17, balanced=True, kind="opening")
        if call == "2N":
            return Meaning("Opening 2NT — 20–21 HCP, balanced", 20, 21, balanced=True, kind="opening")
        if level == 1:
            need = 5 if strain in MAJORS else (4 if strain == "D" else 3)
            return Meaning(f"Opening — 12–21 HCP, {need}+ {s}", 12, 21, {strain: need}, kind="opening")
        if level == 2 and strain != "N":
            return Meaning(f"Weak two — 5–10 HCP, a good 6-card {s} suit", 5, 10, {strain: 6}, kind="preempt")
        if level == 3 and strain != "N":
            return Meaning(f"Preempt — 5–10 HCP, 7+ {s}, makes it hard for opponents", 5, 10, {strain: 7},
                           kind="preempt")
        if strain == "N":
            return Meaning(f"Opening {level}NT — very strong, balanced", 22, 37, balanced=True, kind="opening")
        return Meaning(f"Preempt — 8+ {s}, few high cards", 4, 11, {strain: 8}, kind="preempt")

    lb = bids[-1][1]
    min_level = int(cheapest(prev, strain)[0]) if cheapest(prev, strain) else level
    jump = level > min_level
    opener_seat, opening = bids[0]
    mine = [b for b in bids if b[0] == seat]
    pards = [b for b in bids if b[0] == partner(seat)]
    our_side = [b for b in bids if side(b[0]) == side(seat)]

    if side(opener_seat) == side(seat):
        if opener_seat == partner(seat) and not mine:  # -------------------- response
            ol, os_ = int(opening[0]), opening[1]
            if opening == "1N":
                if level == 2 and strain != "N":
                    return Meaning(f"Sign-off — 0–7 HCP, 5+ {s}, wants to play here", 0, 7, {strain: 5},
                                   kind="response")
                if call == "2N":
                    return Meaning("Invitation — 8–9 HCP, balanced: bid game with a maximum", 8, 9,
                                   balanced=True, kind="response")
                if call == "3N":
                    return Meaning("To play — 10–15 HCP, enough for game", 10, 15, kind="response")
                if level == 3 and strain in MAJORS:
                    return Meaning(f"Game force — 10+ HCP, 5+ {s}: pick 3NT or 4{sym(strain)}", 10, 15,
                                   {strain: 5}, kind="response", forcing=True)
                if level == 4 and strain in MAJORS:
                    return Meaning(f"To play — 10+ HCP, 6+ {s}", 10, 15, {strain: 6}, kind="response")
            if ol == 1 and os_ != "N":
                if strain == os_:
                    if level == ol + 1:
                        need = 3 if os_ in MAJORS else 5
                        return Meaning(f"Simple raise — 6–9 points, {need}+ {s}", 6, 9, {strain: need},
                                       kind="response")
                    if level == ol + 2:
                        return Meaning(f"Limit raise — 10–12 points, 4+ {s}, invites game", 10, 12, {strain: 4},
                                       kind="response")
                    if is_game(level, strain):
                        return Meaning(f"Game raise — 13+ points, 4+ {s}", 13, 18, {strain: 4}, kind="response")
                if strain == "N":
                    if level == 1:
                        return Meaning("1NT response — 6–9 HCP, no fit for partner", 6, 9, kind="response")
                    if level == 2:
                        return Meaning("2NT — 11–12 HCP, balanced, invites game", 11, 12, balanced=True,
                                       kind="response")
                    if level == 3:
                        return Meaning("3NT — 13–15 HCP, balanced, to play", 13, 15, balanced=True, kind="response")
                if not jump:
                    if level == 1:
                        return Meaning(f"New suit — 6+ HCP, 4+ {s}; partner must bid again", 6, 37, {strain: 4},
                                       kind="response", forcing=True)
                    return Meaning(f"New suit at the 2 level — 10+ HCP, 4+ {s}; forcing", 10, 37, {strain: 4},
                                   kind="response", forcing=True)
                return Meaning(f"Jump shift — 17+ HCP, 5+ {s}; slam interest", 17, 37, {strain: 5},
                               kind="response", forcing=True)
            if ol >= 2 and strain == os_:
                return Meaning(f"Raise — to play in {s}", 0, 37, {strain: 2}, kind="response")
        if opener_seat == seat and len(mine) == 1:  # -------------------- opener's rebid
            own = opening[1]
            resp = pards[-1][1] if pards else None
            if is_game(level, strain) and level < 6 and strain != "N":
                why = "partner's raise" if resp and is_bid(resp) and resp[1] == strain else "a strong hand"
                return Meaning(f"Game — bids {level}{sym(strain)} with {why}: needs {level + 6} tricks", 15, 21,
                               {strain: 4}, kind="game")
            if strain == "N":
                if level == 1:
                    return Meaning("1NT rebid — 12–14 HCP, balanced, minimum", 12, 14, balanced=True, kind="rebid")
                if level == 2 and jump:
                    return Meaning("2NT rebid — 18–19 HCP, balanced", 18, 19, balanced=True, kind="rebid")
                if level == 2:
                    return Meaning("2NT — 12–14 HCP, balanced", 12, 14, balanced=True, kind="rebid")
                if level == 3:
                    return Meaning("3NT — enough for game, balanced", 15, 21, balanced=True, kind="rebid")
            if strain == own:
                if jump:
                    return Meaning(f"Jump rebid — 16–18 HCP, 6+ {s}", 16, 18, {strain: 6}, kind="rebid")
                return Meaning(f"Rebids {s} — 12–15 HCP, 6+ {s}", 12, 15, {strain: 6}, kind="rebid")
            if resp and is_bid(resp) and strain == resp[1]:
                if is_game(level, strain):
                    return Meaning(f"Raise to game — 19+ points with 4+ {s}", 19, 21, {strain: 4}, kind="rebid")
                if jump:
                    return Meaning(f"Jump raise — 16–18 points, 4+ {s}, invites game", 16, 18, {strain: 4},
                                   kind="rebid")
                return Meaning(f"Raise — 12–15 points, 4+ {s}", 12, 15, {strain: 4}, kind="rebid")
            return Meaning(f"Second suit — 4+ {s}", 12, 21, {strain: 4}, kind="rebid")
    else:
        if not our_side:  # ----------------------------------------------- overcall / advance a double
            if any(c["call"] == "X" and c["seat"] == partner(seat) for c in prev):
                if strain == "N":
                    return Meaning("Answers the double — 6–10 HCP, stopper in their suit", 6, 10, kind="advance")
                if jump:
                    return Meaning(f"Answers the double with a jump — 9–11 HCP, 4+ {s}", 9, 11, {strain: 4},
                                   kind="advance")
                return Meaning(f"Answers the double — 0–8 HCP, longest unbid suit ({s})", 0, 8, {strain: 4},
                               kind="advance")
            if strain == "N" and level == 1:
                return Meaning("1NT overcall — 15–18 HCP, balanced, stopper in their suit", 15, 18,
                               balanced=True, kind="overcall")
            if jump and strain != "N":
                return Meaning(f"Weak jump overcall — 5–10 HCP, 6+ {s}", 5, 10, {strain: 6}, kind="overcall")
            lo = 8 if level == 1 else 10
            return Meaning(f"Overcall — {lo}–16 HCP, 5+ {s}", lo, 16, {strain: 5}, kind="overcall")
        if pards and not mine and strain == pards[-1][1][1]:
            return Meaning(f"Raises partner's overcall — 8+ points, 3+ {s}", 8, 37, {strain: 3}, kind="advance")
    # ------------------------------------------------------------------ anything else
    if level >= 6:
        return Meaning(f"Slam — bids {level} {('no-trump' if strain == 'N' else s)}: needs {level + 6} tricks",
                       kind="slam")
    if is_game(level, strain):
        return Meaning(f"To play — a game contract in {s}", kind="game")
    if strain == "N":
        return Meaning(f"Natural — {level}NT, balanced with their suits stopped", kind="natural")
    return Meaning(f"Natural — shows {s}, competing for the contract", suits={strain: 4}, kind="natural")


def explain_all(calls) -> list[str]:
    return [describe(calls[:i], c["seat"], c["call"]).text for i, c in enumerate(calls)]


def shown(calls, seat: int) -> Meaning:
    """Everything ``seat``'s calls have promised so far (strength floor, suit lengths)."""
    agg = Meaning("", lo=0, hi=37)
    for i, c in enumerate(calls):
        if c["seat"] != seat:
            continue
        m = describe(calls[:i], seat, c["call"])
        if m.kind == "pass" and not any(is_bid(x["call"]) and x["seat"] == seat for x in calls[:i]):
            agg.hi = min(agg.hi, 11)  # passed without opening/overcalling
            continue
        agg.lo = max(agg.lo, m.lo)
        if m.kind != "pass":
            agg.hi = min(agg.hi, m.hi) if m.hi >= agg.lo else agg.hi
        agg.balanced = agg.balanced or m.balanced
        for st, n in m.suits.items():
            agg.suits[st] = max(agg.suits.get(st, 0), n)
    return agg


# ===================================================================== bidding

def choose_call(hand, seat: int, calls) -> tuple[str, str]:
    """(call, plain-English reason). Always legal."""
    legal = legal_calls(calls, seat)
    try:
        call = _choose(Eval(hand), seat, calls, set(legal))
    except Exception:  # a robot must never wedge the table
        call = "P"
    if call not in legal:
        call = "P"
    if call == "P":
        return call, _pass_reason(Eval(hand), seat, calls)
    return call, describe(calls, seat, call).text


def _pass_reason(me: Eval, seat: int, calls) -> str:
    bids = [(c["seat"], c["call"]) for c in calls if is_bid(c["call"])]
    pts = f"{me.hcp} HCP"
    if not bids:
        if me.hcp >= 12:
            return f"Pass — {pts}, but no good opening bid here"
        return f"Pass — {pts} isn't enough to open (you want 12+, or a weak 6-card suit)"
    opener_seat = bids[0][0]
    mine = [b for b in bids if b[0] == seat]
    lb_seat = bids[-1][0]
    if side(lb_seat) == side(seat):
        if opener_seat == partner(seat) and not mine and me.hcp < 6:
            return f"Pass — {pts}: under 6 points, let partner play it"
        return "Pass — happy with your side's contract"
    if not [b for b in bids if side(b[0]) == side(seat)]:
        return f"Pass — {pts} and no 5-card suit worth showing; let them play"
    return "Pass — not worth bidding higher; let them try to make it"


def _choose(me: Eval, seat: int, calls, ok) -> str:
    bids = [(c["seat"], c["call"]) for c in calls if is_bid(c["call"])]
    if not bids:
        return _open(me)
    opener_seat, opening = bids[0]
    mine = [b for b in bids if b[0] == seat]
    our = [b for b in bids if side(b[0]) == side(seat)]
    pard_last = next((c["call"] for c in reversed(calls) if c["seat"] == partner(seat)), None)

    if side(opener_seat) == side(seat):
        if opener_seat == partner(seat) and not mine:
            return _respond(me, seat, calls, opening, ok)
        if opener_seat == seat and len(mine) == 1 and pard_last and is_bid(pard_last):
            r = _rebid(me, seat, calls, opening, pard_last, ok)
            if r:
                return r
        return _captain(me, seat, calls, ok)
    if not our:
        if pard_last == "X":
            return _advance_double(me, seat, calls, ok)
        if not mine:
            r = _overcall(me, seat, calls, ok)
            if r:
                return r
            return "P"
    pard_bids = [b for b in bids if b[0] == partner(seat)]
    if pard_bids and not mine and len(our) == len(pard_bids):
        r = _advance_overcall(me, seat, calls, pard_bids[0][1], ok)
        if r:
            return r
    return _captain(me, seat, calls, ok)


def _open(me: Eval) -> str:
    if me.balanced and 15 <= me.hcp <= 17:
        return "1N"
    if me.balanced and 20 <= me.hcp <= 21:
        return "2N"
    if me.hcp >= 12 or (me.hcp >= 10 and me.rule20):
        if me.len["S"] >= 5 and me.len["S"] >= me.len["H"]:
            return "1S"
        if me.len["H"] >= 5:
            return "1H"
        if me.len["D"] >= 4 and me.len["D"] >= me.len["C"]:
            return "1D"
        return "1C"
    if 5 <= me.hcp <= 10:
        s = me.longest
        if me.len[s] >= 7:
            return f"3{s}"
        if me.len[s] == 6:
            return f"2{s}"
    return "P"


def _respond(me: Eval, seat, calls, opening, ok) -> str:
    ol, os_ = int(opening[0]), opening[1]
    pts = me.hcp
    major = max(MAJORS, key=lambda m: (me.len[m], m == "S"))
    if opening == "1N":
        if pts <= 7:
            for s in ("S", "H", "D"):
                if me.len[s] >= 5:
                    return f"2{s}"
            return "P"
        if pts <= 9:
            return "2N"
        if pts <= 17:
            if me.len[major] >= 6:
                return f"4{major}"
            if me.len[major] >= 5:
                return f"3{major}"
            return "3N"
        return "6N"
    if opening == "2N":
        if pts >= 5:
            return f"4{major}" if me.len[major] >= 6 else "3N"
        return "P"
    if ol >= 2:
        if os_ in MAJORS and me.len[os_] >= 3 and pts >= 15:
            return f"4{os_}"
        if pts >= 18 and me.balanced:
            return "3N"
        return "P"
    # partner opened one of a suit
    if os_ in MAJORS and me.len[os_] >= 3:
        sp = me.support_points(os_)
        if sp >= 13:
            return f"4{os_}"
        if sp >= 10 and me.len[os_] >= 4:
            return f"3{os_}"
        if sp >= 6:
            return f"2{os_}"
        return "P"
    if pts < 6:
        return "P"
    fours = [m for m in ("H", "S") if me.len[m] >= 4 and f"1{m}" in ok]
    if fours:
        if len(fours) == 2:
            return "1S" if me.len["S"] > me.len["H"] else "1H"
        return f"1{fours[0]}"
    if os_ == "C" and me.len["D"] >= 4 and "1D" in ok and pts <= 12:
        return "1D"
    if os_ in "CD" and me.len[os_] >= 5:
        if pts <= 9:
            return f"2{os_}"
        if pts <= 12:
            return f"3{os_}"
    if pts <= 9 and "1N" in ok:
        return "1N"
    if me.balanced or pts <= 9:
        if 11 <= pts <= 12:
            return "2N"
        if 13 <= pts <= 15:
            return "3N"
    if pts >= 10:
        for s in sorted("SHDC", key=lambda x: -me.len[x]):
            if s != os_ and me.len[s] >= (5 if s == "H" else 4):
                c = cheapest(calls, s)
                if c and int(c[0]) <= 2:
                    return c
        return "3N" if pts >= 13 else "2N"
    return "1N" if "1N" in ok else "P"


def _rebid(me: Eval, seat, calls, opening, resp, ok) -> str | None:
    own = opening[1]
    rl, rs = int(resp[0]), resp[1]
    pts = me.dist_points()
    if rs == own:  # partner raised us
        if own in MAJORS:
            if rl == 2:
                return "P" if pts <= 15 else (f"3{own}" if pts <= 18 else f"4{own}")
            if rl == 3:
                return f"4{own}" if pts >= 14 else "P"
            return "P"
        if me.balanced and me.hcp >= (15 if rl == 3 else 18):
            return "3N"
        return "P"
    if rs == "N":
        if rl == 1:
            if me.balanced and me.hcp <= 15:
                return "P"
            if me.hcp >= 18 and me.balanced:
                return "2N"
            if me.len[own] >= 6:
                return cheapest(calls, own)
            for s in "SHDC":
                if s != own and me.len[s] >= 4:
                    c = cheapest(calls, s)
                    if c and int(c[0]) <= 2:
                        return c
            return "P"
        if rl == 2:
            return "3N" if me.hcp >= 14 else "P"
        return "P"
    if opening == "1N" or int(opening[0]) >= 2:
        if opening == "1N" and rl == 3 and rs in MAJORS:
            return f"4{rs}" if me.len[rs] >= 3 else "3N"
        if opening == "1N" and resp == "2N":
            return "3N" if me.hcp >= 16 else "P"
        return "P"
    # partner bid a new suit: forcing
    if me.len[rs] >= 4 and rs in MAJORS or me.len[rs] >= 5:
        sp = me.support_points(rs)
        if is_game(rl + 1, rs) or sp >= 19:
            return f"4{rs}" if rs in MAJORS else "3N"
        if sp >= 16:
            c = f"{rl + 2}{rs}"
            return c if c in ok else cheapest(calls, rs)
        return cheapest(calls, rs)
    if me.balanced:
        if me.hcp >= 18:
            return "3N" if rl == 2 or "2N" not in ok else "2N"
        if "1N" in ok:
            return "1N"
        return "2N" if "2N" in ok else cheapest(calls, own)
    if me.len[own] >= 6:
        c = cheapest(calls, own)
        if me.hcp >= 16 and c:
            jump = f"{int(c[0]) + 1}{own}"
            return jump if jump in ok else c
        return c
    for s in "SHDC":
        if s not in (own, rs) and me.len[s] >= 4:
            c = cheapest(calls, s)
            if c and int(c[0]) <= 2:
                return c
    return cheapest(calls, own)


def _overcall(me: Eval, seat, calls, ok) -> str | None:
    _, their_seat, their = last_bid(calls)
    ts = their[1]
    pts = me.hcp
    if 15 <= pts <= 18 and me.balanced and "1N" in ok and ts != "N" and me.len[ts] >= 2:
        return "1N"
    suits = sorted((s for s in "SHDC" if s != ts and me.len[s] >= 5), key=lambda s: (-me.len[s], s not in MAJORS))
    for s in suits:
        c = cheapest(calls, s)
        if not c:
            continue
        lvl = int(c[0])
        if lvl == 1 and 8 <= pts <= 16:
            return c
        if lvl == 2 and 10 <= pts <= 16:
            return c
    if "X" in ok and int(their[0]) <= 2 and ts != "N":
        others = [s for s in MAJORS if s != ts]
        if pts >= 17 or (pts >= 12 and me.len[ts] <= 2 and all(me.len[s] >= 3 for s in others)):
            return "X"
    if 5 <= pts <= 10:
        for s in suits:
            if me.len[s] >= 6:
                c = cheapest(calls, s)
                if c:
                    jump = f"{int(c[0]) + 1}{s}"
                    if int(jump[0]) <= 3 and jump in ok:
                        return jump
    return None


def _advance_double(me: Eval, seat, calls, ok) -> str:
    bids = [(c["seat"], c["call"]) for c in calls if is_bid(c["call"])]
    theirs = {b[1][1] for b in bids if side(b[0]) != side(seat)}
    rho_bid = calls[-1]["call"] != "P"  # opponent bid after partner's double
    unbid = [s for s in "SHDC" if s not in theirs]
    best = max(unbid, key=lambda s: (me.len[s], s in MAJORS, "CDHS".index(s)))
    pts = me.hcp
    if rho_bid and pts < 6:
        return "P"
    if pts >= 12:
        if best in MAJORS and me.len[best] >= 4 and f"4{best}" in ok:
            return f"4{best}"
        if "3N" in ok:
            return "3N"
    c = cheapest(calls, best)
    if not c:
        return "P"
    if pts >= 9:
        jump = f"{int(c[0]) + 1}{best}"
        if int(jump[0]) <= 3 and jump in ok:
            return jump
    return c


def _advance_overcall(me: Eval, seat, calls, pard_bid, ok) -> str | None:
    s = pard_bid[1]
    pts = me.hcp
    if s != "N" and me.len[s] >= 3 and pts >= 8:
        if s in MAJORS and me.support_points(s) >= 13 and f"4{s}" in ok:
            return f"4{s}"
        c = cheapest(calls, s)
        if c and int(c[0]) <= 3:
            return c
    if pts >= 13 and "3N" in ok:
        return "3N"
    return None


def _captain(me: Eval, seat, calls, ok) -> str:
    """General decision: find our best fit and the right level, or compete/double/pass."""
    pard = shown(calls, partner(seat))
    lb = last_bid(calls)
    ours_on_top = lb is not None and side(lb[1]) == side(seat)
    combined = me.hcp + pard.lo
    fits = [s for s in "SHDC" if me.len[s] + pard.suits.get(s, 0) >= 8]
    fits.sort(key=lambda s: (s not in MAJORS, -(me.len[s] + pard.suits.get(s, 0))))
    best = fits[0] if fits else None
    if best:
        combined = me.support_points(best) + pard.lo
    if combined >= 33:
        target = (6, best or "N")
    elif combined >= 25:
        if best in MAJORS:
            target = (4, best)
        elif best and not me.balanced and combined >= 29:
            target = (5, best)
        else:
            target = (3, "N")
    elif best and combined >= 18:
        c = cheapest(calls, best)
        target = (int(c[0]), best) if c and int(c[0]) <= (3 if me.len[best] + pard.suits.get(best, 0) >= 9 else 2) \
            else None
        if ours_on_top and lb and lb[2][1] == best:
            target = None  # already in our fit
    else:
        target = None

    if ours_on_top:
        cur_l, cur_s = int(lb[2][0]), lb[2][1]
        if target is None:
            return "P"
        tl, ts = target
        if cur_s == ts and cur_l >= tl:
            return "P"
        if is_game(cur_l, cur_s) and not tl >= 6:
            return "P"
    if target is None:
        # Their contract. Double them if we clearly hold the cards.
        if lb and not ours_on_top and "X" in ok:
            tl, ts = int(lb[2][0]), lb[2][1]
            theirs_need = tl + 6
            if (pard.lo >= 10 and me.hcp >= 12 and tl >= 2) or (tl >= 4 and me.hcp >= 13 and
                                                               (ts == "N" or me.len[ts] >= 3)):
                if theirs_need >= 8:
                    return "X"
        return "P"
    tl, ts = target
    bid = f"{tl}{ts}"
    if bid in ok:
        return bid
    c = cheapest(calls, ts)
    if c and int(c[0]) <= tl:
        return c
    return "P"


# ===================================================================== card play

def choose_card(v: dict) -> str:
    """Pick a card for ``v['seat']``.

    v: seat (whose card), hand (that seat's cards), visible ({seat: cards} the
    deciding player can see), trick, tricks, strain, declarer, dummy.
    """
    legal = legal_cards(v["hand"], v["trick"])
    if len(legal) == 1:
        return legal[0]
    try:
        card = _play(v, legal)
    except Exception:
        card = None
    return card if card in legal else min(legal, key=rank)


def _played(v) -> set:
    out = {p["card"] for t in v["tricks"] for p in t["cards"]}
    out |= {p["card"] for p in v["trick"]}
    return out


def _master(card, v, played) -> bool:
    """No card that could still beat it is outstanding outside our side's visible hands."""
    s, r = suit(card), rank(card)
    friends = set()
    for seat, cards in v["visible"].items():
        if side(seat) == side(v["seat"]):
            friends |= set(cards)
    for rk in "AKQJT98765432":
        cand = rk + {"C": "c", "D": "d", "H": "h", "S": "s"}[s]
        if rank(cand) <= r:
            break
        if cand not in played and cand not in friends:
            return False
    return True


def _low(cards):
    return min(cards, key=rank)


def _high(cards):
    return max(cards, key=rank)


def _play(v, legal) -> str:
    trump = None if v["strain"] == "N" else v["strain"]
    trick = v["trick"]
    seat = v["seat"]
    played = _played(v)
    if not trick:
        return _lead(v, legal, trump, played)
    win = trick_winner(trick, v["strain"])
    pard_winning = side(win["seat"]) == side(seat)
    pos = len(trick)
    led = suit(trick[0]["card"])
    following = suit(legal[0]) == led
    winners = sorted((c for c in legal if beats(c, win["card"], trump)), key=rank)
    if following:
        if pard_winning:
            if pos == 3 or _master(win["card"], v, played):
                return _low(legal)
            masters = [c for c in winners if _master(c, v, played)]
            if pos == 2 and masters and rank(win["card"]) < 10:
                return masters[0]
            return _low(legal)
        if pos == 1:  # second hand low — but cover an honour, or win with a sure winner
            if winners and rank(trick[0]["card"]) >= 11:
                return winners[0]
            return _low(legal)
        if not winners:
            return _low(legal)
        if pos == 3:
            return winners[0]
        masters = [c for c in winners if _master(c, v, played)]
        return masters[0] if masters else _high(winners)
    # can't follow suit
    if pard_winning and (pos == 3 or _master(win["card"], v, played)):
        return _discard(legal, trump, v, played)
    if trump:
        ruffs = [c for c in legal if suit(c) == trump and beats(c, win["card"], trump)]
        if ruffs:
            return _low(ruffs)
    return _discard(legal, trump, v, played)


def _discard(legal, trump, v, played) -> str:
    pool = [c for c in legal if suit(c) != trump] or legal
    plain = [c for c in pool if not _master(c, v, played)] or pool
    lens = count_lengths(plain)
    return min(plain, key=lambda c: (rank(c) >= 11, rank(c), -lens[suit(c)]))


def _lead(v, legal, trump, played) -> str:
    seat = v["seat"]
    hand = legal
    lens = count_lengths(hand)
    if not v["tricks"] and seat == (v["declarer"] + 1) % 4:
        return _opening_lead(hand, trump)
    declaring = side(seat) == side(v["declarer"])
    other = v["visible"].get(partner(seat), []) if declaring else []
    if declaring and trump:
        ours = sum(1 for c in hand if suit(c) == trump) + sum(1 for c in other if suit(c) == trump)
        gone = sum(1 for c in played if suit(c) == trump)
        if 13 - ours - gone > 0:
            trumps = sorted((c for c in hand if suit(c) == trump), key=rank, reverse=True)
            if trumps:
                return trumps[0] if _master(trumps[0], v, played) else trumps[-1]
    masters = [c for c in hand if suit(c) != trump and _master(c, v, played)]
    if masters:
        return max(masters, key=lambda c: (lens[suit(c)], rank(c)))
    if declaring:
        for s in sorted("SHDC", key=lambda x: -lens[x]):
            if s == trump or not lens[s]:
                continue
            if any(suit(c) == s and _master(c, v, played) for c in other):
                return _low([c for c in hand if suit(c) == s])
    else:
        pard = partner(seat)
        for t in v["tricks"]:
            if t["cards"][0]["seat"] == pard:
                s = suit(t["cards"][0]["card"])
                mine = [c for c in hand if suit(c) == s]
                if mine:
                    return _high(mine) if len(mine) <= 2 else _low(mine)
                break
    side_suits = [s for s in "SHDC" if s != trump and lens[s]] or [s for s in "SHDC" if lens[s]]
    s = max(side_suits, key=lambda x: lens[x])
    return _low([c for c in hand if suit(c) == s])


def _opening_lead(hand, trump) -> str:
    lens = count_lengths(hand)
    by = {s: sorted((c for c in hand if suit(c) == s), key=rank, reverse=True) for s in "SHDC"}

    def seq_top(cards):
        if len(cards) >= 2 and rank(cards[0]) >= 11 and rank(cards[0]) - rank(cards[1]) == 1:
            return cards[0]
        return None

    if trump:
        side_suits = [s for s in "SHDC" if s != trump and by[s]]
        for s in side_suits:
            if len(by[s]) >= 2 and by[s][0][0] == "A" and by[s][1][0] == "K":
                return by[s][0]
        for s in side_suits:
            top = seq_top(by[s])
            if top:
                return top
        if lens[trump]:
            singles = [s for s in side_suits if lens[s] == 1 and by[s][0][0] != "A"]
            if singles:
                return by[singles[0]][0]
        doubles = [s for s in side_suits if lens[s] == 2 and by[s][0][0] != "A"]
        if doubles:
            return by[doubles[0]][0]
        safe = [s for s in side_suits if by[s][0][0] != "A"] or side_suits
        if safe:
            s = max(safe, key=lambda x: lens[x])
            cards = by[s]
            return cards[3] if len(cards) >= 4 else cards[-1]
        return by[trump][-1]
    s = max("SHDC", key=lambda x: (lens[x], sum(rank(c) for c in by[x])))
    cards = by[s]
    top = seq_top(cards)
    if top:
        return top
    if len(cards) >= 4:
        return cards[3]
    return cards[0]


__all__ = ["choose_call", "choose_card", "describe", "explain_all", "shown", "Eval", "bid_index"]
