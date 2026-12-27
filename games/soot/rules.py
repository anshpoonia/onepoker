"""What can be built, what it costs and what it's worth, and the numbers the rest of the game runs on."""
from __future__ import annotations

from .world import HAND, WORKS

VERSION = 1

# Each works: (how many of these you have, £, coal, iron, beer it takes to sell, points, income, points for links beside it,
#              which age: "c" canals only, "r" railways only, "" either; what it holds when built; may it be skipped by developing?)
FIELDS = ("n", "money", "coal", "iron", "beer", "points", "income", "link", "era", "holds", "skip")
_T = {
    "c": [(2, 4, 0, 0, 0, 1, 3, 1, "c", 2, 1), (2, 6, 0, 0, 0, 2, 5, 2, "", 3, 1), (2, 9, 0, 1, 0, 4, 6, 1, "", 4, 1), (1, 12, 0, 1, 0, 7, 6, 2, "", 6, 1)],
    "i": [(1, 6, 1, 0, 0, 2, 3, 1, "c", 4, 1), (2, 8, 1, 0, 0, 5, 3, 1, "", 4, 1), (2, 11, 1, 0, 0, 8, 2, 1, "", 6, 1)],
    "b": [(2, 5, 0, 1, 0, 3, 4, 2, "c", 1, 1), (2, 7, 0, 1, 0, 5, 5, 2, "", 1, 1), (2, 9, 0, 1, 0, 8, 5, 2, "", 1, 1), (1, 10, 0, 2, 0, 11, 5, 2, "r", 1, 1)],
    "m": [(3, 11, 0, 0, 1, 4, 5, 1, "c", 0, 1), (2, 13, 1, 0, 1, 6, 5, 2, "", 0, 1), (3, 15, 1, 1, 1, 10, 3, 1, "", 0, 1), (3, 18, 1, 1, 1, 14, 2, 1, "", 0, 1)],
    "t": [(2, 7, 1, 0, 1, 2, 5, 2, "c", 0, 1), (1, 9, 0, 1, 1, 5, 2, 1, "", 0, 1), (2, 11, 1, 1, 0, 4, 4, 1, "", 0, 1), (1, 8, 0, 1, 1, 3, 7, 1, "", 0, 1),
          (2, 16, 1, 1, 1, 9, 3, 2, "", 0, 1), (2, 19, 2, 1, 2, 14, 5, 1, "", 0, 1)],
    "g": [(2, 13, 1, 0, 1, 8, 4, 1, "", 0, 0), (1, 10, 2, 0, 1, 4, 7, 2, "", 0, 1), (2, 21, 2, 0, 2, 18, 5, 1, "r", 0, 0)],
}
TILES = {k: [dict(zip(FIELDS, row)) for row in rows] for k, rows in _T.items()}  # TILES["m"][0] is a level 1 mill
RAIL_BEER = 2  # a brewery built in the railway age holds twice as much


def full_mat() -> dict[str, list[int]]:
    return {k: [t["n"] for t in rows] for k, rows in TILES.items()}


# ------------------------------------------------------------------ money
START_MONEY = 17
START_INCOME = 10  # where the marker starts: nothing coming in, nothing going out
TOP_INCOME = 99
LOAN = 30
LOAN_COST = 3  # steps of income, for good
WORST = -10


def income(space: int) -> int:
    """What a marker on this space brings in each round. The higher it is, the more it takes to go up another £1."""
    if space <= 10:
        return space - 10
    if space <= 30:
        return (space - 9) // 2
    if space <= 60:
        return 10 + (space - 28) // 3
    return 20 + (space - 57) // 4


def space_for(level: int) -> int:
    """The best space that brings in exactly this much."""
    return max(s for s in range(TOP_INCOME + 1) if income(s) == level)


# ------------------------------------------------------------------ the coal and iron markets
SPACES = {"coal": 14, "iron": 10}  # two at each price, from £1 up
DEAREST = {"coal": 8, "iron": 6}  # with none left, somebody will always sell you one at this
START_MARKET = {"coal": 13, "iron": 8}


def buy_price(k: str, left: int) -> int:
    """What the next cube costs with this many on the market."""
    return 1 + (SPACES[k] - left) // 2 if left else DEAREST[k]


def sell_price(k: str, left: int) -> int:
    """What the market pays for one more (it fills from the dear end)."""
    return 1 + (SPACES[k] - left - 1) // 2


# ------------------------------------------------------------------ links
CANAL = 3
RAIL = 5  # and 1 coal
RAIL_PAIR = 15  # two at once, for 2 coal and 1 beer
LINKS = 14  # each of you has this many to put down in each age

# ------------------------------------------------------------------ who's buying
# "*" buys anything, "" is a shut stall. Stalls are filled from the first 5, 7 or 9 of these.
BUYERS = {2: ["*", "m", "t", "g", ""], 3: ["*", "m", "t", "g", "", "m", ""], 4: ["*", "m", "t", "g", "", "m", "", "t", "*"]}

HOUSES = {  # (name, who runs it, line)
    "crake": ("Crake & Daughters", "Hester Crake", "Started with one barge and a loud voice. Still has the voice."),
    "orme": ("Orme Brothers", "Caleb Orme", "There's only one brother. He won't discuss it."),
    "pell": ("Pell & Company", "Rufus Pell", "Has never paid full price for anything, including the hat."),
    "thorne": ("The Widow Thorne", "Adaline Thorne", "Buried two husbands and three competitors."),
}

ERAS = {"canal": "The canal age", "rail": "The railway age"}
assert set(TILES) == set(WORKS) and HAND == 8
assert [income(s) for s in (0, 10, 11, 12, 13, 30, 31, 60, 61, 97, 99)] == [-10, 0, 1, 1, 2, 10, 11, 20, 21, 30, 30]
