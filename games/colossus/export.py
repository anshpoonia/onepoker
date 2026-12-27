"""Writes the tables the browser needs, so the map and the cards exist in one place only.

    python3 -m games.colossus.export

A test fails if ``public/js/colossus/data.js`` is out of date.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import rules as R
from . import world as W

TARGET = Path(__file__).resolve().parents[2] / "public" / "js" / "colossus" / "data.js"


def tables() -> dict:
    return {
        "HEXES": {h: [k, *W.AT[h], W.NAMES[h]] for h, k in W.HEXES.items()},
        "HOMES": {h: list(at) for h, at in W.HOMES.items()},
        "STATIONS": list(W.STATIONS), "MEETINGS": list(W.MEETINGS), "HEART": W.HEART,
        "RIVERS": sorted(sorted(r) for r in W.RIVERS), "YIELDS": W.YIELDS, "SHORE": sorted(W.SHORE),
        "GOODS": list(R.GOODS), "TOPS": list(R.TOPS), "BOTTOMS": list(R.BOTTOMS), "COST_IN": R.COST_IN, "COGS": list(R.COGS),
        "PERKS": R.PERKS, "GIFTS": R.GIFTS, "BUILDINGS": R.BUILDINGS, "STARS": R.STARS, "BOARDS": R.BOARDS, "PEOPLES": R.PEOPLES,
        "FORD": list(R.FORD), "STRIDE": list(R.STRIDE), "TALENTS": {p: R.talents(p) for p in R.PEOPLES}, "BLUEPRINTS": R.BLUEPRINTS,
        "ENCOUNTERS": R.ENCOUNTERS, "AMBITIONS": R.AMBITIONS, "TIERS": R.TIERS, "SURVEYS": R.SURVEYS, "HEART_WORTH": R.HEART_WORTH,
        "MAX": {"might": R.MAX_MIGHT, "favour": R.MAX_FAVOUR, "workers": R.MAX_WORKERS, "dial": R.DIAL, "stars": R.STARS_TO_END},
        "DECK": {str(n): R.DECK.count(n) for n in sorted(set(R.DECK))},
    }


def text() -> str:
    head = "// Made by games/colossus/export.py from the server's own tables. Don't edit by hand.\n"
    return head + "".join(f"export const {k} = {json.dumps(v, ensure_ascii=False, separators=(',', ':'))};\n" for k, v in tables().items())


if __name__ == "__main__":
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text(), encoding="utf-8")
    print(f"Wrote {TARGET} ({len(text()) // 1024} KB)")
