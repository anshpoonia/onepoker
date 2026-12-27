# How to play Mafia

Mafia is a party game about lying and catching liars. A few players are secretly
the **Mafia**. Everyone else is the **Town**, and nobody in the Town knows who
anyone else is. Every night the Mafia quietly kill someone. Every day the whole
village argues about who the killers are and votes one person out.

There's no luck and no cards to count. Everything comes down to what people say,
how they vote, and who's a good liar.

On Felt nobody has to sit out as the narrator. The site deals the roles, runs the
night, announces the deaths, counts the votes and keeps every secret.

![Night in the village](images/mafia.jpg)

---

## The short version

- Everyone gets a secret role. A few people are **Mafia**; the rest are the **Town**.
- **Night:** the Mafia pick someone to kill. The Doctor picks someone to save. The
  Detective investigates someone.
- **Day:** the deaths are announced. Everyone argues and then **votes someone out**.
- The **Town wins** when every Mafia member is gone.
- The **Mafia win** as soon as they are as many as everyone else.

---

## Setting up a game

1. One person opens Felt, picks **Mafia**, creates a room and shares the 4-letter code
   (or the invite link).
2. Everyone joins on their own phone or laptop. You need **4 to 16 players**; **6 to 10**
   is the sweet spot.
3. Get everyone on a **voice or video call** (or in the same room). Mafia is a talking
   game. The text chat works too, but it's at its best when you can hear people sweat.
4. The host taps **Deal the roles**.

**Playing in the same room?** Open the **Players** tab (on a phone: tap the 💬 button at the top right, then **Players**) and turn on
**Hide my role**. Your role then stays blurred, and you press and hold 👁 to peek.

---

## The roles

| Role | Team | What you do at night | You know… |
|---|---|---|---|
| 🔪 **Mafia** | Mafia | Choose someone to kill, together with your partners | who the other Mafia members are |
| 🩺 **Doctor** | Town | Choose someone to protect. If the Mafia attack them, they live | nothing extra |
| 🔍 **Detective** | Town | Investigate someone. At dawn you learn **"Mafia"** or **"not Mafia"** | the results of your investigations |
| 🌾 **Villager** | Town | Tap the player you suspect most (see below) | nothing extra |

**Why do Villagers tap someone at night?** Everyone taps a player every night, so if
you're sitting together nobody can tell who has a power by watching who's busy on their
phone. A Villager's pick does nothing during the game, but the recap at the end shows
what the villagers' gut said.

### How many Mafia?

The host can leave this on **Auto**:

| Players | 4–6 | 7–10 | 11–14 | 15–16 |
|---|---|---|---|---|
| Mafia | 1 | 2 | 3 | 4 |

The host can also pick the number by hand, and switch off the Doctor or the Detective.

---

## How a round goes

Each round is a **night** followed by a **day**. The clock is in the middle of the screen.

### 1. 🃏 Look at your role
Everyone sees their role card. The Mafia also see who their partners are. Tap **Got it**.

### 2. 🌙 Night
Everyone taps a player:
- **Mafia:** tap your victim. You see your partners' picks live and can whisper to them in
  the **Mafia chat**. The player with the most Mafia picks is attacked; a tie is decided at random.
- **Doctor:** tap the person to protect. You can protect yourself, but **never the same
  person two nights in a row**.
- **Detective:** tap the person to investigate.
- **Villager:** tap who you suspect.

You can change your pick until the night ends. The night ends when the timer runs out,
or a couple of seconds after everyone has picked. Town chat is closed at night: the town
is asleep.

### 3. 🌅 Morning
The narrator announces what happened:
- "**Priya was killed in the night. Priya was the Doctor.**" — When someone dies, their
  role is shown to everyone.
- "**Nobody died last night.**" — The Doctor protected the Mafia's target, or the Mafia
  didn't pick anyone. Nobody is told which.

The Detective's result appears privately in their notebook at the bottom of the screen.

