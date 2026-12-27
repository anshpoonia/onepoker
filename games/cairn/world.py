"""Vell, a city lost high in the mountains, and the two stairs that lead down through it.

Six **camps** on the rim of the gorge are known to everybody. Seven **ledges** and four places
in the **gorge** still have to be found, under the mist.

Travel is paid in symbols: ``f`` boots, ``r`` rope, ``b`` mule, ``B`` the balloon. Rope and mule
do for boots as well, and the balloon does for anything.
"""
from __future__ import annotations

DAYS = 5
SYMBOLS = {"f": "boots", "r": "rope", "b": "mule", "B": "balloon"}
HIRE = 2  # what a guide charges for any one symbol you're short of, in coins

# The camps: name, travel for the first berth, travel for the second (three players or more), what it gives, a line of colour.
CAMPS = {
    "q1": ("Goat Market", "f", "ff", [["gain", {"coin": 2}]], "The goats are not for sale. Everything else is, including your hat."),
    "q2": ("Map House", "f", "ff", [["gain", {"league": 2}]], "Maps of streets nobody has walked for a thousand years."),
    "q3": ("Tile Kilns", "f", "rf", [["gain", {"tile": 1, "coin": 1}]], "The kilns are cold. The tiles never lost their blue."),
    "q4": ("Last Tavern", "r", "rf", [["draw", 1], ["banish", 1, "any"]], "Last on the road up, first on the road down."),
    "q5": ("Bell Foundry", "b", "bf", [["gain", {"bronze": 1, "coin": 1}]], "Half a bell still hangs from the crane."),
    "q6": ("Amber Diggings", "rb", "bb", [["gain", {"amber": 1}]], "Mind the holes. Mind the people who dug them."),
}

# Places still to be found, with the travel it takes to get there.
LEDGES = {"t1": "r", "t2": "b", "t3": "ff", "t4": "r", "t5": "b", "t6": "rf", "t7": "bf"}
GORGE = {"d1": "rr", "d2": "bb", "d3": "rb", "d4": "B"}
SPOTS = {**LEDGES, **GORGE}
SITES = (*CAMPS, *SPOTS)
FIND_LEDGE = 3  # leagues to find a place, whatever the day
FIND_GORGE = 6

# What turns out to be there: name, what it gives, a line of colour.
LEDGE_TILES = {
    "bath": ("Bathhouse", [["gain", {"tile": 1, "coin": 1}], ["banish", 1, "any"]], "The spring still runs hot. So does the soap argument, carved on the wall."),
    "court": ("Tiled Court", [["gain", {"tile": 3}]], "A garden, laid out one square at a time."),
    "scales": ("Weighing House", [["gain", {"coin": 2, "league": 2}]], "The scales still settle, very slowly."),
    "arcade": ("Glass Arcade", [["draw", 2], ["gain", {"league": 1}]], "Forty shops, and every window whole."),
    "smelter": ("Coppersmiths", [["gain", {"bronze": 1, "tile": 1}]], "Hammers laid down in a neat line."),
    "puppets": ("Puppet Theatre", [["gain", {"coin": 3}], ["draw", 1]], "The audience is still seated. They're puppets too."),
    "school": ("Schoolroom", [["gain", {"tile": 1, "league": 2}]], "Today's lesson is still on the board."),
    "clocks": ("Clock Loft", [["gain", {"coin": 2, "tile": 1}], ["ready", 1]], "They all stopped at different times."),
    "aviary": ("Stone Aviary", [["gain", {"bronze": 2}]], "Somebody carved every bird they were afraid to forget."),
    "post": ("Post Office", [["gain", {"league": 3}], ["cycle", 1]], "Undelivered. Some of it is addressed to you."),
}
GORGE_TILES = {
    "throne": ("Empty Throne", [["gain", {"amber": 1, "coin": 3}]], "Nobody ever sat on it. That was the point."),
    "library": ("Buried Library", [["gain", {"tile": 2, "league": 1}], ["draw", 2]], "The books are fine. The librarian insists."),
    "furnace": ("Heart Furnace", [["gain", {"bronze": 2, "tile": 1}]], "Warm to the touch, and nobody knows why."),
    "garden": ("Garden of Statues", [["gain", {"amber": 1, "bronze": 1}]], "One fewer than there was yesterday."),
    "nave": ("Whispering Nave", [["gain", {"amber": 1, "tile": 1}], ["banish", 1, "any"]], "Say something kind. It will be repeated."),
    "stars": ("Observatory", [["gain", {"amber": 1, "league": 3}]], "The dome still opens. The stars have moved, and somebody has kept notes."),
}

