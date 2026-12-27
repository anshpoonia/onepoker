"""Everything that's printed on something in Cairn: cards, crew, wardens and masks.

What a thing does is written as a list of steps, and the engine knows how to do each one:

  ["gain", {goods}]            take goods
  ["draw", n]                  draw cards
  ["chill", n]                 catch a chill: a card that's worth -1 and mostly gets in the way
  ["banish", n, "any"|"chill"] remove cards you hold or have played today from the game (optional)
  ["trade", {pay}, {gain}]     swap goods, if you like
  ["either", steps, steps]     one or the other
  ["trek", "rb", n]            send a scout, with these symbols already paid and n leagues off a find
  ["again", "camp"|"mine"]     use a camp, or a place where one of your scouts stands, once more
  ["home"]                     bring a scout home; they can go out again today
  ["settle", n]                settle a warden where one of your scouts stands, for n goods less
  ["buy", "gear"|"relic", n]   buy one, n cheaper
  ["study", "lamp"|"log"|"any", n]  take a step down the stair, for n goods less
  ["ready", n]                 wake crew who have already worked today
  ["recruit"] ["train"]        take on a crew member; make one an old hand
  ["cycle", n]                 put a card down and draw n
  ["borrow"]                   use the effect of a gear card on the wagon
  ["credit", "b"]              a symbol to travel with, this turn only
  ["perk", "gear"|"relic"|"settle"|"study", n]  one such thing costs n less this turn
  ["per", what, {goods}, most] goods for each mask, settled warden or chill you have
  ["extra"]                    one more action this turn
"""
from __future__ import annotations

from .world import GORGE, LEDGES

VERSION = 1
GOODS = ("coin", "league", "tile", "bronze", "amber")
PLURAL = {"coin": "coins", "league": "leagues", "tile": "tiles", "bronze": "bronze", "amber": "amber"}
HAND = 5
SCOUTS = 2
CREW_MAX = 2
ROW = 7  # cards on the traders' wagon: relics on one side of the rope, gear on the other


def relics_on(day: int) -> int:
    """How many of the wagon's cards are relics. The rope moves one card every night."""
    return day + 1


# name, points, travel, quick?, steps, a line of colour
STARTERS = {
    "purse": ("Purse", 0, "f", True, [["gain", {"coin": 1}]], "Light, but it's a start."),
    "chain": ("Surveyor's Chain", 0, "f", True, [["gain", {"league": 1}]], "Sixty-six feet of argument, exactly."),
    "mule": ("Borrowed Mule", 0, "b", True, [["cycle", 1]], "Due back on Tuesday. The mule has other plans."),
}
START_DECK = ("purse", "purse", "chain", "chain", "mule", "chill", "chill")
CHILL = ("Chill", -1, "f", False, [], "The cold gets into you, and it doesn't hurry out.")