### 4. ☀️ Discussion
Talk. Accuse. Defend yourself. Claim a role (truthfully or not). This is the actual game.

When you've said your piece, tap **Ready to vote**. Once everyone is ready, voting starts
early. Otherwise it starts when the timer runs out.

### 5. ⚖️ The vote
Tap the player you want out, or **Skip vote**.
- **Votes are public.** Everyone sees who voted for whom, live.
- You can change your vote until the vote closes. Once everyone has voted, it closes 5
  seconds later.

### 6. The verdict
- The player with the **most votes is out**, and their role is revealed.
- **Tie for the most votes → nobody is out.**
- **If Skip has as many votes as the leader (or more) → nobody is out.**
- If nobody votes at all, nobody is out.

Then night falls again.

---

## How you win

- **Town:** every Mafia member has been eliminated.
- **Mafia:** the living Mafia are **at least as many** as everyone else alive. From that
  point on they'd win every vote, so the game ends right there.

Felt checks this after every death, so a game can end in the morning, at the verdict,
or when someone leaves.

When the game ends, **everything is revealed**: every role, what happened each night
(who the Mafia went for, who the Doctor saved, who the Detective checked), and the
Mafia's whole secret chat, right there in the log.

---

## The exact rules we use

There are dozens of Mafia variants. Felt plays this one:

- **Roles:** Mafia, Doctor, Detective, Villagers. Nothing else.
- **The game opens with a night**, and the Mafia make a kill on night 1.
- **Roles are revealed on death** — whether by night kill, vote or leaving.
- **Mafia kill:** the target with the most Mafia picks; a tie is broken at random. If no
  Mafia member picks anyone, nobody is attacked.
- **Doctor:** saves one person per night; self-saves allowed; not the same person two
  nights in a row. The Doctor is never told whether the save worked.
- **Detective:** learns "Mafia" or "not Mafia" at dawn — even if killed that night.
- **Voting:** the most votes is out; a tie, or Skip tying or beating the leader, means
  nobody is out. You can't vote for yourself. You *can* vote for your own teammate.
- **The dead are ghosts.** They see every role and every night move, and they have their
  own ghost chat. They can't vote, react or talk to the living. **If you're on a call, the
  dead stay silent.**
- **Leaving mid-game** counts as dying: your role is revealed.
- **Disconnected?** The game waits 30 seconds for you, then carries on. Rejoin any time
  and you're back in your seat.
