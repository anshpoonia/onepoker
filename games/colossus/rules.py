"""Colossus in tables: nations, boards, blueprints, encounters, ambitions, scoring.

Amounts are written as small dicts. ``coins``, ``might``, ``favour``, ``cards`` and
``workers`` mean what they say; ``iron``, ``peat``, ``timber`` and ``grain`` are goods;
``any`` is so many goods of the player's choice; ``refit``, ``raise``, ``build`` and
``enlist`` are that action once, free of charge.
"""
from __future__ import annotations

VERSION = 1
GOODS = ("iron", "peat", "timber", "grain")
MAX_MIGHT, MAX_FAVOUR, MAX_WORKERS, STARS_TO_END = 16, 18, 8, 6
DIAL = 7  # the most might anyone can put into one battle

# ---------------------------------------------------------------- the four columns
TOPS = ("march", "drill", "barter", "work")
BOTTOMS = ("refit", "raise", "build", "enlist")
COST_IN = {"refit": "peat", "raise": "iron", "build": "timber", "enlist": "grain"}
# where the six cogs start: each makes one part of a top action stronger
COGS = ("march", "wages", "might", "cards", "favour", "work")
# a recruit's lasting reward, whenever you or a neighbour takes that bottom action
PERKS = {"refit": {"might": 1}, "raise": {"coins": 1}, "build": {"favour": 1}, "enlist": {"cards": 1}}
# a recruit's gift on arrival, each kind once
GIFTS = {"might": {"might": 2}, "coins": {"coins": 2}, "favour": {"favour": 2}, "cards": {"cards": 2}}
BUILDINGS = {
    "bell": ("Bell tower", "Whenever you Drill, gain 1 favour."),
    "smithy": ("Smithy", "Whenever you Barter, gain 1 might."),
    "mill": ("Mill", "When you Work, this territory works too, as if one more worker stood here."),
    "depot": ("Depot", "Joins the old railway, for you alone."),
}
STARS = {
    "refit": "All six cogs moved", "raise": "All four walkers raised", "build": "All four buildings built",
    "enlist": "All four recruits enlisted", "workers": "All eight workers out", "ambition": "A secret ambition",
    "battle": "Won a battle", "favour": "Favour at 18", "might": "Might at 16",
}

# order: who goes first. columns: top action -> (bottom action, cost, cogs it can take, coins)
BOARDS = {
    "foundry": {"name": "Foundry", "order": 1, "favour": 3, "coins": 4, "columns": {
        "march": ("build", 3, 1, 1), "drill": ("refit", 3, 1, 3), "barter": ("enlist", 3, 2, 0), "work": ("raise", 4, 2, 2)}},
    "shipyard": {"name": "Ropewalk", "order": 2, "favour": 2, "coins": 5, "columns": {
        "march": ("enlist", 3, 1, 1), "drill": ("raise", 4, 2, 1), "barter": ("refit", 4, 1, 3), "work": ("build", 4, 2, 3)}},
    "parish": {"name": "Parish", "order": 3, "favour": 3, "coins": 4, "columns": {
        "march": ("raise", 3, 1, 0), "drill": ("build", 4, 2, 2), "barter": ("enlist", 3, 1, 2), "work": ("refit", 4, 2, 1)}},
    "wagon": {"name": "Wagon Yard", "order": 4, "favour": 3, "coins": 6, "columns": {
        "march": ("refit", 4, 2, 1), "drill": ("enlist", 4, 2, 2), "barter": ("raise", 3, 1, 3), "work": ("build", 3, 1, 1)}},
    "orchard": {"name": "Orchard", "order": 5, "favour": 4, "coins": 8, "columns": {
        "march": ("build", 4, 2, 1), "drill": ("raise", 3, 1, 1), "barter": ("refit", 3, 1, 0), "work": ("enlist", 3, 2, 2)}},
    "granary": {"name": "Granary", "order": 6, "favour": 4, "coins": 9, "columns": {
        "march": ("enlist", 4, 2, 0), "drill": ("refit", 3, 1, 2), "barter": ("build", 3, 1, 2), "work": ("raise", 4, 2, 3)}},
}

