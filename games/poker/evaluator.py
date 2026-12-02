"""Poker hand evaluation.

``evaluate(cards)`` takes 5-7 cards and returns the best five-card hand as a
``HandValue`` whose ``score`` tuple compares correctly with ``<``/``>``/``==``
(category first, then tie-break ranks in order of significance).
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations
from typing import NamedTuple

from felt.cards import RANK_VALUE

HIGH_CARD, PAIR, TWO_PAIR, TRIPS, STRAIGHT, FLUSH, FULL_HOUSE, QUADS, STRAIGHT_FLUSH = range(9)

CATEGORY_NAMES = (
    "High Card",
    "Pair",
    "Two Pair",
    "Three of a Kind",
    "Straight",
    "Flush",
    "Full House",
    "Four of a Kind",
    "Straight Flush",
)

_RANK_NAME = {
    2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight",
    9: "Nine", 10: "Ten", 11: "Jack", 12: "Queen", 13: "King", 14: "Ace",
}


def _plural(v: int) -> str:
    return "Sixes" if v == 6 else _RANK_NAME[v] + "s"


class HandValue(NamedTuple):
    score: tuple
    cards: tuple  # the best five cards
    name: str  # category, e.g. "Full House"
    description: str  # e.g. "Full House, Kings full of Sevens"


def score5(cards) -> tuple:
    """Score exactly five cards. Higher tuples are better hands."""
    ranks = sorted((RANK_VALUE[c[0]] for c in cards), reverse=True)
    flush = len({c[1] for c in cards}) == 1
    counts = Counter(ranks)
    # Groups ordered by (multiplicity, rank) so the significant ranks come first.
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    unique = sorted(counts, reverse=True)

    straight_high = 0
    if len(unique) == 5:
        if unique[0] - unique[4] == 4:
            straight_high = unique[0]
        elif unique == [14, 5, 4, 3, 2]:  # the wheel: A-2-3-4-5
            straight_high = 5

    if straight_high and flush:
        return (STRAIGHT_FLUSH, straight_high)
    if groups[0][1] == 4:
        return (QUADS, groups[0][0], groups[1][0])
    if groups[0][1] == 3 and groups[1][1] == 2:
        return (FULL_HOUSE, groups[0][0], groups[1][0])
    if flush:
        return (FLUSH, *ranks)
    if straight_high:
        return (STRAIGHT, straight_high)
    if groups[0][1] == 3:
        return (TRIPS, groups[0][0], groups[1][0], groups[2][0])
    if groups[0][1] == 2 and groups[1][1] == 2:
        return (TWO_PAIR, groups[0][0], groups[1][0], groups[2][0])
    if groups[0][1] == 2:
        return (PAIR, groups[0][0], groups[1][0], groups[2][0], groups[3][0])
    return (HIGH_CARD, *ranks)


def describe(score: tuple) -> str:
    cat = score[0]
    a = score[1]
    if cat == STRAIGHT_FLUSH:
        return "Royal Flush" if a == 14 else f"Straight Flush, {_RANK_NAME[a]} high"
    if cat == QUADS:
        return f"Four of a Kind, {_plural(a)}"
    if cat == FULL_HOUSE:
        return f"Full House, {_plural(a)} full of {_plural(score[2])}"
    if cat == FLUSH:
        return f"Flush, {_RANK_NAME[a]} high"
    if cat == STRAIGHT:
        return f"Straight, {_RANK_NAME[a]} high"
    if cat == TRIPS:
        return f"Three of a Kind, {_plural(a)}"
    if cat == TWO_PAIR:
        return f"Two Pair, {_plural(a)} and {_plural(score[2])}"
    if cat == PAIR:
        return f"Pair of {_plural(a)}"
    return f"High Card, {_RANK_NAME[a]}"


def category_name(score: tuple) -> str:
    if score[0] == STRAIGHT_FLUSH and score[1] == 14:
        return "Royal Flush"
    return CATEGORY_NAMES[score[0]]


def evaluate(cards) -> HandValue:
    """Best five-card hand out of 5-7 cards."""
    cards = list(cards)
    if not 5 <= len(cards) <= 7:
        raise ValueError("evaluate() needs 5 to 7 cards")
    best_score, best_combo = None, None
    for combo in combinations(cards, 5):
        s = score5(combo)
        if best_score is None or s > best_score:
            best_score, best_combo = s, combo
    ordered = tuple(sorted(best_combo, key=lambda c: RANK_VALUE[c[0]], reverse=True))
    return HandValue(best_score, ordered, category_name(best_score), describe(best_score))


def describe_cards(cards) -> str | None:
    """Human description of whatever a player can see (2 hole cards or more)."""
    cards = list(cards)
    if len(cards) >= 5:
        return evaluate(cards).description
    if not cards:
        return None
    ranks = sorted((RANK_VALUE[c[0]] for c in cards), reverse=True)
    counts = Counter(ranks)
    rank, mult = max(counts.items(), key=lambda kv: (kv[1], kv[0]))
    if mult >= 2:
        return f"Pair of {_plural(rank)}"
    return f"High Card, {_RANK_NAME[ranks[0]]}"
