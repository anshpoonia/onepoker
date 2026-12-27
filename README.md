# 🎖️🏎️♠🂡👑🏙️🎲🃏🔪✏️🚨💥 Felt — game night with friends

Private game rooms in the browser. One person hosts, everyone else joins with a
4-letter code or link. No accounts, no installs, play money only.

![The home page: every game is a little scene on a turntable](docs/images/home.jpg)

**Games**

- **House of Karts**: a 3D kart racer on a giant card table, for 1–10 players plus robots.
  Your weapons are playing cards: drive through them, hold up to three, and play a suit
  together for more. Drift boosts, slipstreams, three circuits, and a chip battle on a
  turning roulette wheel. Keyboard, phone or gamepad.
  **[How to play House of Karts →](docs/karts.md)**
- **Soot**: one green valley and two ages of industry. Dig canals, then lay railways over the top of
  them. Build mines, mills and breweries, burn each other's coal, and sell what you make to anyone
  who'll share a beer. A 3D valley that gets dirtier as you go, undo, robots and save files.
  **[How to play Soot →](docs/soot.md)**
- **Cairn**: a lost city high in the mountains, and five days before the pass closes. Build a deck
  of gear and relics, send scouts into the ruins, settle whatever guards them, and carry a lamp
  and a log to the gate at the bottom of the stair. A 3D city in the mist, undo, robots and
  save files. **[How to play Cairn →](docs/cairn.md)**
- **Colossus**: six rival nations, one broken valley, and a fallen war machine in the middle of it. A big engine-building strategy game: four columns, each with a top action and a
  bottom one, goods that lie on the map for the taking, secret battles, strangers with
  stories, and a fallen giant in the middle. Six nations, six boards, a 3D map, robots and
  save files. **[How to play Colossus →](docs/colossus.md)**
- **Marshal**: world conquest the classic way, on a 3D world map of its own. Claim 42
  territories, raise armies, roll the dice, hold continents and cash in cards. Play for
  the whole world, a secret mission or every capital, with 1–6 people and up to 5 robots.
  **[How to play Marshal →](docs/marshal.md)**
- **Sovereign**: an original strategy game where the map is a clock. Worlds circle a dying
  star in 3D, and you score when yours line up. Every round everyone secretly picks two
  of five commands, then the whole table's plans play out at once. The future sky is
  visible to all, there are no dice, and every so often the star swallows an orbit.
  1–6 players plus AI Houses, 8 Houses with their own powers, trading, secret goals, and
  save files. **[How to play Sovereign →](docs/sovereign.md)**
- **Texas Hold'em**: no-limit poker with play chips. Blinds (the big blind is always
  double the small blind) and heads-up rules, min-raise and short all-in rules, side
  pots, split pots, showdown order with mucking, rebuys, rising blinds. A **Hands** tab
  shows how hands rank and highlights the one you have now.
- **Tycoon: India edition**: a property-trading game for 2–8 players. Buy cities from Margao
  to Mumbai, collect whole states, build, mortgage, trade, and be the last one standing. Classic
  rules by default. Or switch on company shares, where every city is split into 10 shares and
  rent is paid out like a dividend. **[How to play Tycoon →](docs/tycoon.md)**
- **Blackjack**: everyone plays against the house. The host picks a 1, 2, 4, 6 or
  8-deck shoe and how deep it's dealt, so card counting really works. Blackjack pays
  3:2, with insurance, doubles, splits and optional surrender.
- **Bridge**: the classic partnership strategy game. Bid a contract with your partner,
  then make it. Robots fill empty seats (1–4 people can play), and a built-in coach
  explains every bid, suggests calls and cards, and shows all four hands after each deal.
- **Mafia**: the social deduction classic for 4–16 players. Secret roles (Mafia,
  Doctor, Detective, Villagers), night kills, morning announcements and a town vote.
  The site is the narrator, so everyone plays. **[How to play Mafia →](docs/mafia.md)**
- **Getaway**: an original heist game where nobody waits for a turn. Each room,
  everyone secretly picks Sneak, Grab or Run; all the noise adds up on one shared alarm
  that trips at a secret level, and everyone who stayed loses their bag. Learn it in 20
  seconds. **[How to play Getaway →](docs/getaway.md)**
- **Inkling**: one person draws a secret word, everyone races to guess it. Live drawing
  with brush, fill bucket, eraser and undo; faster guesses score more; hard words are
  worth more; add your own inside-joke words. **[How to play Inkling →](docs/inkling.md)**
- **Kabom**: a memory game with shouting. Four face-down cards each, and you only ever see
  two, once. Swap your way to the lowest total, shout MATCH and MINE on anyone's turn, and
  call KABOM when you think you're lowest. 2–10 players.
  **[How to play Kabom →](docs/kabom.md)**
- **Sâm** (Sâm Lốc): Vietnam's ten-card shedding game for 2–5 players. Beat the table or
  pass, chop a 2 with four of a kind, block a player on their last card, or declare Sâm
  and dare anyone to beat you once. **[How to play Sâm →](docs/sam.md)**