# ------------------------------------------------------------------ the stairs
# A stair is a set of landings, each on a step (1 is the top). Stepping onto a landing costs what's written there, for
# lamp and log alike. "ways" lists what each landing leads to: always the next step down, never past it.
LAST = 8  # the step the Last Gate is on
STAIRS = {
    "spiral": {
        "name": "The Spiral Stair",
        "about": "Wide, worn and fair to everybody. It splits and joins again.",
        "landings": {
            "a1": (1, {"tile": 1}),
            "b1": (2, {"league": 1, "coin": 1}), "b2": (2, {"tile": 1}),
            "c1": (3, {"tile": 1, "league": 1}), "c2": (3, {"bronze": 1}),
            "d1": (4, {"bronze": 1, "coin": 1}),
            "e1": (5, {"tile": 2}), "e2": (5, {"amber": 1}), "e3": (5, {"bronze": 1, "league": 1}),
            "f1": (6, {"bronze": 1, "tile": 1}), "f2": (6, {"amber": 1, "coin": 1}),
            "g1": (7, {"bronze": 1, "tile": 1, "league": 1}),
            "gate": (8, {"amber": 1, "bronze": 1}),
        },
        "ways": {
            "": ["a1"], "a1": ["b1", "b2"], "b1": ["c1"], "b2": ["c1", "c2"], "c1": ["d1"], "c2": ["d1"], "d1": ["e1", "e2", "e3"],
            "e1": ["f1"], "e2": ["f1", "f2"], "e3": ["f2"], "f1": ["g1"], "f2": ["g1"], "g1": ["gate"], "gate": [],
        },
        "finds": ["b1", "b2", "c1", "c2", "e1", "e2", "e3", "f1", "f2"],
    },
    "twin": {
        "name": "The Twin Stair",
        "about": "Two flights that meet only now and then. Choose your side with care.",
        "landings": {
            "a1": (1, {"coin": 2}), "a2": (1, {"league": 2}),
            "b1": (2, {"tile": 1, "coin": 1}), "b2": (2, {"tile": 1, "league": 1}),
            "c1": (3, {"bronze": 1}), "c2": (3, {"tile": 2}),
            "d1": (4, {"bronze": 1, "tile": 1}), "d2": (4, {"tile": 2, "league": 1}),
            "e1": (5, {"bronze": 1, "coin": 2}), "e2": (5, {"amber": 1}),
            "f1": (6, {"bronze": 2}), "f2": (6, {"amber": 1, "league": 1}),
            "g1": (7, {"amber": 1, "tile": 1}),
            "gate": (8, {"amber": 1, "bronze": 1}),
        },
        "ways": {
            "": ["a1", "a2"], "a1": ["b1"], "a2": ["b2"], "b1": ["c1"], "b2": ["c2", "c1"], "c1": ["d1", "d2"], "c2": ["d2"],
            "d1": ["e1"], "d2": ["e2"], "e1": ["f1"], "e2": ["f2", "f1"], "f1": ["g1"], "f2": ["g1"], "g1": ["gate"], "gate": [],
        },
        "finds": ["b1", "b2", "c1", "c2", "d1", "d2", "e1", "e2", "f1", "f2"],
    },
}

# What each step gives, for the lamp and for the log, and what standing there is worth at the end.
LAMP = {
    1: ([["gain", {"league": 1}]], 1), 2: ([["gain", {"coin": 1}]], 2), 3: ([["draw", 1]], 4), 4: ([["gain", {"tile": 1}]], 6),
    5: ([["banish", 1, "any"]], 8), 6: ([["gain", {"coin": 2}]], 11), 7: ([["draw", 1]], 14), 8: ([], 17),
}
LOG = {
    1: ([["recruit"]], 1), 2: ([["gain", {"coin": 1}]], 2), 3: ([["train"]], 3), 4: ([["recruit"]], 4),
    5: ([["gain", {"bronze": 1}]], 6), 6: ([["train"]], 8), 7: ([["ready", 9]], 10), 8: ([], 13),
}
GATE_RANK = (5, 3, 1, 0)  # extra points for reaching the Last Gate first, second, third…

# Behind the Last Gate: panes of the great mosaic. name, price, points.
PANES = {
    "blue": ("Blue pane", {"tile": 2, "coin": 1}, 4),
    "green": ("Green pane", {"bronze": 1, "tile": 1, "league": 1}, 5),
    "gold": ("Gold pane", {"amber": 1, "bronze": 1, "tile": 1}, 8),
}

# Small things lying on the landings, for the first lamp to come by.
FINDS = {
    "coins": ("A purse", [["gain", {"coin": 2}]]), "reel": ("A surveyor's peg", [["gain", {"league": 2}]]), "tile": ("A loose tile", [["gain", {"tile": 1}]]),
    "ingot": ("A bronze ingot", [["gain", {"bronze": 1}]]), "flask": ("A warm flask", [["banish", 1, "chill"], ["draw", 1]]),
    "map": ("A folded map", [["draw", 1]]), "whistle": ("A brass whistle", [["ready", 1]]),
}
FIND_BAG = ("coins", "coins", "reel", "reel", "tile", "tile", "ingot", "flask", "flask", "map", "map", "whistle")


def ways(stair: str, at: str) -> list[str]:
    """The landings you can step to from this one."""
    return STAIRS[stair]["ways"][at]


def step(stair: str, at: str) -> int:
    return STAIRS[stair]["landings"][at][0] if at else 0


def berths(site: str, n: int) -> list[str]:
    """The travel each berth at a site costs, for a table of n."""
    if site in CAMPS:
        return [CAMPS[site][1], CAMPS[site][2]] if n > 2 else [CAMPS[site][1]]
    return [SPOTS[site]]


def _check() -> None:
    for k, s in STAIRS.items():
        land = s["landings"]
        assert set(s["ways"]) == {"", *land}, k
        seen, todo = {""}, [""]
        while todo:
            at = todo.pop()
            for to in ways(k, at):
                assert land[to][0] - step(k, at) == 1, (k, at, to)
                if to not in seen:
                    seen.add(to)
                    todo.append(to)
        assert seen == {"", *land}, (k, "nobody can get to", set(land) - seen)
        assert all(s["ways"][a] for a in land if a != "gate") and land["gate"][0] == LAST
        assert set(s["finds"]) <= set(land) and len(s["finds"]) <= len(FIND_BAG)
    assert set(LAMP) == set(LOG) == set(range(1, LAST + 1))
    assert len(LEDGE_TILES) >= len(LEDGES) and len(GORGE_TILES) >= len(GORGE)


_check()
