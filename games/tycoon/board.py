"""Tycoon's city: a 36-space loop, seven districts, four metro lines, two
utilities, and the event decks. All names, prices and cards are original.

Prices climb around the board. Rent and building costs come from formulas
(``base_rent``, ``build_cost``) rather than hand-tuned tables.
"""
from __future__ import annotations

SALARY = 200  # collected passing (or landing on) Payday
START_CASH = 1500
AUDIT_FINE = 50
AUDIT_SPACE = 9
MARKET_SPACE = 18
DIVIDEND_PER_SHARE = 2  # the Stock Exchange space
TAX_RATE = 0.10  # the Tax Office takes 10% of your cash
TAX_MIN = 20
SHARES = 10  # every property is split into ten shares
LEVEL_MULT = (1, 5, 15, 40, 50, 60)  # rent × base rent, by building level (5 = tower)
MAX_LEVEL = 5
METRO_RENT = (30, 60, 120, 240)  # by how many lines the landed line's controller controls
UTILITY_MULT = (5, 12)  # dice total × this; 12 if one player controls both

GROUPS = [
    {"name": "Old Docks", "color": "#9a6b43"},
    {"name": "Spice Bazaar", "color": "#e57a2e"},
    {"name": "University", "color": "#3f7fd8"},
    {"name": "Arts Quarter", "color": "#c2409e"},
    {"name": "Riverside", "color": "#22b3a2"},
    {"name": "Harbor", "color": "#3c9c4c"},
    {"name": "Skyline", "color": "#d6a82c"},
]


def _lot(name, group, price):
    return {"kind": "lot", "name": name, "group": group, "price": price}


SPACES = [
    {"kind": "go", "name": "Payday"},  # 0
    _lot("Rope Walk", 0, 70),
    _lot("Fishmarket Row", 0, 90),
    {"kind": "card", "name": "Fortune", "deck": "fortune"},
    {"kind": "metro", "name": "Red Line", "price": 200},
    _lot("Spice Lane", 1, 120),  # 5
    _lot("Copper Street", 1, 120),
    {"kind": "exchange", "name": "Stock Exchange"},
    _lot("Silk Alley", 1, 140),
    {"kind": "audit", "name": "Audit"},  # 9
    _lot("Campus Green", 2, 160),  # 10
    {"kind": "utility", "name": "Power Grid", "price": 150},
    _lot("Library Square", 2, 160),
    _lot("Lab Row", 2, 180),
    {"kind": "card", "name": "Headlines", "deck": "headline"},
    {"kind": "metro", "name": "Blue Line", "price": 200},  # 15
    _lot("Gallery Walk", 3, 200),
    _lot("Theatre Lane", 3, 200),
    {"kind": "market", "name": "Market Day"},  # 18
    _lot("Jazz Corner", 3, 220),
    {"kind": "card", "name": "Fortune", "deck": "fortune"},  # 20
    _lot("Food Hall", 4, 240),
    _lot("Boat Club", 4, 240),
    {"kind": "metro", "name": "Green Line", "price": 200},
    _lot("River Walk", 4, 260),
    {"kind": "tax", "name": "Tax Office"},  # 25
    {"kind": "card", "name": "Headlines", "deck": "headline"},
    {"kind": "busted", "name": "Busted!"},  # 27
    _lot("Pier Nine", 5, 280),
    _lot("Marina Way", 5, 280),
    {"kind": "utility", "name": "Data Center", "price": 150},  # 30
    _lot("Lighthouse Point", 5, 300),
    {"kind": "metro", "name": "Gold Line", "price": 200},
    _lot("Bond Avenue", 6, 340),
    _lot("Crown Hill", 6, 360),
    _lot("Summit Tower", 6, 400),  # 35
]

N_SPACES = len(SPACES)
BUYABLE = ("lot", "metro", "utility")
PROPS = [i for i, s in enumerate(SPACES) if s["kind"] in BUYABLE]
GROUP_LOTS = {g: [i for i, s in enumerate(SPACES) if s.get("group") == g] for g in range(len(GROUPS))}
METROS = [i for i, s in enumerate(SPACES) if s["kind"] == "metro"]
UTILITIES = [i for i, s in enumerate(SPACES) if s["kind"] == "utility"]


def base_rent(price: int) -> int:
    return max(2, round(price * 0.07))


def build_cost(price: int) -> int:
    return max(20, int(round(price / 2 / 10)) * 10)


