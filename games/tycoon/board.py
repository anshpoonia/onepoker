"""Tycoon, India edition: a 40-space loop through eight states, four railway
stations, two utilities, and the Kismat and Breaking News decks.

The layout, prices and every card are this game's own. Rent and building
costs come from formulas (``base_rent``, ``build_cost``) rather than tables.
Money is in rupees.
"""
from __future__ import annotations

CURRENCY = "₹"
# Saved games record which board they were played on; one from another board
# (e.g. the original 36-space city) cannot be resumed on this one.
BOARD_ID = "india-40"
SALARY = 200  # collected passing (or landing on) Payday
START_CASH = 1500
AUDIT_FINE = 50
AUDIT_SPACE = 10
MARKET_SPACE = 20  # Sunday Bazaar
DIVIDEND_PER_SHARE = 2  # Dalal Street
TAX_RATE = 0.10  # the GST Office takes 10% of your cash
TAX_MIN = 20
SHARES = 10  # every property is split into ten shares
LEVEL_MULT = (1, 5, 15, 40, 50, 60)  # rent × base rent, by building level (5 = tower)
MAX_LEVEL = 5
METRO_RENT = (30, 60, 120, 240)  # by how many stations the landed station's controller controls
UTILITY_MULT = (5, 12)  # dice total × this; 12 if one player controls both

GROUPS = [
    {"name": "Goa", "color": "#1fb5a8"},
    {"name": "Rajasthan", "color": "#e8862a"},
    {"name": "Uttar Pradesh", "color": "#a86b3c"},
    {"name": "West Bengal", "color": "#4a8fe2"},
    {"name": "Tamil Nadu", "color": "#e0457b"},
    {"name": "Karnataka", "color": "#d9b12a"},
    {"name": "Delhi NCR", "color": "#8e5cf0"},
    {"name": "Maharashtra", "color": "#2f9e55"},
]


def _city(name, group, price):
    return {"kind": "lot", "name": name, "group": group, "price": price}


def _station(name):
    return {"kind": "metro", "name": name, "price": 220}


def _utility(name):
    return {"kind": "utility", "name": name, "price": 160}


KISMAT = {"kind": "card", "name": "Kismat", "deck": "fortune"}
NEWS = {"kind": "card", "name": "Breaking News", "deck": "headline"}

SPACES = [
    {"kind": "go", "name": "Payday"},  # 0
    _city("Margao", 0, 60),
    dict(KISMAT),
    _city("Panaji", 0, 80),
    {"kind": "tax", "name": "GST Office"},
    _city("Jodhpur", 1, 110),  # 5
    _station("Howrah Junction"),
    _city("Udaipur", 1, 110),
    dict(NEWS),
    _city("Jaipur", 1, 130),
    {"kind": "audit", "name": "Audit"},  # 10
    _city("Varanasi", 2, 150),
    _city("Agra", 2, 150),
    _utility("Power Grid"),
    _city("Lucknow", 2, 170),
    dict(KISMAT),  # 15
    _city("Darjeeling", 3, 190),
    _station("Chennai Central"),
    _city("Siliguri", 3, 190),
    _city("Kolkata", 3, 210),
    {"kind": "market", "name": "Sunday Bazaar"},  # 20
    _city("Madurai", 4, 230),
    dict(NEWS),
    _city("Coimbatore", 4, 230),
    _city("Chennai", 4, 250),
    {"kind": "exchange", "name": "Dalal Street"},  # 25
    _city("Mysuru", 5, 270),
    _city("Mangaluru", 5, 270),
    _utility("Jal Board"),
    _city("Bengaluru", 5, 290),
    {"kind": "busted", "name": "Income Tax Raid!"},  # 30
    _city("Noida", 6, 310),
    _city("Gurugram", 6, 310),
    dict(NEWS),
    _city("New Delhi", 6, 330),
    _station("Old Delhi Junction"),  # 35
    dict(KISMAT),
    _city("Pune", 7, 370),
    _station("CST Mumbai"),
    _city("Mumbai", 7, 420),
]

N_SPACES = len(SPACES)
BUYABLE = ("lot", "metro", "utility")
PROPS = [i for i, s in enumerate(SPACES) if s["kind"] in BUYABLE]
GROUP_LOTS = {g: [i for i, s in enumerate(SPACES) if s.get("group") == g] for g in range(len(GROUPS))}
METROS = [i for i, s in enumerate(SPACES) if s["kind"] == "metro"]
UTILITIES = [i for i, s in enumerate(SPACES) if s["kind"] == "utility"]


