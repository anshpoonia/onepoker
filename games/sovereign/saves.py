"""Save files: take a Sovereign game home and pick it up again in any room.

A save is a JSON document::

    {"format": "felt-sovereign-save", "version": 1, "engine": VERSION,
     "saved_at": ISO time, "room": code, "round": n, "settings": {...},
     "tribes": [{"id", "name", "tribe", "human", "alive"}], "game": {...}, "check": sha256}

``game`` is the engine's own ``to_dict()``. ``check`` is a SHA-256 of it, so a
file that was damaged (or casually edited) is refused. It is a fingerprint,
not a lock: someone determined enough could recompute it.

Uploads arrive in small base64 pieces (the server takes at most 8 KB per
message), usually gzip-compressed by the browser. Everything in a file is
treated as hostile until checked: sizes are capped before decompressing, and
the game is rebuilt and exercised once before it is accepted.

Loading into a new room means new player ids, so ``remap`` rewrites every
player id inside the game for the people who claimed each tribe.
"""
from __future__ import annotations

import base64
import binascii
import copy
import hashlib
import json
import re
import time
import zlib

from .engine import WILD, Game, _key
from .errors import SovError
from .rules import BUILDS, MAP_SIZES, PERK_INFO, PROMOTIONS, RESOURCES, TECHS, TRIBES, UNITS, VERSION, WONDERS

FORMAT = "felt-sovereign-save"
FORMAT_VERSION = 1
MAX_ENCODED = 3_000_000  # base64 characters accepted for one upload
MAX_JSON = 6_000_000  # bytes once decompressed
MAX_PARTS = 600
PART_CHARS = 7000
_B64 = re.compile(r"^[A-Za-z0-9+/=]*$")
_PID = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
_SIZES = set(MAP_SIZES.values())