- **Liar's Dice**: everyone hides dice under a cup and bids on what's on the whole
  table. Call "Liar!" or "Spot on!", lose dice, last cup standing wins. Wild 1s,
  an odds helper, and a running scoreboard across games.
- **Bluff**: the whole deck is dealt out. Put cards down face down and say what
  they are; lie as much as you dare. Call "Bluff!" on the last play, and whoever was
  wrong picks up the pile. Empty your hand to get out.

The host can **switch games** between games: everyone stays seated, the room
code and chat carry over.

![A hand of Texas Hold'em](docs/images/poker.jpg)

**Under the hood**

- **Zero dependencies.** Nothing to install: a pure Python standard library server + vanilla JS client
  (the 3D uses a copy of Three.js that ships in this repo).
- **Drawn like a comic.** Ink round everything, flat colour, printer's dots for shade. Each game has
  its own 3D scene behind it: a card table, a valley that fills with smoke, a lost city, a mansion
  with its front cut away. Cards, buttons and text always lie flat and sharp on top, so they're easy
  to read and to press. No picture or model files: it's all made in code.
- **Easy on the server, and on your device.** Each player's own browser does all the drawing,
  and stops when nothing is moving. If a device can't keep up, the picture gets a little coarser
  by itself. Untick **3D scenes behind the game** in the Players tab to play without them; devices
  without WebGL do that on their own. Three palettes: burgundy, moss, taupe.
- **The side panel gets out of the way.** The big board games start with chat tucked away. The
  button at the top right brings it back, and each kind of game remembers what you chose.
- **Server-authoritative.** Cards and dice live on the server. Each browser only
  ever receives its *own* hole cards or dice, so nobody can peek with dev tools.
- **Survives real life.** Refresh, lose signal, switch apps: you're put straight back
  in your seat. Disconnected players get a grace period, then the table acts for them
  so the game never stalls. Restarting the server resumes rooms mid-hand.
- **Provably fair.** Every deck and every roll of the dice is committed (salted
  SHA-256) before play; when the cards or cups are revealed your browser checks them
  against that commitment. In Bluff, the whole deal, including the hidden leftover
  cards, is revealed and checked when the game ends. In Blackjack, every shoe's order
  is locked in before the first bet, so the dealer can't react to what you bet, and it
  is published and checked when the shoe is retired. In Mafia, every role is sealed
  before night 1 and unsealed at the end, so nobody (not even the host) can swap them.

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

The rules the table enforces:

- **Blinds:** the host sets the small blind and the big blind is always double. With
  three or more players the small blind sits left of the button. Heads-up, the button
  posts the small blind, acts first before the flop and last after it. Short blinds
  post what they can and are all-in, but the full big blind still has to be called.
- **Minimum bet and raise:** the smallest bet is the big blind. A raise must add at
  least as much as the last bet or raise this round. With a 50 big blind, the first
  raise is to at least 100; after a raise to 100 the next is to at least 150; after a
  raise to 250 (a raise of 150) the next is to at least 400. The raise box shows the
  minimum, and the server refuses anything smaller.
- **Short all-ins:** going all-in for less than a full raise is always allowed, but it
  doesn't reopen the betting for players who already acted (unless several short
  all-ins add up to a full raise).
- **Showdown:** the last player to bet or raise on the river shows first; if the
  river was checked, the first player left of the button does. After that, a hand that
  can't beat or tie the best one shown is mucked unseen (you can still show it
  afterwards). If anyone is all-in, every hand is turned face up.
- **Pots:** uncalled bets come back, side pots are built for every all-in, and an odd
  chip in a split pot goes to the winner closest to the left of the button.
- **Time:** when your timer runs out you check if you can, otherwise you fold.

- **Between hands the table waits** so you can talk the hand over. Everyone taps
  **I'm ready**, and the next hand is dealt once everyone at the table is ready. People
  who are disconnected don't hold it up. The host can **Deal now** at any time, or turn
  on *Deal the next hand automatically* in the settings to deal after a short pause.
- **Show my cards:** after a hand, anyone who was dealt in (even if they folded) can
  turn their cards face up for the table.
- **Your cards stay visible after you fold** (dimmed, with "You had …"). Turn this off in
  the Players tab if you prefer them hidden.

**Keys:** `F` fold · `C` check/call · `R` open raise (↑/↓ adjust, `Enter` confirm, `Esc` cancel).
**Pre-actions:** tick *Check/Fold*, *Check*, *Call* or *Call any* while you wait.

### House of Karts

Full guide: **[docs/karts.md](docs/karts.md)**.

- **A grand prix of heats:** races on three circuits, and chip battles on The Wheel. Points for
  places, the fastest lap and the most hits. The leader starts the next heat at the back.
