"""Sovereign's rules as data. The engine says *how*; this file says *how much*.

The world is a clock. Worlds sit on five orbits around a dying star, each at
one of ``spokes`` hour-marks. Every round each orbit drifts by a fixed number
of marks, so the whole future sky is known in advance.
"""
from __future__ import annotations

VERSION = "sovereign-orbit-1"

ORBITS = 5
HOME_ORBIT = 3  # 0 is nearest the star; every Throneworld shares this orbit
# Marks each orbit drifts per round, seen from the home orbit (inner orbits run ahead, the outer one lags).
DRIFT = (3, 2, 1, 0, -1)
SPOKES = {2: 12, 3: 12, 4: 12, 5: 15, 6: 18}
# Worlds per orbit as a share of its marks (the home orbit also carries the Throneworlds).
DENSITY = (0.26, 0.34, 0.42, 0.50, 0.42)
LINE_MIN = 3  # this many worlds in line with the star make a conjunction

RESOURCES = ("ore", "ice", "gas")
KINDS = {"ore": "Ore world", "ice": "Ice world", "gas": "Gas world", "throne": "Throneworld"}

COMMANDS = ("harvest", "forge", "sail", "raise", "turn")
PICKS = 2  # commands per round
START_CHARGE = 2
MAX_CHARGE = 4
START_SHIPS = 3
START_STOCK = {"ore": 1, "ice": 1, "gas": 1}
STOCK_CAP = 30

HARVEST_EXTRA = 1  # harvest picks charge + this many worlds
FORGE_EXTRA = 1  # forge builds up to charge + this many ships
SHIP_COST = {"ore": 1}
TURN_COST = {"gas": 1}  # per orbit turned
DOUBLE_AT = 3  # raise and turn do two things from this charge

STRUCTURES = {
    "lens": {"name": "Lens", "cost": {"ice": 2, "gas": 1}, "text": "Counts as one more world of yours in every conjunction."},
    "bastion": {"name": "Bastion", "cost": {"ore": 1, "ice": 1}, "text": "This world defends with 2 extra strength."},
    "siphon": {"name": "Siphon", "cost": {"ore": 1, "gas": 1}, "text": "Pays 1 of this world's resource every round by itself."},
    "gate": {"name": "Gate", "cost": {"gas": 1, "ice": 1}, "text": "Fleets can sail between this world and any other world you hold, however far."},
}
BASTION = 2
MILITIA = 1  # strength every held world defends with, even with no ships
THRONE_MILITIA = 1  # …and a Throneworld this much more
BROKER_BONUS = 2  # extra resources in every Orsa harvest
CINDER_BURN = 3  # radiance Cinder scores per world lost to the star
KORRIN_RAID = 2  # radiance Korrin scores per rival world captured
BANK_RATE = 3  # give this many of one resource to the bank for 1 of another

FINAL_MULT = 2  # the last sky counts double
MANDATE_POINTS = 8
AMBITION_POINTS = 6
EXILE_SHIPS = 2

# rounds in the game -> the rounds at whose end the star swallows its nearest orbit
LENGTHS = {
    8: (4, 6),
    12: (5, 9),
    16: (7, 12),
}

HOUSES = {
    "vael": {"name": "Vael", "title": "the Clockwrights", "text": "Turning the heavens costs you nothing, and you may turn any orbit, even one you hold no world on."},
    "korrin": {"name": "Korrin", "title": "the Reavers", "text": "Your fleets attack with 1 extra strength, and each rival world you capture pays you 2 radiance."},
    "ismere": {"name": "Ismere", "title": "the Wardens", "text": "Every world you hold defends with 1 extra strength."},
    "thessal": {"name": "Thessal", "title": "the Wayfarers", "text": "Your fleets cross between orbits up to 2 marks apart instead of 1, and your Sail moves 1 extra fleet."},
    "orsa": {"name": "Orsa", "title": "the Brokers", "text": "The bank trades 2 for 1 with you, and every Harvest brings 2 extra of whatever you have least of."},
    "cinder": {"name": "Cinder", "title": "the Ashborn", "text": "When the star swallows a world you hold, score 3 radiance and its ships escape to your nearest world."},
    "nocturne": {"name": "Nocturne", "title": "the Veiled", "text": "Rivals can never see how many ships your worlds hold."},
    "halcyon": {"name": "Halcyon", "title": "the Lightwrights", "text": "A Lens costs you only 1 ice."},
}
HOUSE_IDS = tuple(HOUSES)
COLORS = ("#ff5d5d", "#4da3ff", "#4fe0a0", "#ffc94d", "#b98cff", "#ff8fd0")

MANDATES = {
    "warlord": {"name": "Warlord", "text": "Captured the most rival worlds"},
    "architect": {"name": "Architect", "text": "Has the most structures standing"},
    "magnate": {"name": "Magnate", "text": "Has the most resources in hand"},
    "hermit": {"name": "Hermit", "text": "Holds the most worlds on the outermost orbit"},
    "admiral": {"name": "Admiral", "text": "Has the most ships"},
    "ashen": {"name": "Ashen", "text": "Lost the most worlds to the star"},
    "collector": {"name": "Collector", "text": "Holds the most full sets of ore, ice and gas worlds"},
    "clockwright": {"name": "Clockwright", "text": "Turned the heavens the most times"},
}

WORLD_NAMES = (
    "Vesk", "Oru", "Tamm", "Cael", "Ysil", "Brann", "Dovre", "Elia", "Fenn", "Gorse", "Hald", "Iskra", "Jorn", "Kesh",
    "Lyr", "Moru", "Naxa", "Ophir", "Pell", "Quill", "Rhoda", "Sable", "Tarn", "Ulm", "Vira", "Wren", "Xanth", "Yarrow",
    "Zephra", "Aster", "Bexley", "Corvo", "Dusk", "Ember", "Farrow", "Gale", "Hollow", "Ink", "Juno", "Kite", "Lumen",
    "Marrow", "Nerys", "Osprey", "Pyre", "Rook", "Sorrel", "Thorn", "Umber", "Vesper",
)


DIM_GIFT = 2  # the House with the least radiance gets this much of its scarcest resource each round


def tri(n: int) -> int:
    """Radiance for a strength of ``n`` in one conjunction: the first world pays 1, the second 2, the third 3…"""
    return n * (n + 1) // 2


def client_rules() -> dict:
    """The static tables the browser needs, sent once when it asks."""
    return {
        "v": VERSION, "orbits": ORBITS, "home": HOME_ORBIT, "drift": list(DRIFT), "line": LINE_MIN,
        "resources": list(RESOURCES), "kinds": KINDS, "commands": list(COMMANDS), "picks": PICKS,
        "max_charge": MAX_CHARGE, "harvest_extra": HARVEST_EXTRA, "forge_extra": FORGE_EXTRA,
        "ship_cost": SHIP_COST, "turn_cost": TURN_COST, "double_at": DOUBLE_AT, "structures": STRUCTURES,
        "bastion": BASTION, "militia": MILITIA, "throne_militia": THRONE_MILITIA, "stock_cap": STOCK_CAP,
        "broker_bonus": BROKER_BONUS, "bank": BANK_RATE, "final_mult": FINAL_MULT, "mandate_points": MANDATE_POINTS,
        "ambition_points": AMBITION_POINTS, "houses": HOUSES, "colors": list(COLORS), "mandates": MANDATES,
        "lengths": {str(k): list(v) for k, v in LENGTHS.items()},
    }
