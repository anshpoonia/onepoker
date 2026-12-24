"""Save files: take a Sovereign game home and pick it up again in any room.

A save is a small JSON document::

    {"format": "felt-sovereign-save", "version": 2, "engine": VERSION, "saved_at": ISO time,
     "room": code, "game": {...}, "check": sha256}

``game`` is the engine's own ``to_dict()`` at the start of a planning phase,
minus anyone's locked-in plans (saving while a round plays out stores the
position it leads to, so a file never carries text for browsers to act out).
``check`` is a fingerprint of it, so a damaged or casually edited file is
refused. It isn't a lock: someone determined could recompute it.

Everything in an uploaded file is treated as hostile until checked: sizes are
capped before decompressing, every field is checked, and the rebuilt game is
exercised once before it's accepted.
"""
from __future__ import annotations

import base64
import binascii
import copy
import hashlib
import json
import random
import re
import time
import zlib

from . import ai as _ai
from .engine import Game
from .errors import SovError
from .rules import (COMMANDS, HOUSES, KINDS, LENGTHS, MANDATES, MAX_CHARGE, ORBITS, RESOURCES, SPOKES, STOCK_CAP,
                    STRUCTURES, VERSION)

FORMAT = "felt-sovereign-save"
FORMAT_VERSION = 2
MAX_ENCODED = 400_000  # base64 characters accepted for one upload
MAX_JSON = 600_000  # bytes once decompressed
MAX_PARTS = 80
PART_CHARS = 7000
_B64 = re.compile(r"[A-Za-z0-9+/=]*")
_ID = re.compile(r"[A-Za-z0-9_-]{1,24}")