- **Cards are weapons.** ♦ boost, ♠ dart, ♣ trap, ♥ shield. Two or three of a suit played
  together become rams, homing darts, minefields and shockwaves. The back of the pack draws
  better cards.
- **Robots** fill the grid in three strengths. Each picks one of the people as its rival and
  races near them, so everyone has somebody to fight, not only whoever is in front.
- **Nobody is left stranded.** If a connection drops, a phone locks or a tab slows to a
  crawl, another player's browser drives that kart until its owner is back.
- **Light on the server.** Browsers do the driving, robots and drawing. The server passes
  positions on and referees. On the laptop it was built on, a full race of ten players used
  a little over 2% of one processor core and sent each player around 6 KB a second.

**Keys:** arrows or `WASD` drive · `Shift` drift · `Space` play your cards · `1`–`3` pick one ·
`C` look back · `R` back on the road · `F` full screen · `Tab` watch someone else.

### Soot

Full guide: **[docs/soot.md](docs/soot.md)**.

- **Two actions a turn**, and every action costs a card. Build, link, develop, sell, borrow or scout.
- **Everything is connected.** Coal comes from the nearest colliery that's joined up, iron from
  anywhere, and most goods need a beer to sell. Use somebody else's and you're helping them too.
- **Spend least and you go first** next round.
- **Two ages.** When the cards run out, links and finished works score. Then the canals are filled in,
  the oldest works come down, and it all happens again with railways.
- **Undo** your whole turn, one step at a time.
- **Robots** in three strengths fill the table or take over for anyone who leaves. They never see
  your cards or the deck. The host can save a game to a file and carry on another day.
- **Light on the server.** A robot's move usually takes about a thousandth of a second (at worst
  about a hundredth), and an update in a four-player game is about 4 KB. The browser draws the
  valley, and only when something moves.

**Keys:** `1`–`8` pick a card · `B` build · `L` link · `S` sell · `D` develop · `O` borrow · `C` scout ·
`P` pass · `Enter` confirm · `U` undo · `E` end turn · `Esc` close.

### Cairn

Full guide: **[docs/cairn.md](docs/cairn.md)**.

- **One action a turn**, and as many quick things as you like. When you can't or won't do any
  more, finish for the day. There are five days.
- **Every card does two jobs.** Play it for what it says, or put it down for the travel symbols
  in its corner. The game suggests the cards you'll miss least.
- **Find new places** for a mask, a good haul and trouble: a scout still standing beside a
  warden at nightfall catches a chill, a card worth −1 that clogs your deck.
- **Every night** relics replace gear on the traders' wagon, and what you used goes under your deck.
- **The stair is a race.** Your lamp leads and your log follows, bringing crew. The first lamps
  through the gate score extra.
- **Undo** anything on your own turn, unless it turned over something hidden.
- **Robots** in three strengths fill the table or take over for anyone who leaves. They never see
  your cards or the decks. The host can save a game to a file and carry on another day.
- **Light on the server.** A robot's move takes about a quarter of a thousandth of a second (at
  worst about a hundredth), and an update in a four-player game is about 4 KB. The browser draws
  the city, and only when something moves.

**Keys:** `1`–`9` pick a card · `Enter` confirm · `E` end turn · `U` undo · `C` `W` `S` city, wagon,
stair · `Esc` close.

### Colossus

Full guide: **[docs/colossus.md](docs/colossus.md)**.

- **Pick a column, never the same one twice running.** Do its top action (march, drill, barter,
  work), then pay goods for the one underneath (refit, raise, build, enlist). Every board pairs
  them differently.
- **Everything is out in the open.** Workers and goods stay on the map until you spend them, and
  whoever takes the territory takes the goods. Only cards and ambitions are secret.
- **Walkers change the rules.** Each of your four teaches your leader and every walker something:
  fording rivers, longer strides, and two talents only your people have.
- **Neighbours matter.** A recruit pays you whenever you or the people beside you take their action.
- **Battles are a bluff.** Both sides dial might in secret and add cards. Both pay, and ties go to
  the attacker.
- **The sixth star ends it on the spot**, and favour decides what everything is worth.
- **Robots** in three strengths fill the table or take over for anyone who leaves. They never see
  your cards or ambitions. The host can save a game to a file and carry on another day.
- **Light on the server.** A robot's move takes about half a thousandth of a second (at worst a
  fiftieth), and an update in a six-player game is about 4 KB. The browser draws the map, and
  only when something moves.

**Keys:** `1`–`5` pick a column · `Enter` confirm · `E` finish marching, end turn · `Esc` back.

### Marshal

Full guide: **[docs/marshal.md](docs/marshal.md)**.

- **The rules you know.** Claim or deal the map; reinforce, attack, fortify; three dice against
  two, ties to the defender; continent bonuses; card sets worth 4, 6, 8, 10, 12, 15 and up; a
  beaten player's cards. Two people get a neutral third army.
- **Three ways to win:** the whole world, secret missions, or everyone's capital. An optional
  round limit.
