"""Writes the tables the browser needs, so the city and the cards exist in one place only.

    python3 -m games.cairn.export

A test fails if ``public/js/cairn/data.js`` is out of date.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import rules as R
from . import world as W

TARGET = Path(__file__).resolve().parents[2] / "public" / "js" / "cairn" / "data.js"


def tables() -> dict:
    return {
        "DAYS": W.DAYS, "SYMBOLS": W.SYMBOLS, "HIRE": W.HIRE, "CAMPS": W.CAMPS, "LEDGES": W.LEDGES, "GORGE": W.GORGE, "FIND_LEDGE": W.FIND_LEDGE,
        "FIND_GORGE": W.FIND_GORGE, "TILES": {**W.LEDGE_TILES, **W.GORGE_TILES}, "STAIRS": W.STAIRS, "LAST": W.LAST, "LAMP": W.LAMP, "LOG": W.LOG,
        "GATE_RANK": W.GATE_RANK, "PANES": W.PANES, "FINDS": W.FINDS,
        "GOODS": R.GOODS, "PLURAL": R.PLURAL, "HAND": R.HAND, "SCOUTS": R.SCOUTS, "CREW_MAX": R.CREW_MAX, "ROW": R.ROW, "START_DECK": R.START_DECK,
        "CARDS": R.CARDS, "GEAR": {k: v[1] for k, v in R.GEAR.items()}, "RELICS": {k: v[1] for k, v in R.RELICS.items()}, "CREW": R.CREW, "WARDENS": R.WARDENS,
        "STARTERS": {k: 0 for k in R.STARTERS}, "MASKS": R.MASKS, "MASK_KEPT": R.MASK_KEPT, "MASK_HUNG": R.MASK_HUNG, "WALL": R.WALL, "BANNERS": R.BANNERS,
    }


def text() -> str:
    head = "// Made by games/cairn/export.py from the server's own tables. Don't edit by hand.\n"
    return head + "".join(f"export const {k} = {json.dumps(v, ensure_ascii=False, separators=(',', ':'))};\n" for k, v in tables().items())


if __name__ == "__main__":
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text(), encoding="utf-8")
    print(f"Wrote {TARGET} ({len(text()) // 1024} KB)")
