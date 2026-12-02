"""Cards and decks.

A card is a two-character string: rank then suit, e.g. "As", "Td", "7h".
Shuffling uses the operating system's CSPRNG (``secrets.SystemRandom``).
"""
from __future__ import annotations

import secrets

RANKS = "23456789TJQKA"
SUITS = "shdc"
RANK_VALUE = {r: i + 2 for i, r in enumerate(RANKS)}
SUIT_SYMBOL = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}

_FULL_DECK = tuple(r + s for s in SUITS for r in RANKS)
_SYSTEM_RANDOM = secrets.SystemRandom()


def full_deck() -> list[str]:
    return list(_FULL_DECK)


def shuffled_deck(rng=None) -> list[str]:
    """A freshly shuffled 52-card deck (Fisher-Yates via ``random.shuffle``)."""
    deck = full_deck()
    (rng or _SYSTEM_RANDOM).shuffle(deck)
    return deck


def is_full_deck(cards) -> bool:
    return len(cards) == 52 and sorted(cards) == sorted(_FULL_DECK)


def pretty(card: str) -> str:
    rank = "10" if card[0] == "T" else card[0]
    return rank + SUIT_SYMBOL[card[1]]
