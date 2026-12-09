"""Sovereign's rules as data: terrain, units, techs, tribes, buildings, perks.

Everything tunable lives here so the engine stays about *how* things work and
this file about *how much*. Movement points are stored doubled (a road step
costs 1, open ground 2) so roads can halve costs without fractions.
"""
from __future__ import annotations

VERSION = "sovereign-1"

# ------------------------------------------------------------------ map
# (width, height) of the hex map for each size; index 0 means "pick from the player count".
MAP_SIZES = {1: (11, 11), 2: (14, 14), 3: (18, 18), 4: (22, 22), 5: (27, 27), 6: (32, 32)}
SIZE_NAMES = {0: "Auto", 1: "Tiny", 2: "Small", 3: "Medium", 4: "Large", 5: "Huge", 6: "Massive"}
SIZE_MAX_TRIBES = {1: 3, 2: 4, 3: 6, 4: 8, 5: 8, 6: 8}
AUTO_SIZE = {2: 2, 3: 3, 4: 3, 5: 4, 6: 4, 7: 5, 8: 5}
MAP_TYPES = {0: "Continents", 1: "Pangaea", 2: "Archipelago", 3: "Highlands"}

# terrain codes: g grass, f forest, h hills, m mountain, w shallow water, o ocean
LAND = frozenset("gfhm")
WATER = frozenset("wo")
TERRAIN_NAMES = {"g": "Grassland", "f": "Forest", "h": "Hills", "m": "Mountain", "w": "Shallow water", "o": "Ocean"}
MOVE_COST = {"g": 2, "f": 4, "h": 4, "m": 6, "w": 2, "o": 2}
ROAD_STEP = 1
TERRAIN_DEF = {"g": 1.0, "f": 1.25, "h": 1.5, "m": 1.5, "w": 1.0, "o": 1.0}

RESOURCES = {
    "fruit": {"name": "Fruit", "icon": "🍎"},
    "game": {"name": "Wild game", "icon": "🦌"},
    "grain": {"name": "Grain", "icon": "🌾"},
    "fish": {"name": "Fish", "icon": "🐟"},
    "ore": {"name": "Ore", "icon": "🪨"},
    "lux": {"name": "Gems", "icon": "💎"},
}

# ------------------------------------------------------------------ economy
START_GOLD = 5
CAPITAL_GOLD = 2
POP_TO_GROW = 1  # a city of level L needs L + POP_TO_GROW pop to reach L + 1
STRIKE = 10.0  # damage scale of an attack
COUNTER = 8.0  # damage scale of a counter-attack
FLANK_PER = 0.15  # +15% attack for each other friendly unit next to the target…
FLANK_MAX = 3  # …counting at most three
FORTIFY = 1.25  # a unit that held its ground last turn defends better
CITY_DEF = 1.5
WALLS_DEF = 2.5
FORT_DEF = 2.0
PROMOTE_AT = (3, 7)  # kills needed for the first and second promotion
CROWN_HOLD = 8  # rounds the Crown must be held for a Crown victory
CROWN_GOLD = 3
TECH_BASE = {1: 5, 2: 8, 3: 12}
DIFFUSION = 0.25  # techs a tribe you've met already knows are cheaper
TRUCE_ROUNDS = 3  # after peace is signed, war can't be declared again for this long
PILLAGE_GOLD = 2
LAIR_GOLD = 8
FEAST_BASE = 2  # a feast (+1 pop) costs FEAST_BASE + FEAST_PER × city level
FEAST_PER = 4

