"""Save files: put a Colossus game away and set it up again in any room.

A save is a small JSON document::

    {"format": "felt-colossus-save", "version": 1, "engine": VERSION, "saved_at": ISO time,
     "room": code, "names": {seat id: name}, "game": {...}, "check": sha256}

``game`` is the engine's own ``to_dict()``, minus any bids in a battle that is still
being decided. It has to hold everybody's cards and ambitions, so it's for the host to
keep, not to read. ``check`` is a fingerprint, so a damaged or casually edited file is
refused. It isn't a lock: someone determined could recompute it.

Everything in an uploaded file is treated as hostile until checked: sizes are capped
before decompressing, every field is checked, and the rebuilt game is played on a copy
before it's accepted.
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

from .engine import ColossusError, Game, Seat
from .rules import (AMBITIONS, BLUEPRINTS, BOARDS, BOTTOMS, BUILDINGS, COGS, DECK, ENCOUNTERS, GIFTS, GOODS, MAX_FAVOUR, MAX_MIGHT,
                    PEOPLES, STARS, STARS_TO_END, SURVEYS, VERSION)
from .world import HEXES, MEETINGS

FORMAT = "felt-colossus-save"
FORMAT_VERSION = 1
MAX_ENCODED = 200_000  # base64 characters accepted for one upload
MAX_JSON = 300_000  # bytes once decompressed
MAX_PARTS = 40
PART_CHARS = 7000
_ID = re.compile(r"[0-9a-z]{8}")
UNITS = {"L", *(f"W{i}" for i in range(1, 9)), *(f"M{i}" for i in range(4))}


def fingerprint(doc: dict) -> str:
    body = {k: doc[k] for k in ("names", "game")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def make_save(code: str, g: Game, names: dict) -> dict:
    if g.phase == "over":
        raise ColossusError("The game is over: there's nothing left to save")
    game = json.loads(json.dumps(g.to_dict()))
    if game["battle"]:
        game["battle"]["bids"] = {}  # nobody's secret bid leaves the table
    game["last_move"] = game["last_yield"] = game["result"] = None
    doc = {"format": FORMAT, "version": FORMAT_VERSION, "engine": VERSION, "room": code,
           "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "names": {p: names[p][:24] for p in g.order}, "game": game}
    return {**doc, "check": fingerprint(doc)}


def filename(doc: dict) -> str:
    return f"colossus-{doc['room']}-round{doc['game']['round_no']}.json"


def decode_upload(parts: list[str], gz: bool) -> dict:
    """Join base64 pieces, undo gzip if the browser compressed, parse JSON."""
    text = "".join(parts)
    if len(text) > MAX_ENCODED:
        raise ColossusError("That file is too big to be a Colossus save")
    try:
        raw = base64.b64decode(text, validate=True)
        if gz:
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw, MAX_JSON + 1)
    except (binascii.Error, ValueError, zlib.error):
        raise ColossusError("The upload got scrambled. Try again") from None
    if len(raw) > MAX_JSON:
        raise ColossusError("That file is too big to be a Colossus save")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise ColossusError("That isn't a Colossus save file") from None


# ------------------------------------------------------------------ checking

def _need(cond, why="This save file is damaged") -> None:
    if not cond:
        raise ColossusError(why)


def _int(v, lo, hi) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _some(v, of, most=99, unique=True) -> bool:
    """A list of things taken from ``of``."""
    return isinstance(v, list) and len(v) <= most and all(isinstance(x, (str, int)) and not isinstance(x, bool) and x in of for x in v) \
        and (not unique or len(set(v)) == len(v))


def check_save(doc) -> dict:
    """Validate a save document; returns a short summary for the lobby."""
    _need(isinstance(doc, dict) and doc.get("format") == FORMAT, "That isn't a Colossus save file")
    _need(doc.get("version") == FORMAT_VERSION and doc.get("engine") == VERSION, "That save comes from a different version of Colossus")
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
    except ColossusError:
        raise ColossusError("This save file is damaged") from None
    except Exception:
        raise ColossusError("This save file is damaged") from None
    return {"round": g.round_no, "saved_at": str(doc.get("saved_at", ""))[:32], "room": str(doc.get("room", ""))[:8],
            "seats": [{"id": p, "name": names[p], "people": g.seats[p].people, "human": p not in g.bots,
                       "stars": len(g.seats[p].stars), "score": g.score(p)["total"]} for p in g.order]}


def load_game(d: dict) -> Game:
    return Game.from_dict(json.loads(json.dumps(d)))


def _check_game(d: dict) -> None:
    _need(set(d) == {"version", "seats", *Game.FIELDS} and d["version"] == VERSION)
    order, seats = d["order"], d["seats"]
    _need(isinstance(order, list) and 2 <= len(order) <= 6 and len(set(map(str, order))) == len(order))
    _need(all(isinstance(p, str) and _ID.fullmatch(p) for p in order))
    _need(isinstance(seats, dict) and set(seats) == set(order))
    _need(isinstance(d["bots"], dict) and all(p in seats and _int(k, 0, 2) for p, k in d["bots"].items()))
    _need(_some(d["gone"], seats))
    _need(_int(d["turn"], 0, len(order) - 1) and d["phase"] in ("pick", "top", "battle", "meet", "blueprint", "gift", "bottom"))
    _need(d["phase"] == "pick" or _int(d["col"], 0, 4))
    for k, hi in (("rounds", 99), ("round_no", 999), ("round", 99999), ("seq", 999999), ("battle_n", 9999), ("met_n", 9999)):
        _need(_int(d[k], 0, hi))
    _need(d["then"] in ("bottom", "end", "done") and d["survey"] in SURVEYS and d["winner"] is None)
    _need(isinstance(d["goods"], dict) and all(h in HEXES and isinstance(g, dict) and g and all(k in GOODS and _int(n, 1, 999) for k, n in g.items())
                                               for h, g in d["goods"].items()))
    _need(isinstance(d["buildings"], dict))
    have = Counter()
    for h, b in d["buildings"].items():
        _need(h in HEXES and HEXES[h] not in ("lake", "heart") and isinstance(b, list) and len(b) == 2 and b[0] in seats and b[1] in BUILDINGS)
        have[tuple(b)] += 1
    _need(all(n == 1 for n in have.values()))
    _need(_some(d["tokens"], MEETINGS) and _some(d["encounters"], ENCOUNTERS))
    _need(_some(d["blueprints"], BLUEPRINTS) and _some(d["offer"], BLUEPRINTS))
    _need(_some(d["fights"], HEXES) and _some(d["meets"], HEXES) and _some(d["todo"], ("refit", "raise", "build", "enlist"), 12, unique=False))
    _need(_some(d["deck"], DECK, 42, False) and _some(d["discard"], DECK, 42, False))
    cards = Counter(d["deck"]) + Counter(d["discard"])
    peoples, boards = [], []
    for p, s in seats.items():
        _need(isinstance(s, dict) and set(s) == set(Seat.FIELDS))
        _need(s["people"] in PEOPLES and s["board"] in BOARDS)
        peoples.append(s["people"])
        boards.append(s["board"])
        _need(_int(s["coins"], 0, 9999) and _int(s["might"], 0, MAX_MIGHT) and _int(s["favour"], 0, MAX_FAVOUR) and _int(s["wins"], 0, 9999))
        _need(_some(s["hand"], DECK, 42, False) and _some(s["ambitions"], AMBITIONS, 2) and s["ambitions"])
        cards += Counter(s["hand"])
        home = PEOPLES[s["people"]]["home"]
        _need(isinstance(s["units"], dict) and set(s["units"]) <= UNITS and {"L"} <= set(s["units"])
              and all(isinstance(h, str) and (h in HEXES or h == home) for h in s["units"].values()))
        slots = {c[0]: c[2] for c in BOARDS[s["board"]]["columns"].values()}
        _need(_some(s["cogs"], COGS) and isinstance(s["taken"], dict) and set(s["taken"]) == set(BOTTOMS)
              and all(_int(n, 0, slots[b]) for b, n in s["taken"].items()) and sum(s["taken"].values()) == len(COGS) - len(s["cogs"]))
        _need(_some(s["recruits"], BOTTOMS) and _some(s["gifts"], GIFTS) and len(s["gifts"]) == len(s["recruits"]))
        _need(_some(s["stars"], STARS, STARS_TO_END - 1, False) and all(s["stars"].count(k) <= (2 if k == "battle" else 1) for k in s["stars"]))
        _need(s["last"] is None or _int(s["last"], 0, 4))
        _need(s["blueprint"] is None or s["blueprint"] in BLUEPRINTS)
        _need(isinstance(s["haggled"], bool) and isinstance(s["stats"], dict) and set(s["stats"]) == {"won", "lost", "met"}
              and all(_int(n, 0, 9999) for n in s["stats"].values()))
    _need(len(set(peoples)) == len(peoples) and len(set(boards)) == len(boards))
    _need(cards == Counter(DECK))
    me = order[d["turn"]]
    m, b, x = d["march"], d["battle"], d["meeting"]
    _need((m is not None) == (d["phase"] == "top"))
    if m is not None:
        _need(isinstance(m, dict) and set(m) == {"left", "moved", "unit", "steps", "long"} and _int(m["left"], 0, 3) and _int(m["steps"], 0, 3)
              and isinstance(m["long"], bool) and _some(m["moved"], seats[me]["units"]) and (m["unit"] is None or m["unit"] in seats[me]["units"]))
    _need((b is not None) == (d["phase"] == "battle"))
    if b is not None:
        _need(isinstance(b, dict) and set(b) == {"n", "at", "att", "def", "bids", "notes"} and b["at"] in HEXES and b["bids"] == {}
              and b["att"] == me and b["def"] in seats and b["def"] != me and _int(b["n"], 0, 9999))
        _need(isinstance(b["notes"], list) and len(b["notes"]) <= 4
              and all(isinstance(n, list) and len(n) == 3 and n[0] in seats and n[1] in ("press", "signal") and _int(n[2], 0, 1) for n in b["notes"]))
        for p in (b["att"], b["def"]):
            _need(any(u[0] != "W" and h == b["at"] for u, h in seats[p]["units"].items()))
    _need((x is not None) == (d["phase"] == "meet"))
    if x is not None:
        _need(isinstance(x, dict) and set(x) == {"id", "at"} and x["id"] in ENCOUNTERS and x["at"] in HEXES)
    _need((d["phase"] == "gift") <= bool(d["todo"]) and (d["phase"] == "blueprint") <= bool(d["offer"]) and set(d["offer"]) <= set(d["blueprints"]))
    _need(d["last_move"] is None and d["last_yield"] is None and d["result"] is None)
