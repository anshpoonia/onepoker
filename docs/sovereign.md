# How to play Sovereign

Sovereign is a turn-based strategy game on a hex map. You lead a tribe from one
small capital to an empire. You explore, capture villages, grow your cities, work
through a tech tree, and fight wars you have to declare first. You win by
conquering everyone, by holding the Crown in the middle of the world, or on score.

Games can be quick (two of you, a tiny map, under an hour) or huge (eight tribes, a
massive map, a whole night). Empty seats can be filled with AI tribes.

---

## Starting a game

- The **host** creates a Sovereign room and sets it up:
  - **AI tribes:** 0–7.
  - **AI strength:** easy, normal or hard.
  - **Map size:** *Auto* picks a size that fits the number of tribes.
  - **World type:** Continents, Pangaea, Archipelago or Highlands.
  - **Victory:** Conquest, Crown or Score.
  - **Turn timer.**
  - **More options:** teams, starting at war, and whether ruins and beast lairs appear.
- In the lobby, **everyone picks a tribe** (or Random). In team games you also pick a team.
- Solo works too: one player plus AI tribes.

| Map | Size | Good for |
|---|---|---|
| Tiny | 11×11 | 2–3 tribes, a fast duel |
| Small | 14×14 | 2–4 tribes |
| Medium | 18×18 | 3–6 tribes |
| Large | 22×22 | 5–8 tribes |
| Huge | 27×27 | 7–8 tribes, a long night |
| Massive | 32×32 | 8 tribes, an epic |

---

## Turns: peace moves together, war takes turns

Every **round**, each tribe gets one turn. Tribes take those turns in **slots**:

- **Tribes at peace move at the same time.** If nobody is at war, the whole table
  plays its turn together. That makes eight-player games fast.
- **Two tribes at war never move at the same time.** The one seated earlier goes
  first. A war is a fair duel and never a race to click first.
- The bar at the top of the map shows the order, for example `Ansh · Sam › Ironpeak AI`.
  Tribes in the same box move together, and ✓ means they've ended their turn.
- A slot ends as soon as everyone in it presses **End turn**, or when the turn
  timer runs out.

AI tribes play the instant their slot starts. If someone **leaves**, an AI takes
over their tribe. If **nobody** is connected, the game freezes until someone comes
back, so a game left overnight doesn't play itself. A room with nobody in it is kept
for 3 days while the server keeps running.

### Saving and loading

Long game? **Save it.** The host taps **💾 Save** (in the side panel or the Host
tab), and the browser downloads a file like `sovereign-ABCD-round23.json`. A save
works even if the server restarts or the room closes.

To carry on later:
1. The host opens **any** Sovereign room and taps **📂 Load a saved game** in the
   lobby.
2. Everyone taps **This is me** on their old tribe. Anyone who rejoins under the same
   name is matched automatically.
3. The host taps **▶ Resume the game**.

Tribes nobody claims are played by the AI. A new friend can even take over an AI
tribe. The game carries on exactly where it stopped: same round, same map, same gold.

A save file holds the whole map, so only the host can make one. The site refuses a
file that was edited or damaged.

---

## The map

| Terrain | Move cost | Defence | Notes |
|---|---|---|---|
| Grassland | 1 | ×1 | fruit, grain |
| Forest | 2 | ×1.25 | wild game, lumber |
| Hills | 2 | ×1.5 | ore. Units see 1 further from hills |
| Mountain | 3 | ×1.5 | needs **Climbing**. Ore. Units see 1 further |
| Shallow water | 1 | ×1 | needs **Sailing** (or a ship). Fish |
| Ocean | 1 | ×1 | needs **Navigation** |

- **Fog of war.** You only see what your units and cities see. Tiles you've
  explored stay on your map, but enemies there are hidden until you look again.
- **Villages** (🛖) are free cities waiting to be taken.
- **Ruins** (🏺): step on them for a random reward. It might be gold, a free tech,
  a free Swordsman, a map of the area, or settlers for your capital.
- **Beast lairs** (🐺 🐻): a beast guards each one and bites anything that stands
  next to it at the end of every round. Kill it for **+8 gold**.
- **The Crown** (🏯, only in Crown games) sits in the middle of the world, guarded
  by a Titan (4 attack, 4 defence, 30 health).

---

## Cities

**Capturing.** Move a unit onto a city and press **Capture**:
- A **free village** is yours on the spot.
- An **enemy city** has to be held: your unit must *start* its turn in the city.
  The defender gets one turn to kill it or push it out.
- Scouts, Menders, Catapults and ships can't capture. The Hearthbound Pathfinder is
  the exception and can.

