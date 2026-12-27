// Every game the site offers. Each module exports `meta` plus the hooks the
// shell calls (mount, unmount, onState, render, tick, layout, onClick, onKey,
// playerRow, departedRow, hostButtons, overModal, …). To add a game, write a
// module next to these and list it here (and register its server room in
// games/__init__.py).
import * as poker from './poker.js';
import * as dice from './dice.js';
import * as bluff from './bluff.js';
import * as blackjack from './blackjack.js';
import * as bridge from './bridge.js';
import * as mafia from './mafia.js';
import * as inkling from './inkling.js';
import * as getaway from './getaway.js';
import * as tycoon from './tycoon.js';
import * as sovereign from './sovereign.js';
import * as karts from './karts.js';
import * as marshal from './marshal.js';
import * as colossus from './colossus.js';
import * as cairn from './cairn.js';
import * as soot from './soot.js';
import * as kabom from './kabom.js';
import * as sam from './sam.js';

export const GAMES = [karts, soot, cairn, colossus, marshal, sovereign, poker, tycoon, blackjack, bridge, mafia, getaway, inkling, kabom, sam, dice, bluff];
export const byId = Object.fromEntries(GAMES.map((g) => [g.meta.id, g]));