# name, price in coins, points, travel, quick?, steps, a line of colour
GEAR = {
    "lantern": ("Storm Lantern", 3, 1, "f", True, [["gain", {"league": 2}]], "Burns upside down, if it must."),
    "knife": ("Clasp Knife", 3, 1, "f", True, [["banish", 1, "any"]], "For rope, cheese and second thoughts."),
    "satchel": ("Oilskin Satchel", 3, 1, "f", True, [["draw", 1], ["gain", {"coin": 1}]], "Dry inside. Mostly."),
    "kettle": ("Tin Kettle", 2, 1, "f", True, [["banish", 1, "chill"], ["draw", 1]], "The best piece of kit in camp."),
    "ladder": ("Rope Ladder", 2, 1, "rr", False, [["trek", "rr", 0]], "Forty rungs. Thirty-eight, now."),
    "saddle": ("Pack Saddle", 2, 1, "bb", False, [["trek", "bb", 0]], "Fits any mule that has already agreed to it."),
    "grapnel": ("Grapnel", 1, 1, "r", True, [["gain", {"coin": 1}]], "Throw it at something you'd like to own."),
    "oats": ("Sack of Oats", 1, 1, "b", True, [["gain", {"league": 1}]], "One mile to the handful."),
    "balloon": ("Patched Balloon", 3, 1, "B", True, [["gain", {"coin": 1}]], "Eleven patches. Twelve, if you count the good one."),
    "chisel": ("Mason's Chisel", 3, 1, "f", False, [["gain", {"tile": 2}]], "Patience, with an edge on it."),
    "helmet": ("Miner's Helmet", 4, 2, "r", False, [["gain", {"bronze": 1, "league": 1}]], "The dent was there when you bought it."),
    "crowbar": ("Crowbar", 3, 1, "r", True, [["trade", {"tile": 1}, {"bronze": 1}]], "Every door is open, eventually."),
    "sieve": ("Amber Sieve", 4, 2, "b", True, [["trade", {"bronze": 1}, {"amber": 1}]], "Shake it long enough and something turns up."),
    "gong": ("Supper Gong", 3, 1, "b", True, [["ready", 1]], "Nobody is ever as tired as they say."),
    "cat": ("Camp Cat", 3, 2, "f", True, [["per", "chill", {"coin": 1}, 2]], "Sits on whoever is coldest."),
    "tripod": ("Brass Tripod", 4, 1, "f", True, [["gain", {"league": 3}]], "Look through this end. No, this end."),
    "drum": ("Big Drum", 2, 1, "f", False, [["settle", 2]], "Things tend to understand it."),
    "flare": ("Signal Flare", 3, 1, "f", False, [["home"], ["draw", 1]], "Red for danger, green for supper."),
    "winch": ("Hand Winch", 3, 1, "r", False, [["again", "camp"]], "Brings the camp to you, one crate at a time."),
    "wax": ("Wax Tablets", 3, 1, "f", False, [["study", "log", 1]], "Everything written here can be taken back."),
    "chart": ("Goatherd's Map", 4, 2, "b", False, [["trek", "f", 2]], "Mostly drawings of goats. The path is behind one of them."),
    "stall": ("Folding Stall", 2, 0, "f", False, [["gain", {"coin": 3}]], "Socks, string, and the occasional crown."),
    "ledger": ("Trader's Ledger", 2, 1, "f", False, [["buy", "gear", 3]], "Sign here. And here. And here."),
    "powder": ("Blasting Powder", 3, 1, "r", False, [["gain", {"bronze": 2}], ["chill", 1]], "Stand further back than that."),
    "soup": ("Hot Soup", 3, 1, "f", True, [["draw", 2]], "Nobody asks what the grey bits are."),
    "gloves": ("Oxhide Gloves", 2, 1, "r", True, [["trade", {"coin": 1}, {"tile": 1}]], "Stiff as boards, and just as warm."),
    "sketch": ("Sketchbook", 3, 3, "f", True, [["gain", {"coin": 1}]], "The city as it was, if you squint."),
    "boots": ("Dry Socks", 4, 1, "f", False, [["home"], ["trek", "f", 0]], "Back in, out again, and a new person altogether."),
}

