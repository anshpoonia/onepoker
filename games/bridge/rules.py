"""Contract bridge rules: calls, the auction, tricks and duplicate-style scoring.

Shared by the engine and the robots. Pure functions, no state.

Seats are numbers: 0 North, 1 East, 2 South, 3 West. North–South (side 0)
play against East–West (side 1). Strains: C D H S N (N = no-trump).
Calls: "1C".."7N", "P" (pass), "X" (double), "XX" (redouble).
"""
from __future__ import annotations

from felt.cards import RANK_VALUE

SEATS = "NESW"
SEAT_NAMES = ("North", "East", "South", "West")
STRAINS = "CDHSN"
SYMBOL = {"C": "♣", "D": "♦", "H": "♥", "S": "♠", "N": "NT"}
NAME = {"C": "clubs", "D": "diamonds", "H": "hearts", "S": "spades", "N": "no-trump"}
SUIT_OF = {"c": "C", "d": "D", "h": "H", "s": "S"}
HCP = {"A": 4, "K": 3, "Q": 2, "J": 1}
ALL_BIDS = [f"{level}{s}" for level in range(1, 8) for s in STRAINS]
_BID_INDEX = {b: i for i, b in enumerate(ALL_BIDS)}
TRICK_VALUE = {"C": 20, "D": 20, "H": 30, "S": 30, "N": 30}
DISPLAY_ORDER = "SHDC"


def side(seat: int) -> int:
    return seat % 2


def partner(seat: int) -> int:
    return (seat + 2) % 4


def suit(card: str) -> str:
    return SUIT_OF[card[1]]


def rank(card: str) -> int:
    return RANK_VALUE[card[0]]


def hcp(cards) -> int:
    return sum(HCP.get(c[0], 0) for c in cards)


def lengths(cards) -> dict:
    out = {s: 0 for s in "CDHS"}
    for c in cards:
        out[suit(c)] += 1
    return out


def sort_hand(cards) -> list:
    return sorted(cards, key=lambda c: (DISPLAY_ORDER.index(suit(c)), -rank(c)))


def is_bid(call) -> bool:
    return isinstance(call, str) and call in _BID_INDEX


def bid_index(call: str) -> int:
    return _BID_INDEX[call]


def call_text(call: str) -> str:
    if call == "P":
        return "Pass"
    if call == "X":
        return "Double"
    if call == "XX":
        return "Redouble"
    return f"{call[0]}{SYMBOL[call[1]]}"


def is_game(level: int, strain: str) -> bool:
    return (strain == "N" and level >= 3) or (strain in "HS" and level >= 4) or (strain in "CD" and level >= 5)


# ------------------------------------------------------------------ auction

def last_bid(calls):
    """(index, seat, call) of the last real bid, or None."""
    for i in range(len(calls) - 1, -1, -1):
        if is_bid(calls[i]["call"]):
            return i, calls[i]["seat"], calls[i]["call"]
    return None


def legal_calls(calls, seat: int) -> list:
    out = ["P"]
    lb = last_bid(calls)
    out += ALL_BIDS[bid_index(lb[2]) + 1:] if lb else ALL_BIDS
    nonpass = [c for c in calls if c["call"] != "P"]
    if nonpass:
        last = nonpass[-1]
        theirs = side(last["seat"]) != side(seat)
        if theirs and is_bid(last["call"]):
            out.append("X")
        if theirs and last["call"] == "X":
            out.append("XX")
    return out


def cheapest(calls, strain: str) -> str | None:
    """Cheapest legal bid in ``strain`` right now."""
    lb = last_bid(calls)
    start = bid_index(lb[2]) + 1 if lb else 0
    for b in ALL_BIDS[start:]:
        if b[1] == strain:
            return b
    return None


def auction_state(calls) -> str | None:
    """None while open; "passed" if all four passed; "done" after three passes follow a bid."""
    if len(calls) >= 4 and all(c["call"] == "P" for c in calls):
        return "passed"
    if last_bid(calls) and len(calls) >= 4 and all(c["call"] == "P" for c in calls[-3:]):
        return "done"
    return None


def contract_of(calls) -> dict:
    i, seat, bid = last_bid(calls)
    doubled = 0
    for c in calls[i + 1:]:
        if c["call"] == "X":
            doubled = 1
        elif c["call"] == "XX":
            doubled = 2
    strain = bid[1]
    declarer = next(c["seat"] for c in calls
                    if is_bid(c["call"]) and c["call"][1] == strain and side(c["seat"]) == side(seat))
    return {"level": int(bid[0]), "strain": strain, "doubled": doubled, "declarer": declarer}


def contract_text(c: dict | None) -> str:
    if not c:
        return "Passed out"
    return f"{c['level']}{SYMBOL[c['strain']]}{['', ' doubled', ' redoubled'][c['doubled']]} by {SEAT_NAMES[c['declarer']]}"


# ------------------------------------------------------------------ play

def legal_cards(hand, trick) -> list:
    if trick:
        led = suit(trick[0]["card"])
        follow = [c for c in hand if suit(c) == led]
        if follow:
            return follow
    return list(hand)


def beats(card: str, best: str, trump: str | None) -> bool:
    """Does ``card`` beat the current winning ``best`` card?"""
    s, b = suit(card), suit(best)
    if s == b:
        return rank(card) > rank(best)
    return trump is not None and s == trump


def trick_winner(trick, strain: str) -> dict:
    trump = None if strain == "N" else strain
    best = trick[0]
    for p in trick[1:]:
        if beats(p["card"], best["card"], trump):
            best = p
    return best


# ------------------------------------------------------------------ scoring

def vulnerability(deal_no: int, dealer: int) -> list:
    """Chicago: deal 1 nobody, deals 2–3 the dealer's side, deal 4 both."""
    k = (deal_no - 1) % 4
    if k == 0:
        return [False, False]
    if k == 3:
        return [True, True]
    v = [False, False]
    v[side(dealer)] = True
    return v


def score(level: int, strain: str, doubled: int, vul: bool, tricks: int) -> int:
    """Points for the declaring side (negative: the defenders score that much)."""
    need = level + 6
    mult = (1, 2, 4)[doubled]
    if tricks >= need:
        trick_pts = (40 + 30 * (level - 1) if strain == "N" else TRICK_VALUE[strain] * level) * mult
        total = trick_pts
        total += (500 if vul else 300) if trick_pts >= 100 else 50
        if level == 6:
            total += 750 if vul else 500
        elif level == 7:
            total += 1500 if vul else 1000
        total += (0, 50, 100)[doubled]
        over = tricks - need
        if doubled:
            total += over * (200 if vul else 100) * (1 if doubled == 1 else 2)
        else:
            total += over * TRICK_VALUE[strain]
        return total
    down = need - tricks
    if not doubled:
        return -down * (100 if vul else 50)
    if vul:
        pen = 200 + 300 * (down - 1)
    else:
        pen = 100 + 200 * min(down - 1, 2) + 300 * max(down - 3, 0)
    return -pen * (1 if doubled == 1 else 2)