def space_index(name: str) -> int:
    return next(i for i, s in enumerate(SPACES) if s["name"] == name)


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
# Breaking News: the market and the country. Kismat: your own luck.

HEADLINES = [
    {"id": "n1", "text": "Sensex hits a record high! The bank pays every player ₹3 for each share they hold.",
     "do": "dividend_all", "n": 3},
    {"id": "n2", "text": "Budget day: your income tax refund comes through. Collect ₹80.", "do": "money", "n": 80},
    {"id": "n3", "text": "IPL auction fever: every other player pays you ₹20 for match passes.", "do": "each", "n": 20},
    {"id": "n4", "text": "Monsoon floods the roads — wade to the nearest railway station.", "do": "nearest", "kind": "metro"},
    {"id": "n5", "text": "Power cut across the city! Go to the Power Grid.", "do": "move_to", "to": 13},
    {"id": "n6", "text": "Scam exposed on prime time — go straight to Audit.", "do": "audit"},
    {"id": "n7", "text": "A new metro line opens near your plots: the bank pays you ₹15 for every property you control.",
     "do": "per_control", "n": 15},
    {"id": "n8", "text": "Sunday Bazaar pass: the bank's shares are half price for you this turn.", "do": "market"},
    {"id": "n9", "text": "SEBI inquiry! Sell your single most valuable share to the bank (at half its value).",
     "do": "sebi"},
    {"id": "n10", "text": "Merger mania: collect ₹100 for every state you chair.", "do": "chair_bonus", "n": 100},
    {"id": "n11", "text": "Bear market on Dalal Street: pay ₹3 for every share you hold.", "do": "per_share", "n": -3},
    {"id": "n12", "text": "Salary hike! Advance to Payday and collect your salary.", "do": "move_to", "to": 0},
    {"id": "n13", "text": "You throw the party of the year: pay every other player ₹20.", "do": "each", "n": -20},
    {"id": "n14", "text": "Mumbai calling! Advance to Mumbai (collect your salary if you pass Payday).",
     "do": "move_to", "to": 39},
    {"id": "n15", "text": "Index fund payout: collect ₹4 for every state you hold shares in.", "do": "per_district", "n": 4},
    {"id": "n16", "text": "Clean audit report — keep this card to walk out of Audit for free.", "do": "pass"},
    {"id": "n17", "text": "Startup India grant: collect ₹100.", "do": "money", "n": 100},
    {"id": "n18", "text": "Building inspectors are in town: pay ₹25 per house and ₹100 per tower in states you chair.",
     "do": "per_building", "house": 25, "tower": 100},
]

FORTUNES = [
    {"id": "k1", "text": "Your startup got funded on a TV pitch show! Collect ₹150.", "do": "money", "n": 150},
    {"id": "k2", "text": "Traffic challan in Bengaluru: pay ₹50.", "do": "money", "n": -50},
    {"id": "k3", "text": "It's your shaadi! Every other player gives you ₹25 shagun.", "do": "each", "n": 25},
    {"id": "k4", "text": "You won the office cricket pool: collect ₹100.", "do": "money", "n": 100},
    {"id": "k5", "text": "Your phone fell into the Ganga at Varanasi: pay ₹60.", "do": "money", "n": -60},
    {"id": "k6", "text": "Nani sends ₹50 'for sweets'. Collect ₹50.", "do": "money", "n": 50},
    {"id": "k7", "text": "Missed the Rajdhani — pay ₹30 for a tatkal ticket.", "do": "money", "n": -30},
    {"id": "k8", "text": "Dhaba night with the gang and you lost the bet: pay every other player ₹15.",
     "do": "each", "n": -15},
    {"id": "k9", "text": "Your CA gives you a clean chit — keep this card to walk out of Audit for free.", "do": "pass"},
    {"id": "k10", "text": "You forgot to file your ITR. Go to Audit.", "do": "audit"},
    {"id": "k11", "text": "Weekend trip to Goa! Advance to Panaji (collect your salary if you pass Payday).",
     "do": "move_to", "to": 3},
    {"id": "k12", "text": "Lottery ticket! Roll the dice and collect ₹10 × the total.", "do": "lottery"},
    {"id": "k13", "text": "The auto-wala took the long route: move back 3 spaces.", "do": "move_by", "n": -3},
    {"id": "k14", "text": "Ganpati festival donations: pay ₹20 per house and ₹80 per tower in states you chair.",
     "do": "per_building", "house": 20, "tower": 80},
    {"id": "k15", "text": "Diwali bonus from the office: collect ₹120.", "do": "money", "n": 120},
    {"id": "k16", "text": "Catch the next train — go to the nearest railway station.", "do": "nearest", "kind": "metro"},
    {"id": "k17", "text": "Your dividend cheque arrives: collect ₹3 for every share you hold.", "do": "per_share", "n": 3},
    {"id": "k18", "text": "Renovation season: pay ₹40 for every state you chair.", "do": "per_chair", "n": 40},
]