# ------------------------------------------------------------------ units
# atk, def, hp, mp (in whole tiles of open ground), range, cost, tech, abilities
UNITS = {
    "warrior": {"name": "Warrior", "icon": "⚔️", "atk": 2, "def": 2, "hp": 10, "mp": 2, "rng": 1, "cost": 2, "tech": None, "ab": ()},
    "scout": {"name": "Scout", "icon": "🧭", "atk": 1, "def": 1, "hp": 8, "mp": 3, "rng": 1, "cost": 3, "tech": "hunting", "ab": ("slip", "nocap", "eyes")},
    "archer": {"name": "Archer", "icon": "🏹", "atk": 2, "def": 1, "hp": 10, "mp": 2, "rng": 2, "cost": 3, "tech": "archery", "ab": ()},
    "rider": {"name": "Rider", "icon": "🐎", "atk": 2, "def": 1, "hp": 10, "mp": 3, "rng": 1, "cost": 3, "tech": "riding", "ab": ("mounted", "skirmish")},
    "spearman": {"name": "Spearman", "icon": "🔱", "atk": 1, "def": 3, "hp": 12, "mp": 2, "rng": 1, "cost": 4, "tech": "bronze", "ab": ("brace",)},
    "mender": {"name": "Mender", "icon": "🩹", "atk": 0, "def": 1, "hp": 8, "mp": 2, "rng": 1, "cost": 4, "tech": "herbalism", "ab": ("mend", "nocap")},
    "swordsman": {"name": "Swordsman", "icon": "🗡️", "atk": 3, "def": 3, "hp": 15, "mp": 2, "rng": 1, "cost": 5, "tech": "ironworking", "ab": ()},
    "knight": {"name": "Knight", "icon": "🏇", "atk": 4, "def": 2, "hp": 15, "mp": 3, "rng": 1, "cost": 7, "tech": "chivalry", "ab": ("mounted", "charge")},
    "catapult": {"name": "Catapult", "icon": "☄️", "atk": 4, "def": 0, "hp": 10, "mp": 1, "rng": 3, "cost": 7, "tech": "mathematics", "ab": ("siege", "setup", "nocap")},
    "galley": {"name": "Galley", "icon": "⛵", "atk": 2, "def": 2, "hp": 10, "mp": 3, "rng": 1, "cost": 4, "tech": "sailing", "ab": ("naval", "nocap")},
    "frigate": {"name": "Frigate", "icon": "🚢", "atk": 3, "def": 2, "hp": 12, "mp": 4, "rng": 2, "cost": 7, "tech": "navigation", "ab": ("naval", "nocap")},
    "champion": {"name": "Champion", "icon": "🛡️", "atk": 5, "def": 4, "hp": 30, "mp": 2, "rng": 1, "cost": 0, "tech": "-", "ab": ("unstoppable",)},
    # tribal uniques (each replaces one base unit for its tribe)
    "shieldbearer": {"name": "Shieldbearer", "icon": "🛡", "atk": 1, "def": 4, "hp": 15, "mp": 2, "rng": 1, "cost": 5, "tech": "bronze", "ab": ("brace",)},
    "horsearcher": {"name": "Horse Archer", "icon": "🏹", "atk": 2, "def": 1, "hp": 10, "mp": 3, "rng": 2, "cost": 4, "tech": "riding", "ab": ("mounted", "skirmish")},
    "reaver": {"name": "Reaver", "icon": "🛶", "atk": 3, "def": 2, "hp": 12, "mp": 4, "rng": 1, "cost": 5, "tech": "sailing", "ab": ("naval", "nocap")},
    "ranger": {"name": "Ranger", "icon": "🎯", "atk": 3, "def": 1, "hp": 10, "mp": 2, "rng": 2, "cost": 4, "tech": "archery", "ab": ()},
    "sage": {"name": "Sage", "icon": "✨", "atk": 0, "def": 2, "hp": 10, "mp": 2, "rng": 1, "cost": 4, "tech": "herbalism", "ab": ("mend", "nocap")},
    "sellsword": {"name": "Sellsword", "icon": "💰", "atk": 3, "def": 2, "hp": 12, "mp": 2, "rng": 1, "cost": 6, "tech": None, "ab": ()},
    "berserker": {"name": "Berserker", "icon": "🪓", "atk": 4, "def": 2, "hp": 14, "mp": 2, "rng": 1, "cost": 6, "tech": "ironworking", "ab": ("frenzy",)},
    "pathfinder": {"name": "Pathfinder", "icon": "🧭", "atk": 1, "def": 1, "hp": 10, "mp": 3, "rng": 1, "cost": 3, "tech": "hunting", "ab": ("slip", "eyes")},
    # the wilds (never trained)
    "wolf": {"name": "Wolf pack", "icon": "🐺", "atk": 2, "def": 1, "hp": 10, "mp": 0, "rng": 1, "cost": 0, "tech": "-", "ab": ("beast", "nocap")},
    "bear": {"name": "Cave bear", "icon": "🐻", "atk": 3, "def": 2, "hp": 16, "mp": 0, "rng": 1, "cost": 0, "tech": "-", "ab": ("beast", "nocap")},
    "titan": {"name": "Crown Titan", "icon": "🗿", "atk": 4, "def": 4, "hp": 30, "mp": 0, "rng": 1, "cost": 0, "tech": "-", "ab": ("beast", "nocap")},
}
TRAINABLE = ("warrior", "scout", "archer", "rider", "spearman", "mender", "swordsman", "knight", "catapult", "galley", "frigate")
ABILITY_TEXT = {
    "slip": "Slips past enemies: ignores zones of control",
    "nocap": "Can't capture cities",
    "eyes": "Sees 2 tiles away",
    "mounted": "Mounted",
    "skirmish": "Skirmish: can keep moving after attacking",
    "brace": "Brace: double strength against mounted units",
    "mend": "Mend: heals every friendly unit next to it",
    "charge": "Charge: +50% attack after moving 2+ tiles this turn",
    "siege": "Siege: +50% attack against cities and forts",
    "setup": "Set-up: can't attack on a turn it moved",
    "naval": "Ship: sails shallow water (and ocean with Navigation)",
    "unstoppable": "Unstoppable: ignores zones of control",
    "frenzy": "Frenzy: +50% attack when below half health",
    "beast": "A beast of the wilds",
}
MEND_HEAL = {"mender": 4, "sage": 6}
PROMOTIONS = {
    "hardened": {"name": "Hardened", "text": "+5 max health and fully healed"},
    "fierce": {"name": "Fierce", "text": "+1 attack"},
    "swift": {"name": "Swift", "text": "+1 move"},
}