- **Late arrivals** watch the current game (seeing only what's public) and get a role in
  the next one.
- **Nobody can cheat the deal.** Every role is sealed with a cryptographic hash before
  night 1 and unsealed at the end, and your browser checks that nothing was swapped
  mid-game. Not even the host can see roles.

---

## Strategy for beginners

### For everyone
- **Talk.** Quiet players are impossible to read, and quiet looks suspicious.
- **Anyone can lie about anything.** "I'm the Detective" proves nothing on its own.
- **Watch the votes.** They're public. Mafia partners rarely vote for each other, and they
  love to pile onto a vote that's already rolling.
- **Look back after a reveal.** When a voted-out player turns out to be a Villager, ask who
  pushed hardest for that vote.
- **Skipping is a real option**, but remember: the Mafia kill every night, so every skipped
  day is a day they gain.
- **Count.** If one more wrong vote would let the Mafia equal the Town, slow down and think
  carefully. Old hands call this "LYLO" (lynch or lose).

### 🌾 Villagers
- Ask "why?" a lot. Make people explain their votes.
- Notice who changes their story, and who goes quiet when they're under pressure.
- Don't pretend to be the Detective just for fun. It can make the town ignore the real one.

### 🔍 Detective
- Don't reveal yourself straight away. The moment the Mafia know who you are, you're
  their next target.
- When you find a Mafia member, it's usually time to speak up. Results from several nights
  make your claim much more believable.
- Your results are in your notebook at the bottom of the screen.

### 🩺 Doctor
- Protect whoever the Mafia most want dead: a revealed Detective, or the sharpest player
  at the table.
- Keep quiet about being the Doctor. A known Doctor dies quickly.
- Saving yourself is allowed, but remember you can't pick the same person two nights
  running.

### 🔪 Mafia
- **Agree on the kill in the Mafia chat** so you don't split your picks.
- **Act like a villager.** Talk, accuse, vote. A Mafia member who says nothing stands out.
- **Don't always defend your partner.** Voting against a partner who's doomed anyway
  (this is called "bussing") makes you look like Town.
- **Kill the threats:** good readers, a revealed Detective, whoever the Doctor seems to be
  protecting.
- **Claiming a role** (say, Doctor) is a strong bluff, until the real Doctor speaks up.

---

## Etiquette

- **Never show your screen** or read your role out loud.
- **Dead means silent.** No hints, no gasps, no "ooooh". Ghosts can see everything, and
  one reaction can give it away.
- **It's a lying game.** Your best friend will look you in the eye and lie. Don't take it
  personally, and laugh about it afterwards when the recap shows what really happened.

---

## Glossary

| Word | Meaning |
|---|---|
| **Town** | Everyone who isn't Mafia: Villagers, the Doctor and the Detective |
| **Claim** | Saying what your role is ("I'm the Detective"). Could be a lie. |
| **Counter-claim** | Someone else claiming the same role. One of you is lying. |
| **Read** | Your gut feeling about someone ("town read", "Mafia read") |
| **Bussing** | A Mafia member voting against their own partner to look innocent |
| **Lynch** | The old word for the day vote. Same thing. |
| **LYLO** | "Lynch or lose": one more wrong vote and the Mafia win |
| **Ghost** | A dead player. Sees everything, says nothing. |

---

## A sample game (7 players)

*Roles: 2 Mafia (Sam, Zoya), Doctor (Meera), Detective (Ravi), 3 Villagers (Ansh, Priya, Kabir).*

- **Night 1.** Sam and Zoya agree in the Mafia chat to kill Kabir. Meera, the Doctor,
  happens to protect Kabir. Ravi, the Detective, investigates Sam: **Mafia**.
- **Day 1.** "Nobody died last night." Ravi doesn't want to reveal himself yet, so he
  quietly pushes suspicion onto Sam. Zoya defends Sam a little too hard. The vote splits
  3–3 between Sam and Priya: a tie, so nobody is out.
- **Night 2.** The Mafia kill Ravi. He's a ghost now. He can see everything but can't say a word.
- **Day 2.** "Ravi was killed. Ravi was the Detective." Kabir points out that Ravi was
  pushing on Sam all of day 1, so the Detective probably knew something. Sam is voted out
  4–2: **Mafia**. Who voted to save Sam? Zoya.
- **Night 3.** Zoya kills Priya.
- **Day 3.** Three Town and one Mafia are left. Everyone remembers Zoya defending Sam,
  and Zoya is voted out: **Mafia. The Town wins.**
- The recap shows the whole night-by-night story. Everyone reads the Mafia chat and has
  a laugh.

---

## Host settings

| Setting | Default | What it does |
|---|---|---|
| Mafia members | Auto | How many Mafia (Auto ≈ 1 in 4, see the table above) |
| Doctor | On | Include the Doctor |
| Detective | On | Include the Detective |
| Discussion time | 2½ min | How long the day discussion lasts (everyone tapping **Ready to vote** ends it early) |
| Night time | 45 sec | How long the night lasts (ends early once everyone has picked) |
| Voting time | 1 min | How long the vote lasts (ends 5 seconds after everyone has voted) |

The host can **pause** at any time (the clock freezes) and **end the game** (everything is
revealed, nobody wins). Each player can also turn on the **narrator voice** in the Players
tab, and the phone will read each phase aloud: "Night falls…", "Priya was killed…".