- **House rules** the host can switch: sets with fixed values, fortifying along a chain,
  defenders choosing their dice, placing 3 or 5 armies at a time.
- **Helpful, not bossy.** Your exact chance of taking a territory before you roll, one button to
  roll to the end, and a view of who is close to holding each continent.
- **Robots** in three strengths fill the table or take over for anyone who leaves, and a friend
  who's watching can take over from them. They never see your cards or your mission.
- **Light on the server.** A robot's move takes a few thousandths of a second at worst, and
  a full six-army war is about 3 KB per update. The map, pieces and dice are drawn by the browser.

**Keys:** `Enter` confirm · `1`–`3` dice · `A` all in · `E` stop, end turn · `Esc` undo ·
`C` colour by continent · `+`/`-` zoom.

### Sovereign

Full guide: **[docs/sovereign.md](docs/sovereign.md)**.

- **A moving map.** Five orbits turn at different speeds, so links between worlds, and the
  lines that score, change every round. The timeline shows any future sky, what each line
  will pay, and how your current plan changes it.
- **Two of five commands a round:** Harvest, Forge, Sail, Raise, Turn. Commands you rest
  charge up, and everyone can see everyone's charges.
- **No luck after the deal.** Battles are arithmetic. A tie destroys both fleets.
- **The star swells** twice a game and swallows its nearest orbit. The last sky counts double.
- **Trading** with players, AI Houses and the bank; two public mandates and a secret ambition each.
- **8 Houses** with one rule-bending power each. **AI Houses** in three strengths fill seats and
  take over for anyone who leaves. They plan with only what a player can see.
- **Easy on the server.** It stores plans, plays a round out in milliseconds and sends a few
  kilobytes. All the 3D, previews and animation run in the browser (WebGL 2, with a flat
  2D map as a fallback or by choice).
- **Save and load:** the host downloads the game as a small file and loads it into any
  Sovereign room later. Every field is checked before it's accepted.

**Keys:** `1`–`5` commands · `←`/`→` look ahead · `Enter` lock in · `Esc` close · `Space` skip the show.

### Tycoon: India edition

Full guide: **[docs/tycoon.md](docs/tycoon.md)**.

- Roll and move around a 40-space board of India: 22 cities in 8 states (Goa to
  Maharashtra), 4 railway stations, Power Grid and Jal Board, and Payday (₹200).
- Two 18-card decks: **Kismat** (your own luck) and **Breaking News** (markets and the nation).
- **Classic rules** (the default): buy what you land on, or pass and it's auctioned. Own every
  city in a state for double rent, and build there evenly, while the bank's 32 houses and 12
  towers last. Mortgage for half the price. Trade whole properties any time. A bankrupt player's
  cities go to whoever they owed, or to auction. The last tycoon standing wins.
- **Company shares** (the other set of rules): every property is 10 shares and rent is split among
  the shareholders. Over half a state's shares makes you its **Chair** (♛), the only one who can
  build there. Float shares in open or blind auctions, sell them to the bank, or trade them.
- The host can set a round limit with either. Then the highest net worth wins.

**Keys:** `R`/`Space` roll · `B` buy · `E` end turn · `Esc` close a panel.

### Blackjack

Standard American casino rules, everyone against the dealer:

- **Betting:** pick chips and press *Bet*. Once someone bets, everyone else has 15
  seconds; the cards come out as soon as everyone has bet or chosen *Sit out*. Tick
  *Same bet every round* to keep playing without touching anything.
- **The deal:** two cards face up for each player; the dealer gets one up and one face
  down. If the dealer shows an ace, **insurance** is offered (costs half your bet, pays
  2:1; with a blackjack it's "even money"). If the dealer shows an ace or a ten, the dealer
  **peeks**, and a dealer blackjack ends the round at once.
- **Your turn:** **Hit**, **Stand**, **Double** (any first two cards, one more card),
  **Split** pairs of equal value (up to 4 hands, double after split allowed, split aces
  get one card each), and **Surrender** if the host enables it.
- **The dealer** draws to 17 and stands on soft 17, or hits it if the host picks H17.
- **Payouts:** blackjack 3:2 (rounded down to whole chips), wins 1:1, ties push. A 21
  after a split isn't a blackjack.
- **The shoe:** 1, 2, 4, 6 or 8 decks, reshuffled at the cut card (the host sets how deep,
  50–90%). The shoe and discard tray on the table show how much is left. Cards dealt
  since the shuffle stay dealt, so counting pays off, especially with fewer decks
  and a deep cut.
- **Hints** (on by default): the basic-strategy move for your hand, your chance of busting
  if you hit, and the dealer's chance of busting.
- **Count helper** (off by default, so counting stays a skill): the Hi-Lo running count and
  true count, shown under the shoe.
- The table runs until the host closes it. Final standings show everyone's net, plus
  the house's.

**Keys:** `H` hit · `S` stand · `D` double · `P` split · `R` surrender · `Y`/`N`
insurance · `Enter` place your bet.

### Bridge

New to bridge? Open **📖 How to play** at the table for a full guide. The short version:

- Four seats: you and the player opposite are partners against the other two. Empty
  seats are played by **robots**, and a robot also plays for anyone who is away. The first
  two people to join sit together as partners; anyone can pick a free seat in the lobby
  or between deals.
- Each player gets 13 cards. Count **high-card points** (A 4, K 3, Q 2, J 1): about 12+ to
  open the bidding, and about 25 between partners for a game.
- **The auction:** starting with the dealer, everyone bids, passes, doubles or redoubles.
  A bid like **2♥** promises 6 + 2 = 8 tricks with hearts as trumps. Each bid must be
  higher (♣ < ♦ < ♥ < ♠ < NT). Three passes in a row end it; the last bid is the
  **contract**.
- **The play:** the declarer's left-hand opponent leads, the **dummy** (declarer's partner)
  lays their cards face up, and the declarer plays both hands. Follow suit if you can;
  trumps beat everything else.