# ---------------------------------------------------------------- six nations ("people" in the code)
# talents: what each of the four walkers teaches your leader and all your walkers.
PEOPLES = {
    "reed": {
        "name": "Fen Republic", "home": "H0", "leader": "Commodore Maren Sedge", "walker": "Heron", "might": 3, "cards": 2,
        "power": ("Eel traps", "When you Work a territory beside a lake, you also gain 1 might."),
        "ford": ("field", "village"),
        "talents": {"ferry": ("Ferry", "Move onto lakes, and off them to any territory beside them."),
                    "mist": ("Mist", "Fight with 2 extra strength on a lake or beside one.")},
        "tale": "A nation of canals and flat-bottomed gunboats. Its Herons wade ashore where nobody thought to dig a trench.",
    },
    "lamp": {
        "name": "Lantern League", "home": "H1", "leader": "Paymaster Osric Tallow", "walker": "Beetle", "might": 2, "cards": 2,
        "power": ("Haggle", "Once a turn, buy one missing good of a cost for $1."),
        "ford": ("village", "woods"),
        "talents": {"caravan": ("Caravan", "Move between home and any villages you control."),
                    "ransom": ("Ransom", "Win a battle and gain $3.")},
        "tale": "Nine merchant cities with one treasury. The League would rather buy a war than fight one, and its Beetles carry the change.",
    },
    "high": {
        "name": "Highfold Cantons", "home": "H2", "leader": "Captain Bryn Carrow", "walker": "Ram", "might": 5, "cards": 3,
        "power": ("Stubborn", "You may use the same column twice running."),
        "ford": ("hills", "field"),
        "talents": {"passes": ("High passes", "Hills you control count as railway stations."),
                    "dugin": ("Dug in", "Fight with 3 extra strength when you're attacked.")},
        "tale": "Mountain militias who have never lost a pass. Slow to mobilise, slower to go home, and the Rams don't back up.",
    },
    "thorn": {
        "name": "Thornwood Crown", "home": "H3", "leader": "Princess Ilse Rowan", "walker": "Stag", "might": 2, "cards": 3,
        "power": ("Old friends", "Your workers can meet strangers too, not only your leader."),
        "ford": ("field", "woods"),
        "talents": {"shortcut": ("Hidden paths", "Move from any woods to other woods that are yours or empty."),
                    "ambush": ("Ambush", "When you attack, the other side may play one card fewer.")},
        "tale": "The oldest throne in the Basin, and it has cousins in every village. Its Stags are in the next wood before the alarm is raised.",
    },
    "ember": {
        "name": "Ember Dominion", "home": "H4", "leader": "Marshal Sable Dray", "walker": "Boar", "might": 2, "cards": 1,
        "power": ("Veterans", "Win a battle and take back half the might you spent, rounded up."),
        "ford": ("hills", "woods"),
        "talents": {"press": ("Press gang", "Before your battles, the enemy loses 1 might and you gain 1."),
                    "order": ("Good order", "Driving workers off a territory costs you no favour.")},
        "tale": "It lost the last war and kept the factories. The Boars were never handed in, only repainted.",
    },
    "wind": {
        "name": "Windward Host", "home": "H5", "leader": "Rider-General Tamsin Vane", "walker": "Hare", "might": 1, "cards": 3,
        "power": ("Long train", "Your leader can carry workers along, as a walker does."),
        "ford": ("hills", "village"),
        "talents": {"signal": ("Signal kites", "Draw a combat card before each of your battles."),
                    "scatter": ("Scatter", "Lose a battle and retreat to the nearest territory you control, not home.")},
        "tale": "A whole nation on the march, artillery and all. By the time you've found its camp, the Hares are in yours.",
    },
}
FORD = ("Ford", "Cross rivers into {0} and {1}.")
STRIDE = ("Long stride", "Your leader and walkers move one space further.")


def talents(people: str) -> list[str]:
    """What a people's four walkers teach, in order."""
    a, b = PEOPLES[people]["talents"]
    return ["ford", a, b, "stride"]


# ---------------------------------------------------------------- combat cards
DECK = [2] * 14 + [3] * 12 + [4] * 9 + [5] * 7

