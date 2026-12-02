# ♠ Felt — Texas Hold'em with friends

Private no-limit Hold'em tables in the browser. One person hosts, everyone else
joins with a 4-letter code or link. No accounts, no installs, play money only.

- **Zero dependencies.** Pure Python standard library server + vanilla JS client.
- **Server-authoritative.** The deck lives on the server. Each browser only ever
  receives its *own* hole cards, so nobody can peek with dev tools.
- **Real rules.** Blinds and heads-up rules, min-raise and short all-in (non-reopening)
  rules, uncalled bets returned, side pots, split pots with odd-chip rules.
- **Survives real life.** Refresh, lose signal, switch apps: you're put straight back
  in your seat. Disconnected players get a grace period, then auto check/fold and
  sit out. Restarting the server resumes tables mid-hand.
- **Provably fair shuffle.** Every deck is committed (SHA-256) before the deal; when the
  hand ends your browser verifies every card that was shown against that commitment.

## Run it locally

```bash
python3 server.py
```

Open <http://localhost:8000>. Friends on the same Wi-Fi can join at
`http://<your-computer's-LAN-IP>:8000`.

Requires Python 3.10+. Nothing to `pip install`.

## Put it online (free)

GitHub Pages only serves static files, and a poker table needs a live server to deal
cards and keep secrets, so host the server somewhere free (it serves the web page too):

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

If you want the URL to be your GitHub Pages site, publish the `public/` folder there and
set the server address in `public/config.js`:

```js
window.FELT_SERVER = "wss://<your-app>.onrender.com/ws";
```

## How to play

1. **Host** enters a name, starting chips and blinds, and creates a table.
2. Share the code (tap it in the top bar to copy an invite link).
3. Once 2+ players are seated, the host presses **Start game**. Hands deal automatically.
4. The game ends when one player has all the chips, or whenever the host presses
   **End game** (a hand in progress is cancelled and bets are returned). Final standings
   show everyone's buy-in, final stack and net.

**Keyboard:** `F` fold · `C` check/call · `R` open raise (↑/↓ adjust by a big blind,
`Enter` confirm, `Esc` cancel).

**Pre-actions:** while waiting, tick *Check/Fold*, *Check*, *Call* or *Call any* and it
fires the moment it's your turn.

**Host tools** (Host tab): pause/resume (no new hands, no turn timer), end game, new game,
change blinds/ante/timer (applies next hand), blinds that double every N minutes,
rebuys on/off, add chips to any player, make someone else host, remove a player.
If the host disappears for 90 seconds, hosting passes to the next connected player.

## Project layout

```
server.py            entry point (PORT, HOST, DATA_DIR env vars)
poker/
  cards.py           deck + CSPRNG shuffle
  evaluator.py       7-card hand evaluator and hand names
  engine.py          one hand of Hold'em: betting, side pots, showdown (pure logic)
  fairness.py        per-card deck commitment
  room.py            table: seats, host controls, timers, ledger, persistence
  app.py             HTTP + WebSocket server, connections, snapshots
  ws.py              small RFC 6455 WebSocket implementation
public/              the web client (no build step)
tests/               unit, fuzz, chaos and end-to-end tests
```

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

76 tests, including a fuzzer that plays thousands of random hands (with illegal actions
and mid-hand save/restore mixed in) and checks after every step that chips are conserved,
nobody wins more than they covered, the best hand always wins part of the pot, and every
hand terminates. A room-level chaos test throws random joins, leaves, disconnects,
timeouts, rebuys and chip grants at a table and asserts the ledger always balances and the
table never gets stuck. End-to-end tests drive the real server over real sockets.

## Architecture notes

- **One event loop, no locks.** Every client message is handled synchronously, so each
  action is atomic. Timers (turn clock, all-in runout pacing, next hand) run on the same loop.
- **Intent, not state.** Clients send `{"t":"act","action":"raise","amount":120,"seq":17}`.
  The `seq` stamp means a double-click or a late click from a stale screen can never act
  on a decision you didn't see.
- **Snapshots, coalesced.** After any change each player gets a personal snapshot of the
  table. Only the newest snapshot is queued per connection, so a slow phone can't build a backlog.
- **Hardening.** Per-connection rate limiting, 8 KB message cap, heartbeats to drop dead
  sockets, path-traversal-safe static serving, input validation on every field.