- **Scoring:** standard contract bridge scoring, Chicago style. Each game is 4 deals by
  default with rotating vulnerability, and the higher total wins. Game and slam bonuses,
  doubled and redoubled contracts, overtricks and undertricks are all scored exactly.
- **Coach mode** (on by default): explains every call in plain English (tap a call in the
  auction), suggests a bid or card with the reason, and shows your point count and
  shape. After every deal all four hands go face up. The host can pause to study them.
- The robots and the coach use a small natural bidding system, written out in the guide:
  5-card majors, 15–17 1NT, weak twos, simple raises, overcalls and takeout doubles.

**Keys:** `1`–`7` pick a level · `C`/`D`/`H`/`S`/`N` bid · `P` pass · `X` double ·
`Enter` plays the coach's suggestion.

### Mafia

The full rules, strategy tips and a sample game are in **[docs/mafia.md](docs/mafia.md)**,
written to share with friends who have never played. The short version:

- Everyone gets a secret role. The **Mafia** (about 1 in 4) know each other; the **Doctor**
  protects someone each night, the **Detective** investigates someone, and **Villagers**
  have only their vote.
- **Night:** everyone taps a player (Villagers pick a suspect, so nobody can tell who has a
  power). The Mafia see each other's picks and have a private chat. **Morning:** the death
  is announced and the dead player's role revealed. **Day:** discuss, then vote. Votes are
  public, and most votes is out; a tie or a Skip majority means nobody is.
- The **Town** wins when every Mafia member is gone; the **Mafia** win once they're as
  many as everyone else. The end screen reveals every role, a night-by-night recap and
  the Mafia's secret chat.
- The dead become **ghosts**: they see everything and talk only in the ghost chat. Late
  arrivals watch with public information only. Phases end early once everyone has acted.
- Per-device options in the Players tab: a **narrator voice** that reads each phase aloud,
  and **Hide my role** (blur your role until you hold 👁) for playing in the same room.

### Getaway

Full guide: **[docs/getaway.md](docs/getaway.md)**.

- A game is a few heists (5 by default). Each heist is seven rooms and then the vault.
- Every room, everyone still inside picks in secret: **Sneak** (1 share, 1 noise), **Grab**
  (2 shares, 2 noise) or **Run** (bank your bag, safe). The picks flip all at once.
- The noise goes on one shared meter. The alarm trips at a secret level inside a range
  everyone can see. If it trips, everyone who stayed loses this heist's bag.
- Twists: 🐕 guard dogs (+3 noise, more cash), ☕ coffee breaks (meter −4), and a 💎
  diamond that only a *lone* grabber gets.
- The screen shows the odds of the alarm if everyone sneaks or grabs. Each heist's alarm
  setting and rooms are sealed before the first room and checked when it ends.

**Keys:** `S`/`1` sneak · `G`/`2` grab · `R`/`3` run.

### Inkling

Full guide: **[docs/inkling.md](docs/inkling.md)**.

