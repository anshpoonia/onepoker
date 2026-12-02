"""Verifiable shuffles via a per-card commitment.

Before any card is dealt the server publishes ``root``, a SHA-256 over 52
salted per-card hashes (one per deck position). After the hand it reveals the
salt for every card that was *shown* (board + tabled hands), so any client can
check those cards sat at those positions since before the deal — without
leaking the cards nobody saw (folded hands, the rest of the deck).
"""
from __future__ import annotations

import hashlib
import secrets


def card_hash(salt: str, card: str) -> str:
    return hashlib.sha256(f"{salt}:{card}".encode()).hexdigest()


def root_of(hashes) -> str:
    return hashlib.sha256("".join(hashes).encode()).hexdigest()


def commit(deck) -> tuple[list[str], list[str], str]:
    salts = [secrets.token_hex(16) for _ in deck]
    hashes = [card_hash(s, c) for s, c in zip(salts, deck)]
    return salts, hashes, root_of(hashes)


def verify(root: str, hashes, revealed) -> bool:
    """``revealed`` is an iterable of dicts with ``pos``, ``card`` and ``salt``."""
    if root_of(hashes) != root:
        return False
    return all(card_hash(r["salt"], r["card"]) == hashes[r["pos"]] for r in revealed)