**Growing.** Each city has **pop**. A level-L city needs L+1 pop to reach the next
level, and each level-up lets you **pick a reward**:

| Level | Choose one |
|---|---|
| 2 | 🔨 Workshop (+1 gold a turn) · ⚔️ Recruits (a free Warrior) · 🔭 Lookout (sees 2 tiles further) |
| 3 | 🧱 Walls (units in the city defend ×2.5) · 💰 Treasury (+6 gold now) · 🌽 Granary (+2 pop now) |
| 4 | 🗺️ Wider borders (territory radius 2) · ⚖️ Guild hall (+2 gold a turn) |
| 5+ | 🛡️ Champion (a free 5/4/30 hero) · 🗽 Monument (+3 gold a turn, +20 score) |

- **Territory.** A city claims the tiles around it (radius 1, or 2 with Wider
  borders). You can only harvest and build inside your own borders.
- **Army limit.** You can field one unit per city level plus one per city
  (a level-3 city adds 4). Grow your cities to grow your army.
- **Training.** Each city can train one unit a turn, on its own tile (it must be
  empty). New units can't act until next turn. Ships need a coastal city.
- **Besieged.** While an enemy stands in your city, it pays no gold and can't train.
- **Capital.** Your capital pays +2 gold. Lose it and your biggest city takes over
  as capital.
- **Fallen.** Lose your last city and your tribe is out.

---

## Gold

Gold (🪙) pays for everything: units, techs, harvesting and buildings. Each turn
your cities pay **their level in gold**, plus:

- +2 for the capital;
- +1 for every city linked to the capital by road (with **Roads**);
- bonuses from your city rewards and buildings.

### Harvesting and building (inside your borders)

| Action | Tech | Cost | Effect |
|---|---|---|---|
| 🍎 Gather fruit | Foraging | 2 | +1 pop |
| 🦌 Hunt | Hunting | 2 | +1 pop |
| 🐟 Fish | Fishing | 2 | +1 pop |
| 🌾 Farm (on grain) | Agriculture | 5 | +2 pop |
| ⛏️ Mine (on ore) | Mining | 5 | +1 pop, +1 gold a turn |
| 🪓 Lumber camp (forest) | Forestry | 3 | +1 pop |
| 🪵 Clear forest | Forestry | free | +2 gold now, forest becomes grassland |
| 🐪 Trade post (on gems) | Trade | 6 | +2 gold a turn |
| ⚙️ Mill (next to farms) | Irrigation | 5 | +1 pop per farm next to it, and each new farm next to it adds +1 more |
| 🪚 Sawmill (next to lumber camps) | Carpentry | 5 | +1 pop per lumber camp next to it |
| 🔥 Forge (next to mines) | Smelting | 6 | +1 gold a turn per mine next to it (up to 3) |
| 🏪 Market | Banking | 6 | +1 gold a turn per building next to it (up to 4) |
| 🏛️ Temple | Festivals | 7 | +2 pop |
| ⚓ Harbor (shallow water) | Harbors | 5 | +1 pop, +1 gold a turn |
| 🏯 Fort | Engineering | 5 | your units on it defend ×2 |
| 🛤️ Road | Roads | 2 | moving road-to-road costs half a move. Links cities |
| 🍖 Feast | Festivals | 2 + 4×level | +1 pop, once per city per turn |

Mill, Sawmill, Forge, Market, Temple and Harbor: **one per city**.

---

## Units

| Unit | Cost | Atk | Def | HP | Moves | Range | Needs | Special |
|---|---|---|---|---|---|---|---|---|
| ⚔️ Warrior | 2 | 2 | 2 | 10 | 2 | 1 | — | |
| 🧭 Scout | 3 | 1 | 1 | 8 | 3 | 1 | Hunting | sees 2 tiles, ignores zones of control, can't capture |
| 🏹 Archer | 3 | 2 | 1 | 10 | 2 | 2 | Archery | |
| 🐎 Rider | 3 | 2 | 1 | 10 | 3 | 1 | Riding | mounted, can keep moving after attacking |
| 🔱 Spearman | 4 | 1 | 3 | 12 | 2 | 1 | Bronze Working | double strength against mounted units |
| 🩹 Mender | 4 | 0 | 1 | 8 | 2 | — | Herbalism | heals every friendly unit next to it by 4 |
| 🗡️ Swordsman | 5 | 3 | 3 | 15 | 2 | 1 | Iron Working | |
| 🏇 Knight | 7 | 4 | 2 | 15 | 3 | 1 | Chivalry | mounted. +50% attack after moving 2+ tiles |
| ☄️ Catapult | 7 | 4 | 0 | 10 | 1 | 3 | Mathematics | +50% against cities and forts. Can't fire on a turn it moved |
| ⛵ Galley | 4 | 2 | 2 | 10 | 3 | 1 | Sailing | ship |
| 🚢 Frigate | 7 | 3 | 2 | 12 | 4 | 2 | Navigation | ship |
| 🛡️ Champion | — | 5 | 4 | 30 | 2 | 1 | level-5 city reward | ignores zones of control |

