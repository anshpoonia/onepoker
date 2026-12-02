#!/usr/bin/env python3
"""Felt — game night with friends (Texas Hold'em, Liar's Dice). Run:  python3 server.py

Environment variables:
  PORT       port to listen on (default 8000)
  HOST       interface to bind (default 0.0.0.0)
  DATA_DIR   where to snapshot rooms so restarts resume mid-hand
             (default ./data; set to an empty string to disable)
"""
from __future__ import annotations

import asyncio
import logging
import os
import signal
from pathlib import Path

from felt.app import App
from games import DEFAULT_GAME, GAMES

ROOT = Path(__file__).resolve().parent


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "0.0.0.0")
    data_dir = os.environ.get("DATA_DIR", str(ROOT / "data")) or None
    app = App(ROOT / "public", data_dir, games=GAMES, default_game=DEFAULT_GAME)
    await app.start(host, port)
    logging.getLogger("felt").info("Open http://localhost:%d in your browser", port)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            pass
    try:
        await stop.wait()
    finally:
        logging.getLogger("felt").info("Shutting down — saving tables")
        await app.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