# ------------------------------------------------------------------ techs
BRANCHES = {
    "cultivation": {"name": "Cultivation", "icon": "🌾"},
    "wilderness": {"name": "Wilderness", "icon": "🌲"},
    "stone": {"name": "Stone", "icon": "⛰️"},
    "horsemanship": {"name": "Horsemanship", "icon": "🐎"},
    "seafaring": {"name": "Seafaring", "icon": "⚓"},
    "knowledge": {"name": "Knowledge", "icon": "📜"},
}


def _t(name, branch, tier, req, text):
    return {"name": name, "branch": branch, "tier": tier, "req": req, "text": text}


TECHS = {
    "foraging": _t("Foraging", "cultivation", 1, None, "Gather fruit (+1 pop)."),
    "agriculture": _t("Agriculture", "cultivation", 2, "foraging", "Build farms on grain (+2 pop)."),
    "herbalism": _t("Herbalism", "cultivation", 2, "foraging", "Train Menders. All units heal +1 more."),
    "irrigation": _t("Irrigation", "cultivation", 3, "agriculture", "Build mills (+1 pop per farm next to them). Wonder: Verdant Terraces."),
    "festivals": _t("Festivals", "cultivation", 3, "herbalism", "Build temples (+2 pop). Cities can hold feasts: pay gold for +1 pop, once a turn."),
    "hunting": _t("Hunting", "wilderness", 1, None, "Hunt wild game (+1 pop). Train Scouts."),
    "forestry": _t("Forestry", "wilderness", 2, "hunting", "Build lumber camps in forests (+1 pop) or clear forests for gold."),
    "archery": _t("Archery", "wilderness", 2, "hunting", "Train Archers."),
    "carpentry": _t("Carpentry", "wilderness", 3, "forestry", "Build sawmills (+1 pop per lumber camp next to them)."),
    "tracking": _t("Tracking", "wilderness", 3, "archery", "All units see +1 tile and defend ×1.5 in forests. Wonder: Elder Grove."),
    "climbing": _t("Climbing", "stone", 1, None, "Units can climb mountains."),
    "mining": _t("Mining", "stone", 2, "climbing", "Build mines on ore (+1 pop, +1 gold a turn)."),
    "bronze": _t("Bronze Working", "stone", 2, "climbing", "Train Spearmen."),
    "smelting": _t("Smelting", "stone", 3, "mining", "Build forges (+1 gold a turn per mine next to them). Wonder: Iron Citadel."),
    "ironworking": _t("Iron Working", "stone", 3, "bronze", "Train Swordsmen."),
    "riding": _t("Riding", "horsemanship", 1, None, "Train Riders."),
    "roads": _t("Roads", "horsemanship", 2, "riding", "Build roads. Cities linked to your capital by road pay +1 gold."),
    "trade": _t("Trade", "horsemanship", 2, "riding", "Build trade posts on gems (+2 gold a turn)."),
    "chivalry": _t("Chivalry", "horsemanship", 3, "roads", "Train Knights."),
    "banking": _t("Banking", "horsemanship", 3, "trade", "Build markets (+1 gold a turn per building next to them). Wonder: Grand Bazaar."),
    "fishing": _t("Fishing", "seafaring", 1, None, "Catch fish (+1 pop)."),
    "sailing": _t("Sailing", "seafaring", 2, "fishing", "Land units can embark onto shallow water. Train Galleys."),
    "harbors": _t("Harbors", "seafaring", 2, "fishing", "Build harbors (+1 pop, +1 gold a turn)."),
    "navigation": _t("Navigation", "seafaring", 3, "sailing", "Sail the open ocean. Train Frigates."),
    "cartography": _t("Cartography", "seafaring", 3, "harbors", "Reveals every coastline; ships see +1 tile. Wonder: Great Lighthouse."),
    "writing": _t("Writing", "knowledge", 1, None, "Your capital pays +1 gold a turn."),
    "mathematics": _t("Mathematics", "knowledge", 2, "writing", "Train Catapults."),
    "philosophy": _t("Philosophy", "knowledge", 2, "writing", "Techs cost 15% less."),
    "engineering": _t("Engineering", "knowledge", 3, "mathematics", "Build forts (units on them defend ×2)."),
    "statecraft": _t("Statecraft", "knowledge", 3, "philosophy", "+1 gold a turn for every tribe at peace with you. Wonder: Hall of Ages."),
}