def fingerprint(game: dict) -> str:
    return hashlib.sha256(json.dumps(game, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def make_save(code: str, settings: dict, g: Game, names: dict) -> dict:
    game = g.to_dict()
    tribes = [{"id": pid, "name": names.get(pid) or g.players[pid]["name"], "tribe": g.players[pid]["tribe"],
               "human": not g.players[pid]["ai"] or g.players[pid]["left"], "alive": g.players[pid]["alive"]}
              for pid in g.order]
    return {
        "format": FORMAT, "version": FORMAT_VERSION, "engine": VERSION,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "room": code, "round": g.round_no,
        "settings": dict(settings), "tribes": tribes, "game": game, "check": fingerprint(game),
    }


def filename(doc: dict) -> str:
    return f"sovereign-{doc.get('room', 'game')}-round{doc.get('round', 0)}.json"


# ------------------------------------------------------------------ uploads

def decode_upload(parts: list[str], gz: bool) -> dict:
    """Join base64 pieces, undo gzip if the browser compressed, parse JSON."""
    text = "".join(parts)
    if len(text) > MAX_ENCODED:
        raise SovError("That file is too big to be a Sovereign save")
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise SovError("The upload got scrambled — try again") from None
    if gz:
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            raw = d.decompress(raw, MAX_JSON + 1)
        except zlib.error:
            raise SovError("The upload got scrambled — try again") from None
        if len(raw) > MAX_JSON or d.unconsumed_tail:
            raise SovError("That file is too big to be a Sovereign save")
    elif len(raw) > MAX_JSON:
        raise SovError("That file is too big to be a Sovereign save")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise SovError("That isn't a Sovereign save file") from None


# ------------------------------------------------------------------ checking

def _need(cond, why="This save file is damaged"):
    if not cond:
        raise SovError(why)


def _is_int(v, lo, hi) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def check_save(doc) -> dict:
    """Validate a save document; returns a short summary for the lobby."""
    _need(isinstance(doc, dict) and doc.get("format") == FORMAT, "That isn't a Sovereign save file")
    _need(doc.get("version") == FORMAT_VERSION, "That save comes from a different version of the site")
    _need(doc.get("engine") == VERSION, "That save comes from an older version of Sovereign")
    game = doc.get("game")
    _need(isinstance(game, dict))
    _need(doc.get("check") == fingerprint(game), "This save file was changed or damaged")
    _check_game(game)
    g = Game.from_dict(copy.deepcopy(game))
    _need(g.phase == "play", "That game was already over when it was saved")
    try:  # exercise the rebuilt game once: any hidden inconsistency shows up here, not mid-game
        for pid in g.order:
            g.view(pid)
            g.income(pid)
            for u in g.my_units(pid)[:40]:
                g.reach(u)
                g.targets(u)
        g.view(None)
    except SovError:
        raise
    except Exception:
        raise SovError("This save file is damaged") from None
    tribes = [{"id": pid, "name": g.players[pid]["name"], "tribe": g.players[pid]["tribe"],
               "human": not g.players[pid]["ai"] or g.players[pid]["left"], "alive": g.players[pid]["alive"],
               "ai_level": g.players[pid]["level"]} for pid in g.order]
    for t in tribes:  # prefer the names written in the file's tribe list (the room names at save time)
        named = next((x for x in doc.get("tribes") or [] if isinstance(x, dict) and x.get("id") == t["id"]), None)
        if named and isinstance(named.get("name"), str):
            t["name"] = named["name"][:24]
    return {"round": g.round_no, "w": g.w, "h": g.h, "settings": dict(g.settings), "tribes": tribes,
            "saved_at": str(doc.get("saved_at", ""))[:32], "room": str(doc.get("room", ""))[:8]}


def _check_game(gd: dict) -> None:
    w, h = gd.get("w"), gd.get("h")
    _need((w, h) in _SIZES)
    n = w * h
    terrain = gd.get("terrain")
    _need(isinstance(terrain, str) and len(terrain) == n and set(terrain) <= set("gfhmwo"))
    players = gd.get("players")
    order = gd.get("order")
    _need(isinstance(players, dict) and isinstance(order, list) and 2 <= len(order) <= 8)
    _need(sorted(order) == sorted(players) and len(set(order)) == len(order))
    for seat, pid in enumerate(order):
        p = players[pid]
        _need(isinstance(pid, str) and _PID.match(pid) and pid != WILD and isinstance(p, dict))
        _need(p.get("id") == pid and p.get("seat") == seat and p.get("tribe") in TRIBES)
        _need(isinstance(p.get("name"), str) and len(p["name"]) <= 40)
        _need(_is_int(p.get("gold"), 0, 10 ** 7) and _is_int(p.get("level"), 0, 2) and _is_int(p.get("kills"), 0, 10 ** 6))
        techs = p.get("techs")
        _need(isinstance(techs, list) and all(t in TECHS for t in techs) and len(set(techs)) == len(techs))
        _need(isinstance(p.get("explored"), str) and len(p["explored"]) == n and set(p["explored"]) <= {"0", "1"})
        _need(isinstance(p.get("met"), list) and all(q in players for q in p["met"]))
        for flag in ("ai", "alive", "done", "left"):
            _need(isinstance(p.get(flag), bool))
        _need(_is_int(p.get("score_bonus"), 0, 10 ** 6))
        _need(p.get("team") is None or _is_int(p["team"], 1, 4))
    owners = set(players) | {WILD}
    cities = gd.get("cities")
    _need(isinstance(cities, dict) and len(cities) <= 400)
    city_tiles = set()
    for cid, c in cities.items():
        _need(isinstance(c, dict) and c.get("id") == cid and _is_int(c.get("tile"), 0, n - 1))
        _need(c["tile"] not in city_tiles)
        city_tiles.add(c["tile"])
        _need(c.get("owner") is None or c["owner"] in players)
        _need(_is_int(c.get("level"), 1, 200) and _is_int(c.get("pop"), 0, 400) and c.get("radius") in (1, 2))
        _need(isinstance(c.get("name"), str) and len(c["name"]) <= 40 and _is_int(c.get("bonus"), 0, 10 ** 5))
        _need(isinstance(c.get("pending"), list) and all(_is_int(x, 2, 201) for x in c["pending"]))
        _need(isinstance(c.get("perks"), list) and len(c["perks"]) <= 220 and all(k in PERK_INFO for k in c["perks"]))
        for flag in ("capital", "walls", "lookout", "trained", "crown"):
            _need(isinstance(c.get(flag), bool))
    for pid, p in players.items():
        _need(p.get("capital") is None or (p["capital"] in cities and cities[p["capital"]]["owner"] == pid))
    units = gd.get("units")
    _need(isinstance(units, dict) and len(units) <= 3000)
    unit_tiles = set()
    for uid, u in units.items():
        _need(isinstance(u, dict) and u.get("id") == uid and u.get("type") in UNITS and u.get("owner") in owners)
        _need(_is_int(u.get("tile"), 0, n - 1) and u["tile"] not in unit_tiles)
        unit_tiles.add(u["tile"])
        _need(_is_int(u.get("mhp"), 1, 500) and _is_int(u.get("hp"), 1, u["mhp"]))
        _need(_is_int(u.get("mp"), 0, 40) and _is_int(u.get("atk_b"), 0, 5) and _is_int(u.get("mp_b"), 0, 5))
        _need(_is_int(u.get("kills"), 0, 10 ** 5) and _is_int(u.get("steps"), 0, 1000))
        _need(isinstance(u.get("promos"), list) and all(k in PROMOTIONS for k in u["promos"]))
        _need(_is_int(u.get("start"), 0, n - 1))
        for flag in ("moved", "attacked", "acted", "fort", "emb", "fresh", "rested"):
            _need(isinstance(u.get(flag), bool))
    for name, values in (("res", set(RESOURCES)), ("imp", set(BUILDS) | {f"w:{w}" for w in WONDERS}),
                         ("terr", set(cities)), ("lairs", {"wolf", "bear", "titan"})):
        d = gd.get(name)
        _need(isinstance(d, dict) and len(d) <= n)
        for k, v in d.items():
            _need(isinstance(k, str) and k.isdigit() and int(k) < n and v in values)
    for name in ("roads", "ruins"):
        lst = gd.get(name)
        _need(isinstance(lst, list) and len(lst) <= n and all(_is_int(t, 0, n - 1) for t in lst))
    wonders = gd.get("wonders")
    _need(isinstance(wonders, dict) and all(k in WONDERS and _is_int(v, 0, n - 1) for k, v in wonders.items()))
    for name in ("rel", "truce", "war_since"):
        d = gd.get(name)
        _need(isinstance(d, dict))
        for k, v in d.items():
            a, _, b = k.partition("|") if isinstance(k, str) else ("", "", "")
            _need(a in players and b in players and k == _key(a, b))
            _need(v in ("war", "peace", "ally") if name == "rel" else _is_int(v, 0, 10 ** 6))
    _need(isinstance(gd.get("pending"), list) and all(isinstance(c, dict) and c.get("a") in players and c.get("b") in players
                                                       and c.get("to") in ("war", "peace", "ally") for c in gd["pending"]))
    _need(isinstance(gd.get("offers"), list) and all(isinstance(o, dict) and o.get("from") in players and o.get("to") in players
                                                      and o.get("kind") in ("peace", "alliance") and _is_int(o.get("id"), 0, 10 ** 9)
                                                      for o in gd["offers"]))
    slots = gd.get("slots")
    _need(isinstance(slots, list) and all(isinstance(s, list) and all(q in players for q in s) for s in slots))
    _need(_is_int(gd.get("slot_i"), 0, 16) and _is_int(gd.get("round_no"), 1, 10 ** 6) and _is_int(gd.get("round"), 0, 10 ** 9))
    _need(gd.get("crown") is None or gd["crown"] in cities)
    _need(gd.get("crown_holder") is None or gd["crown_holder"] in players)
    for name in ("winners", "eliminated"):
        _need(isinstance(gd.get(name), list) and all(q in players for q in gd[name]))
    st = gd.get("settings")
    _need(isinstance(st, dict) and _is_int(st.get("victory", 0), 0, 2) and _is_int(st.get("rounds", 60), 1, 10 ** 4)
          and _is_int(st.get("teams", 0), 0, 4) and _is_int(st.get("humans", 0), 0, 8))
    _need(gd.get("phase") != "play" or gd["slot_i"] < len(slots))
    for name in ("next_uid", "next_cid", "offer_n", "seq", "fx_n"):
        _need(_is_int(gd.get(name), 0, 10 ** 9))
    _need(isinstance(gd.get("fx"), list) and len(gd["fx"]) <= 500)


# ------------------------------------------------------------------ resuming

def remap(game: dict, mapping: dict) -> dict:
    """A copy of ``game`` with player ids renamed per ``mapping`` (old id → new id)."""
    g = copy.deepcopy(game)

    def m(pid):
        return mapping.get(pid, pid)

    def mk(key):
        a, _, b = key.partition("|")
        return _key(m(a), m(b))

    g["players"] = {m(k): {**v, "id": m(k), "met": [m(q) for q in v["met"]]} for k, v in g["players"].items()}
    g["order"] = [m(q) for q in g["order"]]
    for name in ("rel", "truce", "war_since"):
        g[name] = {mk(k): v for k, v in g.get(name, {}).items()}
    g["pending"] = [{**c, "a": m(c["a"]), "b": m(c["b"])} for c in g["pending"]]
    g["offers"] = [{**o, "from": m(o["from"]), "to": m(o["to"])} for o in g["offers"]]
    for u in g["units"].values():
        u["owner"] = m(u["owner"])
    for c in g["cities"].values():
        if c["owner"]:
            c["owner"] = m(c["owner"])
    if g.get("crown_holder"):
        g["crown_holder"] = m(g["crown_holder"])
    g["slots"] = [[m(q) for q in s] for s in g["slots"]]
    g["winners"] = [m(q) for q in g["winners"]]
    if g.get("winner"):
        g["winner"] = m(g["winner"])
    g["eliminated"] = [m(q) for q in g["eliminated"]]
    return g


def resume_game(doc: dict, claims: dict, names: dict, rng) -> Game:
    """Rebuild a saved game for a new room.

    ``claims`` maps each claimed tribe (its id in the save) to the room player
    taking it over; ``names`` gives those players' names. Human tribes nobody
    claimed are handed to the AI.
    """
    game = doc["game"]
    taken = set(claims.values())
    clash = taken & set(game["players"])
    mapping = dict(claims)
    for old in game["players"]:  # an unclaimed id that happens to equal a new player's id gets renamed
        if old in clash and old not in claims:
            mapping[old] = f"{old[:20]}_x"
    data = remap(game, mapping)
    for old, new in mapping.items():
        p = data["players"][new]
        if old in claims:
            p["ai"] = False
            p["left"] = False
            p["name"] = names.get(new, p["name"])
    for pid, p in data["players"].items():
        if pid not in taken and not p["ai"]:
            p["ai"] = True
            p["left"] = True
            p["level"] = 1
    data["settings"]["humans"] = sum(1 for pid in taken if data["players"][pid]["alive"])
    g = Game.from_dict(data)
    g.resume(rng)
    return g
