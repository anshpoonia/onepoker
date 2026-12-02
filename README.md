# ♠🎲 Felt — game night with friends

Private game rooms in the browser. One person hosts, everyone else joins with a
4-letter code or link. No accounts, no installs, play money only.

**Games**

- **Texas Hold'em**: no-limit poker with play chips. Blinds and heads-up rules,
  min-raise and short all-in rules, side pots, split pots, rebuys, rising blinds.
- **Liar's Dice**: everyone hides dice under a cup and bids on what's on the whole
  table. Call "Liar!" or "Spot on!", lose dice, last cup standing wins. Wild 1s,
  an odds helper, and a running scoreboard across games.

The host can **switch games** between games: everyone stays seated, the room
code and chat carry over.

**Under the hood**

- **Zero dependencies.** Pure Python standard library server + vanilla JS client.
- **Server-authoritative.** Cards and dice live on the server. Each browser only
  ever receives its *own* hole cards or dice, so nobody can peek with dev tools.
- **Survives real life.** Refresh, lose signal, switch apps: you're put straight back
  in your seat. Disconnected players get a grace period, then the table acts for them
  so the game never stalls. Restarting the server resumes rooms mid-hand.
- **Provably fair.** Every deck and every roll of the dice is committed (salted
  SHA-256) before play; when the cards or cups are revealed your browser checks them
  against that commitment.

## Run it locally

```bash
python3 server.py
```

Open <http://localhost:8000>. Friends on the same Wi-Fi can join at
`http://<your-computer's-LAN-IP>:8000`.

Requires Python 3.10+. Nothing to `pip install`.

## Put it online (free)

GitHub Pages only serves static files, and these games need a live server to deal
and keep secrets, so host the server somewhere free (it serves the web page too):

### Render (easiest)

1. Push this folder to a GitHub repository.
2. On <https://render.com> → **New → Blueprint** → pick the repo. `render.yaml` does the rest.
3. Share `https://<your-app>.onrender.com` with your friends.

Free Render services sleep after ~15 minutes without traffic, so the first visit can
take ~30–60 seconds to wake up. While people are connected, it stays awake. A redeploy
resets the server's disk, so finish games before you push changes.

### Anywhere with Docker (Fly.io, Koyeb, Railway, Cloud Run…)

```bash
docker build -t felt . && docker run -p 8000:8000 -v felt-data:/data felt
```

### Optional: page on GitHub Pages, server elsewhere

Publish the `public/` folder on GitHub Pages and point it at your server in
`public/config.js`:

```js
window.FELT_SERVER = "wss://<your-app>.onrender.com/ws";
```

## How to play

1. **Host** picks a game, enters a name and the settings, and creates a room.
2. Share the code (tap it in the top bar to copy an invite link).
3. Once 2+ players are in, the host presses **Start game**.
4. When a game ends, the host can play again or switch to the other game.

### Texas Hold'em

Standard no-limit rules. The game ends when one player has all the chips, or when the
host presses **End game** (a hand in progress is cancelled and bets are returned).
Final standings show everyone's buy-in, final stack and net.

**Keys:** `F` fold · `C` check/call · `R` open raise (↑/↓ adjust, `Enter` confirm, `Esc` cancel).
**Pre-actions:** tick *Check/Fold*, *Check*, *Call* or *Call any* while you wait.

### Liar's Dice

- Everyone starts with the same number of dice (5 by default) and rolls in secret.
- On your turn, **raise the bid** (more dice of any face, or the same number of a
  higher face) or call the last bid **Liar!**
- Cups lift. If the bid holds, the caller loses a die; otherwise the bidder does.
- **Wild 1s** (on by default): 1s count toward every other face. A bid on 1s needs
  only half the quantity (rounded up); going back from 1s needs double plus one.
  You can't open a round on 1s.
- **Spot on!** (on by default): claim the bid is exactly right. Get it right and you
  win a die back; get it wrong and you lose one.