**Moving**
- **Zones of control.** Stepping next to an enemy unit ends your move.
- **Full moves.** A unit that hasn't moved yet can always take at least one step,
  even onto expensive ground.
- **Units can share a path** with their own side but never a tile.
- **Embarking.** With Sailing, land units can step into shallow water and travel as
  boats (3 moves, but only 1 defence). Embarking and landing each end the move.

**Healing.** A unit that does nothing for a whole turn heals at the start of your
next turn: +2, or +4 inside your borders, or +6 in your own city. It's also **dug
in**, defending ×1.25 until it moves.

**Promotions.** After 3 kills (and again after 7), a unit can be promoted:
- **Hardened:** +5 max health and full heal.
- **Fierce:** +1 attack.
- **Swift:** +1 move.

---

## Combat

Tap one of your units, then tap an enemy inside a red ring. The panel shows exactly
what will happen, for example **"deal 6, take 2 back"**. Tap the enemy again (or press
Attack) to strike.

- Damage comes from **your attack against their defence**. Both are scaled by health:
  a badly hurt unit still fights at half strength.
- Their defence is multiplied by:
  - **terrain** (forest ×1.25, hills and mountains ×1.5);
  - **their own city** ×1.5, or **walls** ×2.5;
  - **a fort** ×2;
  - **dug in** ×1.25.
