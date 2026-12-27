"""Save files: put a Cairn game away and set it up again in any room.

A save is a small JSON document::

    {"format": "felt-cairn-save", "version": 1, "engine": VERSION, "saved_at": ISO time,
     "room": code, "names": {seat id: name}, "game": {...}, "check": sha256}

``game`` is the engine's own ``to_dict()``. It has to hold everybody's cards and the order
of every pile, so it's for the host to keep, not to read. ``check`` is a fingerprint, so a
damaged or casually edited file is refused. It isn't a lock: someone determined could
recompute it.

Everything in an uploaded file is treated as hostile until checked: sizes are capped before
decompressing, every field is checked, and the rebuilt game is played on a copy before it's
accepted.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import random
import re
import time
import zlib
from collections import Counter

from .engine import CairnError, Game, Seat
from .rules import (BANNERS, CARDS, CREW, CREW_MAX, SCOUTS, GEAR, GOODS, MASK_BAG, MASKS_AT, OPS, RELICS, START_DECK, VERSION, WALL, WARDENS,
                    every_effect)
from .world import DAYS, GORGE_TILES, GORGE, FIND_BAG, GATE_RANK, PANES, SITES, SPOTS, STAIRS, SYMBOLS, LEDGE_TILES, step

FORMAT = "felt-cairn-save"
FORMAT_VERSION = 1
MAX_ENCODED = 120_000  # base64 characters accepted for one upload
MAX_JSON = 200_000  # bytes once decompressed
MAX_PARTS = 24
PART_CHARS = 7000
_ID = re.compile(r"[0-9a-z]{8}")
_STEPS = {json.dumps(s) for _, steps in every_effect() for s in steps}
_STEPS |= {json.dumps(x) for t in map(json.loads, sorted(_STEPS)) if t[0] == "either" for side in t[1:] for x in side}


def fingerprint(doc: dict) -> str:
    body = {k: doc[k] for k in ("names", "game")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def make_save(code: str, g: Game, names: dict) -> dict:
    if g.phase == "over":
        raise CairnError("The game is over: there's nothing left to save")
    game = json.loads(json.dumps(g.to_dict()))
    game["last"] = None
    doc = {"format": FORMAT, "version": FORMAT_VERSION, "engine": VERSION, "room": code,
           "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "names": {p: names[p][:24] for p in g.order}, "game": game}
    return {**doc, "check": fingerprint(doc)}


def filename(doc: dict) -> str:
    return f"cairn-{doc['room']}-day{doc['game']['day']}.json"


def decode_upload(parts: list[str], gz: bool) -> dict:
    """Join base64 pieces, undo gzip if the browser compressed, parse JSON."""
    text = "".join(parts)
    if len(text) > MAX_ENCODED:
        raise CairnError("That file is too big to be a Cairn save")
    try:
        raw = base64.b64decode(text, validate=True)
        if gz:
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw, MAX_JSON + 1)
    except (binascii.Error, ValueError, zlib.error):
        raise CairnError("The upload got scrambled. Try again") from None
    if len(raw) > MAX_JSON:
        raise CairnError("That file is too big to be a Cairn save")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise CairnError("That isn't a Cairn save file") from None


# ------------------------------------------------------------------ checking

def _need(cond, why="This save file is damaged") -> None:
    if not cond:
        raise CairnError(why)


def _int(v, lo, hi) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _some(v, of, most=99, unique=True) -> bool:
    """A list of things taken from ``of``."""
    return isinstance(v, list) and len(v) <= most and all(isinstance(x, (str, int)) and not isinstance(x, bool) and x in of for x in v) \
        and (not unique or len(set(v)) == len(v))


def check_save(doc) -> dict:
    """Validate a save document; returns a short summary for the lobby."""
    _need(isinstance(doc, dict) and doc.get("format") == FORMAT, "That isn't a Cairn save file")
    _need(doc.get("version") == FORMAT_VERSION and doc.get("engine") == VERSION, "That save comes from a different version of Cairn")
    names, d = doc.get("names"), doc.get("game")
    _need(isinstance(names, dict) and isinstance(d, dict))
    _need(doc.get("check") == fingerprint(doc), "This save file was changed or damaged")
    try:
        _check_game(d)
        _need(set(names) == set(d["order"]) and all(isinstance(n, str) and 0 < len(n) <= 24 for n in names.values()))
        g = load_game(d)
        for p in [*g.order, None]:
            json.dumps([g.view(p), g.legal_for(p)])
        # play it a little on a copy: a hidden inconsistency shows up here, not mid-game
        t = load_game(d)
        t._rng = random.Random(1)
        t.gone = list(t.order)
        for _ in range(12):
            if t.phase != "over":
                t.auto_move()
    except CairnError:
        raise CairnError("This save file is damaged") from None
    except Exception:
        raise CairnError("This save file is damaged") from None
    return {"day": g.day, "saved_at": str(doc.get("saved_at", ""))[:32], "room": str(doc.get("room", ""))[:8],
            "seats": [{"id": p, "name": names[p], "banner": g.seats[p].banner, "human": p not in g.bots, "score": g.score(p)["total"]} for p in g.order]}


def load_game(d: dict) -> Game:
    return Game.from_dict(json.loads(json.dumps(d)))


def _todo(steps) -> bool:
    """Steps may have been counted down, or grown by a crew member's hand, but they're always ones the game knows."""
    if not (isinstance(steps, list) and len(steps) <= 40):
        return False
    for s in steps:
        if not (isinstance(s, list) and s and s[0] in OPS):
            return False
        if json.dumps(s) not in _STEPS and not (s[0] in ("banish", "ready", "draw") and _int(s[1], 1, 9) and len(s) == (3 if s[0] == "banish" else 2)
                                                and (len(s) == 2 or s[2] in ("any", "chill"))):
            return False
    return True


def _check_game(d: dict) -> None:
    _need(set(d) == {"version", "seats", *Game.FIELDS} and d["version"] == VERSION)
    order, seats = d["order"], d["seats"]
    _need(isinstance(order, list) and 2 <= len(order) <= len(BANNERS) and all(isinstance(p, str) and _ID.fullmatch(p) for p in order) and len(set(order)) == len(order))
    _need(isinstance(seats, dict) and set(seats) == set(order))
    _need(isinstance(d["bots"], dict) and all(p in seats and _int(k, 0, 2) for p, k in d["bots"].items()))
    _need(_some(d["gone"], seats) and _some(d["skips"], seats))
    _need(d["stair"] in STAIRS and d["phase"] == "act" and _int(d["day"], 1, DAYS) and d["winner"] is None and d["last"] is None)
    _need(_int(d["first"], 0, len(order) - 1) and _int(d["turn"], 0, len(order) - 1) and isinstance(d["acted"], bool) and _int(d["mains"], 0, 9))
    _need(d["acted"] or d["mains"] >= 1)
    for k, hi in (("round", 99999), ("seq", 999999), ("gates", len(order))):
        _need(_int(d[k], 0, hi))
    _need(_todo(d["todo"]))
    land = STAIRS[d["stair"]]["landings"]
    # cards: every gear card and relic is in at most one place (a banished one is nowhere)
    wagon = d["wagon"]
    _need(isinstance(wagon, dict) and set(wagon) == {"relic", "gear"} and all(isinstance(r, list) and len(r) <= 7 for r in wagon.values()))
    _need(_some([c for c in wagon["relic"] if c is not None], RELICS) and _some([c for c in wagon["gear"] if c is not None], GEAR))
    _need(_some(d["gear_deck"], GEAR) and _some(d["relic_deck"], RELICS) and _some(d["crew_deck"], CREW))
    _need(isinstance(d["offer"], list) and len(d["offer"]) == 3 and _some([c for c in d["offer"] if c is not None], CREW))
    seen = Counter(c for c in wagon["relic"] + wagon["gear"] if c) + Counter(d["gear_deck"]) + Counter(d["relic_deck"])
    people = Counter(d["crew_deck"]) + Counter(c for c in d["offer"] if c)
    # the city
    _need(_some(d["ledge_deck"], LEDGE_TILES) and _some(d["gorge_deck"], GORGE_TILES) and _some(d["warden_deck"], WARDENS))
    _need(isinstance(d["spots"], dict) and set(d["spots"]) == set(SPOTS))
    tiles, wardens, masks = Counter(d["ledge_deck"]) + Counter(d["gorge_deck"]), Counter(d["warden_deck"]), Counter()
    for h, x in d["spots"].items():
        _need(isinstance(x, dict) and set(x) == {"masks", "tile", "warden"})
        _need(x["tile"] is None or x["tile"] in (GORGE_TILES if h in GORGE else LEDGE_TILES))
        _need(x["warden"] is None or (x["warden"] in WARDENS and x["tile"] is not None))
        _need(_some(x["masks"], MASK_BAG, unique=False) and len(x["masks"]) == (0 if x["tile"] else MASKS_AT[h]))
        masks += Counter(x["masks"])
        tiles += Counter([x["tile"]] if x["tile"] else [])
        wardens += Counter([x["warden"]] if x["warden"] else [])
    _need(all(n == 1 for n in tiles.values()) and masks <= Counter(MASK_BAG))
    _need(isinstance(d["finds"], dict) and set(d["finds"]) <= set(STAIRS[d["stair"]]["finds"]) and Counter(d["finds"].values()) <= Counter(FIND_BAG))
    panes = Counter(d["panes"]) if isinstance(d["panes"], dict) and all(_int(n, 0, 4) for n in d["panes"].values()) else None
    _need(panes is not None and set(d["panes"]) == set(PANES))
    banners, gates, held = [], [], 0
    for p, s in seats.items():
        _need(isinstance(s, dict) and set(s) == set(Seat.FIELDS) and s["banner"] in BANNERS)
        banners.append(s["banner"])
        _need(isinstance(s["stock"], dict) and set(s["stock"]) == set(GOODS) and all(_int(n, 0, 999) for n in s["stock"].values()))
        _need(all(_some(s[k], CARDS, 99, False) for k in ("deck", "hand", "table")))
        own = Counter(s["deck"] + s["hand"] + s["table"])
        _need(all(own[c] <= START_DECK.count(c) for c in START_DECK if c != "chill"))
        seen += Counter({c: n for c, n in own.items() if c in GEAR or c in RELICS})
        _need(isinstance(s["scouts"], list) and len(s["scouts"]) == SCOUTS and all(x is None or (isinstance(x, str) and x in SITES) for x in s["scouts"]))
        _need(all(x not in SPOTS or d["spots"][x]["tile"] for x in s["scouts"] if x))
        _need(all(s[k] == "" or s[k] in land for k in ("lamp", "log")) and step(d["stair"], s["log"]) <= step(d["stair"], s["lamp"]))
        _need(isinstance(s["crew"], list) and len(s["crew"]) <= CREW_MAX and all(
            isinstance(c, list) and len(c) == 3 and c[0] in CREW and isinstance(c[1], bool) and isinstance(c[2], bool) for c in s["crew"]))
        people += Counter(c[0] for c in s["crew"])
        _need(_int(s["masks"], 0, len(MASK_BAG)) and _some(s["hooks"], range(len(WALL))))
        held += s["masks"] + len(s["hooks"])
        _need(isinstance(s["wardens"], list) and all(isinstance(w, list) and len(w) == 2 and w[0] in WARDENS and isinstance(w[1], bool) for w in s["wardens"]))
        wardens += Counter(w[0] for w in s["wardens"])
        _need(_some(s["panes"], PANES, 12, False) and (not s["panes"] or s["lamp"] == "gate"))
        panes += Counter(s["panes"])
        _need((s["gate"] is not None) == (s["lamp"] == "gate") and (s["gate"] is None or _int(s["gate"], 0, len(GATE_RANK) - 1)))
        gates += [] if s["gate"] is None else [s["gate"]]
        _need(isinstance(s["passed"], bool) and isinstance(s["credit"], str) and len(s["credit"]) <= 9 and set(s["credit"]) <= set(SYMBOLS))
        _need(isinstance(s["perk"], dict) and set(s["perk"]) <= {"gear", "relic", "settle", "study"} and all(_int(n, 1, 9) for n in s["perk"].values()))
        _need(isinstance(s["stats"], dict) and set(s["stats"]) == {"found", "treks", "bought"} and all(_int(n, 0, 999) for n in s["stats"].values()))
    _need(len(set(banners)) == len(banners) and all(n == 1 for n in seen.values()) and all(n == 1 for n in people.values()) and all(n == 1 for n in wardens.values()))
    _need(held + sum(masks.values()) == sum(MASKS_AT.values()) and all(n == len(order) for n in panes.values()))
    _need(sorted(gates) == list(range(d["gates"])) and not seats[order[d["turn"]]]["passed"])