- Whoever lost a die starts the next round. Lose your last die and you're out.
  Last cup standing wins.
- The picker shows the lowest legal bid for every face, how many of each face you
  hold (wilds included), and the **odds** that a bid is true given your own dice.
  The host can turn the odds helper off.

**Keys:** `1`–`6` pick a face · `↑`/`↓` change quantity · `Enter` bid · `L` liar · `S` spot on.

### Host tools (Host tab)

Pause/resume, end game, new game, switch game, change settings, make someone else
host, remove a player. Poker adds chip grants and rebuys; dice adds a scoreboard reset.
If the host disappears for 90 seconds, hosting passes to the next connected player.

## Project layout

```
server.py              entry point (PORT, HOST, DATA_DIR env vars)
felt/                  the shared platform, game-agnostic
  app.py               HTTP + WebSocket server, rooms, persistence, game switching
  room.py              BaseRoom: seats, host, presence, chat, timers, log, saving
  fairness.py          salted SHA-256 commitments for cards and dice
  ws.py                small RFC 6455 WebSocket implementation
games/
  __init__.py          the game registry
  poker/               cards, hand evaluator, hand engine, PokerRoom
  dice/                Liar's Dice match engine, DiceRoom
public/                the web client (no build step)
  js/app.js            shell: home page, rooms, drawer, host tools, modals
  js/games/            one module per game (poker.js, dice.js) + registry
  js/{net,sound,fair,table,forms,util}.js   shared client libraries
tests/                 unit, fuzz, chaos and end-to-end tests
```

### Adding a game

1. **Server:** create `games/<id>/room.py` with a `BaseRoom` subclass. Set `GAME`,
   `TITLE`, `DEFAULT_SETTINGS`, `SETTINGS_SCHEMA`, a `Player` dataclass, and implement
   the hooks you need (`on_join`, `on_leave`, `player_view`, `game_view`, `dump`/`load`,
   `cmd_<action>` handlers). Register it in `games/__init__.py`.
2. **Client:** create `public/js/games/<id>.js` exporting `meta` (title, blurb,
   settings fields) plus `mount`, `render`, `onState` and the drawer hooks; list it in
   `public/js/games/index.js`.

Rooms, codes, reconnects, chat, reactions, host handoff, persistence, rate limiting and
game switching come for free.

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

114 tests, including:

- **Fuzzers.** They play thousands of random poker hands and hundreds of random dice
  games, mixing in illegal moves and mid-game save/restore. Poker checks that chips
  are conserved, nobody wins more than they covered, the best hand always wins part
  of the pot, and every hand ends. Dice checks that dice change by exactly one per
  call, every reveal verifies against its commitment, and every game ends with one
  winner.
- **Chaos tests.** They throw random joins, leaves, kicks, disconnects, timeouts and
  pauses at both kinds of room. They assert the ledger always balances and a running
  game is never left with nobody on the clock.
- **End-to-end tests.** They drive the real server over real sockets: no leaked cards
  or dice, stale and out-of-turn moves rejected, reconnects, game switching, and
  restart mid-round.

## Architecture notes

- **One event loop, no locks.** Every client message is handled synchronously, so each
  action is atomic. Timers (turn clocks, runouts, reveals, next hand) run on the same loop.
- **Intent, not state.** Clients send `{"t":"bid","q":7,"face":4,"seq":17}`. The `seq`
  stamp means a double-click or a late click from a stale screen can never act on a
  decision you didn't see.
- **Snapshots, coalesced.** After any change each player gets a personal snapshot of the
  room. Only the newest snapshot is queued per connection, so a slow phone can't build a
  backlog.
- **Hardening.** Per-connection rate limiting, 8 KB message cap, heartbeats to drop dead
  sockets, path-traversal-safe static serving, input validation on every field, and
  client commands can only reach `cmd_*` handlers.