def fingerprint(game: dict) -> str:
    return hashlib.sha256(json.dumps(game, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def make_save(code: str, g: Game) -> dict:
    g = Game.from_dict(json.loads(json.dumps(g.to_dict())))
    if g.phase == "reveal":
        g.resolve()
    if g.phase == "over":
        raise SovError("The star is already dying: there's nothing left to save")
    game = g.to_dict()
    game.update(plans={}, report=None, acks=[])  # nobody's secret orders leave the table
    return {"format": FORMAT, "version": FORMAT_VERSION, "engine": VERSION, "room": code,
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "game": game, "check": fingerprint(game)}


def filename(doc: dict) -> str:
    return f"sovereign-{doc['room']}-round{doc['game']['round_no']}.json"


def decode_upload(parts: list[str], gz: bool) -> dict:
    """Join base64 pieces, undo gzip if the browser compressed, parse JSON."""
    text = "".join(parts)
    if len(text) > MAX_ENCODED:
        raise SovError("That file is too big to be a Sovereign save")
    try:
        raw = base64.b64decode(text, validate=True)
        if gz:
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            raw = d.decompress(raw, MAX_JSON + 1)
    except (binascii.Error, ValueError, zlib.error):
        raise SovError("The upload got scrambled. Try again") from None
    if len(raw) > MAX_JSON:
        raise SovError("That file is too big to be a Sovereign save")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise SovError("That isn't a Sovereign save file") from None


# ------------------------------------------------------------------ checking

def _need(cond, why="This save file is damaged") -> None:
    if not cond:
        raise SovError(why)


def _int(v, lo, hi) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def check_save(doc) -> dict:
    """Validate a save document; returns a short summary for the lobby."""
    _need(isinstance(doc, dict) and doc.get("format") == FORMAT, "That isn't a Sovereign save file")
    _need(doc.get("version") == FORMAT_VERSION and doc.get("engine") == VERSION,
          "That save comes from a different version of Sovereign")
    game = doc.get("game")
    _need(isinstance(game, dict))
    _need(doc.get("check") == fingerprint(game), "This save file was changed or damaged")
    try:
        _check_game(game)
        g = Game.from_dict(copy.deepcopy(game))
        for h in g.houses:  # exercise it once: any hidden inconsistency shows up here, not mid-game
            g.view(h["pid"])
            _ai.plan(g, h["seat"], random.Random(1))
        g.view(None)
        json.dumps(g.view(None))
    except SovError:
        raise
    except Exception:
        raise SovError("This save file is damaged") from None
    return {"round": g.round_no, "rounds": g.rounds, "saved_at": str(doc.get("saved_at", ""))[:32],
            "room": str(doc.get("room", ""))[:8],
            "houses": [{"seat": h["seat"], "name": h["name"], "house": h["house"], "human": not h["ai"] or h["left"],
                        "radiance": h["radiance"]} for h in g.houses]}


def _check_game(gd: dict) -> None:
    _need(gd.get("version") == VERSION and gd.get("rounds") in LENGTHS)
    houses, worlds = gd.get("houses"), gd.get("worlds")
    _need(isinstance(houses, list) and len(houses) in SPOKES and gd.get("spokes") == SPOKES[len(houses)])
    n = len(houses)
    _need(isinstance(worlds, list) and n <= len(worlds) <= 60)
    seats = range(n)
    for i, w in enumerate(worlds):
        _need(isinstance(w, dict) and w.get("id") == i and w.get("kind") in KINDS)
        _need(isinstance(w.get("name"), str) and len(w["name"]) <= 16)
        _need(_int(w.get("orbit"), 0, ORBITS - 1) and _int(w.get("mark"), 0, gd["spokes"] - 1) and _int(w.get("ships"), 0, 999))
        _need(w.get("owner") is None or _int(w["owner"], 0, n - 1))
        _need(w.get("structure") is None or w["structure"] in STRUCTURES)
    pids = set()
    for i, h in enumerate(houses):
        _need(isinstance(h, dict) and h.get("seat") == i and h.get("house") in HOUSES and h.get("ambition") in MANDATES)
        _need(isinstance(h.get("pid"), str) and _ID.fullmatch(h["pid"]) and h["pid"] not in pids)
        pids.add(h["pid"])
        _need(isinstance(h.get("name"), str) and 1 <= len(h["name"]) <= 32)
        _need(isinstance(h.get("ai"), bool) and isinstance(h.get("left"), bool) and _int(h.get("level"), 0, 2))
        _need(_int(h.get("radiance"), 0, 100_000))
        _need(isinstance(h.get("stock"), dict) and set(h["stock"]) == set(RESOURCES)
              and all(_int(v, 0, STOCK_CAP) for v in h["stock"].values()))
        _need(isinstance(h.get("charge"), dict) and set(h["charge"]) == set(COMMANDS)
              and all(_int(v, 1, MAX_CHARGE) for v in h["charge"].values()))
        _need(isinstance(h.get("tally"), dict) and set(h["tally"]) == {"captured", "burned", "turns", "lines", "battles"}
              and all(_int(v, 0, 100_000) for v in h["tally"].values()))
        _need(isinstance(h.get("last"), list) and all(c in COMMANDS for c in h["last"]) and h.get("bonus") == [])
    _need(isinstance(gd.get("turned"), list) and len(gd["turned"]) == ORBITS and all(_int(t, -10_000, 10_000) for t in gd["turned"]))
    _need(_int(gd.get("round_no"), 1, gd["rounds"]) and _int(gd.get("round"), 0, 10 ** 6) and _int(gd.get("offer_n"), 0, 10 ** 6))
    _need(_int(gd.get("burned"), 0, len(LENGTHS[gd["rounds"]])))
    _need(gd.get("phase") == "plan" and gd.get("report") is None)
    _need(gd.get("plans") == {} and gd.get("acks") == [] and gd.get("winners") == [] and gd.get("winner") is None)
    _need(isinstance(gd.get("mandates"), list) and len(gd["mandates"]) == 2 and all(k in MANDATES for k in gd["mandates"]))
    _need(isinstance(gd.get("history"), list) and len(gd["history"]) <= gd["rounds"]
          and all(isinstance(r, list) and len(r) == n and all(_int(v, 0, 100_000) for v in r) for r in gd["history"]))
    _need(isinstance(gd.get("offers"), list) and len(gd["offers"]) <= 3 * n)
    for o in gd["offers"]:
        _need(isinstance(o, dict) and _int(o.get("id"), 0, 10 ** 6) and o.get("from") in seats and (o.get("to") is None or o["to"] in seats))
        for side in ("give", "get"):
            _need(isinstance(o.get(side), dict) and o[side] and all(r in RESOURCES and _int(v, 1, STOCK_CAP) for r, v in o[side].items()))


# ------------------------------------------------------------------ resuming

def resume_game(doc: dict, claims: dict[int, str], names: dict[str, str]) -> Game:
    """Rebuild a saved game for a new room. ``claims`` maps seats to the room players taking them."""
    g = Game.from_dict(copy.deepcopy(doc["game"]))
    for h in g.houses:
        pid = claims.get(h["seat"])
        if pid is not None:
            h.update(ai=False, left=False, pid=pid, name=names[pid])
        else:
            h.update(left=h["left"] or not h["ai"], ai=True, pid=f"ai{h['seat']}")
    return g
