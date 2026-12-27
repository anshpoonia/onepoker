"""Every game the site offers, keyed by the id clients use in ``create``/``switch``.

To add a game: create ``games/<id>/room.py`` with a ``BaseRoom`` subclass,
register it here, and add a client module under ``public/js/games/<id>``.
"""
from games.blackjack.room import Room as BlackjackRoom
from games.bluff.room import Room as BluffRoom
from games.bridge.room import Room as BridgeRoom
from games.colossus.room import Room as ColossusRoom
from games.dice.room import Room as DiceRoom
from games.cairn.room import Room as CairnRoom
from games.getaway.room import Room as GetawayRoom
from games.inkling.room import Room as InklingRoom
from games.kabom.room import Room as KabomRoom
from games.karts.room import Room as KartsRoom
from games.mafia.room import Room as MafiaRoom
from games.marshal.room import Room as MarshalRoom
from games.poker.room import Room as PokerRoom
from games.sam.room import Room as SamRoom
from games.soot.room import Room as SootRoom
from games.sovereign.room import Room as SovereignRoom
from games.tycoon.room import Room as TycoonRoom

GAMES = {
    PokerRoom.GAME: PokerRoom,
    DiceRoom.GAME: DiceRoom,
    BluffRoom.GAME: BluffRoom,
    BlackjackRoom.GAME: BlackjackRoom,
    BridgeRoom.GAME: BridgeRoom,
    MafiaRoom.GAME: MafiaRoom,
    InklingRoom.GAME: InklingRoom,
    GetawayRoom.GAME: GetawayRoom,
    TycoonRoom.GAME: TycoonRoom,
    KartsRoom.GAME: KartsRoom,
    SovereignRoom.GAME: SovereignRoom,
    MarshalRoom.GAME: MarshalRoom,
    ColossusRoom.GAME: ColossusRoom,
    CairnRoom.GAME: CairnRoom,
    SootRoom.GAME: SootRoom,
    KabomRoom.GAME: KabomRoom,
    SamRoom.GAME: SamRoom,
}

DEFAULT_GAME = PokerRoom.GAME