# ---------------------------------------------------------------- blueprints, from inside the Colossus
BLUEPRINTS = {
    "winch": ("Winding gear", {"coins": 1}, {"any": 3}),
    "boiler": ("Great boiler", {"favour": 1}, {"refit": 1}),
    "crane": ("Rib crane", {"coins": 4}, {"build": 1}),
    "leg": ("Spare leg", {"might": 4}, {"raise": 1}),
    "horn": ("Speaking horn", {"coins": 3}, {"enlist": 1}),
    "loom": ("Tendon loom", {"coins": 1}, {"favour": 2, "any": 1}),
    "range": ("Firing range", {"coins": 1}, {"might": 2, "cards": 1}),
    "vault": ("Coin press", {}, {"coins": 2, "might": 1}),
    "seed": ("Seed drawer", {"coins": 1}, {"workers": 1, "grain": 2}),
    "press": ("Plate press", {"might": 1}, {"iron": 2, "timber": 1}),
    "kiln": ("Heart kiln", {"might": 1}, {"peat": 2, "coins": 2}),
    "organ": ("Pipe organ", {"might": 1}, {"favour": 1, "coins": 1, "cards": 1}),
    "maps": ("Map room", {"coins": 1}, {"any": 2, "cards": 1}),
}

# ---------------------------------------------------------------- encounters: (title, picture, story, three answers)
ENCOUNTERS = {
    "bees": ("The hive in the helmet", "hive", "A beekeeper has filled a rusted cockpit with bees, and is far too proud of it to run away.", (
        ("Help carry the combs", {}, {"favour": 1, "grain": 2}),
        ("Buy the lot", {"coins": 2}, {"favour": 1, "any": 3}),
        ("Take the cockpit, bees and all", {"favour": 2}, {"iron": 4}))),
    "ferry": ("Low water", "boat", "The ferry sits on the mud. Its crew are playing cards on the hull and waiting for rain.", (
        ("Tell them the news", {}, {"favour": 1, "coins": 2}),
        ("Pay them to dig instead", {"coins": 2}, {"workers": 2}),
        ("Break the ferry up", {"favour": 2}, {"timber": 5}))),
    "choir": ("Choir practice", "bell", "Eleven children and one goat are rehearsing for a festival nobody has announced.", (
        ("Stay and listen", {}, {"favour": 2}),
        ("Give them a real stage", {"coins": 3}, {"build": 1}),
        ("Borrow the older ones", {"favour": 3}, {"workers": 2, "might": 1}))),
    "wheel": ("The runaway wheel", "wheel", "A walker's drive wheel has rolled through three gardens and come to rest against the inn.", (
        ("Roll it back up", {}, {"favour": 1, "might": 1}),
        ("Pay for the gardens, keep the wheel", {"coins": 2}, {"refit": 1}),
        ("Claim the inn was in the way", {"favour": 3}, {"iron": 3, "coins": 3}))),
    "letters": ("Forty years of post", "letter", "A postmaster is still sorting letters for a town that isn't there any more.", (
        ("Read a few together", {}, {"favour": 1, "cards": 1}),
        ("Hire the postmaster", {"coins": 2}, {"enlist": 1}),
        ("Open the ones with coins in", {"favour": 2}, {"coins": 6}))),
    "orchard": ("Last apples", "tree", "Somebody has to climb the tall tree. Everybody is looking at your boots.", (
        ("Climb it", {}, {"grain": 2, "favour": 1}),
        ("Buy them a ladder", {"coins": 1}, {"favour": 2, "grain": 1}),
        ("Shake it with a walker", {"favour": 2}, {"grain": 3, "timber": 2}))),
    "smoke": ("Smoke on the ridge", "fire", "Charcoal burners, three days without sleep, ask if you'd watch the fire for an hour.", (
        ("Watch the fire", {}, {"peat": 1, "timber": 1, "favour": 1}),
        ("Buy the whole burn", {"coins": 2}, {"peat": 4}),
        ("Send them home and keep it", {"favour": 2}, {"peat": 3, "might": 2}))),
    "duel": ("A matter of honour", "swords", "Two old captains have agreed to a duel but can't agree which war it's about.", (
        ("Hold the coats", {}, {"cards": 1, "coins": 1}),
        ("Buy them both supper", {"coins": 2}, {"might": 3, "favour": 1}),
        ("Sell tickets", {"favour": 2}, {"coins": 4, "cards": 1}))),
    "school": ("One lesson only", "book", "The teacher has one chalk left and thirty pupils who want to know how walkers walk.", (
        ("Draw them a knee joint", {}, {"favour": 2}),
        ("Leave paper and ink", {"coins": 2}, {"favour": 3, "cards": 1}),
        ("Offer the best pupils a trade", {"favour": 1}, {"workers": 1, "coins": 1}))),
    "bridge": ("Half a bridge", "bridge", "It was meant to meet in the middle. The two builders haven't spoken since.", (
        ("Carry a message across", {}, {"favour": 1, "timber": 1, "coins": 1}),
        ("Finish it yourself", {"coins": 3}, {"build": 1}),
        ("Take the planks", {"favour": 2}, {"timber": 4, "coins": 1}))),
    "wolf": ("Something at the sheep", "sheep", "The shepherds say wolf. The tracks say something with rivets.", (
        ("Sit up with the flock", {}, {"favour": 1, "might": 2}),
        ("Set a proper trap", {"coins": 3}, {"raise": 1}),
        ("Requisition the flock", {"favour": 2}, {"grain": 4, "coins": 1}))),
    "kiln": ("The cold kiln", "pot", "A potter's kiln has gone out, with a wedding's worth of plates inside.", (
        ("Get it lit", {}, {"favour": 2}),
        ("Supply good peat, at a price", {"favour": 1}, {"coins": 4}),
        ("Order a new boiler lining", {"coins": 2}, {"refit": 1}))),
    "deserter": ("The deserter", "boot", "Asleep in a hayloft in half a uniform. It isn't a uniform you know.", (
        ("Share your bread", {}, {"favour": 1, "cards": 1}),
        ("Offer pay and dry socks", {"coins": 2}, {"workers": 1, "might": 2}),
        ("Take the map from the coat", {"favour": 2}, {"cards": 3}))),
    "mine": ("Knocking below", "pick", "The old shaft has been shut for years. Something down there is keeping time.", (
        ("Knock back", {}, {"iron": 2, "might": 1}),
        ("Hire a crew to look", {"coins": 2}, {"iron": 4}),
        ("Force the villagers down", {"favour": 3}, {"iron": 3, "workers": 1, "coins": 1}))),
    "market": ("Market day", "scales", "Every stall is selling the same turnip. The mood is competitive.", (
        ("Judge the turnips", {}, {"coins": 2, "grain": 1}),
        ("Clear the stalls", {"coins": 3}, {"any": 5}),
        ("Set the prices", {"favour": 2}, {"coins": 5}))),
    "clock": ("The town clock", "clock", "It has said ten past four since the war. People have learnt to like ten past four.", (
        ("Leave it alone", {}, {"favour": 2}),
        ("Mend it", {"coins": 2}, {"favour": 2, "might": 2}),
        ("Take the works", {"favour": 2}, {"refit": 1}))),
    "singer": ("The tall singer", "horn", "On stilts, in the rain, singing about a machine that wouldn't stop. Nobody has dared to clap.", (
        ("Clap", {}, {"favour": 1, "coins": 1, "cards": 1}),
        ("Hire the singer for your camp", {"coins": 2}, {"enlist": 1}),
        ("Ask where the machine went", {"favour": 1}, {"cards": 2, "iron": 1}))),
    "well": ("A dry well", "well", "The rope is long enough. The bucket comes up with a brass lever in it.", (
        ("Dig with them", {}, {"favour": 1, "peat": 2}),
        ("Pay for a new well", {"coins": 2}, {"favour": 3}),
        ("Pull the lever", {"favour": 1}, {"might": 3}))),
    "fair": ("Strong-arm fair", "flag", "Lift the anvil, win the ham. The anvil has never been lifted. The ham is very old.", (
        ("Try", {}, {"might": 2, "coins": 1}),
        ("Sponsor the ham", {"coins": 2}, {"workers": 1, "favour": 2}),
        ("Lift it with a walker", {"favour": 1}, {"coins": 3, "iron": 1}))),
    "fence": ("The disputed fence", "fence", "Two families, one field, and a fence that moves at night.", (
        ("Hear both sides", {}, {"favour": 1, "grain": 1, "coins": 1}),
        ("Buy the field", {"coins": 2}, {"grain": 4, "favour": 1}),
        ("Keep the fence", {"favour": 1}, {"timber": 3}))),
    "wreck": ("A walker in the ditch", "cog", "Its pilot is sitting on the roof with a kettle. The kettle works. Nothing else does.", (
        ("Have some tea", {}, {"favour": 1, "iron": 1, "coins": 1}),
        ("Tow it home", {"coins": 4}, {"raise": 1}),
        ("Salvage rights", {"favour": 2}, {"iron": 2, "peat": 2, "coins": 1}))),
    "nurse": ("The field hospital", "lantern", "It never closed. It just ran out of soldiers and started on everyone else.", (
        ("Fetch water", {}, {"favour": 2}),
        ("Pay the back wages", {"coins": 3}, {"favour": 4}),
        ("Recruit from the ward", {"favour": 2}, {"workers": 2, "coins": 1}))),
    "kites": ("Kites over the bog", "kite", "Someone out there is sending messages. The reply is very rude.", (
        ("Send a polite one", {}, {"cards": 2}),
        ("Buy the code book", {"coins": 1}, {"cards": 2, "favour": 1}),
        ("Cut the strings", {"favour": 2}, {"cards": 2, "might": 2}))),
    "statue": ("The empty plinth", "plinth", "They have a plinth and no hero. They're not fussy.", (
        ("Suggest the goat", {}, {"favour": 2}),
        ("Pay for a statue of someone kind", {"coins": 2}, {"favour": 3, "coins": 0}),
        ("Pose for it yourself", {"favour": 1}, {"might": 2, "cards": 1}))),
}