# ------------------------------------------------------------------ buildings
# Everything you can do to a tile of your territory. `on`: what must be there.
#   kind "harvest" consumes the resource; "building" stays on the tile.
BUILDS = {
    "gather": {"name": "Gather fruit", "icon": "🍎", "tech": "foraging", "cost": 2, "pop": 1, "on": "fruit", "kind": "harvest"},
    "hunt": {"name": "Hunt", "icon": "🦌", "tech": "hunting", "cost": 2, "pop": 1, "on": "game", "kind": "harvest"},
    "fish": {"name": "Fish", "icon": "🐟", "tech": "fishing", "cost": 2, "pop": 1, "on": "fish", "kind": "harvest"},
    "farm": {"name": "Farm", "icon": "🌾", "tech": "agriculture", "cost": 5, "pop": 2, "on": "grain", "kind": "building"},
    "mine": {"name": "Mine", "icon": "⛏️", "tech": "mining", "cost": 5, "pop": 1, "gold": 1, "on": "ore", "kind": "building"},
    "lumber": {"name": "Lumber camp", "icon": "🪓", "tech": "forestry", "cost": 3, "pop": 1, "on": "forest", "kind": "building"},
    "clear": {"name": "Clear forest", "icon": "🪵", "tech": "forestry", "cost": 0, "gain": 2, "on": "forest", "kind": "clear"},
    "trade": {"name": "Trade post", "icon": "🐪", "tech": "trade", "cost": 6, "gold": 2, "on": "lux", "kind": "building"},
    "mill": {"name": "Mill", "icon": "⚙️", "tech": "irrigation", "cost": 5, "on": "open", "near": "farm", "kind": "building", "one": True},
    "sawmill": {"name": "Sawmill", "icon": "🪚", "tech": "carpentry", "cost": 5, "on": "open", "near": "lumber", "kind": "building", "one": True},
    "forge": {"name": "Forge", "icon": "🔥", "tech": "smelting", "cost": 6, "on": "open", "near": "mine", "kind": "building", "one": True},
    "market": {"name": "Market", "icon": "🏪", "tech": "banking", "cost": 6, "on": "open", "kind": "building", "one": True},
    "temple": {"name": "Temple", "icon": "🏛️", "tech": "festivals", "cost": 7, "pop": 2, "on": "open", "kind": "building", "one": True},
    "harbor": {"name": "Harbor", "icon": "⚓", "tech": "harbors", "cost": 5, "pop": 1, "gold": 1, "on": "shallow", "kind": "building", "one": True},
    "fort": {"name": "Fort", "icon": "🏯", "tech": "engineering", "cost": 5, "on": "open", "kind": "building"},
    "road": {"name": "Road", "icon": "🛤️", "tech": "roads", "cost": 2, "on": "road", "kind": "road"},
}
ADJ_CAP = {"forge": 3, "market": 4}
POP_BUILDINGS = ("farm", "mine", "lumber", "mill", "sawmill", "forge", "trade", "market", "temple", "harbor")

