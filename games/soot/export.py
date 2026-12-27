"""Writes the tables the browser needs, so the valley and its works exist in one place only.

    python3 -m games.soot.export

A test fails if ``public/js/soot/data.js`` is out of date.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import rules as R
from . import world as W

TARGET = Path(__file__).resolve().parents[2] / "public" / "js" / "soot" / "data.js"


def tables() -> dict:
    return {
        "WORKS": W.WORKS, "TOWNS": W.TOWNS, "BREWHOUSES": W.BREWHOUSES, "MARKETS": W.MARKETS, "MARKET_WORTH": W.MARKET_WORTH, "WAYS": W.WAYS, "ROUNDS": W.ROUNDS,
        "HAND": W.HAND, "COPIES": W.COPIES, "TILES": R.TILES, "RAIL_BEER": R.RAIL_BEER, "SPACES": R.SPACES, "DEAREST": R.DEAREST, "CANAL": R.CANAL, "RAIL": R.RAIL,
        "RAIL_PAIR": R.RAIL_PAIR, "LINKS": R.LINKS, "LOAN": R.LOAN, "LOAN_COST": R.LOAN_COST, "HOUSES": R.HOUSES, "ERAS": R.ERAS,
        "INCOME": [R.income(s) for s in range(R.TOP_INCOME + 1)],
    }


def text() -> str:
    head = "// Made by games/soot/export.py from the server's own tables. Don't edit by hand.\n"
    return head + "".join(f"export const {k} = {json.dumps(v, ensure_ascii=False, separators=(',', ':'))};\n" for k, v in tables().items())


if __name__ == "__main__":
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text(), encoding="utf-8")
    print(f"Wrote {TARGET} ({len(text()) // 1024} KB)")
