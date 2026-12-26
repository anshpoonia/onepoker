"""House of Karts: the numbers the referee needs.

The browsers know the tracks in full (``public/js/karts/tracks.js``). The
server only needs how long each lap is, how many gates it's cut into and how
many cards lie on it; ``tests/test_karts_js.py`` checks the two agree.
"""

# id: name, length of a lap, gates per lap, card boxes
CIRCUITS = {
    "cardroom": {"name": "The Card Room", "length": 926.8, "gates": 12, "boxes": 20},
    "study": {"name": "The Study", "length": 827.1, "gates": 12, "boxes": 20},
    "garden": {"name": "The Night Garden", "length": 1276.8, "gates": 14, "boxes": 25},
}
ARENAS = {
    "wheel": {"name": "The Wheel", "radius": 64.0, "hub": 8.0, "boxes": 12, "posts": 6, "posts_at": 45.0, "post_r": 3.2},
}
TRACK_NAMES = {k: v["name"] for k, v in {**CIRCUITS, **ARENAS}.items()}
TRACK_CHOICE = ("shuffle", *CIRCUITS)  # the "track" setting is an index into this

CARS = ("roadster", "saloon", "buggy", "hotrod")
COLOURS = 10
ROBOT_NAMES = ("Deuce", "Trey", "Jack", "Queenie", "Rex", "Ace", "Joker", "Domino", "Ruff", "Tilt")

MAX_KARTS = 10
VMAX = 58.0  # nobody can average more than this between two gates, whatever they're holding
GRACE = 0.25  # clocks never agree perfectly

LOAD_SECONDS = 25.0  # the longest the grid waits for a slow phone
GRID_SECONDS = 6.5
RACE_LIMIT = 330.0
CLOSING = 40.0  # once somebody finishes, everyone else has this long
RESULTS_SECONDS = 16.0

HAND = 3
SUITS = "DSCH"  # speed, darts, traps, shields
FRONT = {"H": 42, "C": 36, "D": 15, "S": 7}  # what the leader draws…
BACK = {"D": 44, "S": 36, "H": 12, "C": 8}  # …and what the back marker draws
EVEN = {"S": 36, "C": 24, "H": 20, "D": 20}  # on the Wheel
BOX_AGAIN = 2.5  # soon enough that the back of the pack finds some too
BOX_GAP = 0.6  # one kart can't take cards faster than this

SHOT_LIFE = {"dart": 3.2, "homer": 7.0, "trap": 45.0, "wave": 0.45}
MAX_TRAPS = 9  # each player's oldest trap goes when they lay more
BOOST = (1.4, 2.4, 4.0)
SHIELD = (10.0, 10.0, 12.0)
ACHE = 3.0
SAFE = 2.4  # after a hit, nothing can touch you for this long

POINTS = (10, 8, 6, 5, 4, 3, 2, 1, 0, 0)
BONUS = 1  # for the fastest lap, and for the most hits

CHIPS_OUT = 16  # chips lying on the Wheel at any time
JACKPOT_EVERY = 20.0
JACKPOT = 5
