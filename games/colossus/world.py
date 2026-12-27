"""The Basin: 61 hexes round a fallen machine, and six homes on its rim.

Each home opens on two territories inside a pocket of land that a river closes off.
The first way out is usually the old railway, or a walker that can ford the river.

A hex is named by its row (``a`` to ``i``, top to bottom) and its place in the row.
"""
from __future__ import annotations

RADIUS = 4
#   F field (grain) · H hills (iron) · W woods (timber) · B bog (peat) · V village (workers)
#   L lake · * the Colossus      + railway station      ! somebody to meet
_ROWS = """
L V! F B W!
W F L W+ V L
F H! H+ F! W H+ F
V B+ L B H V V! W
L H! V F * B W+ H! L
B F! W H F F B+ F!
V H+ B+ W W! L V
B V B+ V! F H
H! W H B L
"""
KINDS = {"F": "field", "H": "hills", "W": "woods", "B": "bog", "V": "village", "L": "lake", "*": "heart"}
YIELDS = {"field": "grain", "hills": "iron", "woods": "timber", "bog": "peat", "village": "worker"}

HEXES: dict[str, str] = {}  # id -> kind of land
AT: dict[str, tuple[int, int]] = {}  # id -> axial coordinates (q, r)
STATIONS: tuple[str, ...]
MEETINGS: tuple[str, ...]

_st, _me = [], []
for _i, _row in enumerate(_ROWS.strip().split("\n")):
    _r = _i - RADIUS
    for _k, _cell in enumerate(_row.split()):
        _h = "abcdefghi"[_i] + str(_k + 1)
        HEXES[_h] = KINDS[_cell[0]]
        AT[_h] = (max(-RADIUS, -RADIUS - _r) + _k, _r)
        if "+" in _cell:
            _st.append(_h)
        if "!" in _cell:
            _me.append(_h)
STATIONS, MEETINGS = tuple(_st), tuple(_me)
HEART = "e5"

# Homes sit just outside the rim, each beside the two territories its workers start on.
HOMES = {"H0": (3, -5), "H1": (5, -2), "H2": (2, 3), "H3": (-3, 5), "H4": (-5, 2), "H5": (-2, -3)}
DOORS = {"H0": ("a3", "a4"), "H1": ("c7", "d8"), "H2": ("g7", "h6"), "H3": ("i3", "i2"), "H4": ("g1", "f1"), "H5": ("c1", "b1")}
POCKETS = {
    "H0": ("a2", "a3", "a4", "b3", "b4"), "H1": ("b6", "c6", "c7", "d7", "d8"), "H2": ("f7", "f8", "g6", "g7", "h6"),
    "H3": ("h3", "h4", "i2", "i3", "i4"), "H4": ("f1", "f2", "g1", "g2", "h1"), "H5": ("b1", "c1", "c2", "d1", "d2"),
}

_BY_AT = {v: k for k, v in AT.items()}
_DIRS = ((1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1))
NEXT: dict[str, tuple[str, ...]] = {
    h: tuple(_BY_AT[(q + a, r + b)] for a, b in _DIRS if (q + a, r + b) in _BY_AT) for h, (q, r) in AT.items()}
_POCKET_OF = {h: home for home, hs in POCKETS.items() for h in hs}
RIVERS = frozenset(
    frozenset((a, b)) for a in _POCKET_OF for b in NEXT[a]
    if _POCKET_OF.get(b) != _POCKET_OF[a] and "lake" not in (HEXES[a], HEXES[b]))
SHORE = frozenset(h for h in HEXES if HEXES[h] != "lake" and any(HEXES[n] == "lake" for n in NEXT[h]))

NAMES = {
    "a1": "Coldwater", "a2": "Quill", "a3": "Low Acre", "a4": "Tern Moss", "a5": "Nettle Wood",
    "b1": "Hazel Copse", "b2": "Long Furrow", "b3": "Mirror Mere", "b4": "Larkwood", "b5": "Marlow Cross", "b6": "Grey Tarn",
    "c1": "Barley Rise", "c2": "Hob Hill", "c3": "Saddle Tor", "c4": "Poppy Field", "c5": "Owl Wood", "c6": "Rook Tor", "c7": "Lammas Field",
    "d1": "Pennywell", "d2": "Black Moss", "d3": "Spindle Lake", "d4": "Wisp Fen", "d5": "Anvil Hill", "d6": "Tolling", "d7": "Candlewick", "d8": "Fernwood",
    "e1": "Otter Mere", "e2": "Crow Hill", "e3": "Thistledown", "e4": "Shadow Field", "e5": "the Colossus", "e6": "Rust Fen", "e7": "Bracken Wood",
    "e8": "Flint Hill", "e9": "Silver Mere",
    "f1": "Sedge Bog", "f2": "Rye Field", "f3": "Birch Wood", "f4": "Bald Hill", "f5": "Giant's Lap", "f6": "Hare Field", "f7": "Lantern Bog", "f8": "Sunday Field",
    "g1": "Emberwell", "g2": "Slag Hill", "g3": "Sinking Moss", "g4": "Pike Wood", "g5": "Ash Wood", "g6": "Kettle Lake", "g7": "Upper Fold",
    "h1": "Tar Bog", "h2": "Millrace", "h3": "Cotton Moss", "h4": "Withy", "h5": "Goose Field", "h6": "Stone Fold",
    "i1": "Cairn Hill", "i2": "Rowan Wood", "i3": "Kestrel Hill", "i4": "Deer Moss", "i5": "Last Lake",
}


def _far(a, b) -> int:
    (q, r), (s, t) = a, b
    return max(abs(q - s), abs(r - t), abs(q + r - s - t))


_WHERE = {**AT, **HOMES}
_FAR = {a: {b: _far(x, y) for b, y in _WHERE.items()} for a, x in _WHERE.items()}


def distance(a: str, b: str) -> int:
    return _FAR[a][b]


def name(h: str) -> str:
    return NAMES.get(h, "home")
