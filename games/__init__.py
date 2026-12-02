"""Every game the site offers, keyed by the id clients use in ``create``/``switch``.

To add a game: create ``games/<id>/room.py`` with a ``BaseRoom`` subclass,
register it here, and add a client module under ``public/js/games/<id>``.
"""
from games.dice.room import Room as DiceRoom
from games.poker.room import Room as PokerRoom

GAMES = {
    PokerRoom.GAME: PokerRoom,
    DiceRoom.GAME: DiceRoom,
}

DEFAULT_GAME = PokerRoom.GAME