# name, price in leagues, points, travel, quick?, steps, a line of colour. A relic works at once when you buy it.
# After that, waking it from your hand costs a tile.
RELICS = {
    "bowl": ("Singing Bowl", 3, 1, "f", False, [["gain", {"coin": 2}], ["draw", 1]], "It only knows the one note, but it means it."),
    "eye": ("Glass Eye", 4, 2, "f", False, [["study", "lamp", 2]], "It has seen the bottom of the stair, and blinked."),
    "crown": ("Salt Crown", 5, 2, "B", False, [["gain", {"amber": 1}]], "It dissolves a little on every head."),
    "horn": ("Herder's Horn", 4, 1, "b", False, [["home"], ["gain", {"coin": 1}]], "One long note means come back."),
    "heron": ("Bronze Heron", 5, 2, "b", False, [["gain", {"bronze": 2}]], "Moves when nobody is looking. Never far."),
    "choir": ("Clay Choir", 4, 2, "f", False, [["gain", {"tile": 3}]], "Eleven singers. There's a gap where the tenor was."),
    "dial": ("Moon Dial", 4, 2, "r", False, [["ready", 9], ["gain", {"coin": 1}]], "Tells you what time it ought to be."),
    "violin": ("Frozen Violin", 4, 1, "f", False, [["draw", 3]], "Perfectly in tune with something."),
    "key": ("Key to Nowhere", 4, 2, "r", False, [["again", "mine"]], "Fits every lock. Opens none of them twice."),
    "hand": ("Amber Hand", 4, 2, "f", False, [["trade", {"tile": 1}, {"amber": 1}]], "It's holding on to something. Leave it."),
    "candle": ("Unlit Candle", 4, 2, "f", False, [["study", "log", 2]], "Gives off a very good imitation of light."),
    "mirror": ("Patient Mirror", 4, 2, "f", False, [["borrow"]], "Shows you holding whatever you were just looking at."),
    "stone": ("Stubborn Stone", 3, 1, "r", False, [["settle", 3]], "Whatever it's put on, stays."),
    "donkey": ("Paper Donkey", 4, 1, "bb", False, [["trek", "bb", 1]], "Folded from a letter. It still won't cross water."),
    "storm": ("Bottled Storm", 5, 2, "B", False, [["trek", "BB", 0]], "Do not shake. Do not, in fact, touch."),
    "child": ("Child's Mask", 4, 1, "f", False, [["per", "mask", {"coin": 1}, 4], ["draw", 1]], "The only one that's smiling."),
    "ear": ("Giant's Ear", 4, 2, "f", False, [["per", "warden", {"tile": 1}, 3], ["gain", {"coin": 1}]], "Speak up. It's older than it looks."),
    "comb": ("Regent's Comb", 4, 4, "f", False, [["gain", {"coin": 1}]], "Three strands of silver hair, still in it."),
    "loaf": ("Stone Loaf", 3, 2, "f", False, [["gain", {"tile": 1, "coin": 1}]], "Still warm in the middle, they say."),
    "trout": ("Brass Trout", 3, 1, "b", False, [["gain", {"league": 3}]], "Always faces north, even on a plate."),
    "cracked": ("Cracked Bell", 5, 3, "b", False, [["gain", {"bronze": 1, "coin": 2}]], "Rings only for the person who cracked it."),
    "black": ("Black Lamp", 6, 3, "f", False, [["gain", {"amber": 1}], ["banish", 1, "any"]], "It makes a room darker, but kinder."),
    "clock": ("Sleeping Clock", 5, 2, "f", False, [["extra"], ["draw", 1]], "Wake it, and it's an hour ago."),
    "jar": ("Rain Jar", 3, 1, "f", False, [["banish", 2, "any"]], "Somebody saved this. It must have been good rain."),
    "toll": ("Tollkeeper's Coin", 3, 1, "b", False, [["gain", {"coin": 3}]], "He'll remember you."),
    "quill": ("Endless Quill", 5, 2, "f", False, [["study", "any", 2], ["gain", {"league": 1}]], "It will finish your sentences, if you let it."),
}
CARDS = {**{k: (v[0], v[1], v[2], v[3], v[4], v[5]) for k, v in STARTERS.items()}, "chill": CHILL,
         **{k: (v[0], v[2], v[3], v[4], v[5], v[6]) for k, v in {**GEAR, **RELICS}.items()}}  # key -> name, points, travel, quick, steps, line


def kind(card: str) -> str:
    return "gear" if card in GEAR else "relic" if card in RELICS else "chill" if card == "chill" else "start"


