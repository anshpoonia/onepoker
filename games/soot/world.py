"""The Tarrow valley: its towns, the ways between them, and the markets at its edges.

Everything here is data. A town is (name, x, y, plots, line): the plots say which works may
stand there. ``x`` and ``y`` are where it goes on a board 1000 wide and 700 high.
"""
from __future__ import annotations

WORKS = {  # key: (name, plural, what it makes)
    "c": ("Colliery", "collieries", "coal"),
    "i": ("Ironworks", "ironworks", "iron"),
    "b": ("Brewery", "breweries", "beer"),
    "m": ("Mill", "mills", "cloth"),
    "t": ("Toolworks", "toolworks", "tools"),
    "g": ("Glassworks", "glassworks", "glass"),
}
MAKERS = "cib"  # their goods sit on them until somebody uses them
TRADES = "mtg"  # their goods have to be sold at a market

TOWNS = {
    "wet": ("Wetherfell", 118, 98, ["c", "ci"], "Rain, sheep, and whatever is under the sheep."),
    "hag": ("Hagg", 300, 98, ["bm", "c"], "Four streets, five chapels, one very deep hole."),
    "mos": ("Mossgill", 622, 92, ["m", "gt", "bm"], "Soft water. Good for wool, bad for boots."),
    "pik": ("Pikestone", 838, 92, ["i", "ct"], "They dig the hill out at one end and pile it up at the other."),
    "gre": ("Greave", 218, 224, ["c", "it"], "The pit is older than the parish."),
    "loo": ("Loomhurst", 418, 212, ["m", "m", "bg"], "You can hear it from the next valley."),
    "qua": ("Quarrel", 596, 226, ["t", "cg"], "Named after the glass, they say. Nobody believes them."),
    "bra": ("Brack", 776, 234, ["i", "bt", "c"], "Everything here is brown, including the milk."),
    "sta": ("Stannery", 106, 354, ["i", "it", "t"], "The hammers stop on Christmas Day, until noon."),
    "add": ("Addlebridge", 330, 344, ["mt", "t", "i", "bm"], "The biggest town in the valley, and the first to say so."),
    "wit": ("Withy", 532, 358, ["bm", "g"], "Willow, water and gossip."),
    "dun": ("Dunmere", 712, 362, ["g", "bm", "t"], "There used to be a mere."),
    "tam": ("Tamsley", 900, 352, ["mt", "c", "bg"], "Always about to be somebody."),
    "cin": ("Cinderby", 204, 482, ["c", "i", "t"], "The sunsets are magnificent. It isn't the sun."),
    "hob": ("Hob's Cross", 420, 480, ["bt", "c"], "Two roads, two inns, one long argument."),
    "orr": ("Orrin", 614, 492, ["gm", "t", "b"], "They will tell you it was here before the river."),
    "kel": ("Kell", 818, 482, ["c", "gt"], "The seam runs out under the marsh, and so does the road."),
    "sal": ("Sallow", 432, 614, ["bm", "cg"], "Flat, damp and quietly rich."),
    "tar": ("Tarrowmouth", 650, 618, ["m", "gt", "im", "bt"], "Where the river gives up and becomes the sea."),
}
BREWHOUSES = {  # a lone brewery out in the fields. No card names it, and there's only ever one plot
    "mon": ("Monk's Well", 729, 152, ["b"], "The monks are gone. The well isn't."),
    "mal": ("The Old Maltings", 262, 602, ["b"], "Follow the smell."),
}
MARKETS = {  # (name, x, y, stalls, open from this many players, what a buyer's own beer brings with it, line)
    "nor": ("Norrow", 466, 40, 2, 2, ["develop", 1], "Buyers from the north, in good coats."),
    "ket": ("Kettleby Fair", 72, 606, 2, 2, ["money", 6], "Every second Thursday, and all of the first."),
    "wes": ("Westering", 48, 226, 1, 2, ["income", 2], "The road over the hills starts here."),
    "fen": ("Fennmoor", 946, 218, 2, 3, ["points", 3], "They pay late, but they do pay."),
    "gat": ("Saltgate", 880, 612, 2, 4, ["points", 4], "Ships for anywhere, tides permitting."),
}
MARKET_WORTH = 2  # points a link scores for each end that's a market
PLACES = {**TOWNS, **BREWHOUSES, **MARKETS}

# A way between places, and who can use it: "c" canals only, "r" railways only, "b" both. One of them passes three places.
_WAYS = """
nor-hag b, nor-mos b, wes-gre b, wes-sta b, ket-cin b, ket-mal r, fen-bra b, fen-tam b, fen-pik r, gat-tar b, gat-kel b,
wet-hag b, wet-gre b, hag-loo b, hag-gre r, loo-add b, loo-qua b, loo-mos r, mos-qua c, mos-pik b, pik-bra b, qua-mon-bra b, qua-wit b,
bra-dun b, bra-tam r, gre-sta b, gre-add b, sta-cin b, add-cin b, add-hob b, add-wit r, wit-hob b, wit-dun b, wit-orr r,
dun-tam b, dun-orr b, tam-kel b, cin-mal b, mal-sal r, hob-sal b, hob-orr r, orr-tar b, orr-kel r, sal-tar b, kel-tar c
"""
WAYS = {k: (tuple(k.split("-")), era) for k, era in (w.split() for w in _WAYS.replace("\n", " ").split(","))}
WAYS_AT: dict[str, list[str]] = {p: [k for k, (ends, _) in WAYS.items() if p in ends] for p in PLACES}

PLOTS = {f"{t}:{i}": plot for t, row in {**TOWNS, **BREWHOUSES}.items() for i, plot in enumerate(row[3])}
PLOTS_AT = {t: [f"{t}:{i}" for i in range(len(row[3]))] for t, row in {**TOWNS, **BREWHOUSES}.items()}


def town_of(at: str) -> str:
    return at.split(":")[0]


# ------------------------------------------------------------------ cards
ANY_TOWN, ANY_WORKS = "*t", "*w"  # what you get for scouting
WORKS_CARDS = {"c": "c", "i": "i", "b": "b", "g": "g", "mt": "mt"}  # the last one does for either
COPIES = {  # how many of each card, for 2, 3 and 4 players. The far corners only come into it when there are enough of you
    "add": (3, 3, 3), "loo": (2, 2, 2), "sta": (2, 2, 2), "cin": (2, 2, 2), "wit": (2, 2, 2), "dun": (2, 2, 2), "orr": (2, 2, 2),
    "hag": (1, 1, 1), "gre": (1, 1, 1), "qua": (1, 1, 1), "bra": (1, 1, 1), "hob": (1, 1, 1),
    "mos": (0, 2, 2), "pik": (0, 2, 2), "tam": (0, 2, 2), "kel": (0, 1, 1), "wet": (0, 0, 1), "sal": (0, 0, 2), "tar": (0, 0, 3),
    "c": (3, 4, 4), "i": (3, 4, 5), "b": (4, 5, 6), "g": (2, 3, 4), "mt": (8, 11, 12),
}
ROUNDS = {2: 10, 3: 9, 4: 8}  # in each age
HAND = 8


def deck_for(n: int) -> list[str]:
    return [k for k, copies in COPIES.items() for _ in range(copies[n - 2])]


for _n, _r in ROUNDS.items():  # every card gets used, and they run out exactly when the age does
    assert len(deck_for(_n)) == 2 * _n * _r, (_n, len(deck_for(_n)))