# ---------------------------------------------------------------- secret ambitions (the tests are in engine.py)
AMBITIONS = {
    "terminus": ("End of the line", "Control three railway stations at once."),
    "lakeside": ("Lakeside views", "Control five territories beside lakes."),
    "breadbasket": ("Bread basket", "Hold nine or more grain."),
    "stockpile": ("One of everything", "Hold three or more of each good."),
    "quiet": ("The quiet life", "Reach 13 favour without winning a battle."),
    "feared": ("Better feared", "Have 13 might and 3 favour or less."),
    "giant": ("In the giant's hand", "Control the Colossus and two territories touching it."),
    "crowd": ("Safety in numbers", "Have five workers on one territory."),
    "spread": ("Thinly spread", "Control twelve territories."),
    "guests": ("Uninvited guests", "Control three territories in other nations' home valleys."),
    "engineer": ("The engineer", "Move five cogs before raising a walker."),
    "pilgrim": ("No machines", "Raise no walkers, and control the Colossus."),
    "landlord": ("Landlord", "Control three villages."),
    "ironroad": ("Iron road", "Have walkers on three different stations or lakes."),
    "herd": ("The herd", "Have three walkers on one territory."),
    "purse": ("Deep pockets", "Have $20 and nothing left in your stores."),
    "watch": ("The long watch", "Hold eight combat cards."),
    "mason": ("The mason", "Have three buildings touching each other in a row or a cluster."),
    "farflung": ("Far from home", "Have your leader in another nation's home valley."),
    "hermit": ("The hermit", "Control four hills or four woods."),
}

# ---------------------------------------------------------------- the end of the game
# favour up to -> coins per star, per territory, per two goods
TIERS = ((6, 3, 2, 1), (12, 4, 3, 2), (18, 5, 4, 3))
HEART_WORTH = 3  # the Colossus counts as this many territories
SURVEYS = {
    "shore": ("Water rights", "Your buildings beside a lake", (0, 2, 4, 6, 9)),
    "rails": ("Railway town", "Your buildings on a station or next to one", (0, 1, 3, 5, 8)),
    "variety": ("Proper survey", "Kinds of land your buildings stand on", (0, 1, 3, 6, 9)),
    "middle": ("In its shadow", "Your buildings within two spaces of the Colossus", (0, 2, 4, 7, 9)),
    "beyond": ("New ground", "Your buildings outside your home valley", (0, 2, 4, 6, 9)),
    "street": ("High street", "Your longest chain of touching buildings", (0, 1, 4, 7, 10)),
}


def tier(favour: int) -> tuple[int, int, int]:
    return next(t[1:] for t in TIERS if favour <= t[0])