- Each turn one player picks a word (Easy ×1, Medium ×1.25, Hard ×1.5, or one of the
  room's own words) and draws it; nobody else knows it.
- Guesses go in the chat. Wrong guesses are public, near misses get a private "close!",
  and right answers are never shown: you score and then chat with the others who got it.
- Faster guesses score more, and the artist scores for everyone who gets it. Hint letters
  appear as time runs out. Everyone draws once per round.
- The host can add **your own words** (comma separated) or play with only those.
- At the end, a **gallery** shows every drawing from the game, ready to save.

**Keys (while drawing):** `B` brush · `F` fill · `E` eraser · `Z` undo · `1`–`5` or `[` `]` size.

### Kabom

Full guide: **[docs/kabom.md](docs/kabom.md)**.

- **Your turn:** draw, then swap the card in for one of yours or discard it. Action cards
  (Peek, Swap, Peek & Swap) work only on the turn you draw them.
- **Any time:** MATCH a card with the top of the pile (yours or anyone's), or call MINE to
  take the top card. First shout wins; a wrong MATCH costs a penalty card; being too slow
  costs nothing. Shouts never touch the clock of whoever's turn it is.
- **KABOM:** your cards freeze, everyone else gets one more turn, then all cards flip.
  Lowest total wins the round, and the lowest score after all rounds wins the game.
- Every shuffle, including reshuffles, is sealed before anyone draws and checked at the end.

**Keys:** `1`–`9` pick your card · `D` draw · `S` swap in · `X` discard · `U` use ·
`L` look · `E` skip/done · `G` hand over · `M` match · `N` mine · `K` KABOM · `Esc` clear.

### Sâm

Full guide: **[docs/sam.md](docs/sam.md)**.

- 3 is low and 2 is high; suits don't matter. Play singles, pairs, triples, fours or runs,
  each beaten only by a higher one of the same size. Pass and you're out until the table clears.
- **Declare Sâm** before the first card: play all ten without being beaten once and
  everyone pays you 20; get beaten and you pay everyone 20.
- The server lists every legal play, so the **Hint** button steps through them and a card
  that can't be used is dimmed.
- Host options for the rules that vary from table to table: going out on a 2, blocking the
  last card, instant wins, and A-2-3 runs.

**Keys:** `Enter` play · `P` pass · `H` hint · `S`/`N` declare Sâm or not · `Esc` clear.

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

### Bluff

- The whole deck is dealt evenly. Leftover cards (52 doesn't always divide evenly) are
  put aside face down and nobody sees them until the game ends. With 5 players
  that's 10 cards each and 2 hidden.
- Whoever holds the **A♠** leads. If it's among the hidden cards, a random player leads.
- The leader puts down any number of cards face down and names a rank: "three sevens".
  They can lie.
- Going round the table, each player either puts down more cards claiming **the same
  rank**, **passes**, or calls **Bluff!** on the most recent play.
- **Bluff called:** the challenged cards flip over. If they were all what was claimed,
  the caller picks up the whole pile and the honest player leads the next round. If
  not, the liar picks up the pile and the caller leads.
- **Pass once and you're done adding cards for that round.** When your turn comes back
  you can only call **Bluff!** or pass again. (Otherwise you could pass early and sneak in
  late, and the last player to put cards down leads the next round.) A new round wipes
  the slate.
- **Everyone passes** round to whoever played last: the pile is discarded unseen and that
  player leads a fresh round with any rank.
- **Getting out:** your final play still has to survive. You're out once someone plays
  on top of it, everyone passes it round, or a bluff call shows it was honest. Get
  caught lying and you pick up the pile instead.
- **Modes:** first player out wins, or keep playing until one player is left holding
  cards (finishing order gives 1st, 2nd, …, last).
- **Claim counter** (host can turn it off): shows how many of the rank have been claimed.
  It counts the ones you hold or put down yourself, so it can tell you when at least
  one claim *must* be a lie.

**Keys:** `Enter` play selected cards · `P` pass · `B` bluff · `Esc` clear selection ·
`2`–`9`, `0`, `J`, `Q`, `K`, `A` pick the rank you claim when leading. Double-click a
card to select every card of that rank.

### Host tools (Host tab)

Pause/resume, end game, new game, switch game, change settings, make someone else
host, remove a player. Poker and Blackjack add chip grants and rebuys; Liar's Dice and
Bluff add a scoreboard reset.
If the host disappears for 90 seconds, hosting passes to the next connected player.

## Project layout

```
server.py              entry point (PORT, HOST, DATA_DIR env vars)
felt/                  the shared platform, game-agnostic
  app.py               HTTP + WebSocket server, rooms, persistence, game switching
  room.py              BaseRoom: seats, host, presence, chat, timers, log, saving
  match_room.py        MatchRoom: turn clock, away players, reveals, scoreboard
  phase_room.py        PhaseRoom: phase clock for games where everyone acts at once, whispers
  ready_room.py        ReadyRoom: a MatchRoom whose pauses end early once everyone is ready
  chip_room.py         ChipRoom: chip ledger, grants, rebuys, cash-outs, standings
  cards.py             decks and CSPRNG shuffles
  fairness.py          salted SHA-256 commitments for cards and dice
  ws.py                small RFC 6455 WebSocket implementation
games/
  __init__.py          the game registry
  poker/               hand evaluator, hand engine, PokerRoom
  blackjack/           shoe + round engine, BlackjackRoom
  bridge/              rules + scoring, robot bidding & card play, game engine, BridgeRoom
  mafia/               Mafia rules engine, MafiaRoom (roles, private chat channels)
  inkling/             word bank, drawing/guessing engine, InklingRoom (ink stream, hints)
  karts/               kart race referee (gates, cards, hits, chips, points), KartsRoom (start signal, position relay, who drives what)
  getaway/             heist engine (shares, shared alarm, sealed buildings), GetawayRoom
  soot/                the Tarrow valley, its works and cards, engine with undo, robots, save files, the browser's copy of the tables (export), SootRoom
  cairn/               the lost city and its two stairs, cards and crew, step-by-step engine with undo, robots, save files, the browser's copy of the tables (export), CairnRoom
  colossus/            the valley, rules tables, column-by-column engine, robots, save files, the browser's copy of the tables (export), ColossusRoom
  marshal/             the world (42 territories), conquest engine, robots, the map drawing (atlas), MarshalRoom
  sovereign/           the turning sky, rules tables, simultaneous-round engine, AI Houses, save files, SovereignRoom
  tycoon/              the India board & cards, the property engine (classic and company-share rules), test robot, TycoonRoom (auction clock)
  dice/                Liar's Dice match engine, DiceRoom
  bluff/               Bluff game engine, BluffRoom
  kabom/               Kabom engine (turns, out-of-turn shouts, peeks and swaps), KabomRoom
  sam/                 Sâm engine (combinations, chops, declaring, the bill), SamRoom
public/                the web client (no build step)
  js/app.js            shell: home page, rooms, drawer, host tools, modals
  js/games/            one module per game (karts, soot, cairn, colossus, marshal, sovereign, poker, tycoon, blackjack, bridge, mafia, getaway, inkling, kabom, sam, dice, bluff) + registry
  js/games/sovereign/  its 3D sky (scene, shaders), 2D fallback, icons, and a mirror of the server's sky maths
  js/karts/            House of Karts without the drawing: tracks, driving, robots, races; plus its controls, HUD and flat view
  js/soot/             Soot without the 3D: the generated tables, where everything stands, every picture
  js/cairn/            Cairn without the 3D: the generated tables, where things stand, every picture, and what each effect says
  js/colossus/         Colossus without the 3D: the generated tables, where things go on the map, animals, icons and encounter pictures
  js/marshal/          Marshal without the drawing: the generated map, card sets, battle odds
  js/{net,sound,fair,table,forms,match,chips,util}.js   shared client libraries
  js/look.js, stage.js the palettes and the 3D switch; opens a 3D view behind a game, or leaves it flat
  js/lens.js           moving about on a board that's bigger than the screen: drag, zoom, pinch
  js/three/            the 3D. The engine: stage (camera, light, frames), sky (moods of light, and the printed page behind),
                       craft (the comic look: two tones, dots, pen lines, and what brick, slate, felt and water look like), air (smoke, embers, snow), heap and land (building things, countryside).
                       The views: mirror and kit (card tables), soot, cairn, colossus, marshal, tycoon, village (Mafia), heist (Getaway), desk and pencil (Inkling), karts, shelf (home page)
  js/vendor/three/     Three.js r180 (MIT licence, included), loaded after the page is already usable
tests/                 unit, fuzz, chaos and end-to-end tests
docs/                  how-to-play guides to share with friends (House of Karts, Soot, Cairn, Colossus, Marshal, Sovereign, Tycoon, Mafia, Getaway, Inkling, Kabom, Sâm)
```

### Adding a game

1. **Server:** write a pure engine for one game, then a room in `games/<id>/room.py`.
   For turn-based games, subclass `MatchRoom`: implement `new_match()` and the
   `cmd_<move>` handlers, and the turn clock, away players, reveals, scoreboard and
   saving come with it (see `games/dice` and `games/bluff`, each about 100 lines). Seats
   with no player behind them are moved by the engine's `auto_move()`, which is how
   Bridge's robots work. If a pause should end as soon as everyone is ready, subclass
   `ReadyRoom` (Kabom and Sâm). Games where everyone acts at once subclass `PhaseRoom` instead:
   timed phases that end early once everyone is done, plus private "whisper" log entries
   (Mafia, Inkling and Getaway). Live data that shouldn't be in every snapshot (Inkling's
   drawing) goes out as room events, which can target specific players. Real-time games
   can also use the *fast lane* (`fast()` and `on_fast`, see `games/karts`): small text
   packets, bundled and newest-wins, that skip JSON and snapshots altogether. Games
   played for chips subclass `ChipRoom` to get the money ledger, grants, rebuys and
   standings (poker and blackjack do). Register it in `games/__init__.py`.
2. **Client:** create `public/js/games/<id>.js` exporting `meta` (title, blurb,
   settings fields) plus `mount`, `render`, `onState` and the drawer hooks; list it in
   `public/js/games/index.js`. Its styles go in `public/<id>.css`, linked in `index.html`
   like the others, so they only apply while that game is on screen.

Rooms, codes, reconnects, chat, reactions, host handoff, persistence, rate limiting and
game switching come for free.

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

1001 tests, including:

- **Fuzzers.** They play thousands of random poker hands and hundreds of random dice
  and Bluff games and thousands of Blackjack rounds, mixing in illegal moves and
  mid-game save/restore. Poker checks that
  chips are conserved, nobody wins more than they covered, the best hand always wins
  part of the pot, and every hand ends. Dice checks that dice change by exactly one per
  call, every reveal verifies against its commitment, and every game ends with one
  winner. Bluff checks that all 52 cards are always somewhere and never in two places,
  whoever is on the clock can act, and placings are consistent. Bridge checks its scoring
  against a table of standard results, and checks that the robots finish every game
  legally and never peek: their card choice is unchanged when hidden hands are
  reshuffled. Mafia plays hundreds of random games (4–16 players, people leaving
  mid-game) and checks that every game ends with the right side winning and that no
  live game ever has the Mafia at parity. Inkling plays random games with people
  joining and leaving mid-turn and checks the word never reaches anyone who hasn't
  guessed it. Getaway plays random heists with people joining and leaving, and checks
  that choices stay secret until everyone has picked. Tycoon plays bot games by both sets
  of rules (buying, bidding, mortgaging, trading, people leaving) and checks that every property
  has exactly its 10 shares, building stays even, the bank never lends a house it hasn't got and
  nobody's cash goes negative. Sovereign plays random
  games at every table size and checks after every round that nobody is knocked out,
  stocks and charges stay in range and a restart changes nothing; that its AI Houses pick
  the same plan when hidden fleets and secret ambitions are changed; and that the
  browser's forecast matches the server's rules exactly. Its save files are tested for
  round trips into new rooms and refused when edited, damaged, oversized or zip-bombed. Marshal
  plays whole wars at every table size and with every setting, throwing in thousands of illegal
  moves, and checks that no army or card ever appears or vanishes, that missions, cards and
  unrevealed capitals stay secret, that robots choose the same move when hidden cards and
  missions change, and that the browser's odds, card sets and map match the server's. Soot
  accounts for every card, works, link and cube after each move, tries every build, link and sale
  there is at dozens of moments to check that exactly the offered ones work at exactly the price
  shown, undoes and compares, and shuffles whatever a robot can't see to check that it doesn't
  change its mind. Cairn
  accounts for every card, crew member, warden and mask after each move, tries every possible
  move at dozens of moments to check that exactly the offered ones work, undoes and compares,
  damages save files at random, and shuffles whatever a robot can't see to check that it
  doesn't change its mind. Colossus plays whole games
  at every table size with every nation, checks after every move that every combat card is
  somewhere, nothing goes past its limit and no two nations share a territory, checks that the
  moves on offer are exactly the legal ones, saves and reloads at every kind of moment, and checks that robots play the same when hidden cards and
  ambitions change. Blackjack re-derives
  every payout from the rules (3:2, insurance, doubles, splits, surrender) and checks
  each player's chips to the exact chip.
- **Chaos tests.** They throw random joins, leaves, kicks, disconnects, timeouts and
  pauses at every kind of room. They assert the ledger always balances and a running
  game is never left with nobody on the clock. In Mafia, they also check that nobody is
  ever shown a living player's role or a private chat they shouldn't see.
- **Whole races.** Several copies of House of Karts' browser code drive full grands prix
  against the real room over a made-up slow network. They check that no kart ever leaves the
  road, every browser agrees with the server, dropped connections, frozen tabs, pauses and
  restarts all recover, and an ordinary driver gets a close race. The referee is fed tens of
  thousands of false or garbled claims, and none of them count. (These need the JavaScript
  engine that ships with macOS, and are skipped elsewhere.)
- **Client checks.** Every script parses, one game's styles can't affect another, every
  palette is complete, and Poker's Hands tab agrees with the code that picks the winner. Boards
  must fit the screen, hold still under your finger as you zoom, and never lean.
- **End-to-end tests.** They drive the real server over real sockets: no leaked cards
  or dice, stale and out-of-turn moves rejected, reconnects, game switching, and
  restart mid-round.

## Architecture notes

- **One event loop, no locks.** Every client message is handled synchronously, so each
  action is atomic. Timers (turn clocks, runouts, reveals, next hand) run on the same loop.
- **Intent, not state.** Clients send `{"t":"play","cards":["7h","2c"],"rank":"7","seq":17}`. The `seq`
  stamp means a double-click or a late click from a stale screen can never act on a
  decision you didn't see.
- **Snapshots, coalesced.** After any change each player gets a personal snapshot of the
  room. Only the newest snapshot is queued per connection, so a slow phone can't build a
  backlog.
- **Real time on a small server.** In House of Karts each browser simulates its own kart and
  smooths everyone else's from positions sent up to 12 times a second. What counts (gates, laps,
  cards, hits, chips) is claimed by browsers and ruled on by the server, which rejects
  skipped gates, impossible speeds and cards you don't hold. The victim's own browser calls
  each hit, so you're never hit by something you dodged on your screen.
- **Hardening.** Per-connection rate limiting, 8 KB message cap, heartbeats to drop dead
  sockets, path-traversal-safe static serving, input validation on every field, and
  client commands can only reach `cmd_*` handlers.