def share_price(price: int) -> int:
    """What one share costs from the bank (and is worth for net worth)."""
    return -(-price // SHARES)


def bank_buyback(price: int) -> int:
    """What the bank pays you for one share: half its value."""
    return price // SHARES // 2


# ------------------------------------------------------------------ the decks

HEADLINES = [
    {"id": "h1", "text": "Startup boom! The bank pays every player $3 for each share they hold.", "do": "dividend_all", "n": 3},
    {"id": "h2", "text": "Street parade — head to Market Day.", "do": "move_to", "to": MARKET_SPACE},
    {"id": "h3", "text": "Building inspectors are in town: pay $25 per house and $100 per tower in districts you chair.",
     "do": "per_building", "house": 25, "tower": 100},
    {"id": "h4", "text": "Transit strike! Walk to the nearest metro station.", "do": "nearest", "kind": "metro"},
    {"id": "h5", "text": "City grant for small businesses: collect $100.", "do": "money", "n": 100},
    {"id": "h6", "text": "Front-page scandal! Go straight to Audit.", "do": "audit"},
    {"id": "h7", "text": "Your company's stock pops: every other player pays you $20.", "do": "each", "n": 20},
    {"id": "h8", "text": "You sponsor the city marathon: pay every other player $15.", "do": "each", "n": -15},
    {"id": "h9", "text": "Clean audit certificate — keep this card to walk out of Audit for free.", "do": "pass"},
    {"id": "h10", "text": "Tax rebate: collect $60.", "do": "money", "n": 60},
    {"id": "h11", "text": "Heatwave! Power bills soar — move to the nearest utility.", "do": "nearest", "kind": "utility"},
    {"id": "h12", "text": "Back to basics: go to Payday and collect your salary.", "do": "move_to", "to": 0},
    {"id": "h13", "text": "Market jitters: pay $3 for every share you hold.", "do": "per_share", "n": -3},
    {"id": "h14", "text": "Index fund payout: collect $4 for every district you hold shares in.", "do": "per_district", "n": 4},
]

FORTUNES = [
    {"id": "f1", "text": "Your food truck went viral: collect $150.", "do": "money", "n": 150},
    {"id": "f2", "text": "Your phone slipped into the harbor: pay $60.", "do": "money", "n": -60},
    {"id": "f3", "text": "Group trip! Every other player chips in $10 for your ticket.", "do": "each", "n": 10},
    {"id": "f4", "text": "Parking ticket: pay $20.", "do": "money", "n": -20},
    {"id": "f5", "text": "A distant aunt leaves you $100.", "do": "money", "n": 100},
    {"id": "f6", "text": "You sold your old guitar: collect $35.", "do": "money", "n": 35},
    {"id": "f7", "text": "Lost your wallet on the Gold Line: pay $40.", "do": "money", "n": -40},
    {"id": "f8", "text": "Found $20 in an old jacket.", "do": "money", "n": 20},
    {"id": "f9", "text": "Good lawyer — keep this card to walk out of Audit for free.", "do": "pass"},
    {"id": "f10", "text": "You forgot to file your taxes. Go to Audit.", "do": "audit"},
    {"id": "f11", "text": "Hop on the Red Line (collect your salary if you pass Payday).", "do": "move_to", "to": 4},
    {"id": "f12", "text": "Scratch card! Roll the dice and collect $10 × the total.", "do": "lottery"},
    {"id": "f13", "text": "Missed your stop: move back 3 spaces.", "do": "move_by", "n": -3},
    {"id": "f14", "text": "Renovation season: pay $40 for each district you chair.", "do": "per_chair", "n": 40},
]

DECKS = {"headline": HEADLINES, "fortune": FORTUNES}


def client_board() -> dict:
    """Static board data for the browser (names, prices, rent tables)."""
    spaces = []
    for i, s in enumerate(SPACES):
        row = {"k": s["kind"], "n": s["name"]}
        if "group" in s:
            row["g"] = s["group"]
        if "price" in s:
            row["p"] = s["price"]
            row["sp"] = share_price(s["price"])
            row["bb"] = bank_buyback(s["price"])
        if s["kind"] == "lot":
            base = base_rent(s["price"])
            row["r"] = [base, base * 2] + [base * m for m in LEVEL_MULT[1:]]
            row["b"] = build_cost(s["price"])
        if s["kind"] == "card":
            row["d"] = s["deck"]
        spaces.append(row)
    return {"spaces": spaces, "groups": GROUPS, "metro": list(METRO_RENT), "utility": list(UTILITY_MULT),
            "salary": SALARY, "fine": AUDIT_FINE, "shares": SHARES}