# name, what they do once a day as a green hand, and as an old hand, a line of colour. Crew always work quickly.
CREW = {
    "cook": ("Marrow, the cook", [["gain", {"coin": 1}]], [["gain", {"coin": 2}]], "Sells the leftovers. Sells the originals, too."),
    "surveyor": ("Tansy, the surveyor", [["gain", {"league": 1}]], [["gain", {"league": 2}]], "Counts steps out loud. Hates being interrupted."),
    "mason": ("Orrin, the mason", [["trade", {"coin": 1}, {"tile": 1}]], [["gain", {"tile": 1}]], "Apologises to every wall."),
    "smith": ("Brindle, the smith", [["trade", {"tile": 1}, {"bronze": 1}]], [["trade", {"coin": 1}, {"bronze": 1}]], "Mends things that aren't broken yet."),
    "muleteer": ("Lowe, the muleteer", [["credit", "b"]], [["credit", "B"]], "Has never once asked where to."),
    "climber": ("Pike, the climber", [["credit", "r"]], [["credit", "r"], ["gain", {"coin": 1}]], "Ties knots in their sleep. Untying them is extra."),
    "surgeon": ("Dr. Quill, the surgeon", [["banish", 1, "chill"]], [["banish", 1, "any"], ["draw", 1]], "Steady hands. Terrible jokes."),
    "purser": ("Sable, the quartermaster", [["perk", "gear", 1]], [["either", [["perk", "gear", 2]], [["perk", "relic", 2]]]], "Knows a man who knows a price."),
    "tracker": ("Gull, the tracker", [["perk", "settle", 1]], [["perk", "settle", 2]], "Has a scar for every story, and a story for every scar."),
    "scholar": ("Wren, the scholar", [["trade", {"league": 1}, {"tile": 1}]], [["perk", "study", 1]], "Reads the last page first."),
    "porter": ("Tib, the porter", [["cycle", 1]], [["cycle", 2]], "Carries one thing up and brings two things down."),
    "digger": ("Isk, the amber hunter", [["trade", {"bronze": 1, "coin": 1}, {"amber": 1}]], [["trade", {"tile": 1, "coin": 1}, {"amber": 1}]], "Can smell a good hole."),
}

# name, what settles it, points, the favour it does you once, a line of colour
WARDENS = {
    "beetle": ("The Bell Beetle", {"coin": 2, "tile": 1}, 4, [["gain", {"coin": 2}]], "Wears a church bell, and rings when it's cross."),
    "adder": ("The Lantern Adder", {"league": 2, "tile": 1}, 5, [["credit", "B"]], "Lights the way. Not always to the exit."),
    "moth": ("The Curtain Moth", {"tile": 2}, 5, [["draw", 2]], "Drawn to lamps. Yours will do."),
    "tortoise": ("Old Paving", {"coin": 3}, 4, [["gain", {"tile": 1}]], "Half a street still grows on its back."),
    "spider": ("The Archivist", {"tile": 1, "bronze": 1}, 6, [["banish", 2, "any"]], "Eight legs, eight open books."),
    "horse": ("The Fountain Horse", {"bronze": 1, "coin": 1}, 5, [["credit", "B"]], "It got tired of the fountain."),
    "toad": ("The Candle Toad", {"league": 3}, 5, [["gain", {"league": 2}]], "Somebody left a light on. Don't go and see."),
    "hedgehog": ("The Gatekeeper", {"bronze": 1, "league": 1}, 5, [["ready", 9]], "All points, no conversation."),
    "fungi": ("The Quiet Choir", {"coin": 2, "league": 2}, 5, [["banish", 1, "any"], ["draw", 1]], "You feel the low notes in your teeth."),
    "scorpion": ("The Toll-Taker", {"coin": 4}, 5, [["gain", {"coin": 3}]], "Exact change only."),
    "snail": ("The Slow Bishop", {"tile": 1, "coin": 1, "league": 1}, 5, [["gain", {"tile": 1}]], "Its sermon began in the spring."),
    "mole": ("The Miser", {"amber": 1}, 6, [["gain", {"bronze": 1}]], "Has everything. Shares nothing. Bites."),
    "owl": ("The Clockmaker", {"bronze": 1, "tile": 1, "coin": 1}, 7, [["extra"]], "Winds itself up every evening."),
    "cockerel": ("The Weathercock", {"tile": 1, "league": 1}, 4, [["draw", 1], ["gain", {"coin": 1}]], "Fell off a steeple and never forgave it."),
}
# Masks: every find has them lying in the open. What one gives when you pick it up.
MASKS = {
    "m_coin": [["gain", {"coin": 2}]], "m_league": [["gain", {"league": 2}]], "m_mix": [["gain", {"coin": 1, "league": 1}]], "m_tile": [["gain", {"tile": 1}]],
    "m_bronze": [["gain", {"bronze": 1}]], "m_draw": [["draw", 1]], "m_banish": [["banish", 1, "any"]], "m_ready": [["ready", 1]],
}
MASK_BAG = ("m_coin", "m_coin", "m_league", "m_league", "m_mix", "m_mix", "m_tile", "m_tile", "m_tile", "m_bronze", "m_bronze", "m_draw", "m_draw", "m_banish",
            "m_banish", "m_ready")