- **Flanking.** Every other unit of yours (or an ally's) next to the target adds
  **+15% attack**, up to +45%. Surround them.
- **Counter-attacks.** If the defender survives and you're within its range, it
  strikes back. An archer firing from 2 tiles away takes nothing back, unless the
  target can shoot that far too.
- **Melee kills advance.** If a melee unit destroys a unit next to it, it moves into
  that tile.
- **Pillage.** A unit standing on an enemy's farm, mine (or any building) or road
  can burn it for +2 gold.

---

## Techs

Research costs gold. The tree has **6 branches**. Each has 5 techs: a starter, two
tier-2 techs, and a tier-3 tech after each of those.

| Branch | Tier 1 | Tier 2 | Tier 3 |
|---|---|---|---|
| 🌾 Cultivation | Foraging | Agriculture · Herbalism | Irrigation · Festivals |
| 🌲 Wilderness | Hunting | Forestry · Archery | Carpentry · Tracking |
| ⛰️ Stone | Climbing | Mining · Bronze Working | Smelting · Iron Working |
| 🐎 Horsemanship | Riding | Roads · Trade | Chivalry · Banking |
| ⚓ Seafaring | Fishing | Sailing · Harbors | Navigation · Cartography |
| 📜 Knowledge | Writing | Mathematics · Philosophy | Engineering · Statecraft |

- **Cost:** 5 / 8 / 12 gold for tier 1 / 2 / 3, plus the tier number for each city
  beyond your first. Wide empires pay more for knowledge.
- **Knowledge spreads:** a tech that a tribe you've met already knows is **25%
  cheaper**. Philosophy takes off another 15%, and the Sunscribes 20%. The discount
  is capped at 50%.
- **Other effects:**
  - **Writing:** +1 gold a turn in the capital.
  - **Tracking:** all units see +1 tile, and defend ×1.5 in forests.
  - **Cartography:** reveals every coastline, and ships see +1 tile.
  - **Statecraft:** +1 gold a turn for every tribe at peace with you.

### Wonders

Each wonder exists **once in the whole world**. The first tribe to build one gets it,
and anyone who captures the city whose land it stands on takes it over. Build them
on an empty tile inside your borders.

| Wonder | Tech | Cost | Effect |
|---|---|---|---|
| 🌺 Verdant Terraces | Irrigation | 20 | +1 pop in all your cities now, and every city you capture later starts with +1 pop |
| 🌳 Elder Grove | Tracking | 18 | your units heal +2 more each turn |
| 🏰 Iron Citadel | Smelting | 22 | your units defend ×1.25 inside your borders |
| 🎪 Grand Bazaar | Banking | 20 | +4 gold a turn |
| 🗼 Great Lighthouse | Cartography | 18 | ships and embarked units +1 move |
| 📚 Hall of Ages | Statecraft | 22 | techs cost 15% less |

Each wonder is also worth 30 score.

---

## Tribes

Every tribe starts with one tech, has one special ability, and trains its own
version of one unit.

| Tribe | Starts with | Ability | Unique unit (replaces) |
|---|---|---|---|
| ⛰️ Ironpeak | Climbing | **Stonehold:** units defend ×1.25 more on hills and mountains. Mines pay +1 gold | 🛡 Shieldbearer (Spearman): 1/4/15 |
| 🐎 Windriders | Riding | **Open Sky:** mounted units +1 move | 🏹 Horse Archer (Rider): 2/1/10, range 2, can keep moving after shooting |
| 🌊 Tidekin | Fishing | **Sea Legs:** embark from the start, and embarked units get +1 move and keep their defence | 🛶 Reaver (Galley): 3/2/12, 4 moves |
| 🌲 Greenwardens | Hunting | **Woodwalk:** forests cost 1 move and give ×1.5 defence | 🎯 Ranger (Archer): 3/1/10, range 2 |
| 📜 Sunscribes | Writing | **Lore:** techs cost 20% less | ✨ Sage (Mender): heals 6, tougher |
| 🪙 Goldmarch | Riding | **Coin:** +4 starting gold, +1 gold a turn in the capital | 💰 Sellsword (Swordsman): 3/2/12, needs no tech |
| 🐺 Frostfang | Hunting | **Plunder:** +2 gold per kill, +5 per city taken, double gold from pillaging | 🪓 Berserker (Swordsman): 4/2/14, +50% attack when below half health |
| 🔥 Hearthbound | Foraging | **Homesteaders:** villages you capture start with +1 pop | 🧭 Pathfinder (Scout): 1/1/10, can capture villages |

Each tribe's home lands lean its way: Ironpeak start among hills, Greenwardens deep
in forest, Tidekin on the coast, Windriders on open plains.

---

## Diplomacy

Open the **Tribes** tab.

- **Start at peace** (the default). Tribes at peace **can't attack each other or
  cross each other's borders**, and they move at the same time.
- **Declare war** any time. Everyone hears about it, and **fighting starts at the
  start of the next round**, so nobody is ever ambushed mid-turn.
- **Propose peace** to an enemy, or an **alliance** to a tribe you're at peace with.
  If they accept, it takes effect next round. AI tribes answer at once.
- After peace is signed there's a **3-round truce** before war can be declared again.
- **Allies** share vision, can enter each other's land and win together. Either side
  can end an alliance (it drops back to peace next round).
- **Teams** (host option) are permanent alliances.
- If the host turns off *Start at peace*, everyone begins at war and turns are
  taken one tribe at a time.

---

## Winning

- **Conquest:** be the last tribe standing, or the last alliance (all survivors
  allied together share the win).
- **Crown:** capture **the Crown** in the middle of the map and hold it for **8
  rounds**. Conquest still counts too. The Crown pays its holder +3 gold a turn.
- **Score:** highest score after the round limit wins. Score =
  - 10 per city level,
  - 5 per tech,
  - 1 per tile of territory,
  - 30 per wonder,
  - 2 per kill,
  - plus Monuments.
- If every human tribe falls, the game ends and the highest-scoring tribe wins.

---

## Controls

- **Tap or click** a unit, city or tile to select it. Tap your unit again to see its
  tile or city.
- **Move:** tap a lit tile. **Attack:** tap a red ring twice.
- **Drag** to pan. **Pinch or scroll** to zoom. ＋/－ and ⌂ (back to your capital) are
  in the corner. The minimap jumps on tap.
- **Keys:**
  - `N` or `Space`: next unit
  - `E`: end turn
  - `Esc`: deselect
  - `Enter`: confirm attack
  - arrows: pan
  - `+` / `-`: zoom
- **Skip this turn** takes a unit out of the *Next unit* cycle until next turn.

---

## Strategy tips

- **Expand early.** Villages are the only way to get more cities. Riders (3 moves)
  grab them fast.
- **Food first, then gold.** Harvesting levels cities up. Mines, trade posts,
  forges and markets pay every turn.
- **Pick level rewards for the city's job.**
  - Walls on the border.
  - Workshops and guilds at home.
  - Wider borders where there are resources just out of reach.
- **Never attack alone.** Flanking, ranged units and catapults turn a bad trade
  into a kill.
- **Dig in.** A unit sitting on a hill in your own city with walls is a fortress.
- **Peace is a weapon.** At peace, your neighbours can't walk into your land.
  Declaring war gives them one round of warning, so line up your army first.
- **Watch the Crown counter** at the top of the map. Eight rounds goes fast when
  everyone else is busy fighting each other.
