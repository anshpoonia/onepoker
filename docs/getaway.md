# How to play Getaway

You're a crew of thieves robbing a building one room at a time. Everyone moves at
once, in secret. The only question is: **how greedy are you, and how greedy is
everyone else?**

![The crew in the library](images/getaway.jpg)

---

## The 20-second version

Every room shows how much cash is inside. Everyone still in the building secretly picks:

| | | |
|---|---|---|
| 🤫 **Sneak** | take **1 share** of the room's cash | makes **1 noise** |
| 💰 **Grab** | take **2 shares** | makes **2 noise** |
| 🏃 **Run** | leave now with everything in your bag | **safe forever** |

All the noise goes onto **one shared alarm meter**. The alarm trips somewhere in a range
you can see (say, *between 22 and 44*), but nobody knows exactly where. If the meter
reaches it, **everyone who stayed in that room is caught and loses their whole bag**
for this heist.

The most money banked after the last heist wins.

---

## A room, step by step

1. **The room is revealed**: how much cash is in it, and sometimes a twist.
2. **Everyone inside picks** Sneak, Grab or Run. You have 20 seconds, and you can change
   your mind until everyone has chosen. Nobody sees anyone's pick until all of them flip
   at once. Run out of time and you bolt for the door (it counts as Run).
3. **The picks are revealed.**
   - Runners bank their bag. They're out of this heist, but nothing can touch their money.
   - The noise from everyone who stayed is added to the meter.
   - **Alarm?** Everyone who stayed loses their bag, and the heist is over.
   - **No alarm?** The room's cash is split by shares (Grabbers get two shares), and the
     crew moves to the next room.

Each heist is **seven rooms, then the vault** 🏦, which holds a big pile of cash.
Make it through the vault and everyone still inside walks out with their bag.

---

## The twists

| | |
|---|---|
| 🐕 **Guard dog** | +3 noise on top of the crew's, but the room has 50% more cash |
| ☕ **Coffee break** | the guard dozes off: the meter drops by 4 before anyone moves |
| 💎 **Diamond** | worth $15,000, but it goes to whoever grabbed **only if exactly one person grabbed**. Two grabbers fumble it and nobody gets it. |

---

## Reading the alarm

The meter at the top shows:
- **The striped zone**: the alarm is set somewhere in there.
- **The green line**: the highest the meter has been without the alarm going off, so
  the alarm is somewhere above it.
- **The odds**: the chance the alarm goes off this room *if everyone sneaks* and *if
  everyone grabs*. Your real risk depends on what everyone else does.

When the heist ends, the alarm's real setting is revealed. It was locked in (with a
cryptographic seal) before the first room, so nobody can rig it.

---

## Why it's fun

Your greed puts everyone else at risk, and theirs puts you at risk. Every Grab is a little
bit selfish. When the alarm goes off, everyone can see exactly who grabbed. Expect
accusations, promises ("I'll only sneak, I swear"), broken promises, and somebody running
one room too early, then watching the crew make a fortune without them.

## Tips

- **Bank early, bank often.** A bag only counts once you've run (or cracked the vault).
- **Watch who runs.** Fewer people inside means less noise, and a bigger share for you.
- **Being the last one inside** is the most exciting, and most dangerous, place to be.
- **The diamond is a negotiation.** Agree on who grabs it... and see if they stick to it.

---

## Settings

| Setting | Default | |
|---|---|---|
| Heists per game | 5 | 3 for a quick game, 10 for a long night |
| Time to decide | 20 sec | how long everyone has to pick each room |

Keys: `S` / `1` sneak · `G` / `2` grab · `R` / `3` run.