WONDERS = {
    "terraces": {"name": "Verdant Terraces", "icon": "🌺", "tech": "irrigation", "cost": 20, "text": "+1 pop in every city you hold now, and every city you capture later starts with +1 pop."},
    "grove": {"name": "Elder Grove", "icon": "🌳", "tech": "tracking", "cost": 18, "text": "Your units heal +2 more every turn."},
    "citadel": {"name": "Iron Citadel", "icon": "🏰", "tech": "smelting", "cost": 22, "text": "Your units defend ×1.25 inside your borders."},
    "bazaar": {"name": "Grand Bazaar", "icon": "🎪", "tech": "banking", "cost": 20, "text": "+4 gold a turn."},
    "lighthouse": {"name": "Great Lighthouse", "icon": "🗼", "tech": "cartography", "cost": 18, "text": "Ships and embarked units +1 move."},
    "hall": {"name": "Hall of Ages", "icon": "📚", "tech": "statecraft", "cost": 22, "text": "Techs cost 15% less."},
}
WONDER_SCORE = 30

# ------------------------------------------------------------------ city growth
# Choices offered when a city reaches a level (levels 5+ reuse the last list).
PERKS = {
    2: ("workshop", "recruits", "lookout"),
    3: ("walls", "treasury", "granary"),
    4: ("borders", "guild"),
    5: ("champion", "monument"),
}
PERK_INFO = {
    "workshop": {"name": "Workshop", "icon": "🔨", "text": "+1 gold a turn"},
    "recruits": {"name": "Recruits", "icon": "⚔️", "text": "A free Warrior"},
    "lookout": {"name": "Lookout", "icon": "🔭", "text": "The city sees 2 tiles further"},
    "walls": {"name": "Walls", "icon": "🧱", "text": "Units in the city defend ×2.5 (instead of ×1.5)"},
    "treasury": {"name": "Treasury", "icon": "💰", "text": "+6 gold now"},
    "granary": {"name": "Granary", "icon": "🌽", "text": "+2 pop now"},
    "borders": {"name": "Wider borders", "icon": "🗺️", "text": "Territory grows to 2 tiles around the city"},
    "guild": {"name": "Guild hall", "icon": "⚖️", "text": "+2 gold a turn"},
    "champion": {"name": "Champion", "icon": "🛡️", "text": "A free Champion (5 attack, 4 defence, 30 health)"},
    "monument": {"name": "Monument", "icon": "🗽", "text": "+3 gold a turn and +20 score"},
}