MASKS_AT = {**dict.fromkeys(LEDGES, 1), **dict.fromkeys(GORGE, 2)}
MASK_KEPT, MASK_HUNG = 3, 1  # points for a mask in your chest, and for one on the wall
WALL = (  # hang a mask on one of these hooks to get this, once each
    [["draw", 2]],
    [["gain", {"bronze": 1}]],
    [["credit", "B"], ["gain", {"coin": 1}]],
    [["banish", 1, "any"], ["gain", {"tile": 1}]],
)

BANNERS = {"kestrel": "Kestrel", "finch": "Goldfinch", "jackdaw": "Jackdaw", "ptarmigan": "Ptarmigan"}  # the four companies
START_GOODS = ({"coin": 2, "league": 1}, {"coin": 2, "league": 1}, {"coin": 1, "league": 2}, {"coin": 2, "league": 1})  # by turn order

OPS = {"gain", "draw", "chill", "banish", "trade", "either", "trek", "again", "home", "settle", "buy", "study", "ready", "recruit", "train",
       "cycle", "borrow", "credit", "perk", "per", "extra"}


def every_effect():
    """(where it's written, steps) for everything in the game."""
    from . import world as w
    for k, v in CARDS.items():
        yield k, v[4]
    for k, v in CREW.items():
        yield k, v[1]
        yield k, v[2]
    for k, v in WARDENS.items():
        yield k, v[3]
    for k, v in MASKS.items():
        yield k, v
    for i, v in enumerate(WALL):
        yield f"hook {i}", v
    for k, v in w.CAMPS.items():
        yield k, v[3]
    for k, v in {**w.LEDGE_TILES, **w.GORGE_TILES}.items():
        yield k, v[1]
    for k, v in w.FINDS.items():
        yield k, v[1]
    for n in w.LAMP:
        yield f"lamp {n}", w.LAMP[n][0]
        yield f"log {n}", w.LOG[n][0]


def _check() -> None:
    def flat(steps):
        for s in steps:
            yield s
            if s[0] == "either":
                yield from flat(s[1])
                yield from flat(s[2])
    for where, steps in every_effect():
        for s in flat(steps):
            assert s[0] in OPS, (where, s)
            for d in s[1:]:
                assert not isinstance(d, dict) or set(d) <= set(GOODS), (where, s)
    assert len(MASK_BAG) >= sum(MASKS_AT.values()) and len(WARDENS) >= len(MASKS_AT)
    assert len(set(CARDS)) == len(STARTERS) + 1 + len(GEAR) + len(RELICS)
    assert not any(s[0] == "borrow" for k in GEAR for s in GEAR[k][5])  # a mirror can't face a mirror


_check()
