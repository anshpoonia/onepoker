"""Verifiable randomness via per-item salted commitments.

Before any secret is dealt (a shuffled deck, a cup of dice) the server
publishes ``root``: a SHA-256 over one salted hash per item. Once the round
is over it reveals ``{pos, value, salt}`` for every item that was *shown*, so
any client can check those items were fixed before play began, without
leaking the ones nobody saw (folded hands, the rest of the deck).

The salts are 128-bit, so even tiny secrets (a roll of five dice has only
7,776 outcomes) can't be brute-forced from their hashes.
"""
from __future__ import annotations

import hashlib
import secrets


def item_hash(salt: str, value: str) -> str:
    return hashlib.sha256(f"{salt}:{value}".encode()).hexdigest()


# Poker's original name for the same thing.
card_hash = item_hash


def root_of(hashes) -> str:
    return hashlib.sha256("".join(hashes).encode()).hexdigest()


def commit(items) -> tuple[list[str], list[str], str]:
    salts = [secrets.token_hex(16) for _ in items]
    hashes = [item_hash(s, v) for s, v in zip(salts, items)]
    return salts, hashes, root_of(hashes)


def verify(root: str, hashes, revealed) -> bool:
    """``revealed`` is an iterable of dicts with ``pos``, ``salt`` and ``value``
    (or ``card``, for poker reveals)."""
    if root_of(hashes) != root:
        return False
    return all(item_hash(r["salt"], r.get("value", r.get("card"))) == hashes[r["pos"]] for r in revealed)
