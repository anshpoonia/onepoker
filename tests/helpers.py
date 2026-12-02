from games.poker.cards import full_deck


def rigged_deck(hole_cards, board, button=0):
    """Build a deck that deals ``hole_cards[i]`` to player index i (seat order)
    and the given five-card ``board``, matching the engine's dealing order:
    hole cards one at a time starting left of the button, burn before each street."""
    n = len(hole_cards)
    deck = [None] * 52
    for k in range(n):
        i = (button + 1 + k) % n
        deck[k] = hole_cards[i][0]
        deck[n + k] = hole_cards[i][1]
    base = 2 * n
    deck[base + 1:base + 4] = board[:3]
    deck[base + 5] = board[3]
    deck[base + 7] = board[4]
    used = {c for c in deck if c}
    assert len(used) == 2 * n + 5, "duplicate cards in rig"
    rest = iter(c for c in full_deck() if c not in used)
    return [c if c else next(rest) for c in deck]


def cards(text):
    return text.split()
