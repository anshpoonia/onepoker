"""Save files: put a Soot game away and set it up again in any room.

A save is a small JSON document::

    {"format": "felt-soot-save", "version": 1, "engine": VERSION, "saved_at": ISO time,
     "room": code, "names": {seat id: name}, "game": {...}, "check": sha256}

``game`` is the engine's own ``to_dict()``. It has to hold everybody's cards and the order
of the deck, so it's for the host to keep, not to read. ``check`` is a fingerprint, so a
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

from .engine import Game, Seat, SootError
from .rules import BUYERS, ERAS, HOUSES, LINKS, RAIL_BEER, SPACES, TILES, TOP_INCOME, VERSION
from .world import ANY_TOWN, ANY_WORKS, COPIES, HAND, MARKETS, PLOTS, ROUNDS, WAYS, WORKS, deck_for, town_of

FORMAT = "felt-soot-save"
FORMAT_VERSION = 1
MAX_ENCODED = 120_000  # base64 characters accepted for one upload
MAX_JSON = 200_000  # bytes once decompressed
MAX_PARTS = 24
PART_CHARS = 7000
_ID = re.compile(r"[0-9a-z]{8}")


def fingerprint(doc: dict) -> str:
    body = {k: doc[k] for k in ("names", "game")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def make_save(code: str, g: Game, names: dict) -> dict:
    if g.phase == "over":
        raise SootError("The game is over: there's nothing left to save")
    game = json.loads(json.dumps(g.to_dict()))
    game["last"] = None
    doc = {"format": FORMAT, "version": FORMAT_VERSION, "engine": VERSION, "room": code,
           "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "names": {p: names[p][:24] for p in g.order}, "game": game}
    return {**doc, "check": fingerprint(doc)}


def filename(doc: dict) -> str:
    return f"soot-{doc['room']}-{doc['game']['era']}{doc['game']['round_no']}.json"


def decode_upload(parts: list[str], gz: bool) -> dict:
    """Join base64 pieces, undo gzip if the browser compressed, parse JSON."""
    text = "".join(parts)
    if len(text) > MAX_ENCODED:
        raise SootError("That file is too big to be a Soot save")
    try:
        raw = base64.b64decode(text, validate=True)
        if gz:
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw, MAX_JSON + 1)
    except (binascii.Error, ValueError, zlib.error):
        raise SootError("The upload got scrambled. Try again") from None
    if len(raw) > MAX_JSON:
        raise SootError("That file is too big to be a Soot save")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise SootError("That isn't a Soot save file") from None


# ------------------------------------------------------------------ checking

def _need(cond, why="This save file is damaged") -> None:
    if not cond:
        raise SootError(why)


def _int(v, lo, hi) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def check_save(doc) -> dict:
    """Validate a save document; returns a short summary for the lobby."""
    _need(isinstance(doc, dict) and doc.get("format") == FORMAT, "That isn't a Soot save file")
    _need(doc.get("version") == FORMAT_VERSION and doc.get("engine") == VERSION, "That save comes from a different version of Soot")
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
    except Exception:
        raise SootError("This save file is damaged") from None
    return {"when": f"round {g.round_no} of {ERAS[g.era].lower()}", "saved_at": str(doc.get("saved_at", ""))[:32], "room": str(doc.get("room", ""))[:8],
            "seats": [{"id": p, "name": names[p], "house": g.seats[p].house, "human": p not in g.bots, "points": g.seats[p].points + sum(g.age_points(p))}
                      for p in g.order]}


def load_game(d: dict) -> Game:
    return Game.from_dict(json.loads(json.dumps(d)))


def _check_game(d: dict) -> None:
    _need(set(d) == {"version", "seats", *Game.FIELDS} and d["version"] == VERSION)
    order, seats = d["order"], d["seats"]
    n = len(order) if isinstance(order, list) else 0
    _need(n in ROUNDS and all(isinstance(p, str) and _ID.fullmatch(p) for p in order) and len(set(order)) == n)
    _need(isinstance(seats, dict) and set(seats) == set(order))
    _need(isinstance(d["bots"], dict) and all(p in seats and _int(k, 0, 2) for p, k in d["bots"].items()))
    for k in ("gone", "debts"):
        _need(isinstance(d[k], list) and all(isinstance(p, str) and p in seats for p in d[k]) and len(set(d[k])) == len(d[k]))
    _need(d["era"] in ERAS and _int(d["round_no"], 1, ROUNDS[n]) and _int(d["turn"], 0, n - 1) and _int(d["left"], 0, 2) and isinstance(d["selling"], bool))
    _need(d["phase"] == "act" and d["winner"] is None and d["last"] is None and d["todo"] in ([], ["develop"]))
    _need(not d["debts"] or (d["turn"] == 0 and not d["todo"]))
    _need(_int(d["round"], 0, 99999) and _int(d["seq"], 0, 999999) and all(_int(d[k], 0, SPACES[k]) for k in SPACES))
    # cards: all of them, once each, wherever they are
    piles = [d["deck"], d["discard"]] + [s["hand"] for s in seats.values()]
    _need(all(isinstance(x, list) and all(isinstance(c, str) and (c in COPIES or c in (ANY_TOWN, ANY_WORKS)) for c in x) for x in piles))
    _need(Counter(c for x in piles for c in x if c[0] != "*") == Counter(deck_for(n)) and not any(c[0] == "*" for x in piles[:2] for c in x))
    # the valley
    rail = d["era"] == "rail"
    _need(isinstance(d["links"], dict) and all(w in WAYS and WAYS[w][1] in ("br" if rail else "bc") and p in seats for w, p in d["links"].items()))
    _need(isinstance(d["board"], dict))
    built: Counter = Counter()
    towns: Counter = Counter()
    for at, x in d["board"].items():
        _need(at in PLOTS and isinstance(x, list) and len(x) == 5 and x[0] in seats and x[1] in WORKS and x[1] in PLOTS[at] and _int(x[2], 0, len(TILES[x[1]]) - 1))
        t = TILES[x[1]][x[2]]
        _need(t["era"] != ("c" if rail else "r") and isinstance(x[4], bool) and _int(x[3], 0, t["holds"] * (RAIL_BEER if x[1] == "b" and rail else 1)))
        _need(x[4] == (not x[3]) if x[1] in "cib" else x[3] == 0)
        built[x[0], x[1], x[2]] += 1
        towns[x[0], town_of(at)] += 1
    _need(rail or all(k == 1 for k in towns.values()))
    _need(isinstance(d["stalls"], dict) and set(d["stalls"]) == set(MARKETS))
    wants = []
    for m, row in d["stalls"].items():
        _need(isinstance(row, list) and len(row) == MARKETS[m][3])
        for stall in row:
            _need(isinstance(stall, list) and len(stall) == 2 and stall[0] in ("", "*", "m", "t", "g") and isinstance(stall[1], bool) and (stall[0] or not stall[1]))
            _need(not stall[0] or n >= MARKETS[m][4])
            wants.append(stall[0])
    _need(Counter(w for w in wants if w) == Counter(w for w in BUYERS[n] if w))
    houses = []
    for p, s in seats.items():
        _need(isinstance(s, dict) and set(s) == set(Seat.FIELDS) and s["house"] in HOUSES)
        houses.append(s["house"])
        _need(_int(s["money"], 0, 9999) and _int(s["space"], 0, TOP_INCOME) and _int(s["points"], 0, 9999) and _int(s["spent"], 0, 9999))
        _need(len(s["hand"]) <= HAND and s["hand"].count(ANY_TOWN) <= 1 and s["hand"].count(ANY_WORKS) <= 1)
        _need(isinstance(s["mat"], dict) and set(s["mat"]) == set(TILES))
        for w, rows in TILES.items():
            _need(isinstance(s["mat"][w], list) and len(s["mat"][w]) == len(rows))
            _need(all(_int(k, 0, t["n"]) and k + built[p, w, i] <= t["n"] for i, (k, t) in enumerate(zip(s["mat"][w], rows))))
        _need(_int(s["links"], 0, LINKS) and s["links"] == LINKS - list(d["links"].values()).count(p))
        _need(isinstance(s["tally"], dict) and set(s["tally"]) == {"links", "works", "buyers", "debts"} and all(_int(v, -9999, 9999) for v in s["tally"].values()))
        _need(isinstance(s["stats"], dict) and set(s["stats"]) == {"built", "sold", "loans"} and all(_int(v, 0, 999) for v in s["stats"].values()))
    _need(len(set(houses)) == len(houses))
    _need(isinstance(d["scores"], list) and len(d["scores"]) == int(rail))
    for age in d["scores"]:
        _need(isinstance(age, dict) and set(age) == {"era", "rows"} and age["era"] == "canal" and isinstance(age["rows"], dict) and set(age["rows"]) == set(seats))
        _need(all(isinstance(r, dict) and set(r) == {"links", "works"} and all(_int(v, 0, 999) for v in r.values()) for r in age["rows"].values()))