# ------------------------------------------------------------------ tribes
TRIBES = {
    "ironpeak": {"name": "Ironpeak", "emblem": "⛰️", "tech": "climbing", "unique": ("spearman", "shieldbearer"),
                 "bias": "hills", "ability": "Stonehold", "text": "Units defend ×1.25 more on hills and mountains. Mines pay +1 gold."},
    "windriders": {"name": "Windriders", "emblem": "🐎", "tech": "riding", "unique": ("rider", "horsearcher"),
                   "bias": "plains", "ability": "Open Sky", "text": "Mounted units +1 move. Horse Archers shoot from the saddle."},
    "tidekin": {"name": "Tidekin", "emblem": "🌊", "tech": "fishing", "unique": ("galley", "reaver"),
                "bias": "coast", "ability": "Sea Legs", "text": "Embark from the start; embarked units +1 move and keep their defence."},
    "greenwardens": {"name": "Greenwardens", "emblem": "🌲", "tech": "hunting", "unique": ("archer", "ranger"),
                     "bias": "forest", "ability": "Woodwalk", "text": "Forests cost 1 move and give ×1.5 defence."},
    "sunscribes": {"name": "Sunscribes", "emblem": "📜", "tech": "writing", "unique": ("mender", "sage"),
                   "bias": "mixed", "ability": "Lore", "text": "Techs cost 20% less."},
    "goldmarch": {"name": "Goldmarch", "emblem": "🪙", "tech": "riding", "unique": ("swordsman", "sellsword"),
                  "bias": "lux", "ability": "Coin", "text": "+4 starting gold, +1 gold a turn in the capital. Sellswords need no tech."},
    "frostfang": {"name": "Frostfang", "emblem": "🐺", "tech": "hunting", "unique": ("swordsman", "berserker"),
                  "bias": "rugged", "ability": "Plunder", "text": "+2 gold per kill, +5 per city taken; pillaging pays double."},
    "hearthbound": {"name": "Hearthbound", "emblem": "🔥", "tech": "foraging", "unique": ("scout", "pathfinder"),
                    "bias": "grain", "ability": "Homesteaders", "text": "Villages you capture start with +1 pop. Pathfinders can capture villages."},
}
TRIBE_IDS = tuple(TRIBES)
COLORS = ("#e8504a", "#3d8bfd", "#3fbf6f", "#f2c230", "#a35cf0", "#ff8c2e", "#1fc7c2", "#ec5fa8")

CAPITAL_NAMES = {
    "ironpeak": "Karrak Hold", "windriders": "Sky Camp", "tidekin": "Saltmere", "greenwardens": "Deepwood",
    "sunscribes": "Lumen", "goldmarch": "Aurum", "frostfang": "Hrimgard", "hearthbound": "Emberhome",
}
_SYL_A = ("Ash", "Bel", "Cor", "Dun", "El", "Fen", "Gal", "Hal", "Ir", "Jor", "Kel", "Lor", "Mar", "Nor", "Or",
          "Pel", "Quel", "Ros", "Sel", "Tor", "Ul", "Val", "Wy", "Yar", "Zan", "Bri", "Cael", "Dra", "Est", "Fal")
_SYL_B = ("ford", "mere", "wick", "holm", "dale", "stead", "brook", "gate", "moor", "fall", "haven", "ridge",
          "watch", "crest", "march", "vale", "reach", "hollow", "barrow", "keep", "spire", "field", "well", "rest")


def unit_for(tribe: str | None, base: str) -> str:
    """The unit a tribe actually trains in place of ``base``."""
    if tribe and TRIBES[tribe]["unique"][0] == base:
        return TRIBES[tribe]["unique"][1]
    return base


def trainable_for(tribe: str | None) -> list:
    return [unit_for(tribe, u) for u in TRAINABLE]


def village_name(rng, taken: set) -> str:
    for _ in range(200):
        n = rng.choice(_SYL_A) + rng.choice(_SYL_B)
        if n not in taken:
            taken.add(n)
            return n
    n = f"Village {len(taken) + 1}"
    taken.add(n)
    return n


def client_rules() -> dict:
    """Static rules the client needs to draw panels (sent once per state)."""
    return {
        "v": VERSION,
        "units": {k: {kk: v[kk] for kk in ("name", "icon", "atk", "def", "hp", "mp", "rng", "cost", "tech")} | {"ab": list(v["ab"])}
                  for k, v in UNITS.items()},
        "ab": ABILITY_TEXT,
        "techs": TECHS,
        "branches": BRANCHES,
        "builds": {k: {kk: v.get(kk) for kk in ("name", "icon", "tech", "cost", "pop", "gold", "gain", "on", "near", "one")}
                   for k, v in BUILDS.items()},
        "wonders": WONDERS,
        "perks": PERK_INFO,
        "promos": PROMOTIONS,
        "tribes": {k: {kk: v[kk] for kk in ("name", "emblem", "tech", "ability", "text")} | {"unique": list(v["unique"])}
                   for k, v in TRIBES.items()},
        "terrain": TERRAIN_NAMES,
        "res": RESOURCES,
        "colors": COLORS,
        "crown_hold": CROWN_HOLD,
    }