DECKS = {"headline": HEADLINES, "fortune": FORTUNES}

# Classic rules have no shares, so the cards about shares and chairs make way for these.
_CLASSIC = {
    "n1": {"text": "Sensex hits a record high! Your savings do well: collect ₹60.", "do": "money", "n": 60},
    "n7": {"text": "A new metro line opens near your plots: collect ₹10 for every property you own.", "do": "per_control", "n": 10},
    "n8": {"text": "Bandh! Nothing moves today. Pay ₹40 for a taxi home.", "do": "money", "n": -40},
    "n9": {"text": "Onion prices double overnight. Pay ₹45.", "do": "money", "n": -45},
    "n10": {"text": "Tourist season: collect ₹50 for every state you own outright.", "do": "chair_bonus", "n": 50},
    "n11": {"text": "Bear market on Dalal Street: pay ₹75.", "do": "money", "n": -75},
    "n15": {"text": "Your building wins 'cleanest in the ward'. Collect ₹25.", "do": "money", "n": 25},
    "n18": {"text": "Building inspectors are in town: pay ₹25 per house and ₹100 per tower.", "do": "per_building", "house": 25, "tower": 100},
    "k14": {"text": "Ganpati festival donations: pay ₹20 per house and ₹80 per tower.", "do": "per_building", "house": 20, "tower": 80},
    "k17": {"text": "An old fixed deposit matures: collect ₹90.", "do": "money", "n": 90},
    "k18": {"text": "The lift is stuck again. Pay the society ₹40.", "do": "money", "n": -40},
}
CLASSIC_DECKS = {d: [{"id": c["id"], **_CLASSIC.get(c["id"], {k: v for k, v in c.items() if k != "id"})} for c in cards] for d, cards in DECKS.items()}
HOUSES, TOWERS = 32, 12  # all the bank has to sell, in classic rules
BROKERAGE = 100  # what Dalal Street costs you
GST_MOST = 200
DECK_NAMES = {"headline": "Breaking News", "fortune": "Kismat"}


def mortgage(price: int) -> int:
    """What the bank lends on a property: half its price."""
    return price // 2


def interest(price: int) -> int:
    """A tenth of the mortgage, owed when it's paid off or changes hands."""
    return -(-mortgage(price) // 10)


def client_board() -> dict:
    """Static board data for the browser (names, prices, rent tables)."""
    spaces = []
    for s in SPACES:
        row = {"k": s["kind"], "n": s["name"]}
        if "group" in s:
            row["g"] = s["group"]
        if "price" in s:
            row["p"] = s["price"]
            row["sp"] = share_price(s["price"])
            row["bb"] = bank_buyback(s["price"])
            row["m"], row["mi"] = mortgage(s["price"]), interest(s["price"])
        if s["kind"] == "lot":
            base = base_rent(s["price"])
            row["r"] = [base, base * 2] + [base * m for m in LEVEL_MULT[1:]]
            row["b"] = build_cost(s["price"])
        if s["kind"] == "card":
            row["d"] = s["deck"]
        spaces.append(row)
    return {"spaces": spaces, "groups": GROUPS, "metro": list(METRO_RENT), "utility": list(UTILITY_MULT),
            "salary": SALARY, "fine": AUDIT_FINE, "shares": SHARES, "cur": CURRENCY,
            "audit": AUDIT_SPACE, "decks": DECK_NAMES, "brokerage": BROKERAGE, "gst": GST_MOST}
